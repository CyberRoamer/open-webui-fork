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

    class _DummyRtRouter:
        def __getattr__(self, _name):
            return lambda *a, **k: (lambda fn: fn)

    fake_session = MagicMock()
    _stub("aiohttp", {"WSMsgType": types.SimpleNamespace(TEXT=1, BINARY=2), "ClientTimeout": lambda **kw: kw, "ClientConnectionResetError": ConnectionError})
    _stub("fastapi", {"APIRouter": lambda: _DummyRtRouter(), "WebSocket": object, "WebSocketDisconnect": RuntimeError})
    _stub("fastapi.security", {"HTTPAuthorizationCredentials": object})
    _stub("pydantic", {"BaseModel": object, "Field": lambda *a, **k: None})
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
            if k not in orig_modules:
                del sys.modules[k]
        sys.modules.update(orig_modules)
    return rt_mod, fake_session


class TestVoiceLLMReadinessStep9(unittest.TestCase):
    def test_b1_css_fixes_no_hidden_inline_flex_conflict_and_stt_constraints(self):
        b1 = (PATCHES_V0135 / "B1EqPYAs.js").read_text(encoding="utf-8")
        self.assertIn(s9.PATCH_MARKER, b1)
        self.assertNotIn('data-testid="call-rt-model-wrap" class="hidden inline-flex', b1)
        self.assertNotIn('_livePill.className="hidden inline-flex', b1)
        self.assertIn('data-testid="call-llm-model"', b1)
        self.assertNotIn('data-testid="call-llm-load"', b1)
        self.assertIn('data-testid="call-voice-toggle"', b1)
        self.assertIn('data-testid="call-tts-vram"', b1)
        self.assertIn('data-testid="call-stt-vram"', b1)
        self.assertIn('data-testid="call-caption-text" class="max-h-24 sm:max-h-28 overflow-y-auto', b1)
        self.assertNotIn('data-testid="call-caption-text" class="line-clamp-3', b1)
        self.assertIn('r(Wt,[tgt])', b1)
        self.assertIn('r(Br,[tgt])', b1)
        self.assertIn('data-testid="call-stt-pill"', b1)
        self.assertIn('data-testid="call-tts-pill"', b1)
        self.assertIn('data-testid="call-stt-model" title="STT preset or Whisper model"', b1)
        pill_html = b1[b1.index('data-testid="call-stt-pill"'):b1.index('data-testid="call-lang-sync"')]
        self.assertLess(pill_html.index('data-testid="call-stt-model"'), pill_html.index('data-testid="call-stt-language"'))
        self.assertIn('<span class="opacity-70 shrink-0 whitespace-nowrap">STT</span>', b1)
        self.assertIn('<span class="whitespace-nowrap">Enforce</span>', b1)
        self.assertIn("window.__owuiSetVisible=", b1)
        self.assertIn("window.__owuiSyncVoiceLlmControls=", b1)
        self.assertIn("window.__owuiApplyVoiceLockDom=", b1)
        self.assertNotIn('!E()?.connected&&!E()?.connecting&&!E()?.error&&G()', b1)
        self.assertNotIn('data-testid="call-tts-preset"', b1)
        self.assertIn('data-testid="call-tts-engine"', b1)
        self.assertIn('data-testid="call-tts-voice"', b1)
        self.assertIn('rounded-2xl', b1)
        self.assertIn('gatewayPreset', b1)
        self.assertIn('gatewayEngine', b1)
        self.assertIn('gatewayVoice', b1)
        self.assertIn('tts_preset', b1)
        self.assertIn('tts_engine', b1)
        self.assertIn('tts_voice', b1)
        # Ensure we do not overwrite Open WebUI's audio.tts.engine ('browser-kokoro' setting)
        self.assertNotIn('_persistAudio({tts:{engine:', b1)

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
    globalThis.__lastPrepBody = opts?.body ? JSON.parse(String(opts.body)) : null;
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
const toggleBtn = makeNode("button");
const nativeInWrap = makeNode("label"), nativeInCb = makeNode("input");
const nativeOutWrap = makeNode("label"), nativeOutCb = makeNode("input");
const ttsVramWrap = makeNode("label"), ttsVramCb = makeNode("input");
const sttVramWrap = makeNode("label"), sttVramCb = makeNode("input");
const sttPill = makeNode("div"), ttsPill = makeNode("div");
const sttSel = makeNode("select"), sttModel = makeNode("select"), sttCb = makeNode("input"), sttCbW = makeNode("label");
const ttsSel = makeNode("select"), ttsCb = makeNode("input"), ttsCbW = makeNode("label"), syncBtn = makeNode("button");
const lockEls = {{ sttPill, ttsPill, sttSel, sttModel, sttCb, sttCbW, sttLv: true, ttsSel, ttsCb, ttsCbW, ttsTl: true, syncBtn }};

// Native Audio In/Out checks respect raw_audio_input & raw_audio_output separately & default checked VRAM flags
const snAudio = {{
  ready: false, status: "load_required", active_model: null,
  eligible_models: [
    {{ id: "text-only", display_name: "Text", raw_audio_input: false, raw_audio_output: false }},
    {{ id: "gemma-e4b", display_name: "Gemma E4B", raw_audio_input: true, raw_audio_output: false }},
    {{ id: "omni-audio", display_name: "Omni", raw_audio_input: true, raw_audio_output: true }}
  ]
}};
assert.equal(window.__owuiGetVoiceTtsVramEnabled(), true);
assert.equal(window.__owuiGetVoiceSttVramEnabled(), true);
window.__owuiSyncVoiceLlmControls({{ selEl: sel, toggleBtn, nativeInWrap, nativeInCb, nativeOutWrap, nativeOutCb, ttsVramWrap, ttsVramCb, sttVramWrap, sttVramCb }}, snAudio, {{ selectedModel: "omni-audio", activeModel: "", listening: false, mode: "realtime" }});
assert.equal(nativeInWrap.style.display, "inline-flex");
assert.equal(nativeOutWrap.style.display, "inline-flex");
assert.equal(ttsVramCb.checked, false);
assert.equal(ttsVramCb.disabled, true);
assert.equal(window.__owuiGetVoiceTtsVramEnabled(), true);
window.__owuiSyncVoiceLlmControls({{ selEl: sel, toggleBtn, nativeInWrap, nativeInCb, nativeOutWrap, nativeOutCb, ttsVramWrap, ttsVramCb, sttVramWrap, sttVramCb }}, snAudio, {{ selectedModel: "gemma-e4b", activeModel: "", listening: false, mode: "realtime" }});
assert.equal(nativeInWrap.style.display, "inline-flex");
assert.equal(nativeOutWrap.style.display, "none");
assert.equal(ttsVramWrap.style.display, "inline-flex");
assert.equal(ttsVramCb.checked, true);
assert.equal(ttsVramCb.disabled, false);
assert.equal(sttVramWrap.style.display, "inline-flex");
assert.equal(sttVramCb.checked, true);
assert.equal(toggleBtn.textContent, "Start");
assert.equal(toggleBtn.disabled, false);

const s1 = await window.__owuiCheckVoiceLlm("", "standard");
window.__owuiSyncVoiceLlmControls({{ selEl: sel, toggleBtn, nativeInWrap, nativeInCb, nativeOutWrap, nativeOutCb, ttsVramWrap, ttsVramCb, sttVramWrap, sttVramCb }}, s1, {{ selectedModel: "model-a", activeModel: "model-a", listening: false, mode: "standard" }});
assert.equal(sel.value, "model-a");
assert.equal(sel.disabled, false);
assert.equal(ttsVramWrap.style.display, "inline-flex");
assert.equal(sttVramWrap.style.display, "inline-flex");
assert.equal(toggleBtn.textContent, "Start");
assert.equal(toggleBtn.disabled, false);

// Selecting another model enables Start without triggering prepare eagerly
window.__owuiSyncVoiceLlmControls({{ selEl: sel, toggleBtn, nativeInWrap, nativeInCb, nativeOutWrap, nativeOutCb }}, s1, {{ selectedModel: "model-b", activeModel: "model-a", listening: false, mode: "standard" }});
assert.equal(sel.value, "model-b");
assert.equal(toggleBtn.textContent, "Start");
assert.equal(toggleBtn.disabled, false);
assert.equal(prepCalls, 0);

// No active loaded eligible model still keeps Start enabled when a model is selected (Start auto-prepares)
const sNoActive = {{ ready: false, status: "load_required", active_model: null, eligible_models: s1.eligible_models }};
window.__owuiSyncVoiceLlmControls({{ selEl: sel, toggleBtn }}, sNoActive, {{ selectedModel: "model-b", activeModel: "", listening: false, mode: "standard" }});
assert.equal(toggleBtn.textContent, "Start");
assert.equal(toggleBtn.disabled, false);

// Empty selection disables Start
window.__owuiSyncVoiceLlmControls({{ selEl: sel, toggleBtn }}, sNoActive, {{ selectedModel: "", activeModel: "", listening: false, mode: "standard" }});
assert.equal(toggleBtn.disabled, true);

// When started with active model: snaps back to model-a, Start shows Stop, STT/TTS/Coach/VRAM checkboxes lock
window.__owuiSyncVoiceLlmControls({{ selEl: sel, toggleBtn, ttsVramWrap, ttsVramCb, sttVramWrap, sttVramCb }}, s1, {{ selectedModel: "model-a", activeModel: "model-a", listening: true, mode: "realtime" }});
window.__owuiApplyVoiceLockDom(true, lockEls);
assert.equal(sel.disabled, true);
assert.equal(ttsVramCb.disabled, true);
assert.equal(sttVramCb.disabled, true);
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
window.__owuiSyncVoiceLlmControls({{ selEl: sel, toggleBtn, ttsVramWrap, ttsVramCb, sttVramWrap, sttVramCb }}, s1, {{ selectedModel: "model-a", activeModel: "model-a", listening: false, mode: "realtime" }});
window.__owuiApplyVoiceLockDom(false, lockEls);
assert.equal(sel.disabled, false);
assert.equal(ttsVramCb.disabled, false);
assert.equal(sttVramCb.disabled, false);
assert.equal(toggleBtn.textContent, "Start");
assert.equal(sttSel.disabled, false);
assert.equal(ttsCb.disabled, false);
assert.equal(syncBtn.disabled, false);
assert.equal(coachBtns[0].disabled, false);

// Start/Ensure of model-b prepares (with tts_vram & stt_vram in realtime mode) and polls until ready
const states = [];
const res = await window.__owuiEnsureVoiceLlmReady("realtime", "model-b", (sn) => states.push(sn.status), () => false, {{ pollMs: 110, ttsVram: true, sttVram: false }});
assert.equal(prepCalls, 1);
assert.equal(globalThis.__lastPrepBody?.tts_vram, true);
assert.equal(globalThis.__lastPrepBody?.stt_vram, false);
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

// STT & TTS cascade pre-caps-load guardrail (must NOT coerce before caps load)
const preStt = window.__owuiApplySttCascade(null, "base.en", "fr", [["en", "English"], ["fr", "French"]]);
assert.equal(preStt.capsLoaded, false);
assert.equal(preStt.coerced, false);
assert.equal(preStt.nextLang, "fr");

const preTts = window.__owuiGetTtsCascadeMeta(null, {{ preset: "", engine: "kokoro", language: "fr", voice: "af_heart" }}, [["en", "English"], ["fr", "French"]]);
assert.equal(preTts.capsLoaded, false);
assert.equal(preTts.coerced, false);
assert.equal(preTts.nextEngine, "kokoro");

