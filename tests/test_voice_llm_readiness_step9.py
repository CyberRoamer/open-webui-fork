"""Targeted tests for Step 9 Open WebUI Voice CSS fixes and shared Voice LLM readiness integration."""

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

sys.path.insert(0, str(SCRIPTS_DIR))
import build_openwebui_v0135_voice_llm_readiness_patch as s9  # noqa: E402


def _load_audio_modules():
    orig_modules = dict(sys.modules)

    class _FakeConfig:
        @staticmethod
        async def get(key):
            return None

        @staticmethod
        async def get_many(*keys):
            return {
                "audio.realtime.provider": "openai",
                "audio.realtime.openai.api_base_url": "http://gateway-mock:8000/v1",
                "audio.realtime.openai.api_key": "gw-key",
                "audio.realtime.model": "realtime-voice",
            }

    def _stub(name, attrs):
        mod = types.ModuleType(name)
        for k, v in attrs.items():
            setattr(mod, k, v)
        sys.modules[name] = mod

    fake_session = MagicMock()
    _stub("open_webui", {})
    _stub("open_webui.config", {"Config": _FakeConfig, "BYPASS_ADMIN_ACCESS_CONTROL": True, "DEFAULT_REALTIME_CALL_PROMPT_TEMPLATE": "default"})
    _stub("open_webui.env", {"AIOHTTP_CLIENT_SESSION_SSL": False, "BYPASS_MODEL_ACCESS_CONTROL": True, "ENABLE_FORWARD_USER_INFO_HEADERS": False})
    _stub("open_webui.models", {})
    _stub("open_webui.models.chats", {"Chats": MagicMock()})
    _stub("open_webui.models.config", {"Config": _FakeConfig})
    _stub("open_webui.models.models", {"Models": MagicMock(), "ModelVoice": MagicMock()})
    _stub("open_webui.utils", {})
    _stub("open_webui.utils.machines", {"machine_id_of": lambda *a, **k: ""})
    _stub("open_webui.utils.auth", {"get_verified_user": lambda: None, "get_verified_user_by_token": AsyncMock()})
    _stub("open_webui.utils.session_pool", {"get_session": AsyncMock(return_value=fake_session)})
    _stub("open_webui.utils.json_codec", {"JSONCodec": json})
    _stub("open_webui.utils.models", {"check_model_access": AsyncMock(return_value=True), "get_all_models": AsyncMock(return_value=[])})
    _stub("open_webui.utils.voice_avatar", {"avatar_animation_tools": MagicMock(return_value=[])})
    _stub("open_webui.utils.headers", {"get_microsoft_entra_id_access_token": AsyncMock(), "include_user_info_headers": lambda h, u: h})
    _stub("open_webui.utils.access_control", {"has_permission": AsyncMock(return_value=True)})

    spec = importlib.util.spec_from_file_location(
        "owui_test_audio_realtime",
        PATCHES_V0135 / "audio_realtime.py",
    )
    rt_mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(rt_mod)
    finally:
        for k in list(sys.modules):
            if k not in orig_modules and k.startswith("open_webui"):
                del sys.modules[k]
    return rt_mod, fake_session


