#!/usr/bin/env python3
"""Open WebUI v0.13.5 Step 10 patcher: Standard Chat Native Audio-Out toggle & native audio playback."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

PATCH_MARKER = "/*OWUI_NATIVE_AUDIO_OUT_V10*/"
REQUIRED_MARKER = "/*OWUI_VOICE_LLM_READINESS_V7*/"
DEFAULT_PATH = Path(__file__).resolve().parent.parent / "patches" / "v0.13.5" / "B1EqPYAs.js"

NATIVE_AUDIO_OUT_HELPER_JS = (
    f"{PATCH_MARKER}(()=>{{if(typeof window===\"undefined\"||window.__owuiNativeAudioOutInit)return;window.__owuiNativeAudioOutInit=!0;"
    "let _capsFetchP=null,_curChatModels=[],_obs=null,_syncing=!1;"
    "const _b64ToBytes=b64=>{const s=String(b64||'').trim();if(!s)return new Uint8Array(0);try{const bin=atob(s),u8=new Uint8Array(bin.length);for(let i=0;i<bin.length;i++)u8[i]=bin.charCodeAt(i);return u8}catch{return new Uint8Array(0)}};"
    "const _bytesToB64=u8=>{let bin='';for(let i=0;i<u8.length;i+=8192)bin+=String.fromCharCode(...u8.subarray(i,i+8192));return btoa(bin)};"
    "const _isWavHeader=u8=>u8.length>=44&&u8[0]===82&&u8[1]===73&&u8[2]===70&&u8[3]===70&&u8[8]===87&&u8[9]===65&&u8[10]===86&&u8[11]===69;"
    "window.__owuiModelSupportsRawAudioOutput=(modelId,sn)=>{const m=String(modelId||'').trim().toLowerCase();if(!m)return !1;"
    "const ls=Array.isArray(sn?.eligible_models)?sn.eligible_models:(Array.isArray(window.__owuiVoiceLlmSnap?.eligible_models)?window.__owuiVoiceLlmSnap.eligible_models:[]);"
    "const hit=ls.find(x=>String(x?.id||'').trim().toLowerCase()===m||String(x?.name||'').trim().toLowerCase()===m);"
    "return Boolean(hit?.raw_audio_output)};"
    "window.__owuiGetRealtimeAudioOutputMode=(modelId,sn)=>(modelId&&window.__owuiModelSupportsRawAudioOutput?.(modelId,sn)&&window.__owuiIsNativeAudioOutEnabled?.())?'raw_audio':'tts_pipeline';"
    "window.__owuiIsChatNativeAudioOutEnabled=()=>{try{return typeof localStorage>'u'||localStorage.getItem('owui_chat_native_audio_out')!=='false'}catch{return !0}};"
    "window.__owuiSetChatNativeAudioOutEnabled=val=>{try{typeof localStorage<'u'&&localStorage.setItem('owui_chat_native_audio_out',val?'true':'false')}catch{};window.__owuiSyncChatNativeAudioOutToggle?.(_curChatModels);return window.__owuiIsChatNativeAudioOutEnabled()};"
    "window.__owuiConsumeChatAudioOutConfig=modelIds=>{const ids=Array.isArray(modelIds)?modelIds.filter(Boolean):[];if(ids.length!==1)return null;if(!window.__owuiModelSupportsRawAudioOutput(ids[0]))return null;if(!window.__owuiIsChatNativeAudioOutEnabled())return null;return{enabled:!0,format:'wav'}};"
    "window.__owuiConsumeCallAudioOutConfig=modelIds=>{const ids=Array.isArray(modelIds)?modelIds.filter(Boolean):[];if(ids.length!==1)return null;if(!window.__owuiModelSupportsRawAudioOutput(ids[0]))return null;if(typeof window.__owuiIsNativeAudioOutEnabled==='function'&&!window.__owuiIsNativeAudioOutEnabled())return null;return{enabled:!0,format:'wav'}};"
    "window.__owuiShouldUseVoiceNativeAudioOut=(modelId,msgObj)=>{if(msgObj?.audio)return !0;const m=String(modelId||'').trim();if(!m)return !1;if(!window.__owuiModelSupportsRawAudioOutput(m))return !1;return typeof window.__owuiIsNativeAudioOutEnabled!=='function'||Boolean(window.__owuiIsNativeAudioOutEnabled())};"
    "window.__owuiRefreshChatAudioCaps=()=>{if(window.__owuiVoiceLlmSnap?.eligible_models)return Promise.resolve(window.__owuiVoiceLlmSnap);if(_capsFetchP)return _capsFetchP;"
    "const p=(typeof window.__owuiCheckVoiceLlm==='function'?window.__owuiCheckVoiceLlm('','standard'):(typeof fetch==='function'&&typeof localStorage<'u'&&localStorage?.token?fetch('/api/v1/audio/voice/readiness?mode=standard',{headers:{Accept:'application/json',authorization:`Bearer ${localStorage.token}`}}).then(r=>r.ok?r.json():null):Promise.resolve(null)));"
    "_capsFetchP=Promise.resolve(p).then(sn=>{window.__owuiSyncChatNativeAudioOutToggle?.(_curChatModels);return sn}).catch(()=>null).finally(()=>{_capsFetchP=null});return _capsFetchP};"
    "window.__owuiMergeChatAudio=(msgObj,payload)=>{if(!msgObj||!payload||typeof payload!=='object')return !1;"
    "const raw=payload.audio||(payload.choices?.[0]?.delta?.audio)||(payload.choices?.[0]?.message?.audio)||null;"
    "if(!raw||typeof raw!=='object'||!raw.data)return !1;"
    "const cur=(msgObj.audio&&typeof msgObj.audio==='object')?msgObj.audio:{chunks:[],format:'wav',sample_rate:24000};"
    "const chunks=Array.isArray(cur.chunks)?[...cur.chunks]:(cur.data?[String(cur.data)]:[]);"
    "chunks.push(String(raw.data));"
    "msgObj.audio={...cur,...raw,chunks,data:chunks.length===1?chunks[0]:cur.data||chunks[0]};"
    "return !0};"
    "window.__owuiBuildWavDataUri=aud=>{if(!aud||typeof aud!=='object')return '';const list=Array.isArray(aud.chunks)&&aud.chunks.length?aud.chunks:(aud.data?String(aud.data).split(',').filter(Boolean):[]);"
    "if(!list.length)return '';if(list.length===1)return `data:audio/${aud.format==='mp3'?'mpeg':'wav'};base64,${list[0]}`;"
    "let hdr=null,pcmParts=[],totalLen=0;for(const item of list){const u8=_b64ToBytes(item);if(!u8.length)continue;if(_isWavHeader(u8)){if(!hdr)hdr=u8.slice(0,44);const pl=u8.subarray(44);pcmParts.push(pl);totalLen+=pl.length}else{pcmParts.push(u8);totalLen+=u8.length}}"
    "if(!totalLen)return `data:audio/wav;base64,${list[0]}`;const out=new Uint8Array(44+totalLen);"
    "if(hdr){out.set(hdr,0)}else{const sr=Number(aud.sample_rate)||24000,dv0=new DataView(out.buffer),ws=(o,t)=>{for(let i=0;i<t.length;i++)dv0.setUint8(o+i,t.charCodeAt(i))};ws(0,'RIFF');ws(8,'WAVE');ws(12,'fmt ');dv0.setUint32(16,16,!0);dv0.setUint16(20,1,!0);dv0.setUint16(22,1,!0);dv0.setUint32(24,sr,!0);dv0.setUint32(28,sr*2,!0);dv0.setUint16(32,2,!0);dv0.setUint16(34,16,!0);ws(36,'data')}"
    "const dv=new DataView(out.buffer);dv.setUint32(4,36+totalLen,!0);dv.setUint32(40,totalLen,!0);"
    "let off=44;for(const pl of pcmParts){out.set(pl,off);off+=pl.length}"
    "return `data:audio/wav;base64,${_bytesToB64(out)}`};"
    "window.__owuiPlayNativeChatAudio=msgObj=>{try{if(!msgObj?.audio)return !1;const src=window.__owuiBuildWavDataUri(msgObj.audio);if(!src)return !1;"
    "if(window.__owuiActiveNativeChatAudio){try{window.__owuiActiveNativeChatAudio.pause()}catch{}}"
    "if(typeof Audio==='function'){const el=new Audio(src);window.__owuiActiveNativeChatAudio=el;el.play().catch(()=>{});return !0}return !1}catch{return !1}};"
    "window.__owuiSyncChatNativeAudioOutToggle=modelIds=>{if(Array.isArray(modelIds))_curChatModels=modelIds;"
    "if(typeof document==='undefined'||_syncing)return;_syncing=!0;try{"
    "const ids=_curChatModels.filter(Boolean);const supported=ids.length===1&&window.__owuiModelSupportsRawAudioOutput(ids[0]);"
    "const voiceBtn=document.getElementById('voice-input-button')||document.querySelector('[id$=\"-voice-input-button\"]');"
    "const existing=document.querySelector('[data-testid=\"chat-native-audio-out-toggle\"]');"
    "if(!voiceBtn){if(existing){if(existing.style.display!=='none')existing.style.display='none';if(existing.getAttribute('aria-hidden')!=='true')existing.setAttribute('aria-hidden','true');if(existing.getAttribute('data-owui-audio-state')!=='no-voice')existing.setAttribute('data-owui-audio-state','no-voice')}return}"
    "let btn=existing;"
    "if(!btn&&voiceBtn.parentElement){btn=document.createElement('button');btn.type='button';btn.setAttribute('data-testid','chat-native-audio-out-toggle');"
    "btn.className='inline-flex items-center gap-1 rounded-full border px-2 py-1 text-[11px] font-medium transition cursor-pointer select-none mr-1';"
    "btn.addEventListener('click',()=>{window.__owuiSetChatNativeAudioOutEnabled(!window.__owuiIsChatNativeAudioOutEnabled())});"
    "voiceBtn.parentElement.insertBefore(btn,voiceBtn)}else if(btn&&voiceBtn.parentElement&&btn.parentElement!==voiceBtn.parentElement){voiceBtn.parentElement.insertBefore(btn,voiceBtn)}"
    "if(!btn)return;"
    "if(!supported){if(btn.style.display!=='none')btn.style.display='none';if(btn.getAttribute('aria-hidden')!=='true')btn.setAttribute('aria-hidden','true');if(btn.getAttribute('data-owui-audio-state')!=='hidden')btn.setAttribute('data-owui-audio-state','hidden');return}"
    "const on=window.__owuiIsChatNativeAudioOutEnabled(),stateKey=on?'on':'off',txt=on?'Native Audio: ON':'Native Audio: OFF';"
    "if(btn.getAttribute('data-owui-audio-state')!==stateKey||btn.style.display!=='inline-flex'||btn.textContent!==txt){"
    "const ap=on?'true':'false',ttl=on?'Native Audio Output ON (model emits speech directly)':'Native Audio Output OFF (text-only reply)';"
    "if(btn.style.display!=='inline-flex')btn.style.display='inline-flex';"
    "if(btn.getAttribute('aria-hidden')!==null)btn.removeAttribute('aria-hidden');"
    "if(btn.getAttribute('aria-pressed')!==ap)btn.setAttribute('aria-pressed',ap);"
    "if(btn.title!==ttl)btn.title=ttl;"
    "btn.style.borderColor=on?'rgba(16,185,129,0.45)':'rgba(156,163,175,0.4)';"
    "btn.style.background=on?'rgba(16,185,129,0.14)':'transparent';"
    "btn.style.color=on?'rgb(5,150,105)':'inherit';"
    "if(btn.textContent!==txt)btn.textContent=txt;"
    "if(btn.getAttribute('data-owui-audio-state')!==stateKey)btn.setAttribute('data-owui-audio-state',stateKey)"
    "}}finally{if(_obs&&typeof _obs.takeRecords==='function'){try{_obs.takeRecords()}catch{}}_syncing=!1}};"
    "if(typeof window.addEventListener==='function'){window.addEventListener('owui:voice-llm-snap',()=>window.__owuiSyncChatNativeAudioOutToggle?.(_curChatModels))}"
    "if(typeof MutationObserver==='function'&&typeof document!=='undefined'&&document.body){"
    "_obs=new MutationObserver(muts=>{if(_syncing)return;"
    "if(!(_curChatModels.length===1&&window.__owuiModelSupportsRawAudioOutput(_curChatModels[0])))return;"
    "const vb=document.getElementById('voice-input-button')||document.querySelector('[id$=\"-voice-input-button\"]');"
    "const ex=document.querySelector('[data-testid=\"chat-native-audio-out-toggle\"]');"
    "if(!vb){if(ex&&ex.style.display!=='none')window.__owuiSyncChatNativeAudioOutToggle?.(_curChatModels);return}"
    "const st=window.__owuiIsChatNativeAudioOutEnabled()?'on':'off';"
    "if(ex&&ex.parentElement===vb.parentElement&&ex.style.display==='inline-flex'&&ex.getAttribute('data-owui-audio-state')===st)return;"
    "if(Array.isArray(muts)&&muts.length&&ex&&muts.every(m=>m&&(m.target===ex||(typeof ex.contains==='function'&&ex.contains(m.target)))))return;"
    "window.__owuiSyncChatNativeAudioOutToggle?.(_curChatModels)});"
    "_obs.observe(document.body,{childList:!0,subtree:!0})}"
    "})();"
)


def _replace_once(content: str, target: str, replacement: str, label: str) -> str:
    cnt = content.count(target)
    if cnt != 1:
        raise RuntimeError(f"Expected 1 match for {label!r}, found {cnt}")
    return content.replace(target, replacement, 1)


def apply_native_audio_out_patch(content: str) -> str:
    if PATCH_MARKER in content:
        return content
    if REQUIRED_MARKER not in content:
        raise RuntimeError(f"Missing required {REQUIRED_MARKER!r} base patch in target file")

    # 1. Inject NATIVE_AUDIO_OUT_HELPER_JS right before `function G4(O,o){`
    g4_anchor = "function G4(O,o){"
    content = _replace_once(
        content,
        g4_anchor,
        f"{NATIVE_AUDIO_OUT_HELPER_JS}{g4_anchor}",
        "NATIVE_AUDIO_OUT_HELPER_JS before G4",
    )

    # 2. Emit owui:voice-llm-snap event inside readiness _pub helper so chat toggle refreshes immediately
    old_pub = "window.__owuiVoiceLlmSnap=sn;for(const fn of _ls)try{fn(sn)}catch{}return sn"
    new_pub = "window.__owuiVoiceLlmSnap=sn;try{window.dispatchEvent(new CustomEvent(\"owui:voice-llm-snap\",{detail:sn}))}catch{}for(const fn of _ls)try{fn(sn)}catch{}return sn"
    content = _replace_once(content, old_pub, new_pub, "_pub dispatch owui:voice-llm-snap")

    # 3. Sync standard chat Native Audio Out toggle + lazy readiness cap load inside Chat onMount
    old_chat_mount = 'window.addEventListener("owui:voice-transcript-update",_onVoiceTx);return()=>{'
    new_chat_mount = (
        'window.addEventListener("owui:voice-transcript-update",_onVoiceTx);'
        'window.__owuiRefreshChatAudioCaps?.();'
        'J(()=>(e(Wt)),()=>{window.__owuiSyncChatNativeAudioOutToggle?.(e(Wt))});'
        'return()=>{'
    )
    content = _replace_once(content, old_chat_mount, new_chat_mount, "Chat onMount native audio toggle sync")

    # 4. Include `native_audio_out` feature flag in `Bm()` composer request payload
    old_bm = '...(L()&&e(tt)==="current"&&!e(_t)?.connected&&window.__owuiConsumeVoiceInputAudio?(()=>{const _va=window.__owuiConsumeVoiceInputAudio();return _va?{voice_input_audio:_va}:{}})():{}),'
    new_bm = (
        old_bm
        + '...(!L()&&!e(_t)?.connected&&window.__owuiConsumeChatAudioOutConfig?(()=>{const _nao=window.__owuiConsumeChatAudioOutConfig(e(Wt));return _nao?{native_audio_out:_nao}:{}})():{}),'
        + '...(L()&&e(tt)==="current"&&!e(_t)?.connected&&window.__owuiConsumeCallAudioOutConfig?(()=>{const _vn=window.__owuiConsumeCallAudioOutConfig(e(Wt));return _vn?{native_audio_out:_vn}:{}})():{}),'
    )
    content = _replace_once(content, old_bm, new_bm, "Bm attach native_audio_out feature")

    # 5. Merge native audio deltas/messages in `zr` and play native audio directly on completion (skip TTS double-speak)
    old_zr = 'const{id:Pe,done:dt,choices:mt,content:At,output:ea,sources:Pt,selected_model_id:va,strategy:fa,error:fr,usage:Ds}=_;'
    new_zr = f'{old_zr}window.__owuiMergeChatAudio?.(H,_);'
    content = _replace_once(content, old_zr, new_zr, "zr merge incoming native chat audio")

    old_zr_play = 'c().responseAutoPlayback&&!L()&&!e(_t)?.connected&&(await $a(),document.getElementById(`speak-button-${H.id}`)?.click()),'
    new_zr_play = '(H.audio&&!L()&&!e(_t)?.connected?(await $a(),window.__owuiPlayNativeChatAudio?.(H)):(c().responseAutoPlayback&&!L()&&!e(_t)?.connected&&(await $a(),document.getElementById(`speak-button-${H.id}`)?.click()))),'
    content = _replace_once(content, old_zr_play, new_zr_play, "zr play native chat audio before TTS playback")

    # 5b. Standard CallOverlay (G4) Native Audio Out: skip redundant streaming TTS when raw audio output is active, forward H.audio in chat:finish, and play natively in G4 Je
    old_sn = 'const Sn=(_,H=!1)=>{if(_.error||!L()||e(tt)!=="current")return;'
    new_sn = 'const Sn=(_,H=!1)=>{if(_.error||!L()||e(tt)!=="current")return;if(!e(_t)?.connected&&window.__owuiShouldUseVoiceNativeAudioOut?.(_?.model||e(Wt)?.[0],_))return;'
    content = _replace_once(content, old_sn, new_sn, "Sn skip external TTS when G4 native audio out is enabled")

    old_fin_zr = 'Sn(H,!0),Fa.dispatchEvent(new CustomEvent("chat:finish",{detail:{id:H.id,content:ks}}))'
    new_fin_zr = 'Sn(H,!0),Fa.dispatchEvent(new CustomEvent("chat:finish",{detail:{id:H.id,content:ks,audio:H.audio||null}}))'
    content = _replace_once(content, old_fin_zr, new_fin_zr, "zr chat:finish includes native H.audio")

    old_fin_fb = 'if(tx.trim()){Sn(rm,!0),Fa.dispatchEvent(new CustomEvent("chat:finish",{detail:{id:rm.id,content:tx}}))}'
    new_fin_fb = 'if(tx.trim()||rm.audio){Sn(rm,!0),Fa.dispatchEvent(new CustomEvent("chat:finish",{detail:{id:rm.id,content:tx,audio:rm.audio||null}}))}'
    fb_cnt = content.count(old_fin_fb)
    if fb_cnt != 2:
        raise RuntimeError(f"Expected 2 fallback chat:finish matches, found {fb_cnt}")
    content = content.replace(old_fin_fb, new_fin_fb)

    old_g4_je = (
        'Je=async vt=>{const{id:xt,content:ctTxt,chatId:ct}=vt.detail||{};'
        'if(ct&&ue()&&ct!==ue())return;'
        'if(xt&&Fe&&xt!==Fe){st[xt]=!0;_syncDbg();return}'
        '_auMatchTurn(xt,ue())&&(_auActiveTurn&&(_auActiveTurn.finishedEarly=!0));'
        'r(_auRes,!1),r(_srvBusy,!1),xt&&(st[xt]=!0),ie=!1,ctTxt&&window.__owuiSyncPracticeTargetFromReply?.(ctTxt),'
        '_ttsLoopActive!==Fe&&!_hasActiveTtsFor(Fe)&&!_auCur()&&(r(fe,!1),r(_hasSpoken,!1)),_syncDbg()}'
    )
    new_g4_je = (
        'Je=async vt=>{const{id:xt,content:ctTxt,chatId:ct,audio:aud0}=vt.detail||{};'
        'if(ct&&ue()&&ct!==ue())return;'
        'if(xt&&Fe&&xt!==Fe){st[xt]=!0;_syncDbg();return}'
        '_auMatchTurn(xt,ue())&&(_auActiveTurn&&(_auActiveTurn.finishedEarly=!0));'
        'r(_auRes,!1),r(_srvBusy,!1),xt&&(st[xt]=!0),ie=!1,ctTxt&&window.__owuiSyncPracticeTargetFromReply?.(ctTxt);'
        'if(aud0&&xt&&Fe===xt&&_ttsUserAbortedMsg!==xt&&e(_voiceRunning)){'
        'const _nUri=window.__owuiBuildWavDataUri?.(aud0);'
        'if(_nUri){_ttsPendingSynth=_ttsPendingSynth.filter(it0=>{if(it0.msgId!==xt)return!0;it0.rec.cancelled=!0;it0.rec.abortCtrl?.abort();_revokeRecUrl(it0.rec);return!1});'
        'for(const r0 of (pe[xt]||[])){r0.cancelled=!0;r0.abortCtrl?.abort();_revokeRecUrl(r0)}'
        'if(!Me||Me.signal.aborted){Me=new AbortController}'
        'const mm=_ttsMsgMeta[xt]||(_ttsMsgMeta[xt]={epoch:++_ttsEpoch,nextIdx:0,completed:0,failedIndices:[]});'
        'const q0=pe[xt]=_ttsQueues[xt]=[];const idx=mm.nextIdx++;'
        'q0.push({key:`${xt}:${idx}`,msgId:xt,epoch:mm.epoch,idx,text:String(ctTxt??""),status:"ready",attempts:1,audioUrl:_nUri,blobCreated:!1,emoji:null,abortCtrl:null,cancelled:!1});'
        'st[xt]=!0;r(fe,!0),r(_hasSpoken,!0);if(_ttsLoopActive!==xt){Xe(xt,Me.signal)}_syncDbg();return}}'
        'if(!aud0&&xt&&Fe===xt&&_ttsUserAbortedMsg!==xt&&e(_voiceRunning)&&String(ctTxt??"").trim()&&!(_ttsMsgMeta[xt]?.nextIdx>0)){'
        'await ge({detail:{id:xt,content:ctTxt}});st[xt]=!0;_syncDbg();return}'
        '_ttsLoopActive!==Fe&&!_hasActiveTtsFor(Fe)&&!_auCur()&&(r(fe,!1),r(_hasSpoken,!1)),_syncDbg()}'
    )
    content = _replace_once(content, old_g4_je, new_g4_je, "G4 Je native audio playback & TTS fallback")

    # 6. Realtime Call Mode native audio output support (WS auth frame + live bridge setter)
    old_rt_setter = 'setAudioInputMode(m0){if(this.connected)this.send({type:"bridge.audio_input_mode",mode:m0==="raw_audio"?"raw_audio":"transcript_only"})}'
    new_rt_setter = (
        'setAudioInputMode(m0){if(this.connected)this.send({type:"bridge.audio_input_mode",mode:m0==="raw_audio"?"raw_audio":"transcript_only"})}'
        'setAudioOutputMode(m0){if(this.connected)this.send({type:"bridge.audio_output_mode",mode:m0==="raw_audio"?"raw_audio":"tts_pipeline"})}'
    )
    content = _replace_once(content, old_rt_setter, new_rt_setter, "C2 setAudioOutputMode method")

    old_rt_auth = 'audio_input_mode:window.__owuiGetRealtimeAudioInputMode?.(window.__owuiGetActiveEligibleId?.(window.__owuiVoiceLlmSnap)||d.modelId)||"transcript_only",'
    new_rt_auth = (
        'audio_input_mode:window.__owuiGetRealtimeAudioInputMode?.(window.__owuiGetActiveEligibleId?.(window.__owuiVoiceLlmSnap)||d.modelId)||"transcript_only",'
        'audio_output_mode:window.__owuiGetRealtimeAudioOutputMode?.(window.__owuiGetActiveEligibleId?.(window.__owuiVoiceLlmSnap)||d.modelId)||"tts_pipeline",'
    )
    content = _replace_once(content, old_rt_auth, new_rt_auth, "C2 auth frame forwards audio_output_mode")

    return content


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", type=Path, default=DEFAULT_PATH)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    original = args.path.read_text(encoding="utf-8")
    updated = apply_native_audio_out_patch(original)
    if not args.check and updated != original:
        args.path.write_text(updated, encoding="utf-8")
    sha256 = hashlib.sha256(updated.encode("utf-8")).hexdigest()
    print(f"path={args.path}")
    print(f"already_patched={original == updated and PATCH_MARKER in original}")
    print(f"sha256={sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