const sampleCaps = {{
  active_stt_preset: "stt-default",
  stt_languages: [{{ code: "en", label: "English" }}, {{ code: "fr", label: "French" }}, {{ code: "hi", label: "Hindi" }}],
  stt_presets: [
    {{ id: "stt-default", display_name: "Multilingual STT", profile_mode: "auto", supports_auto: true, default_language: "", supported_languages: ["en", "fr", "hi"] }},
    {{ id: "stt-en", display_name: "English STT", profile_mode: "english_only", english_only: true, supports_auto: false, default_language: "en", supported_languages: ["en"] }}
  ],
  stt_model_options: [
    {{ id: "base.en", display_name: "base.en", english_only: true, supports_auto: false, supported_languages: ["en"] }},
    {{ id: "large-v3-turbo", display_name: "large-v3-turbo", english_only: false, supports_auto: true, supported_languages: ["en", "fr", "hi"] }}
  ],
  active_tts_preset: "tts-multi",
  tts_languages: [{{ code: "en", label: "English" }}, {{ code: "fr", label: "French" }}, {{ code: "hi", label: "Hindi" }}],
  tts_presets: [
    {{ id: "tts-multi", display_name: "Multilingual TTS", engine_strategy: "registry_route", routing_strategy: "auto", default_language: "en", supported_engines: ["piper", "kokoro"], supported_languages: ["en", "fr", "hi"] }},
    {{ id: "tts-piper", display_name: "Piper Only", engine_strategy: "pinned_engine", routing_strategy: "auto", default_language: "en", supported_engines: ["piper"], supported_languages: ["en", "fr", "hi"] }},
    {{ id: "tts-kokoro", display_name: "Kokoro HD", engine_strategy: "pinned_engine", routing_strategy: "auto", default_language: "en", supported_engines: ["kokoro"], supported_languages: ["en"] }}
  ],
  tts_engines: [
    {{ engine_name: "piper", display_name: "Piper", operational_status: "ready", voice_count: 2, supported_languages: ["en", "fr", "hi"], supports_auto: true }},
    {{ engine_name: "kokoro", display_name: "Kokoro", operational_status: "ready", voice_count: 1, supported_languages: ["en"], supports_auto: true }}
  ],
  tts_voices: [
    {{ id: "af_heart", name: "Heart", engine: "kokoro", language: "en", locale: "en-us", gender: "female", quality: "high", is_default_for_language: true }},
    {{ id: "en_US-lessac-medium", name: "Lessac", engine: "piper", language: "en", locale: "en-us", gender: "female", quality: "medium", is_default_for_language: true }},
    {{ id: "fr_FR-siwis-medium", name: "Siwis", engine: "piper", language: "fr", locale: "fr-fr", gender: "female", quality: "medium", is_default_for_language: true }}
  ]
}};

// STT cascade: .en model drops Auto & coerces 'fr' or '' to 'en'
const sttEn1 = window.__owuiApplySttCascade(sampleCaps, "base.en", "fr", []);
assert.equal(sttEn1.capsLoaded, true);
assert.equal(sttEn1.supportsAuto, false);
assert.deepEqual(sttEn1.rows, [["en", "English"]]);
assert.equal(sttEn1.nextLang, "en");
assert.equal(sttEn1.coerced, true);

const sttEnAuto = window.__owuiApplySttCascade(sampleCaps, "base.en", "", []);
assert.equal(sttEnAuto.nextLang, "en");
assert.equal(sttEnAuto.coerced, true);

const sttMulti = window.__owuiApplySttCascade(sampleCaps, "large-v3-turbo", "fr", []);
assert.equal(sttMulti.supportsAuto, true);
assert.equal(sttMulti.rows[0][0], "");
assert.equal(sttMulti.nextLang, "fr");
assert.equal(sttMulti.coerced, false);

// STT Auto option restricts language dropdown to Auto only & coerces non-empty lang -> ''
const sttAutoOnly = window.__owuiApplySttCascade(sampleCaps, "", "fr", []);
assert.deepEqual(sttAutoOnly.rows, [["", "Auto"]]);
assert.equal(sttAutoOnly.nextLang, "");
assert.equal(sttAutoOnly.coerced, true);

// TTS Auto option restricts language & voice dropdowns to Auto only
const ttsAutoOnly = window.__owuiGetTtsCascadeMeta(sampleCaps, {{ preset: "", engine: "", language: "en", voice: "af_heart" }}, []);
assert.equal(ttsAutoOnly.nextTarget, "");
assert.deepEqual(ttsAutoOnly.langRows, [["", "Auto"]]);
assert.deepEqual(ttsAutoOnly.voiceRows, [["", "Auto"]]);
assert.equal(ttsAutoOnly.nextLang, "");
assert.equal(ttsAutoOnly.nextVoice, "");
assert.equal(ttsAutoOnly.coerced, true);

// Combined TTS cascade: engine:kokoro filters languages to ['en'] & voices to Heart, coercing incompatible 'fr' -> 'en'
const ttsK = window.__owuiGetTtsCascadeMeta(sampleCaps, {{ target: "engine:kokoro", language: "fr", voice: "fr_FR-siwis-medium" }}, []);
assert.equal(ttsK.capsLoaded, true);
assert.equal(ttsK.nextTarget, "engine:kokoro");
assert.equal(ttsK.nextPreset, "");
assert.equal(ttsK.nextEngine, "kokoro");
assert.equal(ttsK.nextLang, "en");
assert.equal(ttsK.nextVoice, "");
assert.equal(ttsK.coerced, true);
assert.deepEqual(ttsK.langRows, [["", "Auto"], ["en", "English"]]);
assert.deepEqual(ttsK.voiceRows.map(r => r[0]), ["", "af_heart"]);

// Switching from Kokoro voice to pinned Piper preset coerces engine & voice cleanly
const ttsP = window.__owuiGetTtsCascadeMeta(sampleCaps, {{ target: "preset:tts-piper", language: "en", voice: "af_heart" }}, []);
assert.equal(ttsP.nextTarget, "preset:tts-piper");
assert.equal(ttsP.nextPreset, "tts-piper");
assert.equal(ttsP.nextEngine, "");
assert.equal(ttsP.nextLang, "en");
assert.equal(ttsP.nextVoice, "");
assert.equal(ttsP.coerced, true);
assert.deepEqual(ttsP.voiceRows.map(r => r[0]), ["", "en_US-lessac-medium"]);

// TTS Auto language: only Auto (and multilingual voices if engine has them) appear in Voice dropdown
const ttsPiperAutoLang = window.__owuiGetTtsCascadeMeta(sampleCaps, {{ target: "engine:piper", language: "", voice: "en_US-lessac-medium" }}, []);
assert.equal(ttsPiperAutoLang.nextLang, "");
assert.deepEqual(ttsPiperAutoLang.voiceRows, [["", "Auto"]]);
assert.equal(ttsPiperAutoLang.nextVoice, "");
assert.equal(ttsPiperAutoLang.coerced, true);

const multiVoiceCaps = {{
  ...sampleCaps,
  tts_engines: [
    ...sampleCaps.tts_engines,
    {{ engine_name: "xtts", display_name: "XTTS", operational_status: "ready", voice_count: 2, supported_languages: ["en", "fr"], supports_auto: true }}
  ],
  tts_voices: [
    ...sampleCaps.tts_voices,
    {{ id: "xtts_en", name: "XTTS En", engine: "xtts", language: "en" }},
    {{ id: "xtts_multi", name: "XTTS Multi", engine: "xtts", language: "multilingual" }}
  ]
}};
const ttsXttsAuto = window.__owuiGetTtsCascadeMeta(multiVoiceCaps, {{ target: "engine:xtts", language: "", voice: "xtts_en" }}, []);
assert.equal(ttsXttsAuto.nextLang, "");
assert.deepEqual(ttsXttsAuto.voiceRows.map(r => r[0]), ["", "xtts_multi"]);
assert.equal(ttsXttsAuto.nextVoice, "");
assert.equal(ttsXttsAuto.coerced, true);

// Capability feature visibility gating for Coach, LLM selector, STT, TTS, and Sync
const makeVisEl = () => ({{ classList: {{ s: new Set(["hidden"]), toggle(c, v) {{ v ? this.s.add(c) : this.s.delete(c); }} }}, style: {{ display: "none" }} }});
const selWrap = makeVisEl();
window.__owuiSyncVoiceLlmControls({{ selWrap, selEl: sel, toggleBtn }}, {{ _legacy_gateway: true, llm_selection_supported: false, ready: true, eligible_models: [] }}, {{ listening: false, mode: "standard" }});
assert.equal(selWrap.style.display, "none");
assert.equal(toggleBtn.textContent, "Start");
assert.equal(toggleBtn.disabled, false);

window.__owuiSyncVoiceLlmControls({{ selWrap, selEl: sel, toggleBtn }}, s1, {{ selectedModel: "model-a", activeModel: "model-a", listening: false, mode: "standard" }});
assert.equal(selWrap.style.display, "inline-flex");

const visStt = makeVisEl(), visTts = makeVisEl(), visSync = makeVisEl(), origById = document.getElementById;
const fakeCoach = makeVisEl();
document.getElementById = (id) => (id === "speech-coach-live-container" ? fakeCoach : origById(id));
const fPartial = window.__owuiSyncVoiceFeatureDom({{ sttPill: visStt, ttsPill: visTts, syncBtn: visSync }}, {{ features: {{ stt_selection: true, tts_selection: false, speech_coach: false }} }}, false);
assert.equal(fPartial.stt, true);
assert.equal(fPartial.tts, false);
assert.equal(fPartial.coach, false);
assert.equal(visStt.style.display, "inline-flex");
assert.equal(visTts.style.display, "none");
assert.equal(visSync.style.display, "none");
assert.equal(fakeCoach.style.display, "none");
const fFull = window.__owuiSyncVoiceFeatureDom({{ sttPill: visStt, ttsPill: visTts, syncBtn: visSync }}, {{ features: {{ stt_selection: true, tts_selection: true, speech_coach: true }} }}, false);
assert.equal(fFull.coach, true);
assert.equal(visTts.style.display, "inline-flex");
assert.equal(visSync.style.display, "inline-flex");
assert.equal(fakeCoach.style.display, "inline-flex");
document.getElementById = origById;

// Voice lock disables engine/lang/voice selects
const ttsEngineSel = makeNode("select"), ttsVoiceSel = makeNode("select");
window.__owuiApplyVoiceLockDom(true, {{ ...lockEls, ttsEngineSel, ttsVoiceSel }});
assert.equal(ttsEngineSel.disabled, true);
assert.equal(ttsVoiceSel.disabled, true);
window.__owuiApplyVoiceLockDom(false, {{ ...lockEls, ttsEngineSel, ttsVoiceSel }});
assert.equal(ttsEngineSel.disabled, false);
assert.equal(ttsVoiceSel.disabled, false);

// Live captions: user keeps full scrollable text; assistant splits long response into timed segments
const capBox = makeVisEl(), capREl = {{ ...makeVisEl(), textContent: "" }}, capTEl = {{ ...makeVisEl(), textContent: "", scrollTop: 99 }};
const capSt = {{}};
const longUser = "First sentence from user asking a long detailed question about audio pipeline and caption scrolling behavior. Second sentence continues here so total exceeds three lines without any truncation.";
window.__owuiRenderLiveCaptions(capBox, capREl, capTEl, "You", longUser, capSt);
assert.equal(capBox.classList.s.has("hidden"), false);
assert.equal(capREl.textContent, "You");
assert.equal(capTEl.textContent, longUser);
assert.equal(capTEl.scrollTop, 0);

const longAsst = "This is the first complete sentence of a detailed assistant reply that should stay readable on screen without overflowing. Here is the second independent sentence explaining the next part clearly. And finally here is the third sentence concluding the explanation.";
const split = window.__owuiSplitCaptionSegments(longAsst, 125);
assert.ok(split.segments.length >= 2);
assert.ok(split.segments.every(sg => sg.length <= 125));
assert.equal(split.weights[split.weights.length - 1], 1);

const drivenSegs = [];
const mockAudio = {{ duration: 10, currentTime: 0, src: "blob:test" }};
const stopDrv = window.__owuiDriveAudioCaptions(longAsst, {{ maxChars: 125, getAudioEl: () => mockAudio }}, s0 => drivenSegs.push(s0));
assert.equal(drivenSegs[0], split.segments[0]);
mockAudio.currentTime = 8.5;
await new Promise(r0 => setTimeout(r0, 180));
assert.equal(drivenSegs[drivenSegs.length - 1], split.segments[split.segments.length - 1]);
stopDrv();

// Timer-driven streaming/Realtime response caption starts at segment 0 cleanly and clears on empty reset
window.__owuiRenderLiveCaptions(capBox, capREl, capTEl, "Assistant", longAsst, capSt);
assert.equal(capREl.textContent, "Speaking");
assert.ok(capTEl.textContent.length <= 145);
assert.ok(longAsst.startsWith(capTEl.textContent));
window.__owuiRenderLiveCaptions(capBox, capREl, capTEl, "", "", capSt);
assert.equal(capBox.classList.s.has("hidden"), true);
assert.equal(capTEl.textContent, "");

console.log("STEP9_NODE_OK");
"""
        proc = subprocess.run([node_bin, "--input-type=module", "-e", script], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertIn("STEP9_NODE_OK", proc.stdout)

    def test_speech_coach_follows_stt_and_detected_language_without_click_cycling(self):
        import build_openwebui_v0135_speech_coach_v2_patch as sc2  # noqa: E402

        sc2_src = (SCRIPTS_DIR / "build_openwebui_v0135_speech_coach_v2_patch.py").read_text(encoding="utf-8")
        self.assertNotIn("langBtn.onclick", sc2_src)
        self.assertIn('<span id="speech-coach-lang-btn"', sc2_src)
        rt_js = sc2.SPEECH_COACH_V2_RUNTIME_JS
        self.assertNotIn("setInterval(", rt_js)
        self.assertIn("window.__owuiSyncCoachOverlayState", rt_js)
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node binary required")
        script = f"""
