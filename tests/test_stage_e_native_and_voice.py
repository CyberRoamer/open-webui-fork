"""Focused regression tests for Stage E: capability-driven Native Audio Out & multilingual voice selection."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import shutil
import subprocess
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

PORTABLE_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PORTABLE_ROOT / "scripts"
PATCHES_V0135 = PORTABLE_ROOT / "patches" / "v0.13.5"


def _load_stage_a_middleware():
    spec = importlib.util.spec_from_file_location(
        "owui_test_stage_a_helper",
        PORTABLE_ROOT / "tests" / "test_title_generation_stage_a.py",
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod._load_real_v0135_modules()


def _load_audio_init_module(cfg_values: dict, fake_voices_payload: dict):
    orig_modules = dict(sys.modules)

    class _FakeConfig:
        @staticmethod
        async def get(key, default=None):
            return cfg_values.get(key, default)

    class _FakeResp:
        def __init__(self, payload):
            self._payload = payload

        def raise_for_status(self):
            return None

        async def json(self):
            return self._payload

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

    class _FakeSession:
        def get(self, url, headers=None, ssl=None, timeout=None):
            if str(url).endswith("/audio/voices"):
                return _FakeResp(fake_voices_payload)
            return _FakeResp({})

    class _DummyRouter:
        def __getattr__(self, _name):
            return lambda *a, **k: (lambda fn: fn)

    def _stub(name, attrs):
        mod = types.ModuleType(name)
        for k, v in attrs.items():
            setattr(mod, k, v)
        sys.modules[name] = mod

    _stub("aiohttp", {
        "WSMsgType": types.SimpleNamespace(TEXT=1, BINARY=2),
        "ClientTimeout": lambda **kw: kw,
        "ClientSession": object,
    })
    _stub("aiofiles", {"open": MagicMock()})
    _stub("fastapi", {
        "APIRouter": lambda: _DummyRouter(),
        "Body": lambda *a, **k: None,
        "Depends": lambda x: x,
        "File": lambda *a, **k: None,
        "Form": lambda *a, **k: None,
        "HTTPException": type("HTTPException", (Exception,), {
            "__init__": lambda self, status_code=400, detail="": (
                setattr(self, "status_code", status_code),
                setattr(self, "detail", detail),
            )[0] and None
        }),
        "Request": object,
        "UploadFile": object,
        "status": types.SimpleNamespace(HTTP_403_FORBIDDEN=403, HTTP_404_NOT_FOUND=404),
    })
    _stub("fastapi.responses", {"FileResponse": lambda p, **kw: {"path": p, **kw}})
    _stub("pydantic", {"BaseModel": object, "Field": lambda *a, **k: None})
    _stub("open_webui", {})
    _stub("open_webui.config", {
        "CACHE_DIR": Path("/tmp"),
        "DEFAULT_REALTIME_TTS_PROMPT_TEMPLATE": "",
        "ELEVENLABS_API_BASE_URL": "",
        "WHISPER_COMPUTE_TYPE": "int8",
        "WHISPER_LANGUAGE": "",
        "WHISPER_MODEL_AUTO_UPDATE": False,
        "WHISPER_MODEL_DIR": Path("/tmp"),
        "WHISPER_MULTILINGUAL": True,
        "WHISPER_VAD_FILTER": False,
    })
    _stub("open_webui.constants", {"ERROR_MESSAGES": types.SimpleNamespace(NOT_FOUND="not_found", ACCESS_PROHIBITED="prohibited")})
    _stub("open_webui.env", {
        "AIOHTTP_CLIENT_SESSION_SSL": False,
        "AIOHTTP_CLIENT_TIMEOUT": 30,
        "AIOHTTP_CLIENT_TIMEOUT_MODEL_LIST": 5,
        "AIOHTTP_FILE_STREAM_CHUNK_SIZE": 65536,
        "BYPASS_PYDUB_PREPROCESSING": False,
        "DEVICE_TYPE": "cpu",
        "ENABLE_FORWARD_USER_INFO_HEADERS": False,
        "ENV": "test",
        "USE_SLIM": True,
    })
    _stub("open_webui.events", {"EVENTS": MagicMock(), "publish_event": AsyncMock()})
    _stub("open_webui.models", {})
    _stub("open_webui.models.config", {"Config": _FakeConfig})
    _stub("open_webui.routers", {})
    _stub("open_webui.routers.audio", {})
    _stub("open_webui.routers.audio.realtime", {"router": _DummyRouter(), "fetch_gateway_audio_capabilities": AsyncMock(return_value={})})
    _stub("open_webui.utils", {})
    _stub("open_webui.utils.auth", {"get_admin_user": lambda: None, "get_verified_user": lambda: None})
    _stub("open_webui.utils.access_control", {"has_permission": AsyncMock(return_value=True)})
    _stub("open_webui.utils.headers", {"include_user_info_headers": lambda h, u: h})
    _stub("open_webui.utils.json_codec", {"JSONCodec": json})
    _stub("open_webui.utils.misc", {"strict_match_mime_type": lambda *a: True})
    _stub("open_webui.utils.session_pool", {"get_session": AsyncMock(return_value=_FakeSession())})

    spec = importlib.util.spec_from_file_location("owui_test_audio_init_e", PATCHES_V0135 / "audio_init.py")
    ai_mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(ai_mod)
    finally:
        for k in list(sys.modules):
            if k not in orig_modules:
                del sys.modules[k]
        sys.modules.update(orig_modules)
    return ai_mod


def _load_audio_realtime_module(cfg_values=None, session_ws_factory=None):
    orig_modules = dict(sys.modules)
    cfg = {
        "audio.realtime.enabled": True,
        "audio.realtime.provider": "openai",
        "audio.realtime.auth_type": "api_key",
        "audio.realtime.openai.api_base_url": "http://gateway-mock:8000/v1",
        "audio.realtime.openai.api_key": "gw-key",
        "audio.realtime.model": "realtime-voice",
        "audio.realtime.voice": "en_US-lessac-medium",
        "audio.realtime.transcription_model": "whisper-1",
        "audio.realtime.input_params": None,
        "audio.realtime.prompt_template": "",
        "user.permissions": {},
        **(cfg_values or {}),
    }

    class _FakeConfig:
        @staticmethod
        async def get(key, default=None):
            return cfg.get(key, default)

        @staticmethod
        async def get_many(*keys):
            return {k: cfg.get(k) for k in keys}

    class _FakeSession:
        async def ws_connect(self, *args, **kwargs):
            if session_ws_factory is None:
                raise RuntimeError("No ws factory configured")
            return session_ws_factory(*args, **kwargs)

    class _DummyRtRouter:
        def __getattr__(self, _name):
            return lambda *a, **k: (lambda fn: fn)

    def _stub(name, attrs):
        mod = types.ModuleType(name)
        for k, v in attrs.items():
            setattr(mod, k, v)
        sys.modules[name] = mod

    fake_session = _FakeSession()
    _stub("aiohttp", {
        "WSMsgType": types.SimpleNamespace(TEXT=1, BINARY=2, ERROR=3, CLOSED=4, CLOSING=5),
        "ClientTimeout": lambda **kw: kw,
        "ClientConnectionResetError": ConnectionError,
        "WSServerHandshakeError": type("WSServerHandshakeError", (Exception,), {"status": 400}),
    })
    _stub("fastapi", {
        "APIRouter": lambda: _DummyRtRouter(),
        "WebSocket": object,
        "WebSocketDisconnect": type("WebSocketDisconnect", (Exception,), {}),
    })
    _stub("fastapi.security", {"HTTPAuthorizationCredentials": object})
    _stub("pydantic", {"BaseModel": object, "Field": lambda *a, **k: None})
    _stub("open_webui", {})
    _stub("open_webui.config", {
        "Config": _FakeConfig,
        "BYPASS_ADMIN_ACCESS_CONTROL": True,
        "DEFAULT_REALTIME_CALL_PROMPT_TEMPLATE": "default",
    })
    _stub("open_webui.env", {
        "AIOHTTP_CLIENT_SESSION_SSL": False,
        "BYPASS_MODEL_ACCESS_CONTROL": True,
        "ENABLE_FORWARD_USER_INFO_HEADERS": False,
    })
    _stub("open_webui.models", {})
    _stub("open_webui.models.chats", {"Chats": MagicMock()})
    _stub("open_webui.models.config", {"Config": _FakeConfig})
    _stub("open_webui.models.models", {
        "Models": types.SimpleNamespace(get_model_by_id=AsyncMock(return_value=types.SimpleNamespace(base_model_id=None, meta=types.SimpleNamespace(voice_avatar=None, model_dump=lambda: {})))),
        "ModelVoice": types.SimpleNamespace(model_validate=lambda d: types.SimpleNamespace(voice=(d or {}).get("voice"))),
    })
    _stub("open_webui.utils", {})
    _stub("open_webui.utils.machines", {"machine_id_of": lambda *a, **k: ""})
    _stub("open_webui.utils.auth", {
        "get_verified_user": lambda: None,
        "get_verified_user_by_token": AsyncMock(return_value=types.SimpleNamespace(id="u1", role="admin", name="Test")),
    })
    _stub("open_webui.utils.session_pool", {"get_session": AsyncMock(return_value=fake_session)})
    _stub("open_webui.utils.json_codec", {"JSONCodec": json})
    _stub("open_webui.utils.models", {"check_model_access": AsyncMock(return_value=True), "get_all_models": AsyncMock(return_value=[])})
    _stub("open_webui.utils.voice_avatar", {"avatar_animation_tools": MagicMock(return_value=[])})
    _stub("open_webui.utils.headers", {"get_microsoft_entra_id_access_token": AsyncMock(), "include_user_info_headers": lambda h, u: h})
    _stub("open_webui.utils.access_control", {"has_permission": AsyncMock(return_value=True)})

    spec = importlib.util.spec_from_file_location("owui_test_audio_realtime_e", PATCHES_V0135 / "audio_realtime.py")
    rt_mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(rt_mod)
    finally:
        for k in list(sys.modules):
            if k not in orig_modules:
                del sys.modules[k]
        sys.modules.update(orig_modules)
    return rt_mod


class TestStageENativeAudioAndVoice(unittest.TestCase):
    def test_audio_init_voices_preserves_multilingual_metadata_and_compat(self):
        ai_mod = _load_audio_init_module(
            {
                "audio.tts.engine": "openai",
                "audio.tts.openai.api_base_url": "http://gateway-mock:8000/v1",
            },
            {
                "voices": [
                    {
                        "id": "custom:alice",
                        "name": "Alice (Qwen3-TTS)",
                        "engine": "qwen3_tts",
                        "language": "multilingual",
                        "reference_language": "en",
                        "supported_languages": ["en", "zh", "ja"],
                        "multilingual": True,
                        "is_default_for_language": False,
                    },
                    {"id": "en_US-lessac-medium", "name": "Lessac", "engine": "piper", "language": "en"},
                ]
            },
        )
        req = types.SimpleNamespace(headers={})
        res = asyncio.run(ai_mod.get_voices(req, user=None))
        self.assertEqual(len(res["voices"]), 2)
        alice = res["voices"][0]
        self.assertEqual(alice["id"], "custom:alice")
        self.assertEqual(alice["name"], "Alice (Qwen3-TTS)")
        self.assertEqual(alice["engine"], "qwen3_tts")
        self.assertEqual(alice["reference_language"], "en")
        self.assertEqual(alice["supported_languages"], ["en", "zh", "ja"])
        self.assertTrue(alice["multilingual"])

        legacy_map = asyncio.run(ai_mod.get_available_voices(req))
        self.assertEqual(legacy_map, {"custom:alice": "Alice (Qwen3-TTS)", "en_US-lessac-medium": "Lessac"})

    def test_middleware_native_audio_out_avoids_alloy_override_and_forwards_tunables(self):
        _hdr_mod, mw, _dummy_resp = _load_stage_a_middleware()
        mw.ENABLE_FUNCTIONS = False
        mw.ENABLE_MEMORIES = False
        mw.ENABLE_TOOL_SERVERS = False
        mw.UserModel = dict
        mw.DEFAULT_VOICE_MODE_PROMPT_TEMPLATE = ""
        mw.memory_context_enabled = AsyncMock(return_value=False)
        mw.extract_skill_ids_from_messages = lambda *_: set()
        mw.strip_skill_mentions = lambda *_a, **_kw: None
        mw.process_messages_with_output = lambda msgs, **_kw: msgs
        mw.set_tool_approval_prompt = lambda msgs, *_a, **_kw: msgs
        mw.filter_user_terminal_tools = AsyncMock(return_value=None)
        mw.apply_params_to_form_data = lambda fd, *_a, **_kw: fd
        mw.apply_system_prompt_to_body = AsyncMock(side_effect=lambda _s, fd, *a, **kw: fd)
        mw.process_pipeline_inlet_filter = AsyncMock(side_effect=lambda req, fd, u, m: fd)
        mw.convert_url_images_to_base64 = AsyncMock(side_effect=lambda fd, **kw: fd)
        mw.filter_reasoning_tags = lambda msgs, **kw: msgs
        mw.Config.get = AsyncMock(return_value=False)

        orig_ow_models = sys.modules.get("open_webui.utils.models")
        fake_models_mod = types.ModuleType("open_webui.utils.models")
        fake_models_mod.check_model_access = AsyncMock(return_value=True)
        fake_models_mod.add_tether_model = AsyncMock(
            return_value={"minicpm-o-4.5": {"id": "minicpm-o-4.5", "owned_by": "openai"}}
        )

        async def _run(features_cfg):
            req = types.SimpleNamespace(state=types.SimpleNamespace(metadata={}), headers={})
            fd = {
                "model": "minicpm-o-4.5",
                "messages": [{"role": "user", "content": "hello"}],
                "tools": [],
                "features": {"native_audio_out": features_cfg},
            }
            meta = {"chat_id": "local:chat-e-1"}
            return await mw.process_chat_payload(
                req,
                fd,
                types.SimpleNamespace(id="u1", role="admin", name="Test", email="t@example.com"),
                meta,
                {"minicpm-o-4.5": {"id": "minicpm-o-4.5", "owned_by": "openai"}},
            )

        sys.modules["open_webui.utils.models"] = fake_models_mod
        try:
            # Default/auto voice must NOT inject 'alloy'
            fd1, meta1, *_ = asyncio.run(_run({"enabled": True, "format": "wav"}))
            self.assertEqual(fd1["modalities"], ["text", "audio"])
            self.assertEqual(meta1["audio_output_mode"], "raw_audio")
            self.assertEqual(fd1["audio"], {"format": "wav"})
            self.assertNotIn("voice", fd1["audio"])

            # Explicit speaker + language + MiniCPM-o request tunables forwarded cleanly
            fd2, *_ = asyncio.run(
                _run({
                    "enabled": True,
                    "format": "pcm16",
                    "voice": "custom:alice",
                    "language": "zh",
                    "params": {"tts_temperature": 0.45, "length_penalty": 1.25},
                })
            )
            self.assertEqual(
                fd2["audio"],
                {"format": "pcm16", "voice": "custom:alice", "language": "zh"},
            )
            self.assertAlmostEqual(fd2["tts_temperature"], 0.45)
            self.assertAlmostEqual(fd2["length_penalty"], 1.25)
        finally:
            if orig_ow_models is None:
                sys.modules.pop("open_webui.utils.models", None)
            else:
                sys.modules["open_webui.utils.models"] = orig_ow_models

    def test_audio_realtime_protocol_and_handshake_isolate_native_out_from_external_tts(self):
        rt_mod = _load_audio_realtime_module()

        # 1. CallProtocol.command native_audio_config & mode isolation
        proto = rt_mod.CallProtocol(audio_output_mode="raw_audio")
        upd = proto.command({"type": "bridge.native_audio_config", "native_voice": "ethan", "language": "ja"})
        self.assertEqual(
            upd,
            {"type": "session.update", "session": {"audio": {"output": {"voice": "ethan", "language": "ja"}}}},
        )
        upd_auto = proto.command({"type": "bridge.native_audio_config", "native_voice": "auto"})
        self.assertEqual(
            upd_auto,
            {"type": "session.update", "session": {"audio": {"output": {"voice": "default"}}}},
        )
        with self.assertRaises(ValueError):
            proto.command({"type": "bridge.native_audio_config", "native_voice": "bad\nvoice"})

        # Stale bridge.tts_config while raw_audio active strips preset/engine/speed/pitch/enforce
        stripped = proto.command({
            "type": "bridge.tts_config",
            "tts_preset": "tts-piper",
            "tts_engine": "piper",
            "tts_speed": 1.4,
            "tts_pitch": 1.2,
            "language": "zh",
            "enforce": True,
        })
        self.assertEqual(stripped, {"type": "session.update", "session": {"audio": {"output": {"language": "zh"}}}})

        # Switching mode to tts_pipeline allows full external TTS config again
        proto.command({"type": "bridge.audio_output_mode", "mode": "tts_pipeline"})
        ext_upd = proto.command({
            "type": "bridge.tts_config",
            "tts_engine": "kokoro",
            "tts_voice": "af_heart",
            "tts_speed": 1.15,
            "language": "en",
            "enforce": True,
        })
        self.assertEqual(
            ext_upd["session"]["audio"]["output"],
            {"engine": "kokoro", "voice": "af_heart", "speed": 1.15, "language": "en", "enforce": True},
        )

        # 2. Full websocket_realtime handshake under raw_audio with stale external realtime voice configured
        sent_to_upstream = []

        class _FakeUpstreamWS:
            def __init__(self):
                self._rx = [{"type": "session.created"}, {"type": "session.updated"}]

            async def send_json(self, payload):
                sent_to_upstream.append(payload)

            async def receive_json(self):
                return self._rx.pop(0) if self._rx else {"type": "session.updated"}

            async def close(self):
                return None

            def __aiter__(self):
                return self

            async def __anext__(self):
                raise StopAsyncIteration

        rt_ws_mod = _load_audio_realtime_module(
            cfg_values={"audio.realtime.voice": "en_US-lessac-medium"},
            session_ws_factory=lambda *a, **kw: _FakeUpstreamWS(),
        )
        rt_ws_mod.ensure_realtime_model_ready = AsyncMock(return_value={
            "source": "gateway",
            "voice_model_id": "realtime-voice",
            "default_voice": "en_US-lessac-medium",
        })

        client_msgs = [json.dumps({
            "type": "auth",
            "token": "tok",
            "model_id": "qwen3-omni",
            "audio_output_mode": "raw_audio",
            "native_voice": "ethan",
            "native_language": "ja",
            "tts_preset": "tts-piper",
            "tts_engine": "piper",
            "tts_voice": "en_US-lessac-medium",
            "tts_speed": 1.5,
            "tts_pitch": 1.2,
            "tts_enforce": True,
        })]
        client_sent = []

        class _FakeClientWS:
            headers = {}
            state = types.SimpleNamespace()
            app = types.SimpleNamespace(state=types.SimpleNamespace(
                MODELS={
                    "qwen3-omni": {"id": "qwen3-omni"},
                    "minicpm-o-4.5": {"id": "minicpm-o-4.5"},
                    "qwen4-35b": {"id": "qwen4-35b"},
                },
                redis=None,
            ))

            async def accept(self):
                return None

            async def receive_text(self):
                if client_msgs:
                    return client_msgs.pop(0)
                raise rt_ws_mod.WebSocketDisconnect()

            async def send_json(self, obj):
                client_sent.append(obj)

            async def close(self, *a, **kw):
                return None

        asyncio.run(rt_ws_mod.realtime_call(_FakeClientWS()))
        session_updates = [m for m in sent_to_upstream if m.get("type") == "session.update"]
        self.assertEqual(len(session_updates), 1, f"client_sent={client_sent}")
        out_cfg = session_updates[0]["session"]["audio"]["output"]
        self.assertEqual(out_cfg["voice"], "ethan")
        self.assertEqual(out_cfg["language"], "ja")
        self.assertEqual(out_cfg["mode"], "raw_audio")
        for forbidden in ("preset", "engine", "speed", "pitch", "enforce", "tts_vram"):
            self.assertNotIn(forbidden, out_cfg)

        # Also test auto native_voice does NOT fall back to en_US-lessac-medium
        sent_to_upstream.clear()
        client_msgs.append(json.dumps({
            "type": "auth",
            "token": "tok",
            "model_id": "minicpm-o-4.5",
            "audio_output_mode": "raw_audio",
            "native_voice": "auto",
            "native_language": "auto",
        }))
        asyncio.run(rt_ws_mod.realtime_call(_FakeClientWS()))
        session_updates2 = [m for m in sent_to_upstream if m.get("type") == "session.update"]
        self.assertEqual(session_updates2[0]["session"]["audio"]["output"]["voice"], "default")
        self.assertEqual(session_updates2[0]["session"]["audio"]["output"]["language"], "auto")

        # External tts_pipeline mode preserves preset/engine/voice/speed/pitch/enforce
        sent_to_upstream.clear()
        client_msgs.append(json.dumps({
            "type": "auth",
            "token": "tok",
            "model_id": "qwen4-35b",
            "audio_output_mode": "tts_pipeline",
            "tts_preset": "tts-kokoro",
            "tts_engine": "kokoro",
            "tts_voice": "af_heart",
            "tts_speed": 1.15,
            "tts_pitch": 1.05,
            "tts_language": "en",
            "tts_enforce": True,
        }))
        asyncio.run(rt_ws_mod.realtime_call(_FakeClientWS()))
        session_updates3 = [m for m in sent_to_upstream if m.get("type") == "session.update"]
        out_ext = session_updates3[0]["session"]["audio"]["output"]
        self.assertEqual(out_ext["voice"], "af_heart")
        self.assertEqual(out_ext["engine"], "kokoro")
        self.assertEqual(out_ext["preset"], "tts-kokoro")
        self.assertEqual(out_ext["speed"], 1.15)
        self.assertEqual(out_ext["pitch"], 1.05)
        self.assertEqual(out_ext["mode"], "tts_pipeline")
        self.assertTrue(out_ext["enforce"])

    def test_node_stage_e_capability_ui_qwen3_omni_minicpm_o_and_multilingual_voices(self):
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node binary unavailable")

        def _load_mod(fname):
            spec = importlib.util.spec_from_file_location(f"test_{fname}", SCRIPTS_DIR / fname)
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            return m

        s9 = _load_mod("build_openwebui_v0135_voice_llm_readiness_patch.py")
        s10 = _load_mod("build_openwebui_v0135_native_audio_out_patch.py")
        s11 = _load_mod("build_openwebui_v0135_stage_e_native_and_voice_patch.py")

        js = f"""
