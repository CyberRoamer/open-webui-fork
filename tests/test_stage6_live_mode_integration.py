"""Stage 6 integration tests for Open WebUI Live Mode Gateway Registry & Runtime Lifecycle."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

REPO_ROOT = Path(__file__).resolve().parent.parent
PATCHES_V0135 = REPO_ROOT / "patches" / "v0.13.5"
SCRIPTS_DIR = REPO_ROOT / "scripts"


def _install_openwebui_stubs():
    """Install isolated open_webui (+ fallback third-party) stubs so audio modules import offline."""
    stub_names = [
        "aiohttp", "aiofiles", "fastapi", "fastapi.responses", "fastapi.security", "pydantic"
    ]
    saved = {
        k: sys.modules[k]
        for k in list(sys.modules)
        if k == "open_webui" or k.startswith("open_webui.") or k in stub_names
    }

    try:
        import aiohttp  # noqa: F401
    except ModuleNotFoundError:
        aio_mod = types.ModuleType("aiohttp")
        aio_mod.ClientTimeout = lambda **kw: types.SimpleNamespace(**kw)
        aio_mod.ClientConnectionResetError = type("ClientConnectionResetError", (Exception,), {})
        aio_mod.WSServerHandshakeError = type("WSServerHandshakeError", (Exception,), {})
        aio_mod.WSMsgType = types.SimpleNamespace(TEXT=1, CLOSE=8)
        sys.modules["aiohttp"] = aio_mod

    try:
        import aiofiles  # noqa: F401
    except ModuleNotFoundError:
        sys.modules["aiofiles"] = types.ModuleType("aiofiles")

    try:
        import fastapi  # noqa: F401
    except ModuleNotFoundError:
        fa_mod = types.ModuleType("fastapi")

        class _APIRouter:
            def include_router(self, *a, **kw):
                return None

            def get(self, *a, **kw):
                return lambda fn: fn

            def post(self, *a, **kw):
                return lambda fn: fn

            def websocket(self, *a, **kw):
                return lambda fn: fn

        class _HTTPException(Exception):
            def __init__(self, status_code=500, detail=None):
                self.status_code = status_code
                self.detail = detail
                super().__init__(str(detail))

        class _WebSocketDisconnect(Exception):
            pass

        fa_mod.APIRouter = _APIRouter
        fa_mod.Body = lambda default=None, **kw: default
        fa_mod.Depends = lambda dep=None: dep
        fa_mod.File = lambda default=None, **kw: default
        fa_mod.Form = lambda default=None, **kw: default
        fa_mod.HTTPException = _HTTPException
        fa_mod.Request = object
        fa_mod.UploadFile = object
        fa_mod.WebSocket = object
        fa_mod.WebSocketDisconnect = _WebSocketDisconnect
        fa_mod.status = types.SimpleNamespace(HTTP_400_BAD_REQUEST=400, HTTP_500_INTERNAL_SERVER_ERROR=500)
        sys.modules["fastapi"] = fa_mod

        fa_resp = types.ModuleType("fastapi.responses")
        fa_resp.FileResponse = object
        sys.modules["fastapi.responses"] = fa_resp

        fa_sec = types.ModuleType("fastapi.security")
        fa_sec.HTTPAuthorizationCredentials = lambda **kw: types.SimpleNamespace(**kw)
        sys.modules["fastapi.security"] = fa_sec

    try:
        import pydantic  # noqa: F401
    except ModuleNotFoundError:
        pyd_mod = types.ModuleType("pydantic")

        class _BaseModel:
            def __init__(self, **kwargs):
                for k, v in kwargs.items():
                    setattr(self, k, v)

        pyd_mod.BaseModel = _BaseModel
        pyd_mod.Field = lambda default=None, **kw: default
        sys.modules["pydantic"] = pyd_mod

    for k in list(sys.modules):
        if k == "open_webui" or k.startswith("open_webui."):
            sys.modules.pop(k, None)

    def _pkg(name: str):
        m = types.ModuleType(name)
        m.__path__ = []
        sys.modules[name] = m
        return m

    _pkg("open_webui")
    _pkg("open_webui.routers")
    _pkg("open_webui.routers.audio")
    _pkg("open_webui.utils")
    _pkg("open_webui.utils.agents")
    _pkg("open_webui.models")

    config_mod = types.ModuleType("open_webui.config")
    config_mod.BYPASS_ADMIN_ACCESS_CONTROL = True
    config_mod.DEFAULT_REALTIME_CALL_PROMPT_TEMPLATE = "CALL_DEFAULT"
    config_mod.DEFAULT_REALTIME_TTS_PROMPT_TEMPLATE = "TTS_DEFAULT"
    config_mod.CACHE_DIR = Path(tempfile.gettempdir()) / "owui_test_cache"
    config_mod.CACHE_DIR.mkdir(parents=True, exist_ok=True)
    config_mod.ELEVENLABS_API_BASE_URL = "https://api.elevenlabs.io"
    config_mod.WHISPER_COMPUTE_TYPE = "int8"
    config_mod.WHISPER_LANGUAGE = None
    config_mod.WHISPER_MODEL_AUTO_UPDATE = False
    config_mod.WHISPER_MODEL_DIR = config_mod.CACHE_DIR / "whisper"
    config_mod.WHISPER_MULTILINGUAL = True
    config_mod.WHISPER_VAD_FILTER = True
    sys.modules["open_webui.config"] = config_mod

    env_mod = types.ModuleType("open_webui.env")
    env_mod.AIOHTTP_CLIENT_SESSION_SSL = False
    env_mod.AIOHTTP_CLIENT_TIMEOUT = 10
    env_mod.AIOHTTP_CLIENT_TIMEOUT_MODEL_LIST = 5
    env_mod.AIOHTTP_FILE_STREAM_CHUNK_SIZE = 65536
    env_mod.BYPASS_PYDUB_PREPROCESSING = True
    env_mod.BYPASS_MODEL_ACCESS_CONTROL = True
    env_mod.DEVICE_TYPE = "cpu"
    env_mod.ENABLE_FORWARD_USER_INFO_HEADERS = False
    env_mod.ENV = "test"
    env_mod.USE_SLIM = True
    sys.modules["open_webui.env"] = env_mod

    const_mod = types.ModuleType("open_webui.constants")
    const_mod.ERROR_MESSAGES = MagicMock()
    sys.modules["open_webui.constants"] = const_mod

    events_mod = types.ModuleType("open_webui.events")
    events_mod.EVENTS = MagicMock()
    events_mod.publish_event = AsyncMock()
    sys.modules["open_webui.events"] = events_mod

    cfg_store: dict = {
        "audio.realtime.enabled": True,
        "audio.realtime.provider": "openai",
        "audio.realtime.auth_type": "api_key",
        "audio.realtime.openai.api_base_url": "http://gateway-mock:8000/v1",
        "audio.realtime.openai.api_key": "test-key",
        "audio.realtime.model": "realtime-voice",
        "audio.realtime.voice": "en_US-lessac-medium",
        "audio.realtime.transcription_model": "whisper-1",
        "audio.tts.engine": "openai-realtime",
        "audio.tts.openai.api_base_url": "http://gateway-mock:8000/v1",
        "audio.tts.openai.api_key": "test-key",
        "audio.stt.openai.api_base_url": "http://gateway-mock:8000/v1",
        "audio.stt.openai.api_key": "test-key",
        "user.permissions": {},
    }

    class _FakeConfig:
        @staticmethod
        async def get(key):
            return cfg_store.get(key)

        @staticmethod
        async def get_many(*keys):
            return {k: cfg_store.get(k) for k in keys}

    models_cfg_mod = types.ModuleType("open_webui.models.config")
    models_cfg_mod.Config = _FakeConfig
    sys.modules["open_webui.models.config"] = models_cfg_mod

    chats_mod = types.ModuleType("open_webui.models.chats")
    chats_mod.Chats = MagicMock()
    sys.modules["open_webui.models.chats"] = chats_mod

    class _FakeModelVoice:
        def __init__(self, voice: str | None = None):
            self.voice = voice

        @classmethod
        def model_validate(cls, data):
            if isinstance(data, dict):
                return cls(voice=data.get("voice"))
            return cls()

    models_mod = types.ModuleType("open_webui.models.models")
    models_mod.Models = types.SimpleNamespace(get_model_by_id=AsyncMock(return_value=None))
    models_mod.ModelVoice = _FakeModelVoice
    sys.modules["open_webui.models.models"] = models_mod

    machines_mod = types.ModuleType("open_webui.utils.machines")
    machines_mod.machine_id_of = lambda x: ""
    sys.modules["open_webui.utils.machines"] = machines_mod

    ac_mod = types.ModuleType("open_webui.utils.access_control")
    ac_mod.has_permission = AsyncMock(return_value=True)
    sys.modules["open_webui.utils.access_control"] = ac_mod

    auth_mod = types.ModuleType("open_webui.utils.auth")
    fake_user = types.SimpleNamespace(id="user-1", role="admin", email="u@test.local", name="Test")
    auth_mod.get_admin_user = lambda: fake_user
    auth_mod.get_verified_user = lambda: fake_user
    auth_mod.get_verified_user_by_token = AsyncMock(return_value=fake_user)
    sys.modules["open_webui.utils.auth"] = auth_mod

    hdr_mod = types.ModuleType("open_webui.utils.headers")
    hdr_mod.get_microsoft_entra_id_access_token = lambda: "entra"
    hdr_mod.include_user_info_headers = lambda h, u: h
    sys.modules["open_webui.utils.headers"] = hdr_mod

    jc_mod = types.ModuleType("open_webui.utils.json_codec")
    jc_mod.JSONCodec = types.SimpleNamespace(loads=json.loads, dumps=json.dumps)
    sys.modules["open_webui.utils.json_codec"] = jc_mod

    misc_mod = types.ModuleType("open_webui.utils.misc")
    misc_mod.strict_match_mime_type = lambda a, b: True
    sys.modules["open_webui.utils.misc"] = misc_mod

    umodels_mod = types.ModuleType("open_webui.utils.models")
    umodels_mod.check_model_access = AsyncMock()
    umodels_mod.get_all_models = AsyncMock()
    sys.modules["open_webui.utils.models"] = umodels_mod

    sp_mod = types.ModuleType("open_webui.utils.session_pool")
    session_box = {"current": MagicMock()}

    async def _get_session_proxy():
        val = session_box["current"]
        return await val() if callable(val) and not hasattr(val, "get") else val

    sp_mod.get_session = _get_session_proxy
    sys.modules["open_webui.utils.session_pool"] = sp_mod

    va_mod = types.ModuleType("open_webui.utils.voice_avatar")
    va_mod.avatar_animation_tools = lambda g: []
    sys.modules["open_webui.utils.voice_avatar"] = va_mod

    ag_mod = types.ModuleType("open_webui.utils.agents.discovery")
    ag_mod.get_models = AsyncMock(return_value=[])
    sys.modules["open_webui.utils.agents.discovery"] = ag_mod

    # Load audio_realtime first as open_webui.routers.audio.realtime
    rt_spec = importlib.util.spec_from_file_location(
        "open_webui.routers.audio.realtime", PATCHES_V0135 / "audio_realtime.py"
    )
    rt_mod = importlib.util.module_from_spec(rt_spec)
    sys.modules["open_webui.routers.audio.realtime"] = rt_mod
    rt_spec.loader.exec_module(rt_mod)
    sys.modules["open_webui.routers.audio"].realtime = rt_mod

    init_spec = importlib.util.spec_from_file_location(
        "open_webui.routers.audio.__init__", PATCHES_V0135 / "audio_init.py"
    )
    init_mod = importlib.util.module_from_spec(init_spec)
    sys.modules["open_webui.routers.audio.__init__"] = init_mod
    init_spec.loader.exec_module(init_mod)

    return saved, cfg_store, session_box, rt_mod, init_mod, fake_user


class _FakeHttpResponse:
    def __init__(self, status: int, data):
        self.status = status
        self._data = data

    def raise_for_status(self):
        if self.status >= 400:
            raise RuntimeError(f"HTTP {self.status}")

    async def json(self):
        return self._data

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


class _FakeClientWS:
    """Minimal WS fake supporting ws_connect + async iteration + receive_json."""

    def __init__(self, incoming: list[dict], *, keep_open: bool = False):
        self.incoming = list(incoming)
        self.sent: list[dict] = []
        self.closed = False
        self.keep_open = keep_open
        self._release = asyncio.Event()
        self._idx = 0

    async def send_json(self, data: dict):
        self.sent.append(data)

    async def receive_json(self):
        if self._idx < len(self.incoming):
            val = self.incoming[self._idx]
            self._idx += 1
            return val
        raise RuntimeError("No more WS frames")

    async def close(self):
        self.closed = True
        self._release.set()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        await self.close()
        return False

    def __aiter__(self):
        return self

    async def __anext__(self):
        if self._idx < len(self.incoming):
            pkt = self.incoming[self._idx]
            self._idx += 1
            return types.SimpleNamespace(type=1, json=lambda p=pkt: p)  # WSMsgType.TEXT == 1
        if self.keep_open and not self.closed:
            await self._release.wait()
        raise StopAsyncIteration


class TestOpenWebUILiveModeIntegration(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        (
            self._saved_mods,
            self.cfg_store,
            self.session_box,
            self.rt_mod,
            self.init_mod,
            self.fake_user,
        ) = _install_openwebui_stubs()
        os.environ["REALTIME_LOAD_POLL_INTERVAL_SECONDS"] = "0.05"
        os.environ["REALTIME_LOAD_TIMEOUT_SECONDS"] = "0.3"

    async def asyncTearDown(self):
        os.environ.pop("REALTIME_LOAD_POLL_INTERVAL_SECONDS", None)
        os.environ.pop("REALTIME_LOAD_TIMEOUT_SECONDS", None)
        for k in list(sys.modules):
            if k == "open_webui" or k.startswith("open_webui."):
                sys.modules.pop(k, None)
        sys.modules.update(self._saved_mods)

    def _sample_catalog_payload(self, *, rt_ready: bool = False, lc_state: str = "UNLOADED"):
        return {
            "stt_models": ["small"],
            "default_realtime_model": "realtime-voice",
            "voice_models": [
                {
                    "voice_model_id": "realtime-voice",
                    "display_name": "Realtime Voice",
                    "execution_type": "text_pipeline",
                    "supported_modes": ["realtime"],
                    "aliases": ["gpt-realtime-2.1-mini"],
                    "realtime_compatible": True,
                    "available": True,
                    "availability_status": "available",
                    "default_voice": "en_US-lessac-medium",
                    "is_default_realtime": True,
                    "runtime": {
                        "lifecycle_state": lc_state,
                        "health_status": "healthy" if rt_ready else "unknown",
                        "ready": rt_ready,
                        "max_concurrent_sessions": 4,
                        "available_slots": 4,
                    },
                },
                {
                    "voice_model_id": "whisper-only",
                    "display_name": "Whisper Standalone",
                    "execution_type": "standalone_stt",
                    "supported_modes": ["standard"],
                    "realtime_compatible": False,
                    "available": False,
                    "availability_status": "incompatible",
                    "availability_reason": "Preset 'whisper-only' is standalone_stt.",
                    "runtime": {"lifecycle_state": "READY", "health_status": "healthy", "ready": False},
                },
                {
                    "voice_model_id": "piper-only",
                    "display_name": "Piper Standalone",
                    "execution_type": "standalone_tts",
                    "supported_modes": ["standard"],
                    "realtime_compatible": False,
                    "available": False,
                    "availability_status": "incompatible",
                    "runtime": {"lifecycle_state": "READY", "health_status": "healthy", "ready": False},
                },
                {
                    "voice_model_id": "disabled-rt",
                    "display_name": "Disabled Realtime",
                    "execution_type": "text_pipeline",
                    "supported_modes": ["realtime"],
                    "realtime_compatible": True,
                    "available": False,
                    "availability_status": "disabled",
                    "availability_reason": "Disabled by admin.",
                    "runtime": {"lifecycle_state": "UNLOADED", "health_status": "unknown", "ready": False},
                },
                {
                    "voice_model_id": "hw-rt",
                    "display_name": "Heavy Realtime",
                    "execution_type": "text_pipeline",
                    "supported_modes": ["realtime"],
                    "realtime_compatible": True,
                    "available": False,
                    "availability_status": "hardware_constrained",
                    "availability_reason": "Exceeds GPU VRAM budget.",
                    "runtime": {"lifecycle_state": "UNLOADED", "health_status": "unknown", "ready": False},
                },
            ],
        }

    async def test_models_filtering_and_no_hardcoded_realtime_list(self):
        fake_session = MagicMock()
        fake_session.get = MagicMock(
            side_effect=lambda *a, **kw: _FakeHttpResponse(200, self._sample_catalog_payload(rt_ready=True, lc_state="READY"))
        )
        self.session_box["current"] = fake_session

        req = types.SimpleNamespace(headers={})
        res = await self.init_mod.get_realtime_models(req, user=self.fake_user)
        ids = [m["voice_model_id"] for m in res["models"]]
        self.assertIn("realtime-voice", ids)
        self.assertNotIn("whisper-only", ids)
        self.assertNotIn("piper-only", ids)
        by_id = {m["voice_model_id"]: m for m in res["models"]}
        self.assertTrue(by_id["realtime-voice"]["selectable"])
        self.assertFalse(by_id["disabled-rt"]["selectable"])
        self.assertEqual(by_id["disabled-rt"]["availability_status"], "disabled")
        self.assertFalse(by_id["hw-rt"]["selectable"])
        self.assertEqual(by_id["hw-rt"]["availability_status"], "hardware_constrained")

        tts_models = await self.init_mod.get_available_models(req)
        self.assertEqual([m["id"] for m in tts_models], ["realtime-voice"])

    async def test_load_dedup_poll_to_ready_and_litellm_ws_prepare_fallback(self):
        cap_seq = [
            self._sample_catalog_payload(rt_ready=False, lc_state="UNLOADED"),
            self._sample_catalog_payload(rt_ready=False, lc_state="LOADING"),
            self._sample_catalog_payload(rt_ready=False, lc_state="LOADING"),
            self._sample_catalog_payload(rt_ready=True, lc_state="READY"),
        ]
        cap_idx = 0
        post_calls = 0
        ws_prep_calls = 0

        def _get(url, **kw):
            nonlocal cap_idx
            payload = cap_seq[min(cap_idx, len(cap_seq) - 1)]
            cap_idx += 1
            return _FakeHttpResponse(200, payload)

        def _post(url, **kw):
            nonlocal post_calls
            post_calls += 1
            # Simulate LiteLLM proxy 404 (Not Found) -> triggers WS intent=prepare fallback!
            return _FakeHttpResponse(404, {"detail": "Not Found"})

        async def _ws_connect(url, **kw):
            nonlocal ws_prep_calls
            if "intent=prepare" in url:
                ws_prep_calls += 1
                return _FakeClientWS([{"type": "voice.lifecycle", "voice_model_id": "realtime-voice", "ready": False, "lifecycle_state": "LOADING"}])
            raise AssertionError(f"Unexpected WS URL: {url}")

        fake_session = MagicMock()
        fake_session.get = _get
        fake_session.post = _post
        fake_session.ws_connect = AsyncMock(side_effect=_ws_connect)
        self.session_box["current"] = fake_session

        # Deduplicate concurrent load calls
        r1, r2 = await asyncio.gather(
            self.rt_mod.request_gateway_model_load("http://gateway-mock:8000/v1", "k", "realtime-voice"),
            self.rt_mod.request_gateway_model_load("http://gateway-mock:8000/v1", "k", "realtime-voice"),
        )
        self.assertEqual(post_calls, 1)
        self.assertEqual(ws_prep_calls, 1)

        # Full ensure_realtime_model_ready transitions checking -> loading -> model_ready
        states: list[str] = []
        cap_idx = 0
        out = await self.rt_mod.ensure_realtime_model_ready(
            "gpt-realtime-2.1-mini",
            on_state=lambda s, p, d: states.append(s),
        )
        self.assertTrue(out["ready"])
        self.assertEqual(out["voice_model_id"], "realtime-voice")
        self.assertEqual(states[0], "checking_availability")
        self.assertIn("loading_model", states)
        self.assertEqual(states[-1], "model_ready")

    async def test_unavailable_load_failure_and_timeout_rejections(self):
        fake_session = MagicMock()
        fake_session.get = MagicMock(
            side_effect=lambda *a, **kw: _FakeHttpResponse(200, self._sample_catalog_payload(rt_ready=False, lc_state="UNLOADED"))
        )
        fake_session.post = MagicMock(side_effect=lambda *a, **kw: _FakeHttpResponse(202, {"ready": False, "lifecycle_state": "LOADING"}))
        self.session_box["current"] = fake_session

        # 1. Unavailable / standalone / disabled blocked immediately without /load
        for bad_sel in ("whisper-only", "disabled-rt", "hw-rt", "missing-id"):
            with self.assertRaises(self.rt_mod.RealtimePreparationError) as ctx:
                await self.rt_mod.ensure_realtime_model_ready(bad_sel)
            self.assertEqual(ctx.exception.code, "model_unavailable")
        self.assertEqual(fake_session.post.call_count, 0)

        # 2. Failed runtime state during polling raises load_failed
        failed_payload = self._sample_catalog_payload(rt_ready=False, lc_state="FAILED")
        failed_payload["voice_models"][0]["runtime"]["health_status"] = "failed"
        failed_payload["voice_models"][0]["runtime"]["health_reason"] = "OOM during load"
        seq = [self._sample_catalog_payload(rt_ready=False, lc_state="UNLOADED"), failed_payload]
        idx = 0
        fake_session.get = MagicMock(side_effect=lambda *a, **kw: _FakeHttpResponse(200, seq[min(idx, 1)]))

        def _next_get(*a, **kw):
            nonlocal idx
            p = seq[min(idx, 1)]
            idx += 1
            return _FakeHttpResponse(200, p)

        fake_session.get = _next_get
        with self.assertRaises(self.rt_mod.RealtimePreparationError) as ctx:
            await self.rt_mod.ensure_realtime_model_ready("realtime-voice")
        self.assertEqual(ctx.exception.code, "load_failed")
        self.assertIn("OOM", ctx.exception.message)

        # 3. Poll timeout raises load_failed
        fake_session.get = MagicMock(
            side_effect=lambda *a, **kw: _FakeHttpResponse(200, self._sample_catalog_payload(rt_ready=False, lc_state="LOADING"))
        )
        with self.assertRaises(self.rt_mod.RealtimePreparationError) as ctx:
            await self.rt_mod.ensure_realtime_model_ready("realtime-voice", timeout_s=0.12, poll_interval_s=0.04)
        self.assertEqual(ctx.exception.code, "load_failed")
        self.assertIn("Timed out", ctx.exception.message)

    async def test_ws_bridge_readiness_before_upstream_duplicate_guard_and_cleanup(self):
        # First check unloaded -> /load -> ready, THEN open upstream WS with X-Voice-Require-Ready: true
        cap_calls = 0

        def _get(*a, **kw):
            nonlocal cap_calls
            cap_calls += 1
            ready_now = cap_calls >= 2
            return _FakeHttpResponse(
                200,
                self._sample_catalog_payload(rt_ready=ready_now, lc_state="READY" if ready_now else "UNLOADED"),
            )

        upstream_ws_urls: list[str] = []
        upstream_headers: list[dict] = []
        upstream_sockets: list[_FakeClientWS] = []

        async def _ws_connect(url, headers=None, **kw):
            upstream_ws_urls.append(url)
            upstream_headers.append(dict(headers or {}))
            sock = _FakeClientWS(
                [{"type": "session.created"}, {"type": "session.updated"}],
                keep_open=(len(upstream_ws_urls) == 1),
            )
            upstream_sockets.append(sock)
            return sock

        fake_session = MagicMock()
        fake_session.get = _get
        fake_session.post = MagicMock(side_effect=lambda *a, **kw: _FakeHttpResponse(202, {"ready": False}))
        fake_session.ws_connect = AsyncMock(side_effect=_ws_connect)
        self.session_box["current"] = fake_session

        class _FakeClientConn:
            def __init__(self, auth_payload: dict, keep_open: bool = False):
                self.headers = {}
                self.app = types.SimpleNamespace(state=types.SimpleNamespace(redis=None, MODELS={"gpt-4": {"id": "gpt-4"}}))
                self.state = types.SimpleNamespace()
                self.accepted = False
                self.closed = False
                self.sent: list[dict] = []
                self._auth = json.dumps(auth_payload)
                self._auth_sent = False
                self._keep_open = keep_open
                self._release = asyncio.Event()

            async def accept(self):
                self.accepted = True

            async def send_json(self, data: dict):
                self.sent.append(data)

            async def receive_text(self):
                if not self._auth_sent:
                    self._auth_sent = True
                    return self._auth
                if self._keep_open:
                    await self._release.wait()
                from fastapi import WebSocketDisconnect
                raise WebSocketDisconnect()

            async def close(self):
                self.closed = True
                self._release.set()

        # Cycle 1: Hold active connection open, verify duplicate simultaneous init rejected
        ws1 = _FakeClientConn({"type": "auth", "token": "t", "call_id": "c1", "model_id": "gpt-4", "voice_model_id": "gpt-realtime-2.1-mini"}, keep_open=True)
        task1 = asyncio.create_task(self.rt_mod.realtime_call(ws1))
        for _ in range(40):
            if any(m.get("type") == "bridge.ready" for m in ws1.sent):
                break
            await asyncio.sleep(0.02)
        self.assertTrue(any(m.get("type") == "bridge.ready" for m in ws1.sent), ws1.sent)

        lc_states = [m["state"] for m in ws1.sent if m.get("type") == "bridge.lifecycle"]
        self.assertIn("checking_availability", lc_states)
        self.assertIn("loading_model", lc_states)
        self.assertIn("model_ready", lc_states)
        self.assertEqual(lc_states[-1], "starting_session")
        self.assertEqual(len(upstream_ws_urls), 1)
        self.assertIn("model=realtime-voice", upstream_ws_urls[0])
        self.assertEqual(upstream_headers[0].get("X-Voice-Require-Ready"), "true")

        # Duplicate simultaneous call rejected BEFORE opening upstream WS
        ws_dup = _FakeClientConn({"type": "auth", "token": "t", "call_id": "c2", "model_id": "gpt-4"}, keep_open=False)
        await self.rt_mod.realtime_call(ws_dup)
        self.assertEqual(len(upstream_ws_urls), 1)
        self.assertTrue(any(m.get("type") == "bridge.error" and m.get("code") == "session_failed" for m in ws_dup.sent))

        # Disconnect ws1 cleanly -> releases upstream socket & active call slot
        await ws1.close()
        await task1
        self.assertTrue(upstream_sockets[0].closed)

        # Cycle 2: Repeated session cycle works cleanly after cleanup
        ws2 = _FakeClientConn({"type": "auth", "token": "t", "call_id": "c3", "model_id": "gpt-4", "voice_model_id": "realtime-voice"}, keep_open=False)
        await self.rt_mod.realtime_call(ws2)
        self.assertEqual(len(upstream_ws_urls), 2)
        self.assertTrue(any(m.get("type") == "bridge.ready" for m in ws2.sent))
        self.assertTrue(upstream_sockets[1].closed)

    async def test_p0_realtime_call_passes_session_query_and_releases_on_upstream_connect_failure(self):
        captured_ws_urls: list[str] = []
        captured_ws_headers: list[dict] = []
        captured_posts: list[tuple[str, dict]] = []

        def _get(url, **kw):
            return _FakeHttpResponse(
                200,
                self._sample_catalog_payload(rt_ready=True, lc_state="READY"),
            )

        def _post(url, json=None, **kw):
            captured_posts.append((url, dict(json or {})))
            if "/audio/voice/prepare" in url:
                return _FakeHttpResponse(200, {"ready": True, "status": "ready"})
            return _FakeHttpResponse(200, {"ready": True})

        async def _ws_fail(url, headers=None, **kw):
            captured_ws_urls.append(url)
            captured_ws_headers.append(dict(headers or {}))
            raise TimeoutError("upstream ws connect timed out")

        fake_session = MagicMock()
        fake_session.get = _get
        fake_session.post = _post
        fake_session.ws_connect = AsyncMock(side_effect=_ws_fail)
        self.session_box["current"] = fake_session

        class _FakeClientConn:
            def __init__(self, auth_payload: dict):
                self.headers = {}
                self.app = types.SimpleNamespace(state=types.SimpleNamespace(redis=None, MODELS={"gpt-4": {"id": "gpt-4"}}))
                self.state = types.SimpleNamespace()
                self.sent: list[dict] = []
                self._auth = json.dumps(auth_payload)
                self._sent = False

            async def accept(self):
                pass

            async def send_json(self, data: dict):
                self.sent.append(data)

            async def receive_text(self):
                if not self._sent:
                    self._sent = True
                    return self._auth
                raise RuntimeError("eof")

            async def close(self):
                pass

        ws = _FakeClientConn({
            "type": "auth",
            "token": "t",
            "call_id": "c-fail-1",
            "session_id": "rt-p0-sess-9",
            "client_id": "cid-p0-tab-9",
            "model_id": "gpt-4",
            "voice_model_id": "realtime-voice",
        })
        await self.rt_mod.realtime_call(ws)

        self.assertEqual(len(captured_ws_urls), 1)
        self.assertIn("session_id=rt-p0-sess-9", captured_ws_urls[0])
        self.assertIn("client_id=cid-p0-tab-9", captured_ws_urls[0])
        self.assertEqual(captured_ws_headers[0].get("X-Voice-Session-ID"), "rt-p0-sess-9")
        self.assertEqual(captured_ws_headers[0].get("X-Voice-Client-ID"), "cid-p0-tab-9")

        release_posts = [p for u, p in captured_posts if "/audio/voice/prepare" in u and p.get("action") == "release"]
        self.assertGreaterEqual(len(release_posts), 1)
        self.assertEqual(release_posts[-1].get("session_id"), "rt-p0-sess-9")
        self.assertEqual(release_posts[-1].get("client_id"), "cid-p0-tab-9")

    def test_js_live_mode_helpers_and_real_c2_state_machine_via_node(self):
        node_bin = shutil.which("node") or "/home/abc/.local/bin/node"
        if not Path(node_bin).is_file():
            self.skipTest("node binary unavailable")

        b1_text = (PATCHES_V0135 / "B1EqPYAs.js").read_text(encoding="utf-8")
        # Extract Step 8 LIVE_MODE_HELPER_JS and real C2 class
        v6_mod_spec = importlib.util.spec_from_file_location(
            "v6_builder", SCRIPTS_DIR / "build_openwebui_v0135_live_mode_v6_patch.py"
        )
        v6_mod = importlib.util.module_from_spec(v6_mod_spec)
        v6_mod_spec.loader.exec_module(v6_mod)

        c2_start = b1_text.index("/*OWUI_VOICE_REMEDIATION_V3*/class C2")
        c2_end = b1_text.index("const I2=()=>{", c2_start)
        c2_src = b1_text[c2_start:c2_end]

        node_script = rf"""