import assert from "node:assert/strict";
const ls = new Map([["speech_coach_enabled", "true"], ["speech_coach_mode", "interactive"]]);
globalThis.localStorage = {{
  token: "tok",
  getItem: k => ls.has(k) ? ls.get(k) : null,
  setItem: (k, v) => ls.set(k, String(v))
}};
const sttSelect = {{ value: "fr", options: [{{ value: "", textContent: "Auto" }}, {{ value: "fr", textContent: "French" }}, {{ value: "hi", textContent: "Hindi" }}] }};
const container = {{ innerHTML: "", className: "", id: "speech-coach-live-container" }};
const langEl = {{ id: "speech-coach-lang-btn", onclick: null }};
const feedbackBox = {{ className: "", innerHTML: "" }};
const toggleBtn = {{ onclick: null }};
const domMap = new Map([
  ["speech-coach-live-container", container],
  ["speech-coach-lang-btn", langEl],
  ["speech-coach-feedback-box", feedbackBox],
  ["speech-coach-toggle-btn", toggleBtn],
]);
globalThis.document = {{
  querySelector: sel => sel === '[data-testid="call-stt-language"]' ? sttSelect : null,
  getElementById: id => domMap.get(id) || null
}};
globalThis.window = globalThis;
const postedForms = [];
globalThis.FormData = class {{ constructor() {{ this.fields = {{}}; }} append(k, v) {{ this.fields[k] = v; }} }};
globalThis.fetch = async (url, opts) => {{
  postedForms.push(opts.body.fields);
  return {{ ok: true, async json() {{ return {{ text: "namaste" }}; }} }};
}};
{rt_js}

// 1) Fixed STT language 'fr' -> displays Français, uses 'fr', badge has no click handler
window.__owuiSyncCoachLangFromStt("fr");
window.__renderSpeechCoachLivePill();
assert.ok(container.innerHTML.includes("Français"));
assert.equal(langEl.onclick, null);
assert.equal(window.__owuiGetCoachTtsLanguage(), "fr");

// 2) Switch STT to Auto -> clears previous fixed/detected language, shows Auto, omits forced language/target_language
sttSelect.value = "";
window.__owuiSyncCoachLangFromStt("");
window.__renderSpeechCoachLivePill();
assert.ok(container.innerHTML.includes(">Auto<"));
assert.equal(window.__owuiGetCoachTtsLanguage(), null);
await window.__owuiTranscribeCoach("tok", "blob", "", false, "");
assert.equal("language" in postedForms[0], false);
assert.equal("target_language" in postedForms[0], false);

// 3) Spoken turn while STT=Auto detects 'hi' -> updates to 'Auto · हिन्दी' and preserves across idempotent Auto re-syncs
window.__owuiFormatCoachPrompt({{
  text: "नमस्ते",
  language: "hi",
  speech_analysis: {{ language: {{ detected: "hi", effective: "hi" }}, metrics: {{ speech_rate_wpm: 110, pause_count: 0, filler_words: [] }}, fluency: {{ rating: "good" }} }}
}});
assert.ok(container.innerHTML.includes("Auto · हिन्दी"));
assert.equal(window.__owuiGetCoachTtsLanguage(), "hi");
assert.equal(window.__owuiConsumeCoachConfig().target_language, "hi");
window.__owuiSyncCoachLangFromStt("");
assert.equal(window.__speech_coach_detected_lang, "hi");

console.log("COACH_LANG_NODE_OK");
"""
        proc = subprocess.run([node_bin, "--input-type=module", "-e", script], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertIn("COACH_LANG_NODE_OK", proc.stdout)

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

    def test_audio_init_tts_openai_preserves_explicit_model_and_engine(self):
        orig_modules = dict(sys.modules)
        captured_posts = []

        class _FakeConfig:
            @staticmethod
            async def get(key):
                return {
                    "audio.tts.model": "admin-default-tts",
                    "audio.tts.voice": "admin-default-voice",
                    "audio.tts.openai.params": {},
                    "audio.tts.openai.api_key": "gw-key",
                    "audio.tts.openai.api_base_url": "http://gateway-mock:8000/v1",
                }.get(key)

        class _FakeResp:
            status = 200
            headers = {"Content-Type": "audio/wav"}

            def raise_for_status(self):
                return None

            async def read(self):
                return b"RIFF0000WAVE"

        class _FakeSession:
            async def post(self, url, json=None, headers=None, ssl=None):
                captured_posts.append((url, json, headers))
                return _FakeResp()

        class _FakeAioFile:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return False

            async def write(self, data):
                return None

        class _DummyRouter:
            def __getattr__(self, _name):
                return lambda *a, **k: (lambda fn: fn)

            def include_router(self, *a, **k):
                return None

        def _stub(name, attrs):
            mod = types.ModuleType(name)
            for k, v in attrs.items():
                setattr(mod, k, v)
            sys.modules[name] = mod

        _stub("aiofiles", {"open": lambda *a, **k: _FakeAioFile()})
        _stub("aiohttp", {"ClientTimeout": lambda **kw: kw})
        _stub("fastapi", {
            "APIRouter": lambda: _DummyRouter(),
            "Body": lambda *a, **k: None,
            "Depends": lambda *a, **k: None,
            "File": lambda *a, **k: None,
            "Form": lambda *a, **k: None,
            "HTTPException": lambda code, msg="": RuntimeError(f"{code}: {msg}"),
            "Request": object,
            "UploadFile": object,
            "status": types.SimpleNamespace(HTTP_400_BAD_REQUEST=400, HTTP_500_INTERNAL_SERVER_ERROR=500),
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
        _stub("open_webui.constants", {"ERROR_MESSAGES": types.SimpleNamespace()})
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

        spec = importlib.util.spec_from_file_location("owui_test_audio_init", PATCHES_V0135 / "audio_init.py")
        ai_mod = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(ai_mod)
        finally:
            for k in list(sys.modules):
                if k not in orig_modules:
                    del sys.modules[k]
            sys.modules.update(orig_modules)

        req_explicit = types.SimpleNamespace(headers={})

        async def _run():
            # 1) Explicit model + engine + voice preserved
            p1 = {"input": "hello", "model": "tts-kokoro", "engine": "kokoro", "voice": "af_heart", "language": "en"}
            await ai_mod._tts_openai(req_explicit, dict(p1), Path("/tmp/t1.wav"), Path("/tmp/t1.json"), None)
            # 2) Blank/missing model falls back to admin config AUDIO_TTS_MODEL
            p2 = {"input": "hello", "model": "  ", "engine": "piper", "voice": "auto"}
            await ai_mod._tts_openai(req_explicit, dict(p2), Path("/tmp/t2.wav"), Path("/tmp/t2.json"), None)

        asyncio.run(_run())
        self.assertEqual(len(captured_posts), 2)
        self.assertEqual(captured_posts[0][1]["model"], "tts-kokoro")
        self.assertEqual(captured_posts[0][1]["engine"], "kokoro")
        self.assertEqual(captured_posts[0][1]["voice"], "af_heart")
        self.assertEqual(captured_posts[1][1]["model"], "admin-default-tts")
        self.assertEqual(captured_posts[1][1]["engine"], "piper")

    def test_audio_realtime_validates_tts_preset_engine_and_voice_regex(self):
        rt_mod, _ = _load_audio_modules()
        self.assertIsNotNone(rt_mod._TTS_ENGINE_RE.fullmatch("kokoro"))
        self.assertIsNotNone(rt_mod._TTS_ENGINE_RE.fullmatch("sherpa_onnx"))
        self.assertIsNone(rt_mod._TTS_ENGINE_RE.fullmatch("bad engine!"))
        self.assertIsNotNone(rt_mod._TTS_VOICE_RE.fullmatch("en_US-lessac-medium"))
        self.assertIsNotNone(rt_mod._TTS_VOICE_RE.fullmatch("af_heart"))
        self.assertIsNone(rt_mod._TTS_VOICE_RE.fullmatch("bad voice\n"))
        rt_src = (PATCHES_V0135 / "audio_realtime.py").read_text(encoding="utf-8")
        self.assertIn("elif tts_voice_auto and (tts_preset or tts_engine or not override.voice):", rt_src)
        self.assertIn("**({'preset': tts_preset} if tts_preset else {}),", rt_src)
        self.assertIn("**({'engine': tts_engine} if tts_engine else {}),", rt_src)

    def test_asset_versioner_strips_stale_and_dangling_source_maps(self):
        import tempfile

        spec = importlib.util.spec_from_file_location("owui_test_av", PATCHES_V0135 / "asset_versioner.py")
        av = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(av)

        with tempfile.TemporaryDirectory() as td:
            bdir = Path(td)
            chunks = bdir / "_app" / "immutable" / "chunks"
            entry = bdir / "_app" / "immutable" / "entry"
            vis = bdir / "visualizations"
            chunks.mkdir(parents=True)
            entry.mkdir(parents=True)
            vis.mkdir(parents=True)

            (chunks / "B1EqPYAs.js").write_text("export const x=1;\n//# sourceMappingURL=B1EqPYAs.js.map\n", encoding="utf-8")
            (chunks / "CaoI0pp2.js").write_text("export const y=2;\n//# sourceMappingURL=CaoI0pp2.js.map\n", encoding="utf-8")
            (entry / "start.BDtwWc3v.js").write_text("export const s=1;\n//# sourceMappingURL=start.BDtwWc3v.js.map\n", encoding="utf-8")
            (entry / "start.BDtwWc3v.js.map").write_text('{"version":3,"file":"start.BDtwWc3v.js","sources":[],"names":[],"mappings":""}', encoding="utf-8")
            (chunks / "good.js").write_text("export const g=1;\n//# sourceMappingURL=good.js.map\n", encoding="utf-8")
            (chunks / "good.js.map").write_text('{"version":3,"file":"good.js","sources":["src/good.js"],"mappings":"AAAA"}', encoding="utf-8")
            (vis / "chart.umd.min.js").write_text("!function(){}()\n//# sourceMappingURL=chart.umd.min.js.map\n", encoding="utf-8")
            (vis / "valid.js").write_text("!function(){}()\n//# sourceMappingURL=valid.js.map\n", encoding="utf-8")
            (vis / "valid.js.map").write_text("{}", encoding="utf-8")

            mapping = av.version_build_assets(bdir, seeds=("B1EqPYAs.js", "CaoI0pp2.js"))
            ver_b1 = (bdir / mapping["_app/immutable/chunks/B1EqPYAs.js"]).read_text(encoding="utf-8")
            self.assertNotIn("sourceMappingURL", ver_b1)
            self.assertNotIn("sourceMappingURL", (vis / "chart.umd.min.js").read_text(encoding="utf-8"))
            self.assertNotIn("sourceMappingURL", (entry / "start.BDtwWc3v.js").read_text(encoding="utf-8"))
            self.assertIn("sourceMappingURL=good.js.map", (chunks / "good.js").read_text(encoding="utf-8"))
            self.assertIn("sourceMappingURL=valid.js.map", (vis / "valid.js").read_text(encoding="utf-8"))

            av.restore_previous_versioning(bdir)
            self.assertIn("sourceMappingURL=chart.umd.min.js.map", (vis / "chart.umd.min.js").read_text(encoding="utf-8"))
            self.assertIn("sourceMappingURL=start.BDtwWc3v.js.map", (entry / "start.BDtwWc3v.js").read_text(encoding="utf-8"))

    def test_audio_init_capabilities_feature_flags_by_configured_api(self):
        orig_modules = dict(sys.modules)
        cfg_values = {
            "audio.stt.engine": "openai",
            "audio.tts.engine": "openai",
            "audio.stt.openai.api_base_url": "https://api.openai.com/v1",
            "audio.stt.openai.api_key": "sk-openai",
            "audio.tts.openai.api_base_url": "http://gateway-test:8000/v1",
            "audio.tts.openai.api_key": "gw-key",
            "audio.realtime.provider": "openai",
            "audio.realtime.openai.api_base_url": "https://api.openai.com/v1",
            "audio.realtime.openai.api_key": "sk-openai",
        }
        probed_urls = []

        class _FakeConfig:
            @staticmethod
            async def get(key, default=None):
                return cfg_values.get(key, default)

        class _CapsResp:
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
                probed_urls.append(url)
                return _CapsResp({
                    "stt_models": ["large-v3-turbo"],
                    "stt_presets": [{"id": "stt-default"}],
                    "tts_presets": [{"id": "tts-kokoro"}],
                    "tts_engines": [{"engine_name": "kokoro", "supported_languages": ["en"]}],
                    "tts_voices": [{"id": "af_heart", "engine": "kokoro", "language": "en"}],
                    "features": {"stt_selection": True, "tts_selection": True, "speech_coach": True},
                })

        class _DummyRouter:
            def __getattr__(self, _name):
                return lambda *a, **k: (lambda fn: fn)

        def _stub(name, attrs):
            mod = types.ModuleType(name)
            for k, v in attrs.items():
                setattr(mod, k, v)
            sys.modules[name] = mod

        _stub("aiofiles", {"open": MagicMock()})
        _stub("aiohttp", {"ClientTimeout": lambda **kw: kw, "ClientResponseError": Exception})
        _stub("fastapi", {"APIRouter": lambda: _DummyRouter(), "Body": lambda *a, **k: None, "Depends": lambda *a, **k: None, "File": lambda *a, **k: None, "Form": lambda *a, **k: None, "HTTPException": RuntimeError, "Request": object, "UploadFile": object, "status": types.SimpleNamespace(HTTP_400_BAD_REQUEST=400, HTTP_403_FORBIDDEN=403, HTTP_404_NOT_FOUND=404)})
        _stub("fastapi.responses", {"FileResponse": MagicMock()})
        _stub("pydantic", {"BaseModel": object, "Field": lambda *a, **k: None})
        _stub("open_webui", {})
        _stub("open_webui.config", {
            "CACHE_DIR": Path("/tmp"), "DEFAULT_REALTIME_TTS_PROMPT_TEMPLATE": "", "ELEVENLABS_API_BASE_URL": "",
            "WHISPER_COMPUTE_TYPE": "int8", "WHISPER_LANGUAGE": "", "WHISPER_MODEL_AUTO_UPDATE": False,
            "WHISPER_MODEL_DIR": Path("/tmp"), "WHISPER_MULTILINGUAL": False, "WHISPER_VAD_FILTER": False,
        })
        _stub("open_webui.constants", {"ERROR_MESSAGES": types.SimpleNamespace()})
        _stub("open_webui.env", {
            "AIOHTTP_CLIENT_SESSION_SSL": False, "AIOHTTP_CLIENT_TIMEOUT": 30, "AIOHTTP_CLIENT_TIMEOUT_MODEL_LIST": 5,
            "AIOHTTP_FILE_STREAM_CHUNK_SIZE": 65536, "BYPASS_PYDUB_PREPROCESSING": False, "DEVICE_TYPE": "cpu",
            "ENABLE_FORWARD_USER_INFO_HEADERS": False, "ENV": "test", "USE_SLIM": True,
        })
        _stub("open_webui.events", {"EVENTS": MagicMock(), "publish_event": AsyncMock()})
        _stub("open_webui.models", {})
        _stub("open_webui.models.config", {"Config": _FakeConfig})
        _stub("open_webui.routers", {})
        _stub("open_webui.routers.audio", {})
        _stub("open_webui.routers.audio.realtime", {"router": _DummyRouter()})
        _stub("open_webui.utils", {})
        _stub("open_webui.utils.auth", {"get_admin_user": lambda: None, "get_verified_user": lambda: None})
        _stub("open_webui.utils.access_control", {"has_permission": AsyncMock(return_value=True)})
        _stub("open_webui.utils.headers", {"include_user_info_headers": lambda h, u: h})
        _stub("open_webui.utils.json_codec", {"JSONCodec": json})
        _stub("open_webui.utils.misc", {"strict_match_mime_type": lambda *a: True})
        _stub("open_webui.utils.session_pool", {"get_session": AsyncMock(return_value=_FakeSession())})

        spec = importlib.util.spec_from_file_location("owui_test_audio_caps", PATCHES_V0135 / "audio_init.py")
        ai_mod = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(ai_mod)
        finally:
            for k in list(sys.modules):
                if k not in orig_modules:
                    del sys.modules[k]
            sys.modules.update(orig_modules)

        req = types.SimpleNamespace(headers={})
        res_split = asyncio.run(ai_mod.get_audio_capabilities(req, None))
        # STT points at api.openai.com (skipped), TTS points at Gateway (probed!)
        self.assertEqual(probed_urls, ["http://gateway-test:8000/v1/audio/capabilities"])
        self.assertTrue(res_split["gateway_supported"])
        self.assertFalse(res_split["features"]["stt_selection"])
        self.assertFalse(res_split["features"]["speech_coach"])
        self.assertTrue(res_split["features"]["tts_selection"])
        self.assertFalse(res_split["features"]["realtime_stt_selection"])

        # Pure OpenAI config disables all Gateway features without probing api.openai.com
        probed_urls.clear()
        cfg_values["audio.tts.openai.api_base_url"] = "https://api.openai.com/v1"
        res_openai = asyncio.run(ai_mod.get_audio_capabilities(req, None))
        self.assertEqual(probed_urls, [])
        self.assertFalse(res_openai["gateway_supported"])
        self.assertFalse(res_openai["features"]["stt_selection"])
        self.assertFalse(res_openai["features"]["tts_selection"])
        self.assertFalse(res_openai["features"]["speech_coach"])

    def test_middleware_skips_enable_thinking_false_for_instruct_models(self):
        import ast
        mw_path = PATCHES_V0135 / "middleware.py"
        src = mw_path.read_text(encoding="utf-8")
        ast.parse(src, filename=str(mw_path))
        self.assertIn("_voice_model_hint", src)
        self.assertIn("'instruct' in _voice_model_hint and 'thinking' not in _voice_model_hint", src)
        self.assertIn("voice_input_audio", src)
        self.assertIn("input_audio", src)
        self.assertIn("direct microphone audio", src)
        b1_src = (PATCHES_V0135 / "B1EqPYAs.js").read_text(encoding="utf-8")
        self.assertIn("owui:voice-transcript-update", b1_src)
        self.assertIn("_useNativeAudio=Boolean(window.__owuiModelSupportsRawAudio?.(_actLlm)&&window.__owuiIsNativeAudioInEnabled?.())", b1_src)
        self.assertIn("if(!_auCur()&&!_auBlk()&&!_needsCoachWait&&_useNativeAudio)", b1_src)
        self.assertIn('data-testid="call-lock-controls"', b1_src)
        self.assertIn('data-testid="call-native-audio-in"', b1_src)
        self.assertIn('data-testid="call-native-audio-out"', b1_src)
        self.assertIn("if(_wasRec){r(z,!1);Ie=!0;r(D,!0);te&&te.state===\"recording\"&&te.stop()}", b1_src)
        self.assertIn('this.muted&&(this.send({type:this.connected?"input_audio_buffer.commit":"input_audio_buffer.clear"}),this.flush())', b1_src)
        self.assertNotIn('!e(fe)&&e(gt)&&(r(gt,!1),e(D)&&r(D,!1))', b1_src)
        self.assertNotIn("let gt=u(!1);", b1_src)
        self.assertNotIn("window.__owuiResolveDefaultSttModel", b1_src)
        self.assertNotIn("window.__owuiFillLangSelect", b1_src)
        self.assertNotIn("window.__owuiSetSttLanguage", b1_src)
        self.assertNotIn("window.__owuiVoiceLlmBadgeText", b1_src)
        self.assertEqual(b1_src.count("window.__owuiFillModelSelect="), 1)
        self.assertIn("_rtPrevLlmSig", b1_src)
        self.assertIn("_rtPrevCfgSig", b1_src)
        self.assertIn("window.__owuiSyncCoachOverlayState", b1_src)
        self.assertIn("window.__owuiGetActiveTtsConfig", b1_src)
        self.assertIn("[Voice audio — transcript unavailable]", b1_src)
        self.assertIn("_FALLBACK_UNTRANSCRIBED_VOICE_NOTE", src)
        self.assertIn("_strip_voice_placeholder_from_text", src)

    def test_practice_listen_button_inherits_active_tts_config_and_falls_back(self):
        import build_openwebui_v0135_speech_coach_v2_patch as sc2  # noqa: E402
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node binary unavailable")
        script = f"""