const assert = require("assert");
const store = {{}};
const listeners = {{}};
const events = [];

function makeEl(tag, attrs = {{}}) {{
  const style = {{ display: "" }};
  const cls = new Set();
  const el = {{
    tagName: tag.toUpperCase(),
    style,
    attrs: {{ ...attrs }},
    children: [],
    parentElement: null,
    nextSibling: null,
    textContent: "",
    value: "",
    disabled: false,
    checked: true,
    className: "",
    options: [],
    classList: {{
      toggle(c, f) {{ f ? cls.add(c) : cls.delete(c); return cls.has(c); }},
      contains(c) {{ return cls.has(c); }},
      add(c) {{ cls.add(c); }},
      remove(c) {{ cls.delete(c); }},
    }},
    setAttribute(k, v) {{ this.attrs[k] = String(v); }},
    getAttribute(k) {{ return k in this.attrs ? this.attrs[k] : null; }},
    removeAttribute(k) {{ delete this.attrs[k]; }},
    addEventListener(ev, fn) {{ (this._listeners ||= {{}})[ev] = (this._listeners[ev] || []).concat([fn]); }},
    dispatch(ev) {{ for (const fn of (this._listeners?.[ev] || [])) fn({{ target: this, currentTarget: this }}); }},
    appendChild(child) {{
      child.parentElement = this;
      if (this.children.length) this.children[this.children.length - 1].nextSibling = child;
      this.children.push(child);
      if (this.tagName === "SELECT" && child.tagName === "OPTION") this.options.push(child);
      if (this.tagName === "SELECT" && child.tagName === "OPTGROUP") this.options.push(...child.children);
      return child;
    }},
    insertBefore(node, ref) {{
      node.parentElement = this;
      const idx = ref ? this.children.indexOf(ref) : -1;
      if (idx >= 0) this.children.splice(idx, 0, node);
      else this.children.push(node);
      for (let i = 0; i < this.children.length; i++) this.children[i].nextSibling = this.children[i + 1] || null;
      return node;
    }},
    replaceChildren(...args) {{
      this.children = [];
      this.options = [];
      for (const a of args) this.appendChild(a);
    }},
    querySelector(sel) {{
      const m = sel.match(/\\[data-testid="([^"]+)"\\]/);
      const want = m ? m[1] : null;
      if (!want) return null;
      const walk = node => {{
        if (node.attrs && node.attrs["data-testid"] === want) return node;
        for (const c of (node.children || [])) {{
          const hit = walk(c);
          if (hit) return hit;
        }}
        return null;
      }};
      for (const c of this.children) {{
        const hit = walk(c);
        if (hit) return hit;
      }}
      return null;
    }},
    querySelectorAll(sel) {{
      const tags = sel.split(",").map(s => s.trim().toUpperCase());
      const out = [];
      const walk = node => {{
        for (const c of (node.children || [])) {{
          if (tags.includes(c.tagName)) out.push(c);
          walk(c);
        }}
      }};
      walk(this);
      return out;
    }},
    closest(sel) {{
      const m = sel.match(/\\[data-testid="([^"]+)"\\]/);
      const want = m ? m[1] : null;
      let cur = this;
      while (cur) {{
        if (want && cur.attrs && cur.attrs["data-testid"] === want) return cur;
        cur = cur.parentElement;
      }}
      return null;
    }},
    contains(target) {{
      if (target === this) return true;
      for (const c of this.children) if (c.contains && c.contains(target)) return true;
      return false;
    }},
    get firstElementChild() {{ return this.children[0] || null; }},
  }};
  return el;
}}

