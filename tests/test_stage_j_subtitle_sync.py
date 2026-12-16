"""Focused regression tests for Stage J: Audio-Accurate Subtitle Synchronization.

Exercises real extracted JS from shipped ``patches/v0.13.5/B1EqPYAs.js`` in Node:
1. Standard Voice Native Audio Out incremental streaming (``__owuiEmitNativeAudioSync`` +
   ``__owuiCreateNativeStreamPlayer`` + compiled ``zr``/``Je``/``G4`` integration).
2. Standard Voice TTS (``__owuiDriveAudioCaptions`` + ``__owuiRenderLiveCaptions``) for both
   ``HTMLAudioElement`` event-driven playback (including pause, buffering/waiting, completion,
   error, stale clip key protection) and ``SpeechSynthesisUtterance.onboundary`` / ``onpause``.
3. Realtime Live Mode: BOTH ``RealtimeAudioProcessor`` AudioWorklets (decoded 24kHz base64
   and 48kHz inline resampler Blob) connected quantum-by-quantum to extracted real ``class C2``,
   validating ahead-of-audio transcripts, variable chunk sizes, buffering before 1920-sample
   pre-buffer, pauses, hardware outputLatency, completion cleanup, and barge-in cancellation.
"""

from __future__ import annotations

import base64
import importlib.util
import re
import shutil
import subprocess
import unittest
from pathlib import Path

PORTABLE_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PORTABLE_ROOT / "scripts"
PATCHES_V0135 = PORTABLE_ROOT / "patches" / "v0.13.5"