import assert from "node:assert/strict";
const ls = new Map([["speech_coach_enabled", "true"], ["speech_coach_mode", "practice"]]);
globalThis.localStorage = {{ token: "tok", getItem: k => ls.has(k) ? ls.get(k) : null, setItem: (k, v) => ls.set(k, String(v)) }};
const container = {{ innerHTML: "", className: "", id: "speech-coach-live-container" }};
const listenBtn = {{ disabled: false, innerHTML: "", onclick: null }};
const domMap = new Map([
  ["speech-coach-live-container", container],
  ["speech-coach-listen-btn", listenBtn],
]);
globalThis.document = {{
  querySelector: () => null,
  getElementById: id => domMap.get(id) || null,
  createElement: () => ({{ id: "", className: "", innerHTML: "" }}),
}};
globalThis.window = globalThis;
const bodies = [];
globalThis.fetch = async (_url, opts) => {{
  bodies.push(JSON.parse(opts.body));
  return {{ ok: false }};
}};
{sc2.SPEECH_COACH_V2_RUNTIME_JS}

window.__owuiSyncCoachLangFromStt("fr");
ls.set("speech_coach_practice_target", "Bonjour");
window.__renderSpeechCoachLivePill();
await listenBtn.onclick();
assert.deepEqual(bodies[0], {{ input: "Bonjour", model: "tts-1", language: "fr", voice: "alloy" }});

window.__owuiGetActiveTtsConfig = () => ({{ model: "kokoro-tts", engine: "kokoro", language: "ja", enforce_language: true, voice: "jf_alpha" }});
await listenBtn.onclick();
assert.deepEqual(bodies[1], {{ input: "Bonjour", model: "kokoro-tts", engine: "kokoro", language: "ja", enforce_language: true, voice: "jf_alpha" }});
console.log("PRACTICE_TTS_OK");
"""
        proc = subprocess.run([node_bin, "--input-type=module", "-e", script], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertIn("PRACTICE_TTS_OK", proc.stdout)

    def test_middleware_strips_voice_placeholder_with_rag_and_history(self):
        mw_path = PATCHES_V0135 / "middleware.py"
        src = mw_path.read_text(encoding="utf-8")
        ns = {}
        block_start = src.index("    _VOICE_PLACEHOLDER_TEXT = ")
        block_end = src.index("    return form_data, metadata, events, False", block_start)
        fn_src = (
            "def _run(form_data, voice_input_audio, sources, RAG_SYSTEM_CONTEXT, add_or_update_system_message):\n"
            + src[block_start:block_end]
            + "\n    return form_data\n"
        )
        exec(fn_src, ns)

        def add_sys(msg, msgs, append=True):
            return [*msgs, {"role": "system", "content": msg}]

        # 1) Historical placeholder must be sanitized; current turn with RAG_SYSTEM_CONTEXT=True drops placeholder completely
        fd1 = {
            "messages": [
                {"role": "user", "content": "🎙️ Voice message"},
                {"role": "assistant", "content": "Earlier reply"},
                {"role": "user", "content": "🎙️ Voice message"},
            ]
        }
        out1 = ns["_run"](fd1, {"data": "UklGRg==", "format": "wav"}, [{"source": {"id": "doc1"}}], True, add_sys)
        self.assertEqual(out1["messages"][0]["content"], "[Earlier spoken voice turn — transcription unavailable]")
        self.assertEqual(out1["messages"][2]["content"], [{"type": "input_audio", "input_audio": {"data": "UklGRg==", "format": "wav"}}])

        # 2) RAG_SYSTEM_CONTEXT=False keeps <source> RAG context while stripping literal placeholder line
        fd2 = {
            "messages": [
                {"role": "user", "content": "<source id=1>doc text</source>\n\n🎙️ Voice message"},
            ]
        }
        out2 = ns["_run"](fd2, {"data": "UklGRg==", "format": "wav"}, [{"source": {"id": "doc1"}}], False, add_sys)
        self.assertEqual(out2["messages"][0]["content"][0]["text"], "<source id=1>doc text</source>")
        self.assertEqual(out2["messages"][0]["content"][1]["type"], "input_audio")

    def test_standard_voice_raw_audio_helpers_gate_on_model_capability(self):
        import shutil
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node binary unavailable")
        import importlib.util
        spec = importlib.util.spec_from_file_location("s9_raw_audio", SCRIPTS_DIR / "build_openwebui_v0135_voice_llm_readiness_patch.py")
        s9 = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(s9)
        script = f"""
