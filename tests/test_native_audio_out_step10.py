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

// Realtime audio output mode selector respects raw_audio_output + Native Audio workflow toggle
window.__owuiIsNativeAudioWorkflowEnabled = () => true;
assert.strictEqual(window.__owuiGetRealtimeAudioOutputMode("minicpm-o-4.5"), "raw_audio");
assert.strictEqual(window.__owuiGetRealtimeAudioOutputMode("qwen4-35b"), "tts_pipeline");
window.__owuiIsNativeAudioWorkflowEnabled = () => false;
assert.strictEqual(window.__owuiGetRealtimeAudioOutputMode("minicpm-o-4.5"), "tts_pipeline");
"""
        res = subprocess.run([node_bin, "-e", test_js], capture_output=True, text=True, check=False)
        self.assertEqual(res.returncode, 0, f"Node test failed:\n{res.stderr}\n{res.stdout}")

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