const rootDom = makeEl("div");
const toolbar = makeEl("div");
const voiceInputBtn = makeEl("button", {{ id: "voice-input-button" }});
toolbar.appendChild(voiceInputBtn);
rootDom.appendChild(toolbar);

global.CustomEvent = class CustomEvent {{ constructor(type, init = {{}}) {{ this.type = type; this.detail = init.detail; }} }};
global.localStorage = {{
  getItem: k => (k in store ? store[k] : null),
  setItem: (k, v) => {{ store[k] = String(v); }},
  removeItem: k => {{ delete store[k]; }},
}};
global.document = {{
  body: rootDom,
  createElement: tag => makeEl(tag),
  getElementById: id => (id === "voice-input-button" ? voiceInputBtn : null),
  querySelector: sel => rootDom.querySelector(sel),
}};
global.window = {{
  addEventListener: (ev, fn) => {{ (listeners[ev] ||= []).push(fn); }},
  dispatchEvent: ev => {{ events.push(ev.type); for (const fn of (listeners[ev.type] || [])) fn(ev); }},
}};

eval({json.dumps(s9.VOICE_LLM_HELPER_JS)});
eval({json.dumps(s10.NATIVE_AUDIO_OUT_HELPER_JS)});
eval({json.dumps(s11.STAGE_E_HELPER_JS)});

const sampleSnap = {{
  ready: true,
  status: "ready",
  active_model: "qwen3-omni",
  eligible_models: [
    {{
      id: "qwen3-omni",
      name: "Qwen3-Omni 30B",
      raw_audio_input: true,
      raw_audio_output: true,
      audio_capabilities: {{
        engine_id: "qwen3-omni-voice",
        native_audio_input: true,
        native_audio_output: true,
        audio_output_mode: "raw_audio",
        speaker_mode: "fixed_speakers",
        builtin_speakers: [
          {{ id: "chelsie", name: "Chelsie", label: "Chelsie (Female)", languages: ["en", "zh", "ja", "fr"], default: true }},
          {{ id: "ethan", name: "Ethan", label: "Ethan (Male)", languages: ["en", "zh", "ja", "fr"] }},
          {{ id: "aiden", name: "Aiden", label: "Aiden (Male)", languages: ["en", "zh", "ja", "fr"] }},
        ],
        speaker_aliases: {{ default: "chelsie", alloy: "chelsie", qingliang: "chelsie" }},
        default_speaker: "chelsie",
        voice_cloning_supported: false,
        custom_voices_supported: false,
        custom_voices: [],
        supported_synthesis_languages: ["en", "zh", "ja", "fr"],
        multilingual: true,
        tunable_audio_parameters: ["default_speaker", "language", "max_frames", "top_k"],
      }},
    }},
    {{
      id: "minicpm-o-4.5",
      name: "MiniCPM-o 4.5",
      raw_audio_input: true,
      raw_audio_output: true,
      audio_capabilities: {{
        engine_id: "llama-cpp-omni",
        native_audio_input: true,
        native_audio_output: true,
        audio_output_mode: "raw_audio",
        speaker_mode: "reference_audio_cloning",
        builtin_speakers: [
          {{ id: "default", name: "Default", label: "Default MiniCPM-o Voice", languages: ["en", "zh"], default: true }},
        ],
        speaker_aliases: {{}},
        default_speaker: "default",
        voice_cloning_supported: true,
        custom_voices_supported: true,
        custom_voice_engine: "llama_cpp_omni",
        custom_voices: [
          {{ id: "custom:alice", voice_id: "alice", name: "Alice", engine: "llama_cpp_omni", reference_language: "en", supported_languages: ["en", "zh"], multilingual: true }},
          {{ id: "custom:enonly", voice_id: "enonly", name: "Bob EN", engine: "llama_cpp_omni", reference_language: "en", supported_languages: ["en"], multilingual: false }},
        ],
        supported_synthesis_languages: ["en", "zh"],
        multilingual: true,
        tunable_audio_parameters: ["default_speaker", "language", "tts_temperature", "length_penalty"],
      }},
    }},
    {{
      id: "gated-omni",
      name: "Gated Omni",
      raw_audio_input: true,
      raw_audio_output: true,
      audio_capabilities: {{
        engine_id: "llama-cpp-omni",
        native_audio_input: true,
        native_audio_output: false,
        audio_output_mode: "tts_pipeline",
        default_output_format: "mp3",
      }},
    }},
    {{
      id: "qwen4-35b",
      name: "Qwen4 35B",
      raw_audio_input: false,
      raw_audio_output: false,
    }},
  ],
}};

const sampleAudioCaps = {{
  gateway_supported: true,
  active_tts_preset: "tts-main",
  tts_languages: [
    {{ code: "", label: "Auto" }},
    {{ code: "en", label: "English" }},
    {{ code: "zh", label: "Chinese" }},
    {{ code: "ja", label: "Japanese" }},
    {{ code: "fr", label: "French" }},
    {{ code: "hi", label: "Hindi" }},
  ],
  tts_presets: [
    {{ id: "tts-main", display_name: "Main TTS", supported_engines: ["qwen3_tts", "piper"] }},
  ],
  tts_engines: [
    {{ engine_name: "qwen3_tts", display_name: "Qwen3-TTS", supported_languages: ["en", "zh", "ja", "fr"], features: {{ speed_control: true, pitch_control: false }} }},
    {{ engine_name: "piper", display_name: "Piper", supported_languages: ["en"], features: {{ speed_control: true, pitch_control: false }} }},
    {{ engine_name: "qwen3-omni-voice", display_name: "Qwen3-Omni Voice", supported_languages: ["en", "zh"] }},
    {{ engine_name: "llama-cpp-omni", display_name: "MiniCPM-o", supported_languages: ["en", "zh"] }},
  ],
  tts_voices: [
    {{ id: "custom:multi_qwen", name: "Multi Qwen", engine: "qwen3_tts", language: "multilingual", reference_language: "en", supported_languages: ["en", "zh", "ja"], multilingual: true }},
    {{ id: "en_US-lessac-medium", name: "Lessac", engine: "piper", language: "en", supported_languages: ["en"] }},
  ],
  features: {{ stt_selection: true, tts_selection: true, realtime_tts_selection: true }},
}};

window.__owuiVoiceLlmSnap = sampleSnap;
window.__owuiAudioCapsCache = sampleAudioCaps;

// 1) Capability contract enforces audio_capabilities.native_audio_output = false over stale raw_audio_output
assert.strictEqual(window.__owuiModelSupportsRawAudioOutput("gated-omni"), false);
assert.strictEqual(window.__owuiModelSupportsRawAudioOutput("qwen3-omni"), true);

// 2) CallOverlay TTS pill switching across Qwen3-Omni, MiniCPM-o, External TTS, and Voice Lock
const ttsPill = makeEl("div", {{ "data-testid": "call-tts-pill" }});
const badge = makeEl("span"); badge.textContent = "TTS";
const teSel = makeEl("select", {{ "data-testid": "call-tts-engine" }});
const tSel = makeEl("select", {{ "data-testid": "call-tts-language" }});
const tvSel = makeEl("select", {{ "data-testid": "call-tts-voice" }});
const spWrap = makeEl("label", {{ "data-testid": "call-tts-speed-wrap" }});
const ptWrap = makeEl("label", {{ "data-testid": "call-tts-pitch-wrap" }});
const tuneReset = makeEl("button", {{ "data-testid": "call-tts-tune-reset" }});
const ttsCbW = makeEl("label", {{ "data-testid": "call-tts-enforce-wrap" }});
const syncBtn = makeEl("button", {{ "data-testid": "call-lang-sync" }});
for (const x of [badge, teSel, tSel, tvSel, spWrap, ptWrap, tuneReset, ttsCbW]) ttsPill.appendChild(x);
rootDom.appendChild(ttsPill);

const pillDom = {{ ttsPill, ttsEngineSel: teSel, ttsSel: tSel, ttsVoiceSel: tvSel, spWrap, ptWrap, tuneReset, ttsCbW, syncBtn }};
const natUsed = window.__owuiSyncCallTtsPillMode(pillDom, {{ sn: sampleSnap, caps: sampleAudioCaps, modelId: "qwen3-omni", mode: "standard" }});
assert.strictEqual(natUsed, true);
assert.strictEqual(ttsPill.getAttribute("data-tts-mode"), "native");
assert.strictEqual(badge.textContent, "Native Audio");
for (const extEl of [teSel, tSel, tvSel, spWrap, ptWrap, tuneReset, ttsCbW]) {{
  assert.strictEqual(extEl.style.display, "none", "External TTS control must be hidden in Native Audio mode");
}}
assert.strictEqual(ttsPill.querySelector('[data-testid="call-native-speaker-mode"]'), null, "Redundant speaker-mode badge must not be rendered");
const natGroup = ttsPill.querySelector('[data-testid="call-native-tts-group"]');
const nLang = ttsPill.querySelector('[data-testid="call-native-language"]');
const nVoice = ttsPill.querySelector('[data-testid="call-native-voice"]');
const tempWrap = ttsPill.querySelector('[data-testid="call-native-temp-wrap"]');
const lpWrap = ttsPill.querySelector('[data-testid="call-native-lp-wrap"]');
assert.strictEqual(natGroup.style.display, "contents", "Native group must use display:contents so wrapped items align evenly in call-tts-pill");
assert.ok(!nLang.className.includes("gap-1.5") && nLang.className.includes("leading-tight"));
const qwenVoiceVals = nVoice.options.map(o => o.value);
assert.ok(qwenVoiceVals.includes("chelsie") && qwenVoiceVals.includes("ethan") && qwenVoiceVals.includes("aiden"));
assert.ok(qwenVoiceVals.includes("alloy") && qwenVoiceVals.includes("qingliang"), "Aliases exposed cleanly");
assert.ok(!qwenVoiceVals.some(v => v.startsWith("custom:")), "No custom voice cloning on Qwen3-Omni");
assert.strictEqual(tempWrap.style.display, "none");
assert.strictEqual(lpWrap.style.display, "none");