globalThis.window = globalThis;
globalThis.document = {{ createElement: () => ({{ classList: {{ toggle() {{}} }}, style: {{}} }}) }};
{s9.VOICE_LLM_HELPER_JS}
window.__owuiVoiceLlmSnap = {{
  eligible_models: [
    {{ id: "qwen3-omni-30b-a3b-instruct-q4_k_m", name: "Qwen3 Omni 30B", raw_audio_input: true }},
    {{ id: "glm-4.7-flash-q4_k_m", name: "GLM 4.7 Flash", raw_audio_input: false }},
  ]
}};
globalThis.Blob = class FakeBlob {{
  constructor(parts, opts) {{ this.parts = parts; this.type = opts?.type || ""; this.size = parts?.[0]?.byteLength || 0; }}
}};
const bytes = new Uint8Array(200);
const wavBlob = {{
  size: bytes.byteLength,
  type: "audio/wav",
  arrayBuffer: async () => bytes.buffer,
}};
const nonAudio = await window.__owuiStageVoiceInputAudio(wavBlob, "glm-4.7-flash-q4_k_m");
const consumedEmpty = window.__owuiConsumeVoiceInputAudio();
const omniStaged = await window.__owuiStageVoiceInputAudio(wavBlob, "qwen3-omni-30b-a3b-instruct-q4_k_m");
const consumedOmni = window.__owuiConsumeVoiceInputAudio();
const consumedSecond = window.__owuiConsumeVoiceInputAudio();
console.log(JSON.stringify({{
  rawOmni: window.__owuiModelSupportsRawAudio("qwen3-omni-30b-a3b-instruct-q4_k_m"),
  rawGlm: window.__owuiModelSupportsRawAudio("glm-4.7-flash-q4_k_m"),
  nonAudio,
  consumedEmpty,
  omniFormat: consumedOmni?.format,
  omniHasData: Boolean(consumedOmni?.data && consumedOmni.data.length > 0),
  omniHasWavBlob: Boolean(omniStaged?.wavBlob && omniStaged.wavBlob.type === "audio/wav"),
  consumedOmitsWavBlob: consumedOmni?.wavBlob === undefined,
  consumedSecond,
  stagedMatch: omniStaged?.data === consumedOmni?.data,
}}));
"""
        proc = subprocess.run([node_bin, "--input-type=module", "-e", script], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        data = json.loads(proc.stdout.strip())
        self.assertTrue(data["rawOmni"])
        self.assertFalse(data["rawGlm"])
        self.assertIsNone(data["nonAudio"])
        self.assertIsNone(data["consumedEmpty"])
        self.assertEqual(data["omniFormat"], "wav")
        self.assertTrue(data["omniHasData"])
        self.assertTrue(data["omniHasWavBlob"])
        self.assertTrue(data["consumedOmitsWavBlob"])
        self.assertTrue(data["stagedMatch"])
        self.assertIsNone(data["consumedSecond"])
        b1_txt = (PATCHES_V0135 / "B1EqPYAs.js").read_text(encoding="utf-8")
        self.assertIn('const _sttFile=_stagedRaw.wavBlob?bp(_stagedRaw.wavBlob,"recording.wav"):xt;', b1_txt)

    def test_lock_and_native_audio_workflow_helpers_and_realtime_commands(self):
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node binary unavailable")
        script = f"""
import assert from "node:assert/strict";
const ls = new Map();
globalThis.window = globalThis;
globalThis.localStorage = {{
  token: "tok",
  getItem: k => ls.has(k) ? ls.get(k) : null,
  setItem: (k, v) => ls.set(k, String(v))
}};
const makeVisEl = () => ({{ disabled: false, checked: false, querySelectorAll() {{ return []; }}, classList: {{ s: new Set(["hidden"]), toggle(c, v) {{ v ? this.s.add(c) : this.s.delete(c); }} }}, style: {{ display: "none" }} }});
const coachWrap = makeVisEl(), sttPill = makeVisEl(), ttsPill = makeVisEl(), syncBtn = makeVisEl(), lockWrap = makeVisEl();
const lockCb = makeVisEl(), nativeInWrap = makeVisEl(), nativeInCb = makeVisEl(), nativeOutWrap = makeVisEl(), nativeOutCb = makeVisEl(), selWrap = makeVisEl(), toggleBtn = makeVisEl();
const ttsVramWrap = makeVisEl(), ttsVramCb = makeVisEl(), sttVramWrap = makeVisEl(), sttVramCb = makeVisEl();
const selEl = {{ tag: "select", value: "", disabled: false, options: [], children: [], classList: {{ toggle() {{}} }}, style: {{}}, appendChild(c){{this.children.push(c)}}, replaceChildren(){{this.children=[]}} }};
const rtSel = {{ disabled: false }};
globalThis.document = {{
  createElement: () => ({{ classList: {{ toggle() {{}} }}, style: {{}} }}),
  getElementById: id => id === "speech-coach-live-container" ? coachWrap : null,
}};
{s9.VOICE_LLM_HELPER_JS}

// Defaults: Lock is enabled (true), Native Audio In & Out are enabled (true) independently, TTS/STT VRAM default true
assert.equal(window.__owuiGetVoiceControlsLockEnabled(), true);
assert.equal(window.__owuiIsNativeAudioInEnabled(), true);
assert.equal(window.__owuiIsNativeAudioOutEnabled(), true);
assert.equal(window.__owuiIsNativeAudioWorkflowEnabled(), true);
assert.equal(window.__owuiGetVoiceTtsVramEnabled(), true);
assert.equal(window.__owuiGetVoiceSttVramEnabled(), true);
assert.equal(window.__owuiShouldLockVoiceControls(false), false);
assert.equal(window.__owuiShouldLockVoiceControls(true), true);

const snap = {{
  ready: true, status: "ready", active_model: "qwen3-omni", selected_model: "qwen3-omni",
  eligible_models: [
    {{ id: "qwen3-omni", display_name: "Qwen3 Omni", raw_audio_input: true, raw_audio_output: true }},
    {{ id: "gemma-e4b", display_name: "Gemma E4B", raw_audio_input: true, raw_audio_output: false }},
    {{ id: "glm-4.7-flash", display_name: "GLM 4.7", raw_audio_input: false, raw_audio_output: false }},
  ]
}};
window.__owuiVoiceLlmSnap = snap;

// When selected model has raw_audio_input=true & raw_audio_output=true (even BEFORE loading), both wraps become visible & checked by default
window.__owuiSyncVoiceLlmControls(
  {{ selWrap, selEl, toggleBtn, lockWrap, lockCb, nativeInWrap, nativeInCb, nativeOutWrap, nativeOutCb, ttsVramWrap, ttsVramCb, sttVramWrap, sttVramCb }},
  {{ ...snap, ready: false, active_model: "glm-4.7-flash" }},
  {{ selectedModel: "qwen3-omni", activeModel: "glm-4.7-flash", listening: false, mode: "realtime" }}
);
assert.equal(nativeInWrap.style.display, "inline-flex");
assert.equal(nativeInCb.checked, true);
assert.equal(nativeOutWrap.style.display, "inline-flex");
assert.equal(nativeOutCb.checked, true);
assert.equal(ttsVramWrap.style.display, "inline-flex");
assert.equal(ttsVramCb.checked, false);
assert.equal(ttsVramCb.disabled, true);
assert.equal(window.__owuiGetVoiceTtsVramEnabled(), true);
assert.equal(sttVramWrap.style.display, "inline-flex");
assert.equal(sttVramCb.checked, true);

// When selected model has raw_audio_input=true & raw_audio_output=false (e.g. Gemma E4B), only Native Audio In shows
window.__owuiSyncVoiceLlmControls(
  {{ selWrap, selEl, toggleBtn, lockWrap, lockCb, nativeInWrap, nativeInCb, nativeOutWrap, nativeOutCb, ttsVramWrap, ttsVramCb, sttVramWrap, sttVramCb }},
  {{ ...snap, ready: false, active_model: "glm-4.7-flash" }},
  {{ selectedModel: "gemma-e4b", activeModel: "glm-4.7-flash", listening: false, mode: "realtime" }}
);
assert.equal(ttsVramCb.checked, true);
assert.equal(ttsVramCb.disabled, false);
assert.equal(nativeInWrap.style.display, "inline-flex");
assert.equal(nativeOutWrap.style.display, "none");

// When active model has raw_audio_input=true, nativeInWrap/nativeOutWrap become visible & checked by default
window.__owuiSyncVoiceLlmControls(
  {{ selWrap, selEl, toggleBtn, lockWrap, lockCb, nativeInWrap, nativeInCb, nativeOutWrap, nativeOutCb, ttsVramWrap, ttsVramCb, sttVramWrap, sttVramCb }},
  snap,
  {{ selectedModel: "qwen3-omni", activeModel: "qwen3-omni", listening: true, mode: "realtime" }}
);
assert.equal(nativeInWrap.style.display, "inline-flex");
assert.equal(nativeInCb.checked, true);
assert.equal(nativeOutWrap.style.display, "inline-flex");
assert.equal(nativeOutCb.checked, true);
assert.equal(lockCb.checked, true);
assert.equal(window.__owuiGetRealtimeAudioInputMode("qwen3-omni"), "raw_audio");

// Switching Native Audio In off selects transcript_only without affecting Native Audio Out
window.__owuiSetNativeAudioInEnabled(false);
assert.equal(window.__owuiIsNativeAudioInEnabled(), false);
assert.equal(window.__owuiIsNativeAudioOutEnabled(), true);
assert.equal(window.__owuiGetRealtimeAudioInputMode("qwen3-omni"), "transcript_only");

// Switching Native Audio Out off does not affect Native Audio In
window.__owuiSetNativeAudioInEnabled(true);
window.__owuiSetNativeAudioOutEnabled(false);
assert.equal(window.__owuiIsNativeAudioInEnabled(), true);
assert.equal(window.__owuiIsNativeAudioOutEnabled(), false);

// Switching selected model to non-native audio hides both wraps immediately
window.__owuiSyncVoiceLlmControls(
  {{ selWrap, selEl, toggleBtn, lockWrap, lockCb, nativeInWrap, nativeInCb, nativeOutWrap, nativeOutCb }},
  {{ ...snap, active_model: "glm-4.7-flash" }},
  {{ selectedModel: "glm-4.7-flash", activeModel: "glm-4.7-flash", listening: false, mode: "standard" }}
);
assert.equal(nativeInWrap.style.display, "none");
assert.equal(nativeOutWrap.style.display, "none");

// Feature visibility shows lockWrap when STT/TTS/Coach exists and hides if none supported
window.__owuiSyncVoiceFeatureDom({{ sttPill, ttsPill, syncBtn, lockWrap }}, {{ features: {{ stt_selection: true, tts_selection: false, speech_coach: false }} }}, false);
assert.equal(lockWrap.style.display, "inline-flex");
window.__owuiSyncVoiceFeatureDom({{ sttPill, ttsPill, syncBtn, lockWrap }}, {{ features: {{ stt_selection: false, tts_selection: false, speech_coach: false }} }}, false);
assert.equal(lockWrap.style.display, "none");