import assert from "node:assert";
const B0 = "/api/v1/audio";
let callCounter = 0;
const Tn = () => "call-" + (++callCounter);
const location = {{ href: "https://owui.local/c/1" }};
const localStorage = {{ token: "tok-123" }};
globalThis.location = location;
globalThis.localStorage = localStorage;
const createdSockets = [];
class MockWS {{
  constructor(url) {{
    this.url = String(url);
    this.readyState = 1;
    this.sent = [];
    createdSockets.push(this);
    setTimeout(() => this.onopen && this.onopen(), 5);
  }}
  send(s) {{ this.sent.push(JSON.parse(s)); }}
  close() {{ this.readyState = 3; }}
}}
MockWS.OPEN = 1;
globalThis.WebSocket = MockWS;
let trackStopped = 0, ctxClosed = 0, audioClosed = 0;
globalThis.AudioContext = class {{
  constructor() {{ this.sampleRate = 24000; this.audioWorklet = {{ addModule: async () => {{}} }}; }}
  async resume() {{}}
  createMediaStreamSource() {{ return {{ connect() {{}}, disconnect() {{}} }}; }}
  async close() {{ ctxClosed++; }}
}};
globalThis.AudioWorkletNode = class {{
  constructor() {{ this.port = {{ postMessage() {{}}, onmessage: null, close() {{ audioClosed++; }} }}; }}
  connect() {{}}
  disconnect() {{}}
}};
Object.defineProperty(globalThis, "navigator", {{
  configurable: true,
  value: {{
    mediaDevices: {{
      async getUserMedia() {{
        return {{ getTracks: () => [{{ stop() {{ trackStopped++; }} }}] }};
      }}
    }}
  }}
}});

