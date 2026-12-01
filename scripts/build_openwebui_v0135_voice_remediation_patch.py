#!/usr/bin/env python3
"""Apply Open WebUI v0.13.5 Voice Remediation V3 patches to B1EqPYAs.js deterministically.

Fixes:
1. Issue 1 (Standard Voice): Genuinely voice-native ask_user deterministic state machine
   (speaks question & options via TTS, unlocks mic & VAD after speaking, resolves
   spoken option numbers/labels/free-form/ambiguity/retry/cancel/topic-change, resumes turn,
   preserves AskUserCard fallback & repeated/interrupt/chat-switch lifecycles).
2. Issue 1 (Realtime Voice): Native ask_user capability negotiation, structured ask_user.*
   protocol state in C2, sleek voice-first Realtime prompt banner, and concurrent turn guards.
3. Issue 2 (Standard Voice TTS): Ordered per-message bounded concurrency synthesis scheduler
   (default max 2 concurrent requests), msgId:chunkIdx identity, bounded exponential backoff +
   jitter retry on HTTP 429/5xx/network errors without retrying permanent 4xx errors, failure
   isolation without per-message poison latch, and fixed <audio> element pause/end/abort/error lifecycle.
4. Issue 3 (Realtime Voice History & Hindi): Pre-session canonical prefix history sync in C2
   without duplicating live voice turns or trailing snapshot churn, plus STT language hint propagation
   and selector availability in both Standard and Realtime modes.
"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

PATCH_MARKER = "/*OWUI_VOICE_REMEDIATION_V3*/"
DEFAULT_TARGET = (
    Path(__file__).resolve().parent.parent / "patches" / "v0.13.5" / "B1EqPYAs.js"
)


def _replace_once(content: str, old: str, new: str, label: str) -> str:
    count = content.count(old)
    if count != 1:
        raise RuntimeError(f"Expected 1 occurrence of '{label}', found {count}")
    return content.replace(old, new, 1)


def _apply_v3b_capture_fixes(content: str, from_v3: bool = False) -> str:
    if from_v3:
        content = _replace_once(
            content,
            'const _srvBusy=u(!1),_hasSpoken=u(!1),_auVoiceSt=u("idle"),_rtAu=u(null),_sttLocal=u(_sttNorm(c()?.audio?.stt?.language)),',
            'const _srvBusy=u(!1),_hasSpoken=u(!1),_auVoiceSt=u("idle"),_auAnsStt=u(!1),_rtAu=u(null),_sttLocal=u(_sttNorm(c()?.audio?.stt?.language)),',
            "Add _auAnsStt state signal",
        )
        content = _replace_once(
            content,
            '_auVoiceStopPrompt(),r(_auVoiceSt,"idle"),r(_auSub,!1),r(_auRes,!1),r(_srvBusy,!1),r(_hasSpoken,!1)},'
            '_auBlk=()=>Boolean(_auCur())||e(_auSub),',
            '_auVoiceStopPrompt(),r(_auVoiceSt,"idle"),r(_auAnsStt,!1),r(_auSub,!1),r(_auRes,!1),r(_srvBusy,!1),r(_hasSpoken,!1)},'
            '_auBlk=()=>Boolean(_auCur())||e(_auSub),'
            '_auListenAllowed=()=>Boolean(_auCur())&&!e(_auSub)&&!e(_auRes)&&!e(_auAnsStt)&&((e(_auVoiceSt)==="listening_answer"&&Date.now()>=_auListenAfterMs)||((c()?.voiceInterruption??!1)&&(e(_auVoiceSt)==="speaking_question"||e(_auVoiceSt)==="retrying"))),',
            "Add _auListenAllowed helper",
        )
        content = _replace_once(
            content,
            'const _auCanCap=Boolean(_auCur())&&!e(_auSub)&&(e(_auVoiceSt)==="listening_answer"||((c()?.voiceInterruption??!1)&&(e(_auVoiceSt)==="speaking_question"||e(_auVoiceSt)==="retrying")));'
            'if(payload&&(!_auBlk()||_auCanCap)){r(ee,!0);r(P,null);if(B){const pt=it();De([{type:"image",url:pt}])}try{await zt(payload)}finally{r(ee,!1)}}',
            'const _auCanCap=Boolean(_auCur())&&!e(_auSub)&&!e(_auRes)&&!e(_auAnsStt)&&(e(_auVoiceSt)==="listening_answer"||((c()?.voiceInterruption??!1)&&(e(_auVoiceSt)==="speaking_question"||e(_auVoiceSt)==="retrying")));'
            'if(payload&&(!_auBlk()||_auCanCap)){const _auCapTurn=Boolean(_auCur());_auCapTurn?r(_auAnsStt,!0):r(ee,!0);r(P,null);if(B){const pt=it();De([{type:"image",url:pt}])}try{await zt(payload)}finally{_auCapTurn?r(_auAnsStt,!1):r(ee,!1)}}',
            "Separate _auAnsStt from Turn-1 ee in yt",
        )
        content = _replace_once(
            content,
            'const _auCanListen=Boolean(_auCur())&&!e(_auSub)&&((e(_auVoiceSt)==="listening_answer"&&Date.now()>=_auListenAfterMs)||'
            '((c()?.voiceInterruption??!1)&&(e(_auVoiceSt)==="speaking_question"||e(_auVoiceSt)==="retrying"))),'
            '_ab=_auBlk()&&!_auCanListen,'
            '_busy=e(D)||_ab||e(_auRes)||e(ee)||((e(_srvBusy)||e(fe))&&!(c()?.voiceInterruption??!1));',
            'const _auCanListen=_auListenAllowed(),'
            '_ab=_auBlk()&&!_auCanListen,'
            '_busy=e(D)||_ab||e(_auRes)||e(_auSub)||e(_auAnsStt)||(!_auCanListen&&(e(ee)||((e(_srvBusy)||e(fe))&&!(c()?.voiceInterruption??!1))));',
            "Allow listening while Turn-1 ee waits on ask_user",
        )
    old_push_pcm = (
        '_pushPcm=f32=>{if(!d()||e(xe))return;const i16=_dsI16(f32,_e?.sampleRate||_CAP_SR);if(!i16.length)return;'
        'const blk=_auBlk()||e(_auRes)||e(ee)||((e(_srvBusy)||e(fe))&&!(c()?.voiceInterruption??!1));'
    )
    new_push_pcm = (
        '_pushPcm=f32=>{if(!d()||e(xe))return;const i16=_dsI16(f32,_e?.sampleRate||_CAP_SR);if(!i16.length)return;'
        'const _canAu=_auListenAllowed(),blk=e(_auRes)||e(_auSub)||e(_auAnsStt)||(!_canAu&&(_auBlk()||e(ee)||((e(_srvBusy)||e(fe))&&!(c()?.voiceInterruption??!1))));'
    )
    if old_push_pcm in content:
        content = _replace_once(content, old_push_pcm, new_push_pcm, "Fix _pushPcm pre-roll gating during ask_user")
    if from_v3 and 'vt&&ie&&!_auCur()&&G()()' not in content:
        content = _replace_once(
            content,
            'Me.abort(),vt&&ie&&G()(),xt&&(speechSynthesis.cancel(),Ye=null)',
            'Me.abort(),vt&&ie&&!_auCur()&&G()(),xt&&(speechSynthesis.cancel(),Ye=null)',
            "Guard $e G() stopResponse against cancelling active ask_user",
        )
        old_barge = '(te&&te.state!=="recording"&&te.start(),e(z)||(r(z,!0),(e(_auVoiceSt)==="speaking_question"||e(_auVoiceSt)==="retrying")?(_auVoiceStopPrompt(),r(_auVoiceSt,"listening_answer"),$e(!1)):$e()),ga=Date.now());'
        new_barge = '(te&&te.state!=="recording"&&te.start(),e(z)||(r(z,!0),_auCur()?((e(_auVoiceSt)==="speaking_question"||e(_auVoiceSt)==="retrying")&&(_auVoiceStopPrompt(),r(_auVoiceSt,"listening_answer")),$e(!1)):$e()),ga=Date.now());'
        if old_barge in content:
            content = _replace_once(content, old_barge, new_barge, "Use $e(!1) for ask_user speaking/listening transitions")
    if from_v3 and '_ttsLoopActive=' not in content:
        content = _replace_once(
            content,
            'let st={},Ee={},Fe="",Ye=null,_ttsEpoch=0,_ttsMsgMeta={},_ttsQueues={},_ttsPendingSynth=[],_ttsInFlight=new Set(),',
            'let st={},Ee={},Fe="",Ye=null,_ttsEpoch=0,_ttsMsgMeta={},_ttsQueues={},_ttsPendingSynth=[],_ttsInFlight=new Set(),_ttsLoopActive="",_ttsLoopSig=null,_ttsUserAbortedMsg="",',
            "Add _ttsLoopActive and _ttsUserAbortedMsg state",
        )
        content = _replace_once(
            content,
            '$e=async(vt=!0)=>{if(me())return me().stopSpeaking();r(fe,!1),r(_hasSpoken,!1),Le(),$();const xt=Ye;_stopActiveAudioElement(vt?"interrupted":"aborted");_cancelTtsJobs(null);Me.abort(),vt&&ie&&!_auCur()&&G()(),xt&&(speechSynthesis.cancel(),Ye=null)};',
            '$e=async(vt=!0)=>{if(me())return me().stopSpeaking();if(vt&&!_auCur()&&Fe)_ttsUserAbortedMsg=Fe;_ttsLoopActive="";_ttsLoopSig=null;r(fe,!1),r(_hasSpoken,!1),Le(),$();const xt=Ye;_stopActiveAudioElement(vt?"interrupted":"aborted");_cancelTtsJobs(null);Me.abort(),vt&&ie&&!_auCur()&&G()(),xt&&(speechSynthesis.cancel(),Ye=null)};',
            "Track user-aborted TTS message without blocking ask_user resume",
        )
        content = _replace_once(
            content,
            'const Xe=async(vt,xt)=>{try{for(;!xt.aborted;){',
            'const Xe=async(vt,xt)=>{_ttsLoopActive=vt;_ttsLoopSig=xt;try{for(;!xt.aborted;){',
            "Track active Xe TTS loop identity",
        )
        content = _replace_once(
            content,
            '}}finally{_syncDbg();_maybeTriggerAskUserAfterPlayback()}},',
            '}}finally{if(_ttsLoopSig===xt){_ttsLoopActive="";_ttsLoopSig=null}_syncDbg();_maybeTriggerAskUserAfterPlayback()}},',
            "Clear _ttsLoopActive when Xe loop exits",
        )
        content = _replace_once(
            content,
            'ye=async vt=>{const{id:xt}=vt.detail||{};_auMatchTurn(xt,ue())&&(r(_auRes,!1),_auActiveTurn&&(_auActiveTurn.finishedEarly=!0));'
            'r(_srvBusy,!0),r(_hasSpoken,!1);ie=!0,Fe!==xt&&(_cancelTtsJobs(xt),_stopActiveAudioElement("replaced"),Me.abort(),Fe=xt,ke=!1,Me=new AbortController,'
            '_ttsEpoch+=1,st[xt]=!1,_ttsMsgMeta[xt]={epoch:_ttsEpoch,nextIdx:0,completed:0,failedIndices:[]},_ttsDiagnostics[xt]=[],pe[xt]=_ttsQueues[xt]=[],r(fe,!0),Xe(xt,Me.signal))},'
            'ge=async vt=>{const{id:xt,content:Qe}=vt.detail||{};if(Fe===xt){_auMatchTurn(xt,ue())&&(r(_auRes,!1),_auActiveTurn&&(_auActiveTurn.finishedEarly=!0));'
            'r(_auRes,!1),r(_srvBusy,!1),String(Qe??"").trim()&&r(_hasSpoken,!0);'
            'try{const mm=_ttsMsgMeta[xt]||(_ttsMsgMeta[xt]={epoch:++_ttsEpoch,nextIdx:0,completed:0,failedIndices:[]});'
            'const q0=pe[xt]??(pe[xt]=_ttsQueues[xt]=[]);const idx=mm.nextIdx++;'
            'const rec={key:`${xt}:${idx}`,msgId:xt,epoch:mm.epoch,idx,text:String(Qe??""),status:"queued",attempts:0,audioUrl:null,blobCreated:!1,emoji:null,abortCtrl:null,cancelled:!1};'
            'q0.push(rec),_ttsPendingSynth.push({rec,msgId:xt,epoch:mm.epoch,sig:Me.signal}),_syncDbg(),_pumpTtsSynth()}catch(pt){}}},',
            'ye=async vt=>{const{id:xt}=vt.detail||{};_ttsUserAbortedMsg="";_auMatchTurn(xt,ue())&&(r(_auRes,!1),_auActiveTurn&&(_auActiveTurn.finishedEarly=!0));'
            'r(_srvBusy,!0),r(_hasSpoken,!1);ie=!0,Fe!==xt&&(_cancelTtsJobs(xt),_stopActiveAudioElement("replaced"),Me.abort(),Fe=xt,ke=!1,Me=new AbortController,'
            '_ttsEpoch+=1,st[xt]=!1,_ttsMsgMeta[xt]={epoch:_ttsEpoch,nextIdx:0,completed:0,failedIndices:[]},_ttsDiagnostics[xt]=[],pe[xt]=_ttsQueues[xt]=[],r(fe,!0),Xe(xt,Me.signal))},'
            'ge=async vt=>{const{id:xt,content:Qe}=vt.detail||{};if(Fe===xt&&_ttsUserAbortedMsg!==xt){_auMatchTurn(xt,ue())&&(r(_auRes,!1),_auActiveTurn&&(_auActiveTurn.finishedEarly=!0));'
            'r(_auRes,!1),r(_srvBusy,!1),String(Qe??"").trim()&&r(_hasSpoken,!0);'
            'try{if(!Me||Me.signal.aborted){Me=new AbortController}st[xt]=!1;'
            'const mm=_ttsMsgMeta[xt]||(_ttsMsgMeta[xt]={epoch:++_ttsEpoch,nextIdx:0,completed:0,failedIndices:[]});'
            'const q0=pe[xt]??(pe[xt]=_ttsQueues[xt]=[]);const idx=mm.nextIdx++;'
            'const rec={key:`${xt}:${idx}`,msgId:xt,epoch:mm.epoch,idx,text:String(Qe??""),status:"queued",attempts:0,audioUrl:null,blobCreated:!1,emoji:null,abortCtrl:null,cancelled:!1};'
            'q0.push(rec),_ttsPendingSynth.push({rec,msgId:xt,epoch:mm.epoch,sig:Me.signal});'
            'if(_ttsLoopActive!==xt){r(fe,!0);Xe(xt,Me.signal)}_syncDbg(),_pumpTtsSynth()}catch(pt){}}},'
            "Restart Xe and Me cleanly when ask_user resumes same message",
        )
    if from_v3 and '_hasActiveTtsFor=' not in content:
        content = _replace_once(
            content,
            '_ttsLoopActive="",_ttsLoopSig=null,_ttsUserAbortedMsg="",',
            '_ttsLoopActive="",_ttsLoopSig=null,_ttsUserAbortedMsg="",_ttsPlayingMsg="",',
            "Add _ttsPlayingMsg tracking state",
        )
        content = _replace_once(
            content,
            '_ttsDiagnostics={},_playCtrl=null;',
            '_ttsDiagnostics={},_playCtrl=null;'
            'const _hasActiveTtsFor=mid=>Boolean(mid&&(_ttsPlayingMsg===mid||(_playCtrl&&!_playCtrl.settled&&(!_playCtrl.msgId||_playCtrl.msgId===mid))||'
            '(pe[mid]&&pe[mid].some(r0=>!r0.cancelled&&r0.status!=="failed"&&r0.status!=="cancelled"))||'
            '_ttsPendingSynth.some(j0=>j0.msgId===mid&&!j0.rec.cancelled)||[..._ttsInFlight].some(k0=>k0.startsWith(`${mid}:`)))),',
            "Add _hasActiveTtsFor state helper",
        )
        content = _replace_once(
            content,
            'const _ttsCfg=()=>{',
            '_ttsCfg=()=>{',
            "Chain const declaration for _hasActiveTtsFor",
        )
        content = _replace_once(
            content,
            'if(vt&&!_auCur()&&Fe)_ttsUserAbortedMsg=Fe;_ttsLoopActive="";_ttsLoopSig=null;',
            'if(vt&&!_auCur()&&Fe)_ttsUserAbortedMsg=Fe;_ttsPlayingMsg="";_ttsLoopActive="";_ttsLoopSig=null;',
            "Clear _ttsPlayingMsg on $e abort",
        )
        content = _replace_once(
            content,
            'if(rec.synthFallback){playRes=await de(rec.text,xt)}else{playRes=await Ae(rec,xt)}',
            '_ttsPlayingMsg=vt;try{if(rec.synthFallback){playRes=await de(rec.text,xt)}else{playRes=await Ae(rec,xt)}}finally{if(_ttsPlayingMsg===vt)_ttsPlayingMsg=""}',
            "Track active playback message in Xe",
        )
        content = _replace_once(
            content,
            '}else if((st[vt]||_auCur())&&(!q0||q0.length===0)){if(!_ttsPendingSynth.some(j0=>j0.msgId===vt)&&![..._ttsInFlight].some(k0=>k0.startsWith(`${vt}:`))){r(fe,!1);break}',
            '}else if((st[vt]||_auCur())&&(!q0||q0.length===0)){if(!_hasActiveTtsFor(vt)){r(fe,!1);break}',
            "Use _hasActiveTtsFor in Xe completion check",
        )
        content = _replace_once(
            content,
            'Je=async vt=>{const{id:xt}=vt.detail||{};_auMatchTurn(xt,ue())&&(_auActiveTurn&&(_auActiveTurn.finishedEarly=!0));r(_auRes,!1),r(_srvBusy,!1),st[xt]=!0,ie=!1,_syncDbg()},'
            '_onTurnEnd=vt=>{const dt=vt?.detail||{};(!_auActiveTurn||!dt.id||_auMatchTurn(dt.id,dt.chatId))&&(r(_auRes,!1),_auActiveTurn&&(_auActiveTurn.finishedEarly=!0));'
            'r(_srvBusy,!1),dt.id&&(st[dt.id]=!0),["error","cancel","stop","inactive","sync_idle"].includes(dt.reason)&&(ie=!1,r(ee,!1),r(_hasSpoken,!1),'
            '(!dt.id||dt.id===Fe||dt.reason==="sync_idle")&&$e(!1)),_syncDbg()}',
            'Je=async vt=>{const{id:xt,chatId:ct}=vt.detail||{};if(ct&&ue()&&ct!==ue())return;if(xt&&Fe&&xt!==Fe){st[xt]=!0;_syncDbg();return}'
            '_auMatchTurn(xt,ue())&&(_auActiveTurn&&(_auActiveTurn.finishedEarly=!0));r(_auRes,!1),r(_srvBusy,!1),xt&&(st[xt]=!0),ie=!1,'
            '_ttsLoopActive!==Fe&&!_hasActiveTtsFor(Fe)&&!_auCur()&&(r(fe,!1),r(_hasSpoken,!1)),_syncDbg()},'
            '_onTurnEnd=vt=>{const dt=vt?.detail||{};if(dt.chatId&&ue()&&dt.chatId!==ue())return;'
            'if(dt.id&&Fe&&dt.id!==Fe){st[dt.id]=!0;_syncDbg();return}'
            '(!_auActiveTurn||!dt.id||_auMatchTurn(dt.id,dt.chatId))&&(r(_auRes,!1),_auActiveTurn&&(_auActiveTurn.finishedEarly=!0));'
            'r(_srvBusy,!1);const tid=dt.id||Fe;tid&&(st[tid]=!0);'
            'if(["error","cancel","stop"].includes(dt.reason)){ie=!1,r(ee,!1),r(_hasSpoken,!1),(!dt.id||dt.id===Fe)&&$e(!1)}'
            'else if(dt.reason==="inactive"||dt.reason==="sync_idle"){ie=!1,r(ee,!1),!_hasActiveTtsFor(Fe)&&_ttsLoopActive!==Fe&&!_auCur()&&(r(fe,!1),r(_hasSpoken,!1))}'
            '_syncDbg()}',
            "Distinguish informational turn_end from cancellation and preserve TTS playback",
        )
    return content


def _patch_t3_realtime_ui(content: str) -> str:
    if 'realtimeAskUser:au' in content and '/*OWUI_T3_UI_V3*/' in content:
        return content

    content = _replace_once(
        content,
        'function t3(O,o){sr(o,!1);const a=()=>rt(k,"$models",c),d=()=>rt(U,"$i18n",c),[c,w]=wr(),',
        'function t3(O,o){sr(o,!1);const a=()=>rt(k,"$models",c),d=()=>rt(U,"$i18n",c),_rtSt=()=>rt(Bn,"$settings",c),[c,w]=wr(),',
        "Add $settings store getter to t3",
    )
    content = _replace_once(
        content,
        'J(()=>(h(C()),d()),()=>{r(I,C().error?d().t("Call disconnected"):C().connecting?d().t("Connecting..."):C().speaking?d().t("Speaking"):C().muted?d().t("Microphone off"):d().t("Listening"))})',
        'J(()=>(h(C()),d()),()=>{r(I,C().error?d().t("Call disconnected"):C().connecting?d().t("Connecting..."):C().speaking?d().t("Speaking"):C().askUser?.active?"Waiting for your input":C().muted?d().t("Microphone off"):d().t("Listening"))})',
        "Show Waiting for your input in t3 status during Realtime askUser",
    )
    t3_inject = (
        '/*OWUI_T3_UI_V3*/'
        '(()=>{const _rtL=[["","Auto"],["en","English"],["hi","Hindi"],["es","Spanish"],["fr","French"],["de","German"],["it","Italian"],["pt","Portuguese"],["ru","Russian"],["ja","Japanese"],["ko","Korean"],["zh","Chinese"],["ar","Arabic"],["bn","Bengali"],["ta","Tamil"],["te","Telugu"],["mr","Marathi"]],'
        '_rtN=v0=>{const n0=String(v0??"").trim().toLowerCase();return!n0||n0==="auto"||n0==="detect"||n0==="automatic"?"":n0},'
        '_setRtStt=async v0=>{const next=_rtN(v0);C()?.setSttLanguage?.(next||"auto");const cur=_rtSt()||{},curA=cur.audio||{},nextA={...curA,stt:{...(curA.stt||{}),language:next}};Bn.set({...cur,audio:nextA});if(typeof window<"u")window.__owuiSyncCoachLangFromStt?.(next);if(localStorage?.token){try{await ic(localStorage.token,{ui:{audio:nextA}})}catch(err){Nt.error(String(err))}}};'
        'const _sttEl=_sttWrap(),_sel=_sttEl.querySelector("select");'
        'if(_sel){xe.style.flexDirection="column";xe.style.alignItems="center";xe.style.gap="0.5rem";'
        'for(const[v0,l0]of _rtL){const op=document.createElement("option");op.value=v0;op.textContent=l0;_sel.appendChild(op)}'
        'S("change",_sel,()=>{_setRtStt(_sel.value)});'
        'J(()=>(h(_rtSt()),h(C())),()=>{const lv=_rtN(_rtSt()?.audio?.stt?.language);if(_sel.value!==lv)_sel.value=lv});'
        'xe.insertBefore(_sttEl,ze)}'
        'const _auHost=document.createElement("div");_auHost.className="w-full max-w-md px-3 mt-3";'
        'let _auBox=null,_qEl=null,_optEl=null,_hEl=null;'
        'J(()=>(h(C())),()=>{const br=C(),au=br?.askUser??null;'
        'typeof window<"u"&&(window.__owuiVoiceDebug={...(window.__owuiVoiceDebug||{}),realtimeAskUser:au,speaking:Boolean(br?.speaking),listening:Boolean(br?.connected&&!br?.muted&&!br?.speaking)});'
        'if(!au||!au.active){if(_auBox){_auBox.remove();_auBox=null}if(_auHost.parentNode)_auHost.remove();return}'
        'if(!_auBox){_auBox=_rtAuWrap();'
        '_qEl=document.createElement("div");_qEl.className="text-xs font-medium text-base-900 dark:text-base-100";'
        '_optEl=document.createElement("div");_optEl.className="flex flex-wrap gap-1.5";'
        '_hEl=document.createElement("div");_hEl.className="text-[11px] text-base-600 dark:text-base-300";'
        'const _cBtn=document.createElement("button");_cBtn.type="button";_cBtn.textContent="Cancel question";'
        '_cBtn.className="text-[11px] text-base-500 hover:text-base-900 dark:hover:text-base-100 underline";'
        '_cBtn.onclick=()=>{const curAu=C()?.askUser;curAu?.callId&&C()?.cancelAskUser?.(curAu.callId)};'
        '_auBox.append(_qEl,_optEl,_hEl,_cBtn)}'
        'if(!_auHost.contains(_auBox))_auHost.appendChild(_auBox);'
        'if(!me.contains(_auHost))me.appendChild(_auHost);'
        'const qs=Array.isArray(au.request?.questions)?au.request.questions:[],q0=qs[au.currentQIndex||0]||qs[0];'
        '_qEl.textContent=q0?.question||"Please answer by voice:";'
        '_optEl.replaceChildren(...(q0?.options||[]).map((op,idx)=>{const sp=document.createElement("span");sp.className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] bg-base-200/70 dark:bg-base-800 text-base-800 dark:text-base-200";sp.textContent=`${idx+1}. ${op.label}`;return sp}));'
        '_hEl.textContent=au.clarification||"Speak your choice or answer out loud, or say cancel or change topic."})})();'
    )
    content = _replace_once(
        content,
        'S("click",K,()=>C().stopSpeaking()),S("click",Z,()=>C().mute()),S("click",Ve,De),l(O,ue),nr(),w()}function a3(',
        t3_inject + 'S("click",K,()=>C().stopSpeaking()),S("click",Z,()=>C().mute()),S("click",Ve,De),l(O,ue),nr(),w()}function a3(',
        "Mount STT selector and native Realtime ask_user banner in t3",
    )
    return content


def apply_patch(content: str) -> str:
    if PATCH_MARKER in content:
        if (
            "_auListenAllowed=" in content
            and "vt&&ie&&!_auCur()&&G()()" in content
            and "_ttsLoopActive=" in content
            and "_hasActiveTtsFor=" in content
            and "/*OWUI_T3_UI_V3*/" in content
        ):
            return content
        if (
            "_auListenAllowed=" not in content
            or "vt&&ie&&!_auCur()&&G()()" not in content
            or "_ttsLoopActive=" not in content
            or "_hasActiveTtsFor=" not in content
        ):
            content = _apply_v3b_capture_fixes(content, from_v3=("_auListenAllowed=" not in content))
        return _patch_t3_realtime_ui(content)

    # 1. Replace class C2 (Realtime bridge): clean pre-session prefix sync, STT language, & native ask_user
    old_c2_start = 'class C2{constructor(o){this.options=o}connected=!1;'
    old_c2_end = 'this.context?.close(),this.context=void 0,this.audio=void 0,this.connected=this.connecting=this.speaking=this.working='
    c2_i = content.find(old_c2_start)
    c2_j = content.find(old_c2_end, c2_i)
    if c2_i < 0 or c2_j < 0:
        raise RuntimeError("Could not locate class C2 bounds in B1EqPYAs.js")
    c2_j += len(old_c2_end)
    old_c2_block = content[c2_i:c2_j]

    # Verify key invariants inside old_c2_block before replacing cleanly
    for expected_frag in ('this.syncContext()', 'bridge.respond', 'play_animation', 'bridge.context'):
        if expected_frag not in old_c2_block:
            raise RuntimeError(f"Unexpected C2 structure: missing {expected_frag}")

    # Extract exact AudioWorklet base64 data URL literal so we never duplicate/alter it
    aw_anchor = 'addModule(new URL("'
    aw_start = old_c2_block.find(aw_anchor)
    aw_end = old_c2_block.find('",import.meta.url))', aw_start)
    if aw_start < 0 or aw_end < 0:
        raise RuntimeError("Could not extract AudioWorklet module URL in C2")
    worklet_url = old_c2_block[aw_start + len(aw_anchor):aw_end]

    new_c2_block = (
        '/*OWUI_VOICE_REMEDIATION_V3*/class C2{constructor(o){this.options=o}connected=!1;connecting=!1;muted=!1;'
        'speaking=!1;playbackActive=!1;userSpeaking=!1;working=!1;approval=!1;model="";voice="";inputLevel=0;outputLevel=0;'
        'error="";animationPlayer;animationInterruption=0;animationCalls=new Set;askUser=null;sessionMessageIds=new Set;'
        'ws;context;stream;source;audio;timer;session=0;callId="";token="";configuration="";chatContext="";'
        'cancelRequested=!1;receivingSpeech="";savingHistory=0;lastPong=0;activeResponse="";responseRequested=!1;'
        'speakingResponses=new Set;interrupted=new Set;responses=new Map;inputs=new Map;calls=new Map;pending;commands=[];'
        'delegation=Promise.resolve();recording=Promise.resolve();metadata=Promise.resolve();clearId=0;sentSamples=0;clears=new Map;'
        'async connect(o){if(this.connected||this.connecting)return;this.error="",this.connecting=!0,this.askUser=null,'
        'this.sessionMessageIds.clear(),this.chatContext="",this.options.change();const a=++this.session;this.callId=Tn();try{'
        'const d=this.options.context();if(this.token=o,this.configuration=JSON.stringify([d.modelId,d.machineId,d.voiceModel,d.voice]),'
        '!d.modelId)throw new Error("Select one chat model or agent.");'
        'if(this.context=new AudioContext({sampleRate:24e3}),this.context.sampleRate!==24e3||!this.context.audioWorklet)'
        'throw new Error("This browser cannot use 24 kHz AudioWorklet audio. Use Standard call mode.");'
        'await this.context.resume();'
        'const c=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:!0,noiseSuppression:!0}});'
        'if(a!==this.session){c.getTracks().forEach(b=>b.stop());return}'
        'if(this.stream=c,await this.context.audioWorklet.addModule(new URL("' + worklet_url + '",import.meta.url)),a!==this.session)return;'
        'this.audio=new AudioWorkletNode(this.context,"realtime-audio",{outputChannelCount:[1]}),'
        'this.source=this.context.createMediaStreamSource(c),this.source.connect(this.audio),'
        'this.audio.connect(this.context.destination),this.audio.port.onmessage=({data:b})=>this.audioEvent(b);'
        'const w=new URL(`${B0}/realtime`,location.href);w.protocol=w.protocol==="https:"?"wss:":"ws:";'
        'const m=new WebSocket(w);this.ws=m;const E=Date.now();this.lastPong=E,'
        'm.onopen=()=>this.send({type:"auth",token:o,chat_id:d.chatId,model_id:d.modelId,machine_id:d.machineId,'
        'stt_language:d.sttLanguage||"auto",capabilities:["ask_user"],ask_user:!0}),'
        'm.onmessage=({data:b})=>{if(a===this.session)try{this.event(JSON.parse(b))}catch{this.fail("Invalid voice event. The call has ended.")}},'
        'm.onerror=()=>this.fail("Voice connection failed."),m.onclose=()=>{a===this.session&&this.fail("Voice connection closed.")},'
        'this.timer=setInterval(()=>{!this.connected&&Date.now()-E>45e3?this.fail("Voice connection timed out."):'
        'this.connected&&(Date.now()-this.lastPong>45e3?this.fail("Voice connection stopped responding."):this.send({type:"bridge.ping"}))},1e4)}'
        'catch(d){a===this.session&&this.fail(d instanceof Error?d.message:"Could not start microphone.")}}'
        'send(o){this.ws?.readyState===WebSocket.OPEN&&this.ws.send(JSON.stringify(o))}'
        'setSttLanguage(o){if(this.connected)this.send({type:"bridge.stt_language",language:o||"auto"})}'
        'submitAskUser(o,a,d){if(this.connected&&o)this.send({type:"bridge.ask_user.submit",call_id:o,status:a||"answered",answers:d||{}})}'
        'cancelAskUser(o){if(this.connected&&o)this.send({type:"bridge.ask_user.cancel",call_id:o})}'
        'audioEvent(o){if(o.type==="input"&&this.connected&&!this.muted){if((this.ws?.bufferedAmount??0)>64e3){this.fail("Microphone connection is more than one second behind.");return}'
        'this.send({type:"input_audio_buffer.append",audio:btoa(String.fromCharCode(...new Uint8Array(o.pcm)))})}'
        'else if(o.type==="playback"){if((o.clearId??0)<this.clearId)return;const a=!!o.playbackActive,d=this.playbackActive!==a;this.playbackActive=a;'
        'const c=this.muted?0:o.inputLevel??0,w=o.outputLevel??0,m=Math.abs(c-this.inputLevel)>.002||Math.abs(w-this.outputLevel)>.002,'
        'E=o.queued>0||this.sentSamples>o.received,b=this.speaking!==E;this.speaking=E,!this.speaking&&!this.activeResponse&&!this.responseRequested&&this.speakingResponses.clear(),'
        '(m||b||d)&&(this.inputLevel=c,this.outputLevel=w,this.options.change()),this.flush()}'
        'else if(o.type==="cleared"){const a=this.clears.get(o.id);this.clears.delete(o.id);const d=(this.context?.baseLatency??0)+(this.context?.outputLatency??0);'
        'for(const c of o.rendered)a?.has(c.response_id)&&this.send({type:"conversation.item.truncate",item_id:c.item_id,content_index:c.content_index,audio_end_ms:Math.max(0,Math.floor(c.samples/24-d*1e3))});'
        'for(const c of a??[])for(const w of this.responses.get(c)?.audio?.values()??[])o.rendered.some(m=>m.item_id===w.item_id&&m.content_index===w.content_index)||this.send({type:"conversation.item.truncate",...w,audio_end_ms:0});this.flush()}}'
        'enqueue(o){o.type==="bridge.status"&&this.commands.some(a=>a.type==="bridge.status"&&a.status===o.status)||'
        '(o.type==="bridge.respond"&&o.item_id?this.commands=[o,...this.commands.filter(a=>!a.item_id)]:this.commands.push(o),this.flush())}'
        'flush(){if(!this.connected||this.receivingSpeech||this.savingHistory||this.activeResponse||this.responseRequested||this.speaking||this.clears.size||(this.syncModel(),!this.connected))return;'
        'const o=this.commands.shift();o&&(this.syncContext(),this.responseRequested=!0,this.send(o))}'
        'syncModel(){if(!this.connected||this.receivingSpeech||this.savingHistory||this.working||this.speaking||this.activeResponse||this.responseRequested||this.commands.length||this.askUser?.active)return;'
        'const o=this.options.context();if(this.configuration!==JSON.stringify([o.modelId,o.machineId,o.voiceModel,o.voice])){const a=this.token;this.end(),this.connect(a)}}'
        'syncContext(){if(!this.connected)return;let o=64e3;'
        'const a=this.options.context().messages.slice(-100).reverse().flatMap(c=>{'
        'if(!["user","assistant"].includes(c.role)||o<=0)return[];'
        'if(c.id&&this.sessionMessageIds.has(c.id))return[];'
        'if(c.voiceCallId&&c.voiceCallId===this.callId)return[];'
        'const w=String(c.content||"").slice(0,Math.min(32e3,o));return o-=w.length,w?[{...(c.id?{id:c.id}:{}),role:c.role,content:w}]:[]}).reverse(),'
        'd=JSON.stringify(a);if(!this.chatContext&&a.length===0){this.chatContext=d;return}'
        'd!==this.chatContext&&(this.chatContext=d,this.send({type:"bridge.context",messages:a}))}'
        'event(o){const a=o.type;if(a==="bridge.error"){o.fatal===!1?this.options.error(o.message):this.fail(o.message);return}'
        'if(a==="bridge.pong"){this.lastPong=Date.now();return}'
        'if(a==="bridge.ready"){if(o.sample_rate!==24e3)throw new Error("Wrong sample rate");'
        'this.model=o.model,this.voice=o.voice,this.connected=!0,this.connecting=!1,this.syncContext(),this.audio?.port.postMessage({type:"capture",enabled:!this.muted})}'
        'else if(a==="ask_user.requested"){this.askUser={active:!0,callId:o.call_id,interactionId:o.interaction_id,request:o.request,currentQIndex:o.current_q_index??0,retryCount:0,clarification:"",status:"listening",spokenPrompt:o.spoken_prompt||""}}'
        'else if(a==="ask_user.progress"){this.askUser&&this.askUser.callId===o.call_id&&(this.askUser={...this.askUser,currentQIndex:o.current_q_index??0,retryCount:0,clarification:"",status:"listening"})}'
        'else if(a==="ask_user.clarification_required"){this.askUser&&this.askUser.callId===o.call_id&&(this.askUser={...this.askUser,currentQIndex:o.current_q_index??this.askUser.currentQIndex,retryCount:o.retry_count??(this.askUser.retryCount+1),clarification:o.prompt||o.message||"",status:"retrying"})}'
        'else if(a==="ask_user.resolved"||a==="ask_user.cancelled"){(!o.call_id||this.askUser?.callId===o.call_id)&&(this.askUser=null)}'
        'else if(a==="input_audio_buffer.speech_started"){if(this.muted)return;this.receivingSpeech=o.item_id,this.userSpeaking=!this.muted,this.audio?.port.postMessage({type:"pause",paused:!0})}'
        'else if(a==="input_audio_buffer.speech_stopped")this.receivingSpeech===o.item_id&&(this.userSpeaking=!1);'
        'else if(a==="conversation.item.input_audio_transcription.failed"||a==="conversation.item.input_audio_transcription.completed"){'
        'if(this.receivingSpeech===o.item_id&&(this.receivingSpeech="",this.userSpeaking=!1),this.inputs.has(o.item_id))return;'
        'const d=a==="conversation.item.input_audio_transcription.failed",c=d?"":o.transcript?.trim();'
        'if(c&&this.stopSpeaking(),this.receivingSpeech||this.audio?.port.postMessage({type:"pause",paused:!1}),!c){'
        'd&&this.options.error("A voice segment could not be transcribed. Please try again."),this.options.change(),this.flush();return}'
        'const w=this.session,m=this.options.context().modelId;this.savingHistory++;'
        'const E=this.recording.then(()=>w!==this.session?"":this.options.addMessage("user",c,{call_id:this.callId,input_item_id:o.item_id,model:this.model})).then(uid=>(uid&&this.sessionMessageIds.add(uid),uid));'
        'this.recording=E.then(()=>{}),this.inputs.set(o.item_id,{text:c,userId:E,modelId:m}),'
        'E.finally(()=>this.savingHistory--).then(()=>{w===this.session&&this.enqueue({type:"bridge.respond",item_id:o.item_id})}).catch(()=>this.fail("Could not save the spoken message."))}'
        'else if(a==="response.created")this.responseRequested=!1,this.activeResponse=o.response.id,'
        'this.cancelRequested&&(this.cancelRequested=!1,this.interrupted.add(o.response.id),this.send({type:"response.cancel",response_id:o.response.id})),'
        'this.responses.set(o.response.id,{...o.response,statusCallId:this.pending?.callId,speech:new Map,audio:new Map,delegated:!1});'
        'else if(a==="response.output_audio.delta"){if(this.interrupted.has(o.response_id))return;'
        'const d=Uint8Array.from(atob(o.delta),m=>m.charCodeAt(0));if(d.length%2)throw new Error("Invalid PCM");'
        'const c=new DataView(d.buffer),w=new Float32Array(d.length/2);for(let m=0;m<w.length;m++)w[m]=c.getInt16(m*2,!0)/32768;'
        'this.responses.get(o.response_id)?.audio.set(`${o.item_id}:${o.content_index}`,{item_id:o.item_id,content_index:o.content_index}),'
        'this.sentSamples+=w.length,this.speakingResponses.add(o.response_id),this.speaking=!0,'
        'this.audio?.port.postMessage({type:"audio",samples:w,response_id:o.response_id,item_id:o.item_id,content_index:o.content_index},[w.buffer])}'
        'else if(a==="response.output_audio_transcript.delta"){const d=this.responses.get(o.response_id);d&&d.speech.set(o.item_id,(d.speech.get(o.item_id)??"")+o.delta)}'
        'else if(a==="response.output_audio_transcript.done")this.responses.get(o.response_id)?.speech.set(o.item_id,o.transcript);'
        'else if(a==="response.output_item.done"&&o.item?.type==="function_call"&&o.item.status==="completed"){'
        'const d=this.responses.get(o.response_id);'
        'if(o.item.name==="play_animation"){if(this.animationCalls.has(o.item.call_id))return;this.animationCalls.add(o.item.call_id);'
        'let I="unavailable";if(!d||this.interrupted.has(o.response_id))I="cancelled";else{try{const k=JSON.parse(o.item.arguments);'
        'o.animation_valid!==!1&&Object.keys(k).length===1&&typeof k.name=="string"&&(I=this.animationPlayer?.(k.name)??"unavailable")}catch{}'
        'd.animation=!0,d.animationFailed||=I!=="started"&&I!=="cancelled"}this.send({type:"bridge.animation.result",call_id:o.item.call_id,status:I});return}'
        'if(o.item.name==="ask_user"){if(!this.askUser){try{const k=JSON.parse(o.item.arguments||"{}");'
        'this.askUser={active:!0,callId:o.item.call_id,interactionId:o.item.interaction_id||o.item.call_id,request:k,currentQIndex:0,retryCount:0,clarification:"",status:"listening",spokenPrompt:""}}catch{}}return}'
        'if(!d||o.item.name!=="generate_chat_completion"||this.calls.has(o.item.call_id))return;'
        'const c=JSON.parse(o.item.arguments);if(typeof c.request!="string"||!c.request.trim())throw new Error("Invalid function arguments");'
        'const w=d.metadata?.input_item_id,m=this.inputs.get(w);if(!m)throw new Error("Function has no transcribed input");if(d.delegated=!0,'
        '[...this.calls.values()].some(I=>I.inputId===w)){this.send({type:"bridge.result",call_id:o.item.call_id,status:"cancelled",answer:"This input has already been delegated."});return}'
        'const E={callId:o.item.call_id,inputId:w,userId:"",modelId:m.modelId,finished:!1,approval:!1};'
        'this.calls.set(E.callId,E),this.commands=this.commands.filter(I=>!I.call_id);const b=this.session;'
        'this.delegation=this.delegation.then(async()=>{if(b!==this.session)return;if(this.pending&&!this.pending.finished&&this.pending.assistantId){'
        'const k=this.pending;k.finished=!0,await this.options.stop(k.assistantId),this.result(k,"cancelled","Superseded by a new request.",!1),await this.options.saveVoice(k.assistantId,{superseded:!0})}'
        'if(E.userId=await m.userId,await this.metadata,b!==this.session)return;this.pending=E,this.working=!0,this.options.change();'
        'const I=await this.options.submit(m.text,{_raw:!0,bridge:{userMessageId:E.userId,modelId:E.modelId}});'
        'if(b===this.session){if(I?.status!=="submitted"||!I.assistantMessageId){this.result(E,I?.status==="deferred"?"deferred":"failed","Complete the required steps in chat and try again.");return}'
        'E.assistantId=I.assistantMessageId,E.taskIds=I.taskIds,this.saveSpeech(d),this.update()}}).catch(()=>this.fail("Could not submit or stop the selected chat model. Review the request in chat."))}'
        'else if(a==="response.done"){this.activeResponse===o.response.id&&(this.activeResponse=""),this.responseRequested=!1,'
        'this.audio?.port.postMessage({type:"done",response_id:o.response.id});const d=this.responses.get(o.response.id);'
        'd&&(d.done=!0,this.saveSpeech(d),d.animation&&(d.animationFailed||d.metadata?.call_id&&![...d.speech.values()].some(c=>c.trim()))&&!d.delegated&&o.response.status==="completed"&&!this.interrupted.has(d.id)&&this.enqueue({type:"bridge.animation.respond",response_id:d.id})),'
        '["failed","incomplete"].includes(o.response.status)&&this.options.error("The voice response did not complete."),this.flush()}this.options.change()}'
        'update(){this.syncContext();const o=this.pending;if(!o?.assistantId||o.finished||!this.connected)return;'
        'const a=this.options.message(o.assistantId),d=Im(a);this.approval=d==="approval",d==="approval"&&!o.approval&&this.enqueue({type:"bridge.status",status:"approval"}),'
        'o.approval=this.approval,["completed","failed","cancelled"].includes(d)&&this.result(o,d,d==="completed"?this.options.visibleText(a):"The backend request did not complete successfully."),this.options.change()}'
        'result(o,a,d,c=!0){o.finished=!0,this.send({type:"bridge.result",call_id:o.callId,status:a,answer:d.length<=1e5?d:"The complete answer is ready in chat. It is too long to read in this call."}),'
        'this.commands=this.commands.filter(w=>w.type!=="bridge.status"),c&&this.enqueue({type:"bridge.respond",call_id:o.callId}),this.pending===o&&(this.working=!1,this.approval=!1),this.options.change()}'
        'saveSpeech(o){if(!o.speech.size)return;const a=o.metadata?.input_item_id,d=o.metadata?.status?this.calls.get(o.statusCallId):o.metadata?.call_id?this.calls.get(o.metadata.call_id):[...this.calls.values()].find(b=>b.inputId===a);'
        'if(o.delegated&&!d?.assistantId)return;const c=this.inputs.get(a??d?.inputId),'
        'w=[...o.speech.entries()].map(([b,I])=>({item_id:b,transcript:I,response_id:o.id,model:this.model,interrupted:this.interrupted.has(o.id)})),'
        'm={call_id:this.callId,input_item_id:a??d?.inputId,function_call_id:d?.callId,task_ids:d?.taskIds,model:this.model,speech:w},E=this.options.context().chatId;'
        'this.savingHistory++,this.metadata=this.metadata.then(async()=>{E===this.options.context().chatId&&(d?.assistantId?(this.sessionMessageIds.add(d.assistantId),await this.options.saveVoice(d.assistantId,m)):o.messageId?(this.sessionMessageIds.add(o.messageId),await this.options.saveVoice(o.messageId,m)):(o.messageId=await this.options.addMessage("assistant",w.map(b=>b.transcript).join("\\n"),m,c?await c.userId:void 0),o.messageId&&this.sessionMessageIds.add(o.messageId)))}).catch(()=>this.options.error("Could not save the voice transcript.")).finally(()=>{this.savingHistory--,this.flush()})}'
        'stopSpeaking(){this.animationInterruption++,this.responseRequested&&(this.cancelRequested=!0);const o=new Set([...this.speakingResponses].filter(d=>!this.interrupted.has(d)));'
        'this.activeResponse&&!this.interrupted.has(this.activeResponse)&&(o.add(this.activeResponse),this.send({type:"response.cancel",response_id:this.activeResponse}));'
        'for(const d of o){this.interrupted.add(d);const c=this.responses.get(d);c?.done&&this.saveSpeech(c)}'
        'this.speakingResponses.clear(),this.speaking=!1,this.playbackActive=!1,this.outputLevel=0;const a=++this.clearId;this.clears.set(a,o),this.audio?.port.postMessage({type:"clear",id:a}),'
        'this.commands=this.commands.filter(d=>d.type!=="bridge.status"&&d.type!=="bridge.animation.respond"),this.options.change()}'
        'async stopBackend(){const o=this.pending;if(!(!o?.assistantId||o.finished)){o.finished=!0;try{await this.options.stop(o.assistantId),this.connected&&this.result(o,"cancelled","The backend request was cancelled. Completed actions have not been undone.")}catch{this.fail("Backend cancellation was not confirmed. Review the request in chat.")}}}'
        'mute(){this.muted=!this.muted,this.muted&&(this.inputLevel=0,this.userSpeaking=!1,this.receivingSpeech="",this.audio?.port.postMessage({type:"pause",paused:!1})),'
        'this.stream?.getAudioTracks().forEach(o=>{o.enabled=!this.muted}),this.audio?.port.postMessage({type:"capture",enabled:this.connected&&!this.muted}),'
        'this.muted&&(this.send({type:"input_audio_buffer.clear"}),this.flush()),this.options.change()}'
        'fail(o){this.error=o,this.options.error(o),this.end()}'
        'end(){if(this.connected){this.stopSpeaking();for(const o of this.responses.values())o.done||this.saveSpeech(o)}'
        'this.askUser=null,this.sessionMessageIds.clear(),++this.session,clearInterval(this.timer),'
        'this.ws&&(this.ws.onclose=null,this.ws.onerror=null,this.ws.onmessage=null,this.ws.close()),this.ws=void 0,'
        'this.stream?.getTracks().forEach(o=>o.stop()),this.source?.disconnect(),this.audio&&(this.audio.port.onmessage=null,this.audio.disconnect(),this.audio.port.close()),'
        'this.context?.close(),this.context=void 0,this.audio=void 0,this.connected=this.connecting=this.speaking=this.working='
    )
    content = content[:c2_i] + new_c2_block + content[c2_j:]

    # 2. Add _rtAuWrap DOM factory next to _auCardWrap for lightweight native Realtime ask_user status/options display
    old_wrap = '_auCardWrap=v(\'<div class="w-full max-h-[46vh] overflow-y-auto px-1 text-left z-20"><!></div>\'),'
    new_wrap = (
        '_auCardWrap=v(\'<div class="w-full max-h-[46vh] overflow-y-auto px-1 text-left z-20"><!></div>\'),'
        '_rtAuWrap=v(\'<div class="w-full max-h-[40vh] overflow-y-auto px-3 py-2.5 rounded-2xl border border-base-200 dark:border-base-800 bg-base-50/95 dark:bg-base-900/95 text-left z-20 shadow-sm space-y-2" data-testid="realtime-ask-user-banner"></div>\'),'
    )
    content = _replace_once(content, old_wrap, new_wrap, "Add _rtAuWrap template helper")

    # 3. Enhance G4 ask_user helpers + _setSttLang live bridge notification + voice-native ask_user resolver
    old_g4_au = (
        'let _auPrevChat=ue(),_auSeq=0,_auActiveTurn=null;'
        'const _srvBusy=u(!1),_hasSpoken=u(!1),_sttLocal=u(_sttNorm(c()?.audio?.stt?.language)),'
        '_setSttLang=async v=>{const next=_sttNorm(v);r(_sttLocal,next);const cur=c()||{},curA=cur.audio||{},'
        'nextA={...curA,stt:{...(curA.stt||{}),language:next}};Bn.set({...cur,audio:nextA});if(localStorage?.token){try{await ic(localStorage.token,{ui:{audio:nextA}})}catch(err){Nt.error(String(err))}}},'
        '_auCur=()=>{const a0=_auProp?.();return a0?.show&&!me()?a0:null},'
        '_auClr=()=>{_auSeq+=1,_auActiveTurn=null,r(_auSub,!1),r(_auRes,!1),r(_srvBusy,!1),r(_hasSpoken,!1)},'
        '_auBlk=()=>Boolean(_auCur())||e(_auSub),'
        '_auMatchTurn=(evtMsgId,evtChatId)=>{if(!_auActiveTurn)return!1;if(_auActiveTurn.msgId&&evtMsgId&&_auActiveTurn.msgId!==evtMsgId)return!1;if(_auActiveTurn.chatId&&evtChatId&&_auActiveTurn.chatId!==evtChatId)return!1;return!0},'
        '_auRun=async(kind,detail)=>{const cur=_auCur();if(!cur||e(_auSub))return!1;'
    )
    # Check exact signature in file (_auRun may return void currently)
    old_g4_au_actual = (
        'let _auPrevChat=ue(),_auSeq=0,_auActiveTurn=null;'
        'const _srvBusy=u(!1),_hasSpoken=u(!1),_sttLocal=u(_sttNorm(c()?.audio?.stt?.language)),'
        '_setSttLang=async v=>{const next=_sttNorm(v);r(_sttLocal,next);const cur=c()||{},curA=cur.audio||{},'
        'nextA={...curA,stt:{...(curA.stt||{}),language:next}};Bn.set({...cur,audio:nextA});if(localStorage?.token){try{await ic(localStorage.token,{ui:{audio:nextA}})}catch(err){Nt.error(String(err))}}},'
        '_auCur=()=>{const a0=_auProp?.();return a0?.show&&!me()?a0:null},'
        '_auClr=()=>{_auSeq+=1,_auActiveTurn=null,r(_auSub,!1),r(_auRes,!1),r(_srvBusy,!1),r(_hasSpoken,!1)},'
        '_auBlk=()=>Boolean(_auCur())||e(_auSub),'
        '_auMatchTurn=(evtMsgId,evtChatId)=>{if(!_auActiveTurn)return!1;if(_auActiveTurn.msgId&&evtMsgId&&_auActiveTurn.msgId!==evtMsgId)return!1;if(_auActiveTurn.chatId&&evtChatId&&_auActiveTurn.chatId!==evtChatId)return!1;return!0},'
        '_auRun=async(kind,detail)=>{const cur=_auCur();if(!cur||e(_auSub))return;const seq=++_auSeq,'
        'defMsgId=cur.messageId||(typeof cur.id==="string"&&cur.id.includes(":")?cur.id.split(":")[0]:null)||Fe||null,'
        'turn={seq,msgId:defMsgId,chatId:cur.chatId||ue()||null,finishedEarly:!1};_auActiveTurn=turn,r(_auSub,!0),r(_auRes,!1);'
        'try{const out=kind==="confirm"?await cur.onConfirm?.(detail):await cur.onCancel?.();'
        'const ok=out===void 0?!0:typeof out==="object"&&out!==null?Boolean(out.ok):Boolean(out);'
        'if(!ok){if(_auActiveTurn?.seq===seq)_auActiveTurn=null;r(_auKey,e(_auKey)+1);return}'
        'if(out&&typeof out==="object"){if(out.messageId&&!turn.msgId)turn.msgId=out.messageId;if(out.chatId&&!turn.chatId)turn.chatId=out.chatId}'
        'const resumed=typeof out==="object"&&out!==null&&"resumed"in out?Boolean(out.resumed):!0;'
        'if(_auActiveTurn?.seq===seq&&!turn.finishedEarly&&resumed&&d()&&!e(xe)&&!_auCur()){r(_auRes,!0),r(_srvBusy,!0)}'
        'else if(_auActiveTurn?.seq===seq){_auActiveTurn=null}}'
        'catch{if(_auActiveTurn?.seq===seq)_auActiveTurn=null;r(_auKey,e(_auKey)+1)}finally{r(_auSub,!1)}};'
    )
    new_g4_au = (
        'let _auPrevChat=ue(),_auSeq=0,_auActiveTurn=null,_auVoiceEpoch=0,_auLastPromptId="",_auPromptCtrl=null,_auListenAfterMs=0,'
        '_auQIdx=0,_auRetries=0,_auAnswers={};'
        'const _srvBusy=u(!1),_hasSpoken=u(!1),_auVoiceSt=u("idle"),_auAnsStt=u(!1),_rtAu=u(null),_sttLocal=u(_sttNorm(c()?.audio?.stt?.language)),'
        '_setSttLang=async v=>{const next=_sttNorm(v);r(_sttLocal,next);me()?.setSttLanguage?.(next||"auto");'
        'const cur=c()||{},curA=cur.audio||{},nextA={...curA,stt:{...(curA.stt||{}),language:next}};Bn.set({...cur,audio:nextA});'
        'if(typeof window<"u")window.__owuiSyncCoachLangFromStt?.(next);'
        'if(localStorage?.token){try{await ic(localStorage.token,{ui:{audio:nextA}})}catch(err){Nt.error(String(err))}}},'
        '_auCur=()=>{const a0=_auProp?.();return a0?.show&&!me()?a0:null},'
        '_auVoiceStopPrompt=()=>{_auVoiceEpoch+=1;if(_auPromptCtrl){try{_auPromptCtrl.abort()}catch{}_auPromptCtrl=null}},'
        '_auClr=()=>{_auSeq+=1,_auActiveTurn=null,_auLastPromptId="",_auQIdx=0,_auRetries=0,_auAnswers={},'
        '_auVoiceStopPrompt(),r(_auVoiceSt,"idle"),r(_auAnsStt,!1),r(_auSub,!1),r(_auRes,!1),r(_srvBusy,!1),r(_hasSpoken,!1)},'
        '_auBlk=()=>Boolean(_auCur())||e(_auSub),'
        '_auListenAllowed=()=>Boolean(_auCur())&&!e(_auSub)&&!e(_auRes)&&!e(_auAnsStt)&&((e(_auVoiceSt)==="listening_answer"&&Date.now()>=_auListenAfterMs)||((c()?.voiceInterruption??!1)&&(e(_auVoiceSt)==="speaking_question"||e(_auVoiceSt)==="retrying"))),'
        '_auMatchTurn=(evtMsgId,evtChatId)=>{if(!_auActiveTurn)return!1;if(_auActiveTurn.msgId&&evtMsgId&&_auActiveTurn.msgId!==evtMsgId)return!1;if(_auActiveTurn.chatId&&evtChatId&&_auActiveTurn.chatId!==evtChatId)return!1;return!0},'
        '_auNormTxt=v=>String(v??"").replace(/[\\u0966-\\u096F]/g,ch=>String(ch.charCodeAt(0)-0x0966)).toLowerCase().replace(/[^\\w\\s\\u0900-\\u097F]+/g," ").replace(/\\s+/g," ").trim(),'
        '_auOrdMap={"1":1,one:1,first:1,"1st":1,"\\u092a\\u0939\\u0932\\u093e":1,"\\u092a\\u0939\\u0932\\u0940":1,"\\u090f\\u0915":1,'
        '"2":2,two:2,second:2,"2nd":2,"\\u0926\\u0942\\u0938\\u0930\\u093e":2,"\\u0926\\u0942\\u0938\\u0930\\u0940":2,"\\u0926\\u094b":2,'
        '"3":3,three:3,third:3,"3rd":3,"\\u0924\\u0940\\u0938\\u0930\\u093e":3,"\\u0924\\u0940\\u0938\\u0930\\u0940":3,"\\u0924\\u0940\\u0928":3,'
        '"4":4,four:4,fourth:4,"4th":4,"\\u091a\\u094c\\u0925\\u093e":4,"\\u091a\\u093e\\u0930":4,"5":5,five:5,fifth:5,"5th":5,"6":6,six:6,sixth:6,"7":7,seven:7,seventh:7,"8":8,eight:8,eighth:8,"9":9,nine:9,ninth:9,"10":10,ten:10,tenth:10},'
        '_auBuildPromptText=(cur,qIdx=0)=>{const qs=Array.isArray(cur?.questions)?cur.questions:[];const q=qs[qIdx];if(!q)return"";'
        'const parts=[];parts.push(qs.length>1?`Question ${qIdx+1} of ${qs.length}: ${q.question}`:String(q.question||"").trim());'
        'const opts=Array.isArray(q.options)?q.options:[];'
        'if(opts.length){parts.push(opts.map((o,idx)=>`Option ${idx+1}: ${o.label}.`).join(" "));'
        'const ao=q.allow_other??cur.allowOther??!0;parts.push(ao?"You can say an option number or label, give your own answer, or say cancel or change the topic.":"Please say an option number or option name, or say cancel or change the topic.")}'
        'else parts.push("You can answer out loud, or say cancel or change the topic.");return parts.filter(Boolean).join(" ")},'
        '_auResolveSpeech=(utt,q,allowDef=!0)=>{const raw=String(utt??"").trim(),norm=_auNormTxt(raw),opts=Array.isArray(q?.options)?q.options:[],'
        'allowOther=opts.length===0?!0:Boolean(q?.allow_other??allowDef),noise=new Set(["um","uh","hmm","hm","err","ah","oh","mm","uhh"]);'
        'if(!norm||noise.has(norm))return{kind:"invalid",reason:"empty",prompt:"I didn\'t catch a clear answer. Could you please repeat your choice, or say cancel?"};'
        'const exact=[];opts.forEach((o,i)=>{const on=_auNormTxt(o?.label);on&&on===norm&&exact.push([i,o])});'
        'if(exact.length===1)return{kind:"option",optionIndex:exact[0][0],option:exact[0][1]};'
        'const low=raw.toLowerCase().trim(),topicPfx=["change topic","change the topic","switch topic","switch the topic","new topic","different topic","let\'s talk about","lets talk about","talk about something else","actually instead","instead tell me","actually tell me","\\u0926\\u0942\\u0938\\u0930\\u093e \\u0938\\u0935\\u093e\\u0932","\\u0935\\u093f\\u0937\\u092f \\u092c\\u0926\\u0932\\u094b"];'
        'if(topicPfx.some(p=>low.startsWith(p)||norm.startsWith(_auNormTxt(p))))return{kind:"topic_change",text:raw};'
        'const cancelPhr=["cancel","never mind","nevermind","stop asking","skip this","skip that","skip question","forget it","forget that","don\'t ask","do not ask","abort question","\\u0930\\u0926\\u094d\\u0926 \\u0915\\u0930\\u094b","\\u0915\\u0948\\u0902\\u0938\\u0932","\\u0930\\u0939\\u0928\\u0947 \\u0926\\u094b","\\u091b\\u094b\\u0921\\u093c\\u094b","\\u092e\\u0924 \\u092a\\u0942\\u091b\\u094b"];'
        'if(cancelPhr.some(p=>{const pn=_auNormTxt(p);return norm===pn||norm.startsWith(pn+" ")}))return{kind:"cancel",reason:"explicit_cancel"};'
        'if(opts.length){let num=_auOrdMap[norm]??null;'
        'if(num===null){const mp=norm.match(/^(?:option|choice|number|no|pick|select|choose|i want|give me|go with|the)\\s+(?:option\\s+)?([a-z0-9\\u0900-\\u097F]+)(?:\\s+one)?$/)||norm.match(/^([a-z0-9\\u0900-\\u097F]+)\\s+(?:one|option|choice)$/)||norm.match(/^(?:\\u0935\\u093f\\u0915\\u0932\\u094d\\u092a|\\u0911\\u092a\\u094d\\u0936\\u0928|\\u0928\\u0902\\u092c\\u0930)\\s+([a-z0-9\\u0900-\\u097F]+)$/);'
        'if(mp){const tk=mp[1];num=_auOrdMap[tk]??(/^\\d+$/.test(tk)?Number(tk):null)}else if(/^\\d+$/.test(norm))num=Number(norm)}'
        'if(num!==null){if(num>=1&&num<=opts.length)return{kind:"option",optionIndex:num-1,option:opts[num-1]};'
        'return{kind:"invalid",reason:"option_out_of_range",prompt:`Option ${num} is not valid. Please choose between 1 and ${opts.length}, or say cancel.`}}'
        'const hits=new Set,np=` ${norm} `;opts.forEach((o,i)=>{const on=_auNormTxt(o?.label);if(on&&(np.includes(` ${on} `)||on.length>=3&&norm.includes(on)))hits.add(i)});'
        'for(const tk of norm.split(" ")){const n0=_auOrdMap[tk];n0>=1&&n0<=opts.length&&hits.add(n0-1)}'
        'const hArr=[...hits].sort((a,b)=>a-b);if(hArr.length===1&&!/\\b(?:or|\\u092f\\u093e)\\b/.test(norm))return{kind:"option",optionIndex:hArr[0],option:opts[hArr[0]]};'
        'if(hArr.length>=2){const nm=hArr.slice(0,3).map(i=>`Option ${i+1} (${opts[i].label})`).join(", ");return{kind:"ambiguous",matches:hArr,prompt:`That could match ${nm}. Which one would you like?`}}}'
        'const qSt=["what is ","what\'s ","who is ","who\'s ","where is ","when did ","why does ","how do ","how does ","how to ","can you explain ","tell me about ","explain ","calculate "];'
        'if(qSt.some(s=>low.startsWith(s)))return{kind:"topic_change",text:raw};'
        'if(allowOther){if(norm.length<2)return{kind:"invalid",reason:"too_short",prompt:"Please give a fuller answer, pick an option, or say cancel."};return{kind:"other",text:raw}}'
        'const oSum=opts.slice(0,3).map((o,i)=>`${i+1} for ${o.label}`).join(", ");return{kind:"invalid",reason:"no_option_match",prompt:`I didn\'t match that to an available option. Please say ${oSum}, or say cancel.`}},'
        '_auRun=async(kind,detail)=>{const cur=_auCur();if(!cur||e(_auSub))return!1;_auVoiceStopPrompt();r(_auVoiceSt,"submitting");'
        'const seq=++_auSeq,defMsgId=cur.messageId||(typeof cur.id==="string"&&cur.id.includes(":")?cur.id.split(":")[0]:null)||Fe||null,'
        'turn={seq,msgId:defMsgId,chatId:cur.chatId||ue()||null,finishedEarly:!1};_auActiveTurn=turn,r(_auSub,!0),r(_auRes,!1);'
        'try{const out=kind==="confirm"?await cur.onConfirm?.(detail):await cur.onCancel?.();'
        'const ok=out===void 0?!0:typeof out==="object"&&out!==null?Boolean(out.ok):Boolean(out);'
        'if(!ok){if(_auActiveTurn?.seq===seq)_auActiveTurn=null;r(_auKey,e(_auKey)+1);return!1}'
        'if(out&&typeof out==="object"){if(out.messageId&&!turn.msgId)turn.msgId=out.messageId;if(out.chatId&&!turn.chatId)turn.chatId=out.chatId}'
        'const resumed=typeof out==="object"&&out!==null&&"resumed"in out?Boolean(out.resumed):!0;'
        'if(_auActiveTurn?.seq===seq&&!turn.finishedEarly&&resumed&&d()&&!e(xe)&&!_auCur()){r(_auRes,!0),r(_srvBusy,!0),r(_auVoiceSt,"resuming")}else if(_auActiveTurn?.seq===seq){_auActiveTurn=null;r(_auVoiceSt,"idle")}return!0}'
        'catch{if(_auActiveTurn?.seq===seq)_auActiveTurn=null;r(_auKey,e(_auKey)+1);return!1}finally{r(_auSub,!1)}};'
        'typeof window<"u"&&(window.__owuiSetSttLanguage=_setSttLang);'
    )
    content = _replace_once(content, old_g4_au_actual, new_g4_au, "Enhance G4 ask_user & STT helpers")

    # 4. Update yt(), zt(), and Mt() in G4 so voice-native ask_user speaks & listens properly
    old_zt_yt = (
        'zt=async vt=>{if(!vt||vt.size<100)return;await $a();const xt=bp(vt,_blobName(vt)),'
        '_scOn=localStorage.getItem("speech_coach_enabled")==="true",'
        '_sttLang=_sttNorm(e(_sttLocal)??c()?.audio?.stt?.language)||void 0,'
        'Qe=await(_scOn&&window.__owuiTranscribeCoach?window.__owuiTranscribeCoach(localStorage.token,xt,_sttLang):im(localStorage.token,xt,_sttLang)).catch(pt=>(Nt.error(`${pt}`),null));'
        'if(Qe&&(Qe.text,Qe.text!=="")){if(_auBlk())return;r(_srvBusy,!0),r(_hasSpoken,!1);try{const pt=await U()(window.__owuiFormatCoachPrompt?window.__owuiFormatCoachPrompt(Qe):Qe.text,{_raw:!0});'
        'if(!pt||pt.status==="rejected"||pt.status==="deferred")r(_srvBusy,!1)}catch(err){r(_srvBusy,!1);throw err}}},'
        'yt=async(vt=!0)=>{if(d()&&!e(xe)){const wav=_cap.mode==="pcm"&&Ie?_wavBlob(_cap.segs,_cap.total):null;const mrChunks=_cap.mode==="mr"&&Ie?Se.slice(0):[];'
        '_cap.segs=[];_cap.total=0;Se=[];_cap.rec=!1;if(Ie){Ie=!1;const payload=wav||(mrChunks.length?new Blob(mrChunks,{type:_cap.mrMime||"audio/webm"}):null);'
        'if(payload&&!_auBlk()){r(ee,!0);r(P,null);if(B){const pt=it();De([{type:"image",url:pt}])}try{await zt(payload)}finally{r(ee,!1)}}}vt&&d()&&!e(xe)&&lt()}else{'
    )
    new_zt_yt = (
        'zt=async vt=>{if(!vt||vt.size<100)return;await $a();const xt=bp(vt,_blobName(vt)),'
        '_scOn=localStorage.getItem("speech_coach_enabled")==="true",'
        '_sttLang=_sttNorm(e(_sttLocal)??c()?.audio?.stt?.language)||void 0,'
        'Qe=await(_scOn&&window.__owuiTranscribeCoach?window.__owuiTranscribeCoach(localStorage.token,xt,_sttLang):im(localStorage.token,xt,_sttLang)).catch(pt=>(Nt.error(`${pt}`),null));'
        'if(Qe&&(Qe.text,Qe.text!=="")){if(_auCur()){if(e(_auSub)||e(_auVoiceSt)==="submitting"||e(_auVoiceSt)==="cancelling_topic")return;await _auHandleVoiceAnswer(Qe.text);return}'
        'if(_auBlk())return;r(_srvBusy,!0),r(_hasSpoken,!1);try{const pt=await U()(window.__owuiFormatCoachPrompt?window.__owuiFormatCoachPrompt(Qe):Qe.text,{_raw:!0});'
        'if(!pt||pt.status==="rejected"||pt.status==="deferred")r(_srvBusy,!1)}catch(err){r(_srvBusy,!1);throw err}}},'
        'yt=async(vt=!0)=>{if(d()&&!e(xe)){const wav=_cap.mode==="pcm"&&Ie?_wavBlob(_cap.segs,_cap.total):null;const mrChunks=_cap.mode==="mr"&&Ie?Se.slice(0):[];'
        '_cap.segs=[];_cap.total=0;Se=[];_cap.rec=!1;if(Ie){Ie=!1;const payload=wav||(mrChunks.length?new Blob(mrChunks,{type:_cap.mrMime||"audio/webm"}):null);'
        'const _auCanCap=Boolean(_auCur())&&!e(_auSub)&&!e(_auRes)&&!e(_auAnsStt)&&(e(_auVoiceSt)==="listening_answer"||((c()?.voiceInterruption??!1)&&(e(_auVoiceSt)==="speaking_question"||e(_auVoiceSt)==="retrying")));'
        'if(payload&&(!_auBlk()||_auCanCap)){const _auCapTurn=Boolean(_auCur());_auCapTurn?r(_auAnsStt,!0):r(ee,!0);r(P,null);if(B){const pt=it();De([{type:"image",url:pt}])}try{await zt(payload)}finally{_auCapTurn?r(_auAnsStt,!1):r(ee,!1)}}}vt&&d()&&!e(xe)&&lt()}else{'
    )
    content = _replace_once(content, old_zt_yt, new_zt_yt, "Update zt and yt for ask_user voice capture")

    old_mt = (
        'const _ab=_auBlk(),_busy=e(D)||_ab||e(_auRes)||e(ee)||((e(_srvBusy)||e(fe))&&!(c()?.voiceInterruption??!1));'
        '_busy?(Qe.maxDecibels=0,Qe.minDecibels=-1):(Qe.minDecibels=Ct,Qe.maxDecibels=-30);'
        'Qe.getByteTimeDomainData(Qt),Qe.getByteFrequencyData(Dt),r(he,Ze(Qt)),_busy&&r(he,0),'
        '(e(D)||_ab||e(_auRes))&&e(z)&&(r(z,!1),Ie=!1,Se=[],te&&te.state==="recording"&&te.stop()),'
    )
    new_mt = (
        'const _auCanListen=_auListenAllowed(),'
        '_ab=_auBlk()&&!_auCanListen,'
        '_busy=e(D)||_ab||e(_auRes)||e(_auSub)||e(_auAnsStt)||(!_auCanListen&&(e(ee)||((e(_srvBusy)||e(fe))&&!(c()?.voiceInterruption??!1))));'
        '_busy?(Qe.maxDecibels=0,Qe.minDecibels=-1):(Qe.minDecibels=Ct,Qe.maxDecibels=-30);'
        'Qe.getByteTimeDomainData(Qt),Qe.getByteFrequencyData(Dt),r(he,Ze(Qt)),_busy&&r(he,0),'
        '(e(D)||_ab||e(_auRes))&&e(z)&&(r(z,!1),Ie=!1,Se=[],te&&te.state==="recording"&&te.stop()),'
    )
    content = _replace_once(content, old_mt, new_mt, "Update Mt VAD loop for ask_user listening window")
    content = _apply_v3b_capture_fixes(content, from_v3=False)

    # Also ensure barge-in in Mt cancels active _auPromptCtrl when interrupting ask_user question without aborting Turn 1
    old_mt_barge = '(te&&te.state!=="recording"&&te.start(),e(z)||(r(z,!0),$e()),ga=Date.now());'
    new_mt_barge = (
        '(te&&te.state!=="recording"&&te.start(),e(z)||(r(z,!0),_auCur()?((e(_auVoiceSt)==="speaking_question"||e(_auVoiceSt)==="retrying")&&'
        '(_auVoiceStopPrompt(),r(_auVoiceSt,"listening_answer")),$e(!1)):$e()),ga=Date.now());'
    )
    content = _replace_once(content, old_mt_barge, new_mt_barge, "Handle barge-in during spoken ask_user prompt")

    # 5. Rewrite G4 TTS synthesis scheduler, retry/isolation, audio lifecycle, & _auSpeakPrompt
    old_tts_block_start = 'let st={},Ee={},Fe="",Ye=null;const Te=()=>'
    old_tts_block_end = '(!dt.id||dt.id===Fe||dt.reason==="sync_idle")&&$e(!1))}'
    tts_i = content.find(old_tts_block_start)
    tts_j = content.find(old_tts_block_end, tts_i)
    if tts_i < 0 or tts_j < 0:
        raise RuntimeError("Could not locate G4 TTS block bounds in B1EqPYAs.js")
    tts_j += len(old_tts_block_end)

    new_tts_block = (
        'let st={},Ee={},Fe="",Ye=null,_ttsEpoch=0,_ttsMsgMeta={},_ttsQueues={},_ttsPendingSynth=[],_ttsInFlight=new Set(),'
        '_ttsLoopActive="",_ttsLoopSig=null,_ttsUserAbortedMsg="",_ttsPlayingMsg="",_ttsDiagnostics={},_playCtrl=null;'
        'const _hasActiveTtsFor=mid=>Boolean(mid&&(_ttsPlayingMsg===mid||(_playCtrl&&!_playCtrl.settled&&(!_playCtrl.msgId||_playCtrl.msgId===mid))||'
        '(pe[mid]&&pe[mid].some(r0=>!r0.cancelled&&r0.status!=="failed"&&r0.status!=="cancelled"))||'
        '_ttsPendingSynth.some(j0=>j0.msgId===mid&&!j0.rec.cancelled)||[..._ttsInFlight].some(k0=>k0.startsWith(`${mid}:`)))),'
        '_ttsCfg=()=>{const rawMc=Number(c()?.audio?.tts?.maxConcurrent??2);'
        'return{maxConcurrent:Number.isFinite(rawMc)?Math.max(1,Math.min(4,Math.floor(rawMc))):2,maxRetries:3,baseDelayMs:300,maxDelayMs:4e3}},'
        '_syncDbg=()=>{typeof window<"u"&&(window.__owuiVoiceDebug={ttsInFlight:_ttsInFlight.size,ttsQueued:_ttsPendingSynth.length,'
        'ttsMaxConcurrent:_ttsCfg().maxConcurrent,ttsDiagnostics:{..._ttsDiagnostics},ttsMeta:{..._ttsMsgMeta},'
        'askUserVoiceState:e(_auVoiceSt),speaking:e(fe),listening:e(z),realtimeAskUser:me()?.askUser??null})},'
        '_revokeRecUrl=rec=>{if(rec?.blobCreated&&rec.audioUrl){try{URL.revokeObjectURL(rec.audioUrl)}catch{}rec.audioUrl=null,rec.blobCreated=!1}},'
        '_abortSignalWait=(ms,sig)=>new Promise(res=>{if(sig?.aborted){res(!1);return}let done=!1;'
        'const tm=setTimeout(()=>{if(!done){done=!0;sig?.removeEventListener("abort",onA);res(!0)}},ms),'
        'onA=()=>{if(!done){done=!0;clearTimeout(tm);res(!1)}};sig?.addEventListener("abort",onA,{once:!0})}),'
        '_parseRetryAfter=(hdr,fb)=>{if(!hdr)return fb;const sec=Number(hdr);if(Number.isFinite(sec)&&sec>=0)return Math.min(4e3,Math.max(80,sec*1e3));return fb},'
        '_ttsSynthesizeOnce=async(text,sig)=>{if(c()?.audio?.tts?.engine==="browser-kokoro"){'
        'const src=await m().generate({text,voice:Te()});return{src,blob:!1}}'
        'const _coachTtsLang=typeof window<"u"?window.__owuiGetCoachTtsLanguage?.():null;'
        'const res=await fetch(`${B0}/speech`,{method:"POST",headers:{Authorization:`Bearer ${localStorage.token}`,"Content-Type":"application/json"},'
        'body:JSON.stringify({input:text,voice:Te(),...(_coachTtsLang?{language:_coachTtsLang}:{})}),signal:sig});'
        'if(!res.ok){let msg=`HTTP ${res.status}`;try{const j0=await res.json();msg=j0?.detail||msg}catch{}'
        'const err=new Error(String(msg));err.status=res.status;err.retryAfter=_parseRetryAfter(res.headers?.get?.("Retry-After"),0);throw err}'
        'const blob=await res.blob();return{src:URL.createObjectURL(blob),blob:!0}},'
        '_ttsSynthesizeWithRetry=async(rec,sig)=>{const cfg=_ttsCfg(),linked=new AbortController;'
        'rec.abortCtrl=linked;const onP=()=>linked.abort();sig?.addEventListener("abort",onP,{once:!0});'
        'sig?.aborted&&linked.abort();let lastErr=null,retryable=!1;'
        'try{if(c()?.showEmojiInCall??!1){const em=await gp(localStorage.token,W(),rec.text,ue()).catch(()=>null);em&&(rec.emoji=em)}'
        'if(c().audio?.tts?.engine!=="browser-kokoro"&&!w()?.audio?.tts?.engine){rec.status="ready";rec.synthFallback=!0;return!0}'
        'for(let att=0;att<=cfg.maxRetries;att++){if(linked.signal.aborted||rec.cancelled){rec.status="cancelled";return!1}'
        'try{rec.attempts=att+1;const out=await _ttsSynthesizeOnce(rec.text,linked.signal);'
        'if(linked.signal.aborted||rec.cancelled){out.blob&&URL.revokeObjectURL(out.src);rec.status="cancelled";return!1}'
        'rec.audioUrl=out.src,rec.blobCreated=Boolean(out.blob),rec.status="ready";return!0}'
        'catch(err){if(linked.signal.aborted||rec.cancelled||err?.name==="AbortError"){rec.status="cancelled";return!1}'
        'lastErr=err;const st0=Number(err?.status||0);'
        'const perm=st0>=400&&st0<500&&st0!==408&&st0!==429;retryable=!perm;'
        'if(perm||att>=cfg.maxRetries)break;'
        'const exp=Math.min(cfg.maxDelayMs,cfg.baseDelayMs*2**att+Math.floor(Math.random()*120));'
        'const waitMs=err?.retryAfter?Math.max(exp,err.retryAfter):exp;'
        'if(!await _abortSignalWait(waitMs,linked.signal)){rec.status="cancelled";return!1}}}'
        'rec.status="failed",rec.error=String(lastErr?.message||lastErr||"TTS synthesis failed");'
        '(_ttsDiagnostics[rec.msgId]??=[]).push({chunkIndex:rec.idx,status:Number(lastErr?.status||0),message:rec.error,retryable,attempts:rec.attempts});'
        'const mm=_ttsMsgMeta[rec.msgId];mm&&!mm.failedIndices.includes(rec.idx)&&mm.failedIndices.push(rec.idx);'
        'Nt.error(`Speech chunk ${rec.idx+1} failed: ${rec.error}`);return!1}finally{sig?.removeEventListener("abort",onP),_syncDbg()}},'
        '_pumpTtsSynth=()=>{const cfg=_ttsCfg();_ttsPendingSynth=_ttsPendingSynth.filter(item=>!item.rec.cancelled&&item.sig&&!item.sig.aborted&&item.epoch===(_ttsMsgMeta[item.msgId]?.epoch??item.epoch));'
        'while(_ttsInFlight.size<cfg.maxConcurrent&&_ttsPendingSynth.length>0){'
        '_ttsPendingSynth.sort((a,b)=>(a.msgId===Fe?0:1)-(b.msgId===Fe?0:1)||a.rec.idx-b.rec.idx);'
        'const job=_ttsPendingSynth.shift();if(!job||job.rec.cancelled||job.sig.aborted)continue;'
        'job.rec.status="synthesizing",_ttsInFlight.add(job.rec.key),_syncDbg();'
        '_ttsSynthesizeWithRetry(job.rec,job.sig).finally(()=>{_ttsInFlight.delete(job.rec.key),'
        '(job.rec.cancelled||job.sig.aborted||job.epoch!==(_ttsMsgMeta[job.msgId]?.epoch))&&_revokeRecUrl(job.rec),'
        '_syncDbg(),_pumpTtsSynth()})}},'
        '_cancelTtsJobs=(keepMsgId=null)=>{_ttsPendingSynth=_ttsPendingSynth.filter(item=>{if(keepMsgId&&item.msgId===keepMsgId)return!0;item.rec.cancelled=!0;item.rec.abortCtrl?.abort();_revokeRecUrl(item.rec);return!1});'
        'for(const[mid,q0]of Object.entries(_ttsQueues)){if(keepMsgId&&mid===keepMsgId)continue;for(const rec of q0){rec.cancelled=!0;rec.abortCtrl?.abort();_revokeRecUrl(rec)}delete _ttsQueues[mid];st[mid]=!0}_syncDbg()},'
        '_stopActiveAudioElement=(reason="interrupted")=>{if(_playCtrl){const c0=_playCtrl;c0.intendedPause=!0,clearTimeout(c0.pauseTimer),c0.finish({status:reason})}'
        'const Qe=e(V);Qe&&(Qe.onplaying=null,Qe.onwaiting=null,Qe.onended=null,Qe.onerror=null,Qe.onpause=null,Qe.muted=!0,Qe.pause(),Qe.currentTime=0)},'
        'Te=()=>e(K)?.info?.meta?.tts?.voice?e(K).info.meta.tts.voice:c()?.audio?.tts?.defaultVoice===w().audio.tts.voice?c()?.audio?.tts?.voice??w()?.audio?.tts?.voice:w()?.audio?.tts?.voice,'
        'de=(vt,sig=Me.signal)=>{if(!d())return Promise.resolve({status:"aborted"});return new Promise(Qe=>{let pt=null,settled=!1;'
        'const Dt=(st0={status:"ended"})=>{if(settled)return;settled=!0,clearInterval(Qt),sig?.removeEventListener("abort",onA),Ye===pt&&(Le(),Ye=null),Qe(st0)},'
        'onA=()=>{try{speechSynthesis.cancel()}catch{}Dt({status:"aborted"})},'
        'Qt=setInterval(()=>{const ga=speechSynthesis.getVoices();if(!ga.length)return;clearInterval(Qt);if(sig?.aborted){onA();return}'
        'pt=new SpeechSynthesisUtterance(vt),Ye=pt,pt.rate=c().audio?.tts?.playbackRate??1;'
        'const Zt=ga.find(Mt=>Mt.voiceURI===Te());Zt&&(pt.voice=Zt),pt.onstart=pt.onresume=()=>{Ye===pt&&!sig?.aborted&&r(oe,!0)},'
        'pt.onpause=()=>{Ye===pt&&Le()},pt.onend=()=>Dt({status:"ended"}),pt.onerror=()=>Dt({status:"error"}),speechSynthesis.speak(pt)},100);'
        'sig?.addEventListener("abort",onA,{once:!0}),sig?.aborted&&onA()})},'
        'Ae=(vt,sig=Me.signal)=>d()?new Promise(xt=>{const Qe=e(V);if(!Qe){xt({status:"error"});return}'
        'if(sig?.aborted||vt?.cancelled){_revokeRecUrl(vt);xt({status:"aborted"});return}'
        'const src=typeof vt==="string"?vt:vt?.audioUrl||vt?.src||"";if(!src){xt({status:"error"});return}'
        'if(_playCtrl&&!_playCtrl.settled){_playCtrl.intendedPause=!0;_playCtrl.finish({status:"replaced"})}'
        'const ctrl={key:vt?.key||"",msgId:vt?.msgId||"",audio:Qe,settled:!1,intendedPause:!1,pauseTimer:null,resumeTried:!1,finish:null};_playCtrl=ctrl;'
        'const cleanup=()=>{clearTimeout(ctrl.pauseTimer),ctrl.pauseTimer=null,Qe.onplaying=null,Qe.onwaiting=null,Qe.onended=null,Qe.onerror=null,Qe.onpause=null,'
        'sig?.removeEventListener("abort",onAbort),_playCtrl===ctrl&&(_playCtrl=null),typeof vt==="object"&&_revokeRecUrl(vt)},'
        'settle=res=>{if(ctrl.settled)return;ctrl.settled=!0,Le(),cleanup(),setTimeout(()=>xt(res),40)},'
        'onAbort=()=>{ctrl.intendedPause=!0;try{Qe.muted=!0,Qe.pause(),Qe.currentTime=0}catch{}settle({status:"aborted"})};ctrl.finish=settle;'
        'Qe.dataset&&(Qe.dataset.ttsKey=ctrl.key),Qe.src=src,Qe.muted=!1,Qe.playbackRate=c().audio?.tts?.playbackRate??1;'
        'Qe.onplaying=()=>{if(!ctrl.settled){ctrl.resumeTried=!1,clearTimeout(ctrl.pauseTimer),ctrl.pauseTimer=null,le(Qe)}},'
        'Qe.onwaiting=Le,'
        'Qe.onended=()=>{settle({status:"ended"})},'
        'Qe.onerror=()=>{ctrl.intendedPause||settle({status:"error",error:Qe.error||null})},'
        'Qe.onpause=()=>{if(ctrl.settled||ctrl.intendedPause||Qe.ended)return;Le();'
        'ctrl.pauseTimer=setTimeout(()=>{if(ctrl.settled||!Qe.paused||Qe.ended)return;'
        'if(!ctrl.resumeTried){ctrl.resumeTried=!0;Qe.play().catch(()=>{})}'
        'ctrl.pauseTimer=setTimeout(()=>{if(!ctrl.settled&&Qe.paused&&!Qe.ended){ctrl.intendedPause=!0;settle({status:"paused_timeout"})}},3500)},400)},'
        'sig?.addEventListener("abort",onAbort,{once:!0}),Qe.play().catch(Qt=>{ctrl.intendedPause||settle({status:"error",error:Qt})})'
        '}):Promise.resolve({status:"ended"}),$e=async(vt=!0)=>{if(me())return me().stopSpeaking();'
        'if(vt&&!_auCur()&&Fe)_ttsUserAbortedMsg=Fe;_ttsPlayingMsg="";_ttsLoopActive="";_ttsLoopSig=null;'
        'r(fe,!1),r(_hasSpoken,!1),Le(),$();const xt=Ye;_stopActiveAudioElement(vt?"interrupted":"aborted");_cancelTtsJobs(null);'
        'Me.abort(),vt&&ie&&!_auCur()&&G()(),xt&&(speechSynthesis.cancel(),Ye=null)};let Me=new AbortController;'
        'const Oe=new Map,at=new Map;let pe={};'
        'const Xe=async(vt,xt)=>{_ttsLoopActive=vt;_ttsLoopSig=xt;try{for(;!xt.aborted;){const q0=pe[vt];if(q0&&q0.length>0){const rec=q0[0];'
        'if(rec.status==="failed"||rec.status==="cancelled"){q0.shift();continue}'
        'if(rec.status!=="ready"){await new Promise(rs=>setTimeout(rs,50));continue}'
        'q0.shift(),r(_hasSpoken,!0);(c()?.showEmojiInCall??!1)&&rec.emoji?r(P,rec.emoji):r(P,null);'
        'let playRes={status:"ended"};'
        '_ttsPlayingMsg=vt;try{if(rec.synthFallback){playRes=await de(rec.text,xt)}else{playRes=await Ae(rec,xt)}}finally{if(_ttsPlayingMsg===vt)_ttsPlayingMsg=""}'
        'if(playRes.status==="ended"){const mm=_ttsMsgMeta[vt];mm&&(mm.completed+=1)}'
        'else if(playRes.status==="aborted"||playRes.status==="replaced"){break}'
        'await new Promise(rs=>setTimeout(rs,80))}else if((st[vt]||_auCur())&&(!q0||q0.length===0)){if(!_hasActiveTtsFor(vt)){r(fe,!1);break}'
        'await new Promise(rs=>setTimeout(rs,50))}else{await new Promise(rs=>setTimeout(rs,50))}}}finally{if(_ttsLoopSig===xt){_ttsLoopActive="";_ttsLoopSig=null}_syncDbg();_maybeTriggerAskUserAfterPlayback()}},'
        '_speakAskPromptText=async(txt,epoch)=>{const ctrl=new AbortController;_auPromptCtrl=ctrl;const sig=ctrl.signal;'
        'const rec={key:`au:${epoch}`,msgId:"__au__",epoch,idx:0,text:txt,status:"queued",attempts:0,audioUrl:null,blobCreated:!1,emoji:null,abortCtrl:null,cancelled:!1};'
        'r(fe,!0),r(_hasSpoken,!0),_syncDbg();'
        'try{if(c().audio?.tts?.engine!=="browser-kokoro"&&!w()?.audio?.tts?.engine){await de(txt,sig)}else{'
        'const ok=await _ttsSynthesizeWithRetry(rec,sig);if(ok&&!sig.aborted&&epoch===_auVoiceEpoch){await Ae(rec,sig)}}}'
        'catch{}finally{rec.cancelled=!0;_revokeRecUrl(rec);if(_auPromptCtrl===ctrl)_auPromptCtrl=null;'
        'if(epoch===_auVoiceEpoch&&!sig.aborted&&_auCur()&&!e(xe)&&d()){r(fe,!1),r(_srvBusy,!1),r(_auVoiceSt,"listening_answer"),_cap.preN=0,_cap.preW=0,_cap.segs=[],_cap.total=0,Se=[],_auListenAfterMs=Date.now()+250,lt()}else if(!(_ttsQueues[Fe]?.length))r(fe,!1);_syncDbg()}},'
        '_auStartPromptCycle=(cur,qIdx=0)=>{if(!cur||!d()||e(xe))return;_auVoiceStopPrompt();const myEp=++_auVoiceEpoch;'
        'r(_auVoiceSt,"speaking_question"),r(_srvBusy,!1);const txt=_auBuildPromptText(cur,qIdx);_syncDbg();_speakAskPromptText(txt,myEp)},'
        '_maybeTriggerAskUserAfterPlayback=()=>{const cur=_auCur();if(!cur||cur.id===_auLastPromptId||_playCtrl||(pe[Fe]&&pe[Fe].length>0))return;'
        '_auLastPromptId=cur.id,_auQIdx=0,_auRetries=0,_auAnswers={},_auStartPromptCycle(cur,0)},'
        '_auHandleVoiceAnswer=async utt=>{const cur=_auCur();if(!cur)return;const qs=Array.isArray(cur.questions)?cur.questions:[];const q=qs[_auQIdx];'
        'if(!q)return;const res=_auResolveSpeech(utt,q,cur.allowOther);'
        'if(res.kind==="option"||res.kind==="other"){_auAnswers[q.id]=res.kind==="option"?{type:"option",option_index:res.optionIndex,label:res.option.label,description:res.option.description||""}:{type:"other",text:res.text};'
        'if(_auQIdx+1<qs.length){_auQIdx+=1,_auRetries=0;_auStartPromptCycle(cur,_auQIdx);return}'
        'const finalAns={..._auAnswers};const ok=await _auRun("confirm",{status:"answered",answers:finalAns});'
        'if(!ok&&_auCur()?.id===cur.id){const ep=++_auVoiceEpoch;r(_auVoiceSt,"retrying");_speakAskPromptText("I could not submit that answer. Please try again or use the options.",ep)}return}'
        'if(res.kind==="invalid"||res.kind==="ambiguous"){_auRetries+=1;'
        'if(_auRetries>=4){const ep=++_auVoiceEpoch;r(_auVoiceSt,"submitting");await _speakAskPromptText("I could not confirm a valid selection. Cancelling this question.",ep).catch(()=>{});await _auRun("cancel");return}'
        'const ep=++_auVoiceEpoch;r(_auVoiceSt,"retrying");_speakAskPromptText(res.prompt||"Could you please repeat that or say cancel?",ep);return}'
        'if(res.kind==="cancel"){await _auRun("cancel");return}'
        'r(_auVoiceSt,"cancelling_topic");const cOk=await _auRun("cancel");'
        'for(let w0=0;w0<25&&(_auCur()||e(_auSub));w0++)await new Promise(rs=>setTimeout(rs,40));'
        'if(_auCur()){r(_auVoiceSt,"listening_answer");return}'
        '_auActiveTurn=null,r(_auRes,!1),r(_auVoiceSt,"idle"),r(_srvBusy,!0),r(_hasSpoken,!1);'
        'try{const sub=await U()(res.text,{_raw:!0});if(!sub||sub.status==="rejected"||sub.status==="deferred")r(_srvBusy,!1)}catch(err){r(_srvBusy,!1);throw err}},'
        'ye=async vt=>{const{id:xt}=vt.detail||{};_ttsUserAbortedMsg="";_auMatchTurn(xt,ue())&&(r(_auRes,!1),_auActiveTurn&&(_auActiveTurn.finishedEarly=!0));'
        'r(_srvBusy,!0),r(_hasSpoken,!1);ie=!0,Fe!==xt&&(_cancelTtsJobs(xt),_stopActiveAudioElement("replaced"),Me.abort(),Fe=xt,ke=!1,Me=new AbortController,'
        '_ttsEpoch+=1,st[xt]=!1,_ttsMsgMeta[xt]={epoch:_ttsEpoch,nextIdx:0,completed:0,failedIndices:[]},_ttsDiagnostics[xt]=[],pe[xt]=_ttsQueues[xt]=[],r(fe,!0),Xe(xt,Me.signal))},'
        'ge=async vt=>{const{id:xt,content:Qe}=vt.detail||{};if(Fe===xt&&_ttsUserAbortedMsg!==xt){_auMatchTurn(xt,ue())&&(r(_auRes,!1),_auActiveTurn&&(_auActiveTurn.finishedEarly=!0));'
        'r(_auRes,!1),r(_srvBusy,!1),String(Qe??"").trim()&&r(_hasSpoken,!0);'
        'try{if(!Me||Me.signal.aborted){Me=new AbortController}st[xt]=!1;'
        'const mm=_ttsMsgMeta[xt]||(_ttsMsgMeta[xt]={epoch:++_ttsEpoch,nextIdx:0,completed:0,failedIndices:[]});'
        'const q0=pe[xt]??(pe[xt]=_ttsQueues[xt]=[]);const idx=mm.nextIdx++;'
        'const rec={key:`${xt}:${idx}`,msgId:xt,epoch:mm.epoch,idx,text:String(Qe??""),status:"queued",attempts:0,audioUrl:null,blobCreated:!1,emoji:null,abortCtrl:null,cancelled:!1};'
        'q0.push(rec),_ttsPendingSynth.push({rec,msgId:xt,epoch:mm.epoch,sig:Me.signal});'
        'if(_ttsLoopActive!==xt){r(fe,!0);Xe(xt,Me.signal)}_syncDbg(),_pumpTtsSynth()}catch(pt){}}},'
        'Je=async vt=>{const{id:xt,chatId:ct}=vt.detail||{};if(ct&&ue()&&ct!==ue())return;if(xt&&Fe&&xt!==Fe){st[xt]=!0;_syncDbg();return}'
        '_auMatchTurn(xt,ue())&&(_auActiveTurn&&(_auActiveTurn.finishedEarly=!0));r(_auRes,!1),r(_srvBusy,!1),xt&&(st[xt]=!0),ie=!1,'
        '_ttsLoopActive!==Fe&&!_hasActiveTtsFor(Fe)&&!_auCur()&&(r(fe,!1),r(_hasSpoken,!1)),_syncDbg()},'
        '_onTurnEnd=vt=>{const dt=vt?.detail||{};if(dt.chatId&&ue()&&dt.chatId!==ue())return;'
        'if(dt.id&&Fe&&dt.id!==Fe){st[dt.id]=!0;_syncDbg();return}'
        '(!_auActiveTurn||!dt.id||_auMatchTurn(dt.id,dt.chatId))&&(r(_auRes,!1),_auActiveTurn&&(_auActiveTurn.finishedEarly=!0));'
        'r(_srvBusy,!1);const tid=dt.id||Fe;tid&&(st[tid]=!0);'
        'if(["error","cancel","stop"].includes(dt.reason)){ie=!1,r(ee,!1),r(_hasSpoken,!1),(!dt.id||dt.id===Fe)&&$e(!1)}'
        'else if(dt.reason==="inactive"||dt.reason==="sync_idle"){ie=!1,r(ee,!1),!_hasActiveTtsFor(Fe)&&_ttsLoopActive!==Fe&&!_auCur()&&(r(fe,!1),r(_hasSpoken,!1))}'
        '_syncDbg()}'
    )
    content = content[:tts_i] + new_tts_block + content[tts_j:]

    # 6. Update Boolean(_auCur()) reactive effect + add _rtAuRender & open _sttSlot for Realtime too
    old_au_eff = (
        'J(()=>Boolean(_auCur()),()=>{_auCur()&&(_auActiveTurn&&(_auActiveTurn.finishedEarly=!0),'
        'r(_auRes,!1),r(_srvBusy,!1),e(z)&&(r(z,!1),Ie=!1,Se=[],te&&te.state==="recording"&&te.stop()))})'
    )
    new_au_eff = (
        'J(()=>_auCur()?.id??null,()=>{'
        'const cur=_auCur();if(!cur){if(_auLastPromptId){_auLastPromptId="",_auVoiceStopPrompt(),r(_auVoiceSt,"idle")}return}'
        '_auActiveTurn&&(_auActiveTurn.finishedEarly=!0),r(_auRes,!1),r(_srvBusy,!1),'
        'e(z)&&(r(z,!1),Ie=!1,Se=[],te&&te.state==="recording"&&te.stop());'
        'cur.id!==_auLastPromptId&&((_playCtrl||(pe[Fe]&&pe[Fe].length>0))?_syncDbg():_maybeTriggerAskUserAfterPlayback())})'
    )
    content = _replace_once(content, old_au_eff, new_au_eff, "Update _auCur reactive trigger for spoken prompts")

    # Sync _rtAu alongside bridge status reactive effect so Svelte 5 re-renders _rtAuSlot instantaneously
    old_rt_sync = 'me()&&(r(fe,me().speaking),r(D,me().muted),r(ee,me().connecting||me().working&&!me().speaking),r(K,(a()??[]).find(vt=>vt.id===W())))'
    new_rt_sync = 'me()?(r(fe,me().speaking),r(D,me().muted),r(ee,me().connecting||me().working&&!me().speaking),r(_rtAu,me().askUser?{...me().askUser}:null),r(K,(a()??[]).find(vt=>vt.id===W()))):(e(_rtAu)&&r(_rtAu,null))'
    content = _replace_once(content, old_rt_sync, new_rt_sync, "Sync _rtAu signal from C2 bridge")

    # Status indicator: support Realtime askUser ("Waiting for your input" when askUser active & not speaking) while preserving Standard Voice assertion substring
    old_status_x = (
        'x(Vt,ot=>{h(me()),t(()=>me()?.connecting)?ot(et):(h(me()),t(()=>me()?.approval)?ot(Da,1):'
        '_auCur()?ot(_auSt,5):e(ee)||e(_auSub)||e(_auRes)||e(_srvBusy)||(e(fe)&&!e(_hasSpoken))?ot(wt,2):e(D)?ot(Gt,3):e(fe)?ot(Ht,4):ot(sa,-1))})'
    )
    new_status_x = (
        'x(Vt,ot=>{h(me()),t(()=>me()?.connecting)?ot(et):(h(me()),t(()=>me()?.approval)?ot(Da,1):'
        'e(_rtAu)?.active&&!e(fe)?ot(_auSt,5):_auCur()?ot(_auSt,5):e(ee)||e(_auSub)||e(_auRes)||e(_srvBusy)||(e(fe)&&!e(_hasSpoken))?ot(wt,2):e(D)?ot(Gt,3):e(fe)?ot(Ht,4):ot(sa,-1))})'
    )
    content = _replace_once(content, old_status_x, new_status_x, "Update G4 status switch for Realtime askUser")

    # _auSlot + _rtAuRender + _sttSlot available in Realtime too
    old_slots = (
        'var _auSlot=i(kt,2);{var _auRender=ot=>{var bt=_auCardWrap(),jt=n(bt);'
        'Un(jt,()=>(h(_auCur()),e(_auKey),t(()=>`${_auCur()?.id??""}:${e(_auKey)}`)),wa=>{My(wa,{get show(){return Boolean(_auCur()?.show)},'
        'get questions(){return _auCur()?.questions??[]},get allowOther(){return _auCur()?.allowOther??!0},'
        'get timeoutMs(){return _auCur()?.timeoutMs??null},$$events:{confirm:ya=>{_auRun("confirm",ya.detail)},cancel:()=>{_auRun("cancel")}}})}),'
        's(bt),l(ot,bt)};x(_auSlot,ot=>{_auCur()&&ot(_auRender)})}'
        'var _sttSlot=i(_auSlot,2);{var _sttRender=ot=>{var bt=_sttWrap(),_sel=bt.querySelector("select");'
        'if(_sel&&_sel.options.length===0){for(const[v0,l0]of _STT_LANGS){const op=document.createElement("option");op.value=v0;op.textContent=l0;_sel.appendChild(op)}}'
        '_sel&&S("change",_sel,()=>{_setSttLang(_sel.value)});'
        'f(()=>{if(_sel){const lv=_sttNorm(e(_sttLocal));if(_sel.value!==lv)_sel.value=lv}});'
        'l(ot,bt)};x(_sttSlot,ot=>{!me()&&ot(_sttRender)})}'
    )
    new_slots = (
        'var _auSlot=i(kt,2);{var _auRender=ot=>{var bt=_auCardWrap(),jt=n(bt);'
        'Un(jt,()=>(h(_auCur()),e(_auKey),t(()=>`${_auCur()?.id??""}:${e(_auKey)}`)),wa=>{My(wa,{get show(){return Boolean(_auCur()?.show)},'
        'get questions(){return _auCur()?.questions??[]},get allowOther(){return _auCur()?.allowOther??!0},'
        'get timeoutMs(){return _auCur()?.timeoutMs??null},$$events:{confirm:ya=>{_auRun("confirm",ya.detail)},cancel:()=>{_auRun("cancel")}}})}),'
        's(bt),l(ot,bt)},'
        '_rtAuRender=ot=>{var bt=_rtAuWrap();'
        'const qEl=document.createElement("div");qEl.className="text-xs font-medium text-base-900 dark:text-base-100";'
        'const optBox=document.createElement("div");optBox.className="flex flex-wrap gap-1.5";'
        'const hEl=document.createElement("div");hEl.className="text-[11px] text-base-600 dark:text-base-300";'
        'const cBtn=document.createElement("button");cBtn.type="button";cBtn.textContent="Cancel question";'
        'cBtn.className="text-[11px] text-base-500 hover:text-base-900 dark:hover:text-base-100 underline";'
        'cBtn.onclick=()=>{const au=e(_rtAu);au?.callId&&me()?.cancelAskUser?.(au.callId)};'
        'bt.append(qEl,optBox,hEl,cBtn);'
        'f(()=>{const au=e(_rtAu);if(!au?.active)return;const qs=au.request?.questions||[],q=qs[au.currentQIndex??0];'
        'qEl.textContent=q?(qs.length>1?`(${(au.currentQIndex??0)+1}/${qs.length}) ${q.question}`:q.question):"Waiting for your answer";'
        'optBox.replaceChildren(...(q?.options||[]).map((op,idx)=>{const sp=document.createElement("span");'
        'sp.className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] bg-base-200/70 dark:bg-base-800 text-base-800 dark:text-base-200";'
        'sp.textContent=`${idx+1}. ${op.label}`;return sp}));'
        'hEl.textContent=au.clarification||"Speak your choice or answer out loud, or say cancel or change topic."});'
        'l(ot,bt)};'
        'x(_auSlot,ot=>{_auCur()?ot(_auRender):e(_rtAu)?.active&&ot(_rtAuRender,1)})}'
        'var _sttSlot=i(_auSlot,2);{var _sttRender=ot=>{var bt=_sttWrap(),_sel=bt.querySelector("select");'
        'if(_sel&&_sel.options.length===0){for(const[v0,l0]of _STT_LANGS){const op=document.createElement("option");op.value=v0;op.textContent=l0;_sel.appendChild(op)}}'
        '_sel&&S("change",_sel,()=>{_setSttLang(_sel.value)});'
        'f(()=>{if(_sel){const lv=_sttNorm(e(_sttLocal));if(_sel.value!==lv)_sel.value=lv}});'
        'l(ot,bt)};x(_sttSlot,ot=>{ot(_sttRender)})}'
    )
    content = _replace_once(content, old_slots, new_slots, "Add _rtAuRender & open _sttSlot for Realtime")

    # 7. Update Chat new C2 context() so voice messages include id/voiceCallId cleanly without noisy wrappers & pass sttLanguage
    old_new_c2 = (
        'r(_t,new C2({context:()=>{const _=e(Br).length===1?(m()??[]).find(H=>H.id===e(Br)[0]):null;'
        'return{chatId:ao(a())?void 0:a()||void 0,modelId:_?_.id:"",machineId:I()||void 0,'
        'voiceModel:E()?.audio?.realtime?.model,voice:_?.info?.meta?.voice?.voice||E()?.audio?.realtime?.voice,'
        'messages:zn(e(we),e(we).currentId).map(H=>{const Ce=H.meta?.voice,Ge=Ce&&H.model===Ce.model&&!H.output?.length,Pe=Im(H),'
        'dt=Ge?"":(Ce?.speech??[]).map(At=>At.transcript).filter(Boolean).join(`\n`);'
        'let mt=Qr(H);return H.role==="assistant"&&(mt=`[${Ge?"Historical voice transcript, not current task status":"Chat model"}; message_id=${H.id}; state=${Pe}]\n${Pe==="completed"?mt:""}`,'
        'dt&&(mt+=`\n[Historical voice transcript, not current task status]\n${dt}`)),{role:H.role,content:mt}})}},'
    )
    new_new_c2 = (
        'r(_t,new C2({context:()=>{const _=e(Br).length===1?(m()??[]).find(H=>H.id===e(Br)[0]):null,'
        'rl=String(c()?.audio?.stt?.language??"").trim().toLowerCase();'
        'return{chatId:ao(a())?void 0:a()||void 0,modelId:_?_.id:"",machineId:I()||void 0,'
        'sttLanguage:!rl||rl==="auto"||rl==="detect"||rl==="automatic"?"auto":rl,'
        'voiceModel:E()?.audio?.realtime?.model,voice:_?.info?.meta?.voice?.voice||E()?.audio?.realtime?.voice,'
        'messages:zn(e(we),e(we).currentId).flatMap(H=>{const Pe=Im(H);'
        'if(H.role==="assistant"&&Pe!=="completed")return[];'
        'const mt=String(Qr(H)||"").trim();return mt?[{id:H.id,role:H.role,content:mt,voiceCallId:H.meta?.voice?.call_id||null}]:[]})}},'
    )
    content = _replace_once(content, old_new_c2, new_new_c2, "Update Chat new C2 context() cleanly")
    content = _patch_t3_realtime_ui(content)

    return content


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", type=Path, default=DEFAULT_TARGET)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    target = args.path
    original = target.read_text(encoding="utf-8")
    updated = apply_patch(original)
    if not args.check and updated != original:
        target.write_text(updated, encoding="utf-8")
        print(f"Updated {target} (bytes={target.stat().st_size})")
    else:
        print(f"No changes needed for {target} (already contains {PATCH_MARKER}).")
    sha = hashlib.sha256(updated.encode("utf-8")).hexdigest()
    print(f"sha256={sha}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