// Unlocking Lock mid-conversation keeps Lock checkbox & rtSel behavior decoupled cleanly
window.__owuiSetVoiceControlsLockEnabled(false);
assert.equal(window.__owuiShouldLockVoiceControls(true), false);
window.__owuiApplyVoiceLockDom(false, {{ sttSel: selEl, rtSel, rtLive: true, lockCb, nativeInCb, nativeOutCb }});
assert.equal(selEl.disabled, false);
assert.equal(rtSel.disabled, true);
assert.equal(lockCb.disabled, false);
assert.equal(nativeInCb.disabled, false);
assert.equal(nativeOutCb.disabled, false);
console.log("LOCK_NATIVE_WORKFLOW_OK");
"""
        proc = subprocess.run([node_bin, "--input-type=module", "-e", script], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertIn("LOCK_NATIVE_WORKFLOW_OK", proc.stdout)

        # Verify audio_realtime.py CallProtocol accepts bridge.tts_config & bridge.audio_input_mode
        rt_mod, _ = _load_audio_modules()
        proto = rt_mod.CallProtocol((), enable_ask_user=True, transcription_model="whisper-1")
        cmd_raw = proto.command({"type": "bridge.audio_input_mode", "mode": "raw_audio"})
        self.assertEqual(cmd_raw, {"type": "session.update", "session": {"audio": {"input": {"mode": "raw_audio"}}}})
        cmd_stt = proto.command({"type": "bridge.audio_input_mode", "mode": "transcript_only"})
        self.assertEqual(cmd_stt, {"type": "session.update", "session": {"audio": {"input": {"mode": "transcript_only"}}}})
        with self.assertRaises(ValueError):
            proto.command({"type": "bridge.audio_input_mode", "mode": "invalid"})
        cmd_tts = proto.command({"type": "bridge.tts_config", "tts_engine": "kokoro", "tts_voice": "af_heart", "language": "en", "enforce": True})
        self.assertEqual(cmd_tts, {"type": "session.update", "session": {"audio": {"output": {"engine": "kokoro", "voice": "af_heart", "language": "en", "enforce": True}}}})
        cmd_tts_sp = proto.command({
            "type": "bridge.tts_config",
            "tts_engine": "kokoro",
            "tts_voice": "af_heart",
            "tts_speed": 1.35,
            "tts_pitch": "auto",
            "language": "en",
            "enforce": True,
        })
        self.assertEqual(
            cmd_tts_sp,
            {"type": "session.update", "session": {"audio": {"output": {"engine": "kokoro", "voice": "af_heart", "speed": 1.35, "pitch": "auto", "language": "en", "enforce": True}}}},
        )
        with self.assertRaises(ValueError):
            proto.command({"type": "bridge.tts_config", "tts_speed": 9.0})
        with self.assertRaises(ValueError):
            proto.command({"type": "bridge.tts_config", "tts_pitch": 0.1})

    def test_native_audio_subtitle_updates_immediately_on_stt_completion(self):
        b1_src = (PATCHES_V0135 / "B1EqPYAs.js").read_text(encoding="utf-8")
        marker = "const _syncBgTx=()=>{"
        idx = b1_src.find(marker)
        self.assertGreater(idx, 0)
        snippet = b1_src[idx:idx + 350]
        self.assertIn("if(_bgDone&&!_bgCap)", snippet)
        self.assertLess(snippet.find("_setCap(\"You\""), snippet.find("if(!_bgDone||!_bgU||_bgSent)return"))

        node_bin = shutil.which("node")
        self.assertIsNotNone(node_bin)
        js_test = """
import assert from "node:assert/strict";
const caps = [];
const events = [];
let capRole = "You";
const _setCap = (role, txt) => { capRole = role; caps.push([role, txt]); };
const window = { dispatchEvent: (ev) => events.push(ev) };
let _bgU="", _bgC="", _bgT="", _bgDone=false, _bgSent=false, _bgCap=false;
const _syncBgTx = () => {
  if (_bgDone && !_bgCap) {
    _bgCap = true;
    if (capRole === "You") _setCap("You", _bgT || "Voice audio (untranscribed)");
  }
  if (!_bgDone || !_bgU || _bgSent) return;
  _bgSent = true;
  const tx = _bgT || "[Voice audio — transcript unavailable]";
  window.dispatchEvent({ detail: { userMessageId: _bgU, chatId: _bgC, text: tx } });
};

// STT finishes BEFORE U() returns userMessageId
_bgT = "Hello Gateway";
_bgDone = true;
_syncBgTx();
assert.deepEqual(caps, [["You", "Hello Gateway"]]);
assert.equal(events.length, 0);

// U() resolves later -> chat transcript updates cleanly without overwriting Assistant caption
capRole = "Assistant";
_bgU = "msg-1";
_bgC = "chat-1";
_syncBgTx();
_syncBgTx();
assert.equal(caps.length, 1);
assert.equal(events.length, 1);
assert.equal(events[0].detail.text, "Hello Gateway");
console.log("SUBTITLE_SYNC_OK");
"""
        proc = subprocess.run([node_bin, "--input-type=module", "-e", js_test], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertIn("SUBTITLE_SYNC_OK", proc.stdout)

    def test_tts_speed_and_pitch_gating_and_gateway_initial_values(self):
        b1_src = (PATCHES_V0135 / "B1EqPYAs.js").read_text(encoding="utf-8")
        self.assertIn('data-testid="call-tts-speed"', b1_src)
        self.assertIn('data-testid="call-tts-pitch"', b1_src)
        self.assertIn("window.__owuiSyncTtsTuningUi", b1_src)

        sc_src = (PATCHES_V0135.parent.parent / "scripts" / "build_openwebui_v0135_speech_coach_patch.py").read_text(encoding="utf-8")
        self.assertIn("window.__owuiGetActiveTtsConfig", sc_src)
        self.assertIn("activeTts?.speed", sc_src)
        self.assertIn("activeTts?.pitch", sc_src)

        node_bin = shutil.which("node")
        self.assertIsNotNone(node_bin)
        js_test = f"""
import assert from "node:assert/strict";
globalThis.window = globalThis;
globalThis.localStorage = {{}};
globalThis.document = {{ getElementById: () => null }};
{s9.VOICE_LLM_HELPER_JS}

const caps = {{
  active_tts_preset: "custom-tts",
  default_tts_preset: "default-tts",
  tts_engines: [
    {{ engine_name: "piper", display_name: "Piper", supported_languages: ["en"], features: {{ speed_control: true, pitch_control: false }} }},
    {{ engine_name: "qwen3_tts", display_name: "Qwen3", supported_languages: ["en"], features: {{ speed_control: true, pitch_control: true }} }}
  ],
  tts_voices: [
    {{ id: "en_US-lessac-medium", name: "Lessac", engine: "piper", language: "en", speed: 0.9 }},
    {{ id: "qwen-v1", name: "Qwen V1", engine: "qwen3_tts", language: "en", speed: 1.05, pitch: 1.15 }}
  ],
  tts_presets: [
    {{
      id: "custom-tts",
      display_name: "Custom TTS",
      pinned_engine: "piper",
      default_voice: "en_US-lessac-medium",
      speed: 1.2,
      supported_engines: ["piper"],
      supported_languages: ["en"],
      language_routes: {{ en: {{ primary_engine: "piper", primary_voice: "en_US-lessac-medium", primary_speed: 1.3 }} }}
    }},
    {{
      id: "default-tts",
      display_name: "Default TTS",
      pinned_engine: "piper",
      default_voice: "en_US-lessac-medium",
      speed: 1.0,
      supported_engines: ["piper"],
      supported_languages: ["en"],
      language_routes: {{}}
    }}
  ]
}};

const m1 = window.__owuiGetTtsCascadeMeta(caps, {{ preset: "custom-tts", language: "en", voice: "en_US-lessac-medium" }}, []);
assert.equal(m1.allowSpeed, true);
assert.equal(m1.allowPitch, false);
assert.equal(m1.defaultSpeed, 1.3);
assert.equal(m1.defaultPitch, null);

const m2 = window.__owuiGetTtsCascadeMeta(caps, {{ engine: "qwen3_tts", language: "en", voice: "qwen-v1" }}, []);
assert.equal(m2.allowSpeed, true);
assert.equal(m2.allowPitch, true);
assert.equal(m2.defaultSpeed, 1.2);
assert.equal(m2.defaultPitch, 1.15);
assert.notEqual(m1.comboKey, m2.comboKey);

// When Active and Default presets leave speed unset, Voices fallback supplies defaultSpeed
const capsVoicesFallback = {{
  ...caps,
  tts_presets: caps.tts_presets.map(p => ({{ ...p, speed: null, pitch: null, language_routes: {{}} }}))
}};
const m3 = window.__owuiGetTtsCascadeMeta(capsVoicesFallback, {{ engine: "qwen3_tts", language: "en", voice: "qwen-v1" }}, []);
assert.equal(m3.defaultSpeed, 1.05);
assert.equal(m3.defaultPitch, 1.15);

const mkEl = () => ({{ style: {{ display: "" }}, value: "", textContent: "", disabled: false, classList: {{ toggle: () => {{}} }} }});
const domSpeedOnly = {{ spWrap: mkEl(), ptWrap: mkEl(), tuneReset: mkEl(), spEl: mkEl(), spVal: mkEl(), ptEl: mkEl(), ptVal: mkEl() }};
window.__owuiSyncTtsTuningUi(domSpeedOnly, m1, null, null);
assert.equal(domSpeedOnly.spWrap.style.display, "inline-flex");
assert.equal(domSpeedOnly.ptWrap.style.display, "none");
assert.equal(domSpeedOnly.tuneReset.style.display, "inline-flex");
assert.equal(domSpeedOnly.spEl.value, "1.3");
assert.equal(domSpeedOnly.spVal.textContent, "1.3x");

const domBoth = {{ spWrap: mkEl(), ptWrap: mkEl(), tuneReset: mkEl(), spEl: mkEl(), spVal: mkEl(), ptEl: mkEl(), ptVal: mkEl() }};
window.__owuiSyncTtsTuningUi(domBoth, m2, null, null);
assert.equal(domBoth.spWrap.style.display, "inline-flex");
assert.equal(domBoth.ptWrap.style.display, "inline-flex");
assert.equal(domBoth.tuneReset.style.display, "inline-flex");
assert.equal(domBoth.spEl.value, "1.2");
assert.equal(domBoth.spVal.textContent, "1.2x");
assert.equal(domBoth.ptEl.value, "1.15");
assert.equal(domBoth.ptVal.textContent, "1.15x");

const domNone = {{ spWrap: mkEl(), ptWrap: mkEl(), tuneReset: mkEl() }};
window.__owuiSyncTtsTuningUi(domNone, {{ allowSpeed: false, allowPitch: false }}, null, null);
assert.equal(domNone.spWrap.style.display, "none");
assert.equal(domNone.ptWrap.style.display, "none");
assert.equal(domNone.tuneReset.style.display, "none");

const lockBtn = mkEl();
window.__owuiApplyVoiceLockDom(true, {{ ttsTuneReset: lockBtn }});
assert.equal(lockBtn.disabled, true);
window.__owuiApplyVoiceLockDom(false, {{ ttsTuneReset: lockBtn }});
assert.equal(lockBtn.disabled, false);
console.log("TTS_TUNING_HELPER_OK");
"""
        proc = subprocess.run([node_bin, "--input-type=module", "-e", js_test], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertIn("TTS_TUNING_HELPER_OK", proc.stdout)

    def test_tts_reset_button_and_speech_coach_contrast_styles(self):
        import build_openwebui_v0135_speech_coach_v2_patch as sc2  # noqa: E402

        bundle = (PORTABLE_ROOT / "patches" / "v0.13.5" / "B1EqPYAs.js").read_text(encoding="utf-8")
        for token in (
            'data-testid="call-tts-tune-reset"',
            "_resetTtsTuning",
            "_resetRtTtsTuning",
            "resetTuning",
            "ttsTuneReset",
            "style=\"${th.neutralPill}\"",
            "style=\"${currentInlineStyle}\"",
            "style=\"${th.cards.interactive}\"",
            'box.setAttribute?.("style", fbStyle)',
        ):
            self.assertIn(token, bundle, f"Expected {token!r} in patched B1EqPYAs.js")

        v1_start = bundle.index("/*OWUI_SPEECH_COACH_V1*/")
        v1_end = bundle.index(sc2.V2_RUNTIME_END_ANCHOR, v1_start) + len(sc2.V2_RUNTIME_END_ANCHOR)
        coach_runtime = bundle[v1_start:v1_end]
        sc1_src = (SCRIPTS_DIR / "build_openwebui_v0135_speech_coach_patch.py").read_text(encoding="utf-8")
        for uncompiled_tw in (
            "dark:bg-blue-950/40",
            "dark:bg-amber-950/40",
            "dark:bg-emerald-950/40",
            "dark:text-blue-300",
            "dark:text-amber-300",
            "dark:text-emerald-300",
        ):
            self.assertNotIn(
                uncompiled_tw,
                coach_runtime,
                f"Uncompiled Tailwind utility {uncompiled_tw!r} breaks Speech Coach readability",
            )
            self.assertNotIn(
                uncompiled_tw,
                sc1_src,
                f"Uncompiled Tailwind utility {uncompiled_tw!r} breaks Speech Coach V1 readability",
            )

    def test_sync_stt_auto_sets_tts_to_auto(self):
        bundle = (PORTABLE_ROOT / "patches" / "v0.13.5" / "B1EqPYAs.js").read_text(encoding="utf-8")
        self.assertIn("_syncSttTtsLang=()=>window.__owuiSyncSttToTtsLang(", bundle)
        self.assertIn("window.__owuiSyncSttToTtsLang(au.stt?.language,t0.language,", bundle)

        node_bin = shutil.which("node")
        self.assertIsNotNone(node_bin)
        js_test = f"""
import assert from "node:assert/strict";
globalThis.window = globalThis;
globalThis.localStorage = {{}};
globalThis.document = {{ getElementById: () => null }};
{s9.VOICE_LLM_HELPER_JS}