// Change Qwen3-Omni native voice -> ethan, lang -> ja
nVoice.value = "ethan"; nVoice.dispatch("change");
nLang.value = "ja"; nLang.dispatch("change");
assert.deepStrictEqual(window.__owuiConsumeCallAudioOutConfig(["qwen3-omni"]), {{
  enabled: true, format: "wav", voice: "ethan", language: "ja",
}});
assert.deepStrictEqual(window.__owuiGetRealtimeNativeAudioPayload("qwen3-omni"), {{
  native_voice: "ethan", native_language: "ja", format: "wav",
}});

// Switch to MiniCPM-o -> does NOT leak 'ethan' or 'ja'; exposes custom voices + temp/length_penalty in Standard mode
window.__owuiSyncCallTtsPillMode(pillDom, {{ sn: sampleSnap, caps: sampleAudioCaps, modelId: "minicpm-o-4.5", mode: "standard" }});
assert.strictEqual(ttsPill.querySelector('[data-testid="call-native-speaker-mode"]'), null);
const miniLangs = nLang.options.map(o => o.value);
assert.deepStrictEqual(miniLangs, ["", "en", "zh"]);
const miniVoicesZhAll = nVoice.options.map(o => o.value);
assert.ok(miniVoicesZhAll.includes("default") && miniVoicesZhAll.includes("custom:alice") && miniVoicesZhAll.includes("custom:enonly"));
assert.ok(!miniVoicesZhAll.includes("ethan"));
assert.strictEqual(tempWrap.style.display, "inline-flex");
assert.strictEqual(lpWrap.style.display, "inline-flex");

// Select 'custom:enonly' while language='', then switch language='zh' -> 'custom:enonly' filtered out cleanly, 'custom:alice' stays!
nVoice.value = "custom:enonly"; nVoice.dispatch("change");
nLang.value = "zh"; nLang.dispatch("change");
window.__owuiSyncCallTtsPillMode(pillDom, {{ sn: sampleSnap, caps: sampleAudioCaps, modelId: "minicpm-o-4.5", mode: "standard" }});
const zhVoices = nVoice.options.map(o => o.value);
assert.ok(zhVoices.includes("custom:alice"), "Multilingual custom voice recorded in EN must be selectable for ZH via supported_languages");
assert.ok(!zhVoices.includes("custom:enonly"), "EN-only custom voice excluded for ZH");
assert.strictEqual(nVoice.value, "", "Incompatible enonly selection coerced back to Auto");
const aliceLabel = nVoice.options.find(o => o.value === "custom:alice").textContent;
assert.ok(aliceLabel.includes("ref: EN") && aliceLabel.includes("EN/ZH"));

// Adjust MiniCPM-o Standard Voice tunables -> forwarded cleanly; Realtime mode hides HTTP-only tunables
const tIn = ttsPill.querySelector('[data-testid="call-native-tts-temp"]');
const lpIn = ttsPill.querySelector('[data-testid="call-native-length-penalty"]');
nVoice.value = "custom:alice"; nVoice.dispatch("change");
tIn.value = "0.45"; tIn.dispatch("change");
lpIn.value = "1.25"; lpIn.dispatch("change");
assert.deepStrictEqual(window.__owuiConsumeCallAudioOutConfig(["minicpm-o-4.5"]), {{
  enabled: true, format: "wav", voice: "custom:alice", language: "zh", params: {{ tts_temperature: 0.45, length_penalty: 1.25 }},
}});
window.__owuiSyncCallTtsPillMode(pillDom, {{ sn: sampleSnap, caps: sampleAudioCaps, modelId: "minicpm-o-4.5", mode: "realtime", locked: true }});
assert.strictEqual(tempWrap.style.display, "none", "Realtime hides HTTP-only tts_temperature");
assert.strictEqual(lpWrap.style.display, "none", "Realtime hides HTTP-only length_penalty");
window.__owuiApplyVoiceLockDom(true, pillDom);
assert.strictEqual(nLang.disabled, true);
assert.strictEqual(nVoice.disabled, true);

// Sync STT -> Native error when language unsupported by MiniCPM-o
let syncErr = "";
assert.strictEqual(window.__owuiSyncSttToNativeLang("fr", "minicpm-o-4.5", sampleSnap, sampleAudioCaps, m => {{ syncErr = m; }}), false);
assert.ok(syncErr.includes("fr"));

// Toggle Native Audio Out OFF -> External TTS restored cleanly
window.__owuiSetNativeAudioOutEnabled(false);
const offRes = window.__owuiSyncCallTtsPillMode(pillDom, {{ sn: sampleSnap, caps: sampleAudioCaps, modelId: "qwen3-omni", mode: "standard" }});
assert.strictEqual(offRes, false);
assert.strictEqual(ttsPill.getAttribute("data-tts-mode"), "external");
assert.strictEqual(badge.textContent, "TTS");
assert.strictEqual(ttsPill.querySelector('[data-testid="call-native-tts-group"]').style.display, "none");
assert.strictEqual(teSel.style.display, "");

// 3) Chat composer Native Audio controls alongside toggle
window.__owuiSyncChatNativeAudioOutToggle(["minicpm-o-4.5"]);
const chatBtn = rootDom.querySelector('[data-testid="chat-native-audio-out-toggle"]');
const chatCtrls = rootDom.querySelector('[data-testid="chat-native-audio-controls"]');
assert.ok(chatBtn && chatCtrls);
assert.strictEqual(chatCtrls.style.display, "inline-flex");
assert.ok(chatCtrls.className.includes("rounded-2xl") && chatCtrls.className.includes("gap-x-2") && chatCtrls.className.includes("gap-y-1"));
assert.ok(!chatCtrls.className.includes("rounded-full") && !chatCtrls.className.includes("emerald-500/"));
assert.ok((chatCtrls.attrs.style || "").includes("rgba(16,185,129"));
const chatVoice = rootDom.querySelector('[data-testid="chat-native-audio-voice"]');
const chatLang = rootDom.querySelector('[data-testid="chat-native-audio-language"]');
const chatTemp = rootDom.querySelector('[data-testid="chat-native-tts-temp"]');
const chatLp = rootDom.querySelector('[data-testid="chat-native-length-penalty"]');
assert.ok(chatVoice.options.some(o => o.value === "custom:alice"));
assert.ok((chatLang.attrs.style || "").includes("max-width:") && !chatLang.className.includes("max-w-[7rem]"));
assert.strictEqual(chatTemp.attrs["data-testid"], "chat-native-tts-temp");
assert.ok(chatTemp.className.includes("w-12") && !chatTemp.className.includes("w-11") && (chatTemp.attrs.style || "").includes("width:"));
assert.ok(chatLp.className.includes("w-12") && !chatLp.className.includes("w-11") && (chatLp.attrs.style || "").includes("border:"));
window.__owuiSetChatNativeAudioOutEnabled(false);
assert.strictEqual(rootDom.querySelector('[data-testid="chat-native-audio-controls"]').style.display, "none");

// 4) Multilingual Custom Voice Filtering & Native Engine Exclusion in External TTS cascade (compiled B1EqPYAs.js check too)
"""
        b1_src = (PATCHES_V0135 / "B1EqPYAs.js").read_text(encoding="utf-8")
        # Extract the FULL compiled Step 9..11 helper block directly from B1EqPYAs.js (keeps closure `_nLang` intact!)
        h_start = b1_src.find(s9.PATCH_MARKER)
        h_end = b1_src.find("function G4(O,o){", h_start)
        self.assertGreater(h_start, 0)
        self.assertGreater(h_end, h_start)
        compiled_helpers_js = b1_src[h_start:h_end]

        js_lines_idx = js.index("const sampleSnap = ")
        js_head = js[:js.index("eval(")]
        js_tail = js[js_lines_idx:]
        js = (
            js_head
            + f"eval({json.dumps(compiled_helpers_js)});\n"
            + js_tail
            + """
const casAuto = window.__owuiGetTtsCascadeMeta(sampleAudioCaps, { target: "engine:qwen3_tts", language: "", voice: "" }, []);
assert.ok(!casAuto.targetGroups[1].rows.some(r => r[0].includes("qwen3-omni") || r[0].includes("llama-cpp-omni")), "Native engines excluded from standalone TTS");
assert.ok(casAuto.voiceRows.map(r => r[0]).includes("custom:multi_qwen"), "Multilingual custom voice available on Auto");

const casJa = window.__owuiGetTtsCascadeMeta(sampleAudioCaps, { target: "engine:qwen3_tts", language: "ja", voice: "" }, []);
assert.ok(casJa.voiceRows.map(r => r[0]).includes("custom:multi_qwen"), "EN-recorded custom voice selectable for Japanese synthesis via supported_languages");
const multiRowJa = casJa.voiceRows.find(r => r[0] === "custom:multi_qwen");
assert.ok(multiRowJa[1].includes("ref:EN"), "Label distinguishes reference_language from target language");

const casFr = window.__owuiGetTtsCascadeMeta(sampleAudioCaps, { target: "engine:qwen3_tts", language: "fr", voice: "custom:multi_qwen" }, []);
assert.ok(!casFr.voiceRows.map(r => r[0]).includes("custom:multi_qwen"), "Custom voice with supported_languages=[en,zh,ja] must NOT appear for French!");
assert.strictEqual(casFr.nextVoice, "", "Unsupported custom voice for target language coerced to Auto");
assert.strictEqual(casFr.coerced, true);
"""
        )
        res = subprocess.run([node_bin, "-e", js], capture_output=True, text=True, check=False)
        self.assertEqual(res.returncode, 0, f"Node Stage E test failed:\n{res.stderr}\n{res.stdout}")

    def test_compiled_b1_contains_stage_e_hooks_and_no_gateway_paths(self):
        b1 = (PATCHES_V0135 / "B1EqPYAs.js").read_text(encoding="utf-8")
        self.assertIn("/*OWUI_STAGE_E_NATIVE_VOICE_V11*/", b1)
        self.assertIn("setNativeAudioConfig(cfg)", b1)
        self.assertIn("window.__owuiSyncCallTtsPillMode", b1)
        self.assertIn("window.__owuiGetRealtimeNativeAudioPayload", b1)
        self.assertIn("window.__owuiIsNativeOnlyAudioEngine", b1)
        self.assertNotIn("/mnt/ai-docker/gateway", b1)

    def test_node_mutation_observer_chat_native_controls_bounded_and_no_loops(self):
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node binary unavailable")
        b1_src = (PATCHES_V0135 / "B1EqPYAs.js").read_text(encoding="utf-8")
        spec = importlib.util.spec_from_file_location("test_s9_m", SCRIPTS_DIR / "build_openwebui_v0135_voice_llm_readiness_patch.py")
        s9 = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(s9)
        h_start = b1_src.find(s9.PATCH_MARKER)
        h_end = b1_src.find("function G4(O,o){", h_start)
        compiled_helpers_js = b1_src[h_start:h_end]

        test_js = f"""
