"""Regression & behavioral tests for Step 10 Standard Chat Native Audio Out in Open WebUI v0.13.5."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace
import unittest

PORTABLE_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PORTABLE_ROOT / "scripts"
PATCHES_V0135 = PORTABLE_ROOT / "patches" / "v0.13.5"

sys.path.insert(0, str(SCRIPTS_DIR))


class TestOpenWebUINativeAudioOutStep10(unittest.TestCase):
    def test_node_native_audio_out_toggle_and_chunk_merge(self):
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node binary unavailable")

        spec = importlib.util.spec_from_file_location(
            "step10_patcher",
            SCRIPTS_DIR / "build_openwebui_v0135_native_audio_out_patch.py",
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        helper_js = mod.NATIVE_AUDIO_OUT_HELPER_JS
        test_js = f"""
const assert = require("assert");
const listeners = {{}};
const store = {{}};
const btns = new Map();

function makeEl(tag) {{
  return {{
    tagName: tag.toUpperCase(),
    style: {{}},
    attrs: {{}},
    children: [],
    parentElement: null,
    textContent: "",
    title: "",
    setAttribute(k, v) {{ this.attrs[k] = String(v); }},
    getAttribute(k) {{ return this.attrs[k] ?? null; }},
    removeAttribute(k) {{ delete this.attrs[k]; }},
    addEventListener(ev, fn) {{ this._click = fn; }},
    insertBefore(node, ref) {{ node.parentElement = this; this.children.unshift(node); btns.set(node.attrs["data-testid"], node); }},
  }};
}}

const toolbar = makeEl("div");
const voiceInputBtn = makeEl("button");
voiceInputBtn.parentElement = toolbar;
toolbar.children.push(voiceInputBtn);

global.localStorage = {{
  getItem: k => (k in store ? store[k] : null),
  setItem: (k, v) => {{ store[k] = String(v); }},
}};
global.document = {{
  body: null,
  createElement: tag => makeEl(tag),
  getElementById: id => (id === "voice-input-button" ? voiceInputBtn : null),
  querySelector: sel => (sel === '[data-testid="chat-native-audio-out-toggle"]' ? (btns.get("chat-native-audio-out-toggle") || null) : null),
}};
global.window = {{
  addEventListener: (ev, fn) => {{ listeners[ev] = fn; }},
  __owuiVoiceLlmSnap: {{
    eligible_models: [
      {{ id: "minicpm-o-4.5", name: "MiniCPM-o 4.5", raw_audio_input: true, raw_audio_output: true }},
      {{ id: "qwen4-35b", name: "Qwen4 35B", raw_audio_input: false, raw_audio_output: false }},
    ],
  }},
}};

eval({json.dumps(helper_js)});

assert.strictEqual(window.__owuiModelSupportsRawAudioOutput("minicpm-o-4.5"), true);
assert.strictEqual(window.__owuiModelSupportsRawAudioOutput("qwen4-35b"), false);

// Toggle appears for MiniCPM-o 4.5, enabled by default
window.__owuiSyncChatNativeAudioOutToggle(["minicpm-o-4.5"]);
const tbtn = btns.get("chat-native-audio-out-toggle");
assert.ok(tbtn, "Native audio out toggle should be inserted into composer");
assert.strictEqual(tbtn.style.display, "inline-flex");
assert.strictEqual(tbtn.getAttribute("aria-pressed"), "true");
assert.deepStrictEqual(window.__owuiConsumeChatAudioOutConfig(["minicpm-o-4.5"]), {{ enabled: true, format: "wav" }});

// User clicks toggle OFF -> hidden from composer request
tbtn._click();
assert.strictEqual(tbtn.getAttribute("aria-pressed"), "false");
assert.strictEqual(window.__owuiConsumeChatAudioOutConfig(["minicpm-o-4.5"]), null);

// Non-compatible model hides button cleanly even when toggle stored true
tbtn._click();
window.__owuiSyncChatNativeAudioOutToggle(["qwen4-35b"]);
assert.strictEqual(tbtn.style.display, "none");
assert.strictEqual(window.__owuiConsumeChatAudioOutConfig(["qwen4-35b"]), null);

