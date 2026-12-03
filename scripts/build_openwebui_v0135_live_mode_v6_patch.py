#!/usr/bin/env python3
"""
Deterministic, idempotent builder for Open WebUI v0.13.5 Live Mode v6 patch.

Layered cleanly on top of /*OWUI_VOICE_V5*/:
1. Adds Gateway-authoritative Live Mode catalog, readiness, load-prepare, and
   bounded readiness-polling helpers (`window.__owuiGetRealtimeModels`,
   `window.__owuiCheckRealtimeReadiness`, `window.__owuiPrepareRealtimeModel`,
   `window.__owuiWaitRealtimeModelReady`, `window.__owuiFillRealtimeModelSelect`,
   `window.__owuiLiveStateMeta`) in B1EqPYAs.js.
2. Adds a Live Mode preset `<select data-testid="call-realtime-model">` in t3's
   CallOverlay controls showing only compatible presets and accurately disabling
   disabled / pending_approval / hardware_constrained / draining / unavailable entries.
3. Enforces readiness BEFORE starting the realtime WebSocket session, exposes
   truthful 10-state UX (`checking_availability`, `loading_model`, `model_ready`,
   `starting_session`, `connected`, `reconnecting`, `session_interrupted`,
   `model_unavailable`, `load_failed`, `session_failed`), prevents duplicate clicks/loads,
   supports clean reconnect recovery after unexpected mid-call disconnects, and cleans
   up all timers/audio/WS resources on exit.
"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

DEFAULT_PATH = (
    Path(__file__).resolve().parent.parent / "patches" / "v0.13.5" / "B1EqPYAs.js"
)
REQUIRED_MARKER = "/*OWUI_VOICE_V5*/"
PATCH_MARKER = "/*OWUI_LIVE_MODE_V6*/"

LIVE_MODE_HELPER_JS = (
    '/*OWUI_LIVE_MODE_V6*/(()=>{if(typeof window==="undefined"||window.__owuiLiveModeInit)return;'
    'window.__owuiLiveModeInit=!0;window.__owuiRtCatalogCache=null;window.__owuiRtCatalogPromise=null;'
    'window.__owuiLiveStateLabels={checking_availability:"Checking availability...",loading_model:"Loading model...",'
    'model_ready:"Model ready",starting_session:"Starting session...",connected:"Connected",'
    'reconnecting:"Reconnecting...",session_interrupted:"Session interrupted",'
    'model_unavailable:"Model unavailable",load_failed:"Load failed",session_failed:"Session failed"};'
    'window.__owuiLiveStateMeta=(st,detail)=>({state:String(st||""),label:window.__owuiLiveStateLabels[st]||"",detail:String(detail||"")});'
    'const _authHdrs=(jsonBody=!1)=>{const h={Accept:"application/json"};'
    'if(jsonBody)h["Content-Type"]="application/json";'
    'if(typeof localStorage<"u"&&localStorage.token)h.Authorization=`Bearer ${localStorage.token}`;return h};'
    'window.__owuiGetRealtimeModels=async(force=!1)=>{'
    'if(!force&&window.__owuiRtCatalogCache)return window.__owuiRtCatalogCache;'
    'if(!force&&window.__owuiRtCatalogPromise)return window.__owuiRtCatalogPromise;'
    'const p=fetch("/api/v1/audio/realtime/models",{method:"GET",headers:_authHdrs()})'
    '.then(async r=>{if(!r.ok)throw new Error(`HTTP ${r.status}`);return await r.json()})'
    '.then(d=>{if(d&&typeof d==="object"){window.__owuiRtCatalogCache=d;return d}'
    'return{models:[],default_model:null,configured_model:null,source:"gateway_unreachable",gateway_error:"Invalid response"}})'
    '.catch(err=>{window.__owuiRtCatalogPromise=null;return{models:[],default_model:null,configured_model:null,source:"gateway_unreachable",gateway_error:String(err?.message||err||"Gateway unreachable")}});'
    'window.__owuiRtCatalogPromise=p;return p};'
    'window.__owuiCheckRealtimeReadiness=async(selector)=>{'
    'const qs=selector?`?model=${encodeURIComponent(String(selector).trim())}`:"";'
    'const r=await fetch(`/api/v1/audio/realtime/readiness${qs}`,{method:"GET",headers:_authHdrs()});'
    'const d=await r.json().catch(()=>null);'
    'if(!r.ok)throw Object.assign(new Error(d?.detail?.message||d?.detail||`HTTP ${r.status}`),{liveCode:d?.detail?.code||"model_unavailable"});'
    'return d};'
    'window.__owuiPrepareRealtimeModel=async(selector)=>{'
    'const r=await fetch("/api/v1/audio/realtime/prepare",{method:"POST",headers:_authHdrs(!0),body:JSON.stringify({model:selector?String(selector).trim():null,wait:!1})});'
    'const d=await r.json().catch(()=>null);'
    'if(!r.ok){const det=d?.detail;const code=(typeof det==="object"&&det?.code)?det.code:"load_failed";'
    'const msg=(typeof det==="object"&&det?.message)?det.message:(typeof det==="string"?det:`HTTP ${r.status}`);'
    'throw Object.assign(new Error(msg),{liveCode:code,modelInfo:typeof det==="object"?det?.model:null})}return d};'
    'window.__owuiWaitRealtimeModelReady=async(selector,onState,shouldAbort,opts)=>{'
    'const pollMs=Math.max(50,Number(opts?.pollMs??600)),timeoutMs=Math.max(1e3,Number(opts?.timeoutMs??45e3));'
    'const emit=(st,info)=>{typeof onState==="function"&&onState(st,info||{})};'
    'const aborted=()=>typeof shouldAbort==="function"&&Boolean(shouldAbort());'
    'const failErr=(code,msg,info)=>{const err=Object.assign(new Error(msg),{liveCode:code,modelInfo:info||null});emit(code,{...(info||{}),message:msg});throw err};'
    'emit("checking_availability",{voice_model_id:selector||""});'
    'let st;try{st=await window.__owuiCheckRealtimeReadiness(selector)}catch(e0){failErr(e0?.liveCode||"model_unavailable",e0?.message||"Unable to verify model availability.")}'
    'if(aborted())return null;'
    'if(!st||!st.found||st.realtime_compatible===!1||!st.available){'
    'failErr("model_unavailable",st?.availability_reason||"Selected realtime model is unavailable.",st)}'
    'if(st.ready===!0){emit("model_ready",st);return st}'
    'const vmId=st.voice_model_id||st.id||selector;'
    'emit("loading_model",st);'
    'let prep;try{prep=await window.__owuiPrepareRealtimeModel(vmId)}catch(e1){failErr(e1?.liveCode||"load_failed",e1?.message||"Model failed to start loading.",e1?.modelInfo||st)}'
    'if(aborted())return null;'
    'if(prep?.ready===!0&&prep?.model?.ready===!0){emit("model_ready",prep.model);return prep.model}'
    'const deadline=Date.now()+timeoutMs;let latest=prep?.model||st;'
    'for(;Date.now()<deadline;){'
    'await new Promise(res=>setTimeout(res,Math.min(pollMs,Math.max(20,deadline-Date.now()))));'
    'if(aborted())return null;'
    'try{latest=await window.__owuiCheckRealtimeReadiness(vmId)}catch(e2){failErr(e2?.liveCode||"load_failed",e2?.message||"Readiness check failed while loading model.",latest)}'
    'if(aborted())return null;'
    'if(latest?.ready===!0){emit("model_ready",latest);return latest}'
    'const lc=String(latest?.runtime?.lifecycle_state||"").toLowerCase(),hs=String(latest?.runtime?.health_status||"").toLowerCase();'
    'if(lc==="failed"||hs==="failed"){failErr("load_failed",latest?.runtime?.health_reason||latest?.runtime?.last_error_code||`Model "${vmId}" failed to load.`,latest)}'
    'if(!latest?.available||latest?.realtime_compatible===!1){failErr("model_unavailable",latest?.availability_reason||`Model "${vmId}" became unavailable.`,latest)}'
    'emit("loading_model",latest)}'
    'failErr("load_failed",`Timed out waiting for realtime model "${vmId}" to become ready.`,latest)};'
    'window.__owuiFillRealtimeModelSelect=(el,catalog,curVal)=>{if(!el)return null;'
    'const list=Array.isArray(catalog?.models)?catalog.models.filter(m=>m&&m.realtime_compatible!==!1):[];'
    'const cleanCur=String(curVal||"").trim(),seen=new Set;el.replaceChildren();'
    'let matchedId="";'
    'for(const m of list){const id0=String(m.voice_model_id||m.id||"").trim();if(!id0||seen.has(id0))continue;seen.add(id0);'
    'const op=document.createElement("option");op.value=id0;'
    'const baseName=String(m.display_name||id0),st0=String(m.availability_status||"");'
    'if(!m.available){op.disabled=!0;op.textContent=`${baseName} (${(st0||"unavailable").replaceAll("_"," ")})`;m.availability_reason&&(op.title=m.availability_reason)}'
    'else if(m.ready){op.textContent=`${baseName} (Ready)`}else{op.textContent=baseName}'
    'if(cleanCur&&(cleanCur===id0||(Array.isArray(m.aliases)&&m.aliases.includes(cleanCur))))matchedId=id0;'
    'el.appendChild(op)}'
    'if(!seen.size){const op=document.createElement("option");op.value="";op.disabled=!0;'
    'op.textContent=catalog?.source==="gateway_unreachable"?"Gateway unavailable":"No compatible realtime models";el.appendChild(op);return""}'
    'const defId=String(catalog?.default_model||"").trim();'
    'const target=(matchedId&&seen.has(matchedId))?matchedId:(defId&&seen.has(defId)?defId:"");'
    'if(target)el.value=target;else{const firstOk=list.find(m=>m.available);el.value=firstOk?(firstOk.voice_model_id||firstOk.id):el.options[0].value}'
    'return el.value}})();'
)


def _replace_once(content: str, target: str, replacement: str, label: str) -> str:
    cnt = content.count(target)
    if cnt != 1:
        raise RuntimeError(f"Expected 1 match for {label!r}, found {cnt}")
    return content.replace(target, replacement, 1)


def apply_live_mode_v6_patch(content: str) -> str:
    if PATCH_MARKER in content:
        return content
    if REQUIRED_MARKER not in content:
        raise RuntimeError(f"Missing required {REQUIRED_MARKER!r} base patch in target file")

    # 1. Inject LIVE_MODE_HELPER_JS right before `function G4(O,o){`
    g4_anchor = "function G4(O,o){"
    content = _replace_once(
        content,
        g4_anchor,
        f"{LIVE_MODE_HELPER_JS}{g4_anchor}",
        "LIVE_MODE_HELPER_JS before G4",
    )

    # 2. Add hidden-by-default Realtime Model selector pill inside _sttWrap (shown only in t3 CallOverlay)
    old_stt_wrap = (
        '/*OWUI_VOICE_V4*/_sttWrap=v(\'<div class="z-10 flex flex-col items-center gap-2 w-full px-2">'
        '<div data-testid="call-live-captions" aria-live="polite" class="hidden max-w-md w-full px-3.5 py-2 rounded-2xl bg-base-950/75 dark:bg-base-900/90 text-white backdrop-blur-md border border-white/10 shadow-sm text-center text-sm leading-snug">'
        '<div data-testid="call-caption-role" class="text-[10px] uppercase tracking-wider font-semibold opacity-75 mb-0.5"></div>'
        '<div data-testid="call-caption-text" class="line-clamp-3 break-words"></div>'
        '</div>'
        '<div class="flex flex-wrap items-center justify-center gap-1.5">'
    )
    new_stt_wrap = (
        '/*OWUI_VOICE_V4*/_sttWrap=v(\'<div class="z-10 flex flex-col items-center gap-2 w-full px-2">'
        '<div data-testid="call-live-captions" aria-live="polite" class="hidden max-w-md w-full px-3.5 py-2 rounded-2xl bg-base-950/75 dark:bg-base-900/90 text-white backdrop-blur-md border border-white/10 shadow-sm text-center text-sm leading-snug">'
        '<div data-testid="call-caption-role" class="text-[10px] uppercase tracking-wider font-semibold opacity-75 mb-0.5"></div>'
        '<div data-testid="call-caption-text" class="line-clamp-3 break-words"></div>'
        '</div>'
        '<div class="flex flex-wrap items-center justify-center gap-1.5">'
        '<div data-testid="call-rt-model-wrap" class="hidden inline-flex items-center gap-1.5 rounded-full bg-base-50/90 dark:bg-base-900/90 border border-base-200/70 dark:border-base-800 px-2.5 py-1 text-xs text-base-700 dark:text-base-200">'
        '<span class="opacity-70">Model</span>'
        '<select aria-label="Realtime voice model" data-testid="call-realtime-model" class="bg-transparent text-xs font-medium outline-none cursor-pointer max-w-[11rem] truncate"></select>'
        '</div>'
    )
    content = _replace_once(content, old_stt_wrap, new_stt_wrap, "Realtime Model select in _sttWrap")

    # 3. Update C2 class fields and connect() for pre-flight readiness, deduplication, and cleanup
    old_c2_head = (
        '/*OWUI_VOICE_REMEDIATION_V3*/class C2{constructor(o){this.options=o}'
        'connected=!1;connecting=!1;muted=!1;speaking=!1;playbackActive=!1;userSpeaking=!1;'
        'working=!1;approval=!1;model="";voice="";inputLevel=0;outputLevel=0;error="";'
        'captionRole="";captionText="";animationPlayer;animationInterruption=0;'
        'animationCalls=new Set;askUser=null;sessionMessageIds=new Set;ws;context;stream;source;audio;timer;'
        'session=0;callId="";token="";configuration="";chatContext="";cancelRequested=!1;'
        'receivingSpeech="";savingHistory=0;lastPong=0;activeResponse="";responseRequested=!1;'
        'speakingResponses=new Set;interrupted=new Set;responses=new Map;inputs=new Map;calls=new Map;'
        'pending;commands=[];delegation=Promise.resolve();recording=Promise.resolve();metadata=Promise.resolve();'
        'clearId=0;sentSamples=0;clears=new Map;'
        'async connect(o){if(this.connected||this.connecting)return;'
        'this.error="",this.captionRole="",this.captionText="",this.connecting=!0,this.askUser=null,'
        'this.sessionMessageIds.clear(),this.chatContext="",this.options.change();'
        'const a=++this.session;this.callId=Tn();try{const d=this.options.context();'
        'if(this.token=o,this.configuration=JSON.stringify([d.modelId,d.machineId,d.voiceModel,d.voice]),!d.modelId)'
        'throw new Error("Select one chat model or agent.");'
    )
    new_c2_head = (
        '/*OWUI_VOICE_REMEDIATION_V3*/class C2{constructor(o){this.options=o}'
        'connected=!1;connecting=!1;reconnecting=!1;manualEnd=!1;reconnectAttempts=0;reconnectTimer=null;'
        'liveState="";liveDetail="";activeVoiceModel="";'
        'muted=!1;speaking=!1;playbackActive=!1;userSpeaking=!1;'
        'working=!1;approval=!1;model="";voice="";inputLevel=0;outputLevel=0;error="";'
        'captionRole="";captionText="";animationPlayer;animationInterruption=0;'
        'animationCalls=new Set;askUser=null;sessionMessageIds=new Set;ws;context;stream;source;audio;timer;'
        'session=0;callId="";token="";configuration="";chatContext="";cancelRequested=!1;'
        'receivingSpeech="";savingHistory=0;lastPong=0;activeResponse="";responseRequested=!1;'
        'speakingResponses=new Set;interrupted=new Set;responses=new Map;inputs=new Map;calls=new Map;'
        'pending;commands=[];delegation=Promise.resolve();recording=Promise.resolve();metadata=Promise.resolve();'
        'clearId=0;sentSamples=0;clears=new Map;'
        '_setLiveState(st,detail=""){this.liveState=String(st||""),this.liveDetail=String(detail||"");'
        'if(typeof window<"u")window.__owuiVoiceDebug={...(window.__owuiVoiceDebug||{}),liveState:this.liveState,liveDetail:this.liveDetail,activeVoiceModel:this.activeVoiceModel};'
        'this.options.change()}'
        'async connect(o,opts){if(this.connected||this.connecting||(this.reconnecting&&!opts?.isReconnect))return;'
        'opts?.isReconnect||(this.reconnectAttempts=0),clearTimeout(this.reconnectTimer),this.reconnectTimer=null,'
        'this.manualEnd=!1,this.reconnecting=!1,this.error="",this.captionRole="",this.captionText="",this.connecting=!0,this.askUser=null,'
        'this.sessionMessageIds.clear(),this.chatContext="",this._setLiveState("checking_availability");'
        'const a=++this.session;this.callId=Tn();try{const d=this.options.context();'
        'if(this.token=o,this.configuration=JSON.stringify([d.modelId,d.machineId,d.voiceModel,d.voice]),!d.modelId)'
        'throw Object.assign(new Error("Select one chat model or agent."),{liveCode:"session_failed"});'
        'if(typeof window<"u"&&typeof window.__owuiWaitRealtimeModelReady==="function"){'
        'const readyInfo=await window.__owuiWaitRealtimeModelReady(d.voiceModel,(st,info)=>{a===this.session&&st!=="model_unavailable"&&st!=="load_failed"&&st!=="session_failed"&&this._setLiveState(st,info?.message||"")},()=>a!==this.session||this.manualEnd);'
        'if(a!==this.session||this.manualEnd)return;'
        'this.activeVoiceModel=String(readyInfo?.voice_model_id||d.voiceModel||"")'
        '}else{this.activeVoiceModel=String(d.voiceModel||"")}'
    )
    content = _replace_once(content, old_c2_head, new_c2_head, "C2 class state + pre-flight readiness")

    # 4. Update WS opening / auth payload / disconnect & error handling in C2.connect
    old_c2_ws = (
        'const w=new URL(`${B0}/realtime`,location.href);w.protocol=w.protocol==="https:"?"wss:":"ws:";'
        'const m=new WebSocket(w);this.ws=m;const E=Date.now();this.lastPong=E,'
        'm.onopen=()=>this.send({type:"auth",token:o,chat_id:d.chatId,model_id:d.modelId,machine_id:d.machineId,'
        'stt_language:d.sttLanguage||"auto",stt_enforce:Boolean(d.sttEnforce),tts_language:d.ttsLanguage||"auto",'
        'tts_enforce:Boolean(d.ttsEnforce),stt_model:d.sttModel||"",capabilities:["ask_user"],ask_user:!0}),'
        'm.onmessage=({data:b})=>{if(a===this.session)try{this.event(JSON.parse(b))}catch{this.fail("Invalid voice event. The call has ended.")}},'
        'm.onerror=()=>this.fail("Voice connection failed."),m.onclose=()=>{a===this.session&&this.fail("Voice connection closed.")},'
        'this.timer=setInterval(()=>{!this.connected&&Date.now()-E>45e3?this.fail("Voice connection timed out."):this.connected&&(Date.now()-this.lastPong>45e3?this.fail("Voice connection stopped responding."):this.send({type:"bridge.ping"}))},1e4)}'
        'catch(d){a===this.session&&this.fail(d instanceof Error?d.message:"Could not start microphone.")}'
    )
    new_c2_ws = (
        'if(a!==this.session||this.manualEnd)return;'
        'this._setLiveState("starting_session");'
        'const w=new URL(`${B0}/realtime`,location.href);w.protocol=w.protocol==="https:"?"wss:":"ws:";'
        'const m=new WebSocket(w);this.ws=m;const E=Date.now();this.lastPong=E,'
        'm.onopen=()=>this.send({type:"auth",token:o,call_id:this.callId,voice_model_id:this.activeVoiceModel||d.voiceModel||"",'
        'chat_id:d.chatId,model_id:d.modelId,machine_id:d.machineId,'
        'stt_language:d.sttLanguage||"auto",stt_enforce:Boolean(d.sttEnforce),tts_language:d.ttsLanguage||"auto",'
        'tts_enforce:Boolean(d.ttsEnforce),stt_model:d.sttModel||"",capabilities:["ask_user"],ask_user:!0}),'
        'm.onmessage=({data:b})=>{if(a===this.session)try{this.event(JSON.parse(b))}catch{this.fail("Invalid voice event. The call has ended.","session_failed")}},'
        'm.onerror=()=>{a===this.session&&this._handleConnectionDrop("Voice connection failed.")},'
        'm.onclose=()=>{a===this.session&&this._handleConnectionDrop("Voice connection closed.")},'
        'this.timer=setInterval(()=>{!this.connected&&Date.now()-E>45e3?this.fail("Voice connection timed out.","session_failed"):this.connected&&(Date.now()-this.lastPong>45e3?this._handleConnectionDrop("Voice connection stopped responding."):this.send({type:"bridge.ping"}))},1e4)}'
        'catch(d){if(a===this.session&&!this.manualEnd){const code=d?.liveCode||"session_failed";this.fail(d instanceof Error?d.message:"Could not start microphone.",code)}}'
    )
    content = _replace_once(content, old_c2_ws, new_c2_ws, "C2 WS open + auth voice_model_id + drop handling")

    # 5. Update C2.event for bridge.lifecycle, bridge.error code, and bridge.ready connected state
    old_c2_event = (
        'event(o){const a=o.type;if(a==="bridge.error"){o.fatal===!1?this.options.error(o.message):this.fail(o.message);return}'
        'if(a==="bridge.pong"){this.lastPong=Date.now();return}'
        'if(a==="bridge.ready"){if(o.sample_rate!==24e3)throw new Error("Wrong sample rate");'
        'this.model=o.model,this.voice=o.voice,this.connected=!0,this.connecting=!1,this.syncContext(),this.audio?.port.postMessage({type:"capture",enabled:!this.muted})}'
    )
    new_c2_event = (
        'event(o){const a=o.type;'
        'if(a==="bridge.lifecycle"){if(o.state&&!["model_unavailable","load_failed","session_failed"].includes(o.state)){this._setLiveState(o.state,o.message||"")}return}'
        'if(a==="bridge.error"){o.fatal===!1?this.options.error(o.message):this.fail(o.message,o.code||"session_failed");return}'
        'if(a==="bridge.pong"){this.lastPong=Date.now();return}'
        'if(a==="bridge.ready"){if(o.sample_rate!==24e3)throw new Error("Wrong sample rate");'
        'this.model=o.model,this.voice=o.voice,this.connected=!0,this.connecting=!1,this.reconnecting=!1,this.reconnectAttempts=0,this._setLiveState("connected"),this.syncContext(),this.audio?.port.postMessage({type:"capture",enabled:!this.muted})}'
    )
    content = _replace_once(content, old_c2_event, new_c2_event, "C2 event handler bridge.lifecycle + connected")

    # 6. Update C2.fail / C2.end and add _cleanupResources + _handleConnectionDrop
    old_c2_fail_end = (
        'fail(o){this.error=o,this.options.error(o),this.end()}'
        'end(){if(this.connected){this.stopSpeaking();for(const o of this.responses.values())o.done||this.saveSpeech(o)}'
        'this.askUser=null,this.sessionMessageIds.clear(),++this.session,clearInterval(this.timer),'
        'this.ws&&(this.ws.onclose=null,this.ws.onerror=null,this.ws.onmessage=null,this.ws.close()),this.ws=void 0,'
        'this.stream?.getTracks().forEach(o=>o.stop()),this.source?.disconnect(),'
        'this.audio&&(this.audio.port.onmessage=null,this.audio.disconnect(),this.audio.port.close()),'
        'this.context?.close(),this.context=void 0,this.audio=void 0,'
        'this.connected=this.connecting=this.speaking=this.working=this.approval=!1,'
        'this.inputLevel=this.outputLevel=0,this.playbackActive=!1,this.responseRequested=!1,this.cancelRequested=!1,'
        'this.receivingSpeech="",this.userSpeaking=!1,this.activeResponse="",this.pending=void 0,this.chatContext="",'
        'this.sentSamples=0,this.commands=[],this.speakingResponses.clear(),this.interrupted.clear(),'
        'this.responses.clear(),this.inputs.clear(),this.calls.clear(),this.animationCalls.clear(),this.clears.clear(),this.clearId=0,this.options.change()}'
    )
    new_c2_fail_end = (
        '_cleanupResources(){if(this.connected){this.stopSpeaking();for(const o of this.responses.values())o.done||this.saveSpeech(o)}'
        'this.askUser=null,this.sessionMessageIds.clear(),++this.session,clearInterval(this.timer),this.timer=void 0,'
        'this.ws&&(this.ws.onclose=null,this.ws.onerror=null,this.ws.onmessage=null,this.ws.close()),this.ws=void 0,'
        'this.stream?.getTracks().forEach(o=>o.stop()),this.stream=void 0,this.source?.disconnect(),this.source=void 0,'
        'this.audio&&(this.audio.port.onmessage=null,this.audio.disconnect(),this.audio.port.close()),'
        'this.context?.close(),this.context=void 0,this.audio=void 0,'
        'this.connected=this.connecting=this.speaking=this.working=this.approval=!1,'
        'this.inputLevel=this.outputLevel=0,this.playbackActive=!1,this.responseRequested=!1,this.cancelRequested=!1,'
        'this.receivingSpeech="",this.userSpeaking=!1,this.activeResponse="",this.pending=void 0,this.chatContext="",'
        'this.sentSamples=0,this.commands=[],this.speakingResponses.clear(),this.interrupted.clear(),'
        'this.responses.clear(),this.inputs.clear(),this.calls.clear(),this.animationCalls.clear(),this.clears.clear(),this.clearId=0}'
        '_handleConnectionDrop(o){if(this.manualEnd||this.error)return;'
        'if(this.connected&&this.reconnectAttempts<2){'
        'this.reconnectAttempts+=1,this._cleanupResources(),this.connecting=!0,this.reconnecting=!0,'
        'this._setLiveState("session_interrupted",o||"Session interrupted"),'
        'clearTimeout(this.reconnectTimer);const t0=this.token;'
        'this.reconnectTimer=setTimeout(()=>{if(this.manualEnd||!this.reconnecting)return;'
        'this._setLiveState("reconnecting");this.connect(t0,{isReconnect:!0})},800);return}'
        'this.fail(o||"Voice connection closed.","session_failed")}'
        'fail(o,code="session_failed"){clearTimeout(this.reconnectTimer),this.reconnectTimer=null,'
        'this.reconnecting=!1,this.error=o,this._cleanupResources(),'
        'this._setLiveState(code||"session_failed",o),this.options.error(o)}'
        'end(){this.manualEnd=!0,clearTimeout(this.reconnectTimer),this.reconnectTimer=null,'
        'this.reconnecting=!1,this.reconnectAttempts=0,this.error="",this.liveState="",this.liveDetail="",'
        'this._cleanupResources(),this.options.change()}'
    )
    content = _replace_once(content, old_c2_fail_end, new_c2_fail_end, "C2 fail/end/reconnect cleanup")

    # 7. Update t3 status label + connecting dot + Retry click guard
    old_t3_status = (
        'r(I,C().error?d().t("Call disconnected"):C().connecting?d().t("Connecting..."):C().speaking?d().t("Speaking"):C().askUser?.active?"Waiting for your input":C().muted?d().t("Microphone off"):d().t("Listening"))'
    )
    new_t3_status = (
        'r(I,(()=>{const br=C(),ls=br.liveState;return br.error?(window.__owuiLiveStateLabels?.[ls]||d().t("Call disconnected")):br.reconnecting||ls==="reconnecting"?d().t("Reconnecting..."):ls==="session_interrupted"?d().t("Session interrupted"):ls==="checking_availability"?d().t("Checking availability..."):ls==="loading_model"?d().t("Loading model..."):ls==="model_ready"?d().t("Model ready"):ls==="starting_session"?d().t("Starting session..."):br.connecting?d().t("Connecting..."):br.speaking?d().t("Speaking"):br.askUser?.active?"Waiting for your input":br.muted?d().t("Microphone off"):d().t("Listening")})())'
    )
    content = _replace_once(content, old_t3_status, new_t3_status, "t3 truthful 10-state status label")

    old_t3_retry = 'S("click",Ne,()=>C().connect(localStorage.token))'
    new_t3_retry = (
        'f(()=>{Ne.disabled=Boolean(C().connecting||C().reconnecting)}),'
        'S("click",Ne,()=>{const br=C();br.connecting||br.connected||br.reconnecting||br.connect(localStorage.token)})'
    )
    content = _replace_once(content, old_t3_retry, new_t3_retry, "t3 Retry duplicate guard")

    # 8. Add Realtime Model selector wiring + live-state badge inside t3's /*OWUI_T3_UI_V3*/ block
    old_t3_tail = (
        'const _sttEl=_sttWrap(),_sel=_sttEl.querySelector(\'[data-testid="call-stt-language"]\'),'
        '_mSel=_sttEl.querySelector(\'[data-testid="call-stt-model"]\'),'
        '_sttCb=_sttEl.querySelector(\'[data-testid="call-stt-enforce"]\'),'
    )
    new_t3_tail = (
        'const _setRtVoiceModel=async v0=>{const next=String(v0||"").trim();'
        'const cur=_rtSt()||{},curA=cur.audio||{},nextA={...curA,realtime:{...(curA.realtime||{}),model:next}};'
        'Bn.set({...cur,audio:nextA});if(localStorage?.token){try{await ic(localStorage.token,{ui:{audio:nextA}})}catch(err){Nt.error(String(err))}}};'
        'const _sttEl=_sttWrap(),_rtMW=_sttEl.querySelector(\'[data-testid="call-rt-model-wrap"]\'),'
        '_rtMSel=_sttEl.querySelector(\'[data-testid="call-realtime-model"]\'),'
        '_sel=_sttEl.querySelector(\'[data-testid="call-stt-language"]\'),'
        '_mSel=_sttEl.querySelector(\'[data-testid="call-stt-model"]\'),'
        '_sttCb=_sttEl.querySelector(\'[data-testid="call-stt-enforce"]\'),'
    )
    content = _replace_once(content, old_t3_tail, new_t3_tail, "t3 _rtMSel query + _setRtVoiceModel")

    old_t3_insert = (
        '_applyRtCaps(window.__owuiAudioCapsCache);'
        'window.__owuiGetAudioCaps().then(cp=>{cp&&_applyRtCaps(cp)});'
        'S("change",_sel,()=>{_setRtStt(_sel.value)});'
    )
    new_t3_insert = (
        '_rtMW&&_rtMW.classList.remove("hidden");'
        'const _applyRtModels=cat=>{if(!_rtMSel||!cat)return;const pref=String(_rtSt()?.audio?.realtime?.model||"").trim()||C()?.activeVoiceModel||"";'
        'const chosen=window.__owuiFillRealtimeModelSelect(_rtMSel,cat,pref);'
        'if(chosen&&!_rtSt()?.audio?.realtime?.model)_setRtVoiceModel(chosen)};'
        '_rtMSel&&(window.__owuiRtCatalogCache&&_applyRtModels(window.__owuiRtCatalogCache),'
        'window.__owuiGetRealtimeModels(!0).then(cat=>{cat&&_applyRtModels(cat)}),'
        'S("change",_rtMSel,()=>{const br=C();if(br?.connecting||br?.connected||br?.reconnecting)return;_setRtVoiceModel(_rtMSel.value)}));'
        'const _livePill=document.createElement("div");_livePill.setAttribute("data-testid","call-live-state");'
        '_livePill.className="hidden inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-medium bg-base-100/80 dark:bg-base-800/80 text-base-700 dark:text-base-200 mt-1";'
        'D&&D.appendChild(_livePill);'
        'J(()=>(h(C())),()=>{const br=C(),ls=br?.liveState||"";'
        'if(_rtMSel)_rtMSel.disabled=Boolean(br?.connecting||br?.connected||br?.reconnecting);'
        'if(_livePill){const meta=window.__owuiLiveStateMeta?window.__owuiLiveStateMeta(ls,br?.liveDetail):{label:ls};'
        'const showPill=Boolean(ls);_livePill.classList.toggle("hidden",!showPill);'
        '_livePill.setAttribute("data-live-state",ls);_livePill.textContent=meta.label||""}});'
        '_applyRtCaps(window.__owuiAudioCapsCache);'
        'window.__owuiGetAudioCaps().then(cp=>{cp&&_applyRtCaps(cp)});'
        'S("change",_sel,()=>{_setRtStt(_sel.value)});'
    )
    content = _replace_once(content, old_t3_insert, new_t3_insert, "t3 wire _rtMSel + call-live-state pill")

    # 9. Chat new C2 context passes user-selected audio.realtime.model before admin default
    old_chat_vm = 'voiceModel:E()?.audio?.realtime?.model,voice:_?.info?.meta?.voice?.voice||E()?.audio?.realtime?.voice,'
    new_chat_vm = 'voiceModel:c()?.audio?.realtime?.model||E()?.audio?.realtime?.model,voice:_?.info?.meta?.voice?.voice||E()?.audio?.realtime?.voice,'
    content = _replace_once(content, old_chat_vm, new_chat_vm, "Chat context voiceModel reads user realtime selection")

    return content


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", type=Path, default=DEFAULT_PATH)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    original = args.path.read_text(encoding="utf-8")
    updated = apply_live_mode_v6_patch(original)
    if not args.check and updated != original:
        args.path.write_text(updated, encoding="utf-8")
    sha256 = hashlib.sha256(updated.encode("utf-8")).hexdigest()
    print(f"path={args.path}")
    print(f"already_patched={original == updated and PATCH_MARKER in original}")
    print(f"sha256={sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