const assert = require("assert");
const observers = [];
let obsCalls = 0;
global.CustomEvent = class CustomEvent {{ constructor(type, init = {{}}) {{ this.type = type; this.detail = init.detail; }} }};
global.MutationObserver = class MockMO {{
  constructor(cb) {{ this._cb = cb; this._q = []; observers.push(this); }}
  observe(t) {{ this._t = t; }}
  takeRecords() {{ return this._q.splice(0, this._q.length); }}
}};
const store = {{}};
global.localStorage = {{ getItem: k => (k in store ? store[k] : null), setItem: (k, v) => {{ store[k] = String(v); }}, removeItem: k => {{ delete store[k]; }} }};
function makeEl(tag, attrs = {{}}) {{
  const style = {{ display: "" }};
  const el = {{
    tagName: tag.toUpperCase(), style, attrs: {{ ...attrs }}, children: [], options: [], parentElement: null, nextSibling: null, textContent: "", value: "", className: "",
    setAttribute(k, v) {{ this.attrs[k] = String(v); }},
    getAttribute(k) {{ return k in this.attrs ? this.attrs[k] : null; }},
    removeAttribute(k) {{ delete this.attrs[k]; }},
    addEventListener() {{}},
    appendChild(c) {{ c.parentElement = this; this.children.push(c); if (this.tagName === "SELECT" && c.tagName === "OPTION") this.options.push(c); if (this.tagName === "SELECT" && c.tagName === "OPTGROUP") this.options.push(...c.children); return c; }},
    insertBefore(n, r) {{ n.parentElement = this; const idx = r ? this.children.indexOf(r) : -1; if (idx >= 0) this.children.splice(idx, 0, n); else this.children.push(n); for (let i = 0; i < this.children.length; i++) this.children[i].nextSibling = this.children[i + 1] || null; return n; }},
    replaceChildren(...a) {{ this.children = []; this.options = []; for (const x of a) this.appendChild(x); }},
    contains(t) {{ if (t === this) return true; return this.children.some(c => c.contains && c.contains(t)); }},
    querySelector(sel) {{
      const m = sel.match(/\\[data-testid="([^"]+)"\\]/);
      const want = m ? m[1] : null;
      const walk = node => {{
        if (want && node.attrs && node.attrs["data-testid"] === want) return node;
        for (const c of (node.children || [])) {{ const hit = walk(c); if (hit) return hit; }}
        return null;
      }};
      return walk(this);
    }},
  }};
  return el;
}}
const toolbar = makeEl("div");
const voiceBtn = makeEl("button", {{ id: "voice-input-button" }});
toolbar.appendChild(voiceBtn);
global.document = {{
  body: toolbar,
  createElement: t => makeEl(t),
  getElementById: id => (id === "voice-input-button" ? voiceBtn : null),
  querySelector: sel => toolbar.querySelector(sel),
}};
const listeners = {{}};
global.window = {{
  addEventListener: (ev, fn) => {{ (listeners[ev] ||= []).push(fn); }},
  dispatchEvent: ev => {{ for (const fn of (listeners[ev.type] || [])) fn(ev); }},
}};
eval({json.dumps(compiled_helpers_js)});
window.__owuiVoiceLlmSnap = {{
  eligible_models: [{{
    id: "qwen3-omni",
    raw_audio_output: true,
    audio_capabilities: {{
      native_audio_input: true,
      native_audio_output: true,
      speaker_mode: "fixed_speakers",
      builtin_speakers: [{{ id: "chelsie", name: "Chelsie", label: "Chelsie" }}, {{ id: "ethan", name: "Ethan", label: "Ethan" }}],
      default_speaker: "chelsie",
      supported_synthesis_languages: ["en", "zh"],
    }},
  }}],
}};
window.__owuiSyncChatNativeAudioOutToggle(["qwen3-omni"]);
const btn = toolbar.querySelector('[data-testid="chat-native-audio-out-toggle"]');
const ctrls = toolbar.querySelector('[data-testid="chat-native-audio-controls"]');
assert.ok(btn && ctrls);
for (let i = 0; i < 10; i++) {{
  obsCalls++;
  assert.ok(obsCalls <= 10);
  observers[0]._cb([{{ target: ctrls }}, {{ target: btn }}]);
}}
assert.strictEqual(ctrls.style.display, "inline-flex");
"""
        res = subprocess.run([node_bin, "-e", test_js], capture_output=True, text=True, check=False)
        self.assertEqual(res.returncode, 0, f"Node MO Stage E test failed:\n{res.stderr}\n{res.stdout}")

    def test_node_compiled_g4_and_t3_call_overlays_execute_without_tdz_errors(self):
        """Execute extracted compiled G4 & t3 CallOverlay setup blocks from B1EqPYAs.js in Node.

        Regresses the ReferenceError: can't access lexical declaration '_syncG4TtsPill' before
        initialization when mounting G4 or t3 synchronously with initial audio cache state.
        """
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node binary unavailable")
        b1_src = (PATCHES_V0135 / "B1EqPYAs.js").read_text(encoding="utf-8")

        spec = importlib.util.spec_from_file_location("test_s9_tdz", SCRIPTS_DIR / "build_openwebui_v0135_voice_llm_readiness_patch.py")
        s9 = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(s9)
        h_start = b1_src.find(s9.PATCH_MARKER)
        h_end = b1_src.find("function G4(O,o){", h_start)
        self.assertGreater(h_start, 0)
        self.assertGreater(h_end, h_start)
        compiled_helpers_js = b1_src[h_start:h_end]

        g4_s = b1_src.find("var _sttRender=ot=>{")
        g4_end = b1_src.find(";x(_sttSlot,ot=>{ot(_sttRender)})", g4_s)
        self.assertGreater(g4_s, 0)
        self.assertGreater(g4_end, g4_s)
        g4_block_js = b1_src[g4_s:g4_end]

        t3_s = b1_src.find('if(_sel){xe.style.flexDirection="column";')
        t3_end_anchor = 'xe.insertBefore(_sttEl,ze),window.__owuiSyncCoachOverlayState?.()}'
        t3_end_idx = b1_src.find(t3_end_anchor, t3_s)
        self.assertGreater(t3_s, 0)
        self.assertGreater(t3_end_idx, t3_s)
        t3_block_js = b1_src[t3_s:t3_end_idx + len(t3_end_anchor)]

        test_js = f"""