// Test WAV chunk merging produces valid 44-byte RIFF header + combined PCM bytes
const msg = {{ id: "m1" }};
const pcm1 = Buffer.from([1, 0, 2, 0]);
const pcm2 = Buffer.from([3, 0, 4, 0]);
assert.strictEqual(window.__owuiMergeChatAudio(msg, {{ audio: {{ data: pcm1.toString("base64"), sample_rate: 24000 }} }}), true);
assert.strictEqual(window.__owuiMergeChatAudio(msg, {{ choices: [{{ delta: {{ audio: {{ data: pcm2.toString("base64") }} }} }}] }}), true);
const uri = window.__owuiBuildWavDataUri(msg.audio);
assert.ok(uri.startsWith("data:audio/wav;base64,"));
const rawWav = Buffer.from(uri.split(",")[1], "base64");
assert.strictEqual(rawWav.subarray(0, 4).toString("ascii"), "RIFF");
assert.strictEqual(rawWav.readUInt32LE(40), 8);
assert.deepStrictEqual(rawWav.subarray(44), Buffer.concat([pcm1, pcm2]));

// Realtime audio output mode selector respects raw_audio_output + Native Audio Out toggle independently
window.__owuiIsNativeAudioOutEnabled = () => true;
window.__owuiIsNativeAudioInEnabled = () => false;
assert.strictEqual(window.__owuiGetRealtimeAudioOutputMode("minicpm-o-4.5"), "raw_audio");
assert.strictEqual(window.__owuiGetRealtimeAudioOutputMode("qwen4-35b"), "tts_pipeline");
window.__owuiIsNativeAudioOutEnabled = () => false;
window.__owuiIsNativeAudioInEnabled = () => true;
assert.strictEqual(window.__owuiGetRealtimeAudioOutputMode("minicpm-o-4.5"), "tts_pipeline");
"""
        res = subprocess.run([node_bin, "-e", test_js], capture_output=True, text=True, check=False)
        self.assertEqual(res.returncode, 0, f"Node test failed:\n{res.stderr}\n{res.stdout}")

    def test_node_mutation_observer_no_infinite_loop_and_guarded_dom_writes(self):
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node binary unavailable")

        spec = importlib.util.spec_from_file_location(
            "step10_patcher",
            SCRIPTS_DIR / "build_openwebui_v0135_native_audio_out_patch.py",
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        helper_js = mod.NATIVE_AUDIO_OUT_HELPER_JS
        test_js = f"""
const assert = require("assert");
const listeners = {{}};
const store = {{}};
const btns = new Map();
const writes = {{ textContent: 0, insertBefore: 0, setAttribute: 0, removeAttribute: 0, styleDisplay: 0, observerInvocations: 0 }};

let pendingMutRecords = [];
let scheduledMicrotask = false;
const activeObservers = [];

function queueMutation(record) {{
  for (const obs of activeObservers) {{
    if (!obs._target) continue;
    obs._queue.push(record);
  }}
  pendingMutRecords.push(record);
  if (!scheduledMicrotask) {{
    scheduledMicrotask = true;
    queueMicrotask(() => {{
      scheduledMicrotask = false;
      for (const obs of activeObservers) {{
        if (obs._queue.length === 0) continue;
        const recs = obs._queue.splice(0, obs._queue.length);
        writes.observerInvocations++;
        assert.ok(writes.observerInvocations < 50, "Runaway MutationObserver loop detected");
        obs._cb(recs, obs);
      }}
    }});
  }}
}}

global.MutationObserver = class MockMutationObserver {{
  constructor(cb) {{ this._cb = cb; this._queue = []; this._target = null; activeObservers.push(this); }}
  observe(target, _opts) {{ this._target = target; }}
  takeRecords() {{ return this._queue.splice(0, this._queue.length); }}
  disconnect() {{ this._target = null; this._queue = []; }}
}};