window.__owuiAudioCapsCache = {{
  tts_engines: [
    {{ engine_name: "piper", display_name: "Piper", supported_languages: ["en", "fr"] }}
  ],
  tts_voices: [
    {{ id: "en_US-lessac-medium", name: "Lessac", engine: "piper", language: "en" }}
  ],
  tts_presets: [
    {{
      id: "custom-tts",
      display_name: "Custom TTS",
      pinned_engine: "piper",
      supported_engines: ["piper"],
      supported_languages: ["en", "fr"],
    }}
  ]
}};

const calls = [];
const errs = [];
const setTts = async v => calls.push(v);
const onErr = m => errs.push(m);

// 1) STT=auto, TTS="fr" -> Sync sets TTS to Auto ("") without changing STT
assert.equal(await window.__owuiSyncSttToTtsLang("", "fr", {{ preset: "custom-tts" }}, [], setTts, onErr), true);
assert.equal(await window.__owuiSyncSttToTtsLang("auto", "en", {{}}, [], setTts, onErr), true);
assert.deepEqual(calls, ["", ""]);
assert.deepEqual(errs, []);

// 2) STT=auto, TTS=auto -> no-op
assert.equal(await window.__owuiSyncSttToTtsLang("auto", "", {{}}, [], setTts, onErr), false);
assert.deepEqual(calls, ["", ""]);

// 3) STT="fr" -> sets TTS to "fr" if supported, otherwise errors cleanly
assert.equal(await window.__owuiSyncSttToTtsLang("fr", "", {{ preset: "custom-tts" }}, [], setTts, onErr), true);
assert.deepEqual(calls, ["", "", "fr"]);
assert.equal(await window.__owuiSyncSttToTtsLang("ja", "", {{ preset: "custom-tts" }}, [], setTts, onErr), false);
assert.equal(errs.length, 1);
assert.match(errs[0], /does not support language "ja"/);

console.log("SYNC_STT_TO_TTS_AUTO_OK");
"""
        proc = subprocess.run([node_bin, "--input-type=module", "-e", js_test], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertIn("SYNC_STT_TO_TTS_AUTO_OK", proc.stdout)

    def test_ensure_voice_llm_ready_breaks_on_superseded_idle_and_stop_guards(self):
        bundle = (PORTABLE_ROOT / "patches" / "v0.13.5" / "B1EqPYAs.js").read_text(encoding="utf-8")
        for tok in (
            "_abortStdStt=()=>",
            "if(!d()||e(xe)||!e(_voiceRunning))return",
            "const _ms=await navigator.mediaDevices.getUserMedia",
            'if(!te||!d()||e(xe)||!e(_voiceRunning))',
            'Me.abort(),vt&&(ie||e(_srvBusy))&&!_auCur()&&G()()',
            '_nativeOutCb&&S("change",_nativeOutCb,',
        ):
            self.assertIn(tok, bundle, f"Expected Stop/NativeOut guard {tok!r} in B1EqPYAs.js")

        node_bin = shutil.which("node")
        self.assertIsNotNone(node_bin)
        js_test = f"""
import assert from "node:assert/strict";
globalThis.window = globalThis;
globalThis.localStorage = {{}};
globalThis.document = {{ getElementById: () => null }};
let polls = 0;
globalThis.fetch = async (url) => {{
  const u = String(url);
  if (u.includes("/api/v1/audio/voice/prepare")) {{
    return {{
      ok: true, status: 200,
      async json() {{
        return {{
          ready: false, status: "switching", loading: true,
          active_model: "qwen3-omni", selected_model: "blackdolphin",
          progress: {{ message: "Switching..." }}
        }};
      }}
    }};
  }}
  if (u.includes("/api/v1/audio/voice/readiness")) {{
    polls++;
    if (polls === 1) {{
      return {{
        ok: true, status: 200,
        async json() {{
          return {{
            ready: false, status: "load_required", loading: false,
            active_model: null, selected_model: "blackdolphin",
            eligible_models: [{{ id: "qwen3-omni", raw_audio_input: true, raw_audio_output: true }}, {{ id: "blackdolphin" }}]
          }};
        }}
      }};
    }}
    return {{
      ok: true, status: 200,
      async json() {{
        return {{
          ready: false, status: "switch_required", loading: false,
          active_model: "qwen3-omni", selected_model: "blackdolphin",
          progress: {{ message: "Switching from 'qwen3-omni' to 'blackdolphin' required." }}
        }};
      }}
    }};
  }}
  throw new Error("Unexpected url: " + u);
}};
{s9.VOICE_LLM_HELPER_JS}

await assert.rejects(
  () => window.__owuiEnsureVoiceLlmReady("standard", "blackdolphin", () => {{}}, () => false, {{ pollMs: 100, timeoutMs: 30000 }}),
  /Switching from 'qwen3-omni' to 'blackdolphin' required/
);
assert.ok(polls <= 4, `Expected quick bailout instead of full timeout, polls=${{polls}}`);
console.log("PREEMPTION_UNBLOCK_OK");
"""
        proc = subprocess.run([node_bin, "--input-type=module", "-e", js_test], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertIn("PREEMPTION_UNBLOCK_OK", proc.stdout)

    def test_standard_voice_call_session_lock_vram_and_release_wiring(self):
        import importlib.util
        import shutil

        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node binary unavailable")

        spec = importlib.util.spec_from_file_location("s9_std_lock", SCRIPTS_DIR / "build_openwebui_v0135_voice_llm_readiness_patch.py")
        s9 = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(s9)

        calls = []
        js_test = f"""
import assert from "node:assert/strict";
const store = {{}};
globalThis.window = globalThis;
globalThis.localStorage = {{
  getItem: k => store[k] ?? null,
  setItem: (k, v) => {{ store[k] = String(v); }},
}};
globalThis.document = {{ getElementById: () => null }};
const calls = [];
globalThis.fetch = async (url, init) => {{
  calls.push({{ url: String(url), method: init?.method, keepalive: Boolean(init?.keepalive), body: JSON.parse(init?.body || "{{}}") }});
  return {{
    ok: true,
    status: 200,
    async json() {{
      return {{ mode: "standard", ready: true, active_model: "model-a", selected_model: "model-a", eligible_models: [{{ id: "model-a" }}] }};
    }}
  }};
}};
{s9.VOICE_LLM_HELPER_JS}

window.__owuiSetActiveStdVoiceSessionId("std-sess123");
assert.equal(window.__owuiGetActiveStdVoiceSessionId(), "std-sess123");
await window.__owuiPrepareVoiceLlm("model-a", "standard", "", {{
  sessionId: "std-sess123",
  ttsVram: true,
  sttVram: false,
  ttsEngine: "qwen3_tts",
  sttModel: "large-v3-turbo",
}});
assert.equal(calls.length, 1);
assert.equal(calls[0].body.mode, "standard");
assert.equal(calls[0].body.session_id, "std-sess123");
assert.equal(calls[0].body.tts_vram, true);
assert.equal(calls[0].body.stt_vram, false);
assert.equal(calls[0].body.tts_engine, "qwen3_tts");
assert.equal(calls[0].body.stt_model, "large-v3-turbo");

await window.__owuiReleaseVoiceSession("std-sess123", "standard", true);
assert.equal(window.__owuiGetActiveStdVoiceSessionId(), "");
assert.equal(calls.length, 2);
assert.equal(calls[1].keepalive, true);
assert.equal(calls[1].body.action, "release");
assert.equal(calls[1].body.session_id, "std-sess123");
assert.equal(calls[1].body.mode, "standard");

// Duplicate release is a no-op once cleared
await window.__owuiReleaseVoiceSession(window.__owuiGetActiveStdVoiceSessionId(), "standard");
assert.equal(calls.length, 2);
console.log("STD_LOCK_HELPER_OK");
"""
        proc = subprocess.run([node_bin, "--input-type=module", "-e", js_test], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertIn("STD_LOCK_HELPER_OK", proc.stdout)

        b1_txt = (PATCHES_V0135 / "B1EqPYAs.js").read_text(encoding="utf-8")
        for needle in (
            "window.__owuiReleaseVoiceSession?.(",
            '"X-Voice-Session-ID":_vSid',
            'fd.append("voice_session_id",_vSid)',
            "window.__owuiGetActiveStdVoiceSessionId?.()",
            "_ttsVramCb&&S(\"change\",_ttsVramCb",
            "_sttVramCb&&S(\"change\",_sttVramCb",
            'flex-wrap items-center justify-center gap-x-2 gap-y-1 max-w-full rounded-2xl',
            'style="min-width:8rem;max-width:min(14rem,56vw)"',
            'ttsEngine:_useNatOut?"native_audio"',
        ):
            self.assertIn(needle, b1_txt)

        # Verify headers.py tunnels voice_session_id safely in X-Request-ID prefix with X-Voice-Mode: true
        hdr_src = (PATCHES_V0135 / "headers.py").read_text(encoding="utf-8")
        self.assertIn("headers['X-Voice-Session-Id'] = clean_voice_sid", hdr_src)
        self.assertIn("f'{clean_voice_sid}--{cur_req_id}'[:128]", hdr_src)

        mw_src = (PATCHES_V0135 / "middleware.py").read_text(encoding="utf-8")
        self.assertIn("metadata['voice_session_id'] = raw_vsid.strip()", mw_src)

        ai_src = (PATCHES_V0135 / "audio_init.py").read_text(encoding="utf-8")
        self.assertIn("payload['voice_session_id'] = voice_sid", ai_src)
        self.assertIn("payload['is_voice_session'] = True", ai_src)
        self.assertIn("voice_session_id: Optional[str] = Form(None)", ai_src)

        art_src = (PATCHES_V0135 / "audio_realtime.py").read_text(encoding="utf-8")
        self.assertIn("payload['session_id'] = str(session_id).strip()", art_src)
        self.assertIn("payload['action'] = str(action).strip().lower()", art_src)

    def test_std_voice_preserves_unlocked_audiocontext_and_hardens_vad(self):
        b1_txt = (PATCHES_V0135 / "B1EqPYAs.js").read_text(encoding="utf-8")
        for needle in (
            "_unlockStdAudioCtx();_bindStdGesture(!0);",
            "Be=(keepCtx=!1)=>{",
            "if(!keepCtx){try{_e&&_e.state!==\"closed\"&&_e.close().catch(()=>{})}catch{}_e=void 0;r(_acSusp,!1)}",
            "re=vt=>{Be(!0);",
            "vadSeq:0",
            "Mic paused — click or tap to resume",
        ):
            self.assertIn(needle, b1_txt)

        a1 = b1_txt.index("_llmEpBox={v:0},")
        b1_end = b1_txt.index(",_initStdVoice=()") if ",_initStdVoice=()" in b1_txt else b1_txt.index(",_initStdVoice=async")
        sig_js = b1_txt[a1:b1_end].rstrip(",")

        a_cap = b1_txt.index("Ct=-55,_CAP_SR=16000")
        b_cap = b1_txt.index(",_blobName=", a_cap)
        cap_js = b1_txt[a_cap:b_cap]

        a_zy = b1_txt.index("_blobName=", b_cap)
        b_zy = b1_txt.index(",_onDevChg=", a_zy)
        zt_yt_js = b1_txt[a_zy:b_zy]

        a_be = b1_txt.index("Be=(keepCtx=!1)=>{", b_zy)
        b_be = b1_txt.index("_cap.startVad()}") + len("_cap.startVad()}")
        be_re_js = b1_txt[a_be:b_be]

        node_bin = shutil.which("node")
        self.assertIsNotNone(node_bin)
        js_test = f"""