class TestVoiceLLMReadinessStep9(unittest.TestCase):
    def test_b1_css_fixes_no_hidden_inline_flex_conflict_and_stt_constraints(self):
        b1 = (PATCHES_V0135 / "B1EqPYAs.js").read_text(encoding="utf-8")
        self.assertIn(s9.PATCH_MARKER, b1)
        self.assertNotIn('data-testid="call-rt-model-wrap" class="hidden inline-flex', b1)
        self.assertNotIn('_livePill.className="hidden inline-flex', b1)
        self.assertIn('data-testid="call-llm-model"', b1)
        self.assertIn('data-testid="call-llm-load"', b1)
        self.assertIn('data-testid="call-voice-toggle"', b1)
        self.assertIn('data-testid="call-stt-pill"', b1)
        self.assertIn('data-testid="call-tts-pill"', b1)
        self.assertIn('data-testid="call-stt-model" title="Whisper STT model" style="max-width:min(6.75rem,28vw);min-width:0;flex-shrink:1"', b1)
        self.assertIn('<span class="opacity-70 shrink-0 whitespace-nowrap">STT</span>', b1)
        self.assertIn('<span class="whitespace-nowrap">Enforce</span>', b1)
        self.assertIn("window.__owuiSetVisible=", b1)
        self.assertIn("window.__owuiSyncVoiceLlmControls=", b1)
        self.assertIn("window.__owuiApplyVoiceLockDom=", b1)
        self.assertNotIn('!E()?.connected&&!E()?.connecting&&!E()?.error&&G()', b1)

    def test_step9_helper_js_load_start_stop_and_locks_via_node(self):
        node_bin = shutil.which("node")
        self.assertIsNotNone(node_bin)
        script = f"""
import assert from "node:assert/strict";
globalThis.window = globalThis;
globalThis.localStorage = {{ token: "tok" }};
const makeEl = (tag) => ({{
  tag, value: "", textContent: "", disabled: false, options: [], children: [],
  _cls: new Set(),
  classList: {{
    toggle(c, f) {{ if (f === undefined) {{ if (this._host._cls.has(c)) this._host._cls.delete(c); else this._host._cls.add(c); }} else if (f) this._host._cls.add(c); else this._host._cls.delete(c); }},
    has(c) {{ return this._host._cls.has(c); }}
  }},
  style: {{}},
  appendChild(ch) {{ this.children.push(ch); this.options.push(ch); }},
  replaceChildren() {{ this.children = []; this.options = []; }}
}});
const makeNode = (tag) => {{ const n = makeEl(tag); n.classList._host = n; return n; }};
const coachBtns = [makeNode("button"), makeNode("button")];
const scBox = {{
  querySelectorAll() {{ return coachBtns; }}
}};
let scRerenderCount = 0;
window.__renderSpeechCoachLivePill = function() {{ scRerenderCount++; }};
globalThis.document = {{
  createElement: makeNode,
  getElementById(id) {{ return id === "speech-coach-live-container" ? scBox : null; }}
}};
let pollCount = 0;
let prepCalls = 0;
globalThis.fetch = async (url, opts) => {{
  const u = String(url);
  if (u.includes("/api/v1/audio/voice/readiness")) {{
    pollCount++;
    const isModelB = u.includes("model=model-b");
    if (!isModelB) {{
      return {{
        ok: true, status: 200,
        async json() {{
          return {{
            ready: true, status: "ready", active_model: "model-a", selected_model: "model-a",
            eligible_models: [
              {{ id: "model-a", display_name: "Model A" }},
              {{ id: "model-b", display_name: "Model B" }}
            ]
          }};
        }}
      }};
    }}
    const readyNow = pollCount >= 4;
    return {{
      ok: true, status: 200,
      async json() {{
        return {{
          ready: readyNow, status: readyNow ? "ready" : "switching",
          loading: !readyNow, active_model: readyNow ? "model-b" : "model-a",
          selected_model: "model-b",
          eligible_models: [
            {{ id: "model-a", display_name: "Model A" }},
            {{ id: "model-b", display_name: "Model B" }}
          ]
        }};
      }}
    }};
  }}
  if (u.includes("/api/v1/audio/voice/prepare")) {{
    prepCalls++;
    return {{
      ok: true, status: 200,
      async json() {{
        return {{
          ready: false, status: "switching", loading: true,
          active_model: "model-a", selected_model: "model-b",
          progress: {{ message: "Loading Model B..." }}
        }};
      }}
    }};
  }}
  throw new Error("Unexpected fetch: " + u);
}};
{s9.VOICE_LLM_HELPER_JS}
const sel = makeNode("select");
const loadBtn = makeNode("button");
const toggleBtn = makeNode("button");
const sttPill = makeNode("div"), ttsPill = makeNode("div");
const sttSel = makeNode("select"), sttModel = makeNode("select"), sttCb = makeNode("input"), sttCbW = makeNode("label");
const ttsSel = makeNode("select"), ttsCb = makeNode("input"), ttsCbW = makeNode("label"), syncBtn = makeNode("button");
const lockEls = {{ sttPill, ttsPill, sttSel, sttModel, sttCb, sttCbW, sttLv: true, ttsSel, ttsCb, ttsCbW, ttsTl: true, syncBtn }};

const s1 = await window.__owuiCheckVoiceLlm("", "standard");
window.__owuiSyncVoiceLlmControls({{ selEl: sel, loadBtn, toggleBtn }}, s1, {{ selectedModel: "model-a", activeModel: "model-a", listening: false, mode: "standard" }});
assert.equal(sel.value, "model-a");
assert.equal(sel.disabled, false);
assert.equal(loadBtn.textContent, "Ready");
assert.equal(loadBtn.disabled, true);
assert.equal(toggleBtn.textContent, "Start");
assert.equal(toggleBtn.disabled, false);

// Selecting another model enables Load without triggering prepare; Start stays enabled because model-a is active
window.__owuiSyncVoiceLlmControls({{ selEl: sel, loadBtn, toggleBtn }}, s1, {{ selectedModel: "model-b", activeModel: "model-a", listening: false, mode: "standard" }});
assert.equal(sel.value, "model-b");
assert.equal(loadBtn.textContent, "Load");
assert.equal(loadBtn.disabled, false);
assert.equal(toggleBtn.textContent, "Start");
assert.equal(toggleBtn.disabled, false);
assert.equal(prepCalls, 0);

// No active loaded eligible model disables Start button even if a model is selected
const sNoActive = {{ ready: false, status: "load_required", active_model: null, eligible_models: s1.eligible_models }};
window.__owuiSyncVoiceLlmControls({{ selEl: sel, loadBtn, toggleBtn }}, sNoActive, {{ selectedModel: "model-b", activeModel: "", listening: false, mode: "standard" }});
assert.equal(loadBtn.textContent, "Load");
assert.equal(loadBtn.disabled, false);
assert.equal(toggleBtn.textContent, "Start");
assert.equal(toggleBtn.disabled, true);

// When started with active model: snaps back to model-a, Load shows Ready & disabled, Start shows Stop, STT/TTS/Coach lock
window.__owuiSyncVoiceLlmControls({{ selEl: sel, loadBtn, toggleBtn }}, s1, {{ selectedModel: "model-a", activeModel: "model-a", listening: true, mode: "standard" }});
window.__owuiApplyVoiceLockDom(true, lockEls);
assert.equal(sel.disabled, true);
assert.equal(loadBtn.textContent, "Ready");
assert.equal(loadBtn.disabled, true);
assert.equal(toggleBtn.textContent, "Stop");
assert.equal(toggleBtn.disabled, false);
assert.equal(sttSel.disabled, true);
assert.equal(sttModel.disabled, true);
assert.equal(sttCb.disabled, true);
assert.equal(ttsSel.disabled, true);
assert.equal(ttsCb.disabled, true);
assert.equal(syncBtn.disabled, true);
assert.equal(coachBtns[0].disabled, true);

// Coach re-render while locked preserves locked state via wrapper hook
window.__renderSpeechCoachLivePill();
assert.equal(scRerenderCount, 1);
assert.equal(coachBtns[1].disabled, true);

// Stop re-enables controls
window.__owuiSyncVoiceLlmControls({{ selEl: sel, loadBtn, toggleBtn }}, s1, {{ selectedModel: "model-a", activeModel: "model-a", listening: false, mode: "standard" }});
window.__owuiApplyVoiceLockDom(false, lockEls);
assert.equal(sel.disabled, false);
assert.equal(toggleBtn.textContent, "Start");
assert.equal(sttSel.disabled, false);
assert.equal(ttsCb.disabled, false);
assert.equal(syncBtn.disabled, false);
assert.equal(coachBtns[0].disabled, false);

// Explicit Load of model-b prepares and polls until ready
const states = [];
const res = await window.__owuiEnsureVoiceLlmReady("realtime", "model-b", (sn) => states.push(sn.status), () => false, {{ pollMs: 110 }});
assert.equal(prepCalls, 1);
assert.equal(res.ready, true);
assert.equal(res.active_model, "model-b");
assert.ok(states.includes("switching"));
assert.equal(states[states.length - 1], "ready");

// CSS visibility helper toggles hidden + display atomically
const pill = {{ className: "hidden", classList: {{ s: new Set(["hidden"]), toggle(c, v) {{ v ? this.s.add(c) : this.s.delete(c); }} }}, style: {{ display: "none" }} }};
window.__owuiSetVisible(pill, true, "inline-flex");
assert.equal(pill.style.display, "inline-flex");
assert.equal(pill.classList.s.has("hidden"), false);
window.__owuiSetVisible(pill, false, "inline-flex");
assert.equal(pill.style.display, "none");
assert.equal(pill.classList.s.has("hidden"), true);
console.log("STEP9_NODE_OK");
"""
        proc = subprocess.run([node_bin, "--input-type=module", "-e", script], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertIn("STEP9_NODE_OK", proc.stdout)

    def test_audio_realtime_shared_llm_readiness_enforced(self):
        rt_mod, fake_session = _load_audio_modules()
        polls = {"n": 0}

        class _Resp:
            def __init__(self, status, data):
                self.status = status
                self._data = data

            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return False

            async def json(self):
                return self._data

        def _get(url, **kw):
            if "/audio/voice/readiness" in url:
                polls["n"] += 1
                ready = polls["n"] >= 2
                return _Resp(200, {
                    "mode": "realtime",
                    "ready": ready,
                    "loading": not ready,
                    "status": "ready" if ready else "loading",
                    "selected_model": "qwen3-omni-30b",
                    "active_model": "qwen3-omni-30b" if ready else None,
                    "progress": {"message": "ready" if ready else "loading"},
                })
            return _Resp(200, {
                "models": [{
                    "id": "realtime-voice",
                    "voice_model_id": "realtime-voice",
                    "execution_type": "text_pipeline",
                    "supported_modes": ["realtime"],
                    "realtime_compatible": True,
                    "available": True,
                    "ready": True,
                    "runtime": {"lifecycle_state": "ready", "health_status": "healthy", "ready": True},
                }],
                "default_model": "realtime-voice",
            })

        def _post(url, **kw):
            return _Resp(200, {"mode": "realtime", "ready": False, "loading": True, "status": "loading", "selected_model": "qwen3-omni-30b"})

        fake_session.get = _get
        fake_session.post = _post

        async def _run():
            states = []
            res = await rt_mod.ensure_realtime_model_ready(
                "realtime-voice",
                chat_model="qwen3-omni-30b",
                poll_interval_s=0.01,
                on_state=lambda s, p, d: states.append(s),
            )
            self.assertTrue(res["ready"])
            self.assertIn("loading_model", states)
            self.assertEqual(states[-1], "model_ready")

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
