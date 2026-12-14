#!/usr/bin/env python3
"""Deterministically apply Issue 1 & Issue 3 fixes to Open WebUI v0.13.5 B1EqPYAs.js.

Layered on top of:
1. build_openwebui_v0135_call_askuser_patch.py
2. build_openwebui_v0135_speech_coach_patch.py

Improvements applied (idempotent via OWUI_VOICE_FIXES_V2 marker):
- Issue 1.4: AudioWorklet (+ ScriptProcessor / MIME-accurate MediaRecorder fallbacks)
  with 400 ms circular PCM pre-roll buffer, 16 kHz mono WAV encoding, devicechange &
  permission recovery, full teardown on mute/unmount/turn cancel, and never labeling
  WebM/Opus bytes as .wav.
- Issue 1.5: Compact CallOverlay STT language selector (Auto, English, Hindi, plus
  supported Whisper languages), persisted per authenticated user via /users/user/settings/update
  without leaking prior conversation state or modifying other users.
- Issue 3: Removes hardcoded 15 s _auRes timeout, correlates ask_user resumption & turn
  lifecycle across fast, slow (>15s), error, cancel, temporary (socket), and persistent
  (saved) turns, propagates terminal events on EventTarget, and pre-creates persistent
  new chats in Mc + guards Do against early Socket.IO ask_user/completion races.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

DEFAULT_PATH = (
    Path(__file__).resolve().parent.parent / "patches" / "v0.13.5" / "B1EqPYAs.js"
)
PATCH_MARKER = "/*OWUI_VOICE_FIXES_V2*/"


def _replace_once(content: str, target: str, replacement: str, label: str) -> str:
    cnt = content.count(target)
    if cnt != 1:
        raise RuntimeError(f"Expected exact single match for {label}, found {cnt}")
    return content.replace(target, replacement, 1)


def apply_voice_fixes_patch(content: str) -> str:
    if PATCH_MARKER in content:
        return content

    # 1. Add _sttWrap template and <!> slot inside V4
    old_tmpl = (
        '_auCardWrap=v(\'<div class="w-full max-h-[46vh] overflow-y-auto px-1 text-left z-20"><!></div>\'),'
        'V4=v(\'<audio class="hidden"></audio> '
        '<div class="max-w-lg w-full h-full max-h-[100dvh] flex flex-col justify-between px-3 pb-3 md:px-6 md:pb-6">'
        '<!> <div class="flex justify-center items-center flex-1 min-h-0 h-full w-full max-h-full"><!></div> '
        '<div class="flex flex-col items-center gap-4 pb-4 w-full">'
        '<div class="z-10 line-clamp-1 text-sm font-normal" role="status" aria-live="polite"><button type="button"><!></button></div> '
        '<!> <div class="flex items-center justify-center gap-4 z-10">'
        '<!> <!> <!> <button class="p-3 rounded-full bg-base-50 dark:bg-base-900" type="button">'
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" fill="currentColor" class="size-5">'
        '<path d="M6.28 5.22a.75.75 0 0 0-1.06 1.06L8.94 10l-3.72 3.72a.75.75 0 1 0 1.06 1.06L10 11.06l3.72 3.72a.75.75 0 1 0 1.06-1.06L11.06 10l3.72-3.72a.75.75 0 0 0-1.06-1.06L10 8.94 6.28 5.22Z">'
        '</path></svg></button></div></div></div>\',1);'
    )
    new_tmpl = (
        f'{PATCH_MARKER}'
        '_auCardWrap=v(\'<div class="w-full max-h-[46vh] overflow-y-auto px-1 text-left z-20"><!></div>\'),'
        '_sttWrap=v(\'<div class="z-10 flex items-center justify-center">'
        '<label class="inline-flex items-center gap-1.5 rounded-full bg-base-50/90 dark:bg-base-900/90 border border-base-200/70 dark:border-base-800 px-3 py-1 text-xs text-base-700 dark:text-base-200">'
        '<span class="opacity-70">STT</span>'
        '<select aria-label="Speech recognition language" data-testid="call-stt-language" '
        'class="bg-transparent text-xs font-medium outline-none cursor-pointer"></select></label></div>\'),'
        'V4=v(\'<audio class="hidden"></audio> '
        '<div class="max-w-lg w-full h-full max-h-[100dvh] flex flex-col justify-between px-3 pb-3 md:px-6 md:pb-6">'
        '<!> <div class="flex justify-center items-center flex-1 min-h-0 h-full w-full max-h-full"><!></div> '
        '<div class="flex flex-col items-center gap-4 pb-4 w-full">'
        '<div class="z-10 line-clamp-1 text-sm font-normal" role="status" aria-live="polite"><button type="button"><!></button></div> '
        '<!> <!> <div class="flex items-center justify-center gap-4 z-10">'
        '<!> <!> <!> <button class="p-3 rounded-full bg-base-50 dark:bg-base-900" type="button">'
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" fill="currentColor" class="size-5">'
        '<path d="M6.28 5.22a.75.75 0 0 0-1.06 1.06L8.94 10l-3.72 3.72a.75.75 0 1 0 1.06 1.06L10 11.06l3.72 3.72a.75.75 0 1 0 1.06-1.06L11.06 10l3.72-3.72a.75.75 0 0 0-1.06-1.06L10 8.94 6.28 5.22Z">'
        '</path></svg></button></div></div></div>\',1);'
    )
    content = _replace_once(content, old_tmpl, new_tmpl, "V4 template + _sttWrap")

    # 2. Replace _auTmr/15e3 + add correlated turn state + STT selector helpers
    old_au_state = (
        'let _auTmr=null,_auPrevChat=ue();const _auCur=()=>{const a0=_auProp?.();return a0?.show&&!me()?a0:null},'
        '_auClr=()=>{clearTimeout(_auTmr),_auTmr=null,r(_auSub,!1),r(_auRes,!1)},'
        '_auBlk=()=>Boolean(_auCur())||e(_auSub),'
        '_auRun=async(kind,detail)=>{const cur=_auCur();if(!cur||e(_auSub))return;const isSaved=cur.mode==="saved";'
        'r(_auSub,!0),clearTimeout(_auTmr),_auTmr=null;try{const out=kind==="confirm"?await cur.onConfirm?.(detail):await cur.onCancel?.();'
        'const ok=out===void 0?!0:typeof out==="object"&&out!==null?Boolean(out.ok):Boolean(out);'
        'if(!ok){r(_auKey,e(_auKey)+1);return}'
        'const resumed=typeof out==="object"&&out!==null&&"resumed"in out?Boolean(out.resumed):isSaved;'
        'isSaved&&resumed&&d()&&!e(xe)&&(r(_auRes,!0),_auTmr=setTimeout(()=>{_auTmr=null,r(_auRes,!1)},15e3))}'
        'catch{r(_auKey,e(_auKey)+1)}finally{r(_auSub,!1)}};'
    )
    new_au_state = (
        'const _STT_LANGS=['
        '["","Auto"],["en","English"],["hi","Hindi"],["es","Spanish"],["fr","French"],'
        '["de","German"],["it","Italian"],["pt","Portuguese"],["ru","Russian"],["ja","Japanese"],'
        '["ko","Korean"],["zh","Chinese"],["ar","Arabic"],["bn","Bengali"],["ur","Urdu"],'
        '["tr","Turkish"],["nl","Dutch"],["pl","Polish"],["sv","Swedish"],["uk","Ukrainian"],["vi","Vietnamese"]'
        '],_sttNorm=v=>{const s=String(v??"").trim().toLowerCase();return!s||s==="auto"||s==="detect"||s==="automatic"?"":s};'
        'let _auPrevChat=ue(),_auSeq=0,_auActiveTurn=null;'
        'const _srvBusy=u(!1),_hasSpoken=u(!1),_sttLocal=u(_sttNorm(c()?.audio?.stt?.language)),'
        '_setSttLang=async v=>{const next=_sttNorm(v);r(_sttLocal,next);'
        'const cur=c()||{},curA=cur.audio||{},nextA={...curA,stt:{...(curA.stt||{}),language:next}};'
        'Bn.set({...cur,audio:nextA});'
        'if(localStorage?.token){try{await ic(localStorage.token,{ui:{audio:nextA}})}catch(err){Nt.error(String(err))}}},'
        '_auCur=()=>{const a0=_auProp?.();return a0?.show&&!me()?a0:null},'
        '_auClr=()=>{_auSeq+=1,_auActiveTurn=null,r(_auSub,!1),r(_auRes,!1),r(_srvBusy,!1),r(_hasSpoken,!1)},'
        '_auBlk=()=>Boolean(_auCur())||e(_auSub),'
        '_auMatchTurn=(evtMsgId,evtChatId)=>{if(!_auActiveTurn)return!1;'
        'if(_auActiveTurn.msgId&&evtMsgId&&_auActiveTurn.msgId!==evtMsgId)return!1;'
        'if(_auActiveTurn.chatId&&evtChatId&&_auActiveTurn.chatId!==evtChatId)return!1;return!0},'
        '_auRun=async(kind,detail)=>{const cur=_auCur();if(!cur||e(_auSub))return;'
        'const seq=++_auSeq,'
        'defMsgId=cur.messageId||(typeof cur.id==="string"&&cur.id.includes(":")?cur.id.split(":")[0]:null)||Fe||null,'
        'turn={seq,msgId:defMsgId,chatId:cur.chatId||ue()||null,finishedEarly:!1};'
        '_auActiveTurn=turn,r(_auSub,!0),r(_auRes,!1);'
        'try{const out=kind==="confirm"?await cur.onConfirm?.(detail):await cur.onCancel?.();'
        'const ok=out===void 0?!0:typeof out==="object"&&out!==null?Boolean(out.ok):Boolean(out);'
        'if(!ok){if(_auActiveTurn?.seq===seq)_auActiveTurn=null;r(_auKey,e(_auKey)+1);return}'
        'if(out&&typeof out==="object"){if(out.messageId&&!turn.msgId)turn.msgId=out.messageId;if(out.chatId&&!turn.chatId)turn.chatId=out.chatId}'
        'const resumed=typeof out==="object"&&out!==null&&"resumed"in out?Boolean(out.resumed):!0;'
        'if(_auActiveTurn?.seq===seq&&!turn.finishedEarly&&resumed&&d()&&!e(xe)&&!_auCur()){r(_auRes,!0),r(_srvBusy,!0)}'
        'else if(_auActiveTurn?.seq===seq){_auActiveTurn=null}}'
        'catch{if(_auActiveTurn?.seq===seq)_auActiveTurn=null;r(_auKey,e(_auKey)+1)}finally{r(_auSub,!1)}};'
    )
    content = _replace_once(content, old_au_state, new_au_state, "G4 _auRun & STT state")

    # 3. Replace G4 recording/VAD/capture pipeline with AudioWorklet + 400ms pre-roll WAV capture + safe fallbacks
    old_cap = (
        'Ct=-55,zt=async vt=>{if(!vt||vt.size<100)return;await $a();const xt=bp(vt,"recording.wav"),'
        '_scOn=localStorage.getItem("speech_coach_enabled")==="true",'
        'Qe=await(_scOn&&window.__owuiTranscribeCoach?window.__owuiTranscribeCoach(localStorage.token,xt,c()?.audio?.stt?.language):im(localStorage.token,xt,c()?.audio?.stt?.language)).catch(pt=>(Nt.error(`${pt}`),null));'
        'if(Qe&&(Qe.text,Qe.text!=="")){if(_auBlk())return;'
        'const pt=await U()(window.__owuiFormatCoachPrompt?window.__owuiFormatCoachPrompt(Qe):Qe.text,{_raw:!0})}},'
        'yt=async(vt=!0)=>{if(d()&&!e(xe)){const xt=Se.slice(0);if(Se=[],te=!1,vt&&lt(),Ie){if(_auBlk())Ie=!1;else{if(r(ee,!0),r(P,null),B){const pt=it();De([{type:"image",url:pt}])}const Qe=new Blob(xt,{type:"audio/wav"});await zt(Qe),Ie=!1,r(ee,!1)}}}else Se=[],te=!1,q&&q.getTracks().forEach(Qe=>Qe.stop()),q=null},'
        'lt=async()=>{d()&&!e(xe)&&(q||(q=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:!0,noiseSuppression:!0,autoGainControl:!0}})),te=new MediaRecorder(q),te.onstart=()=>{Se=[]},te.ondataavailable=vt=>{e(z)&&Se.push(vt.data)},te.onstop=vt=>{yt()},re(q))},'
        'Be=()=>{_e?.close(),_e=void 0},'
        'Ue=async()=>{try{te&&te.stop()}catch(vt){}Be(),q&&(q.getAudioTracks().forEach(function(vt){vt.stop()}),q=null)},'
        'Ze=vt=>{let xt=0;for(let Qe=0;Qe<vt.length;Qe++){const pt=(vt[Qe]-128)/128;xt+=pt*pt}return Math.sqrt(xt/vt.length)},'
        're=vt=>{Be(),_e=new AudioContext;const xt=_e.createMediaStreamSource(vt),Qe=_e.createAnalyser();Qe.minDecibels=Ct,xt.connect(Qe);'
        'const pt=Qe.frequencyBinCount,Dt=new Uint8Array(pt),Qt=new Uint8Array(Qe.fftSize);let ga=Date.now();r(z,!1),e(z),(()=>{const Mt=()=>{if(!te||!d())return;const _ab=_auBlk();if(e(D)||_ab||e(fe)&&!(c()?.voiceInterruption??!1)?(Qe.maxDecibels=0,Qe.minDecibels=-1):(Qe.minDecibels=Ct,Qe.maxDecibels=-30),'
        'Qe.getByteTimeDomainData(Qt),Qe.getByteFrequencyData(Dt),r(he,Ze(Qt)),'
        '(e(D)||_ab||e(fe)&&!(c()?.voiceInterruption??!1))&&r(he,0),'
        '(e(D)||_ab)&&e(z)&&(r(z,!1),Ie=!1,Se=[],te&&te.state==="recording"&&te.stop()),'
        '!_ab&&!e(D)&&Dt.some(Yt=>Yt>0)&&(te&&te.state!=="recording"&&te.start(),e(z)||(r(z,!0),$e()),ga=Date.now()),'
        'e(z)&&Date.now()-ga>2e3&&(Ie=!0,te)){te.stop();return}window.requestAnimationFrame(Mt)};window.requestAnimationFrame(Mt)})()}'
    )
    new_cap = (
        'Ct=-55,_CAP_SR=16000,_PRE_SAMPLES=6400,'
        '_cap={pre:new Int16Array(6400),preW:0,preN:0,segs:[],total:0,rec:!1,mode:"none",wk:null,sp:null,zg:null,src:null,mr:null,mrMime:"",mrPre:[],mrPreMax:3,raf:0,streamId:"",boundStreamId:"",devBound:!1},'
        '_dsI16=(f32,srcRate)=>{const nIn=f32.length;if(!nIn)return new Int16Array(0);'
        'if(!srcRate||srcRate===_CAP_SR){const o=new Int16Array(nIn);for(let k=0;k<nIn;k++){const v=Math.max(-1,Math.min(1,f32[k]));o[k]=v<0?v*32768:v*32767}return o}'
        'const ratio=srcRate/_CAP_SR,nOut=Math.max(1,Math.floor(nIn/ratio)),o=new Int16Array(nOut);'
        'for(let k=0;k<nOut;k++){const pos=k*ratio,idx=pos|0,fr=pos-idx,s0=f32[idx]||0,s1=f32[Math.min(idx+1,nIn-1)]||s0,v=Math.max(-1,Math.min(1,s0+(s1-s0)*fr));o[k]=v<0?v*32768:v*32767}return o},'
        '_pushPcm=f32=>{if(!d()||e(xe))return;const i16=_dsI16(f32,_e?.sampleRate||_CAP_SR);if(!i16.length)return;'
        'const blk=_auBlk()||e(_auRes)||e(ee)||((e(_srvBusy)||e(fe))&&!(c()?.voiceInterruption??!1));'
        'if(_cap.rec){if(_cap.total<_CAP_SR*60){_cap.segs.push(i16);_cap.total+=i16.length}}'
        'else if(!e(D)&&!blk){for(let k=0;k<i16.length;k++){_cap.pre[_cap.preW]=i16[k];_cap.preW=(_cap.preW+1)%_PRE_SAMPLES;_cap.preN=Math.min(_PRE_SAMPLES,_cap.preN+1)}}'
        'else{_cap.preN=0;_cap.preW=0}},'
        '_flushPreToSegs=()=>{_cap.segs=[];_cap.total=0;if(_cap.preN<=0)return;'
        'const out=new Int16Array(_cap.preN),start=(_cap.preW-_cap.preN+_PRE_SAMPLES)%_PRE_SAMPLES;'
        'for(let k=0;k<_cap.preN;k++)out[k]=_cap.pre[(start+k)%_PRE_SAMPLES];'
        '_cap.segs.push(out);_cap.total=out.length;_cap.preN=0;_cap.preW=0},'
        '_wavBlob=(segs,total)=>{if(!total||total<160)return null;const buf=new ArrayBuffer(44+total*2),dv=new DataView(buf),'
        'ws=(off,s)=>{for(let k=0;k<s.length;k++)dv.setUint8(off+k,s.charCodeAt(k))};'
        'ws(0,"RIFF");dv.setUint32(4,36+total*2,!0);ws(8,"WAVE");ws(12,"fmt ");dv.setUint32(16,16,!0);'
        'dv.setUint16(20,1,!0);dv.setUint16(22,1,!0);dv.setUint32(24,_CAP_SR,!0);dv.setUint32(28,_CAP_SR*2,!0);'
        'dv.setUint16(32,2,!0);dv.setUint16(34,16,!0);ws(36,"data");dv.setUint32(40,total*2,!0);'
        'let p0=44;for(const sg of segs){for(let k=0;k<sg.length;k++){dv.setInt16(p0,sg[k],!0);p0+=2}}return new Blob([buf],{type:"audio/wav"})},'
        '_blobName=b=>{const m=String(b?.type||"").toLowerCase();'
        'return m.includes("wav")?"recording.wav":m.includes("ogg")?"recording.ogg":m.includes("mp4")||m.includes("aac")||m.includes("m4a")?"recording.mp4":m.includes("mpeg")||m.includes("mp3")?"recording.mp3":"recording.webm"},'
        'zt=async vt=>{if(!vt||vt.size<100)return;await $a();'
        'const xt=bp(vt,_blobName(vt)),_scOn=localStorage.getItem("speech_coach_enabled")==="true",'
        '_sttLang=_sttNorm(e(_sttLocal)??c()?.audio?.stt?.language)||void 0,'
        'Qe=await(_scOn&&window.__owuiTranscribeCoach?window.__owuiTranscribeCoach(localStorage.token,xt,_sttLang):im(localStorage.token,xt,_sttLang)).catch(pt=>(Nt.error(`${pt}`),null));'
        'if(Qe&&(Qe.text,Qe.text!=="")){if(_auBlk())return;'
        'r(_srvBusy,!0),r(_hasSpoken,!1);'
        'try{const pt=await U()(window.__owuiFormatCoachPrompt?window.__owuiFormatCoachPrompt(Qe):Qe.text,{_raw:!0});'
        'if(!pt||pt.status==="rejected"||pt.status==="deferred")r(_srvBusy,!1)}catch(err){r(_srvBusy,!1);throw err}}},'
        'yt=async(vt=!0)=>{if(d()&&!e(xe)){const wav=_cap.mode==="pcm"&&Ie?_wavBlob(_cap.segs,_cap.total):null;'
        'const mrChunks=_cap.mode==="mr"&&Ie?Se.slice(0):[];_cap.segs=[];_cap.total=0;Se=[];_cap.rec=!1;'
        'if(Ie){Ie=!1;const payload=wav||(mrChunks.length?new Blob(mrChunks,{type:_cap.mrMime||"audio/webm"}):null);'
        'if(payload&&!_auBlk()){r(ee,!0);r(P,null);if(B){const pt=it();De([{type:"image",url:pt}])}try{await zt(payload)}finally{r(ee,!1)}}}'
        'vt&&d()&&!e(xe)&&lt()}else{_cap.rec=!1;_cap.segs=[];_cap.total=0;Se=[];te=null;Ue()}},'
        '_onDevChg=()=>{if(!d()||e(xe))return;q&&(q.getAudioTracks().forEach(t0=>{try{t0.onended=null,t0.stop()}catch{}}),q=null);_cap.streamId="";lt().catch(()=>{})},'
        '_teCtrl={get state(){return _cap.mode==="pcm"?(_cap.rec?"recording":"inactive"):(_cap.mr?_cap.mr.state:"inactive")},'
        'start(){if(_cap.mode==="pcm"){if(!_cap.rec){_flushPreToSegs();_cap.rec=!0}}else if(_cap.mr&&_cap.mr.state!=="recording"){Se=_cap.mrPre.slice(0);try{_cap.mr.start(200)}catch{try{_cap.mr.start()}catch{}}}},'
        'stop(){if(_cap.mode==="pcm"){if(_cap.rec){_cap.rec=!1;yt(!0)}else{_cap.segs=[];_cap.total=0}}else if(_cap.mr&&_cap.mr.state==="recording"){try{_cap.mr.stop()}catch{}}}},'
        'lt=async()=>{if(!d()||e(xe))return;'
        'try{if(!q||q.getAudioTracks().every(t0=>t0.readyState==="ended")){'
        'q=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:!0,noiseSuppression:!0,autoGainControl:!0}});'
        '_cap.streamId=q.id||String(Date.now());'
        'for(const t0 of q.getAudioTracks())t0.onended=()=>{if(d()&&!e(xe))_onDevChg()}}}'
        'catch(err){Nt.error(String(err?.message||err||"Microphone unavailable"));q=null;te=null;return}'
        'if(!_cap.devBound&&navigator.mediaDevices?.addEventListener){navigator.mediaDevices.addEventListener("devicechange",_onDevChg);_cap.devBound=!0}'
        'te=_teCtrl;if(!_e||_e.state==="closed"||_cap.boundStreamId!==_cap.streamId){re(q)}else{_e.state==="suspended"&&_e.resume().catch(()=>{});_cap.startVad?.()}}'
        ',Be=()=>{cancelAnimationFrame(_cap.raf);_cap.raf=0;_cap.startVad=null;try{_cap.wk&&(_cap.wk.port.onmessage=null,_cap.wk.disconnect())}catch{}'
        'try{_cap.sp&&(_cap.sp.onaudioprocess=null,_cap.sp.disconnect())}catch{}'
        'try{_cap.zg&&_cap.zg.disconnect()}catch{}try{_cap.src&&_cap.src.disconnect()}catch{}'
        'try{_cap.mr&&_cap.mr.state==="recording"&&_cap.mr.stop()}catch{}'
        '_cap.wk=null;_cap.sp=null;_cap.zg=null;_cap.src=null;_cap.mr=null;_cap.mode="none";_cap.rec=!1;_cap.segs=[];_cap.total=0;_cap.preN=0;_cap.preW=0;_cap.mrPre=[];'
        'try{_e?.close()}catch{}_e=void 0},'
        'Ue=async()=>{if(_cap.devBound&&navigator.mediaDevices?.removeEventListener){navigator.mediaDevices.removeEventListener("devicechange",_onDevChg);_cap.devBound=!1}'
        'Ie=!1;Be();q&&(q.getAudioTracks().forEach(function(vt){try{vt.onended=null,vt.stop()}catch{}}),q=null);_cap.streamId="";_cap.boundStreamId=""},'
        'Ze=vt=>{let xt=0;for(let Qe=0;Qe<vt.length;Qe++){const pt=(vt[Qe]-128)/128;xt+=pt*pt}return Math.sqrt(xt/vt.length)},'
        're=vt=>{Be();const _AC=window.AudioContext||window.webkitAudioContext;_e=new _AC;'
        '_cap.boundStreamId=vt.id||_cap.streamId;const xt=_e.createMediaStreamSource(vt),Qe=_e.createAnalyser();Qe.minDecibels=Ct;xt.connect(Qe);_cap.src=xt;'
        'const zg=_e.createGain();zg.gain.value=0;zg.connect(_e.destination);_cap.zg=zg;'
        'const initSp=()=>{if(_cap.mode!=="none"||!_e||_e.state==="closed")return!1;if(typeof _e.createScriptProcessor==="function"){const sp=_e.createScriptProcessor(4096,1,1);sp.onaudioprocess=ev=>{const ch=ev.inputBuffer?.getChannelData?.(0);ch&&_pushPcm(ch)};xt.connect(sp);sp.connect(zg);_cap.sp=sp;_cap.mode="pcm";return!0}return!1},'
        'initMr=()=>{if(_cap.mode!=="none"||typeof MediaRecorder==="undefined")return;const mimes=["audio/webm;codecs=opus","audio/webm","audio/ogg;codecs=opus","audio/mp4"],picked=mimes.find(m=>!MediaRecorder.isTypeSupported||MediaRecorder.isTypeSupported(m))||"";const mr=picked?new MediaRecorder(vt,{mimeType:picked}):new MediaRecorder(vt);_cap.mrMime=mr.mimeType||picked||"audio/webm";_cap.mr=mr;_cap.mode="mr";mr.onstart=()=>{Se=[]};mr.ondataavailable=ev=>{if(ev.data&&ev.data.size>0){if(_cap.mr.state==="recording"&&e(z))Se.push(ev.data);else{_cap.mrPre.push(ev.data);if(_cap.mrPre.length>_cap.mrPreMax)_cap.mrPre.shift()}}};mr.onstop=()=>{yt(!0)}};'
        'if(_e.audioWorklet&&typeof AudioWorkletNode==="function"){'
        'const srcCode="class P extends AudioWorkletProcessor{process(i){const c=i[0]?.[0];if(c&&c.length)this.port.postMessage(new Float32Array(c));return true}}registerProcessor(\'owui-pcm-cap\',P);";'
        'let bUrl=URL.createObjectURL(new Blob([srcCode],{type:"application/javascript"}));'
        '_e.audioWorklet.addModule(bUrl).then(()=>{URL.revokeObjectURL(bUrl);if(!_e||_e.state==="closed"||_cap.src!==xt)return;'
        'const wk=new AudioWorkletNode(_e,"owui-pcm-cap");wk.port.onmessage=ev=>{ev.data&&_pushPcm(ev.data)};xt.connect(wk);wk.connect(zg);_cap.wk=wk;_cap.mode="pcm"}).catch(()=>{try{URL.revokeObjectURL(bUrl)}catch{}initSp()||initMr()})}'
        'else{initSp()||initMr()}'
        'const pt=Qe.frequencyBinCount,Dt=new Uint8Array(pt),Qt=new Uint8Array(Qe.fftSize);let ga=Date.now();'
        '_cap.startVad=()=>{cancelAnimationFrame(_cap.raf);_cap.raf=0;ga=Date.now();r(z,!1);const Mt=()=>{if(!te||!d()||e(xe))return;'
        'const _ab=_auBlk(),_busy=e(D)||_ab||e(_auRes)||e(ee)||((e(_srvBusy)||e(fe))&&!(c()?.voiceInterruption??!1));'
        '_busy?(Qe.maxDecibels=0,Qe.minDecibels=-1):(Qe.minDecibels=Ct,Qe.maxDecibels=-30);'
        'Qe.getByteTimeDomainData(Qt),Qe.getByteFrequencyData(Dt),r(he,Ze(Qt)),'
        '_busy&&r(he,0),'
        '(e(D)||_ab||e(_auRes))&&e(z)&&(r(z,!1),Ie=!1,Se=[],te&&te.state==="recording"&&te.stop()),'
        '!_busy&&_cap.mode!=="none"&&Dt.some(Yt=>Yt>0)&&(te&&te.state!=="recording"&&te.start(),e(z)||(r(z,!0),$e()),ga=Date.now());'
        'if(e(z)&&Date.now()-ga>2e3&&(Ie=!0,te)){te.stop();return}_cap.raf=window.requestAnimationFrame(Mt)};_cap.raf=window.requestAnimationFrame(Mt)};_cap.startVad()}'
    )
    content = _replace_once(content, old_cap, new_cap, "G4 capture pre-roll WAV pipeline")

    # 4. CallOverlay chat event handlers + turn_end listener + Ae/de/Xe speaking flags
    old_cb = (
        '},ye=async vt=>{clearTimeout(_auTmr),_auTmr=null,r(_auRes,!1);const{id:xt}=vt.detail;'
        'ie=!0,Fe!==xt&&(`${xt}`,$e(!1),Fe=xt,ke=!1,Me=new AbortController,r(fe,!0),Xe(xt,Me.signal))},'
        'ge=async vt=>{const{id:xt,content:Qe}=vt.detail;if(Fe===xt){`${xt}${Qe}`;try{pe[xt]===void 0?pe[xt]=[Qe]:pe[xt].push(Qe),ce(Qe)}catch(pt){}}},'
        'Je=async vt=>{clearTimeout(_auTmr),_auTmr=null,r(_auRes,!1);const{id:xt,content:Qe}=vt.detail;st[xt]=!0,ie=!1}'
    )
    new_cb = (
        '},ye=async vt=>{const{id:xt}=vt.detail||{};_auMatchTurn(xt,ue())&&(r(_auRes,!1),_auActiveTurn&&(_auActiveTurn.finishedEarly=!0));'
        'r(_srvBusy,!0),r(_hasSpoken,!1);ie=!0,Fe!==xt&&(`${xt}`,$e(!1),Fe=xt,ke=!1,Me=new AbortController,r(fe,!0),Xe(xt,Me.signal))},'
        'ge=async vt=>{const{id:xt,content:Qe}=vt.detail||{};if(Fe===xt){_auMatchTurn(xt,ue())&&(r(_auRes,!1),_auActiveTurn&&(_auActiveTurn.finishedEarly=!0));'
        'r(_auRes,!1),r(_srvBusy,!1),String(Qe??"").trim()&&r(_hasSpoken,!0);'
        'try{pe[xt]===void 0?pe[xt]=[Qe]:pe[xt].push(Qe),ce(Qe)}catch(pt){}}},'
        'Je=async vt=>{const{id:xt}=vt.detail||{};_auMatchTurn(xt,ue())&&(_auActiveTurn&&(_auActiveTurn.finishedEarly=!0));'
        'r(_auRes,!1),r(_srvBusy,!1),st[xt]=!0,ie=!1},'
        '_onTurnEnd=vt=>{const dt=vt?.detail||{};'
        '(!_auActiveTurn||!dt.id||_auMatchTurn(dt.id,dt.chatId))&&(r(_auRes,!1),_auActiveTurn&&(_auActiveTurn.finishedEarly=!0));'
        'r(_srvBusy,!1),dt.id&&(st[dt.id]=!0),'
        '["error","cancel","stop","inactive","sync_idle"].includes(dt.reason)&&(ie=!1,r(ee,!1),r(_hasSpoken,!1),(!dt.id||dt.id===Fe||dt.reason==="sync_idle")&&$e(!1))}'
    )
    content = _replace_once(content, old_cb, new_cb, "G4 chat callbacks & _onTurnEnd")

    old_ys = (
        'return lt(),j().addEventListener("chat:start",ye),j().addEventListener("chat",ge),j().addEventListener("chat:finish",Je),'
        'document.addEventListener("keydown",ht),async()=>{await $e(),Ue(),j().removeEventListener("chat:start",ye),j().removeEventListener("chat",ge),j().removeEventListener("chat:finish",Je),'
        'document.removeEventListener("keydown",ht),Me.abort(),await $a(),await $e(),await yt(!1),await ut()}}),'
        'gn(async()=>{_auClr();window.__cleanupSpeechCoachUI?.();if(me()){document.removeEventListener("keydown",ht);return}'
        'r(xe,!0),Le(),Y?.disconnect(),Ve?.disconnect(),ae?.close(),await $e(),await yt(!1),await ut(),await Ue(),'
        'j().removeEventListener("chat:start",ye),j().removeEventListener("chat",ge),j().removeEventListener("chat:finish",Je),'
        'document.removeEventListener("keydown",ht),Me.abort(),await $a(),await $e()})'
    )
    new_ys = (
        'return lt(),j().addEventListener("chat:start",ye),j().addEventListener("chat",ge),j().addEventListener("chat:finish",Je),j().addEventListener("chat:turn_end",_onTurnEnd),'
        'document.addEventListener("keydown",ht),async()=>{await $e(),Ue(),j().removeEventListener("chat:start",ye),j().removeEventListener("chat",ge),j().removeEventListener("chat:finish",Je),j().removeEventListener("chat:turn_end",_onTurnEnd),'
        'document.removeEventListener("keydown",ht),Me.abort(),await $a(),await $e(),await yt(!1),await ut()}}),'
        'gn(async()=>{_auClr();window.__cleanupSpeechCoachUI?.();if(me()){document.removeEventListener("keydown",ht);return}'
        'r(xe,!0),Le(),Y?.disconnect(),Ve?.disconnect(),ae?.close(),await $e(),await yt(!1),await ut(),await Ue(),'
        'j().removeEventListener("chat:start",ye),j().removeEventListener("chat",ge),j().removeEventListener("chat:finish",Je),j().removeEventListener("chat:turn_end",_onTurnEnd),'
        'document.removeEventListener("keydown",ht),Me.abort(),await $a(),await $e()})'
    )
    content = _replace_once(content, old_ys, new_ys, "G4 turn_end listener mount/unmount")

    old_au_watch = (
        'J(()=>Boolean(_auCur()),()=>{_auCur()&&(clearTimeout(_auTmr),_auTmr=null,r(_auRes,!1),e(z)&&(r(z,!1),Ie=!1,Se=[],te&&te.state==="recording"&&te.stop()))})'
    )
    new_au_watch = (
        'J(()=>c()?.audio?.stt?.language,()=>{r(_sttLocal,_sttNorm(c()?.audio?.stt?.language))}),'
        'J(()=>Boolean(_auCur()),()=>{_auCur()&&(_auActiveTurn&&(_auActiveTurn.finishedEarly=!0),r(_auRes,!1),r(_srvBusy,!1),e(z)&&(r(z,!1),Ie=!1,Se=[],te&&te.state==="recording"&&te.stop()))})'
    )
    content = _replace_once(content, old_au_watch, new_au_watch, "G4 _auCur watch + stt sync")

    # 5. Update status evaluation & inject _sttSlot inside CallOverlay template bindings
    old_slots = (
        'x(Vt,ot=>{h(me()),t(()=>me()?.connecting)?ot(et):(h(me()),t(()=>me()?.approval)?ot(Da,1):_auCur()?ot(_auSt,5):'
        'e(ee)||e(_auSub)||e(_auRes)?ot(wt,2):e(D)?ot(Gt,3):e(fe)?ot(Ht,4):ot(sa,-1))})}'
        's(Ft),s(kt);var _auSlot=i(kt,2);{var _auRender=ot=>{var bt=_auCardWrap(),jt=n(bt);'
        'Un(jt,()=>(h(_auCur()),e(_auKey),t(()=>`${_auCur()?.id??""}:${e(_auKey)}`)),wa=>{'
        'My(wa,{get show(){return Boolean(_auCur()?.show)},get questions(){return _auCur()?.questions??[]},'
        'get allowOther(){return _auCur()?.allowOther??!0},get timeoutMs(){return _auCur()?.timeoutMs??null},'
        '$$events:{confirm:ya=>{_auRun("confirm",ya.detail)},cancel:()=>{_auRun("cancel")}}})}),s(bt),l(ot,bt)};'
        'x(_auSlot,ot=>{_auCur()&&ot(_auRender)})}var oa=i(_auSlot,2)'
    )
    new_slots = (
        'x(Vt,ot=>{h(me()),t(()=>me()?.connecting)?ot(et):(h(me()),t(()=>me()?.approval)?ot(Da,1):_auCur()?ot(_auSt,5):'
        'e(ee)||e(_auSub)||e(_auRes)||e(_srvBusy)||(e(fe)&&!e(_hasSpoken))?ot(wt,2):e(D)?ot(Gt,3):e(fe)?ot(Ht,4):ot(sa,-1))})}'
        's(Ft),s(kt);var _auSlot=i(kt,2);{var _auRender=ot=>{var bt=_auCardWrap(),jt=n(bt);'
        'Un(jt,()=>(h(_auCur()),e(_auKey),t(()=>`${_auCur()?.id??""}:${e(_auKey)}`)),wa=>{'
        'My(wa,{get show(){return Boolean(_auCur()?.show)},get questions(){return _auCur()?.questions??[]},'
        'get allowOther(){return _auCur()?.allowOther??!0},get timeoutMs(){return _auCur()?.timeoutMs??null},'
        '$$events:{confirm:ya=>{_auRun("confirm",ya.detail)},cancel:()=>{_auRun("cancel")}}})}),s(bt),l(ot,bt)};'
        'x(_auSlot,ot=>{_auCur()&&ot(_auRender)})}'
        'var _sttSlot=i(_auSlot,2);{var _sttRender=ot=>{var bt=_sttWrap(),_sel=bt.querySelector("select");'
        'if(_sel&&_sel.options.length===0){for(const[v0,l0]of _STT_LANGS){const op=document.createElement("option");op.value=v0;op.textContent=l0;_sel.appendChild(op)}}'
        '_sel&&S("change",_sel,()=>{_setSttLang(_sel.value)});'
        'f(()=>{if(_sel){const lv=_sttNorm(e(_sttLocal));if(_sel.value!==lv)_sel.value=lv}});'
        'l(ot,bt)};x(_sttSlot,ot=>{!me()&&ot(_sttRender)})}'
        'var oa=i(_sttSlot,2)'
    )
    content = _replace_once(content, old_slots, new_slots, "G4 status + _sttSlot")

    # Ensure $e resets _hasSpoken
    old_stop_call = 'r(fe,!1),Le(),$();'
    new_stop_call = 'r(fe,!1),r(_hasSpoken,!1),Le(),$();'
    content = _replace_once(content, old_stop_call, new_stop_call, "G4 $e reset _hasSpoken")

    # 6. Chat handler (Do) defensive chat binding + ask_user cancel/error termination + Mc persistent new-chat pre-creation
    old_do_early = (
        '!st()&&!a()&&_.chat_id&&e(we).messages[_.message_id]&&Ee.set(_.chat_id);'
        'const Ce=_?.data?.type,Ge=_?.data?.data;'
        'if(Ce==="request:interaction:done"){or&&or===Ge?.interaction_id&&(r(ot,!1),or=null),r(Sa,e(Sa).filter(Pe=>Pe.id!==Ge?.interaction_id));return}'
        'if(Ce==="request:user_input"||Ce==="request:elicitation"||Ce==="confirmation"&&Ge?.tool_call){if(!H)return;if(_.chat_id!==a()){!re()&&!W().has(_.chat_id)&&H({status:"cancelled",answers:{}});return}'
        'if(Ge?.tool_call&&ao(_.chat_id)&&Cr==="full"){H(!0);return}'
        'r(Sa,[...e(Sa),{id:Ge?.interaction_id??Tn(),messageId:_.message_id,type:Ce,data:Ge,callback:H}]);return}'
        'if(_.chat_id===a()){'
    )
    new_do_early = (
        'const _evChatId=a()||(!re()&&_.chat_id&&e(we).messages[_.message_id]?_.chat_id:"");'
        '!st()&&!a()&&_evChatId&&Ee.set(_evChatId);'
        'const Ce=_?.data?.type,Ge=_?.data?.data;'
        'if(Ce==="request:interaction:done"){or&&or===Ge?.interaction_id&&(r(ot,!1),or=null),r(Sa,e(Sa).filter(Pe=>Pe.id!==Ge?.interaction_id));return}'
        'if(Ce==="request:user_input"||Ce==="request:elicitation"||Ce==="confirmation"&&Ge?.tool_call){if(!H)return;if(_.chat_id!==_evChatId&&_.chat_id!==a()){!re()&&!W().has(_.chat_id)&&H({status:"cancelled",answers:{}});return}'
        'if(Ge?.tool_call&&ao(_.chat_id)&&Cr==="full"){H(!0);return}'
        'r(Sa,[...e(Sa),{id:Ge?.interaction_id??Tn(),messageId:_.message_id,type:Ce,data:Ge,callback:H}]);return}'
        'if(_.chat_id===a()||_.chat_id===_evChatId){'
    )
    content = _replace_once(content, old_do_early, new_do_early, "Chat Do early event binding")

    old_do_tasks_err = (
        'else if(Pe==="chat:active")mt?.active||(r(as,null),a()&&!N()&&si(_?.message_id??null)&&(await es(),dt=e(we).messages[_.message_id]),a()&&!N()&&Uo(a()));'
        'else if(Pe==="response:completion"||Pe==="chat:completion")Pe==="response:completion"?Zr(mt,dt):await zr(mt,dt,_.chat_id,_.shared),Vn();'
        'else if(Pe==="chat:tasks:cancel"){for(const At of e(Sa))At.messageId===_.message_id&&ir(At,{status:"cancelled",answers:{}});if(dt.bridgeCancelled=!0,ba.get(_.message_id)?.(),mt?.output&&(dt.output=mt.output),!_.shared&&_.message_id===e(we).currentId){r(as,null);for(const At of e(we).messages[dt.parentId].childrenIds)Na(we,e(we).messages[At].done=!0);dt.done=!0,await As(a())}else dt.done=!0}'
        'else if(Pe==="chat:message:delta"||Pe==="message")dt.content+=mt.content;'
        'else if(Pe==="chat:message"||Pe==="replace")dt.content=mt.content;'
        'else if(Pe==="chat:message:voice")dt.meta={...dt.meta,voice:mt.voice};'
        'else if(Pe==="chat:message:files"||Pe==="files")dt.files=ao(_.chat_id)?[...dt.files??[],...mt.files]:mt.files;'
        'else if(Pe==="chat:message:tasks")r(ss,mt.tasks);'
        'else if(Pe==="chat:message:embeds"||Pe==="embeds")dt.embeds=mt.embeds,await $a(),setTimeout(()=>{const At=document.getElementById(`${_.message_id}-embeds-container`);At&&At.scrollIntoView({behavior:"smooth",block:"center"})},100);'
        'else if(Pe==="chat:message:error"){const At=dt.done;_.shared?(dt.error=mt.error,dt.done=!0):Ec(mt.error,dt),!_.shared&&!At&&_.message_id===e(we).currentId&&await As(_.chat_id)}'
    )
    new_do_tasks_err = (
        'else if(Pe==="chat:active")mt?.active||(r(as,null),a()&&!N()&&si(_?.message_id??null)&&(await es(),dt=e(we).messages[_.message_id]),a()&&!N()&&Uo(a()),!e(as)?.length&&Fa.dispatchEvent(new CustomEvent("chat:turn_end",{detail:{id:_?.message_id??null,chatId:_.chat_id,reason:"inactive"}})));'
        'else if(Pe==="response:completion"||Pe==="chat:completion")Pe==="response:completion"?Zr(mt,dt):await zr(mt,dt,_.chat_id,_.shared),Vn();'
        'else if(Pe==="chat:tasks:cancel"){for(const At of e(Sa))At.messageId===_.message_id&&ir(At,{status:"cancelled",answers:{}});if(dt.bridgeCancelled=!0,ba.get(_.message_id)?.(),mt?.output&&(dt.output=mt.output),!_.shared&&_.message_id===e(we).currentId){r(as,null);for(const At of e(we).messages[dt.parentId].childrenIds)Na(we,e(we).messages[At].done=!0);dt.done=!0,await As(a())}else dt.done=!0;Fa.dispatchEvent(new CustomEvent("chat:turn_end",{detail:{id:_.message_id,chatId:_.chat_id,reason:"cancel"}}))}'
        'else if(Pe==="chat:message:delta"||Pe==="message")dt.content+=mt.content;'
        'else if(Pe==="chat:message"||Pe==="replace")dt.content=mt.content;'
        'else if(Pe==="chat:message:voice")dt.meta={...dt.meta,voice:mt.voice};'
        'else if(Pe==="chat:message:files"||Pe==="files")dt.files=ao(_.chat_id)?[...dt.files??[],...mt.files]:mt.files;'
        'else if(Pe==="chat:message:tasks")r(ss,mt.tasks);'
        'else if(Pe==="chat:message:embeds"||Pe==="embeds")dt.embeds=mt.embeds,await $a(),setTimeout(()=>{const At=document.getElementById(`${_.message_id}-embeds-container`);At&&At.scrollIntoView({behavior:"smooth",block:"center"})},100);'
        'else if(Pe==="chat:message:error"){const At=dt.done;_.shared?(dt.error=mt.error,dt.done=!0):Ec(mt.error,dt),!_.shared&&!At&&_.message_id===e(we).currentId&&await As(_.chat_id);Fa.dispatchEvent(new CustomEvent("chat:turn_end",{detail:{id:_.message_id,chatId:_.chat_id,reason:"error"}}))}'
    )
    content = _replace_once(content, old_do_tasks_err, new_do_tasks_err, "Chat Do turn_end dispatch")

    old_wi = (
        ',wi=async()=>{if(Go(),!a()||!ue()?.id)return;if(ao(a())){const Ce=a();try{const Ge=await cg(localStorage.token,Ce,ue().id);if(a()!==Ce)return;r(as,Ge.task_ids.length?Ge.task_ids:null);for(const Pe of Ge.streams){const dt=e(we).messages[Pe.message_id];dt&&!dt.done&&(dt.output=Pe.output)}if(!e(as))for(const Pe of Object.values(e(we).messages))Pe.role==="assistant"&&!Pe.done&&(Pe.done=!0,Pe.error={content:b().t("Connection lost. Please retry.")});r(we,e(we))}catch(Ge){Nt.error(qv(Ge))}return}Qn="",sl(ue(),a(),N());const _=a(),H=await ug(localStorage.token,_).catch(()=>null);a()!==_||!H||(r(as,H.task_ids?.length?H.task_ids:null),!e(as)&&si()&&await es()&&a()===_&&await As(_))'
    )
    new_wi = (
        ',wi=async()=>{if(Go(),!a()||!ue()?.id)return;if(ao(a())){const Ce=a();try{const Ge=await cg(localStorage.token,Ce,ue().id);if(a()!==Ce)return;r(as,Ge.task_ids.length?Ge.task_ids:null);for(const Pe of Ge.streams){const dt=e(we).messages[Pe.message_id];dt&&!dt.done&&(dt.output=Pe.output)}if(!e(as)){for(const Pe of Object.values(e(we).messages))Pe.role==="assistant"&&!Pe.done&&(Pe.done=!0,Pe.error={content:b().t("Connection lost. Please retry.")});Fa.dispatchEvent(new CustomEvent("chat:turn_end",{detail:{id:e(we)?.currentId??null,chatId:Ce,reason:"sync_idle"}}))}r(we,e(we))}catch(Ge){Nt.error(qv(Ge))}return}Qn="",sl(ue(),a(),N());const _=a(),H=await ug(localStorage.token,_).catch(()=>null);a()!==_||!H||(r(as,H.task_ids?.length?H.task_ids:null),!e(as)&&(si()&&await es()&&a()===_&&await As(_),Fa.dispatchEvent(new CustomEvent("chat:turn_end",{detail:{id:e(we)?.currentId??null,chatId:_,reason:"sync_idle"}}))))'
    )
    content = _replace_once(content, old_wi, new_wi, "Chat wi reconnect turn_end")

    old_zr_err = 'if(H.error){e(_t)?.update(),await As(Ce);return}'
    new_zr_err = 'if(H.error){e(_t)?.update(),Fa.dispatchEvent(new CustomEvent("chat:turn_end",{detail:{id:H.id,chatId:Ce,reason:"error"}})),await As(Ce);return}'
    content = _replace_once(content, old_zr_err, new_zr_err, "Chat zr error turn_end")

    old_stop = (
        'if(r(as,null),Ce?.parentId&&e(we).messages[Ce.parentId])for(const dt of e(we).messages[Ce.parentId].childrenIds)Na(we,e(we).messages[dt].done=!0);xs()&&Ar()}'
    )
    new_stop = (
        'if(r(as,null),Ce?.parentId&&e(we).messages[Ce.parentId])for(const dt of e(we).messages[Ce.parentId].childrenIds)Na(we,e(we).messages[dt].done=!0);Fa.dispatchEvent(new CustomEvent("chat:turn_end",{detail:{id:H??null,chatId:a()||null,reason:"stop"}}));xs()&&Ar()}'
    )
    content = _replace_once(content, old_stop, new_stop, "Chat $i stop turn_end")

    old_mc = '!Ce&&(st()||Pe?.currentDirectory||e(Os)?.hasTerminalTabs()||Qa(Ge))&&(Ce=await Pl(_))'
    new_mc = '!Ce&&(!N()&&!re()||st()||Pe?.currentDirectory||e(Os)?.hasTerminalTabs()||Qa(Ge))&&(Ce=await Pl(_))'
    content = _replace_once(content, old_mc, new_mc, "Chat Mc pre-create persistent new chat")

    old_bg_tasks = (
        'background_tasks:{...!N()&&(!Pe||(va?.parentId??null)===null&&zn(Ce,Ge).length===2||e(ms)&&va?.parentId===e(ms))'
        '?{title_generation:c()?.title?.auto??!0,tags_generation:c()?.autoTags??!0}:{},follow_up_generation:c()?.autoFollowUps??!0}'
    )
    new_bg_tasks = (
        'background_tasks:{...!N()&&(!Pe||(va?.parentId??null)===null&&zn(Ce,Ge).length===2||e(ms)&&va?.parentId===e(ms)'
        '||!C()||C()==="New Chat"||C()===b().t("New Chat"))'
        '?{title_generation:c()?.title?.auto??!0,tags_generation:c()?.autoTags??!0}:{},follow_up_generation:c()?.autoFollowUps??!0}'
    )
    content = _replace_once(content, old_bg_tasks, new_bg_tasks, "Chat Qu untitled chat title_generation recovery")

    old_res = 'return Gr(Pe),{ok:!0,resumed:Boolean((Pe?.task_ids?.length??0)>0||Pe?.task_id)}}'
    new_res = 'return Gr(Pe),{ok:!0,resumed:Boolean((Pe?.task_ids?.length??0)>0||Pe?.task_id),messageId:_,chatId:a()||null}}'
    content = _replace_once(content, old_res, new_res, "Chat _auResolve turn metadata")

    old_tsaved = (
        'r(T,_ap?{id:`${_ap.message.id}:${_ap.call.call_id||_ap.call.id}`,mode:"saved",show:!0,questions:Array.isArray(_ap.args?.questions)?_ap.args.questions:[],allowOther:_ap.args?.allow_other!==!1,timeoutMs:null,'
        'onConfirm:_=>Rr(_ap.message.id,_ap.call.call_id||_ap.call.id,_?.answers??{},!1),onCancel:()=>Mr(_ap.message.id,_ap.call.call_id||_ap.call.id)}:null)'
    )
    new_tsaved = (
        'r(T,_ap?{id:`${_ap.message.id}:${_ap.call.call_id||_ap.call.id}`,messageId:_ap.message.id,chatId:a()||null,mode:"saved",show:!0,questions:Array.isArray(_ap.args?.questions)?_ap.args.questions:[],allowOther:_ap.args?.allow_other!==!1,timeoutMs:null,'
        'onConfirm:_=>Rr(_ap.message.id,_ap.call.call_id||_ap.call.id,_?.answers??{},!1),onCancel:()=>Mr(_ap.message.id,_ap.call.call_id||_ap.call.id)}:null)'
    )
    content = _replace_once(content, old_tsaved, new_tsaved, "Chat T saved askUser metadata")

    old_qsocket = (
        'r(le,(_=>({id:_?.id,mode:"socket",show:_?.type==="request:user_input",questions:_?.data?.questions??[],allowOther:_?.data?.allow_other??!0,timeoutMs:_?.data?.timeout_ms??null,'
        'onConfirm:H=>Boolean(_&&ir(_,H)),onCancel:()=>Boolean(_&&ir(_,{status:"cancelled",answers:{}}))}))(e(q)))'
    )
    new_qsocket = (
        'r(le,(_=>({id:_?.id,messageId:_?.messageId??null,chatId:a()||null,mode:"socket",show:_?.type==="request:user_input",questions:_?.data?.questions??[],allowOther:_?.data?.allow_other??!0,timeoutMs:_?.data?.timeout_ms??null,'
        'onConfirm:H=>({ok:Boolean(_&&ir(_,H)),resumed:Boolean(_),messageId:_?.messageId??null,chatId:a()||null}),'
        'onCancel:()=>({ok:Boolean(_&&ir(_,{status:"cancelled",answers:{}})),resumed:Boolean(_),messageId:_?.messageId??null,chatId:a()||null})}))(e(q)))'
    )
    content = _replace_once(content, old_qsocket, new_qsocket, "Chat le socket askUser correlation")

    return content


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pos_path", nargs="?", type=Path, default=None)
    parser.add_argument("--path", type=Path, default=None)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    target_path = args.path or args.pos_path or DEFAULT_PATH

    content = target_path.read_text(encoding="utf-8")
    patched = apply_voice_fixes_patch(content)
    if not args.check and patched != content:
        target_path.write_text(patched, encoding="utf-8")
        print(f"Patched {target_path} cleanly ({len(patched)} bytes).")
    else:
        print(f"Checked/already patched: {target_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