let readyPollCount = 0;
let prepareCount = 0;
let scenario = "ok";
globalThis.fetch = async (url, init) => {{
  const u = String(url);
  if (u.includes("/realtime/models")) {{
    return {{ ok: true, status: 200, async json() {{ return {{
      models: [
        {{ voice_model_id: "realtime-voice", display_name: "Realtime", realtime_compatible: true, available: true, availability_status: "available", runtime: {{ ready: false }} }},
        {{ voice_model_id: "whisper-only", display_name: "Whisper", realtime_compatible: false, available: false, availability_status: "incompatible" }},
        {{ voice_model_id: "disabled-rt", display_name: "Disabled", realtime_compatible: true, available: false, availability_status: "disabled", availability_reason: "Disabled" }},
      ],
      default_model: "realtime-voice",
      source: "gateway"
    }}; }} }};
  }}
  if (u.includes("/realtime/readiness")) {{
    if (scenario === "unavailable") {{
      return {{ ok: true, status: 200, async json() {{ return {{ found: true, voice_model_id: "disabled-rt", realtime_compatible: true, available: false, availability_status: "disabled", availability_reason: "Disabled by admin", ready: false }}; }} }};
    }}
    if (scenario === "load_fail") {{
      return {{ ok: true, status: 200, async json() {{ return {{ found: true, voice_model_id: "realtime-voice", realtime_compatible: true, available: true, ready: false, runtime: {{ lifecycle_state: "failed", health_status: "failed", health_reason: "VRAM alloc failed" }} }}; }} }};
    }}
    readyPollCount++;
    const isReady = readyPollCount >= 2;
    return {{ ok: true, status: 200, async json() {{ return {{ found: true, voice_model_id: "realtime-voice", realtime_compatible: true, available: true, ready: isReady, runtime: {{ lifecycle_state: isReady ? "ready" : "loading", health_status: "healthy", ready: isReady }} }}; }} }};
  }}
  if (u.includes("/realtime/prepare")) {{
    prepareCount++;
    return {{ ok: true, status: 200, async json() {{ return {{ status: "loading_model", ready: false, model: {{ voice_model_id: "realtime-voice", ready: false, runtime: {{ lifecycle_state: "loading" }} }} }}; }} }};
  }}
  throw new Error("Unexpected fetch: " + u);
}};