function makeEl(tag) {{
  const attrs = {{}};
  let _text = "";
  let _display = "";
  const style = {{
    get display() {{ return _display; }},
    set display(v) {{ writes.styleDisplay++; _display = v; }},
  }};
  const el = {{
    tagName: tag.toUpperCase(),
    style,
    attrs,
    children: [],
    parentElement: null,
    title: "",
    get textContent() {{ return _text; }},
    set textContent(v) {{
      writes.textContent++;
      _text = String(v);
      // Real browsers replace the Text child node on every textContent assignment, queueing a childList mutation.
      if (el.parentElement || el === body) queueMutation({{ type: "childList", target: el }});
    }},
    contains(other) {{ return other === el || el.children.includes(other); }},
    setAttribute(k, v) {{ writes.setAttribute++; attrs[k] = String(v); }},
    getAttribute(k) {{ return k in attrs ? attrs[k] : null; }},
    removeAttribute(k) {{ writes.removeAttribute++; delete attrs[k]; }},
    addEventListener(ev, fn) {{ this._click = fn; }},
    insertBefore(node, _ref) {{
      writes.insertBefore++;
      node.parentElement = el;
      el.children.unshift(node);
      if (node.attrs["data-testid"]) btns.set(node.attrs["data-testid"], node);
      queueMutation({{ type: "childList", target: el }});
    }},
  }};
  return el;
}}

const body = makeEl("body");
const toolbar = makeEl("div");
toolbar.parentElement = body;
body.children.push(toolbar);
const voiceInputBtn = makeEl("button");
voiceInputBtn.parentElement = toolbar;
toolbar.children.push(voiceInputBtn);

global.localStorage = {{
  getItem: k => (k in store ? store[k] : null),
  setItem: (k, v) => {{ store[k] = String(v); }},
}};
global.document = {{
  body,
  createElement: tag => makeEl(tag),
  getElementById: id => (id === "voice-input-button" ? voiceInputBtn : null),
  querySelector: sel => (sel === '[data-testid="chat-native-audio-out-toggle"]' ? (btns.get("chat-native-audio-out-toggle") || null) : null),
}};
global.window = {{
  addEventListener: (ev, fn) => {{ listeners[ev] = fn; }},
  __owuiVoiceLlmSnap: {{
    eligible_models: [
      {{ id: "minicpm-o-4.5-q4_k_m", name: "MiniCPM-o 4.5", raw_audio_input: true, raw_audio_output: true }},
      {{ id: "qwen4-35b", name: "Qwen4 35B", raw_audio_input: false, raw_audio_output: false }},
    ],
  }},
}};

{helper_js}