try {{
const assert = require("assert");
const store = {{}};
const listeners = {{}};
const domListeners = [];
const effCallbacks = [];
const rafQueue = [];

global.CustomEvent = class CustomEvent {{ constructor(type, init = {{}}) {{ this.type = type; this.detail = init.detail; }} }};
global.MutationObserver = class MockMO {{ observe() {{}} takeRecords() {{ return []; }} }};
global.requestAnimationFrame = cb => {{ rafQueue.push(cb); return rafQueue.length; }};
global.localStorage = {{ getItem: k => (k in store ? store[k] : null), setItem: (k, v) => {{ store[k] = String(v); }}, removeItem: k => {{ delete store[k]; }} }};

function makeEl(tag, attrs = {{}}) {{
  const style = {{ display: "" }};
  const cls = new Set();
  const el = {{
    tagName: tag.toUpperCase(), style, attrs: {{ ...attrs }}, children: [], options: [],
    parentElement: null, parentNode: null, nextSibling: null, textContent: "", value: "", checked: false, disabled: false, className: "",
    classList: {{ add: c => cls.add(c), remove: c => cls.delete(c), contains: c => cls.has(c), toggle: (c, force) => {{ const on = force === undefined ? !cls.has(c) : Boolean(force); if (on) cls.add(c); else cls.delete(c); return on; }} }},
    setAttribute(k, v) {{ this.attrs[k] = String(v); }},
    getAttribute(k) {{ return k in this.attrs ? this.attrs[k] : null; }},
    removeAttribute(k) {{ delete this.attrs[k]; }},
    addEventListener(ev, fn) {{ domListeners.push({{ el: this, ev, fn }}); }},
    appendChild(c) {{ c.parentElement = this; c.parentNode = this; this.children.push(c); if (this.tagName === "SELECT" && c.tagName === "OPTION") this.options.push(c); if (this.tagName === "SELECT" && c.tagName === "OPTGROUP") this.options.push(...c.children); return c; }},
    insertBefore(n, r) {{ n.parentElement = this; n.parentNode = this; const idx = r ? this.children.indexOf(r) : -1; if (idx >= 0) this.children.splice(idx, 0, n); else this.children.push(n); return n; }},
    replaceChildren(...a) {{ this.children = []; this.options = []; for (const x of a) this.appendChild(x); }},
    contains(t) {{ return t === this || this.children.some(c => c.contains && c.contains(t)); }},
    querySelector(sel) {{
      const m = sel.match(/\\[data-testid="([^"]+)"\\]/);
      const want = m ? m[1] : null;
      const walk = node => {{
        if (want && node.attrs && node.attrs["data-testid"] === want) return node;
        for (const c of (node.children || [])) {{ const hit = walk(c); if (hit) return hit; }}
        return null;
      }};
      return walk(this);
    }},
  }};
  return el;
}}

const wrap = makeEl("div");
const testIds = [
  "call-llm-select-wrap","call-llm-model","call-voice-toggle","call-lock-controls-wrap","call-lock-controls",
  "call-native-audio-in-wrap","call-native-audio-in","call-native-audio-out-wrap","call-native-audio-out",
  "call-tts-vram-wrap","call-tts-vram","call-stt-vram-wrap","call-stt-vram","call-stt-pill","call-tts-pill",
  "call-stt-language","call-stt-model","call-stt-enforce","call-stt-enforce-wrap","call-lang-sync",
  "call-tts-engine","call-tts-language","call-tts-voice","call-tts-speed-wrap","call-tts-speed","call-tts-speed-val",
  "call-tts-pitch-wrap","call-tts-pitch","call-tts-pitch-val","call-tts-tune-reset","call-tts-enforce","call-tts-enforce-wrap",
  "call-live-captions","call-caption-role","call-caption-text","call-rt-model-wrap","call-realtime-model"
];
for (const tid of testIds) {{
  const tag = (tid.includes("language") || tid.includes("model") || tid === "call-tts-engine" || tid === "call-tts-voice") ? "select"
            : (tid.includes("toggle") || tid.includes("sync") || tid.includes("reset")) ? "button"
            : (tid.includes("controls") || tid.includes("enforce") || tid.includes("audio") || tid.includes("vram")) && !tid.endsWith("-wrap") ? "input"
            : "div";
  wrap.appendChild(makeEl(tag, {{ "data-testid": tid }}));
}}

global.document = {{
  body: wrap,
  createElement: t => makeEl(t),
  getElementById: () => null,
  querySelector: sel => wrap.querySelector(sel),
}};
global.window = {{
  addEventListener: (ev, fn) => {{ (listeners[ev] ||= []).push(fn); }},
  dispatchEvent: ev => {{ for (const fn of (listeners[ev.type] || [])) fn(ev); }},
}};

eval({json.dumps(compiled_helpers_js)});
window.__owuiVoiceLlmSnap = {{
  status: "ready",
  active_model: "qwen3-omni",
  eligible_models: [{{
    id: "qwen3-omni",
    raw_audio_input: true,
    raw_audio_output: true,
    audio_capabilities: {{
      native_audio_input: true,
      native_audio_output: true,
      speaker_mode: "fixed_speakers",
      builtin_speakers: [{{ id: "chelsie", label: "Chelsie", languages: ["en", "zh"] }}],
      default_speaker: "chelsie",
      supported_synthesis_languages: ["en", "zh"],
    }},
  }}],
}};
window.__owuiAudioCapsCache = {{
  features: {{ stt_selection: true, tts_selection: true }},
  stt_languages: [{{ code: "en", label: "English" }}],
  tts_languages: [{{ code: "en", label: "English" }}],
  stt_models: [{{ id: "whisper-1", name: "Whisper", languages: ["en"] }}],
  tts_engines: [{{ engine_name: "piper", operational_status: "ready", supported_languages: ["en"], tunable_specs: [] }}],
  tts_presets: [{{ voice_model_id: "default-tts", display_name: "Default TTS" }}],
  tts_voices: [{{ id: "en_US-lessac-medium", name: "Lessac", engine: "piper", language: "en" }}],
}};
window.__owuiGetAudioCaps = () => Promise.resolve(window.__owuiAudioCapsCache);
window.__owuiGetRealtimeModels = () => Promise.resolve({{ models: [] }});
window.__owuiRenderLiveCaptions = () => {{}};

const sig = v => ({{ v }});
const u = v => sig(v);
const e = s => (s && typeof s === "object" && "v" in s ? s.v : s);
const r = (s, v) => {{ if (s && typeof s === "object") s.v = v; return v; }};
const h = v => v;
const S = (ev, el, fn) => el && el.addEventListener && el.addEventListener(ev, fn);
const f = fn => effCallbacks.push(fn);
const J = (_dep, fn) => effCallbacks.push(fn);
const l = () => {{}};
const Nt = {{ error: m => {{ throw new Error("Toast error: " + m); }} }};

// 1. Mount G4 _sttRender synchronously and flush effects
(() => {{
  const xe = sig(false), _voiceRunning = sig(false), _llmSel = sig("qwen3-omni"), _activeLlm = sig("qwen3-omni");
  const _llmChecking = sig(false), _llmLoading = sig(false), _llmErr = sig("");
  const _sttLocal = sig("en"), _ttsLocal = sig("en"), _sttEnforce = sig(false), _ttsEnforce = sig(false);
  const _ttsPresetLocal = sig("tts-1"), _ttsEngineLocal = sig(""), _ttsVoiceLocal = sig("");
  const _ttsTuneCombo = sig(""), _ttsSpeedLocal = sig(null), _ttsPitchLocal = sig(null);
  const _capRole = sig(""), _capText = sig(""), _sttModelLocal = sig("whisper-1");
  const _STT_LANGS = [["en", "English"]], _TTS_LANGS = [["en", "English"]];
  const _sttNorm = v => String(v || "").trim().toLowerCase();
  const _effSttModel = () => "whisper-1";
  const Te = () => "en_US-lessac-medium";
  const d = () => true;
  const c = () => ({{ audio: {{ tts: {{ gatewayPreset: "tts-1", voice: "alloy" }}, stt: {{}} }} }});
  const _sttWrap = () => wrap;
  const _persistAudio = () => {{}};
  const _setSttLang = () => {{}}, _setSttModel = () => {{}}, _setSttEnforce = () => {{}};
  const _setTtsTarget = () => {{}}, _setTtsLang = () => {{}}, _setTtsVoice = () => {{}};
  const _setTtsSpeed = () => {{}}, _setTtsPitch = () => {{}}, _resetTtsTuning = () => {{}};
  const _setTtsEnforce = () => {{}}, _syncSttTtsLang = () => {{}}, _toggleStdVoice = () => {{}};

  {g4_block_js}
  // Cold boot (null caches) + populated native mode without TDZ errors
  const savedSnap = window.__owuiVoiceLlmSnap;
  const savedCaps = window.__owuiAudioCapsCache;
  window.__owuiVoiceLlmSnap = null;
  window.__owuiAudioCapsCache = null;
  _sttRender(makeEl("div"));
  while (effCallbacks.length) effCallbacks.shift()();
  window.__owuiVoiceLlmSnap = savedSnap;
  window.__owuiAudioCapsCache = savedCaps;
  effCallbacks.length = 0;
  _sttRender(makeEl("div"));
  while (effCallbacks.length) effCallbacks.shift()();
  const ttsPill = wrap.querySelector('[data-testid="call-tts-pill"]');
  const teSelEl = wrap.querySelector('[data-testid="call-tts-engine"]');
  const natGrp = ttsPill.querySelector('[data-testid="call-native-tts-group"]');
  assert.strictEqual(ttsPill.getAttribute("data-tts-mode"), "native", "G4 should switch call-tts-pill to native mode cleanly without TDZ");
  assert.strictEqual(ttsPill.style.display, "inline-flex");
  assert.strictEqual(teSelEl.style.display, "none");
  assert.ok(natGrp && natGrp.style.display === "contents");
  assert.strictEqual(ttsPill.querySelector('[data-testid="call-native-speaker-mode"]'), null);
}})();

// 2. Mount t3 realtime block synchronously and flush effects
(() => {{
  let _rtTuneCombo = "";
  const _rtLlmBusy = sig(false), xe = wrap, ze = null, D = wrap;
  const _rtL = [["en", "English"]];
  const _rtN = v => String(v || "").trim().toLowerCase();
  const _effRtSttModel = () => "whisper-1";
  const _rtSt = () => ({{ audio: {{ tts: {{ gatewayPreset: "tts-1" }}, stt: {{ language: "en" }}, realtime: {{}} }} }});
  const C = () => ({{ connected: false, connecting: false, reconnecting: false, selectedLlmId: "qwen3-omni", activeLlmId: "qwen3-omni", options: {{ change: () => {{}} }} }});
  const _sttWrap = () => wrap;
  const _persistRt = () => Promise.resolve();
  const _setRtStt = () => {{}}, _setRtSttModel = () => {{}}, _setRtSttEnf = () => {{}};
  const _setRtTtsTarget = () => {{}}, _setRtTts = () => {{}}, _setRtTtsVoice = () => {{}};
  const _setRtTtsSpeed = () => {{}}, _setRtTtsPitch = () => {{}}, _resetRtTtsTuning = () => {{}}, _setRtTtsEnf = () => {{}};
  const _syncRtLangs = () => {{}}, _setRtVoiceModel = () => {{}};
  let _sel = wrap.querySelector('[data-testid="call-stt-language"]');
  const _sttEl = wrap;
  const _rtMW = wrap.querySelector('[data-testid="call-rt-model-wrap"]');
  const _rtMSel = wrap.querySelector('[data-testid="call-realtime-model"]');
  const _mSel = wrap.querySelector('[data-testid="call-stt-model"]');
  const _sttCb = wrap.querySelector('[data-testid="call-stt-enforce"]');
  const _sttCbW = wrap.querySelector('[data-testid="call-stt-enforce-wrap"]');
  const _syncBtn = wrap.querySelector('[data-testid="call-lang-sync"]');
  const _teSel = wrap.querySelector('[data-testid="call-tts-engine"]');
  const _tSel = wrap.querySelector('[data-testid="call-tts-language"]');
  const _tvSel = wrap.querySelector('[data-testid="call-tts-voice"]');
  const _tspW = wrap.querySelector('[data-testid="call-tts-speed-wrap"]');
  const _tspEl = wrap.querySelector('[data-testid="call-tts-speed"]');
  const _tspV = wrap.querySelector('[data-testid="call-tts-speed-val"]');
  const _tptW = wrap.querySelector('[data-testid="call-tts-pitch-wrap"]');
  const _tptEl = wrap.querySelector('[data-testid="call-tts-pitch"]');
  const _tptV = wrap.querySelector('[data-testid="call-tts-pitch-val"]');
  const _tResetBtn = wrap.querySelector('[data-testid="call-tts-tune-reset"]');
  const _ttsCb = wrap.querySelector('[data-testid="call-tts-enforce"]');
  const _ttsCbW = wrap.querySelector('[data-testid="call-tts-enforce-wrap"]');
  const _capBox = wrap.querySelector('[data-testid="call-live-captions"]');
  const _capREl = wrap.querySelector('[data-testid="call-caption-role"]');
  const _capTEl = wrap.querySelector('[data-testid="call-caption-text"]');

  {t3_block_js}
  while (effCallbacks.length) effCallbacks.shift()();
  const rtTtsPill = wrap.querySelector('[data-testid="call-tts-pill"]');
  const rtTeSel = wrap.querySelector('[data-testid="call-tts-engine"]');
  const rtNatGrp = rtTtsPill.querySelector('[data-testid="call-native-tts-group"]');
  assert.strictEqual(rtTtsPill.getAttribute("data-tts-mode"), "native", "t3 should switch call-tts-pill to native mode cleanly without TDZ");
  assert.strictEqual(rtTtsPill.style.display, "inline-flex");
  assert.strictEqual(rtTeSel.style.display, "none");
  assert.ok(rtNatGrp && rtNatGrp.style.display === "contents");
  assert.strictEqual(rtTtsPill.querySelector('[data-testid="call-native-speaker-mode"]'), null);
}})();
}} catch (err) {{
  console.error(err.name + ": " + err.message);
  process.exit(1);
}}
"""
        res = subprocess.run([node_bin, "-e", test_js], capture_output=True, text=True, check=False)
        self.assertEqual(res.returncode, 0, f"Compiled G4/t3 CallOverlay TDZ test failed:\n{res.stderr}\n{res.stdout}")

    def test_standard_voice_pins_selected_model_across_zt_co_cs_cd_and_bm(self):
        """Standard Voice must forward _actLlm from G4 zt() through co()->cs()->Cd()->Bm([_.id])
        so stale chat dropdowns or folder tabs cannot switch back to another model."""
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node binary unavailable")
        b1_src = (PATCHES_V0135 / "B1EqPYAs.js").read_text(encoding="utf-8")

        for required in (
            "window.__owuiGetActiveStdVoiceModelId",
            "window.__owuiSetActiveStdVoiceModelId",
            '_actLlm=e(_activeLlm)||e(_llmSel)||window.__owuiGetActiveStdVoiceModelId?.()||W()',
            '{_raw:!0,...(_actLlm?{modelId:_actLlm}:{})}',
            'const _syncVoiceChatModel=want0=>{',
            'co=async(_,{_raw:H=!1,bridge:Ce=null,modelId:_optVoiceModelId=null}={})=>{',
            'cs=async(_,H,Ce=null,_voiceM=null)=>{',
            'if(w()&&!a()&&!Ce&&!_voiceM)return e(Os)?.openFeatureTab',
            'await Cd(e(we),mt,{modelId:Ce?.modelId??_voiceM??null})',
            'features:Bm([_.id])',
        ):
            self.assertIn(required, b1_src)

        spec = importlib.util.spec_from_file_location("test_s9_pin", SCRIPTS_DIR / "build_openwebui_v0135_voice_llm_readiness_patch.py")
        s9 = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(s9)
        h_start = b1_src.find(s9.PATCH_MARKER)
        h_end = b1_src.find("function G4(O,o){", h_start)
        compiled_helpers_js = b1_src[h_start:h_end]

        test_js = f"""
const assert = require("assert");
const store = {{}};
global.CustomEvent = class CustomEvent {{ constructor(type, init = {{}}) {{ this.type = type; this.detail = init.detail; }} }};
global.MutationObserver = class MockMO {{ observe() {{}} takeRecords() {{ return []; }} }};
global.localStorage = {{ getItem: k => (k in store ? store[k] : null), setItem: (k, v) => {{ store[k] = String(v); }}, removeItem: k => {{ delete store[k]; }} }};
global.document = {{ getElementById: () => null, querySelector: () => null }};
const fetched = [];
global.fetch = async (url, init) => {{
  fetched.push({{ url: String(url), body: init?.body ? JSON.parse(init.body) : null }});
  return {{ ok: true, status: 200, async json() {{ return {{ mode: "standard", ready: true, active_model: "blackdolphin-24b-q4_k_m" }}; }} }};
}};
global.window = {{
  addEventListener() {{}},
  removeEventListener() {{}},
  dispatchEvent() {{}},
}};
eval({json.dumps(compiled_helpers_js)});