import assert from "node:assert/strict";
let userActivation = true;
let nowMs = 1_000_000;
Date.now = () => nowMs;
let rafQueue = [];
globalThis.cancelAnimationFrame = id => {{ rafQueue = rafQueue.filter(r => r.id !== id); }};
globalThis.Blob = class {{
  constructor(parts, opts) {{
    this.parts = parts;
    this.type = opts?.type || "";
    this.size = parts.reduce((n, p) => n + (p?.byteLength ?? p?.length ?? p?.size ?? 0), 0);
  }}
}};
globalThis.URL = {{ createObjectURL: () => "blob:test", revokeObjectURL: () => {{}} }};
const listeners = new Map();
globalThis.document = {{
  addEventListener: (ev, fn) => listeners.set(ev, fn),
  removeEventListener: (ev, fn) => {{ if (listeners.get(ev) === fn) listeners.delete(ev); }},
}};
globalThis.localStorage = {{ token: "tok-test", getItem: () => null }};
let sttRequests = [];
globalThis.fetch = async (url, init) => {{
  sttRequests.push({{ url: String(url), headers: init?.headers || {{}}, body: init?.body }});
  return {{ ok: true, status: 200, async json() {{ return {{ text: "Hello test phrase" }}; }} }};
}};
let createdContexts = [];
let freqBins = new Uint8Array(1024);
let timeBytes = new Uint8Array(2048).fill(128);
class FakeAudioContext {{
  constructor() {{
    this.id = createdContexts.length + 1;
    this.state = userActivation ? "running" : "suspended";
    this.closedCount = 0;
    this.sampleRate = 16000;
    this.destination = {{}};
    this.audioWorklet = null;
    createdContexts.push(this);
  }}
  resume() {{
    if (userActivation) {{
      this.state = "running";
      this.onstatechange?.();
      return Promise.resolve();
    }}
    return Promise.resolve();
  }}
  close() {{
    this.state = "closed";
    this.closedCount += 1;
    return Promise.resolve();
  }}
  createMediaStreamSource(vt) {{ return {{ stream: vt, connect: () => {{}}, disconnect: () => {{}} }}; }}
  createAnalyser() {{
    return {{
      frequencyBinCount: freqBins.length,
      fftSize: timeBytes.length,
      minDecibels: -55,
      maxDecibels: -30,
      connect: () => {{}},
      getByteFrequencyData: dst => dst.set(freqBins),
      getByteTimeDomainData: dst => dst.set(timeBytes),
    }};
  }}
  createGain() {{ return {{ gain: {{ value: 0 }}, connect: () => {{}}, disconnect: () => {{}} }}; }}
  createScriptProcessor() {{ return {{ onaudioprocess: null, connect: () => {{}}, disconnect: () => {{}} }}; }}
}}
globalThis.window = globalThis;
globalThis.AudioContext = FakeAudioContext;
let nextRafId = 1;
window.requestAnimationFrame = fn => {{
  const id = nextRafId++;
  rafQueue.push({{ id, fn }});
  return id;
}};
const stepRaf = () => {{
  const batch = rafQueue.splice(0, rafQueue.length);
  for (const item of batch) item.fn();
}};

// Minimal Svelte signal stubs matching compiled G4 identifiers
const u = v => ({{ v }});
const e = s => s.v;
const r = (s, v) => (s.v = v);
let _e, ae, q = {{ id: "mic-1", getAudioTracks: () => [{{ stop() {{}} }}] }};
let te, Ie = !1, Se = [], B = null, _acResTs = 0;
const P = u(null), _srvBusy = u(!1), _hasSpoken = u(!1), _auVoiceSt = u("idle"), _auAnsStt = u(!1), _auRes = u(!1), _auSub = u(!1);
const D = u(!1), z = u(!1), xe = u(!1), he = u(0), ee = u(!1), fe = u(!1), _voiceRunning = u(!1), _acSusp = u(!1), _capRole = u("");
const _sttLocal = u(""), _sttModelLocal = u("large-v3-turbo"), _sttEnforce = u(!1), _llmSel = u("glm-4.7-flash-q4_k_m"), _activeLlm = u("glm-4.7-flash-q4_k_m");
const B0 = "/api/v1/audio";
const d = () => !0, c = () => ({{ voiceInterruption: !1, audio: {{ stt: {{}} }} }}), W = () => "glm-4.7-flash-q4_k_m";
const $a = async () => {{}}, Nt = {{ error: m => {{ throw new Error("Unexpected toast error: " + m); }} }};
const bp = (blob, name) => ({{ blob, name }});
const _sttNorm = v => String(v || "").trim().toLowerCase();
const _effSttModel = () => "large-v3-turbo";
const _auListenAllowed = () => !1, _auBlk = () => !1, _auCur = () => null, _auVoiceStopPrompt = () => {{}};
const _setCap = (rl, tx) => {{ r(_capRole, rl); }}, $e = () => {{}};
let submittedPrompts = [];
const U = () => async (text, opts) => {{ submittedPrompts.push({{ text, opts }}); return {{ status: "submitted" }}; }};

// Declare extracted G4 const bindings as const so any accidental const reassignment throws TypeError!
const {sig_js};
let {cap_js};
let startCalls = 0, stopCalls = 0, ltCalls = 0, mockRecState = "inactive";
let {zt_yt_js};
const lt = () => {{ ltCalls++; _cap.startVad?.(); }};
te = {{
  get state() {{ return _cap.mode === "pcm" ? (_cap.rec ? "recording" : "inactive") : mockRecState; }},
  start() {{ startCalls++; _cap.rec = true; }},
  stop() {{ stopCalls++; _cap.rec = false; yt(!0); }},
}};
let {be_re_js};

// 1) Synchronous Start click unlocks AudioContext BEFORE slow async LLM readiness wait (>5s expires activation)
const ctx0 = _unlockStdAudioCtx();
assert.equal(ctx0.state, "running");
userActivation = false;
r(_voiceRunning, !0);

// 98 seconds later, lt() calls re(q): MUST reuse ctx0 cleanly instead of closing it and spawning a suspended context!
re(q);
assert.equal(createdContexts.length, 1, "re(q) must preserve pre-warmed AudioContext");
assert.equal(_e, ctx0);
assert.equal(_e.state, "running");
assert.equal(ctx0.closedCount, 0);
assert.equal(e(_acSusp), !1);

// 2) Single-bin 60Hz/floor hum must NOT falsely hold speech active
freqBins.fill(0);
freqBins[2] = 40; // bin 2 (47Hz hum)
freqBins[5] = 8;  // sub-threshold noise
stepRaf();
assert.equal(e(z), !1, "Single-bin hum must not start recording");
assert.equal(startCalls, 0);

// 3) Real multi-bin speech triggers recording, accumulates PCM, then 2s silence runs yt->zt->STT->U() with zero TypeError!
freqBins[4] = 35; freqBins[8] = 42; freqBins[15] = 28;
stepRaf();
assert.equal(e(z), !0, "Multi-bin speech must start recording");
assert.equal(startCalls, 1);
_cap.mode = "pcm";
_pushPcm(new Float32Array(2048).fill(0.1));

nowMs += 2100;
freqBins.fill(0);
freqBins[1] = 25; // persistent low-bin noise shouldn't block 2s silence finalization
stepRaf();
assert.equal(stopCalls, 1, "Silence after speech must call te.stop()");
assert.equal(Ie, !1, "yt(!0) must consume finalize flag Ie");
await new Promise(rs => setTimeout(rs, 20));
assert.equal(sttRequests.length, 1, "zt() must POST captured WAV to /transcriptions without const assignment TypeError");
assert.equal(submittedPrompts.length, 1, "zt() must submit transcribed text through U()");
assert.equal(submittedPrompts[0].text, "Hello test phrase");
assert.equal(_stdSttBox.v, null, "_stdSttBox must reset cleanly after turn");

// 4) Max utterance duration (45s) finalizes even if continuous ambient sound keeps _spOn true (after assistant turn finishes)
r(_srvBusy, !1);
_cap.startVad();
freqBins[4] = 50; freqBins[9] = 50; freqBins[20] = 50;
stepRaf();
assert.equal(e(z), !0);
nowMs += 46_000;
stepRaf(); // continuous noise, yet >45s elapsed -> forces finalize!
assert.equal(stopCalls, 2, "Continuous >45s audio must force te.stop() instead of hanging forever");

// 5) If te.state was not recording when finalizing, Mt recovers cleanly and keeps RAF alive
_cap.startVad();
const badTe = {{ get state() {{ return "inactive"; }}, start() {{}}, stop() {{}} }};
te = badTe;
freqBins[4] = 50; freqBins[9] = 50; freqBins[20] = 50;
stepRaf();
assert.equal(e(z), !0);
nowMs += 2100;
freqBins.fill(0);
stepRaf();
assert.equal(e(z), !1, "Must reset z when te.state !== recording");
assert.equal(rafQueue.length > 0, true, "RAF loop must survive when te.state !== recording");

// 6) Explicit Stop (Ue) closes pre-warmed AudioContext
await Ue();
assert.equal(ctx0.closedCount, 1);
assert.equal(_e, void 0);
console.log("STD_AUDIOCONTEXT_VAD_OK");
"""
        proc = subprocess.run([node_bin, "--input-type=module", "-e", js_test], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertIn("STD_AUDIOCONTEXT_VAD_OK", proc.stdout)

    def test_p0_bfcache_pagehide_pageshow_and_broadcast_client_id_dedup(self):
        import importlib.util
        import shutil

        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node binary unavailable")

        spec = importlib.util.spec_from_file_location("s9_p0", SCRIPTS_DIR / "build_openwebui_v0135_voice_llm_readiness_patch.py")
        s9 = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(s9)

        b1_txt = (PATCHES_V0135 / "B1EqPYAs.js").read_text(encoding="utf-8")
        c2_start = b1_txt.index("/*OWUI_VOICE_REMEDIATION_V3*/class C2")
        c2_end = b1_txt.index("const I2=()=>{", c2_start)
        c2_src = b1_txt[c2_start:c2_end]

        for needle in (
            'new BroadcastChannel("owui_voice_cid")',
            'window.addEventListener("pageshow",window.__owuiOnVoicePageShow)',
            'window.addEventListener("pagehide",_onRtPageHide)',
            'window.addEventListener("pageshow",_onRtPageShow)',
            'fail(o,code="session_failed"){clearTimeout(this.reconnectTimer)',
        ):
            self.assertIn(needle, b1_txt)

        js_test = f"""
import assert from "node:assert/strict";
const channels = [];
class FakeBroadcastChannel {{
  constructor(name) {{
    this.name = name;
    this.onmessage = null;
    channels.push(this);
  }}
  postMessage(data) {{
    for (const ch of channels) {{
      if (ch !== this && ch.name === this.name && typeof ch.onmessage === "function") {{
        ch.onmessage({{ data }});
      }}
    }}
  }}
}}
const sess = {{ owui_voice_client_id: "cid-cloned-tab" }};
globalThis.BroadcastChannel = FakeBroadcastChannel;
globalThis.sessionStorage = {{
  getItem: k => sess[k] ?? null,
  setItem: (k, v) => {{ sess[k] = String(v); }},
}};
globalThis.window = globalThis;
globalThis.document = {{ getElementById: () => null }};
globalThis.localStorage = {{ token: "tok-bc", getItem: () => null }};

// Simulate an existing older tab holding cid-cloned-tab with an active call
const olderTab = new FakeBroadcastChannel("owui_voice_cid");
olderTab.onmessage = ev => {{
  if (ev?.data?.type === "probe" && ev.data.cid === "cid-cloned-tab") {{
    olderTab.postMessage({{ type: "ack", cid: "cid-cloned-tab", tid: "tid-older", born: 1, active: true }});
  }}
}};

const releaseCalls = [];
globalThis.fetch = async (url, init) => {{
  releaseCalls.push({{ url: String(url), keepalive: Boolean(init?.keepalive), body: JSON.parse(init?.body || "{{}}") }});
  return {{ ok: true, status: 200, async json() {{ return {{ ok: true }}; }} }};
}};

{s9.VOICE_LLM_HELPER_JS}

// Initial boot reads cloned id thenBroadcastChannel probe immediately rotates sessionStorage away from colliding cid
const firstRead = window.__owuiGetVoiceClientId();
assert.equal(firstRead, "cid-cloned-tab");
const rotated = window.__owuiGetVoiceClientId();
assert.notEqual(rotated, "cid-cloned-tab");
assert.ok(rotated.startsWith("cid-"));

// C2.fail releases _preparedVoiceSessionId except on conflict
Object.defineProperty(globalThis, "navigator", {{ configurable: true, value: {{ mediaDevices: {{}} }} }});
const Tn = () => "call-x";
{c2_src}
const errs = [];
const br = new C2({{ context: () => ({{ modelId: "m" }}), change: () => {{}}, error: m => errs.push(m) }});
br.connecting = true;
br._preparedVoiceSessionId = "rt-fail-rel";
br.fail("Connection dropped mid-handshake", "session_failed");
await new Promise(r => setTimeout(r, 10));
assert.equal(releaseCalls.length, 1);
assert.equal(releaseCalls[0].body.action, "release");
assert.equal(releaseCalls[0].body.mode, "realtime");
assert.equal(releaseCalls[0].body.session_id, "rt-fail-rel");
assert.equal(releaseCalls[0].keepalive, true);

br.connecting = true;
br._preparedVoiceSessionId = "rt-conflict-keep";
br.fail("Busy", "conflict");
await new Promise(r => setTimeout(r, 10));
assert.equal(releaseCalls.length, 1, "Conflict failure must not release another tab session");

console.log("P0_BFCACHE_AND_CLIENT_ID_OK");
"""
        proc = subprocess.run([node_bin, "--input-type=module", "-e", js_test], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertIn("P0_BFCACHE_AND_CLIENT_ID_OK", proc.stdout)


if __name__ == "__main__":
    unittest.main()
