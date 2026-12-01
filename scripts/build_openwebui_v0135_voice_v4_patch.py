#!/usr/bin/env python3
"""
Deterministic, idempotent builder for Open WebUI v0.13.5 B1EqPYAs.js Voice Mode v4 patch.

Fixes Standard Voice lifecycle recovery & capture reliability, adds anti-aliased 48k->16k PCM
decimation, adds STT/TTS Enforce checkboxes + TTS Language selector + one-click Sync button
to both Standard (G4) and Realtime (t3) CallOverlay UIs, and adds Nepali (ne) support.
"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

DEFAULT_PATH = (
    Path(__file__).resolve().parent.parent / "patches" / "v0.13.5" / "B1EqPYAs.js"
)
PATCH_MARKER = "/*OWUI_VOICE_V4*/"
LANGS_LIST = (
    '[["","Auto"],["en","English"],["hi","Hindi"],["ne","Nepali"],'
    '["es","Spanish"],["fr","French"],["de","German"],["it","Italian"],'
    '["pt","Portuguese"],["ru","Russian"],["ja","Japanese"],["ko","Korean"],'
    '["zh","Chinese"],["ar","Arabic"],["bn","Bengali"],["ur","Urdu"],'
    '["tr","Turkish"],["nl","Dutch"],["pl","Polish"],["sv","Swedish"],'
    '["uk","Ukrainian"],["vi","Vietnamese"]]'
)


def _replace_once(content: str, target: str, replacement: str, label: str) -> str:
    cnt = content.count(target)
    if cnt != 1:
        raise RuntimeError(f"Expected 1 match for {label!r}, found {cnt}")
    return content.replace(target, replacement, 1)


def apply_voice_v4_patch(content: str) -> str:
    if PATCH_MARKER in content:
        return content

    # 1. C2 Realtime Bridge auth + live STT/TTS language + Enforce setters + Live Captions
    old_c2_props = 'inputLevel=0;outputLevel=0;error="";animationPlayer;'
    new_c2_props = 'inputLevel=0;outputLevel=0;error="";captionRole="";captionText="";animationPlayer;'
    content = _replace_once(content, old_c2_props, new_c2_props, "C2 caption properties")

    old_c2_reset = 'this.error="",this.connecting=!0,this.askUser=null,this.sessionMessageIds.clear(),this.chatContext="",this.options.change();'
    new_c2_reset = 'this.error="",this.captionRole="",this.captionText="",this.connecting=!0,this.askUser=null,this.sessionMessageIds.clear(),this.chatContext="",this.options.change();'
    content = _replace_once(content, old_c2_reset, new_c2_reset, "C2 reset captions on connect")

    old_c2_speech_start = 'if(a==="input_audio_buffer.speech_started"){if(this.muted)return;this.receivingSpeech=o.item_id,this.userSpeaking=!this.muted,this.audio?.port.postMessage({type:"pause",paused:!0})}'
    new_c2_speech_start = 'if(a==="input_audio_buffer.speech_started"){if(this.muted)return;if(this.captionRole==="Assistant"){this.captionRole="",this.captionText="",this.options.change()}this.receivingSpeech=o.item_id,this.userSpeaking=!this.muted,this.audio?.port.postMessage({type:"pause",paused:!0})}'
    content = _replace_once(content, old_c2_speech_start, new_c2_speech_start, "C2 clear old assistant caption on speech_started")

    old_c2_user_stt = 'if(c&&this.stopSpeaking(),this.receivingSpeech||this.audio?.port.postMessage({type:"pause",paused:!1}),!c)'
    new_c2_user_stt = 'if(c){this.stopSpeaking();this.captionRole="You";this.captionText=c;this.options.change()}this.receivingSpeech||this.audio?.port.postMessage({type:"pause",paused:!1});if(!c)'
    content = _replace_once(content, old_c2_user_stt, new_c2_user_stt, "C2 set user speech caption")

    old_c2_asst_delta = (
        '}else if(a==="response.output_audio_transcript.delta"){const d=this.responses.get(o.response_id);d&&d.speech.set(o.item_id,(d.speech.get(o.item_id)??"")+o.delta)}'
        'else if(a==="response.output_audio_transcript.done")this.responses.get(o.response_id)?.speech.set(o.item_id,o.transcript);'
    )
    new_c2_asst_delta = (
        '}else if(a==="response.output_audio_transcript.delta"){const d=this.responses.get(o.response_id);const nt=(d?.speech.get(o.item_id)??"")+o.delta;d&&d.speech.set(o.item_id,nt);if(nt.trim()){this.captionRole="Assistant";this.captionText=nt;this.options.change()}}'
        'else if(a==="response.output_audio_transcript.done"){this.responses.get(o.response_id)?.speech.set(o.item_id,o.transcript);if(String(o.transcript||"").trim()){this.captionRole="Assistant";this.captionText=o.transcript;this.options.change()}}'
    )
    content = _replace_once(content, old_c2_asst_delta, new_c2_asst_delta, "C2 assistant live transcript captions")

    old_c2_auth = (
        'stt_language:d.sttLanguage||"auto",capabilities:["ask_user"],ask_user:!0'
    )
    new_c2_auth = (
        'stt_language:d.sttLanguage||"auto",stt_enforce:Boolean(d.sttEnforce),'
        'tts_language:d.ttsLanguage||"auto",tts_enforce:Boolean(d.ttsEnforce),'
        'capabilities:["ask_user"],ask_user:!0'
    )
    content = _replace_once(content, old_c2_auth, new_c2_auth, "C2 auth stt/tts enforce")

    old_c2_set = 'setSttLanguage(o){if(this.connected)this.send({type:"bridge.stt_language",language:o||"auto"})}'
    new_c2_set = (
        'setSttLanguage(o,e0){if(this.connected)this.send({type:"bridge.stt_language",language:o||"auto",...(e0!==void 0?{enforce:Boolean(e0)}:{})})}'
        'setTtsLanguage(o,e0){if(this.connected)this.send({type:"bridge.tts_language",language:o||"auto",...(e0!==void 0?{enforce:Boolean(e0)}:{})})}'
    )
    content = _replace_once(content, old_c2_set, new_c2_set, "C2 setSttLanguage + setTtsLanguage")

    # 2. G4 CallOverlay UI template + STT/TTS/Enforce/Sync signals & setters + Nepali
    old_stt_wrap = (
        '_sttWrap=v(\'<div class="z-10 flex items-center justify-center">'
        '<label class="inline-flex items-center gap-1.5 rounded-full bg-base-50/90 dark:bg-base-900/90 border border-base-200/70 dark:border-base-800 px-3 py-1 text-xs text-base-700 dark:text-base-200">'
        '<span class="opacity-70">STT</span>'
        '<select aria-label="Speech recognition language" data-testid="call-stt-language" class="bg-transparent text-xs font-medium outline-none cursor-pointer"></select>'
        '</label></div>\')'
    )
    new_stt_wrap = (
        f'{PATCH_MARKER}_sttWrap=v(\'<div class="z-10 flex flex-col items-center gap-2 w-full px-2">'
        '<div data-testid="call-live-captions" aria-live="polite" class="hidden max-w-md w-full px-3.5 py-2 rounded-2xl bg-base-950/75 dark:bg-base-900/90 text-white backdrop-blur-md border border-white/10 shadow-sm text-center text-sm leading-snug">'
        '<div data-testid="call-caption-role" class="text-[10px] uppercase tracking-wider font-semibold opacity-75 mb-0.5"></div>'
        '<div data-testid="call-caption-text" class="line-clamp-3 break-words"></div>'
        '</div>'
        '<div class="flex flex-wrap items-center justify-center gap-1.5">'
        '<div class="inline-flex items-center gap-1.5 rounded-full bg-base-50/90 dark:bg-base-900/90 border border-base-200/70 dark:border-base-800 px-2.5 py-1 text-xs text-base-700 dark:text-base-200">'
        '<span class="opacity-70">STT</span>'
        '<select aria-label="Speech recognition language" data-testid="call-stt-language" class="bg-transparent text-xs font-medium outline-none cursor-pointer"></select>'
        '<label data-testid="call-stt-enforce-wrap" class="inline-flex items-center gap-1 pl-1.5 border-l border-base-200/70 dark:border-base-700/70 text-[11px] select-none cursor-pointer">'
        '<input type="checkbox" data-testid="call-stt-enforce" aria-label="Enforce STT language" class="rounded accent-blue-600 cursor-pointer" />'
        '<span>Enforce</span></label></div>'
        '<button type="button" data-testid="call-lang-sync" aria-label="Sync STT and TTS language" title="Sync STT & TTS language" '
        'class="inline-flex items-center gap-1 rounded-full bg-base-50/90 dark:bg-base-900/90 border border-base-200/70 dark:border-base-800 px-2.5 py-1 text-xs font-medium text-base-700 dark:text-base-200 hover:bg-base-100 dark:hover:bg-base-800 transition cursor-pointer">'
        '⇄ Sync</button>'
        '<div class="inline-flex items-center gap-1.5 rounded-full bg-base-50/90 dark:bg-base-900/90 border border-base-200/70 dark:border-base-800 px-2.5 py-1 text-xs text-base-700 dark:text-base-200">'
        '<span class="opacity-70">TTS</span>'
        '<select aria-label="Text to speech language" data-testid="call-tts-language" class="bg-transparent text-xs font-medium outline-none cursor-pointer"></select>'
        '<label data-testid="call-tts-enforce-wrap" class="inline-flex items-center gap-1 pl-1.5 border-l border-base-200/70 dark:border-base-700/70 text-[11px] select-none cursor-pointer">'
        '<input type="checkbox" data-testid="call-tts-enforce" aria-label="Enforce TTS language" class="rounded accent-blue-600 cursor-pointer" />'
        '<span>Enforce</span></label></div></div></div>\')'
    )
    content = _replace_once(content, old_stt_wrap, new_stt_wrap, "G4 _sttWrap controls")

    old_stt_langs = (
        '_STT_LANGS=[["","Auto"],["en","English"],["hi","Hindi"],["es","Spanish"],["fr","French"],["de","German"],'
        '["it","Italian"],["pt","Portuguese"],["ru","Russian"],["ja","Japanese"],["ko","Korean"],["zh","Chinese"],'
        '["ar","Arabic"],["bn","Bengali"],["ur","Urdu"],["tr","Turkish"],["nl","Dutch"],["pl","Polish"],'
        '["sv","Swedish"],["uk","Ukrainian"],["vi","Vietnamese"]],'
        '_sttNorm=v=>{const s=String(v??"").trim().toLowerCase();return!s||s==="auto"||s==="detect"||s==="automatic"?"":s};'
        'let _auPrevChat=ue(),_auSeq=0,_auActiveTurn=null,_auVoiceEpoch=0,_auLastPromptId="",_auPromptCtrl=null,_auListenAfterMs=0,_auQIdx=0,_auRetries=0,_auAnswers={};'
        'const _srvBusy=u(!1),_hasSpoken=u(!1),_auVoiceSt=u("idle"),_auAnsStt=u(!1),_rtAu=u(null),'
        '_sttLocal=u(_sttNorm(c()?.audio?.stt?.language)),'
        '_setSttLang=async v=>{const next=_sttNorm(v);r(_sttLocal,next);me()?.setSttLanguage?.(next||"auto");'
        'const cur=c()||{},curA=cur.audio||{},nextA={...curA,stt:{...(curA.stt||{}),language:next}};Bn.set({...cur,audio:nextA});'
        'if(typeof window<"u")window.__owuiSyncCoachLangFromStt?.(next);'
        'if(localStorage?.token){try{await ic(localStorage.token,{ui:{audio:nextA}})}catch(err){Nt.error(String(err))}}},'
    )
    new_stt_langs = (
        f'_STT_LANGS={LANGS_LIST},_TTS_LANGS=_STT_LANGS,'
        '_sttNorm=v=>{const s=String(v??"").trim().toLowerCase();return!s||s==="auto"||s==="detect"||s==="automatic"?"":s};'
        'let _auPrevChat=ue(),_auSeq=0,_auActiveTurn=null,_auVoiceEpoch=0,_auLastPromptId="",_auPromptCtrl=null,_auListenAfterMs=0,_auQIdx=0,_auRetries=0,_auAnswers={},_srvBusySince=0,_acResTs=0;'
        'const _srvBusy=u(!1),_hasSpoken=u(!1),_auVoiceSt=u("idle"),_auAnsStt=u(!1),_rtAu=u(null),'
        '_capRole=u(""),_capText=u(""),_setCap=(rl0,tx0)=>{r(_capRole,rl0||"");r(_capText,String(tx0||"").trim())},'
        '_sttLocal=u(_sttNorm(c()?.audio?.stt?.language)),'
        '_sttEnforce=u(Boolean(c()?.audio?.stt?.enforceLanguage)),'
        '_ttsLocal=u(_sttNorm(c()?.audio?.tts?.language)),'
        '_ttsEnforce=u(Boolean(c()?.audio?.tts?.enforceLanguage)),'
        '_persistAudio=async upd=>{const cur=c()||{},curA=cur.audio||{},nextA={...curA,...(upd.stt?{stt:{...(curA.stt||{}),...upd.stt}}:{}),...(upd.tts?{tts:{...(curA.tts||{}),...upd.tts}}:{})};'
        'Bn.set({...cur,audio:nextA});if(localStorage?.token){try{await ic(localStorage.token,{ui:{audio:nextA}})}catch(err){Nt.error(String(err))}}},'
        '_setSttLang=async v=>{const next=_sttNorm(v);r(_sttLocal,next);me()?.setSttLanguage?.(next||"auto",next?Boolean(e(_sttEnforce)):!1);'
        'if(typeof window<"u")window.__owuiSyncCoachLangFromStt?.(next);await _persistAudio({stt:{language:next}})},'
        '_setSttEnforce=async v0=>{const chk=Boolean(v0);r(_sttEnforce,chk);const sl=_sttNorm(e(_sttLocal));me()?.setSttLanguage?.(sl||"auto",sl?chk:!1);await _persistAudio({stt:{enforceLanguage:chk}})},'
        '_setTtsLang=async v=>{const next=_sttNorm(v);r(_ttsLocal,next);me()?.setTtsLanguage?.(next||"auto",next?Boolean(e(_ttsEnforce)):!1);await _persistAudio({tts:{language:next}})},'
        '_setTtsEnforce=async v0=>{const chk=Boolean(v0);r(_ttsEnforce,chk);const tl=_sttNorm(e(_ttsLocal));me()?.setTtsLanguage?.(tl||"auto",tl?chk:!1);await _persistAudio({tts:{enforceLanguage:chk}})},'
        '_syncSttTtsLang=async()=>{const sL=_sttNorm(e(_sttLocal)),tL=_sttNorm(e(_ttsLocal));if(sL){await _setTtsLang(sL)}else if(tL){await _setSttLang(tL)}},'
    )
    content = _replace_once(content, old_stt_langs, new_stt_langs, "G4 language signals + setters")

    # 3. Anti-aliased 48k -> 16k PCM decimation
    old_dsi16 = (
        '_dsI16=(f32,srcRate)=>{const nIn=f32.length;if(!nIn)return new Int16Array(0);'
        'if(!srcRate||srcRate===_CAP_SR){const o=new Int16Array(nIn);for(let k=0;k<nIn;k++){const v=Math.max(-1,Math.min(1,f32[k]));o[k]=v<0?v*32768:v*32767}return o}'
        'const ratio=srcRate/_CAP_SR,nOut=Math.max(1,Math.floor(nIn/ratio)),o=new Int16Array(nOut);'
        'for(let k=0;k<nOut;k++){const pos=k*ratio,idx=pos|0,fr=pos-idx,s0=f32[idx]||0,s1=f32[Math.min(idx+1,nIn-1)]||s0,v=Math.max(-1,Math.min(1,s0+(s1-s0)*fr));o[k]=v<0?v*32768:v*32767}return o}'
    )
    new_dsi16 = (
        '_dsI16=(f32,srcRate)=>{const nIn=f32.length;if(!nIn)return new Int16Array(0);'
        'if(!srcRate||srcRate===_CAP_SR){const o=new Int16Array(nIn);for(let k=0;k<nIn;k++){const v=Math.max(-1,Math.min(1,f32[k]));o[k]=v<0?v*32768:v*32767}return o}'
        'const ratio=srcRate/_CAP_SR,nOut=Math.max(1,Math.floor(nIn/ratio)),o=new Int16Array(nOut);'
        'for(let k=0;k<nOut;k++){let a0=Math.floor(k*ratio),a1=Math.min(nIn,Math.max(a0+1,Math.floor((k+1)*ratio))),sum=0,cnt=0;'
        'for(let j0=a0;j0<a1;j0++){sum+=f32[j0]||0;cnt+=1}const v=Math.max(-1,Math.min(1,cnt?sum/cnt:0));o[k]=v<0?v*32768:v*32767}return o}'
    )
    content = _replace_once(content, old_dsi16, new_dsi16, "G4 anti-aliased _dsI16")

    # 4. STT request timeout (35s) + enforce_language forwarding + yt() resilient VAD restart
    old_zt_yt = (
        'zt=async vt=>{if(!vt||vt.size<100)return;await $a();const xt=bp(vt,_blobName(vt)),'
        '_scOn=localStorage.getItem("speech_coach_enabled")==="true",'
        '_sttLang=_sttNorm(e(_sttLocal)??c()?.audio?.stt?.language)||void 0,'
        'Qe=await(_scOn&&window.__owuiTranscribeCoach?window.__owuiTranscribeCoach(localStorage.token,xt,_sttLang):im(localStorage.token,xt,_sttLang)).catch(pt=>(Nt.error(`${pt}`),null));'
        'if(Qe&&(Qe.text,Qe.text!=="")){if(_auCur()){if(e(_auSub)||e(_auVoiceSt)==="submitting"||e(_auVoiceSt)==="cancelling_topic")return;await _auHandleVoiceAnswer(Qe.text);return}if(_auBlk())return;'
        'r(_srvBusy,!0),r(_hasSpoken,!1);try{const pt=await U()(window.__owuiFormatCoachPrompt?window.__owuiFormatCoachPrompt(Qe):Qe.text,{_raw:!0});'
        'if(!pt||pt.status==="rejected"||pt.status==="deferred")r(_srvBusy,!1)}catch(err){r(_srvBusy,!1);throw err}}},'
        'yt=async(vt=!0)=>{if(d()&&!e(xe)){const wav=_cap.mode==="pcm"&&Ie?_wavBlob(_cap.segs,_cap.total):null;'
        'const mrChunks=_cap.mode==="mr"&&Ie?Se.slice(0):[];_cap.segs=[];_cap.total=0;Se=[];_cap.rec=!1;'
        'if(Ie){Ie=!1;const payload=wav||(mrChunks.length?new Blob(mrChunks,{type:_cap.mrMime||"audio/webm"}):null);'
        'const _auCanCap=Boolean(_auCur())&&!e(_auSub)&&!e(_auRes)&&!e(_auAnsStt)&&(e(_auVoiceSt)==="listening_answer"||((c()?.voiceInterruption??!1)&&(e(_auVoiceSt)==="speaking_question"||e(_auVoiceSt)==="retrying")));'
        'if(payload&&(!_auBlk()||_auCanCap)){const _auCapTurn=Boolean(_auCur());_auCapTurn?r(_auAnsStt,!0):r(ee,!0);r(P,null);if(B){const pt=it();De([{type:"image",url:pt}])}try{await zt(payload)}finally{_auCapTurn?r(_auAnsStt,!1):r(ee,!1)}}}'
        'vt&&d()&&!e(xe)&&lt()}else{_cap.rec=!1;_cap.segs=[];_cap.total=0;Se=[];te=null;Ue()}},'
    )
    new_zt_yt = (
        '_owuiTranscribeStd=async(tok,file,lang,enf)=>{const fd=new FormData;fd.append("file",file);'
        'if(lang){fd.append("language",lang);if(enf)fd.append("enforce_language","true")}'
        'const ctrl=new AbortController,tid=setTimeout(()=>ctrl.abort(new Error("STT request timed out after 35s")),35e3);'
        'try{const res=await fetch(`${B0}/transcriptions`,{method:"POST",headers:{Accept:"application/json",authorization:`Bearer ${tok}`},body:fd,signal:ctrl.signal});'
        'if(!res.ok){let msg=`HTTP ${res.status}`;try{const j0=await res.json();msg=j0?.detail||msg}catch{}throw msg}return await res.json()}finally{clearTimeout(tid)}},'
        'zt=async vt=>{if(!vt||vt.size<100)return;await $a();const xt=bp(vt,_blobName(vt)),'
        '_scOn=localStorage.getItem("speech_coach_enabled")==="true",'
        '_sttLang=_sttNorm(e(_sttLocal)??c()?.audio?.stt?.language)||void 0,'
        '_sttEnf=Boolean(_sttLang&&(e(_sttEnforce)??c()?.audio?.stt?.enforceLanguage)),'
        'Qe=await(_scOn&&window.__owuiTranscribeCoach?window.__owuiTranscribeCoach(localStorage.token,xt,_sttLang,_sttEnf):_owuiTranscribeStd(localStorage.token,xt,_sttLang,_sttEnf)).catch(pt=>(Nt.error(`${pt}`),null));'
        'if(Qe&&(Qe.text,Qe.text!=="")){_setCap("You",Qe.text);if(_auCur()){if(e(_auSub)||e(_auVoiceSt)==="submitting"||e(_auVoiceSt)==="cancelling_topic")return;await _auHandleVoiceAnswer(Qe.text);return}if(_auBlk())return;'
        'r(_srvBusy,!0),r(_hasSpoken,!1);try{const pt=await U()(window.__owuiFormatCoachPrompt?window.__owuiFormatCoachPrompt(Qe):Qe.text,{_raw:!0});'
        'if(!pt||pt.status!=="submitted")r(_srvBusy,!1)}catch(err){r(_srvBusy,!1);throw err}}},'
        'yt=async(vt=!0)=>{if(d()&&!e(xe)){const wav=_cap.mode==="pcm"&&Ie?_wavBlob(_cap.segs,_cap.total):null;'
        'const mrChunks=_cap.mode==="mr"&&Ie?Se.slice(0):[];_cap.segs=[];_cap.total=0;Se=[];_cap.rec=!1;'
        'if(Ie){Ie=!1;const payload=wav||(mrChunks.length?new Blob(mrChunks,{type:_cap.mrMime||"audio/webm"}):null);'
        'const _auCanCap=Boolean(_auCur())&&!e(_auSub)&&!e(_auRes)&&!e(_auAnsStt)&&(e(_auVoiceSt)==="listening_answer"||((c()?.voiceInterruption??!1)&&(e(_auVoiceSt)==="speaking_question"||e(_auVoiceSt)==="retrying")));'
        'if(payload&&(!_auBlk()||_auCanCap)){const _auCapTurn=Boolean(_auCur());_auCapTurn?r(_auAnsStt,!0):r(ee,!0);r(P,null);if(B){const pt=it();De([{type:"image",url:pt}])}try{await zt(payload)}catch(err){console.error("[OWUI_VOICE_V4] capture/submit error:",err);r(_srvBusy,!1);r(fe,!1)}finally{_auCapTurn?r(_auAnsStt,!1):r(ee,!1)}}}'
        'vt&&d()&&!e(xe)&&lt()}else{_cap.rec=!1;_cap.segs=[];_cap.total=0;Se=[];te=null;Ue()}},'
    )
    content = _replace_once(content, old_zt_yt, new_zt_yt, "G4 zt + yt resilience + enforce")

    # 5. AudioContext resume recovery + busy transition recording cancellation
    old_re_ac = 'const _AC=window.AudioContext||window.webkitAudioContext;_e=new _AC;_cap.boundStreamId=vt.id||_cap.streamId;'
    new_re_ac = 'const _AC=window.AudioContext||window.webkitAudioContext;_e=new _AC;_e.state==="suspended"&&_e.resume().catch(()=>{});_cap.boundStreamId=vt.id||_cap.streamId;'
    content = _replace_once(content, old_re_ac, new_re_ac, "G4 re AudioContext resume")

    old_mt = (
        'const Mt=()=>{if(!te||!d()||e(xe))return;'
        'const _auCanListen=_auListenAllowed(),_ab=_auBlk()&&!_auCanListen,'
        '_busy=e(D)||_ab||e(_auRes)||e(_auSub)||e(_auAnsStt)||(!_auCanListen&&(e(ee)||((e(_srvBusy)||e(fe))&&!(c()?.voiceInterruption??!1))));'
        '_busy?(Qe.maxDecibels=0,Qe.minDecibels=-1):(Qe.minDecibels=Ct,Qe.maxDecibels=-30);'
        'Qe.getByteTimeDomainData(Qt),Qe.getByteFrequencyData(Dt),r(he,Ze(Qt)),_busy&&r(he,0),'
        '(e(D)||_ab||e(_auRes))&&e(z)&&(r(z,!1),Ie=!1,Se=[],te&&te.state==="recording"&&te.stop()),'
    )
    new_mt = (
        'const Mt=()=>{if(!te||!d()||e(xe))return;'
        'if(_e&&_e.state==="suspended"&&Date.now()-_acResTs>1500){_acResTs=Date.now();_e.resume().catch(()=>{})}'
        'const _auCanListen=_auListenAllowed(),_ab=_auBlk()&&!_auCanListen,'
        '_busy=e(D)||_ab||e(_auRes)||e(_auSub)||e(_auAnsStt)||(!_auCanListen&&(e(ee)||((e(_srvBusy)||e(fe))&&!(c()?.voiceInterruption??!1))));'
        '_busy?(Qe.maxDecibels=0,Qe.minDecibels=-1):(Qe.minDecibels=Ct,Qe.maxDecibels=-30);'
        'Qe.getByteTimeDomainData(Qt),Qe.getByteFrequencyData(Dt),r(he,Ze(Qt)),_busy&&r(he,0),'
        '(e(D)||_ab||_busy)&&e(z)&&(r(z,!1),Ie=!1,Se=[],te&&te.state==="recording"&&te.stop()),'
    )
    content = _replace_once(content, old_mt, new_mt, "G4 Mt AudioContext resume + busy cancel")

    old_mt_start = 'te&&te.state!=="recording"&&te.start(),e(z)||(r(z,!0),'
    new_mt_start = 'te&&te.state!=="recording"&&te.start(),e(z)||(e(_capRole)==="Assistant"&&_setCap("",""),r(z,!0),'
    content = _replace_once(content, old_mt_start, new_mt_start, "G4 Mt clear assistant caption on new user speech")

    old_xe_play = '_ttsPlayingMsg=vt;try{if(rec.synthFallback){playRes=await de(rec.text,xt)}else{playRes=await Ae(rec,xt)}}finally{'
    new_xe_play = '_ttsPlayingMsg=vt;_setCap("Assistant",rec.text);try{if(rec.synthFallback){playRes=await de(rec.text,xt)}else{playRes=await Ae(rec,xt)}}finally{'
    content = _replace_once(content, old_xe_play, new_xe_play, "G4 Xe set assistant caption while speaking chunk")

    old_au_speak = 'r(fe,!0),r(_hasSpoken,!0),_syncDbg();try{if(c().audio?.tts?.engine!=="browser-kokoro"'
    new_au_speak = '_setCap("Assistant",txt),r(fe,!0),r(_hasSpoken,!0),_syncDbg();try{if(c().audio?.tts?.engine!=="browser-kokoro"'
    content = _replace_once(content, old_au_speak, new_au_speak, "G4 ask_user spoken prompt caption")

    # 6. Standard TTS _ttsSynthesizeOnce sends TTS language + enforce_language
    old_tts_synth = (
        'const _coachTtsLang=typeof window<"u"?window.__owuiGetCoachTtsLanguage?.():null;'
        'const res=await fetch(`${B0}/speech`,{method:"POST",headers:{Authorization:`Bearer ${localStorage.token}`,"Content-Type":"application/json"},'
        'body:JSON.stringify({input:text,voice:Te(),...(_coachTtsLang?{language:_coachTtsLang}:{})}),signal:sig});'
    )
    new_tts_synth = (
        'const _ttsExp=_sttNorm(e(_ttsLocal)??c()?.audio?.tts?.language),'
        '_coachTtsLang=typeof window<"u"?window.__owuiGetCoachTtsLanguage?.():null,'
        '_ttsLang=_ttsExp||_coachTtsLang||"",'
        '_ttsEnf=Boolean(_ttsExp&&(e(_ttsEnforce)??c()?.audio?.tts?.enforceLanguage));'
        'const res=await fetch(`${B0}/speech`,{method:"POST",headers:{Authorization:`Bearer ${localStorage.token}`,"Content-Type":"application/json"},'
        'body:JSON.stringify({input:text,voice:Te(),...(_ttsLang?{language:_ttsLang}:{}),...(_ttsLang&&_ttsEnf?{enforce_language:!0}:{})}),signal:sig});'
    )
    content = _replace_once(content, old_tts_synth, new_tts_synth, "G4 _ttsSynthesizeOnce language + enforce")

    # 7. _onTurnEnd reconciliation + G4 watchdog + $settings sync
    old_turn_end = (
        '_onTurnEnd=vt=>{const dt=vt?.detail||{};if(dt.chatId&&ue()&&dt.chatId!==ue())return;'
        'if(dt.id&&Fe&&dt.id!==Fe){st[dt.id]=!0;_syncDbg();return}'
        '(!_auActiveTurn||!dt.id||_auMatchTurn(dt.id,dt.chatId))&&(r(_auRes,!1),_auActiveTurn&&(_auActiveTurn.finishedEarly=!0));'
        'r(_srvBusy,!1);const tid=dt.id||Fe;tid&&(st[tid]=!0);'
        'if(["error","cancel","stop"].includes(dt.reason)){ie=!1,r(ee,!1),r(_hasSpoken,!1),(!dt.id||dt.id===Fe)&&$e(!1)}'
        'else if(dt.reason==="inactive"||dt.reason==="sync_idle"){ie=!1,r(ee,!1),!_hasActiveTtsFor(Fe)&&_ttsLoopActive!==Fe&&!_auCur()&&(r(fe,!1),r(_hasSpoken,!1))}_syncDbg()}'
    )
    new_turn_end = (
        '_onTurnEnd=vt=>{const dt=vt?.detail||{};if(dt.chatId&&ue()&&dt.chatId!==ue())return;'
        'const _isSyncEnd=dt.reason==="inactive"||dt.reason==="sync_idle";'
        'if(dt.id&&Fe&&dt.id!==Fe&&!_isSyncEnd){st[dt.id]=!0;_syncDbg();return}'
        'if(dt.id&&Fe&&dt.id!==Fe){st[dt.id]=!0}'
        '(!_auActiveTurn||!dt.id||_auMatchTurn(dt.id,dt.chatId))&&(r(_auRes,!1),_auActiveTurn&&(_auActiveTurn.finishedEarly=!0));'
        'r(_srvBusy,!1);const tid=_isSyncEnd?(Fe||dt.id):(dt.id||Fe);tid&&(st[tid]=!0);'
        'if(["error","cancel","stop"].includes(dt.reason)){ie=!1,r(ee,!1),r(_hasSpoken,!1),(!dt.id||dt.id===Fe)&&$e(!1)}'
        'else if(_isSyncEnd){ie=!1,r(ee,!1),!_hasActiveTtsFor(Fe)&&_ttsLoopActive!==Fe&&!_auCur()&&(r(fe,!1),r(_hasSpoken,!1))}_syncDbg()}'
    )
    content = _replace_once(content, old_turn_end, new_turn_end, "G4 _onTurnEnd sync reconciliation")

    old_ys_mount = (
        'return lt(),j().addEventListener("chat:start",ye),j().addEventListener("chat",ge),j().addEventListener("chat:finish",Je),'
        'j().addEventListener("chat:turn_end",_onTurnEnd),document.addEventListener("keydown",ht),'
        'async()=>{await $e(),Ue(),j().removeEventListener("chat:start",ye),j().removeEventListener("chat",ge),j().removeEventListener("chat:finish",Je),'
        'j().removeEventListener("chat:turn_end",_onTurnEnd),document.removeEventListener("keydown",ht),Me.abort(),await $a(),await $e(),await yt(!1),await ut()}}'
    )
    new_ys_mount = (
        'const _wd=setInterval(()=>{if(!me()&&d()&&!e(xe)&&!ie&&!_auCur()&&!e(ee)&&(e(_srvBusy)||(e(fe)&&_ttsLoopActive!==Fe))&&!_hasActiveTtsFor(Fe)){'
        'if(st[Fe]||!Fe||(_srvBusySince&&Date.now()-_srvBusySince>45e3)){r(_srvBusy,!1);r(fe,!1)}}},2e3);'
        'return lt(),j().addEventListener("chat:start",ye),j().addEventListener("chat",ge),j().addEventListener("chat:finish",Je),'
        'j().addEventListener("chat:turn_end",_onTurnEnd),document.addEventListener("keydown",ht),'
        'async()=>{clearInterval(_wd),await $e(),Ue(),j().removeEventListener("chat:start",ye),j().removeEventListener("chat",ge),j().removeEventListener("chat:finish",Je),'
        'j().removeEventListener("chat:turn_end",_onTurnEnd),document.removeEventListener("keydown",ht),Me.abort(),await $a(),await $e(),await yt(!1),await ut()}}'
    )
    content = _replace_once(content, old_ys_mount, new_ys_mount, "G4 safety watchdog in Ys")

    old_lang_watch = 'J(()=>c()?.audio?.stt?.language,()=>{r(_sttLocal,_sttNorm(c()?.audio?.stt?.language))})'
    new_lang_watch = (
        'J(()=>e(_srvBusy),()=>{_srvBusySince=e(_srvBusy)?Date.now():0}),'
        'J(()=>c()?.audio?.stt?.language,()=>{r(_sttLocal,_sttNorm(c()?.audio?.stt?.language))}),'
        'J(()=>c()?.audio?.stt?.enforceLanguage,()=>{r(_sttEnforce,Boolean(c()?.audio?.stt?.enforceLanguage))}),'
        'J(()=>c()?.audio?.tts?.language,()=>{r(_ttsLocal,_sttNorm(c()?.audio?.tts?.language))}),'
        'J(()=>c()?.audio?.tts?.enforceLanguage,()=>{r(_ttsEnforce,Boolean(c()?.audio?.tts?.enforceLanguage))})'
    )
    content = _replace_once(content, old_lang_watch, new_lang_watch, "G4 settings sync effects")

    # 8. G4 _sttRender UI wiring
    old_stt_render = (
        'var _sttRender=ot=>{var bt=_sttWrap(),_sel=bt.querySelector("select");'
        'if(_sel&&_sel.options.length===0){for(const[v0,l0]of _STT_LANGS){const op=document.createElement("option");op.value=v0;op.textContent=l0;_sel.appendChild(op)}}'
        '_sel&&S("change",_sel,()=>{_setSttLang(_sel.value)});'
        'f(()=>{if(_sel){const lv=_sttNorm(e(_sttLocal));if(_sel.value!==lv)_sel.value=lv}});l(ot,bt)}'
    )
    new_stt_render = (
        'var _sttRender=ot=>{var bt=_sttWrap(),'
        '_sel=bt.querySelector(\'[data-testid="call-stt-language"]\'),'
        '_sttCb=bt.querySelector(\'[data-testid="call-stt-enforce"]\'),'
        '_sttCbW=bt.querySelector(\'[data-testid="call-stt-enforce-wrap"]\'),'
        '_syncBtn=bt.querySelector(\'[data-testid="call-lang-sync"]\'),'
        '_tSel=bt.querySelector(\'[data-testid="call-tts-language"]\'),'
        '_ttsCb=bt.querySelector(\'[data-testid="call-tts-enforce"]\'),'
        '_ttsCbW=bt.querySelector(\'[data-testid="call-tts-enforce-wrap"]\'),'
        '_capBox=bt.querySelector(\'[data-testid="call-live-captions"]\'),'
        '_capREl=bt.querySelector(\'[data-testid="call-caption-role"]\'),'
        '_capTEl=bt.querySelector(\'[data-testid="call-caption-text"]\');'
        'const _fillOpts=(el,arr)=>{if(el&&el.options.length===0){for(const[v0,l0]of arr){const op=document.createElement("option");op.value=v0;op.textContent=l0;el.appendChild(op)}}};'
        '_fillOpts(_sel,_STT_LANGS);_fillOpts(_tSel,_TTS_LANGS);'
        '_sel&&S("change",_sel,()=>{_setSttLang(_sel.value)});'
        '_sttCb&&S("change",_sttCb,()=>{_setSttEnforce(_sttCb.checked)});'
        '_tSel&&S("change",_tSel,()=>{_setTtsLang(_tSel.value)});'
        '_ttsCb&&S("change",_ttsCb,()=>{_setTtsEnforce(_ttsCb.checked)});'
        '_syncBtn&&S("click",_syncBtn,()=>{_syncSttTtsLang()});'
        'f(()=>{const lv=_sttNorm(e(_sttLocal)),tl=_sttNorm(e(_ttsLocal)),se=Boolean(e(_sttEnforce)),te0=Boolean(e(_ttsEnforce)),cr=e(_capRole),ct0=e(_capText);'
        'if(_sel&&_sel.value!==lv)_sel.value=lv;'
        'if(_sttCb){_sttCb.checked=se;_sttCb.disabled=!lv;_sttCbW&&(_sttCbW.classList.toggle("opacity-40",!lv),_sttCbW.classList.toggle("cursor-not-allowed",!lv))}'
        'if(_tSel&&_tSel.value!==tl)_tSel.value=tl;'
        'if(_ttsCb){_ttsCb.checked=te0;_ttsCb.disabled=!tl;_ttsCbW&&(_ttsCbW.classList.toggle("opacity-40",!tl),_ttsCbW.classList.toggle("cursor-not-allowed",!tl))}'
        'if(_capBox){_capBox.classList.toggle("hidden",!ct0);if(_capREl){_capREl.textContent=cr==="You"?"You":(cr==="Assistant"?"Speaking":"");_capREl.classList.toggle("text-sky-300",cr==="You");_capREl.classList.toggle("text-emerald-300",cr==="Assistant")}if(_capTEl)_capTEl.textContent=ct0}});'
        'l(ot,bt)}'
    )
    content = _replace_once(content, old_stt_render, new_stt_render, "G4 _sttRender STT+TTS+Enforce+Sync")

    # 9. Realtime CallOverlay t3 controls
    old_t3_rt = (
        '/*OWUI_T3_UI_V3*/(()=>{const _rtL=[["","Auto"],["en","English"],["hi","Hindi"],["es","Spanish"],["fr","French"],["de","German"],'
        '["it","Italian"],["pt","Portuguese"],["ru","Russian"],["ja","Japanese"],["ko","Korean"],["zh","Chinese"],'
        '["ar","Arabic"],["bn","Bengali"],["ta","Tamil"],["te","Telugu"],["mr","Marathi"]],'
        '_rtN=v0=>{const n0=String(v0??"").trim().toLowerCase();return!n0||n0==="auto"||n0==="detect"||n0==="automatic"?"":n0},'
        '_setRtStt=async v0=>{const next=_rtN(v0);C()?.setSttLanguage?.(next||"auto");'
        'const cur=_rtSt()||{},curA=cur.audio||{},nextA={...curA,stt:{...(curA.stt||{}),language:next}};Bn.set({...cur,audio:nextA});'
        'if(typeof window<"u")window.__owuiSyncCoachLangFromStt?.(next);'
        'if(localStorage?.token){try{await ic(localStorage.token,{ui:{audio:nextA}})}catch(err){Nt.error(String(err))}}};'
        'const _sttEl=_sttWrap(),_sel=_sttEl.querySelector("select");if(_sel){xe.style.flexDirection="column";xe.style.alignItems="center";xe.style.gap="0.5rem";'
        'for(const[v0,l0]of _rtL){const op=document.createElement("option");op.value=v0;op.textContent=l0;_sel.appendChild(op)}'
        'S("change",_sel,()=>{_setRtStt(_sel.value)});'
        'J(()=>(h(_rtSt()),h(C())),()=>{const lv=_rtN(_rtSt()?.audio?.stt?.language);if(_sel.value!==lv)_sel.value=lv});xe.insertBefore(_sttEl,ze)}'
    )
    new_t3_rt = (
        f'/*OWUI_T3_UI_V3*/(()=>{{const _rtL={LANGS_LIST},'
        '_rtN=v0=>{const n0=String(v0??"").trim().toLowerCase();return!n0||n0==="auto"||n0==="detect"||n0==="automatic"?"":n0},'
        '_persistRt=async upd=>{const cur=_rtSt()||{},curA=cur.audio||{},nextA={...curA,...(upd.stt?{stt:{...(curA.stt||{}),...upd.stt}}:{}),...(upd.tts?{tts:{...(curA.tts||{}),...upd.tts}}:{})};'
        'Bn.set({...cur,audio:nextA});if(localStorage?.token){try{await ic(localStorage.token,{ui:{audio:nextA}})}catch(err){Nt.error(String(err))}}},'
        '_setRtStt=async v0=>{const next=_rtN(v0),enf=Boolean(_rtSt()?.audio?.stt?.enforceLanguage);C()?.setSttLanguage?.(next||"auto",next?enf:!1);'
        'if(typeof window<"u")window.__owuiSyncCoachLangFromStt?.(next);await _persistRt({stt:{language:next}})},'
        '_setRtSttEnf=async chk=>{const sl=_rtN(_rtSt()?.audio?.stt?.language),ev=Boolean(chk);C()?.setSttLanguage?.(sl||"auto",sl?ev:!1);await _persistRt({stt:{enforceLanguage:ev}})},'
        '_setRtTts=async v0=>{const next=_rtN(v0),enf=Boolean(_rtSt()?.audio?.tts?.enforceLanguage);C()?.setTtsLanguage?.(next||"auto",next?enf:!1);await _persistRt({tts:{language:next}})},'
        '_setRtTtsEnf=async chk=>{const tl=_rtN(_rtSt()?.audio?.tts?.language),ev=Boolean(chk);C()?.setTtsLanguage?.(tl||"auto",tl?ev:!1);await _persistRt({tts:{enforceLanguage:ev}})},'
        '_syncRtLangs=async()=>{const sL=_rtN(_rtSt()?.audio?.stt?.language),tL=_rtN(_rtSt()?.audio?.tts?.language);if(sL){await _setRtTts(sL)}else if(tL){await _setRtStt(tL)}};'
        'const _sttEl=_sttWrap(),'
        '_sel=_sttEl.querySelector(\'[data-testid="call-stt-language"]\'),'
        '_sttCb=_sttEl.querySelector(\'[data-testid="call-stt-enforce"]\'),'
        '_sttCbW=_sttEl.querySelector(\'[data-testid="call-stt-enforce-wrap"]\'),'
        '_syncBtn=_sttEl.querySelector(\'[data-testid="call-lang-sync"]\'),'
        '_tSel=_sttEl.querySelector(\'[data-testid="call-tts-language"]\'),'
        '_ttsCb=_sttEl.querySelector(\'[data-testid="call-tts-enforce"]\'),'
        '_ttsCbW=_sttEl.querySelector(\'[data-testid="call-tts-enforce-wrap"]\'),'
        '_capBox=_sttEl.querySelector(\'[data-testid="call-live-captions"]\'),'
        '_capREl=_sttEl.querySelector(\'[data-testid="call-caption-role"]\'),'
        '_capTEl=_sttEl.querySelector(\'[data-testid="call-caption-text"]\');'
        'if(_sel){xe.style.flexDirection="column";xe.style.alignItems="center";xe.style.gap="0.5rem";'
        'for(const[v0,l0]of _rtL){for(const tg of[_sel,_tSel]){if(!tg)continue;const op=document.createElement("option");op.value=v0;op.textContent=l0;tg.appendChild(op)}}'
        'S("change",_sel,()=>{_setRtStt(_sel.value)});'
        '_sttCb&&S("change",_sttCb,()=>{_setRtSttEnf(_sttCb.checked)});'
        '_tSel&&S("change",_tSel,()=>{_setRtTts(_tSel.value)});'
        '_ttsCb&&S("change",_ttsCb,()=>{_setRtTtsEnf(_ttsCb.checked)});'
        '_syncBtn&&S("click",_syncBtn,()=>{_syncRtLangs()});'
        'J(()=>(h(_rtSt()),h(C())),()=>{const br=C(),au=_rtSt()?.audio||{},lv=_rtN(au.stt?.language),tl=_rtN(au.tts?.language),se=Boolean(au.stt?.enforceLanguage),te0=Boolean(au.tts?.enforceLanguage),cr=br?.captionRole||"",ct0=String(br?.captionText||"").trim();'
        'if(_sel&&_sel.value!==lv)_sel.value=lv;'
        'if(_sttCb){_sttCb.checked=se;_sttCb.disabled=!lv;_sttCbW&&(_sttCbW.classList.toggle("opacity-40",!lv),_sttCbW.classList.toggle("cursor-not-allowed",!lv))}'
        'if(_tSel&&_tSel.value!==tl)_tSel.value=tl;'
        'if(_ttsCb){_ttsCb.checked=te0;_ttsCb.disabled=!tl;_ttsCbW&&(_ttsCbW.classList.toggle("opacity-40",!tl),_ttsCbW.classList.toggle("cursor-not-allowed",!tl))}'
        'if(_capBox){_capBox.classList.toggle("hidden",!ct0);if(_capREl){_capREl.textContent=cr==="You"?"You":(cr==="Assistant"?"Speaking":"");_capREl.classList.toggle("text-sky-300",cr==="You");_capREl.classList.toggle("text-emerald-300",cr==="Assistant")}if(_capTEl)_capTEl.textContent=ct0}});'
        'xe.insertBefore(_sttEl,ze)}'
    )
    content = _replace_once(content, old_t3_rt, new_t3_rt, "t3 Realtime STT+TTS+Enforce+Sync")

    # 10. Chat -> C2 context propagation of sttEnforce, ttsLanguage, ttsEnforce
    old_c2_ctx = (
        'rl=String(c()?.audio?.stt?.language??"").trim().toLowerCase();'
        'return{chatId:ao(a())?void 0:a()||void 0,modelId:_?_.id:"",machineId:I()||void 0,'
        'sttLanguage:!rl||rl==="auto"||rl==="detect"||rl==="automatic"?"auto":rl,'
    )
    new_c2_ctx = (
        'rl=String(c()?.audio?.stt?.language??"").trim().toLowerCase(),'
        'tl=String(c()?.audio?.tts?.language??"").trim().toLowerCase(),'
        'sL=!rl||rl==="auto"||rl==="detect"||rl==="automatic"?"auto":rl,'
        'tL=!tl||tl==="auto"||tl==="detect"||tl==="automatic"?"auto":tl;'
        'return{chatId:ao(a())?void 0:a()||void 0,modelId:_?_.id:"",machineId:I()||void 0,'
        'sttLanguage:sL,sttEnforce:sL!=="auto"&&Boolean(c()?.audio?.stt?.enforceLanguage),'
        'ttsLanguage:tL,ttsEnforce:tL!=="auto"&&Boolean(c()?.audio?.tts?.enforceLanguage),'
    )
    content = _replace_once(content, old_c2_ctx, new_c2_ctx, "Chat C2 context enforce + tts_language")

    # 11. Chat Qu / Cd / Do / wi lifecycle & late-TTS recovery
    old_qu_catch = (
        'typeof on=="object"&&(on=b().t("Uh-oh! There was an issue with the response.")),'
        'Nt.error(`${on}`),Pt.error={content:Aa},Pt.done=!0,Na(we,e(we).messages[Ge]=Pt),Na(we,e(we).currentId=Ge),null});'
    )
    new_qu_catch = (
        'typeof on=="object"&&(on=b().t("Uh-oh! There was an issue with the response.")),'
        'Nt.error(`${on}`),Pt.error={content:Aa},Pt.done=!0,Na(we,e(we).messages[Ge]=Pt),Na(we,e(we).currentId=Ge),'
        'Fa.dispatchEvent(new CustomEvent("chat:turn_end",{detail:{id:Ge,chatId:Pe||a()||null,reason:"error"}})),null});'
    )
    content = _replace_once(content, old_qu_catch, new_qu_catch, "Chat Qu catch chat:turn_end")

    old_qu_ja_err = 'if(Ja){if(Ja.error)await Ec(Ja.error,Pt);'
    new_qu_ja_err = 'if(Ja){if(Ja.error){await Ec(Ja.error,Pt);Fa.dispatchEvent(new CustomEvent("chat:turn_end",{detail:{id:Ge,chatId:Pe||a()||null,reason:"error"}}))}'
    content = _replace_once(content, old_qu_ja_err, new_qu_ja_err, "Chat Qu Ja.error chat:turn_end")

    old_cd_ret = (
        'let _r=[];if(ks&&Cs){const Fs=await Ot(ks.id,ea);try{Ar();const js=await Qu(ks,Ce&&Ce.length>0?Ce:zn(_,Cs),_,Cs,ea,{messageIdsList:fr.length>0?fr:void 0,regenerationPrompt:dt,regenerationMessageId:mt});'
        '_r=js?.task_ids??(js?.task_id?[js.task_id]:[])}finally{Fs&&clearInterval(Fs)}}return{status:"submitted",chatId:a(),userMessageId:H,assistantMessageId:Cs,taskIds:_r}'
    )
    new_cd_ret = (
        'let _r=[],_cdSt="submitted";if(ks&&Cs){const Fs=await Ot(ks.id,ea);try{Ar();const js=await Qu(ks,Ce&&Ce.length>0?Ce:zn(_,Cs),_,Cs,ea,{messageIdsList:fr.length>0?fr:void 0,regenerationPrompt:dt,regenerationMessageId:mt});'
        'if(js?.queued)_cdSt="queued";else if(!js||js?.error)_cdSt="error";_r=js?.task_ids??(js?.task_id?[js.task_id]:[])}finally{Fs&&clearInterval(Fs)}}return{status:_cdSt,chatId:a(),userMessageId:H,assistantMessageId:Cs,taskIds:_r}'
    )
    content = _replace_once(content, old_cd_ret, new_cd_ret, "Chat Cd queued/error status")

    old_do_active = (
        'else if(Pe==="chat:active")mt?.active||(r(as,null),'
        'a()&&!N()&&si(_?.message_id??null)&&(await es(),dt=e(we).messages[_.message_id]),'
        'a()&&!N()&&Uo(a()),!e(as)?.length&&Fa.dispatchEvent(new CustomEvent("chat:turn_end",{detail:{id:_?.message_id??null,chatId:_.chat_id,reason:"inactive"}})));'
    )
    new_do_active = (
        'else if(Pe==="chat:active")!mt?.active&&await(async()=>{r(as,null);const _pIds=Object.values(e(we).messages).filter(x=>x?.role==="assistant"&&!x.done).map(x=>x.id);'
        'if(a()&&!N()&&(si(_?.message_id??null)||_pIds.length>0)){await es(),dt=e(we).messages[_.message_id];'
        'if(L()&&e(tt)==="current"&&!e(_t)?.connected){for(const mid of _pIds){const rm=e(we).messages?.[mid];'
        'if(rm&&rm.done&&!rm.error&&(rm.ttsSentContentPartCount??0)===0){const tx=qo(rm?.output)||Fd(rm?.content??"");if(tx.trim()){Sn(rm,!0),Fa.dispatchEvent(new CustomEvent("chat:finish",{detail:{id:rm.id,content:tx}}))}}}}}'
        'a()&&!N()&&Uo(a()),!e(as)?.length&&Fa.dispatchEvent(new CustomEvent("chat:turn_end",{detail:{id:_?.message_id??_pIds[0]??null,chatId:_.chat_id,reason:"inactive"}}))})();'
    )
    content = _replace_once(content, old_do_active, new_do_active, "Chat Do chat:active late TTS + turn_end")

    old_wi_sync = (
        '!e(as)&&(si()&&await es()&&a()===_&&await As(_),Fa.dispatchEvent(new CustomEvent("chat:turn_end",{detail:{id:e(we)?.currentId??null,chatId:_,reason:"sync_idle"}})))'
    )
    new_wi_sync = (
        '!e(as)&&await(async()=>{const _wIds=Object.values(e(we).messages).filter(x=>x?.role==="assistant"&&!x.done).map(x=>x.id);'
        'if((si()||_wIds.length>0)&&await es()&&a()===_){if(L()&&e(tt)==="current"&&!e(_t)?.connected){for(const mid of _wIds){'
        'const rm=e(we).messages?.[mid];if(rm&&rm.done&&!rm.error&&(rm.ttsSentContentPartCount??0)===0){const tx=qo(rm?.output)||Fd(rm?.content??"");if(tx.trim()){Sn(rm,!0),Fa.dispatchEvent(new CustomEvent("chat:finish",{detail:{id:rm.id,content:tx}}))}}}}'
        'await As(_)}Fa.dispatchEvent(new CustomEvent("chat:turn_end",{detail:{id:_wIds[0]??e(we)?.currentId??null,chatId:_,reason:"sync_idle"}}))})()'
    )
    content = _replace_once(content, old_wi_sync, new_wi_sync, "Chat wi reconnect late TTS + turn_end")

    return content


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", type=Path, default=DEFAULT_PATH)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    original = args.path.read_text(encoding="utf-8")
    updated = apply_voice_v4_patch(original)
    if not args.check and updated != original:
        args.path.write_text(updated, encoding="utf-8")
    sha256 = hashlib.sha256(updated.encode("utf-8")).hexdigest()
    print(f"path={args.path}")
    print(f"already_patched={original == updated and PATCH_MARKER in original}")
    print(f"sha256={sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