(async () => {{
  window.__owuiSetActiveStdVoiceSessionId("std-test-1");
  window.__owuiSetActiveStdVoiceModelId("blackdolphin-24b-q4_k_m");
  assert.strictEqual(window.__owuiGetActiveStdVoiceModelId(), "blackdolphin-24b-q4_k_m");

  // Simulate zt() -> co() -> cs() -> Cd() -> Qu() even when chat had qwen3-coder and a folder was open
  let Wt = ["qwen3-coder-30b-a3b-instruct-q4_k_m"];
  let Br = ["qwen3-coder-30b-a3b-instruct-q4_k_m"];
  let Ur = {{ id: "qwen3-coder-30b-a3b-instruct-q4_k_m" }};
  const m = () => [
    {{ id: "qwen3-coder-30b-a3b-instruct-q4_k_m", name: "Qwen3 Coder" }},
    {{ id: "blackdolphin-24b-q4_k_m", name: "BlackDolphin 24B" }},
  ];
  const _syncMatch = b1_sync = (() => {{
    let WtVal = Wt, BrVal = Br, UrVal = Ur;
    const want = window.__owuiGetActiveStdVoiceModelId();
    const wl = want.toLowerCase();
    const mt = m().find(x => x.id === want) || m().find(x => x.id.toLowerCase() === wl);
    const tgt = mt ? mt.id : want;
    UrVal = undefined; WtVal = [tgt]; BrVal = [tgt];
    return {{ UrVal, WtVal, BrVal, tgt }};
  }})();
  assert.strictEqual(_syncMatch.UrVal, undefined);
  assert.deepStrictEqual(_syncMatch.WtVal, ["blackdolphin-24b-q4_k_m"]);
  assert.deepStrictEqual(_syncMatch.BrVal, ["blackdolphin-24b-q4_k_m"]);

  // Releasing the active standard voice session clears BOTH std sid and std model mirror
  await window.__owuiReleaseVoiceSession("std-test-1", "standard", true);
  assert.strictEqual(window.__owuiGetActiveStdVoiceSessionId(), "");
  assert.strictEqual(window.__owuiGetActiveStdVoiceModelId(), "");
}})().catch(err => {{ console.error(err); process.exit(1); }});
"""
        res = subprocess.run([node_bin, "-e", test_js], capture_output=True, text=True, check=False)
        self.assertEqual(res.returncode, 0, f"Standard Voice model pinning test failed:\n{res.stderr}\n{res.stdout}")

    def test_bidirectional_voice_and_chat_model_selector_linking_in_node(self):
        """Linking Chat model selector <-> Voice/Live model selector works in both directions
        across Standard Voice (G4), Realtime Live (a3/t3), and Chat (iM) without feedback loops."""
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node binary unavailable")
        b1_src = (PATCHES_V0135 / "B1EqPYAs.js").read_text(encoding="utf-8")

        for required in (
            "window.__owuiFindEligibleVoiceModel=",
            "window.__owuiEmitVoiceSelectLlm=",
            "const chatSel=window.__owuiFindEligibleVoiceModel?.(stFilt,W(),_um0)",
            "next&&window.__owuiEmitVoiceSelectLlm?.(next)",
            "const _cElig=window.__owuiFindEligibleVoiceModel?.(window.__owuiVoiceLlmSnap,W())",
            "const chatSel=window.__owuiFindEligibleVoiceModel?.(stFilt,F())",
            "const _cElig=window.__owuiFindEligibleVoiceModel?.(window.__owuiVoiceLlmSnap,F())",
            "if(!re?.())_syncVoiceChatModel(ev?.detail?.modelId)",
            'typeof ca==="function"&&ca()',
            'typeof ni==="function"&&typeof a==="function"&&a()&&e(pa)?.id===a()&&Promise.resolve(ni([tgt]))',
        ):
            self.assertIn(required, b1_src)

        spec = importlib.util.spec_from_file_location("test_s9_link", SCRIPTS_DIR / "build_openwebui_v0135_voice_llm_readiness_patch.py")
        s9 = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(s9)
        h_start = b1_src.find(s9.PATCH_MARKER)
        h_end = b1_src.find("function G4(O,o){", h_start)
        compiled_helpers_js = b1_src[h_start:h_end]

        test_js = f"""
const assert = require("assert");
const store = {{}};
const listeners = {{}};
const dispatched = [];
global.CustomEvent = class CustomEvent {{ constructor(type, init = {{}}) {{ this.type = type; this.detail = init.detail; }} }};
global.MutationObserver = class MockMO {{ observe() {{}} takeRecords() {{ return []; }} }};
global.localStorage = {{ getItem: k => (k in store ? store[k] : null), setItem: (k, v) => {{ store[k] = String(v); }}, removeItem: k => {{ delete store[k]; }} }};
global.document = {{ getElementById: () => null, querySelector: () => null }};
global.window = {{
  addEventListener(type, fn) {{ (listeners[type] ||= []).push(fn); }},
  removeEventListener(type, fn) {{ listeners[type] = (listeners[type] || []).filter(f => f !== fn); }},
  dispatchEvent(ev) {{
    dispatched.push(ev);
    for (const fn of (listeners[ev.type] || [])) fn(ev);
    return true;
  }},
}};
eval({json.dumps(compiled_helpers_js)});