globalThis.window = globalThis;
globalThis.document = {{
  createElement: (tag) => ({{
    tag, value: "", textContent: "", disabled: false, title: "", options: [], children: [],
    appendChild(ch) {{ this.children.push(ch); this.options.push(ch); }},
    replaceChildren() {{ this.children = []; this.options = []; }}
  }})
}};

{v6_mod.LIVE_MODE_HELPER_JS}
{c2_src}

// 1. Model compatibility filtering & disabled option rendering
const sel = document.createElement("select");
const cat = await window.__owuiGetRealtimeModels(true);
const chosen = window.__owuiFillRealtimeModelSelect(sel, cat, "");
assert.strictEqual(chosen, "realtime-voice");
assert.strictEqual(sel.options.length, 2, "standalone_stt whisper-only must be excluded");
assert.strictEqual(sel.options[0].value, "realtime-voice");
assert.strictEqual(sel.options[0].disabled, false);
assert.strictEqual(sel.options[1].value, "disabled-rt");
assert.strictEqual(sel.options[1].disabled, true);

// 2. Test C2 lifecycle & duplicate click guard
const states = [];
const bridge = new C2({{
  context: () => ({{ modelId: "gpt-4", voiceModel: "realtime-voice", voice: "en_US-lessac-medium", messages: [] }}),
  change: () => {{ if (bridge.liveState && states[states.length - 1] !== bridge.liveState) states.push(bridge.liveState); }},
  error: () => {{}},
  addMessage: () => {{}},
  message: () => null,
  visibleText: () => "",
  saveVoice: () => {{}}
}});
const p1 = bridge.connect("tok-123");
const p2 = bridge.connect("tok-123"); // Duplicate click must be ignored
await Promise.all([p1, p2]);
await new Promise(r => setTimeout(r, 20));
assert.strictEqual(createdSockets.length, 1, "Duplicate connect must open only 1 WS");
assert.strictEqual(prepareCount, 1, "Load triggered once after readiness check");
assert.ok(states.includes("checking_availability"));
assert.ok(states.includes("loading_model"));
assert.ok(states.includes("model_ready"));
assert.ok(states.includes("starting_session"));