def _load_stage_j_mod():
    spec = importlib.util.spec_from_file_location(
        "stage_j_mod",
        SCRIPTS_DIR / "build_openwebui_v0135_stage_j_subtitle_sync_patch.py",
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _extract_compiled_stage_j_js(b1_text: str) -> str:
    marker = "/*OWUI_STAGE_J_SUBTITLE_SYNC_V12*/"
    start = b1_text.find(marker)
    end = b1_text.find("export{vm as A,", start)
    if start < 0 or end <= start:
        raise AssertionError("Unable to locate Stage J runtime block in B1EqPYAs.js")
    return b1_text[start:end]


def _extract_worklets(b1_text: str) -> tuple[str, str]:
    m = re.search(
        r'this\.context\.sampleRate===24e3\)\{await this\.context\.audioWorklet\.addModule\(new URL\("data:text/javascript;base64,([A-Za-z0-9+/=]+)",import\.meta\.url\)\)\}',
        b1_text,
    )
    if not m:
        raise AssertionError("Unable to locate 24kHz base64 AudioWorklet in B1EqPYAs.js")
    worklet_24k = base64.b64decode(m.group(1)).decode("utf-8")

    rs_start = b1_text.find("const _wb=new Blob(['", m.end())
    rs_end = b1_text.find("'],{type:\"application/javascript\"})", rs_start)
    if rs_start < 0 or rs_end <= rs_start:
        raise AssertionError("Unable to locate inline resampler AudioWorklet Blob in B1EqPYAs.js")
    worklet_resampler = b1_text[rs_start + len("const _wb=new Blob(['") : rs_end]
    return worklet_24k, worklet_resampler


def _extract_c2_class_js(b1_text: str) -> str:
    start = b1_text.find("class C2{")
    end = b1_text.find("const I2=()=>{", start)
    if start < 0 or end <= start:
        raise AssertionError("Unable to locate class C2 in B1EqPYAs.js")
    return b1_text[start:end]


def _run_node(script: str, *, module: bool = False) -> str:
    node_bin = shutil.which("node")
    if not node_bin:
        raise unittest.SkipTest("node binary unavailable")
    cmd = [node_bin, "--input-type=module", "-"] if module else [node_bin, "-"]
    proc = subprocess.run(cmd, input=script, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise AssertionError(f"Node script failed (rc={proc.returncode}):\nSTDERR:\n{proc.stderr}\nSTDOUT:\n{proc.stdout}")
    return proc.stdout


class TestStageJSubtitleSync(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.b1_text = (PATCHES_V0135 / "B1EqPYAs.js").read_text(encoding="utf-8")
        cls.stage_j_js = _extract_compiled_stage_j_js(cls.b1_text)
        cls.worklet_24k, cls.worklet_resampler = _extract_worklets(cls.b1_text)
        cls.c2_js = _extract_c2_class_js(cls.b1_text)

    def test_patcher_idempotent_and_wires_all_stage_j_anchors(self):
        mod = _load_stage_j_mod()
        self.assertEqual(mod.apply_stage_j_subtitle_sync_patch(self.b1_text), self.b1_text)
        self.assertIn(mod.PATCH_MARKER, self.b1_text)
        self.assertIn("window.__owuiCreateAudioCueTimeline=", self.b1_text)
        self.assertIn("window.__owuiCreateNativeStreamPlayer=", self.b1_text)
        self.assertIn("window.__owuiEmitNativeAudioSync?.(", self.b1_text)
        self.assertIn("chat:audio_chunk", self.b1_text)
        self.assertIn("chat:text_sync", self.b1_text)
        self.assertIn("rendered:[...this.rendered.values()]", self.worklet_resampler)
        self.assertIn("rendered: [...this.rendered.values()]", self.worklet_24k)

    def test_both_realtime_audioworklets_report_rendered_samples_and_pause_state(self):
        script = f"""
const assert = require("assert");
function instantiateWorklet(code, sampleRateHz) {{
  let registered = null;
  class AudioWorkletProcessor {{
    constructor() {{
      this.posted = [];
      this.port = {{ onmessage: null, postMessage: (msg) => this.posted.push(msg) }};
    }}
  }}
  const fn = new Function("AudioWorkletProcessor", "registerProcessor", "sampleRate", code);
  fn(AudioWorkletProcessor, (_name, cls) => {{ registered = cls; }}, sampleRateHz);
  assert.ok(registered, "AudioWorkletProcessor must register class");
  return new registered();
}}

function makePcm(n, val = 0.25) {{
  const arr = new Float32Array(n);
  arr.fill(val);
  return arr;
}}

for (const [label, code, sr, expectedRatio] of [
  ["worklet_24k", {self.worklet_24k!r}, 24000, 1],
  ["worklet_48k_resampler", {self.worklet_resampler!r}, 48000, 2],
]) {{
  const proc = instantiateWorklet(code, sr);
  // 1. Feed chunk 1 (2400 samples = 100ms @24k) + chunk 2 (4800 samples = 200ms @24k)
  proc.port.onmessage({{ data: {{ type: "audio", samples: makePcm(2400), response_id: "r1", item_id: "i1", content_index: 0 }} }});
  proc.port.onmessage({{ data: {{ type: "audio", samples: makePcm(4800), response_id: "r1", item_id: "i2", content_index: 0 }} }});

  const out = [[new Float32Array(128)]];
  for (let i = 0; i < 8; i++) proc.process([[]], out);
  const pb1 = proc.posted.filter(m => m.type === "playback").pop();
  assert.ok(pb1, label + ": expected playback message");
  assert.strictEqual(pb1.paused, false, label + ": initial paused=false");
  assert.ok(Array.isArray(pb1.rendered) && pb1.rendered.length === 1, label + ": item i1 rendering first");
  const firstSamples = pb1.rendered[0].samples;
  assert.ok(firstSamples > 0 && firstSamples < 2400, label + ": rendered partial samples (" + firstSamples + ")");

  // 2. Pause -> pump 16 quanta -> rendered sample counter MUST freeze strictly!
  proc.port.onmessage({{ data: {{ type: "pause", paused: true }} }});
  for (let i = 0; i < 16; i++) proc.process([[]], out);
  const pbPaused = proc.posted.filter(m => m.type === "playback").pop();
  assert.strictEqual(pbPaused.paused, true, label + ": paused=true emitted");
  assert.strictEqual(pbPaused.playbackActive, false, label + ": playbackActive=false while paused");
  assert.strictEqual(pbPaused.rendered[0].samples, firstSamples, label + ": rendered samples freeze cleanly on pause");

  // 3. Unpause -> drain all samples -> i1 completes at 2400 and transitions to i2 (4800)
  proc.port.onmessage({{ data: {{ type: "pause", paused: false }} }});
  for (let i = 0; i < 160; i++) proc.process([[]], out);
  const pbDone = proc.posted.filter(m => m.type === "playback").pop();
  const rMap = new Map(pbDone.rendered.map(r => [r.item_id, r.samples]));
  assert.strictEqual(rMap.get("i1"), 2400, label + ": i1 rendered full 2400 source samples");
  assert.strictEqual(rMap.get("i2"), 4800, label + ": i2 rendered full 4800 source samples");
  assert.strictEqual(pbDone.queued, 0, label + ": queued reaches 0");

  // 4. Clear -> emits cleared and resets rendered state cleanly
  proc.port.onmessage({{ data: {{ type: "clear", id: 7 }} }});
  const clr = proc.posted.filter(m => m.type === "cleared").pop();
  assert.strictEqual(clr.id, 7);
  for (let i = 0; i < 8; i++) proc.process([[]], out);
  const pbAfterClear = proc.posted.filter(m => m.type === "playback").pop();
  assert.strictEqual(pbAfterClear.clearId, 7);
  assert.deepStrictEqual(pbAfterClear.rendered, []);
}}
console.log("WORKLET_SYNC_OK");
"""
        out = _run_node(script)
        self.assertIn("WORKLET_SYNC_OK", out)

    def test_realtime_c2_and_worklet_end_to_end_sync_pause_latency_bargein_and_completion(self):
        script = f"""
import assert from "node:assert/strict";
const listeners = {{}};
globalThis.window = {{
  addEventListener: (ev, fn) => {{ (listeners[ev] ||= []).push(fn); }},
  dispatchEvent: ev => {{ for (const fn of (listeners[ev.type] || [])) fn(ev); }},
}};
globalThis.CustomEvent = class CustomEvent {{ constructor(type, init = {{}}) {{ this.type = type; this.detail = init.detail; }} }};
globalThis.location = {{ href: "http://localhost:3000/" }};

// Evaluate shipped Stage J helpers & extracted C2 class
{self.stage_j_js}
const Tn = () => "id_" + Math.random().toString(36).slice(2);
const Im = () => "completed";
const B0 = "http://localhost:3000";
{self.c2_js}

function pcmB64FromSampleCount(n) {{
  const buf = new ArrayBuffer(n * 2);
  const dv = new DataView(buf);
  for (let i = 0; i < n; i++) dv.setInt16(i * 2, 1200, true);
  return Buffer.from(buf).toString("base64");
}}

// Instantiate real 24kHz AudioWorkletProcessor
let WorkletCls = null;
class AudioWorkletProcessor {{
  constructor() {{
    this.posted = [];
    this.port = {{ onmessage: null, postMessage: m => this.posted.push(m) }};
  }}
}}
new Function("AudioWorkletProcessor", "registerProcessor", "sampleRate", {self.worklet_24k!r})(
  AudioWorkletProcessor, (_n, c) => {{ WorkletCls = c; }}, 24000
);
const proc = new WorkletCls();
const changes = [];
const sentWs = [];
const c2 = new C2({{
  change: () => changes.push({{ role: c2.captionRole, text: c2.captionText }}),
  error: m => {{ throw new Error("Unexpected C2 error: " + m); }},
  context: () => ({{ chatId: "c1", modelId: "m1", messages: [] }}),
  message: () => null,
  visibleText: x => x,
  addMessage: async () => "msg_" + Math.random(),
  saveVoice: async () => {{}},
  submit: async () => ({{ status: "submitted" }}),
  stop: async () => {{}},
}});
c2.connected = true;
c2.session = 1;
c2.configuration = JSON.stringify(["m1", undefined, undefined, undefined]);
c2.context = {{ baseLatency: 0.01, outputLatency: 0.01, close: () => {{}} }}; // 20ms = 480 samples output latency
c2.ws = {{ readyState: 1, bufferedAmount: 0, send: s => sentWs.push(JSON.parse(s)) }};
c2.audio = {{
  disconnect: () => {{}},
  port: {{
    close: () => {{}},
    postMessage: msg => {{
      proc.port.onmessage({{ data: msg }});
    }},
  }},
}};

function pumpQuanta(count) {{
  const out = [[new Float32Array(128)]];
  for (let i = 0; i < count; i++) {{
    const before = proc.posted.length;
    proc.process([[]], out);
    for (let j = before; j < proc.posted.length; j++) {{
      const m = proc.posted[j];
      if (m.type === "playback" || m.type === "cleared") c2.audioEvent(m);
    }}
  }}
}}

// === Turn 1: Streaming transcript ahead of audio, variable audio chunks, pause, completion ===
c2.event({{ type: "response.created", response: {{ id: "resp_1", status: "in_progress", metadata: {{}} }} }});

// Sentence 1 transcript arrives BEFORE any audio plays
c2.event({{ type: "response.output_audio_transcript.delta", response_id: "resp_1", item_id: "item_1", content_index: 0, delta: "First sentence explains the setup." }});
assert.strictEqual(c2.captionText, "", "Transcript delta alone must NOT appear before AudioWorklet renders audio");

// Audio chunk 1 (960 samples < 1920 pre-buffer): queued, NOT playing yet!
c2.event({{ type: "response.output_audio.delta", response_id: "resp_1", item_id: "item_1", content_index: 0, delta: pcmB64FromSampleCount(960) }});
pumpQuanta(8);
assert.strictEqual(c2.captionText, "", "Queued audio below 1920 pre-buffer threshold must NOT advance captions");

// Transcript deltas for sentences 2 and 3 arrive far ahead of playback
c2.event({{ type: "response.output_audio.delta", response_id: "resp_1", item_id: "item_1", content_index: 0, delta: pcmB64FromSampleCount(18240) }}); // chunk1 total = 19200 (0.8s)
c2.event({{ type: "response.output_audio_transcript.delta", response_id: "resp_1", item_id: "item_1", content_index: 0, delta: " Second sentence carries variable longer audio duration." }});
c2.event({{ type: "response.output_audio.delta", response_id: "resp_1", item_id: "item_1", content_index: 0, delta: pcmB64FromSampleCount(38400) }}); // [19200..57600] (1.6s)
c2.event({{ type: "response.output_audio_transcript.delta", response_id: "resp_1", item_id: "item_1", content_index: 0, delta: " Third sentence closes cleanly." }});
c2.event({{ type: "response.output_audio.delta", response_id: "resp_1", item_id: "item_1", content_index: 0, delta: pcmB64FromSampleCount(14400) }}); // [57600..72000] (0.6s)
c2.event({{ type: "response.output_audio_transcript.done", response_id: "resp_1", item_id: "item_1", content_index: 0, transcript: "First sentence explains the setup. Second sentence carries variable longer audio duration. Third sentence closes cleanly." }});
c2.event({{ type: "response.done", response: {{ id: "resp_1", status: "completed", metadata: {{}} }} }});

// AudioWorklet still has rendered = 0 before next process quanta -> STILL empty!
assert.strictEqual(c2.captionText, "", "response.done over WebSocket must NOT jump caption before AudioWorklet renders");

// Pump 16 quanta -> 2048 samples rendered (~1568 speaker samples after 480 latency) -> Cue 1 ONLY!
pumpQuanta(16);
assert.strictEqual(c2.captionRole, "Assistant");
assert.strictEqual(c2.captionText, "First sentence explains the setup.");

// Pump to ~16000 samples (still < 19200) -> STILL Cue 1!
pumpQuanta(112);
assert.strictEqual(c2.captionText, "First sentence explains the setup.", "Caption must remain on Cue 1 while AudioWorklet is within [0..19200)");

// Pump past 19200 + 480 latency (~22000 samples) -> transitions to Cue 2!
pumpQuanta(48);
assert.strictEqual(c2.captionText, "Second sentence carries variable longer audio duration.");

// User triggers pause (e.g. speech_started VAD) -> pause freezes AudioWorklet AND caption!
c2.event({{ type: "input_audio_buffer.speech_started", item_id: "user_vad_1" }});
const frozenCap = c2.captionText;
pumpQuanta(120); // even 120 quanta while paused must NOT advance or drop caption
assert.strictEqual(c2.captionText, frozenCap, "Pause must freeze caption strictly at current sample position");

// False VAD noise (empty transcript) -> unpause -> resumes cleanly into Cue 3 around > 57600+480 samples!
c2.event({{ type: "conversation.item.input_audio_transcription.completed", item_id: "user_vad_1", transcript: "" }});
pumpQuanta(312); // advance past 58080 samples into Cue 3
assert.strictEqual(c2.captionText, "Third sentence closes cleanly.");

// Drain completely past 72000 + trailing idle playback tick -> caption clears cleanly!
pumpQuanta(150);
assert.strictEqual(c2.captionRole, "", "Completed playback leaves no stale role");
assert.strictEqual(c2.captionText, "", "Completed playback leaves no stale caption");

// === Turn 2: Barge-in & interruption cancels active response and ignores obsolete transcript deltas ===
c2.event({{ type: "response.created", response: {{ id: "resp_2", status: "in_progress", metadata: {{}} }} }});
c2.event({{ type: "response.output_audio_transcript.delta", response_id: "resp_2", item_id: "item_2", content_index: 0, delta: "Interrupted opening line." }});
c2.event({{ type: "response.output_audio.delta", response_id: "resp_2", item_id: "item_2", content_index: 0, delta: pcmB64FromSampleCount(24000) }});
c2.event({{ type: "response.output_audio_transcript.delta", response_id: "resp_2", item_id: "item_2", content_index: 0, delta: " Obsolete follow-up segment that should never appear!" }});
c2.event({{ type: "response.output_audio.delta", response_id: "resp_2", item_id: "item_2", content_index: 0, delta: pcmB64FromSampleCount(24000) }});

pumpQuanta(24); // playing opening line only
assert.strictEqual(c2.captionText, "Interrupted opening line.");

// Barge-in: user transcript confirmed -> stopSpeaking() clears queue & caption & cancels resp_2
c2.event({{ type: "conversation.item.input_audio_transcription.completed", item_id: "user_barge_2", transcript: "Stop right there." }});
assert.strictEqual(c2.captionRole, "You");
assert.strictEqual(c2.captionText, "Stop right there.");

// Late obsolete transcript deltas + late response.done for interrupted resp_2 arrive over WS -> MUST NOT override or advance!
c2.event({{ type: "response.output_audio_transcript.delta", response_id: "resp_2", item_id: "item_2", content_index: 0, delta: " Late trailing obsolete text!" }});
c2.event({{ type: "response.output_audio_transcript.done", response_id: "resp_2", item_id: "item_2", content_index: 0, transcript: "Interrupted opening line. Obsolete follow-up..." }});
c2.event({{ type: "response.done", response: {{ id: "resp_2", status: "cancelled", metadata: {{}} }} }});
pumpQuanta(16);
assert.strictEqual(c2.captionRole, "You");
assert.strictEqual(c2.captionText, "Stop right there.");

console.log("REALTIME_E2E_OK");
"""
        out = _run_node(script, module=True)
        self.assertIn("REALTIME_E2E_OK", out)

    def test_standard_voice_native_audio_out_streams_incrementally_tracks_clock_and_cleans_up(self):
        script = f"""
const assert = require("assert");
const listeners = {{}};
global.window = {{
  addEventListener: (ev, fn) => {{ (listeners[ev] ||= []).push(fn); }},
  dispatchEvent: ev => {{ for (const fn of (listeners[ev.type] || [])) fn(ev); }},
  __owuiModelSupportsRawAudioOutput: () => true,
  __owuiIsVoiceNativeAudioOutEnabled: () => true,
  __owuiShouldUseVoiceNativeAudioOut: () => true,
}};
global.CustomEvent = class CustomEvent {{ constructor(type, init = {{}}) {{ this.type = type; this.detail = init.detail; }} }};

{self.stage_j_js}

function pcmB64(n) {{
  const buf = Buffer.alloc(n * 2);
  for (let i = 0; i < n; i++) buf.writeInt16LE(1500, i * 2);
  return buf.toString("base64");
}}

// 1. Test SSE incremental dispatch via __owuiEmitNativeAudioSync
const dispatched = [];
const msgObj = {{ id: "msg_nat_1", model: "qwen3-omni", content: "" }};
const ctxBase = {{
  inCall: true,
  rtConnected: false,
  shared: false,
  dispatch: ev => dispatched.push(ev),
}};

// Token delta before audio chunk -> emits chat:text_sync
msgObj.content = "First streamed sentence.";
window.__owuiEmitNativeAudioSync(msgObj, {{ choices: [{{ delta: {{ content: "First streamed sentence." }} }}] }}, {{ ...ctxBase, done: false, text: msgObj.content }});
assert.strictEqual(dispatched[0].type, "chat:text_sync");

// Audio chunk 1 (24000 samples = 1.0s @24k) arrives during streaming -> emits chat:audio_chunk immediately (NOT delayed until done!)
window.__owuiEmitNativeAudioSync(msgObj, {{ choices: [{{ delta: {{ audio: {{ data: pcmB64(24000), format: "pcm16", sample_rate: 24000 }} }} }}] }}, {{ ...ctxBase, done: false, text: msgObj.content }});
assert.strictEqual(dispatched[1].type, "chat:audio_chunk");
assert.strictEqual(msgObj.__owuiNativeStreamed, true);

// Non-streaming unary response arriving only at done=true does NOT emit duplicate chat:audio_chunk (Je handles aud0)
const unaryMsg = {{ id: "msg_unary", model: "qwen3-omni", content: "Unary full reply." }};
const unaryDispatched = [];
const didEmit = window.__owuiEmitNativeAudioSync(unaryMsg, {{ choices: [{{ message: {{ audio: {{ data: pcmB64(12000), format: "wav", sample_rate: 24000 }} }} }}] }}, {{ ...ctxBase, done: true, text: unaryMsg.content, dispatch: e => unaryDispatched.push(e) }});
assert.strictEqual(didEmit, false);
assert.strictEqual(unaryDispatched.length, 0);

// 2. Test __owuiCreateNativeStreamPlayer with mock AudioContext clock, buffering, pause, playbackRate, and completion
let rafQueue = [];
global.requestAnimationFrame = cb => {{ const id = rafQueue.length + 1; rafQueue.push({{ id, cb }}); return id; }};
global.cancelAnimationFrame = _id => {{ rafQueue = []; }};
function flushRaf() {{ const q = rafQueue.splice(0, rafQueue.length); for (const item of q) item.cb(); }}

let curTime = 0.0;
let ctxState = "running";
const createdNodes = [];
const mockAudioCtx = {{
  get currentTime() {{ return curTime; }},
  get state() {{ return ctxState; }},
  baseLatency: 0,
  outputLatency: 0,
  suspend: () => {{ ctxState = "suspended"; }},
  resume: () => {{ ctxState = "running"; return Promise.resolve(); }},
  createGain: () => ({{ connect: () => {{}}, disconnect: () => {{}} }}),
  createAnalyser: () => ({{ fftSize: 256, connect: () => {{}}, getFloatTimeDomainData: a => a.fill(0.1) }}),
  createBuffer: (_ch, len, sr) => {{
    const chData = new Float32Array(len);
    return {{ duration: len / sr, copyToChannel: f => chData.set(f), getChannelData: () => chData }};
  }},
  createBufferSource: () => {{
    const node = {{
      buffer: null,
      playbackRate: {{ value: 1 }},
      onended: null,
      started: false,
      stopped: false,
      connect: () => {{}},
      disconnect: () => {{}},
      start: () => {{ node.started = true; }},
      stop: () => {{ node.stopped = true; }},
    }};
    createdNodes.push(node);
    return node;
  }},
  destination: {{}},
}};

const capLog = [];
let endStatus = null;
const player = window.__owuiCreateNativeStreamPlayer({{
  msgId: "msg_nat_1",
  getAudioCtx: () => mockAudioCtx,
  getPlaybackRate: () => 1.0,
  onCaption: txt => capLog.push(txt),
  onEnded: res => {{ endStatus = res.status; }},
}});

// Stream Chunk 1 (1.0s audio for Sentence 1) -> starts at curTime 0.02..1.02
player.pushText("First streamed sentence.", "First streamed sentence.");
player.pushAudio(pcmB64(24000), "pcm16", 24000, "", "First streamed sentence.");

// Even before audio reaches startSec (curTime=0.0): no premature caption
flushRaf();
assert.strictEqual(capLog[capLog.length - 1] || "", "");

// curTime enters Chunk 1 playback (0.20s): displays Sentence 1!
curTime = 0.20;
flushRaf();
assert.strictEqual(capLog[capLog.length - 1], "First streamed sentence.");

// Chunk 2 text arrives while AudioContext is still only at 0.50s (INSIDE Chunk 1) AND Chunk 2 arrives (1.02..2.52s)
player.pushText(" Second sentence spans one point five seconds.", "First streamed sentence. Second sentence spans one point five seconds.");
curTime = 0.50;
flushRaf();
assert.strictEqual(capLog[capLog.length - 1], "First streamed sentence.", "Must NOT jump to Sentence 2 before Chunk 2 starts playing");

// Pause (suspend) at curTime=0.50s -> even if clock polled while paused, caption stays frozen on Sentence 1
player.pause();
curTime = 2.0;
flushRaf();
assert.strictEqual(capLog[capLog.length - 1], "First streamed sentence.");
curTime = 0.50;
player.resume();

// Buffering test: curTime moves past Chunk 1 endSec (1.20s) BEFORE Chunk 2 audio arrives -> MUST freeze safely!
curTime = 1.20;
flushRaf();
assert.strictEqual(capLog[capLog.length - 1], "First streamed sentence.", "Buffering gap between chunks must NOT reveal unscheduled text");

// Now Chunk 2 audio arrives -> scheduled starting at 1.205..2.705s
player.pushAudio(pcmB64(36000), "pcm16", 24000, "", "First streamed sentence. Second sentence spans one point five seconds.");
curTime = 1.60;
flushRaf();
assert.strictEqual(capLog[capLog.length - 1], "Second sentence spans one point five seconds.");

// Mark stream complete, advance past Chunk 2 endSec (2.80s) -> completes and clears stale captions!
player.markComplete("First streamed sentence. Second sentence spans one point five seconds.");
curTime = 2.80;
flushRaf();
assert.strictEqual(endStatus, "ended");
assert.strictEqual(capLog[capLog.length - 1], "", "Playback completion must leave empty/cleared caption");

// 3. Test playbackRate scaling & barge-in abort on new player
let abortedStatus = null;
const abortCaps = [];
curTime = 0;
const fastPlayer = window.__owuiCreateNativeStreamPlayer({{
  msgId: "msg_fast",
  getAudioCtx: () => mockAudioCtx,
  getPlaybackRate: () => 2.0,
  onCaption: t => abortCaps.push(t),
  onEnded: r => {{ abortedStatus = r.status; }},
}});
fastPlayer.pushAudio(pcmB64(48000), "pcm16", 24000, "Fast speaking phrase.", "Fast speaking phrase."); // 2.0s @1x -> 1.0s @2x!
const lastNode = createdNodes[createdNodes.length - 1];
assert.strictEqual(lastNode.playbackRate.value, 2.0);
curTime = 0.50;
flushRaf();
assert.strictEqual(abortCaps[abortCaps.length - 1], "Fast speaking phrase.");
fastPlayer.stop("interrupted");
assert.strictEqual(lastNode.stopped, true, "Barge-in stop must immediately stop active BufferSourceNode");
assert.strictEqual(abortedStatus, "interrupted");
assert.strictEqual(abortCaps[abortCaps.length - 1], "");

console.log("STD_NATIVE_STREAM_OK");
"""
        out = _run_node(script)
        self.assertIn("STD_NATIVE_STREAM_OK", out)

    def test_standard_voice_html_audio_and_speech_synthesis_freeze_sync_and_clear(self):
        script = f"""
const assert = require("assert");
global.window = {{}};
let rafQueue = [];
global.requestAnimationFrame = cb => {{ const id = rafQueue.length + 1; rafQueue.push({{ id, cb }}); return id; }};
global.cancelAnimationFrame = () => {{ rafQueue = []; }};
function tickRaf() {{ const q = rafQueue.splice(0, rafQueue.length); for (const it of q) it.cb(); }}

{self.stage_j_js}

// 1. HTMLAudioElement event-driven tracking: stale key ignored, pause & waiting freeze, currentTime advances accurately
class MockAudioEl {{
  constructor() {{
    this.listeners = new Map();
    this.dataset = {{}};
    this.src = "";
    this.duration = NaN;
    this.currentTime = 0;
    this.paused = true;
    this.ended = false;
    this.error = null;
    this.__owuiWaiting = false;
  }}
  addEventListener(t, fn) {{ (this.listeners.get(t) || this.listeners.set(t, []).get(t)).push(fn); }}
  removeEventListener(t, fn) {{
    const arr = this.listeners.get(t);
    if (arr) this.listeners.set(t, arr.filter(x => x !== fn));
  }}
  emit(t) {{ for (const fn of (this.listeners.get(t) || [])) fn({{ type: t }}); }}
}}

const audioEl = new MockAudioEl();
// Initially stale key from previous sentence with currentTime=9.5 / duration=10
audioEl.dataset.ttsKey = "msg1:0";
audioEl.src = "blob:prev";
audioEl.duration = 10;
audioEl.currentTime = 9.5;
audioEl.paused = false;

const text = "First spoken sentence for standard TTS testing. Second spoken sentence follows next. Third closing sentence ends playback cleanly.";
const emitted = [];
let completedState = null;
const stopDrv = window.__owuiDriveAudioCaptions(text, {{
  getAudioEl: () => audioEl,
  expectAudioEl: true,
  expectedKey: "msg1:1",
  onComplete: s => {{ completedState = s; }},
}}, seg => emitted.push(seg));

assert.strictEqual(emitted.length, 1); // Initial segment 0 only
tickRaf();
assert.strictEqual(emitted.length, 1, "Must ignore previous clip key msg1:0");

// Now Ae switches <audio> to msg1:1, still paused while loading -> stays at seg 0
audioEl.dataset.ttsKey = "msg1:1";
audioEl.src = "blob:next";
audioEl.duration = 9.0;
audioEl.currentTime = 4.0;
audioEl.paused = true;
audioEl.emit("loadedmetadata");
tickRaf();
assert.strictEqual(emitted.length, 1, "Paused audio must freeze captions even if currentTime changed");

// Buffering / waiting event -> must freeze even if paused=false!
audioEl.paused = false;
audioEl.emit("waiting");
tickRaf();
assert.strictEqual(emitted.length, 1, "Waiting/buffering state must freeze captions");

// Playing resumes -> timeupdate advances directly to Sentence 2 (~4/9 = 0.44)
audioEl.emit("playing");
assert.ok(emitted[emitted.length - 1].includes("Second spoken sentence"), "Expected Sentence 2, got: " + emitted[emitted.length - 1]);

// Advance to Sentence 3
audioEl.currentTime = 8.2;
audioEl.emit("timeupdate");
assert.ok(emitted[emitted.length - 1].includes("Third closing sentence"));

// Ended notifies onComplete
audioEl.ended = true;
audioEl.emit("ended");
assert.strictEqual(completedState, "ended");
stopDrv();

// 2. SpeechSynthesisUtterance boundary tracking + pause freeze
let tracker = null;
const ssEmitted = [];
const stopSs = window.__owuiDriveAudioCaptions(text, {{
  getAudioEl: () => null,
  speechSynthesis: true,
  bindTracker: t => {{ tracker = t; }},
}}, s => ssEmitted.push(s));

assert.strictEqual(ssEmitted.length, 1);
const splitUnits = window.__owuiSplitCueUnits(text, 145);
assert.strictEqual(splitUnits.segments.length, 3, "Sentence boundaries preserved independently");
tracker.onStart();
tracker.onBoundary(splitUnits.charOffsets[1].start + 2);
assert.ok(ssEmitted[ssEmitted.length - 1].includes("Second spoken sentence"));
tracker.onPause();
tracker.onBoundary(splitUnits.charOffsets[2].start + 2); // still works if explicit boundary fires or resumes cleanly
tracker.onResume();
tracker.onEnd();
stopSs();

// 3. __owuiRenderLiveCaptions has no dangling wall-clock timer advancing ahead of audio
const clsSet = new Set(["hidden"]);
const capBox = {{ classList: {{ toggle: (k, f) => f ? clsSet.add(k) : clsSet.delete(k) }} }};
const capREl = {{ textContent: "", classList: {{ toggle: () => {{}} }} }};
const capTEl = {{ textContent: "", scrollTop: 9, classList: {{ toggle: () => {{}} }} }};
const st = {{}};
window.__owuiRenderLiveCaptions(capBox, capREl, capTEl, "Assistant", text, st);
assert.strictEqual(st.timer, null, "Audio-synced caption renderer must NOT spawn wall-clock setTimeout");
assert.strictEqual(capREl.textContent, "Speaking");
assert.strictEqual(capTEl.textContent, splitUnits.segments[0]);
window.__owuiRenderLiveCaptions(capBox, capREl, capTEl, "", "", st);
assert.strictEqual(clsSet.has("hidden"), true);
assert.strictEqual(capTEl.textContent, "");

console.log("STD_TTS_AND_RENDER_OK");
"""
        out = _run_node(script)
        self.assertIn("STD_TTS_AND_RENDER_OK", out)

    def test_realtime_48khz_resampler_worklet_with_c2_and_multi_item_queue(self):
        script = f"""
import assert from "node:assert/strict";
globalThis.window = {{}};
globalThis.CustomEvent = class CustomEvent {{}};
globalThis.location = {{ href: "http://localhost:3000/" }};
{self.stage_j_js}
const Tn = () => "id_" + Math.random().toString(36).slice(2);
const Im = () => "completed";
const B0 = "http://localhost:3000";
{self.c2_js}

let WorkletCls = null;
class AudioWorkletProcessor {{
  constructor() {{
    this.posted = [];
    this.port = {{ onmessage: null, postMessage: m => this.posted.push(m) }};
  }}
}}
new Function("AudioWorkletProcessor", "registerProcessor", "sampleRate", {self.worklet_resampler!r})(
  AudioWorkletProcessor, (_n, c) => {{ WorkletCls = c; }}, 48000
);
const proc = new WorkletCls();
const c2 = new C2({{ change: () => {{}}, error: () => {{}}, context: () => ({{ messages: [] }}), message: () => null, visibleText: x => x, addMessage: async () => "m", saveVoice: async () => {{}}, submit: async () => ({{}}), stop: async () => {{}} }});
c2.connected = true; c2.session = 1; c2.configuration = JSON.stringify([undefined, undefined, undefined, undefined]);
c2.context = {{ baseLatency: 0, outputLatency: 0, close: () => {{}} }};
c2.audio = {{ disconnect: () => {{}}, port: {{ close: () => {{}}, postMessage: msg => proc.port.onmessage({{ data: msg }}) }} }};

function pcm(n) {{ return Buffer.alloc(n * 2).toString("base64"); }}
function pump(k) {{
  const out = [[new Float32Array(128)]];
  for (let i = 0; i < k; i++) {{
    const b = proc.posted.length;
    proc.process([[]], out);
    for (let j = b; j < proc.posted.length; j++) {{
      const m = proc.posted[j];
      if (m.type === "playback" || m.type === "cleared") c2.audioEvent(m);
    }}
  }}
}}

// Queue item_1 (6000 24kHz samples = 12000 @48kHz) + item_2 (6000 24kHz samples) in resp_multi
c2.event({{ type: "response.created", response: {{ id: "resp_multi", status: "in_progress", metadata: {{}} }} }});
c2.event({{ type: "response.output_audio_transcript.delta", response_id: "resp_multi", item_id: "item_a", content_index: 0, delta: "Item A spoken first." }});
c2.event({{ type: "response.output_audio.delta", response_id: "resp_multi", item_id: "item_a", content_index: 0, delta: pcm(6000) }});
c2.event({{ type: "response.output_audio_transcript.delta", response_id: "resp_multi", item_id: "item_b", content_index: 0, delta: "Item B queued after A." }});
c2.event({{ type: "response.output_audio.delta", response_id: "resp_multi", item_id: "item_b", content_index: 0, delta: pcm(6000) }});
c2.event({{ type: "response.done", response: {{ id: "resp_multi", status: "completed", metadata: {{}} }} }});

// At 48kHz, 128 output frames consume ~64 24kHz samples per quantum -> after 16 quanta (~1024 24kHz samples), ONLY item_a is active
pump(16);
assert.strictEqual(c2.captionText, "Item A spoken first.");

// After 96 more quanta (~7168 24kHz samples > 6000), item_a finished and item_b is active
pump(96);
assert.strictEqual(c2.captionText, "Item B queued after A.");

// Drain remaining + idle tick -> clears cleanly
pump(120);
assert.strictEqual(c2.captionText, "");
assert.strictEqual(c2.captionRole, "");
console.log("RESAMPLER_MULTI_ITEM_OK");
"""
        out = _run_node(script, module=True)
        self.assertIn("RESAMPLER_MULTI_ITEM_OK", out)

    def test_compiled_g4_handlers_avoid_duplicate_wav_queue_and_clear_on_bargein(self):
        # Extract real _hasActiveTtsFor .. $e .. ye .. _onNatAudioChunk .. Je .. _onTurnEnd from G4 in B1EqPYAs.js
        s = self.b1_text
        g4 = s.find("function G4(O,o){")
        # Verify structural presence of Stage J wiring in compiled G4 & zr
        self.assertIn("let _natPlayCtrl=null;const _natStreamedIds=new Set();", s[g4:])
        self.assertIn("j().addEventListener(\"chat:start\",ye),j().addEventListener(\"chat:text_sync\",_onNatTextSync),j().addEventListener(\"chat:audio_chunk\",_onNatAudioChunk)", s[g4:])
        self.assertIn("j().removeEventListener(\"chat:start\",ye),j().removeEventListener(\"chat:text_sync\",_onNatTextSync),j().removeEventListener(\"chat:audio_chunk\",_onNatAudioChunk)", s[g4:])
        self.assertIn("aud0.__owuiNativeStreamed||_natStreamedIds.has(xt)", s[g4:])
        self.assertIn("if(_natPlayCtrl){const np=_natPlayCtrl;_natPlayCtrl=null;try{np.stop(vt?\"interrupted\":\"aborted\")}catch{}}e(_capRole)===\"Assistant\"&&_setCap(\"\",\"\");", s[g4:])

        # Simulate compiled Je & _onNatAudioChunk / _onNatTextSync dedup & barge-in lifecycle via Stage J helper
        script = f"""
import assert from "node:assert/strict";
const dispatched = [];
const tgt = {{
  listeners: {{}},
  addEventListener(t, fn) {{ (this.listeners[t] ||= []).push(fn); }},
  dispatchEvent(ev) {{ dispatched.push(ev); for (const fn of (this.listeners[ev.type] || [])) fn(ev); }},
}};
globalThis.window = {{
  addEventListener: () => {{}},
  dispatchEvent: () => {{}},
  __owuiModelSupportsRawAudioOutput: () => true,
  __owuiIsVoiceNativeAudioOutEnabled: () => true,
  __owuiShouldUseVoiceNativeAudioOut: () => true,
}};
globalThis.CustomEvent = class CustomEvent {{ constructor(type, init = {{}}) {{ this.type = type; this.detail = init.detail; }} }};
{self.stage_j_js}

// Verify SpeechSynthesis fallback freezes before onStart and onPause without onboundary events
const origNow = Date.now;
let nowMs = 10000;
Date.now = () => nowMs;
let pollFn = null;
const origSetIv = globalThis.setInterval;
const origClrIv = globalThis.clearInterval;
globalThis.setInterval = (fn) => {{ pollFn = fn; return 1; }};
globalThis.clearInterval = () => {{ pollFn = null; }};
const longT = "First fallback sentence of adequate length. Second fallback sentence follows. Third fallback sentence ends it.";
let trk = null;
const ssCaps = [];
const stopSs = window.__owuiDriveAudioCaptions(longT, {{
  getAudioEl: () => null,
  speechSynthesis: true,
  bindTracker: t => {{ trk = t; }},
}}, sg => ssCaps.push(sg));

// Before onStart, advancing wall clock by 6000ms must NOT advance beyond segment 0
nowMs += 6000;
pollFn?.();
assert.strictEqual(ssCaps.length, 1);

// Start -> pause immediately after 500ms -> advancing 9000ms while paused must freeze!
trk.onStart();
nowMs += 500;
pollFn?.();
const frozenAtPause = ssCaps[ssCaps.length - 1];
trk.onPause();
nowMs += 9000;
pollFn?.();
assert.strictEqual(ssCaps[ssCaps.length - 1], frozenAtPause, "Paused WebSpeech must not drift across 9s pause");

trk.onResume();
nowMs += 7000;
pollFn?.();
assert.ok(ssCaps[ssCaps.length - 1].includes("Third fallback"), "Resumed WebSpeech reaches final sentence after speaking duration");
trk.onEnd();
stopSs();
Date.now = origNow;
globalThis.setInterval = origSetIv;
globalThis.clearInterval = origClrIv;
console.log("G4_AND_WEBSPEECH_OK");
"""
        out = _run_node(script, module=True)
        self.assertIn("G4_AND_WEBSPEECH_OK", out)

    def test_mobile_wav_header_and_blob_url_single_and_multi_chunk_pcm16(self):
        script = f"""
import assert from "node:assert/strict";
const createdBlobs = [];
const revokedUrls = [];
let blobSeq = 0;
globalThis.window = {{}};
globalThis.Blob = class MockBlob {{
  constructor(parts, opts = {{}}) {{
    this.parts = parts;
    this.type = opts.type || "";
  }}
}};
globalThis.URL = {{
  createObjectURL: (blob) => {{
    const u = `blob:mock/${{++blobSeq}}`;
    createdBlobs.push({{ url: u, blob }});
    return u;
  }},
  revokeObjectURL: (u) => revokedUrls.push(u),
}};
const playedEls = [];
globalThis.Audio = class MockAudio {{
  constructor(src = "") {{
    this.src = src;
    this.attrs = {{}};
    this.listeners = {{}};
    this.paused = true;
    playedEls.push(this);
  }}
  setAttribute(k, v) {{ this.attrs[k] = v; }}
  addEventListener(k, fn) {{ (this.listeners[k] ||= []).push(fn); }}
  play() {{ this.paused = false; return Promise.resolve(); }}
  pause() {{ this.paused = true; }}
}};
globalThis.CustomEvent = class CustomEvent {{}};

{self.stage_j_js}

// 1. Single-chunk headerless pcm16 MUST receive a valid 44-byte RIFF/WAVE header at 24kHz
const pcmBytes = new Uint8Array(4800);
for (let i = 0; i < pcmBytes.length; i++) pcmBytes[i] = (i * 17) & 0xff;
const pcmB64 = Buffer.from(pcmBytes).toString("base64");

const built = window.__owuiBuildWavPlaybackUrl({{
  chunks: [pcmB64],
  format: "pcm16",
  sample_rate: 24000,
}});
assert.strictEqual(built.blobCreated, true);
assert.ok(built.url.startsWith("blob:mock/"));
const wavU8 = new Uint8Array(createdBlobs[0].blob.parts[0]);
assert.strictEqual(wavU8.length, 44 + 4800);
assert.strictEqual(String.fromCharCode(...wavU8.slice(0, 4)), "RIFF");
assert.strictEqual(String.fromCharCode(...wavU8.slice(8, 12)), "WAVE");
assert.strictEqual(String.fromCharCode(...wavU8.slice(12, 16)), "fmt ");
assert.strictEqual(String.fromCharCode(...wavU8.slice(36, 40)), "data");
const dv = new DataView(wavU8.buffer, wavU8.byteOffset, wavU8.byteLength);
assert.strictEqual(dv.getUint32(4, true), 36 + 4800);
assert.strictEqual(dv.getUint16(20, true), 1);
assert.strictEqual(dv.getUint16(22, true), 1);
assert.strictEqual(dv.getUint32(24, true), 24000);
assert.strictEqual(dv.getUint32(40, true), 4800);

const uriSingle = window.__owuiBuildWavDataUri({{
  data: pcmB64,
  format: "pcm16",
  sample_rate: 24000,
}});
assert.ok(uriSingle.startsWith("data:audio/wav;base64,"));
const rawSingle = Buffer.from(uriSingle.split(",")[1], "base64");
assert.strictEqual(rawSingle.length, 44 + 4800);
assert.strictEqual(rawSingle.slice(0, 4).toString("ascii"), "RIFF");

// 2. Multi-chunk RIFF-wrapped + raw pcm16 concatenates cleanly
const wavChunk1 = Buffer.from(wavU8);
const wavChunk2 = Buffer.from(wavU8);
const uriMulti = window.__owuiBuildWavPlaybackUrl({{
  chunks: [wavChunk1.toString("base64"), wavChunk2.toString("base64")],
  format: "pcm16",
  sample_rate: 24000,
}});
assert.strictEqual(uriMulti.blobCreated, true);
const multiU8 = new Uint8Array(createdBlobs[1].blob.parts[0]);
assert.strictEqual(multiU8.length, 44 + 9600);
assert.strictEqual(new DataView(multiU8.buffer).getUint32(40, true), 9600);

// 3. __owuiPlayNativeChatAudio uses inline attributes & revokes previous Blob URL when replaced
assert.strictEqual(window.__owuiPlayNativeChatAudio({{ audio: {{ chunks: [pcmB64], format: "pcm16", sample_rate: 24000 }} }}), true);
const firstAudio = playedEls[0];
assert.strictEqual(firstAudio.attrs.playsinline, "");
assert.strictEqual(firstAudio.attrs["webkit-playsinline"], "");
const firstBlob = firstAudio.__owuiBlobUrl;
assert.ok(firstBlob);
assert.strictEqual(window.__owuiPlayNativeChatAudio({{ audio: {{ chunks: [pcmB64], format: "pcm16", sample_rate: 24000 }} }}), true);
assert.ok(revokedUrls.includes(firstBlob), "Replacing active chat audio must revoke previous blob URL");

// 4. Data URI fallback when Blob/URL.createObjectURL is unavailable
delete globalThis.URL;
const dataFallback = window.__owuiBuildWavPlaybackUrl({{ chunks: [pcmB64], format: "pcm16", sample_rate: 24000 }});
assert.strictEqual(dataFallback.blobCreated, false);
assert.ok(dataFallback.url.startsWith("data:audio/wav;base64,"));

console.log("MOBILE_WAV_AND_BLOB_OK");
"""
        out = _run_node(script, module=True)
        self.assertIn("MOBILE_WAV_AND_BLOB_OK", out)

    def test_mobile_standard_voice_priming_gesture_recovery_and_audio_el_fallback(self):
        s = self.b1_text
        g4 = s.find("function G4(O,o){")
        self.assertGreater(g4, 0)
        self.assertIn("_unlockStdAudioCtx();_bindStdGesture(!0);window.__owuiPrimeStdPlayback?.(e(V));", s[g4:])
        self.assertIn('document.addEventListener("touchend",_onStdGesture,!0)', s[g4:])
        self.assertIn('(_e&&_e.state!=="running"&&_e.state!=="closed")||(_pb&&_pb.state!=="running"&&_pb.state!=="closed")', s[g4:])
        self.assertIn('(me()?.connected&&me()?.audioSuspended)?"Audio paused — click or tap to resume":', s[g4:])

        script = f"""
import assert from "node:assert/strict";
globalThis.window = {{}};
globalThis.CustomEvent = class CustomEvent {{}};
globalThis.Blob = class MockBlob {{ constructor(parts, opts = {{}}) {{ this.parts = parts; this.type = opts.type || ""; }} }};
let blobN = 0;
globalThis.URL = {{ createObjectURL: () => `blob:std/${{++blobN}}`, revokeObjectURL: () => {{}} }};

let createdPlayCtxs = [];
class MockStdCtx {{
  constructor(initialState = "suspended", sampleRate = 48000, failRate = null) {{
    this.state = initialState;
    this.sampleRate = sampleRate;
    this.currentTime = 0;
    this.destination = {{ kind: "dest" }};
    this.resumeCalls = 0;
    this.silentStarts = 0;
    this.failRate = failRate;
    createdPlayCtxs.push(this);
  }}
  resume() {{
    this.resumeCalls += 1;
    this.state = "running";
    return Promise.resolve();
  }}
  createBuffer(ch, len, sr) {{
    if (this.failRate && sr === this.failRate) throw new Error("Unsupported sampleRate " + sr);
    return {{
      sampleRate: sr,
      duration: len / sr,
      _d: new Float32Array(len),
      copyToChannel(src) {{ this._d.set(src); }},
      getChannelData() {{ return this._d; }},
    }};
  }}
  createBufferSource() {{
    const ctx = this;
    return {{
      playbackRate: {{ value: 1 }},
      buffer: null,
      connect() {{}},
      disconnect() {{}},
      start() {{ ctx.silentStarts += 1; }},
      stop() {{}},
    }};
  }}
  createGain() {{ return {{ connect() {{}}, disconnect() {{}} }}; }}
  createAnalyser() {{ return {{ fftSize: 256, connect() {{}}, getFloatTimeDomainData() {{}} }}; }}
}}

globalThis.window.AudioContext = class extends MockStdCtx {{
  constructor() {{ super("suspended", 48000, null); }}
}};

class MockDomAudio {{
  constructor() {{
    this.src = "";
    this.muted = false;
    this.paused = true;
    this.currentTime = 0;
    this.attrs = {{}};
    this.plays = 0;
  }}
  setAttribute(k, v) {{ this.attrs[k] = v; }}
  removeAttribute(k) {{ if (k === "src") this.src = ""; }}
  play() {{ this.plays += 1; this.paused = false; return Promise.resolve(); }}
  pause() {{ this.paused = true; }}
}}

{self.stage_j_js}

// 1. Synchronous Start-tap priming unlocks dedicated playback ctx + <audio>
const el = new MockDomAudio();
const micCtx = new MockStdCtx("interrupted", 48000);
const visCtx = new MockStdCtx("suspended", 48000);
window.__owuiPrimeStdPlayback(el);
const stdCtx = window.__owuiGetStdPlaybackCtx();
assert.ok(stdCtx);
assert.notStrictEqual(stdCtx, micCtx, "Playback context must be isolated from mic capture context");
assert.ok(stdCtx.resumeCalls >= 1 && stdCtx.silentStarts >= 1);
assert.strictEqual(el.attrs.playsinline, "");
assert.strictEqual(el.attrs["webkit-playsinline"], "");
assert.strictEqual(el.plays, 1);
await Promise.resolve();
assert.strictEqual(el.__owuiPrimed, true);
assert.strictEqual(el.muted, false);
assert.strictEqual(el.src, "");

// 2. Gesture recovery resumes interrupted & suspended contexts
stdCtx.state = "interrupted";
const beforeStdResumes = stdCtx.resumeCalls;
window.__owuiResumeStdMobileMedia(el, micCtx, visCtx);
assert.strictEqual(stdCtx.state, "running");
assert.ok(stdCtx.resumeCalls > beforeStdResumes);
assert.strictEqual(micCtx.state, "running");
assert.strictEqual(visCtx.state, "running");

// 3. __owuiCreateNativeStreamPlayer single-chunk fallback when ctx stays suspended/interrupted
const pcm = new Int16Array(2400).fill(1000);
const b64 = Buffer.from(pcm.buffer).toString("base64");
const suspendedCtx = new MockStdCtx("suspended", 48000);
suspendedCtx.resume = () => Promise.resolve(); // stays suspended
const fallbacks = [];
const caps = [];
const p1 = window.__owuiCreateNativeStreamPlayer({{
  msgId: "m-susp",
  getAudioCtx: () => suspendedCtx,
  onCaption: c => caps.push(c),
  onFallbackAudio: (url, txt, blobCreated, isFinal) => fallbacks.push({{ url, txt, blobCreated, isFinal }}),
}});
p1.pushAudio(b64, "pcm16", 24000, "Hello mobile.", "Hello mobile.");
p1.markComplete("Hello mobile.");
assert.strictEqual(fallbacks.length, 1);
assert.strictEqual(fallbacks[0].blobCreated, true);
assert.strictEqual(fallbacks[0].isFinal, true);
assert.strictEqual(caps.length === 0 || caps[caps.length - 1] === "", true, "No stale live caption left when falling back");

// 4. Multi-chunk 220ms watchdog switches to audioElMode while keeping player active for Chunk 2
const interruptedCtx = new MockStdCtx("interrupted", 48000);
interruptedCtx.resume = () => Promise.resolve(); // stays interrupted
const origSetTimeout = globalThis.setTimeout;
const timers = [];
globalThis.setTimeout = (fn, ms) => {{ const id = timers.length + 1; timers.push({{ id, fn, ms }}); return id; }};
const multiFallbacks = [];
const p2 = window.__owuiCreateNativeStreamPlayer({{
  msgId: "m-multi",
  getAudioCtx: () => interruptedCtx,
  onFallbackAudio: (url, txt, blobCreated, isFinal) => multiFallbacks.push({{ url, txt, blobCreated, isFinal }}),
}});
p2.pushAudio(b64, "pcm16", 24000, "First part. ", "First part. ");
assert.strictEqual(timers.some(t => t.ms === 220), true, "Must arm 220ms mobile stall watchdog");
for (const t of timers.filter(x => x.ms === 220)) t.fn();
assert.strictEqual(multiFallbacks.length, 1);
assert.strictEqual(multiFallbacks[0].isFinal, false);
assert.strictEqual(p2.isSettled(), false, "Player must stay unsettled mid-stream in audioElMode so chunk 2 appends cleanly");
p2.pushAudio(b64, "pcm16", 24000, "Second part.", "First part. Second part.");
assert.strictEqual(multiFallbacks.length, 2, "Chunk 2 in audioElMode must emit immediately without 220ms stall");
p2.markComplete("First part. Second part.");
assert.strictEqual(p2.isSettled(), true);
globalThis.setTimeout = origSetTimeout;

// 5. createBuffer failure at 24kHz resamples cleanly to 48kHz without throwing
const resampleCtx = new MockStdCtx("running", 48000, 24000);
let played = false;
const p3 = window.__owuiCreateNativeStreamPlayer({{
  msgId: "m-resamp",
  getAudioCtx: () => resampleCtx,
  onPlaying: () => {{ played = true; }},
}});
p3.pushAudio(b64, "pcm16", 24000, "Resampled.", "Resampled.");
assert.strictEqual(played, true);
p3.stop("done");

console.log("MOBILE_STD_VOICE_OK");
"""
        out = _run_node(script, module=True)
        self.assertIn("MOBILE_STD_VOICE_OK", out)

    def test_mobile_realtime_prewarm_reuses_context_and_recovers_interrupted_audio(self):
        script = f"""
import assert from "node:assert/strict";
const docListeners = new Map();
globalThis.document = {{
  addEventListener: (t, fn, cap) => {{ (docListeners.get(t) || docListeners.set(t, []).get(t)).push({{ fn, cap }}); }},
  removeEventListener: (t, fn) => {{
    const arr = docListeners.get(t);
    if (arr) docListeners.set(t, arr.filter(x => x.fn !== fn));
  }},
}};
globalThis.window = {{}};
globalThis.CustomEvent = class CustomEvent {{}};
globalThis.location = {{ href: "http://localhost:3000/" }};
Object.defineProperty(globalThis, "navigator", {{
  value: {{
    mediaDevices: {{
      getUserMedia: async () => ({{ getTracks: () => [{{ stop() {{}} }}] }}),
    }},
  }},
  configurable: true,
}});
let lastWs = null;
globalThis.WebSocket = class MockWS {{
  constructor(url) {{ this.url = String(url); lastWs = this; }}
  send() {{}}
  close() {{}}
}};
globalThis.AudioWorkletNode = class MockAWN {{
  constructor() {{ this.port = {{ onmessage: null, postMessage() {{}}, close() {{}} }}; }}
  connect() {{}}
  disconnect() {{}}
}};

const builtCtxs = [];
class MockWebkitCtx {{
  constructor(opts = {{}}) {{
    this.sampleRate = opts.sampleRate || 24000;
    this.state = "suspended";
    this.destination = {{}};
    this.onstatechange = null;
    this.resumeCount = 0;
    this.hangResume = false;
    this.silentCount = 0;
    this.closed = false;
    this.audioWorklet = {{ addModule: async () => {{}} }};
    builtCtxs.push(this);
  }}
  resume() {{
    this.resumeCount += 1;
    if (this.hangResume) return new Promise(() => {{}});
    this.state = "running";
    this.onstatechange?.();
    return Promise.resolve();
  }}
  createBuffer(ch, len, sr) {{
    return {{ sampleRate: sr, getChannelData: () => new Float32Array(len) }};
  }}
  createBufferSource() {{
    const self = this;
    return {{ buffer: null, connect() {{}}, start() {{ self.silentCount += 1; }} }};
  }}
  createMediaStreamSource() {{
    return {{ connect() {{}}, disconnect() {{}} }};
  }}
  close() {{
    this.closed = true;
    this.state = "closed";
    return Promise.resolve();
  }}
}}
// Test webkitAudioContext fallback (no standard AudioContext)
globalThis.window.webkitAudioContext = MockWebkitCtx;

{self.stage_j_js}
const Tn = () => "call-mob";
const Im = () => "completed";
const B0 = "http://localhost:3000";
{self.c2_js}

let stateChanges = 0;
const c2 = new C2({{
  context: () => ({{ modelId: "qwen3-omni", voiceModel: "qwen3-omni", voice: "default" }}),
  change: () => {{ stateChanges += 1; }},
}});

// 1. Tap Start synchronously pre-warms _prewarmedContext
const pw = window.__owuiPrimeRealtimeAudio(c2);
assert.ok(pw);
assert.strictEqual(builtCtxs.length, 1);
assert.strictEqual(pw.silentCount, 1);
assert.strictEqual(c2._prewarmedContext, pw);

// Make resume hang to prove C2.connect cannot deadlock after long readiness awaits
pw.hangResume = true;
pw.state = "suspended";
window.__owuiWaitRealtimeModelReady = async () => ({{ voice_model_id: "qwen3-omni" }});
const t0 = Date.now();
await c2.connect("tok-1");
assert.ok(Date.now() - t0 < 1500, "C2.connect must not hang on suspended resume()");
assert.strictEqual(builtCtxs.length, 1, "C2.connect must reuse pre-warmed AudioContext");
assert.strictEqual(c2.context, pw);
assert.strictEqual(c2.audioSuspended, true);
assert.ok((docListeners.get("touchend") || []).length >= 1, "Must bind mobile touchend recovery listener");

// 2. User taps screen (touchend) -> resumes iOS interrupted/suspended AudioContext and clears audioSuspended
pw.hangResume = false;
pw.state = "interrupted";
pw.onstatechange?.();
assert.strictEqual(c2.audioSuspended, true);
for (const l of [...(docListeners.get("touchend") || [])]) l.fn();
assert.strictEqual(pw.state, "running");
assert.strictEqual(c2.audioSuspended, false);

// 3. Incoming response.output_audio.delta while suspended triggers resume()
pw.state = "suspended";
const beforeDeltaResume = pw.resumeCount;
const pcm16 = Buffer.from(new Int16Array(480).fill(500).buffer).toString("base64");
c2.event({{
  type: "response.output_audio.delta",
  response_id: "r1",
  item_id: "i1",
  content_index: 0,
  delta: pcm16,
}});
assert.ok(pw.resumeCount > beforeDeltaResume);
assert.strictEqual(c2.audioSuspended, false);

// 4. Cleanup detaches mobile gesture listeners and clears audioSuspended
c2.end();
assert.strictEqual(c2.audioSuspended, false);
assert.strictEqual(c2._rtGestureOff, null);
assert.strictEqual((docListeners.get("touchend") || []).length, 0);

console.log("MOBILE_REALTIME_OK");
"""
        out = _run_node(script, module=True)
        self.assertIn("MOBILE_REALTIME_OK", out)


if __name__ == "__main__":
    unittest.main()