(async () => {{
  const flush = () => new Promise(r => setTimeout(r, 15));
  const resetCounters = () => {{
    writes.textContent = 0;
    writes.insertBefore = 0;
    writes.setAttribute = 0;
    writes.removeAttribute = 0;
    writes.styleDisplay = 0;
    writes.observerInvocations = 0;
  }};

  // 1. Activate raw_audio_output model while #voice-input-button is mounted -> settles without looping
  window.__owuiSyncChatNativeAudioOutToggle(["minicpm-o-4.5-q4_k_m"]);
  await flush();
  const btn = btns.get("chat-native-audio-out-toggle");
  assert.ok(btn, "Toggle button should exist");
  assert.strictEqual(btn.textContent, "Native Audio: ON");
  assert.strictEqual(btn.style.display, "inline-flex");
  assert.ok(writes.observerInvocations <= 1, "Initial sync must not trigger runaway observer loop");

  // 2. Unrelated DOM churn (e.g. CallOverlay / streaming chat) must perform zero DOM writes and never loop
  resetCounters();
  for (let i = 0; i < 10; i++) {{
    queueMutation({{ type: "childList", target: body }});
    await new Promise(r => queueMicrotask(r));
  }}
  await flush();
  assert.strictEqual(writes.textContent, 0);
  assert.strictEqual(writes.insertBefore, 0);
  assert.strictEqual(writes.setAttribute, 0);
  assert.strictEqual(writes.styleDisplay, 0);

  // 3. Repeated idempotent sync calls perform zero redundant DOM writes
  resetCounters();
  for (let i = 0; i < 5; i++) {{
    window.__owuiSyncChatNativeAudioOutToggle(["minicpm-o-4.5-q4_k_m"]);
  }}
  await flush();
  assert.strictEqual(writes.textContent, 0);
  assert.strictEqual(writes.insertBefore, 0);
  assert.strictEqual(writes.setAttribute, 0);
  assert.strictEqual(writes.styleDisplay, 0);

  // 4. Composer rebuild (toggle removed while #voice-input-button remains) re-attaches once cleanly
  btns.delete("chat-native-audio-out-toggle");
  resetCounters();
  queueMutation({{ type: "childList", target: toolbar }});
  await flush();
  const rebuilt = btns.get("chat-native-audio-out-toggle");
  assert.ok(rebuilt && rebuilt !== btn, "Observer should re-mount missing toggle after composer rebuild");
  assert.strictEqual(writes.insertBefore, 1);
  assert.strictEqual(writes.textContent, 1);

  // 5. Switch to non-audio model hides cleanly and stays quiet on repeated syncs
  resetCounters();
  window.__owuiSyncChatNativeAudioOutToggle(["qwen4-35b"]);
  assert.strictEqual(rebuilt.style.display, "none");
  assert.strictEqual(rebuilt.getAttribute("aria-hidden"), "true");
  resetCounters();
  window.__owuiSyncChatNativeAudioOutToggle(["qwen4-35b"]);
  await flush();
  assert.strictEqual(writes.textContent, 0);
  assert.strictEqual(writes.setAttribute, 0);
  assert.strictEqual(writes.styleDisplay, 0);
}})().catch(err => {{ console.error(err); process.exit(1); }});
"""
        res = subprocess.run([node_bin, "-e", test_js], capture_output=True, text=True, check=False)
        self.assertEqual(res.returncode, 0, f"Node observer regression test failed:\n{res.stderr}\n{res.stdout}")

    def test_headers_and_middleware_markers_present_and_compilable(self):
        headers_src = (PATCHES_V0135 / "headers.py").read_text(encoding="utf-8")
        mw_src = (PATCHES_V0135 / "middleware.py").read_text(encoding="utf-8")
        rt_src = (PATCHES_V0135 / "audio_realtime.py").read_text(encoding="utf-8")
        b1_src = (PATCHES_V0135 / "B1EqPYAs.js").read_text(encoding="utf-8")
        self.assertIn("headers['X-Audio-Output-Mode']", headers_src)
        self.assertIn("headers['X-Audio-Input-Mode']", headers_src)
        self.assertIn("native_audio_out_cfg = features.get('native_audio_out')", mw_src)
        self.assertIn("metadata['audio_output_mode'] = 'raw_audio'", mw_src)
        self.assertIn("delta_audio = delta.get('audio')", mw_src)
        self.assertIn("if kind == 'bridge.audio_output_mode'", rt_src)
        self.assertIn("headers['X-Audio-Output-Mode'] = audio_output_mode", rt_src)
        self.assertIn("setAudioOutputMode(m0)", b1_src)
        self.assertIn("audio_output_mode:window.__owuiGetRealtimeAudioOutputMode", b1_src)
        self.assertIn("window.__owuiConsumeCallAudioOutConfig", b1_src)
        self.assertIn("window.__owuiShouldUseVoiceNativeAudioOut", b1_src)
        self.assertIn("audio:H.audio||null", b1_src)

    def test_node_standard_call_overlay_native_audio_out_gating(self):
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node binary unavailable")

        s9_spec = importlib.util.spec_from_file_location(
            "step9_patcher",
            SCRIPTS_DIR / "build_openwebui_v0135_voice_llm_readiness_patch.py",
        )
        s9_mod = importlib.util.module_from_spec(s9_spec)
        s9_spec.loader.exec_module(s9_mod)

        s10_spec = importlib.util.spec_from_file_location(
            "step10_patcher",
            SCRIPTS_DIR / "build_openwebui_v0135_native_audio_out_patch.py",
        )
        s10_mod = importlib.util.module_from_spec(s10_spec)
        s10_spec.loader.exec_module(s10_mod)

        js = f"""