// Emit bridge.ready -> connected
createdSockets[0].onmessage({{ data: JSON.stringify({{ type: "bridge.ready", sample_rate: 24000, model: "realtime-voice", voice: "en_US-lessac-medium" }}) }});
assert.strictEqual(bridge.connected, true);
assert.strictEqual(bridge.liveState, "connected");
assert.strictEqual(createdSockets[0].sent[0].voice_model_id, "realtime-voice");

// Unexpected drop triggers session_interrupted -> reconnecting -> end cleanup
createdSockets[0].onclose();
assert.strictEqual(bridge.liveState, "session_interrupted");
assert.strictEqual(bridge.reconnecting, true);
bridge.end();
assert.strictEqual(bridge.connected, false);
assert.strictEqual(bridge.reconnecting, false);
assert.ok(trackStopped >= 1 && ctxClosed >= 1 && audioClosed >= 1);

// 3. Unavailable & load_fail error states
scenario = "unavailable";
await bridge.connect("tok-123");
assert.strictEqual(bridge.liveState, "model_unavailable");
assert.strictEqual(createdSockets.length, 1, "Unavailable model must NEVER open WebSocket");

scenario = "load_fail";
await bridge.connect("tok-123");
assert.strictEqual(bridge.liveState, "load_failed");
assert.strictEqual(createdSockets.length, 1, "Failed load must NEVER open WebSocket");
console.log("NODE_LIVE_MODE_OK");
"""
        proc = subprocess.run([node_bin, "--input-type=module", "-e", node_script], capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, f"Node test failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")
        self.assertIn("NODE_LIVE_MODE_OK", proc.stdout)