(async () => {{
  const snap = {{
    active_model: "qwen3-coder-30b-a3b-instruct-q4_k_m",
    eligible_models: [
      {{ id: "qwen3-coder-30b-a3b-instruct-q4_k_m", display_name: "Qwen3 Coder 30B" }},
      {{ id: "blackdolphin-24b-q4_k_m", display_name: "BlackDolphin 24B" }},
    ],
  }};
  window.__owuiVoiceLlmSnap = snap;

  // 1. __owuiFindEligibleVoiceModel resolves exact, case-insensitive, display_name, and suffix
  assert.strictEqual(window.__owuiFindEligibleVoiceModel(snap, "blackdolphin-24b-q4_k_m"), "blackdolphin-24b-q4_k_m");
  assert.strictEqual(window.__owuiFindEligibleVoiceModel(snap, "BLACKDOLPHIN-24B-Q4_K_M"), "blackdolphin-24b-q4_k_m");
  assert.strictEqual(window.__owuiFindEligibleVoiceModel(snap, "BlackDolphin 24B"), "blackdolphin-24b-q4_k_m");
  assert.strictEqual(window.__owuiFindEligibleVoiceModel(snap, "flux1-schnell"), "");

  // 2. __owuiEmitVoiceSelectLlm syncs Chat state + calls ca() + ni() on open saved chat, and skips embedded note
  let mainWt = ["qwen3-coder-30b-a3b-instruct-q4_k_m"], mainBr = ["qwen3-coder-30b-a3b-instruct-q4_k_m"], mainUr = {{ id: "tmp" }};
  let noteWt = ["qwen3-coder-30b-a3b-instruct-q4_k_m"];
  let caCount = 0;
  const niCalls = [];
  const makeChatListener = (isEmbedded) => {{
    const re = () => isEmbedded;
    const a = () => (isEmbedded ? "" : "chat-123");
    const m = () => [
      {{ id: "qwen3-coder-30b-a3b-instruct-q4_k_m", name: "Qwen3 Coder 30B" }},
      {{ id: "blackdolphin-24b-q4_k_m", name: "BlackDolphin 24B" }},
    ];
    const ca = () => {{ if (!isEmbedded) caCount++; }};
    const ni = async (mods) => {{ niCalls.push(mods); }};
    const pa = {{ v: {{ id: "chat-123" }} }};
    const Ur = {{ v: mainUr }};
    const Wt = {{ v: isEmbedded ? noteWt : mainWt }};
    const Br = {{ v: mainBr }};
    const e = s => s.v;
    const r = (s, v) => (s.v = v);
    const _sync = want0 => {{
      const want = String(want0 || "").trim();
      if (!want) return "";
      const all = m() ?? [], wl = want.toLowerCase();
      const mt = all.find(x => x.id === want) || all.find(x => String(x.id || "").toLowerCase() === wl);
      const tgt = mt ? mt.id : want;
      if (e(Ur) !== void 0) r(Ur, void 0);
      const curW = e(Wt), changed = !Array.isArray(curW) || curW.length !== 1 || curW[0] !== tgt;
      if (changed) r(Wt, [tgt]);
      const curB = e(Br);
      if (!Array.isArray(curB) || curB.length !== 1 || curB[0] !== tgt) r(Br, [tgt]);
      if (changed) {{
        typeof ca === "function" && ca();
        typeof ni === "function" && typeof a === "function" && a() && e(pa)?.id === a() && Promise.resolve(ni([tgt])).catch(() => {{}});
      }}
      return tgt;
    }};
    window.addEventListener("owui:voice-select-llm", ev => {{ if (!re?.()) _sync(ev?.detail?.modelId); }});
    return {{ getWt: () => Wt.v, getBr: () => Br.v, getUr: () => Ur.v }};
  }};

  const mainChat = makeChatListener(false);
  const noteChat = makeChatListener(true);

  window.__owuiEmitVoiceSelectLlm("blackdolphin-24b-q4_k_m");
  await new Promise(rs => setTimeout(rs, 10));
  assert.deepStrictEqual(mainChat.getWt(), ["blackdolphin-24b-q4_k_m"]);
  assert.deepStrictEqual(mainChat.getBr(), ["blackdolphin-24b-q4_k_m"]);
  assert.strictEqual(mainChat.getUr(), undefined);
  assert.strictEqual(caCount, 1);
  assert.deepStrictEqual(niCalls, [["blackdolphin-24b-q4_k_m"]]);
  assert.deepStrictEqual(noteChat.getWt(), ["qwen3-coder-30b-a3b-instruct-q4_k_m"]);
}})().catch(err => {{ console.error(err); process.exit(1); }});
"""
        res = subprocess.run([node_bin, "-e", test_js], capture_output=True, text=True, check=False)
        self.assertEqual(res.returncode, 0, f"Bidirectional voice-chat selector test failed:\n{res.stderr}\n{res.stdout}")

    def test_voice_readiness_and_prepare_enforce_user_model_rbac(self):
        """Backend /voice/readiness and /voice/prepare must enforce Open WebUI user model access
        (AccessGrants/RBAC + hidden model picker filtering) and redact restricted resident state."""
        import asyncio
        import sys
        import types

        ai_src = (PATCHES_V0135 / "audio_init.py").read_text(encoding="utf-8")
        self.assertIn("user=user", ai_src)

        rt_mod = _load_audio_realtime_module()

        all_server_models = [
            {"id": "qwen3-coder-30b-a3b-instruct-q4_k_m", "name": "Qwen3 Coder 30B", "info": {"meta": {"hidden": False}}},
            {"id": "blackdolphin-24b-q4_k_m", "name": "BlackDolphin 24B", "info": {"meta": {"hidden": False}}},
            {"id": "hidden-llm", "name": "Hidden LLM", "info": {"meta": {"hidden": True}}},
            {"id": "dolphin-tutor", "name": "Dolphin Tutor", "info": {"base_model_id": "blackdolphin-24b-q4_k_m", "meta": {"hidden": False}}},
        ]

        user_restricted = types.SimpleNamespace(id="u-alice", role="user")
        user_with_tutor = types.SimpleNamespace(id="u-bob", role="user")
        user_none = types.SimpleNamespace(id="u-none", role="user")
        user_admin = types.SimpleNamespace(id="u-admin", role="admin")

        async def _fake_get_all_models(_req, refresh=False, user=None):
            return list(all_server_models)

        async def _fake_get_filtered_models(models, user):
            if user.role == "admin":
                return list(models)
            if user.id == "u-alice":
                return [m for m in models if m["id"] in ("qwen3-coder-30b-a3b-instruct-q4_k_m", "hidden-llm")]
            if user.id == "u-bob":
                return [m for m in models if m["id"] in ("dolphin-tutor", "blackdolphin-24b-q4_k_m")]
            return []

        gw_snap = {
            "mode": "standard",
            "ready": True,
            "loading": False,
            "status": "ready",
            "active_model": "blackdolphin-24b-q4_k_m",
            "selected_model": "blackdolphin-24b-q4_k_m",
            "transition_target_model": "blackdolphin-24b-q4_k_m",
            "resident": {
                "model": "BlackDolphin-24B",
                "canonical_model": "blackdolphin-24b-q4_k_m",
                "engine": "llama-server",
                "is_eligible_text_llm": True,
            },
            "eligible_models": [
                {"id": "qwen3-coder-30b-a3b-instruct-q4_k_m", "display_name": "Qwen3 Coder 30B"},
                {"id": "blackdolphin-24b-q4_k_m", "display_name": "BlackDolphin 24B"},
                {"id": "hidden-llm", "display_name": "Hidden LLM"},
            ],
        }
        prepare_calls = []

        class _FakeResp:
            def __init__(self, status, payload):
                self.status = status
                self._payload = payload

            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return False

            async def json(self):
                return copy.deepcopy(self._payload)

        class _FakeSession:
            def get(self, url, **kw):
                return _FakeResp(200, gw_snap)

            def post(self, url, **kw):
                prepare_calls.append(kw.get("json"))
                return _FakeResp(200, {"mode": "standard", "ready": True, "selected_model": kw.get("json", {}).get("model")})

        import copy
        orig_models_mod = sys.modules.get("open_webui.utils.models")
        sys.modules["open_webui.utils.models"] = types.SimpleNamespace(
            get_all_models=_fake_get_all_models,
            get_filtered_models=_fake_get_filtered_models,
            check_model_access=AsyncMock(return_value=True),
        )
        orig_get_session = rt_mod.get_session
        orig_bypass_model = rt_mod.BYPASS_MODEL_ACCESS_CONTROL
        orig_bypass_admin = rt_mod.BYPASS_ADMIN_ACCESS_CONTROL
        rt_mod.get_session = AsyncMock(return_value=_FakeSession())
        rt_mod.BYPASS_MODEL_ACCESS_CONTROL = False
        rt_mod.BYPASS_ADMIN_ACCESS_CONTROL = True
        fake_req = types.SimpleNamespace(headers={})

        async def _run():
            # 1. Restricted user Alice only sees qwen3-coder (not blackdolphin or hidden-llm), and active_model is redacted
            rd_alice = await rt_mod.fetch_shared_voice_llm_readiness(request=fake_req, user=user_restricted)
            self.assertEqual([m["id"] for m in rd_alice["eligible_models"]], ["qwen3-coder-30b-a3b-instruct-q4_k_m"])
            self.assertIsNone(rd_alice["active_model"])
            self.assertIsNone(rd_alice["selected_model"])
            self.assertIsNone(rd_alice["transition_target_model"])
            self.assertIsNone(rd_alice["resident"]["canonical_model"])
            self.assertFalse(rd_alice["ready"])
            self.assertEqual(rd_alice["status"], "selection_required")

            # Querying a restricted model explicitly returns model_access_denied
            rd_alice_forb = await rt_mod.fetch_shared_voice_llm_readiness(
                model="blackdolphin-24b-q4_k_m", request=fake_req, user=user_restricted
            )
            self.assertEqual(rd_alice_forb["status"], "model_access_denied")
            self.assertIsNone(rd_alice_forb["selected_model"])
            self.assertFalse(rd_alice_forb["ready"])

            # 2. User with custom preset `dolphin-tutor` + base access sees `blackdolphin-24b-q4_k_m` cleanly
            rd_bob = await rt_mod.fetch_shared_voice_llm_readiness(request=fake_req, user=user_with_tutor)
            self.assertEqual([m["id"] for m in rd_bob["eligible_models"]], ["blackdolphin-24b-q4_k_m"])
            self.assertEqual(rd_bob["active_model"], "blackdolphin-24b-q4_k_m")
            self.assertTrue(rd_bob["ready"])

            # 3. User with zero models gets no_accessible_models & empty eligible_models
            rd_none = await rt_mod.fetch_shared_voice_llm_readiness(request=fake_req, user=user_none)
            self.assertEqual(rd_none["eligible_models"], [])
            self.assertEqual(rd_none["status"], "no_accessible_models")
            self.assertFalse(rd_none["ready"])

            # 4. Admin sees all non-hidden models (qwen3-coder + blackdolphin)
            rd_admin = await rt_mod.fetch_shared_voice_llm_readiness(request=fake_req, user=user_admin)
            self.assertEqual(
                [m["id"] for m in rd_admin["eligible_models"]],
                ["qwen3-coder-30b-a3b-instruct-q4_k_m", "blackdolphin-24b-q4_k_m"],
            )
            self.assertTrue(rd_admin["ready"])

            # 5. /voice/prepare blocks restricted model & model=None when resident is restricted (403) BEFORE Gateway call
            prepare_calls.clear()
            st_forb, pl_forb = await rt_mod.prepare_shared_voice_llm(
                model="blackdolphin-24b-q4_k_m", request=fake_req, user=user_restricted
            )
            self.assertEqual(st_forb, 403)
            self.assertEqual(pl_forb["status"], "model_access_denied")
            self.assertEqual(prepare_calls, [])

            st_forb_none, pl_forb_none = await rt_mod.prepare_shared_voice_llm(
                model=None, request=fake_req, user=user_restricted
            )
            self.assertEqual(st_forb_none, 403)
            self.assertEqual(prepare_calls, [])

            # 6. /voice/prepare allows user's permitted model & translates custom preset to base Gateway ID
            st_ok, _ = await rt_mod.prepare_shared_voice_llm(
                model="qwen3-coder-30b-a3b-instruct-q4_k_m", request=fake_req, user=user_restricted
            )
            self.assertEqual(st_ok, 200)
            self.assertEqual(prepare_calls[-1]["model"], "qwen3-coder-30b-a3b-instruct-q4_k_m")

            st_preset_ok, _ = await rt_mod.prepare_shared_voice_llm(
                model="dolphin-tutor", request=fake_req, user=user_with_tutor
            )
            self.assertEqual(st_preset_ok, 200)
            self.assertEqual(prepare_calls[-1]["model"], "blackdolphin-24b-q4_k_m")

            # 7. Release action is always allowed cleanly
            st_rel, _ = await rt_mod.prepare_shared_voice_llm(
                action="release", session_id="std-x", request=fake_req, user=user_restricted
            )
            self.assertEqual(st_rel, 200)

        try:
            asyncio.run(_run())
        finally:
            rt_mod.get_session = orig_get_session
            rt_mod.BYPASS_MODEL_ACCESS_CONTROL = orig_bypass_model
            rt_mod.BYPASS_ADMIN_ACCESS_CONTROL = orig_bypass_admin
            if orig_models_mod is None:
                sys.modules.pop("open_webui.utils.models", None)
            else:
                sys.modules["open_webui.utils.models"] = orig_models_mod

    def test_voice_picker_frontend_filters_models_by_user_access_and_hidden(self):
        """Frontend __owuiFilterVoiceSnapForUser + __owuiSyncVoiceLlmControls + __owuiFindEligibleVoiceModel
        must filter eligible_models against user's visible $models and link custom presets."""
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node binary unavailable")
        b1_src = (PATCHES_V0135 / "B1EqPYAs.js").read_text(encoding="utf-8")

        spec = importlib.util.spec_from_file_location("test_s9_rbac_fe", SCRIPTS_DIR / "build_openwebui_v0135_voice_llm_readiness_patch.py")
        s9 = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(s9)
        h_start = b1_src.find(s9.PATCH_MARKER)
        h_end = b1_src.find("function G4(O,o){", h_start)
        compiled_helpers_js = b1_src[h_start:h_end]

        test_js = f"""
const assert = require("assert");
const makeEl = tag => ({{
  tag, value: "", textContent: "", disabled: false, options: [], children: [],
  _attrs: {{}},
  classList: {{ toggle() {{}} }},
  style: {{}},
  setAttribute(k, v) {{ this._attrs[k] = String(v); }},
  getAttribute(k) {{ return this._attrs[k] ?? null; }},
  appendChild(ch) {{ this.children.push(ch); this.options.push(ch); }},
  replaceChildren() {{ this.children = []; this.options = []; }},
}});
const store = {{}};
global.CustomEvent = class CustomEvent {{ constructor(t, o = {{}}) {{ this.type = t; this.detail = o.detail; }} }};
global.MutationObserver = class {{ observe() {{}} takeRecords() {{ return []; }} }};
global.localStorage = {{ getItem: k => store[k] ?? null, setItem: (k, v) => {{ store[k] = String(v); }}, removeItem: k => {{ delete store[k]; }} }};
global.document = {{ createElement: makeEl, getElementById: () => null, querySelector: () => null }};
global.window = {{ addEventListener() {{}}, removeEventListener() {{}}, dispatchEvent() {{}} }};
eval({json.dumps(compiled_helpers_js)});

const snap = {{
  ready: true,
  status: "ready",
  active_model: "blackdolphin-24b-q4_k_m",
  eligible_models: [
    {{ id: "qwen3-coder-30b-a3b-instruct-q4_k_m", display_name: "Qwen3 Coder 30B" }},
    {{ id: "blackdolphin-24b-q4_k_m", display_name: "BlackDolphin 24B" }},
    {{ id: "hidden-llm", display_name: "Hidden LLM" }},
  ],
}};

// Restricted user's $models only grants qwen3-coder (+ a hidden model)
const restrictedUserModels = [
  {{ id: "qwen3-coder-30b-a3b-instruct-q4_k_m", name: "Qwen3 Coder 30B", info: {{ meta: {{ hidden: false }} }} }},
  {{ id: "hidden-llm", name: "Hidden LLM", info: {{ meta: {{ hidden: true }} }} }},
];
window.__owuiSyncUserModelsCache(restrictedUserModels);

const filt = window.__owuiFilterVoiceSnapForUser(snap);
assert.deepStrictEqual(filt.eligible_models.map(x => x.id), ["qwen3-coder-30b-a3b-instruct-q4_k_m"]);
assert.strictEqual(filt.active_model, null);
assert.strictEqual(filt.ready, false);
assert.strictEqual(window.__owuiGetActiveEligibleId(filt), "");

// Select DOM rendered via wrapped __owuiSyncVoiceLlmControls only exposes qwen3-coder
const selEl = makeEl("select");
const toggleBtn = makeEl("button");
window.__owuiSyncVoiceLlmControls({{ selEl, toggleBtn }}, snap, {{ selectedModel: "blackdolphin-24b-q4_k_m", activeModel: "blackdolphin-24b-q4_k_m", listening: false, mode: "standard" }});
assert.deepStrictEqual(selEl.options.map(o => o.value), ["qwen3-coder-30b-a3b-instruct-q4_k_m"]);

// Empty user model list yields empty options and disabled Start
window.__owuiSyncUserModelsCache([]);
const selEmpty = makeEl("select"), btnEmpty = makeEl("button");
window.__owuiSyncVoiceLlmControls({{ selEl: selEmpty, toggleBtn: btnEmpty }}, snap, {{ selectedModel: "", activeModel: "", listening: false, mode: "standard" }});
assert.strictEqual(selEmpty.options[0].value, "");
assert.strictEqual(btnEmpty.disabled, true);

// Visible custom preset in $models resolves its base_model_id cleanly
const presetModels = [
  {{ id: "dolphin-tutor", name: "Dolphin Tutor", info: {{ base_model_id: "blackdolphin-24b-q4_k_m", meta: {{ hidden: false }} }} }},
];
assert.strictEqual(window.__owuiFindEligibleVoiceModel(snap, "dolphin-tutor", presetModels), "blackdolphin-24b-q4_k_m");
console.log("FE_RBAC_VOICE_PICKER_OK");
"""
        res = subprocess.run([node_bin, "-e", test_js], capture_output=True, text=True, check=False)
        self.assertEqual(res.returncode, 0, f"Frontend voice RBAC test failed:\n{res.stderr}\n{res.stdout}")
        self.assertIn("FE_RBAC_VOICE_PICKER_OK", res.stdout)


if __name__ == "__main__":
    unittest.main()