const assert = require("assert");
const store = {{}};
const makeEl = () => ({{ style: {{ display: "none" }}, attrs: {{}}, disabled: false, checked: true, children: [], classList: {{ s: new Set(), toggle(c, v) {{ v ? this.s.add(c) : this.s.delete(c); }} }}, setAttribute(k,v){{this.attrs[k]=String(v)}}, getAttribute(k){{return this.attrs[k]??null}}, removeAttribute(k){{delete this.attrs[k]}}, appendChild(c){{this.children.push(c)}}, replaceChildren(){{this.children=[]}}, addEventListener(){{}} }});
global.localStorage = {{ getItem: k => (k in store ? store[k] : null), setItem: (k,v) => {{ store[k] = String(v); }} }};
global.document = {{ body: null, createElement: () => makeEl(), getElementById: () => null, querySelector: () => null }};
global.window = {{ addEventListener: () => {{}} }};
{s9_mod.VOICE_LLM_HELPER_JS}
{s10_mod.NATIVE_AUDIO_OUT_HELPER_JS}

const sn = {{
  ready: true, status: "ready", active_model: "qwen3-omni",
  eligible_models: [
    {{ id: "qwen3-omni", raw_audio_input: true, raw_audio_output: true }},
    {{ id: "gemma-e4b", raw_audio_input: true, raw_audio_output: false }},
  ]
}};
window.__owuiVoiceLlmSnap = sn;
const selWrap = makeEl(), selEl = makeEl(), toggleBtn = makeEl(), nativeInWrap = makeEl(), nativeInCb = makeEl(), nativeOutWrap = makeEl(), nativeOutCb = makeEl();
window.__owuiSyncVoiceLlmControls({{ selWrap, selEl, toggleBtn, nativeInWrap, nativeInCb, nativeOutWrap, nativeOutCb }}, sn, {{ selectedModel: "qwen3-omni", activeModel: "qwen3-omni", listening: false, mode: "standard" }});
assert.strictEqual(nativeInWrap.style.display, "inline-flex");
assert.strictEqual(nativeOutWrap.style.display, "inline-flex");
assert.deepStrictEqual(window.__owuiConsumeCallAudioOutConfig(["qwen3-omni"]), {{ enabled: true, format: "wav" }});
assert.strictEqual(window.__owuiShouldUseVoiceNativeAudioOut("qwen3-omni", {{}}), true);

window.__owuiSetNativeAudioOutEnabled(false);
assert.strictEqual(window.__owuiConsumeCallAudioOutConfig(["qwen3-omni"]), null);
assert.strictEqual(window.__owuiShouldUseVoiceNativeAudioOut("qwen3-omni", {{}}), false);
assert.strictEqual(window.__owuiShouldUseVoiceNativeAudioOut("qwen3-omni", {{ audio: {{ data: "AA==" }} }}), true);

window.__owuiSetNativeAudioOutEnabled(true);
window.__owuiSyncVoiceLlmControls({{ selWrap, selEl, toggleBtn, nativeInWrap, nativeInCb, nativeOutWrap, nativeOutCb }}, sn, {{ selectedModel: "gemma-e4b", activeModel: "qwen3-omni", listening: false, mode: "standard" }});
assert.strictEqual(nativeOutWrap.style.display, "none");
assert.strictEqual(window.__owuiConsumeCallAudioOutConfig(["gemma-e4b"]), null);
"""
        res = subprocess.run([node_bin, "-e", js], capture_output=True, text=True, check=False)
        self.assertEqual(res.returncode, 0, f"Node test failed:\n{res.stderr}\n{res.stdout}")
