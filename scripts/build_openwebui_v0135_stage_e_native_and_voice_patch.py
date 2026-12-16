#!/usr/bin/env python3
"""Deterministically patch Open WebUI v0.13.5 B1EqPYAs.js for Stage E capability integration.

Stage E brings Gateway's authoritative model audio_capabilities and multilingual custom voice
metadata into Open WebUI across Regular Chat, Standard Voice, and Realtime Live Mode:
1. Native Audio Out UI consumes eligible_models[*].audio_capabilities as source of truth
   (no hardcoded enabled/wav assumptions or duplicated engine matrices).
2. Standard Voice & Realtime Live Mode update the TTS section cleanly when Native Audio Out
   is active, hiding irrelevant external TTS engine/language/voice/speed/pitch controls.
3. Qwen3-Omni exposes fixed speakers and aliases without custom voice cloning controls;
   MiniCPM-o exposes built-in + custom reference voices + relevant HTTP request tunables
   within its English/Chinese synthesis bounds; neither is exposed as standalone TTS.
4. Regular Chat composer exposes compact capability-driven Native Audio voice/language/
   tunable controls alongside the Native Audio Out toggle (without MutationObserver loops).
5. Multilingual custom voice filtering in __owuiGetTtsCascadeMeta honors supported_languages
   rather than bypassing language checks whenever multilingual=true, keeping
   reference_language distinct from target synthesis languages.
6. Realtime Live Mode WebSocket auth + mid-session updates forward native voice/language
   cleanly when raw_audio output is active instead of leaking external TTS voices.
"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

PATCH_MARKER = "/*OWUI_STAGE_E_NATIVE_VOICE_V11*/"
REQUIRED_MARKER = "/*OWUI_NATIVE_AUDIO_OUT_V10*/"
DEFAULT_PATH = (
    Path(__file__).resolve().parent.parent / "patches" / "v0.13.5" / "B1EqPYAs.js"
)

STAGE_E_HELPER_JS = (
    PATCH_MARKER
    + "(()=>{"
    + "if(typeof window==='undefined'||window.__owuiStageEInit)return;"
    + "window.__owuiStageEInit=!0;"
    + "const NAT_CFG_KEY='owui_native_audio_cfg_v1';"
    + "let _curChatModelsStageE=[];"
    + "let _chatCtrlSyncing=!1;"
    + "const _normL=v=>{const s=String(v||'').trim().toLowerCase();return(!s||s==='auto'||s==='detect'||s==='automatic')?'':s};"
    + "const _normNum=(v,lo,hi)=>{if(v===void 0||v===null||v===''||typeof v==='boolean')return null;const n=Number(v);return Number.isFinite(n)&&n>=lo&&n<=hi?Math.round(n*100)/100:null};"
    + "const _safeId=el=>{try{return String(el?.value??'').trim()}catch{return''}};"
    + "let _intlLangNames=null;"
    + "try{if(typeof Intl!=='undefined'&&typeof Intl.DisplayNames==='function')_intlLangNames=new Intl.DisplayNames(['en'],{type:'language'})}catch{}"
    + "const _langLabel=(code,cp)=>{"
    + "const c=_normL(code);if(!c)return'Auto';"
    + "const cache=cp||window.__owuiAudioCapsCache;"
    + "for(const arr of[cache?.tts_languages,cache?.stt_languages]){if(!Array.isArray(arr))continue;"
    + "for(const it of arr){const k=_normL(Array.isArray(it)?it[0]:it?.code);if(k===c)return String(Array.isArray(it)?it[1]:it?.label||c)}}"
    + "try{if(_intlLangNames){const d=_intlLangNames.of(c);if(d&&d.toLowerCase()!==c)return d}}catch{}"
    + "return c.toUpperCase()};"
    + "window.__owuiIsNativeOnlyAudioEngine=eObjOrId=>{"
    + "if(eObjOrId&&typeof eObjOrId==='object'){if(eObjOrId.native_only||eObjOrId.standalone_tts===!1)return !0;eObjOrId=eObjOrId.engine_name||eObjOrId.engine_id||eObjOrId.id||''}"
    + "const c=String(eObjOrId||'').trim().toLowerCase();"
    + "return c==='qwen3-omni-voice'||c==='qwen3_omni_voice'||c==='llama-cpp-omni'||c==='llama_cpp_omni'||c==='llama.cpp-omni'||c==='llama-omni-server'};"
    + "const _findModelEntry=(modelId,sn)=>{"
    + "const m=String(modelId||'').trim().toLowerCase();if(!m)return null;"
    + "const ls=Array.isArray(sn?.eligible_models)?sn.eligible_models:(Array.isArray(window.__owuiVoiceLlmSnap?.eligible_models)?window.__owuiVoiceLlmSnap.eligible_models:[]);"
    + "return ls.find(x=>String(x?.id||'').trim().toLowerCase()===m||String(x?.name||'').trim().toLowerCase()===m)||null};"
    + "window.__owuiGetModelAudioCaps=(modelId,sn)=>{const hit=_findModelEntry(modelId,sn);"
    + "return hit?.audio_capabilities&&typeof hit.audio_capabilities==='object'?hit.audio_capabilities:null};"
    + "window.__owuiModelSupportsRawAudio=(modelId,sn)=>{const hit=_findModelEntry(modelId,sn);if(!hit)return !1;"
    + "const ac=hit.audio_capabilities;if(ac&&typeof ac==='object'&&'native_audio_input'in ac)return Boolean(ac.native_audio_input);"
    + "return Boolean(hit.raw_audio_input)};"
    + "window.__owuiModelSupportsRawAudioOutput=(modelId,sn)=>{const hit=_findModelEntry(modelId,sn);if(!hit)return !1;"
    + "const ac=hit.audio_capabilities;if(ac&&typeof ac==='object'&&'native_audio_output'in ac)return Boolean(ac.native_audio_output)&&ac.audio_output_mode!=='tts_pipeline';"
    + "return Boolean(hit.raw_audio_output)};"
    + "window.__owuiIsNativeAudioOutActiveForModel=(modelId,sn,isChat=!1)=>{"
    + "if(!window.__owuiModelSupportsRawAudioOutput(modelId,sn))return !1;"
    + "const sk=isChat?'owui_chat_native_audio_out':'owui_voice_native_audio_out';"
    + "const legacyFn=isChat?window.__owuiIsChatNativeAudioOutEnabled:window.__owuiIsNativeAudioOutEnabled;"
    + "try{if(typeof localStorage!=='undefined'){const stored=localStorage.getItem(sk);if(stored==='true')return !0;if(stored==='false')return !1}}catch{}"
    + "if(typeof legacyFn==='function'&&!legacyFn())return !1;"
    + "const ac=window.__owuiGetModelAudioCaps(modelId,sn);"
    + "if(ac&&typeof ac==='object'){if('default_enabled'in ac)return Boolean(ac.default_enabled);if(typeof ac.audio_output_mode==='string')return ac.audio_output_mode!=='tts_pipeline';if('native_audio_output'in ac)return Boolean(ac.native_audio_output)}"
    + "return typeof legacyFn==='function'?Boolean(legacyFn()):!0};"
    + "window.__owuiGetRealtimeAudioOutputMode=(modelId,sn)=>(modelId&&window.__owuiIsNativeAudioOutActiveForModel(modelId,sn,!1))?'raw_audio':'tts_pipeline';"
    + "const _readAllNatPrefs=()=>{try{if(typeof localStorage==='undefined')return{};const raw=localStorage.getItem(NAT_CFG_KEY);const obj=raw?JSON.parse(raw):null;return obj&&typeof obj==='object'&&!Array.isArray(obj)?obj:{}}catch{return{}}};"
    + "const _writeAllNatPrefs=obj=>{try{if(typeof localStorage!=='undefined')localStorage.setItem(NAT_CFG_KEY,JSON.stringify(obj||{}))}catch{}};"
    + "window.__owuiGetNativeAudioPrefs=modelId=>{const k=String(modelId||'').trim().toLowerCase();if(!k)return{};const all=_readAllNatPrefs();const p=all[k];return p&&typeof p==='object'?{...p}:{}};"
    + "window.__owuiSetNativeAudioPrefs=(modelId,patch)=>{const k=String(modelId||'').trim().toLowerCase();if(!k||!patch||typeof patch!=='object')return{};const all=_readAllNatPrefs();const cur=all[k]&&typeof all[k]==='object'?{...all[k]}:{};"
    + "if('voice'in patch){const v=String(patch.voice||'').trim();if(!v||v.toLowerCase()==='auto')delete cur.voice;else cur.voice=v}"
    + "if('language'in patch){const l=_normL(patch.language);if(!l)delete cur.language;else cur.language=l}"
    + "if('tts_temperature'in patch){const tv=_normNum(patch.tts_temperature,0,2);if(tv===null)delete cur.tts_temperature;else cur.tts_temperature=tv}"
    + "if('length_penalty'in patch){const lp=_normNum(patch.length_penalty,0.1,5);if(lp===null)delete cur.length_penalty;else cur.length_penalty=lp}"
    + "if(Object.keys(cur).length)all[k]=cur;else delete all[k];_writeAllNatPrefs(all);"
    + "try{typeof window.dispatchEvent==='function'&&window.dispatchEvent(new CustomEvent('owui:native-audio-cfg-change',{detail:{modelId:k,prefs:cur}}))}catch{}return cur};"
    + "window.__owuiResetNativeAudioPrefs=modelId=>{const k=String(modelId||'').trim().toLowerCase();if(!k)return;const all=_readAllNatPrefs();delete all[k];_writeAllNatPrefs(all);"
    + "try{typeof window.dispatchEvent==='function'&&window.dispatchEvent(new CustomEvent('owui:native-audio-cfg-change',{detail:{modelId:k,prefs:{}}}))}catch{}};"
    + "window.__owuiGetNativeAudioMeta=(modelId,sn,capsCache)=>{"
    + "const cp=capsCache||window.__owuiAudioCapsCache,ac=window.__owuiGetModelAudioCaps(modelId,sn);"
    + "const supported=window.__owuiModelSupportsRawAudioOutput(modelId,sn);"
    + "if(!supported||!ac){return{supported,caps:ac,speakerMode:ac?.speaker_mode||'none',customVoicesSupported:!1,allowedLanguages:[],multilingual:!1,configuredDefaultSpeaker:'',configuredLanguage:'',defaultFormat:'wav',tunables:[],langRows:[['','Auto']],nextLang:'',voiceTopRows:[['','Auto']],voiceGroups:[],nextVoice:'',validVoiceSet:new Set(['']),params:{},hasCustomParams:!1,coerced:!1}}"
    + "const pref=window.__owuiGetNativeAudioPrefs(modelId);"
    + "const speakerMode=String(ac.speaker_mode||'none');"
    + "const customVoicesSupported=Boolean(ac.custom_voices_supported);"
    + "const rawLangs=Array.isArray(ac.supported_synthesis_languages)?ac.supported_synthesis_languages:[];"
    + "const allowedSet=new Set,allowedLanguages=[];"
    + "for(const lc of rawLangs){const n=_normL(lc);if(n&&!allowedSet.has(n)){allowedSet.add(n);allowedLanguages.push(n)}}"
    + "if(!allowedLanguages.length&&Array.isArray(ac.builtin_speakers)){for(const sp of ac.builtin_speakers){for(const lc of(Array.isArray(sp?.languages)?sp.languages:[])){const n=_normL(lc);if(n&&!allowedSet.has(n)){allowedSet.add(n);allowedLanguages.push(n)}}}}"
    + "const multilingual=Boolean(ac.multilingual!==void 0?ac.multilingual:allowedLanguages.length>1);"
    + "const configuredLanguage=_normL(ac.configured_language);"
    + "const configuredDefaultSpeaker=String(ac.configured_default_speaker||ac.default_speaker||'').trim();"
    + "const rawDefFmt=String(ac.default_output_format||ac.default_format||(Array.isArray(ac.supported_output_formats)&&ac.supported_output_formats[0])||'').trim().toLowerCase();"
    + "const defaultFormat=rawDefFmt||'wav';"
    + "const langRows=[];const allowAutoLang=allowedLanguages.length!==1||multilingual;"
    + "if(allowAutoLang){const autoLbl=configuredLanguage&&allowedSet.has(configuredLanguage)?`Auto (${_langLabel(configuredLanguage,cp)})`:'Auto';langRows.push(['',autoLbl])}"
    + "for(const lc of allowedLanguages)langRows.push([lc,_langLabel(lc,cp)]);"
    + "const reqLang=_normL(pref.language);"
    + "let nextLang='';if(reqLang&&allowedSet.has(reqLang))nextLang=reqLang;else if(!allowAutoLang&&allowedLanguages.length)nextLang=allowedLanguages[0];"
    + "const builtins=(Array.isArray(ac.builtin_speakers)?ac.builtin_speakers:[]).filter(s=>{if(!s||!s.id)return !1;if(nextLang&&Array.isArray(s.languages)&&s.languages.length){return s.languages.map(_normL).includes(nextLang)}return !0});"
    + "const bMap=new Map,builtinRows=[];"
    + "for(const s of builtins){const sid=String(s.id).trim();bMap.set(sid.toLowerCase(),s);builtinRows.push([sid,String(s.label||s.name||sid).trim()])}"
    + "const customs=customVoicesSupported?(Array.isArray(ac.custom_voices)?ac.custom_voices:[]).filter(cv=>{if(!cv||!(cv.id||cv.voice_id))return !1;"
    + "const vSup=(Array.isArray(cv.supported_languages)?cv.supported_languages:allowedLanguages).map(_normL).filter(Boolean);"
    + "return !nextLang||!vSup.length||vSup.includes(nextLang)}):[];"
    + "const customRows=[];"
    + "for(const cv of customs){const cid=String(cv.id||`custom:${cv.voice_id}`).trim();"
    + "const refL=_normL(cv.reference_language||cv.language),vSup=(Array.isArray(cv.supported_languages)?cv.supported_languages:allowedLanguages).map(_normL).filter(Boolean);"
    + "const tags=[];if(refL)tags.push(`ref: ${refL.toUpperCase()}`);if(vSup.length)tags.push(vSup.map(x=>x.toUpperCase()).join('/'));"
    + "const nm=String(cv.name||cv.display_name||cv.voice_id||cid).trim();customRows.push([cid,tags.length?`${nm} (${tags.join(' \\u00b7 ')})`:nm])}"
    + "const aliases=ac.speaker_aliases&&typeof ac.speaker_aliases==='object'?ac.speaker_aliases:{};"
    + "const aliasRows=[];"
    + "for(const[ak,av]of Object.entries(aliases)){const aId=String(ak||'').trim(),tId=String(av||'').trim();if(!aId||bMap.has(aId.toLowerCase()))continue;const tgt=bMap.get(tId.toLowerCase());if(tgt||tId){aliasRows.push([aId,`${aId} (\\u2192 ${tgt?.name||tId})`])}}"
    + "const defObj=configuredDefaultSpeaker?bMap.get(configuredDefaultSpeaker.toLowerCase()):null;"
    + "const defCv=customs.find(cv=>String(cv.id||'').toLowerCase()===configuredDefaultSpeaker.toLowerCase()||String(cv.voice_id||'').toLowerCase()===configuredDefaultSpeaker.toLowerCase());"
    + "const autoVoiceLbl=configuredDefaultSpeaker?`Auto (${defObj?.name||defCv?.name||configuredDefaultSpeaker})`:'Auto';"
    + "const voiceTopRows=[['',autoVoiceLbl]];"
    + "const voiceGroups=[];"
    + "if(builtinRows.length)voiceGroups.push({label:'Built-in Speakers',rows:builtinRows});"
    + "if(customVoicesSupported&&customRows.length)voiceGroups.push({label:'Custom Reference Voices',rows:customRows});"
    + "if(aliasRows.length)voiceGroups.push({label:'Speaker Aliases',rows:aliasRows});"
    + "const validMap=new Map;"
    + "for(const r of[...builtinRows,...customRows,...aliasRows])validMap.set(String(r[0]).toLowerCase(),String(r[0]));"
    + "const reqV=String(pref.voice||'').trim();"
    + "const nextVoice=reqV&&validMap.has(reqV.toLowerCase())?validMap.get(reqV.toLowerCase()):'';"
    + "const rawTuns=Array.isArray(ac.tunable_audio_parameters)?ac.tunable_audio_parameters:[];"
    + "const tunables=rawTuns.filter(p=>p==='tts_temperature'||p==='length_penalty');"
    + "const params={};"
    + "if(tunables.includes('tts_temperature')){const tv=_normNum(pref.tts_temperature,0,2);if(tv!==null)params.tts_temperature=tv}"
    + "if(tunables.includes('length_penalty')){const lp=_normNum(pref.length_penalty,0.1,5);if(lp!==null)params.length_penalty=lp}"
    + "const coerced=(nextLang!==reqLang)||(nextVoice!==reqV);"
    + "return{supported:!0,caps:ac,speakerMode,customVoicesSupported,allowedLanguages,multilingual,configuredDefaultSpeaker,configuredLanguage,defaultFormat,tunables,langRows,nextLang,voiceTopRows,voiceGroups,nextVoice,validVoiceSet:new Set(validMap.values()),params,hasCustomParams:Object.keys(params).length>0,coerced}};"
    + "const _buildAudioOutCfg=(modelId,isChat)=>{"
    + "const ids=Array.isArray(modelId)?modelId.filter(Boolean):[modelId].filter(Boolean);if(ids.length!==1)return null;"
    + "const mid=ids[0];if(!window.__owuiIsNativeAudioOutActiveForModel(mid,null,isChat))return null;"
    + "const meta=window.__owuiGetNativeAudioMeta(mid);"
    + "const cfg={enabled:!0,format:meta.defaultFormat||'wav'};"
    + "if(meta.nextVoice)cfg.voice=meta.nextVoice;"
    + "if(meta.nextLang)cfg.language=meta.nextLang;"
    + "if(meta.hasCustomParams)cfg.params=meta.params;"
    + "return cfg};"
    + "window.__owuiConsumeChatAudioOutConfig=modelIds=>_buildAudioOutCfg(modelIds,!0);"
    + "window.__owuiConsumeCallAudioOutConfig=modelIds=>_buildAudioOutCfg(modelIds,!1);"
    + "window.__owuiGetRealtimeNativeAudioPayload=(modelId,sn)=>{"
    + "const meta=window.__owuiGetNativeAudioMeta(modelId,sn);"
    + "return{native_voice:meta.nextVoice||'auto',native_language:meta.nextLang||'auto',format:meta.defaultFormat||'wav'}};"
    + "const _mkEl=(tag,attrs,cls)=>{const el=document.createElement(tag);if(cls)el.className=cls;if(attrs)for(const[k,v]of Object.entries(attrs))el.setAttribute(k,String(v));return el};"
    + "const _insertAfter=(parent,ref,node)=>{if(!parent||!node)return;if(ref&&ref.nextSibling){if(typeof parent.insertBefore==='function')parent.insertBefore(node,ref.nextSibling);else if(typeof parent.appendChild==='function')parent.appendChild(node)}else if(typeof parent.appendChild==='function'){parent.appendChild(node)}else if(typeof parent.insertBefore==='function'){parent.insertBefore(node,null)}};"
    + "const _origSyncChatToggle=window.__owuiSyncChatNativeAudioOutToggle;"
    + "const _syncChatNativeControls=(ids,btn)=>{"
    + "if(typeof document==='undefined'||_chatCtrlSyncing)return;_chatCtrlSyncing=!0;"
    + "try{const existing=typeof document.querySelector==='function'?document.querySelector('[data-testid=\"chat-native-audio-controls\"]'):null;"
    + "const ok=Boolean(btn&&btn.parentElement&&ids.length===1&&window.__owuiIsNativeAudioOutActiveForModel(ids[0],null,!0));"
    + "if(!ok){if(existing){window.__owuiSetVisible?.(existing,!1,'inline-flex');existing.setAttribute('aria-hidden','true');if(existing.style)existing.style.display='none'}return}"
    + "const mid=ids[0];const meta=window.__owuiGetNativeAudioMeta(mid);"
    + "if(!meta.caps){if(existing){window.__owuiSetVisible?.(existing,!1,'inline-flex');existing.setAttribute('aria-hidden','true');if(existing.style)existing.style.display='none'}return}"
    + "if(!window.__owuiAudioCapsCache&&typeof window.__owuiGetAudioCaps==='function')window.__owuiGetAudioCaps().catch(()=>{});"
    + "let box=existing;"
    + "if(!box){box=_mkEl('div',{'data-testid':'chat-native-audio-controls',style:'max-width:min(28rem,calc(100vw - 8.5rem));border-color:rgba(16,185,129,0.4);background:rgba(16,185,129,0.1)'},'inline-flex flex-wrap items-center gap-x-2 gap-y-1 rounded-2xl border px-2 py-1 text-[11px] mr-1');"
    + "const vSel=_mkEl('select',{'data-testid':'chat-native-audio-voice','aria-label':'Native audio voice',title:'Native model voice',style:'max-width:min(9.5rem,34vw);min-width:0;flex-shrink:1'},'bg-transparent text-[11px] font-medium leading-tight outline-none cursor-pointer truncate');"
    + "const lSel=_mkEl('select',{'data-testid':'chat-native-audio-language','aria-label':'Native audio output language',title:'Native speech output language',style:'max-width:min(7rem,26vw);min-width:0;flex-shrink:1'},'bg-transparent text-[11px] font-medium leading-tight outline-none cursor-pointer truncate');"
    + "const tWrap=_mkEl('label',{'data-testid':'chat-native-audio-temp-wrap',title:'MiniCPM-o TTS temperature (0.0 - 2.0)'},'inline-flex items-center gap-1 shrink-0 whitespace-nowrap leading-none');"
    + "const tLbl=_mkEl('span',null,'opacity-70');tLbl.textContent='Temp';"
    + "const tIn=_mkEl('input',{type:'number',min:'0',max:'2',step:'0.05',placeholder:'0.7','data-testid':'chat-native-tts-temp','aria-label':'Native TTS temperature',style:'width:3.25rem;height:1.25rem;line-height:1.15rem;padding:0 0.25rem;border-radius:0.375rem;border:1px solid rgba(16,185,129,0.35);font-variant-numeric:tabular-nums;box-sizing:border-box'},'w-12 bg-transparent text-[11px] text-center tabular-nums outline-none');"
    + "tWrap.appendChild(tLbl);tWrap.appendChild(tIn);"
    + "const lpWrap=_mkEl('label',{'data-testid':'chat-native-audio-lp-wrap',title:'MiniCPM-o length penalty (0.1 - 5.0)'},'inline-flex items-center gap-1 shrink-0 whitespace-nowrap leading-none');"
    + "const lpLbl=_mkEl('span',null,'opacity-70');lpLbl.textContent='Len';"
    + "const lpIn=_mkEl('input',{type:'number',min:'0.1',max:'5',step:'0.05',placeholder:'1.0','data-testid':'chat-native-length-penalty','aria-label':'Native TTS length penalty',style:'width:3.25rem;height:1.25rem;line-height:1.15rem;padding:0 0.25rem;border-radius:0.375rem;border:1px solid rgba(16,185,129,0.35);font-variant-numeric:tabular-nums;box-sizing:border-box'},'w-12 bg-transparent text-[11px] text-center tabular-nums outline-none');"
    + "lpWrap.appendChild(lpLbl);lpWrap.appendChild(lpIn);"
    + "box.appendChild(vSel);box.appendChild(lSel);box.appendChild(tWrap);box.appendChild(lpWrap);"
    + "vSel.addEventListener('change',()=>{const m0=box._owuiMid||'';if(m0)window.__owuiSetNativeAudioPrefs(m0,{voice:vSel.value})});"
    + "lSel.addEventListener('change',()=>{const m0=box._owuiMid||'';if(m0)window.__owuiSetNativeAudioPrefs(m0,{language:lSel.value})});"
    + "tIn.addEventListener('change',()=>{const m0=box._owuiMid||'';if(m0)window.__owuiSetNativeAudioPrefs(m0,{tts_temperature:tIn.value})});"
    + "lpIn.addEventListener('change',()=>{const m0=box._owuiMid||'';if(m0)window.__owuiSetNativeAudioPrefs(m0,{length_penalty:lpIn.value})});"
    + "_insertAfter(btn.parentElement,btn,box)}"
    + "else if(box.parentElement!==btn.parentElement){_insertAfter(btn.parentElement,btn,box)}"
    + "box._owuiMid=mid;"
    + "if(box.style.display!=='inline-flex')box.style.display='inline-flex';"
    + "if(box.getAttribute('aria-hidden')!==null)box.removeAttribute('aria-hidden');"
    + "const ch=box.children||[];const vSel=ch[0],lSel=ch[1],tWrap=ch[2],lpWrap=ch[3];"
    + "window.__owuiFillGroupedSelect?.(vSel,meta.voiceTopRows,meta.voiceGroups,meta.nextVoice);"
    + "window.__owuiFillFilteredSelect?.(lSel,meta.langRows,meta.nextLang);"
    + "if(lSel)lSel.disabled=meta.langRows.length<=1;"
    + "const hasT=meta.tunables.includes('tts_temperature'),hasLp=meta.tunables.includes('length_penalty');"
    + "if(tWrap){window.__owuiSetVisible?.(tWrap,hasT,'inline-flex');const tIn=tWrap.children?.[1];const tv=meta.params.tts_temperature??'';if(tIn&&String(tIn.value)!==String(tv))tIn.value=tv}"
    + "if(lpWrap){window.__owuiSetVisible?.(lpWrap,hasLp,'inline-flex');const lpIn=lpWrap.children?.[1];const lv=meta.params.length_penalty??'';if(lpIn&&String(lpIn.value)!==String(lv))lpIn.value=lv}"
    + "}finally{_chatCtrlSyncing=!1}};"
    + "window.__owuiSyncChatNativeAudioOutToggle=modelIds=>{"
    + "if(Array.isArray(modelIds))_curChatModelsStageE=modelIds;"
    + "const ids=_curChatModelsStageE.filter(Boolean);"
    + "_origSyncChatToggle?.(modelIds);"
    + "const btn=typeof document!=='undefined'&&typeof document.querySelector==='function'?document.querySelector('[data-testid=\"chat-native-audio-out-toggle\"]'):null;"
    + "_syncChatNativeControls(ids,btn)};"
    + "window.__owuiSyncCallTtsPillMode=(dom,opts)=>{"
    + "const ttsPill=dom?.ttsPill;if(!ttsPill)return!1;"
    + "const sn=opts?.sn||window.__owuiVoiceLlmSnap,cp=opts?.caps||window.__owuiAudioCapsCache;"
    + "const mid=String(opts?.modelId||window.__owuiGetActiveEligibleId?.(sn)||'').trim();"
    + "const isNatActive=Boolean(mid&&window.__owuiIsNativeAudioOutActiveForModel(mid,sn,!1));"
    + "if(dom?.nativeOutCb)dom.nativeOutCb.checked=isNatActive;"
    + "const isRt=opts?.mode==='realtime';"
    + "const lk=Boolean(opts?.locked);"
    + "const badge=ttsPill.querySelector?.('[data-testid=\"call-tts-mode-badge\"]')||ttsPill.firstElementChild||ttsPill.children?.[0]||null;"
    + "let group=ttsPill.querySelector?.('[data-testid=\"call-native-tts-group\"]')||null;"
    + "if(!group){group=_mkEl('span',{'data-testid':'call-native-tts-group',style:'display:none'},'hidden');"
    + "const nLang=_mkEl('select',{'data-testid':'call-native-language','aria-label':'Native audio output language',title:'Native model speech language',style:'max-width:min(7.5rem,28vw);min-width:0;flex-shrink:1'},'bg-transparent text-xs font-medium leading-tight outline-none cursor-pointer truncate disabled:opacity-50 disabled:cursor-not-allowed');"
    + "const nVoice=_mkEl('select',{'data-testid':'call-native-voice','aria-label':'Native audio output voice',title:'Native model speaker or custom voice',style:'max-width:min(11.5rem,42vw);min-width:0;flex-shrink:1'},'bg-transparent text-xs font-medium leading-tight outline-none cursor-pointer truncate disabled:opacity-50 disabled:cursor-not-allowed');"
    + "const tempWrap=_mkEl('label',{'data-testid':'call-native-temp-wrap',style:'display:none',title:'TTS Temperature (0.0 - 2.0)'},'hidden items-center gap-1 shrink-0 whitespace-nowrap text-[11px] leading-none select-none');"
    + "const tempLbl=_mkEl('span',null,'opacity-70');tempLbl.textContent='Temp';"
    + "const tempIn=_mkEl('input',{type:'number',min:'0',max:'2',step:'0.05',placeholder:'0.7','data-testid':'call-native-tts-temp','aria-label':'Native audio TTS temperature',style:'width:3.5rem;height:1.375rem;line-height:1.25rem;padding:0 0.25rem;border-radius:0.375rem;border:1px solid rgba(128,128,128,0.35);font-variant-numeric:tabular-nums;box-sizing:border-box'},'w-14 bg-transparent text-xs text-center tabular-nums outline-none disabled:opacity-50');"
    + "tempWrap.appendChild(tempLbl);tempWrap.appendChild(tempIn);"
    + "const lpWrap=_mkEl('label',{'data-testid':'call-native-lp-wrap',style:'display:none',title:'TTS Length Penalty (0.1 - 5.0)'},'hidden items-center gap-1 shrink-0 whitespace-nowrap text-[11px] leading-none select-none');"
    + "const lpLbl=_mkEl('span',null,'opacity-70');lpLbl.textContent='Len Pen';"
    + "const lpIn=_mkEl('input',{type:'number',min:'0.1',max:'5',step:'0.05',placeholder:'1.0','data-testid':'call-native-length-penalty','aria-label':'Native audio length penalty',style:'width:3.5rem;height:1.375rem;line-height:1.25rem;padding:0 0.25rem;border-radius:0.375rem;border:1px solid rgba(128,128,128,0.35);font-variant-numeric:tabular-nums;box-sizing:border-box'},'w-14 bg-transparent text-xs text-center tabular-nums outline-none disabled:opacity-50');"
    + "lpWrap.appendChild(lpLbl);lpWrap.appendChild(lpIn);"
    + "const rstBtn=_mkEl('button',{type:'button','data-testid':'call-native-reset',style:'display:none',title:'Reset native audio overrides','aria-label':'Reset native audio overrides'},'hidden items-center shrink-0 whitespace-nowrap text-[11px] font-medium leading-none opacity-75 hover:opacity-100 disabled:opacity-40 cursor-pointer');rstBtn.textContent='\\u21ba Reset';"
    + "group.appendChild(nLang);group.appendChild(nVoice);group.appendChild(tempWrap);group.appendChild(lpWrap);group.appendChild(rstBtn);"
    + "ttsPill.appendChild(group);"
    + "nLang.addEventListener('change',()=>{const m0=group._owuiMid||'';if(!m0)return;window.__owuiSetNativeAudioPrefs(m0,{language:nLang.value});const meta2=window.__owuiGetNativeAudioMeta(m0,group._owuiSn,group._owuiCp);group._onNativeChange?.(meta2)});"
    + "nVoice.addEventListener('change',()=>{const m0=group._owuiMid||'';if(!m0)return;window.__owuiSetNativeAudioPrefs(m0,{voice:nVoice.value});const meta2=window.__owuiGetNativeAudioMeta(m0,group._owuiSn,group._owuiCp);group._onNativeChange?.(meta2)});"
    + "tempIn.addEventListener('change',()=>{const m0=group._owuiMid||'';if(!m0)return;window.__owuiSetNativeAudioPrefs(m0,{tts_temperature:tempIn.value});const meta2=window.__owuiGetNativeAudioMeta(m0,group._owuiSn,group._owuiCp);group._onNativeChange?.(meta2)});"
    + "lpIn.addEventListener('change',()=>{const m0=group._owuiMid||'';if(!m0)return;window.__owuiSetNativeAudioPrefs(m0,{length_penalty:lpIn.value});const meta2=window.__owuiGetNativeAudioMeta(m0,group._owuiSn,group._owuiCp);group._onNativeChange?.(meta2)});"
    + "rstBtn.addEventListener('click',()=>{const m0=group._owuiMid||'';if(!m0)return;window.__owuiResetNativeAudioPrefs(m0);const meta2=window.__owuiGetNativeAudioMeta(m0,group._owuiSn,group._owuiCp);group._onNativeChange?.(meta2)})}"
    + "group._owuiMid=mid;group._owuiSn=sn;group._owuiCp=cp;group._onNativeChange=opts?.onNativeChange||null;"
    + "const extList=[dom?.ttsEngineSel,dom?.ttsSel,dom?.ttsVoiceSel,dom?.spWrap,dom?.ptWrap,dom?.tuneReset,dom?.ttsCbW];"
    + "if(isNatActive){"
    + "ttsPill.setAttribute('data-tts-mode','native');"
    + "if(badge&&badge.textContent!=='Native Audio')badge.textContent='Native Audio';"
    + "window.__owuiSetVisible?.(ttsPill,!0,'inline-flex');"
    + "for(const el of extList){if(el&&el.style)el.style.display='none'}"
    + "const meta=window.__owuiGetNativeAudioMeta(mid,sn,cp);"
    + "window.__owuiSetVisible?.(group,!0,'contents');"
    + "const ch=group.children||[];const nLang=ch[0],nVoice=ch[1],tempWrap=ch[2],lpWrap=ch[3],rstBtn=ch[4];"
    + "window.__owuiFillFilteredSelect?.(nLang,meta.langRows,meta.nextLang);"
    + "if(nLang)nLang.disabled=lk||meta.langRows.length<=1;"
    + "window.__owuiFillGroupedSelect?.(nVoice,meta.voiceTopRows,meta.voiceGroups,meta.nextVoice);"
    + "if(nVoice)nVoice.disabled=lk;"
    + "const showTemp=!isRt&&meta.tunables.includes('tts_temperature'),showLp=!isRt&&meta.tunables.includes('length_penalty');"
    + "if(tempWrap){window.__owuiSetVisible?.(tempWrap,showTemp,'inline-flex');const tIn=tempWrap.children?.[1];if(tIn){const v0=meta.params.tts_temperature??'';if(String(tIn.value)!==String(v0))tIn.value=v0;tIn.disabled=lk}}"
    + "if(lpWrap){window.__owuiSetVisible?.(lpWrap,showLp,'inline-flex');const lIn=lpWrap.children?.[1];if(lIn){const v0=meta.params.length_penalty??'';if(String(lIn.value)!==String(v0))lIn.value=v0;lIn.disabled=lk}}"
    + "if(rstBtn){const hasOvr=Boolean(meta.nextVoice||meta.nextLang||meta.hasCustomParams);window.__owuiSetVisible?.(rstBtn,hasOvr,'inline-flex');rstBtn.disabled=lk}"
    + "if(dom?.syncBtn){const hasStt=Boolean(cp&&typeof cp==='object'?(cp.features?(isRt?(cp.features.realtime_stt_selection??cp.features.stt_selection):cp.features.stt_selection):cp.gateway_supported):window.__owuiAudioCapsCache);if(hasStt)window.__owuiSetVisible?.(dom.syncBtn,!0,'inline-flex')}"
    + "return !0}"
    + "ttsPill.setAttribute('data-tts-mode','external');"
    + "if(badge&&badge.textContent!=='TTS')badge.textContent='TTS';"
    + "window.__owuiSetVisible?.(group,!1,'contents');"
    + "for(const el of[dom?.ttsEngineSel,dom?.ttsSel,dom?.ttsVoiceSel,dom?.ttsCbW]){if(el&&el.style&&el.style.display==='none')el.style.display=''}"
    + "return !1};"
    + "const _origSyncFeat=window.__owuiSyncVoiceFeatureDom;"
    + "if(typeof _origSyncFeat==='function'&&!_origSyncFeat.__owuiStageE){"
    + "const _wrFeat=function(dom,cp,isRt){const res=_origSyncFeat.apply(this,arguments);"
    + "if(dom?.ttsPill&&dom.ttsPill.getAttribute?.('data-tts-mode')==='native'){window.__owuiSetVisible?.(dom.ttsPill,!0,'inline-flex');if(res?.stt&&dom.syncBtn)window.__owuiSetVisible?.(dom.syncBtn,!0,'inline-flex');if(dom.lockWrap)window.__owuiSetVisible?.(dom.lockWrap,!0,'inline-flex')}"
    + "return res};_wrFeat.__owuiStageE=!0;window.__owuiSyncVoiceFeatureDom=_wrFeat}"
    + "const _origSyncTune=window.__owuiSyncTtsTuningUi;"
    + "if(typeof _origSyncTune==='function'&&!_origSyncTune.__owuiStageE){"
    + "const _wrTune=function(dom){const res=_origSyncTune.apply(this,arguments);"
    + "const pill=dom?.spWrap?.closest?.('[data-testid=\"call-tts-pill\"]')||dom?.spWrap?.parentElement||null;"
    + "if(pill?.getAttribute?.('data-tts-mode')==='native'){if(dom?.spWrap?.style)dom.spWrap.style.display='none';if(dom?.ptWrap?.style)dom.ptWrap.style.display='none';if(dom?.tuneReset?.style)dom.tuneReset.style.display='none'}"
    + "return res};_wrTune.__owuiStageE=!0;window.__owuiSyncTtsTuningUi=_wrTune}"
    + "const _origApplyLock=window.__owuiApplyVoiceLockDom;"
    + "if(typeof _origApplyLock==='function'&&!_origApplyLock.__owuiStageE){"
    + "const _wrLock=function(locked,els){const res=_origApplyLock.apply(this,arguments);"
    + "const lk=Boolean(locked);const pill=els?.ttsPill;"
    + "const grp=pill?.querySelector?.('[data-testid=\"call-native-tts-group\"]')||null;"
    + "if(grp&&typeof grp.querySelectorAll==='function'){for(const ctrl of grp.querySelectorAll('select,input,button')){if(ctrl.getAttribute?.('data-testid')==='call-native-language'&&ctrl.options?.length<=1)continue;ctrl.disabled=lk}}"
    + "return res};_wrLock.__owuiStageE=!0;window.__owuiApplyVoiceLockDom=_wrLock}"
    + "window.__owuiSyncSttToNativeLang=(sttLang,modelId,sn,capsCache,onErr)=>{"
    + "const sL=_normL(sttLang),cp=capsCache||window.__owuiAudioCapsCache;"
    + "if(!sL){window.__owuiSetNativeAudioPrefs(modelId,{language:''});return !0}"
    + "const meta=window.__owuiGetNativeAudioMeta(modelId,sn,cp);"
    + "if(meta.allowedLanguages.length&&!meta.allowedLanguages.includes(sL)){onErr?.(`Selected model native audio does not support language \"${sL}\" (supported: ${meta.allowedLanguages.join(', ')})`);return !1}"
    + "window.__owuiSetNativeAudioPrefs(modelId,{language:sL});return !0};"
    + "if(typeof window.addEventListener==='function'){"
    + "window.addEventListener('owui:native-audio-cfg-change',()=>window.__owuiSyncChatNativeAudioOutToggle?.(_curChatModelsStageE));"
    + "window.addEventListener('owui:audio-caps-loaded',()=>window.__owuiSyncChatNativeAudioOutToggle?.(_curChatModelsStageE))}"
    + "window.__owuiActiveStdVoiceModel=window.__owuiActiveStdVoiceModel||'';"
    + "window.__owuiGetActiveStdVoiceModelId=()=>window.__owuiActiveStdVoiceModel||'';"
    + "window.__owuiSetActiveStdVoiceModelId=mid=>{window.__owuiActiveStdVoiceModel=String(mid||'').trim();return window.__owuiActiveStdVoiceModel};"
    + "window.__owuiSyncUserModelsCache=arr=>{if(Array.isArray(arr))window.__owuiUserChatModels=arr;return Array.isArray(window.__owuiUserChatModels)?window.__owuiUserChatModels:null};"
    + "const _matchOwGwModel=(um,gid)=>{const gw=String(gid||'').trim().toLowerCase();if(!um||!gw)return !1;const uid=String(um.id||'').trim().toLowerCase(),bid=String(um.base_model_id||um?.info?.base_model_id||'').trim().toLowerCase(),owned=String(um.owned_by||'').trim().toLowerCase();if(uid&&!uid.startsWith('agent:')&&owned!=='machine'&&(uid===gw||uid.endsWith('.'+gw)||uid.endsWith('/'+gw)))return !0;if(bid&&(bid===gw||bid.endsWith('.'+gw)||bid.endsWith('/'+gw)))return !0;return !1};"
    + "window.__owuiFilterVoiceSnapForUser=(sn,chatModels)=>{if(!sn||typeof sn!=='object')return sn;const umList=Array.isArray(chatModels)?window.__owuiSyncUserModelsCache(chatModels):window.__owuiUserChatModels;if(!Array.isArray(umList))return sn;const visList=umList.filter(x=>x&&x.id&&!(x?.info?.meta?.hidden));const origEl=Array.isArray(sn.eligible_models)?sn.eligible_models:[];const filtEl=origEl.filter(em=>em&&em.id&&visList.some(um=>_matchOwGwModel(um,em.id)));const actRaw=String(sn.active_model||'').trim();const actVis=Boolean(actRaw&&filtEl.some(em=>String(em.id||'').trim().toLowerCase()===actRaw.toLowerCase()));const next={...sn,eligible_models:filtEl};if(actRaw&&!actVis){next.active_model=null;next.ready=!1;if(!filtEl.length)next.status='no_accessible_models'}return next};"
    + "const _origSyncLlm=window.__owuiSyncVoiceLlmControls;"
    + "if(typeof _origSyncLlm==='function'&&!_origSyncLlm.__owuiStageE){const _wrSyncLlm=function(dom,sn,st){return _origSyncLlm.call(this,dom,window.__owuiFilterVoiceSnapForUser(sn),st)};_wrSyncLlm.__owuiStageE=!0;window.__owuiSyncVoiceLlmControls=_wrSyncLlm}"
    + "window.__owuiFindEligibleVoiceModel=(sn,mid,chatModels)=>{const want=String(mid||'').trim();if(!want)return'';const umList=Array.isArray(chatModels)?window.__owuiSyncUserModelsCache(chatModels):window.__owuiUserChatModels;const snap=window.__owuiFilterVoiceSnapForUser(sn||window.__owuiVoiceLlmSnap,umList);const ls=Array.isArray(snap?.eligible_models)?snap.eligible_models:[];const wl=want.toLowerCase();const findHit=q=>{const ql=String(q||'').trim().toLowerCase();if(!ql)return null;return ls.find(x=>String(x?.id||'')===String(q).trim())||ls.find(x=>String(x?.id||'').toLowerCase()===ql)||ls.find(x=>String(x?.name||'').toLowerCase()===ql||String(x?.display_name||'').toLowerCase()===ql)||ls.find(x=>{const xl=String(x?.id||'').toLowerCase();return xl.endsWith('.'+ql)||xl.endsWith('/'+ql)})};let m0=findHit(want);if(!m0&&Array.isArray(umList)){const ow=umList.find(x=>String(x?.id||'').trim().toLowerCase()===wl&&!(x?.info?.meta?.hidden));const bid=String(ow?.base_model_id||ow?.info?.base_model_id||'').trim();if(bid)m0=findHit(bid)}return m0?String(m0.id||'').trim():''};"
    + "window.__owuiEmitVoiceSelectLlm=mid=>{const next=String(mid||'').trim();if(!next)return'';try{if(typeof window.dispatchEvent==='function'&&typeof CustomEvent==='function')window.dispatchEvent(new CustomEvent('owui:voice-select-llm',{detail:{modelId:next}}))}catch{}return next};"
    + "})();"
)


def _replace_once(content: str, target: str, replacement: str, label: str) -> str:
    cnt = content.count(target)
    if cnt != 1:
        raise RuntimeError(f"Expected 1 match for {label!r}, found {cnt}")
    return content.replace(target, replacement, 1)


def apply_stage_e_native_and_voice_patch(content: str) -> str:
    if PATCH_MARKER in content:
        return content
    if REQUIRED_MARKER not in content:
        raise RuntimeError(f"Missing required {REQUIRED_MARKER!r} base patch in target file")

    # 1. Inject STAGE_E_HELPER_JS right before `function G4(O,o){`
    g4_anchor = "function G4(O,o){"
    content = _replace_once(
        content,
        g4_anchor,
        f"{STAGE_E_HELPER_JS}{g4_anchor}",
        "STAGE_E_HELPER_JS before G4",
    )

    # 2. Emit `owui:audio-caps-loaded` when __owuiGetAudioCaps resolves so Chat/Overlay refresh labels
    old_caps_done = "window.__owuiAudioCapsCache=d;return d}return null}"
    new_caps_done = (
        "window.__owuiAudioCapsCache=d;"
        "try{typeof window.dispatchEvent==='function'&&window.dispatchEvent(new CustomEvent('owui:audio-caps-loaded',{detail:d}))}catch{}"
        "return d}return null}"
    )
    content = _replace_once(content, old_caps_done, new_caps_done, "__owuiGetAudioCaps dispatch event")

    # 3. Extend Step 10 MutationObserver check so chat-native-audio-controls mutations don't re-trigger sync
    old_step10_obs = (
        "const ex=document.querySelector('[data-testid=\"chat-native-audio-out-toggle\"]');"
        "if(!vb){if(ex&&ex.style.display!=='none')window.__owuiSyncChatNativeAudioOutToggle?.(_curChatModels);return}"
        "const st=window.__owuiIsChatNativeAudioOutEnabled()?'on':'off';"
        "if(ex&&ex.parentElement===vb.parentElement&&ex.style.display==='inline-flex'&&ex.getAttribute('data-owui-audio-state')===st)return;"
        "if(Array.isArray(muts)&&muts.length&&ex&&muts.every(m=>m&&(m.target===ex||(typeof ex.contains==='function'&&ex.contains(m.target)))))return;"
    )
    new_step10_obs = (
        "const ex=document.querySelector('[data-testid=\"chat-native-audio-out-toggle\"]');"
        "const ctrl=document.querySelector('[data-testid=\"chat-native-audio-controls\"]');"
        "if(!vb){if(ex&&ex.style.display!=='none')window.__owuiSyncChatNativeAudioOutToggle?.(_curChatModels);return}"
        "const st=window.__owuiIsChatNativeAudioOutEnabled()?'on':'off';"
        "if(ex&&ex.parentElement===vb.parentElement&&ex.style.display==='inline-flex'&&ex.getAttribute('data-owui-audio-state')===st&&(st==='off'||(ctrl&&ctrl.parentElement===vb.parentElement&&ctrl.style.display==='inline-flex')))return;"
        "if(Array.isArray(muts)&&muts.length&&ex&&muts.every(m=>m&&(m.target===ex||(typeof ex.contains==='function'&&ex.contains(m.target))||m.target===ctrl||(ctrl&&typeof ctrl.contains==='function'&&ctrl.contains(m.target)))))return;"
    )
    content = _replace_once(content, old_step10_obs, new_step10_obs, "Step 10 MutationObserver guard with chat-native-audio-controls")

    # 4. Fix __owuiGetTtsCascadeMeta: exclude native-only engines from standalone TTS & fix multilingual supported_languages filtering
    old_tts_eng_arr = (
        'const engines=(Array.isArray(cp.tts_engines)?cp.tts_engines:[]).filter(e=>e&&typeof e==="object"&&String(e.engine_name||"").trim());'
    )
    new_tts_eng_arr = (
        'const engines=(Array.isArray(cp.tts_engines)?cp.tts_engines:[]).filter(e=>e&&typeof e==="object"&&String(e.engine_name||"").trim()&&!window.__owuiIsNativeOnlyAudioEngine?.(e));'
    )
    content = _replace_once(content, old_tts_eng_arr, new_tts_eng_arr, "Exclude native-only engines from TTS cascade engine pool")

    old_tts_eng_loop = (
        'const eRows=[];for(const eng of engines){const en=window.__owuiNormTtsEng(eng.engine_name);if(en&&!eMap.has(en)){eMap.set(en,eng);'
    )
    new_tts_eng_loop = (
        'const eRows=[];for(const eng of engines){if(window.__owuiIsNativeOnlyAudioEngine?.(eng))continue;'
        'const en=window.__owuiNormTtsEng(eng.engine_name);if(en&&!eMap.has(en)){eMap.set(en,eng);'
    )
    content = _replace_once(content, old_tts_eng_loop, new_tts_eng_loop, "Exclude native-only engines from TTS cascade")

    old_multi_v = (
        'const _isMultiV=v=>{const vl=_nLang(v?.language);return vl==="multilingual"||vl==="multi"||Boolean(v?.multilingual)||(Array.isArray(v?.supported_languages)&&v.supported_languages.length>1)};'
        'const _vSupp=v=>{if(_isMultiV(v))return !0;if(!nextLang)return !1;if(_nLang(v.language)===nextLang)return !0;return Array.isArray(v.supported_languages)&&v.supported_languages.map(_nLang).includes(nextLang)};'
        'const filtV=voices.filter(v=>poolENames.has(window.__owuiNormTtsEng(v.engine))&&_vSupp(v));'
        'const multiE=poolEngs.length>1,voiceRows=[["","Auto"]],vSet=new Set;'
        'for(const v of filtV){const vid=String(v.id).trim();if(!vid||vSet.has(vid))continue;vSet.add(vid);'
        'const bn=String(v.name||vid).trim(),et=window.__owuiNormTtsEng(v.engine),isM=_isMultiV(v),lt=isM?"Multilingual":_nLang(v.language).toUpperCase();'
        'const ex=[];if(multiE&&et)ex.push(et);if(!nextLang&&lt)ex.push(lt);'
        'voiceRows.push([vid,ex.length?`${bn} (${ex.join(" \\u00b7 ")})`:bn])}'
    )
    new_multi_v = (
        'const _vLangs=v=>{const arr=Array.isArray(v?.supported_languages)?v.supported_languages.map(_nLang).filter(x=>x&&x!=="multilingual"&&x!=="multi"&&x!=="all"):[];return[...new Set(arr)]};'
        'const _isMultiV=v=>{const vl=_nLang(v?.language),sl=_vLangs(v);return vl==="multilingual"||vl==="multi"||vl==="all"||Boolean(v?.multilingual)||sl.length>1};'
        'const _vSupp=v=>{const sl=_vLangs(v),vl=_nLang(v?.language);if(!nextLang)return _isMultiV(v);if(sl.length)return sl.includes(nextLang);if(vl==="multilingual"||vl==="multi"||vl==="all")return !0;return vl===nextLang};'
        'const filtV=voices.filter(v=>poolENames.has(window.__owuiNormTtsEng(v.engine))&&_vSupp(v));'
        'const multiE=poolEngs.length>1,voiceRows=[["","Auto"]],vSet=new Set;'
        'for(const v of filtV){const vid=String(v.id).trim();if(!vid||vSet.has(vid))continue;vSet.add(vid);'
        'const bn=String(v.name||vid).trim(),et=window.__owuiNormTtsEng(v.engine),sl=_vLangs(v),refL=_nLang(v?.reference_language),isM=_isMultiV(v);'
        'const lt=isM?(sl.length?`${sl.length} langs`:"Multilingual"):((sl[0]||_nLang(v.language)).toUpperCase());'
        'const ex=[];if(multiE&&et)ex.push(et);if(refL&&isM)ex.push(`ref:${refL.toUpperCase()}`);if(!nextLang&&lt)ex.push(lt);'
        'voiceRows.push([vid,ex.length?`${bn} (${ex.join(" \\u00b7 ")})`:bn])}'
    )
    content = _replace_once(content, old_multi_v, new_multi_v, "Multilingual custom voice filtering & reference_language label")

    # 5. Wire G4 Standard CallOverlay: switch call-tts-pill between External TTS and Native Audio cleanly
    # Declare _syncG4TtsPill BEFORE _renderG4Opts so initial synchronous _renderG4Opts(...) avoids TDZ ReferenceError.
    old_g4_render_head = '_g4CapSt={};const _renderG4Opts=(cp,persistCoerce)=>{'
    new_g4_render_head = (
        '_g4CapSt={};'
        'const _syncG4TtsPill=(sn0,cp0)=>{const _m0=String(e(_llmSel)||e(_activeLlm)||"").trim(),lk0=Boolean(e(_voiceRunning)&&e(_lockControls));'
        'const _nat=window.__owuiSyncCallTtsPillMode?.({ttsPill:_ttsPill,ttsEngineSel:_teSel,ttsSel:_tSel,ttsVoiceSel:_tvSel,spWrap:_tspW,ptWrap:_tptW,tuneReset:_tResetBtn,ttsCbW:_ttsCbW,syncBtn:_syncBtn,nativeOutCb:_nativeOutCb},{sn:sn0,caps:cp0,modelId:_m0,mode:"standard",locked:lk0,onNativeChange:()=>{_syncG4TtsPill(window.__owuiVoiceLlmSnap,window.__owuiAudioCapsCache)}});'
        'return Boolean(_nat)};'
        'const _renderG4Opts=(cp,persistCoerce)=>{'
    )
    content = _replace_once(content, old_g4_render_head, new_g4_render_head, "G4 declare _syncG4TtsPill before _renderG4Opts")

    old_g4_sync_btn = '_syncBtn&&S("click",_syncBtn,()=>{if(e(_voiceRunning)&&e(_lockControls))return;_syncSttTtsLang()});'
    new_g4_sync_btn = (
        '_syncBtn&&S("click",_syncBtn,()=>{if(e(_voiceRunning)&&e(_lockControls))return;'
        'const _m0=String(e(_llmSel)||e(_activeLlm)||"").trim();'
        'if(_m0&&window.__owuiModelSupportsRawAudioOutput?.(_m0)&&window.__owuiIsNativeAudioOutEnabled?.()){'
        'if(window.__owuiSyncSttToNativeLang?.(e(_sttLocal),_m0,window.__owuiVoiceLlmSnap,window.__owuiAudioCapsCache,m=>Nt.error(m))){_syncG4Ui(window.__owuiVoiceLlmSnap)}return}'
        '_syncSttTtsLang()});'
    )
    content = _replace_once(content, old_g4_sync_btn, new_g4_sync_btn, "G4 Sync button supports Native Audio Out language")

    old_g4_sync_ui = (
        'const _syncG4Ui=sn=>{window.__owuiSyncVoiceLlmControls({selWrap:_llmSelWrap,selEl:_llmSelEl,toggleBtn:_voiceToggleBtn,lockWrap:_lockWrap,lockCb:_lockCb,nativeInWrap:_nativeInWrap,nativeInCb:_nativeInCb,nativeOutWrap:_nativeOutWrap,nativeOutCb:_nativeOutCb,ttsVramWrap:_ttsVramWrap,ttsVramCb:_ttsVramCb,sttVramWrap:_sttVramWrap,sttVramCb:_sttVramCb},sn,{selectedModel:e(_llmSel),activeModel:e(_activeLlm),checking:e(_llmChecking),loading:e(_llmLoading),listening:e(_voiceRunning),mode:"standard"})};'
    )
    new_g4_sync_ui = (
        'const _syncG4Ui=sn=>{window.__owuiSyncUserModelsCache?.(typeof a==="function"?a():null);const snF=window.__owuiFilterVoiceSnapForUser?.(sn)||sn;window.__owuiSyncVoiceLlmControls({selWrap:_llmSelWrap,selEl:_llmSelEl,toggleBtn:_voiceToggleBtn,lockWrap:_lockWrap,lockCb:_lockCb,nativeInWrap:_nativeInWrap,nativeInCb:_nativeInCb,nativeOutWrap:_nativeOutWrap,nativeOutCb:_nativeOutCb,ttsVramWrap:_ttsVramWrap,ttsVramCb:_ttsVramCb,sttVramWrap:_sttVramWrap,sttVramCb:_sttVramCb},snF,{selectedModel:e(_llmSel),activeModel:e(_activeLlm),checking:e(_llmChecking),loading:e(_llmLoading),listening:e(_voiceRunning),mode:"standard"});'
        '_syncG4TtsPill(snF,window.__owuiAudioCapsCache)};'
    )
    content = _replace_once(content, old_g4_sync_ui, new_g4_sync_ui, "G4 _syncG4Ui switches call-tts-pill mode")

    old_g4_nat_out_cb = (
        '_nativeOutCb&&S("change",_nativeOutCb,()=>{const no=Boolean(window.__owuiSetNativeAudioOutEnabled?.(_nativeOutCb.checked));r(_nativeAudioOutWf,no);_syncG4Ui(window.__owuiVoiceLlmSnap)});'
    )
    new_g4_nat_out_cb = (
        '_nativeOutCb&&S("change",_nativeOutCb,()=>{const no=Boolean(window.__owuiSetNativeAudioOutEnabled?.(_nativeOutCb.checked));r(_nativeAudioOutWf,no);_syncG4Ui(window.__owuiVoiceLlmSnap);_renderG4Opts(window.__owuiAudioCapsCache,!1)});'
    )
    content = _replace_once(content, old_g4_nat_out_cb, new_g4_nat_out_cb, "G4 _nativeOutCb restores external TTS tuning options cleanly")

    old_g4_render_tail = (
        'window.__owuiSyncTtsTuningUi?.({spWrap:_tspW,spEl:_tspEl,spVal:_tspV,ptWrap:_tptW,ptEl:_tptEl,ptVal:_tptV,tuneReset:_tResetBtn},tCas,e(_ttsSpeedLocal),e(_ttsPitchLocal));'
    )
    new_g4_render_tail = (
        'window.__owuiSyncTtsTuningUi?.({spWrap:_tspW,spEl:_tspEl,spVal:_tspV,ptWrap:_tptW,ptEl:_tptEl,ptVal:_tptV,tuneReset:_tResetBtn},tCas,e(_ttsSpeedLocal),e(_ttsPitchLocal));'
        '_syncG4TtsPill(window.__owuiVoiceLlmSnap,cp);'
    )
    content = _replace_once(content, old_g4_render_tail, new_g4_render_tail, "G4 _renderG4Opts re-applies native pill visibility")

    # 6. Wire t3 Realtime CallOverlay: switch call-tts-pill cleanly, push bridge.native_audio_config live, and sync C2 auth frame
    old_t3_apply_llm = (
        'const _applyRtLlmDom=sn=>{const br=C();const liveOn=Boolean(br?.connected||br?.connecting||br?.reconnecting);'
        'const actId=String(br?.activeLlmId??window.__owuiGetActiveEligibleId(sn)??"").trim();'
        'const selId=String(br?.selectedLlmId||actId||"").trim();'
        'window.__owuiSyncVoiceLlmControls({selWrap:_rtLlmSelWrap,selEl:_rtLlmSelEl,toggleBtn:_rtToggleBtn,lockWrap:_rtLockWrap,lockCb:_rtLockCb,nativeInWrap:_rtNativeInWrap,nativeInCb:_rtNativeInCb,nativeOutWrap:_rtNativeOutWrap,nativeOutCb:_rtNativeOutCb,ttsVramWrap:_rtTtsVramWrap,ttsVramCb:_rtTtsVramCb,sttVramWrap:_rtSttVramWrap,sttVramCb:_rtSttVramCb},sn,{selectedModel:selId,activeModel:actId,checking:Boolean(br?.llmChecking),loading:Boolean(br?.llmBusy),listening:liveOn,mode:"realtime"})};'
    )
    new_t3_apply_llm = (
        'const _syncRtTtsPill=(sn0,cp0)=>{const br=C();const liveOn=Boolean(br?.connected||br?.connecting||br?.reconnecting);'
        'const actId=String(br?.activeLlmId??window.__owuiGetActiveEligibleId(sn0)??"").trim();'
        'const selId=String(br?.selectedLlmId||actId||"").trim();'
        'const lk0=Boolean(liveOn&&window.__owuiGetVoiceControlsLockEnabled?.());'
        'return Boolean(window.__owuiSyncCallTtsPillMode?.({ttsPill:_rtTtsPill,ttsEngineSel:_teSel,ttsSel:_tSel,ttsVoiceSel:_tvSel,spWrap:_tspW,ptWrap:_tptW,tuneReset:_tResetBtn,ttsCbW:_ttsCbW,syncBtn:_syncBtn,nativeOutCb:_rtNativeOutCb},{sn:sn0,caps:cp0,modelId:selId,mode:"realtime",locked:lk0,onNativeChange:()=>{_syncRtTtsPill(window.__owuiVoiceLlmSnap,window.__owuiAudioCapsCache);const b0=C();if(b0?.connected){const mid0=String(b0.activeLlmId||b0.selectedLlmId||selId||"").trim();const p0=window.__owuiGetRealtimeNativeAudioPayload?.(mid0,window.__owuiVoiceLlmSnap);p0&&b0.setNativeAudioConfig?.({native_voice:p0.native_voice,language:p0.native_language})}}}))};'
        'const _applyRtLlmDom=sn=>{window.__owuiSyncUserModelsCache?.(typeof a==="function"?a():null);const snF=window.__owuiFilterVoiceSnapForUser?.(sn)||sn;const br=C();const liveOn=Boolean(br?.connected||br?.connecting||br?.reconnecting);'
        'const actId=String(br?.activeLlmId??window.__owuiGetActiveEligibleId(snF)??"").trim();'
        'const selId=String(br?.selectedLlmId||actId||"").trim();'
        'window.__owuiSyncVoiceLlmControls({selWrap:_rtLlmSelWrap,selEl:_rtLlmSelEl,toggleBtn:_rtToggleBtn,lockWrap:_rtLockWrap,lockCb:_rtLockCb,nativeInWrap:_rtNativeInWrap,nativeInCb:_rtNativeInCb,nativeOutWrap:_rtNativeOutWrap,nativeOutCb:_rtNativeOutCb,ttsVramWrap:_rtTtsVramWrap,ttsVramCb:_rtTtsVramCb,sttVramWrap:_rtSttVramWrap,sttVramCb:_rtSttVramCb},snF,{selectedModel:selId,activeModel:actId,checking:Boolean(br?.llmChecking),loading:Boolean(br?.llmBusy),listening:liveOn,mode:"realtime"});'
        '_syncRtTtsPill(snF,window.__owuiAudioCapsCache)};'
    )
    content = _replace_once(content, old_t3_apply_llm, new_t3_apply_llm, "t3 _applyRtLlmDom switches call-tts-pill mode")

    old_t3_render_tail = (
        'window.__owuiSyncTtsTuningUi?.({spWrap:_tspW,spEl:_tspEl,spVal:_tspV,ptWrap:_tptW,ptEl:_tptEl,ptVal:_tptV,tuneReset:_tResetBtn},tCas,curSp,curPt);'
    )
    new_t3_render_tail = (
        'window.__owuiSyncTtsTuningUi?.({spWrap:_tspW,spEl:_tspEl,spVal:_tspV,ptWrap:_tptW,ptEl:_tptEl,ptVal:_tptV,tuneReset:_tResetBtn},tCas,curSp,curPt);'
        '_syncRtTtsPill(window.__owuiVoiceLlmSnap,cp);'
    )
    content = _replace_once(content, old_t3_render_tail, new_t3_render_tail, "t3 _renderRtOpts re-applies native pill visibility")

    old_t3_nat_out_cb = (
        '_rtNativeOutCb&&S("change",_rtNativeOutCb,()=>{window.__owuiSetNativeAudioOutEnabled?.(_rtNativeOutCb.checked);_rtPrevLlmSig="";_rtPrevCfgSig="";const br=C();if(br?.connected){const mid=String(br.activeLlmId||br.selectedLlmId||"").trim();br.setAudioOutputMode?.(window.__owuiGetRealtimeAudioOutputMode?.(mid)||"tts_pipeline")}});'
    )
    new_t3_nat_out_cb = (
        '_rtNativeOutCb&&S("change",_rtNativeOutCb,()=>{window.__owuiSetNativeAudioOutEnabled?.(_rtNativeOutCb.checked);_rtPrevLlmSig="";_rtPrevCfgSig="";'
        '_applyRtLlmDom(window.__owuiVoiceLlmSnap);_renderRtOpts(window.__owuiAudioCapsCache,!1);'
        'const br=C();if(br?.connected){const mid=String(br.activeLlmId||br.selectedLlmId||"").trim(),mode=window.__owuiGetRealtimeAudioOutputMode?.(mid)||"tts_pipeline";'
        'br.setAudioOutputMode?.(mode);'
        'if(mode==="raw_audio"){const p0=window.__owuiGetRealtimeNativeAudioPayload?.(mid,window.__owuiVoiceLlmSnap);p0&&br.setNativeAudioConfig?.({native_voice:p0.native_voice,language:p0.native_language})}'
        'else{const au0=_rtSt()?.audio||{},t0=au0.tts||{};br.setTtsConfig?.({tts_preset:window.__owuiNormTtsId(t0.gatewayPreset)||"auto",tts_engine:window.__owuiNormTtsEng(t0.gatewayEngine)||"auto",tts_voice:window.__owuiNormTtsId(t0.gatewayVoice)||"auto",tts_speed:window.__owuiNormTtsNum(t0.gatewaySpeed,0.25,4)??"auto",tts_pitch:window.__owuiNormTtsNum(t0.gatewayPitch,0.5,2)??"auto",language:_rtN(t0.language)||"auto",enforce:Boolean(_rtN(t0.language)&&t0.enforceLanguage)})}}});'
    )
    content = _replace_once(content, old_t3_nat_out_cb, new_t3_nat_out_cb, "t3 _rtNativeOutCb resyncs pill & pushes live mode/config")

    old_t3_sync_btn = (
        '_syncBtn&&S("click",_syncBtn,()=>{const br=C(),liveOn=Boolean(br?.connected||br?.connecting||br?.reconnecting);if(liveOn&&window.__owuiGetVoiceControlsLockEnabled?.())return;_syncRtLangs()});'
    )
    new_t3_sync_btn = (
        '_syncBtn&&S("click",_syncBtn,()=>{const br=C(),liveOn=Boolean(br?.connected||br?.connecting||br?.reconnecting);if(liveOn&&window.__owuiGetVoiceControlsLockEnabled?.())return;'
        'const mid=String(br?.selectedLlmId||br?.activeLlmId||window.__owuiGetActiveEligibleId?.(window.__owuiVoiceLlmSnap)||"").trim();'
        'if(mid&&window.__owuiModelSupportsRawAudioOutput?.(mid)&&window.__owuiIsNativeAudioOutEnabled?.()){'
        'if(window.__owuiSyncSttToNativeLang?.(_rtSt()?.audio?.stt?.language,mid,window.__owuiVoiceLlmSnap,window.__owuiAudioCapsCache,m=>Nt.error(m))){_syncRtTtsPill(window.__owuiVoiceLlmSnap,window.__owuiAudioCapsCache);if(br?.connected){const p0=window.__owuiGetRealtimeNativeAudioPayload?.(mid,window.__owuiVoiceLlmSnap);p0&&br.setNativeAudioConfig?.({native_voice:p0.native_voice,language:p0.native_language})}}return}'
        '_syncRtLangs()});'
    )
    content = _replace_once(content, old_t3_sync_btn, new_t3_sync_btn, "t3 Sync button supports Native Audio Out language")

    # 7. C2 bridge class: add setNativeAudioConfig & make WS auth frame native-audio-aware
    old_c2_setters = 'setAudioOutputMode(m0){if(this.connected)this.send({type:"bridge.audio_output_mode",mode:m0==="raw_audio"?"raw_audio":"tts_pipeline"})}'
    new_c2_setters = (
        'setAudioOutputMode(m0){if(this.connected)this.send({type:"bridge.audio_output_mode",mode:m0==="raw_audio"?"raw_audio":"tts_pipeline"})}'
        'setNativeAudioConfig(cfg){if(this.connected&&cfg&&typeof cfg==="object")this.send({type:"bridge.native_audio_config",...cfg})}'
    )
    content = _replace_once(content, old_c2_setters, new_c2_setters, "C2 setNativeAudioConfig")

    old_c2_auth = (
        'tts_language:d.ttsLanguage||"auto",tts_enforce:Boolean(d.ttsEnforce),stt_model:d.sttModel||"",'
        '...(d.ttsPreset?{tts_preset:d.ttsPreset}:{}),...(d.ttsEngine?{tts_engine:d.ttsEngine}:{}),'
        '...(d.ttsVoice||(d.ttsPreset||d.ttsEngine)?{tts_voice:d.ttsVoice||"auto"}:{}),'
        '...(d.ttsSpeed!==void 0&&d.ttsSpeed!==null?{tts_speed:d.ttsSpeed}:{}),'
        '...(d.ttsPitch!==void 0&&d.ttsPitch!==null?{tts_pitch:d.ttsPitch}:{}),'
        '...(String(this._preparedVoiceSessionId||this.callId||"").trim()?{session_id:String(this._preparedVoiceSessionId||this.callId||"").trim()}:{}),'
        '...(window.__owuiGetVoiceClientId?.()?{client_id:window.__owuiGetVoiceClientId()}:{}),'
        'audio_input_mode:window.__owuiGetRealtimeAudioInputMode?.(window.__owuiGetActiveEligibleId?.(window.__owuiVoiceLlmSnap)||d.modelId)||"transcript_only",'
        'audio_output_mode:window.__owuiGetRealtimeAudioOutputMode?.(window.__owuiGetActiveEligibleId?.(window.__owuiVoiceLlmSnap)||d.modelId)||"tts_pipeline",'
        'tts_vram:Boolean(!(window.__owuiModelSupportsRawAudioOutput?.(window.__owuiGetActiveEligibleId?.(window.__owuiVoiceLlmSnap)||d.modelId,window.__owuiVoiceLlmSnap)&&window.__owuiIsNativeAudioOutEnabled?.())&&window.__owuiGetVoiceTtsVramEnabled?.()),'
        'stt_vram:Boolean(window.__owuiGetVoiceSttVramEnabled?.()),capabilities:["ask_user"],ask_user:!0'
    )
    new_c2_auth = (
        'stt_model:d.sttModel||"",'
        'audio_input_mode:window.__owuiGetRealtimeAudioInputMode?.(window.__owuiGetActiveEligibleId?.(window.__owuiVoiceLlmSnap)||d.modelId)||"transcript_only",'
        'audio_output_mode:window.__owuiGetRealtimeAudioOutputMode?.(window.__owuiGetActiveEligibleId?.(window.__owuiVoiceLlmSnap)||d.modelId)||"tts_pipeline",'
        '...(()=>{const _curM=window.__owuiGetActiveEligibleId?.(window.__owuiVoiceLlmSnap)||d.modelId;'
        'const _outM=window.__owuiGetRealtimeAudioOutputMode?.(_curM)||"tts_pipeline";'
        'const _natP=_outM==="raw_audio"?(window.__owuiGetRealtimeNativeAudioPayload?.(_curM,window.__owuiVoiceLlmSnap)||{native_voice:"auto",native_language:"auto"}):null;'
        'return _natP'
        '?{native_voice:_natP.native_voice||"auto",native_language:_natP.native_language||"auto",tts_language:_natP.native_language||"auto",tts_enforce:!1,tts_vram:!1}'
        ':{tts_language:d.ttsLanguage||"auto",tts_enforce:Boolean(d.ttsEnforce),...(d.ttsPreset?{tts_preset:d.ttsPreset}:{}),...(d.ttsEngine?{tts_engine:d.ttsEngine}:{}),...(d.ttsVoice||(d.ttsPreset||d.ttsEngine)?{tts_voice:d.ttsVoice||"auto"}:{}),...(d.ttsSpeed!==void 0&&d.ttsSpeed!==null?{tts_speed:d.ttsSpeed}:{}),...(d.ttsPitch!==void 0&&d.ttsPitch!==null?{tts_pitch:d.ttsPitch}:{}),tts_vram:Boolean(window.__owuiGetVoiceTtsVramEnabled?.())}})(),'
        'stt_vram:Boolean(window.__owuiGetVoiceSttVramEnabled?.()),'
        '...(String(this._preparedVoiceSessionId||this.callId||"").trim()?{session_id:String(this._preparedVoiceSessionId||this.callId||"").trim()}:{}),'
        '...(window.__owuiGetVoiceClientId?.()?{client_id:window.__owuiGetVoiceClientId()}:{}),'
        'capabilities:["ask_user"],ask_user:!0'
    )
    content = _replace_once(content, old_c2_auth, new_c2_auth, "C2 auth frame native-audio vs external-tts isolation")

    # 8. Standard Voice model pinning: mirror active Standard Voice LLM on window, clear on Stop/release/unmount,
    # pass modelId directly from CallOverlay (G4) zt() -> co() -> cs() -> Cd() -> Bm([_.id]), and skip folder tab hijack.
    content = _replace_once(
        content,
        'if(s===window.__owuiActiveStdVoiceSid)window.__owuiActiveStdVoiceSid="";',
        'if(s===window.__owuiActiveStdVoiceSid){window.__owuiActiveStdVoiceSid="";window.__owuiActiveStdVoiceModel=""}else if(String(mode||"").trim().toLowerCase()==="standard"&&(!sid||!window.__owuiActiveStdVoiceSid)){window.__owuiActiveStdVoiceModel=""}',
        "__owuiReleaseVoiceSession clears __owuiActiveStdVoiceModel",
    )

    content = _replace_once(
        content,
        'window.__owuiReleaseVoiceSession?.(window.__owuiGetActiveStdVoiceSessionId?.(),"standard");r(_llmStatusText,"");return}',
        'window.__owuiSetActiveStdVoiceModelId?.("");window.__owuiReleaseVoiceSession?.(window.__owuiGetActiveStdVoiceSessionId?.(),"standard");r(_llmStatusText,"");return}',
        "G4 Stop clears __owuiActiveStdVoiceModelId",
    )

    content = _replace_once(
        content,
        'let _stdSid="";if(!isLeg&&selTgt){_stdSid=`std-${Date.now().toString(36)}_${Math.random().toString(36).slice(2,8)}`;window.__owuiSetActiveStdVoiceSessionId?.(_stdSid);',
        'let _stdSid="";if(!isLeg&&selTgt){_stdSid=`std-${Date.now().toString(36)}_${Math.random().toString(36).slice(2,8)}`;window.__owuiSetActiveStdVoiceSessionId?.(_stdSid);window.__owuiSetActiveStdVoiceModelId?.(selTgt);',
        "G4 _toggleStdVoice tracks selTgt",
    )

    content = _replace_once(
        content,
        'catch(lErr){if(lErr?.status!==409)window.__owuiReleaseVoiceSession?.(_stdSid,"standard");else if(window.__owuiGetActiveStdVoiceSessionId?.()===_stdSid)window.__owuiSetActiveStdVoiceSessionId?.("");if(myEp!==_llmEpBox.v||!d()||e(xe)){await _abortStartCleanup();return}r(_llmLoading,!1);const msg=String(lErr?.message||lErr||"Model failed to load");r(_llmErr,msg);r(_llmStatusText,msg);await _abortStartCleanup();Nt.error(msg);return}}if(actId){r(_llmSel,actId);window.dispatchEvent(new CustomEvent("owui:voice-select-llm",{detail:{modelId:actId}}))}',
        'catch(lErr){window.__owuiSetActiveStdVoiceModelId?.("");if(lErr?.status!==409)window.__owuiReleaseVoiceSession?.(_stdSid,"standard");else if(window.__owuiGetActiveStdVoiceSessionId?.()===_stdSid)window.__owuiSetActiveStdVoiceSessionId?.("");if(myEp!==_llmEpBox.v||!d()||e(xe)){await _abortStartCleanup();return}r(_llmLoading,!1);const msg=String(lErr?.message||lErr||"Model failed to load");r(_llmErr,msg);r(_llmStatusText,msg);await _abortStartCleanup();Nt.error(msg);return}}if(actId){r(_llmSel,actId);window.__owuiSetActiveStdVoiceModelId?.(actId);window.dispatchEvent(new CustomEvent("owui:voice-select-llm",{detail:{modelId:actId}}))}',
        "G4 _toggleStdVoice pins actId & clears on lErr",
    )

    content = _replace_once(
        content,
        'if(!q){r(_voiceRunning,!1);window.__owuiApplyVoiceLockDom?.(!1);window.__owuiReleaseVoiceSession?.(_stdSid,"standard");await _abortStartCleanup()}}catch(err){if(err?.status!==409)window.__owuiReleaseVoiceSession?.(window.__owuiGetActiveStdVoiceSessionId?.(),"standard");else window.__owuiSetActiveStdVoiceSessionId?.("");',
        'if(!q){window.__owuiSetActiveStdVoiceModelId?.("");r(_voiceRunning,!1);window.__owuiApplyVoiceLockDom?.(!1);window.__owuiReleaseVoiceSession?.(_stdSid,"standard");await _abortStartCleanup()}}catch(err){window.__owuiSetActiveStdVoiceModelId?.("");if(err?.status!==409)window.__owuiReleaseVoiceSession?.(window.__owuiGetActiveStdVoiceSessionId?.(),"standard");else window.__owuiSetActiveStdVoiceSessionId?.("");',
        "G4 _toggleStdVoice cleanup clears __owuiActiveStdVoiceModelId",
    )

    content = _replace_once(
        content,
        '_sttMod=_effSttModel(),_actLlm=e(_activeLlm)||e(_llmSel)||W(),_scMode=',
        '_sttMod=_effSttModel(),_actLlm=e(_activeLlm)||e(_llmSel)||window.__owuiGetActiveStdVoiceModelId?.()||W(),_scMode=',
        "G4 zt _actLlm includes __owuiGetActiveStdVoiceModelId fallback",
    )

    content = _replace_once(
        content,
        'const pt=await U()("\\u{1F399}\\uFE0F Voice message",{_raw:!0});',
        'if(_actLlm){window.__owuiSetActiveStdVoiceModelId?.(_actLlm);window.__owuiEmitVoiceSelectLlm?.(_actLlm)}const pt=await U()("\\u{1F399}\\uFE0F Voice message",{_raw:!0,...(_actLlm?{modelId:_actLlm}:{})});',
        "G4 zt native raw audio submit forwards modelId",
    )

    content = _replace_once(
        content,
        'const pt=await U()(window.__owuiFormatCoachPrompt?window.__owuiFormatCoachPrompt(Qe):Qe.text,{_raw:!0});',
        'if(_actLlm){window.__owuiSetActiveStdVoiceModelId?.(_actLlm);window.__owuiEmitVoiceSelectLlm?.(_actLlm)}const pt=await U()(window.__owuiFormatCoachPrompt?window.__owuiFormatCoachPrompt(Qe):Qe.text,{_raw:!0,...(_actLlm?{modelId:_actLlm}:{})});',
        "G4 zt transcribed submit forwards modelId",
    )

    content = _replace_once(
        content,
        'window.__owuiReleaseVoiceSession?.(window.__owuiGetActiveStdVoiceSessionId?.(),"standard",!0);window.__owuiApplyVoiceLockDom?.(!1);window.__cleanupSpeechCoachUI?.();',
        'window.__owuiSetActiveStdVoiceModelId?.("");window.__owuiReleaseVoiceSession?.(window.__owuiGetActiveStdVoiceSessionId?.(),"standard",!0);window.__owuiApplyVoiceLockDom?.(!1);window.__cleanupSpeechCoachUI?.();',
        "G4 unmount clears __owuiActiveStdVoiceModelId",
    )

    content = _replace_once(
        content,
        'const actId=window.__owuiGetActiveEligibleId(st0);r(_activeLlm,actId);r(_llmReady,Boolean(actId));const elList=Array.isArray(st0?.eligible_models)?st0.eligible_models:[];if(actId){r(_llmSel,actId);window.dispatchEvent(new CustomEvent("owui:voice-select-llm",{detail:{modelId:actId}}));r(_llmStatusText,"")}else{const curChat=String(W()||"").trim();const mChat=curChat&&elList.find(m0=>String(m0.id||"").toLowerCase()===curChat.toLowerCase());r(_llmSel,mChat?mChat.id:"");r(_llmStatusText,st0?.progress?.message||"Select a model and click Start")}',
        'const _um0=typeof a==="function"?window.__owuiSyncUserModelsCache?.(a()):window.__owuiUserChatModels;const stFilt=window.__owuiFilterVoiceSnapForUser?.(st0,_um0)||st0;const actId=window.__owuiGetActiveEligibleId(stFilt);r(_activeLlm,actId);r(_llmReady,Boolean(actId));const _hasAnyElig=Boolean(Array.isArray(stFilt?.eligible_models)&&stFilt.eligible_models.length);const chatSel=window.__owuiFindEligibleVoiceModel?.(stFilt,W(),_um0)||"";if(chatSel){r(_llmSel,chatSel);const _sameAct=Boolean(actId&&chatSel.toLowerCase()===actId.toLowerCase());r(_llmStatusText,_sameAct?"":(actId?`Selected ${chatSel} — click Start to switch & start`:(stFilt?.progress?.message||"Click Start to load selected model")))}else if(actId){r(_llmSel,actId);window.__owuiEmitVoiceSelectLlm?.(actId);r(_llmStatusText,"")}else{r(_llmSel,"");r(_llmStatusText,!_hasAnyElig?"No voice-eligible models are available to your account.":(stFilt?.progress?.message||"Select a model and click Start"))}',
        "G4 _initStdVoice prefers linked Chat selector then falls back to active model",
    )

    content = _replace_once(
        content,
        'const isLeg=Boolean(window.__owuiIsLegacyLlmSnap?.(st0));let actId=isLeg?"":window.__owuiGetActiveEligibleId(st0);r(_llmChecking,!1);r(_activeLlm,actId);',
        'const _um1=typeof a==="function"?window.__owuiSyncUserModelsCache?.(a()):window.__owuiUserChatModels;const stFilt=window.__owuiFilterVoiceSnapForUser?.(st0,_um1)||st0;const isLeg=Boolean(window.__owuiIsLegacyLlmSnap?.(st0));let actId=isLeg?"":window.__owuiGetActiveEligibleId(stFilt);r(_llmChecking,!1);r(_activeLlm,actId);',
        "G4 _toggleStdVoice filters active model by user access",
    )

    content = _replace_once(
        content,
        '_llmSelEl&&S("change",_llmSelEl,()=>{if(e(_voiceRunning)||e(_llmLoading)||e(_llmChecking))return;const next=String(_llmSelEl.value||"").trim();r(_llmSel,next);r(_llmErr,"");_syncG4Ui(window.__owuiVoiceLlmSnap)});',
        '_llmSelEl&&S("change",_llmSelEl,()=>{if(e(_voiceRunning)||e(_llmLoading)||e(_llmChecking))return;const next=String(_llmSelEl.value||"").trim();r(_llmSel,next);r(_llmErr,"");const _curAct=String(e(_activeLlm)||"").trim();r(_llmStatusText,next?((!_curAct||next.toLowerCase()===_curAct.toLowerCase())?"":`Selected ${next} — click Start to switch & start`):"Select a model and click Start");_syncG4Ui(window.__owuiVoiceLlmSnap);next&&window.__owuiEmitVoiceSelectLlm?.(next)});',
        "G4 _llmSelEl change immediately syncs Chat model selector",
    )

    content = _replace_once(
        content,
        'J(()=>(a(),h(W())),()=>{r(k,(a()??[]).find(vt=>vt.id===W())?.info?.meta?.voice_avatar)}),',
        'J(()=>(a(),h(W())),()=>{r(k,(a()??[]).find(vt=>vt.id===W())?.info?.meta?.voice_avatar);if(!e(_voiceRunning)&&!e(_llmLoading)&&!e(_llmChecking)){const _cElig=window.__owuiFindEligibleVoiceModel?.(window.__owuiVoiceLlmSnap,W())||"";if(_cElig&&_cElig!==e(_llmSel)){r(_llmSel,_cElig);r(_llmErr,"");const _curAct=String(e(_activeLlm)||"").trim();r(_llmStatusText,(!_curAct||_cElig.toLowerCase()===_curAct.toLowerCase())?"":`Selected ${_cElig} — click Start to switch & start`)}}}),',
        "G4 watches Chat W() modelId changes while idle",
    )

    content = _replace_once(
        content,
        'const actId=window.__owuiGetActiveEligibleId(st0);br.activeLlmId=actId;const elList=Array.isArray(st0?.eligible_models)?st0.eligible_models:[];if(actId){br.selectedLlmId=actId;window.dispatchEvent(new CustomEvent("owui:voice-select-llm",{detail:{modelId:actId}}))}else{const curChat=String(F()||"").trim();const mChat=curChat&&elList.find(m0=>String(m0.id||"").toLowerCase()===curChat.toLowerCase());br.selectedLlmId=mChat?mChat.id:""}',
        'const stFilt=window.__owuiFilterVoiceSnapForUser?.(st0)||st0;const actId=window.__owuiGetActiveEligibleId(stFilt);br.activeLlmId=actId;const chatSel=window.__owuiFindEligibleVoiceModel?.(stFilt,F())||"";if(chatSel){br.selectedLlmId=chatSel}else if(actId){br.selectedLlmId=actId;window.__owuiEmitVoiceSelectLlm?.(actId)}else{br.selectedLlmId=""}',
        "a3 _initRt prefers linked Chat selector then falls back to active model",
    )

    content = _replace_once(
        content,
        'const isLeg=Boolean(window.__owuiIsLegacyLlmSnap?.(st0));let actId=isLeg?"":window.__owuiGetActiveEligibleId(st0);br.llmChecking=!1;br.activeLlmId=actId;',
        'const stFilt=window.__owuiFilterVoiceSnapForUser?.(st0)||st0;const isLeg=Boolean(window.__owuiIsLegacyLlmSnap?.(st0));let actId=isLeg?"":window.__owuiGetActiveEligibleId(stFilt);br.llmChecking=!1;br.activeLlmId=actId;',
        "a3 _startRtVoice filters active model by user access",
    )

    content = _replace_once(
        content,
        'J(()=>(e(Wt)),()=>{window.__owuiSyncChatNativeAudioOutToggle?.(e(Wt))});',
        'J(()=>(e(Wt),m()),()=>{window.__owuiSyncUserModelsCache?.(m());window.__owuiSyncChatNativeAudioOutToggle?.(e(Wt))});',
        "Chat syncs user models cache reactively for voice picker",
    )

    content = _replace_once(
        content,
        '_rtLlmSelEl&&S("change",_rtLlmSelEl,()=>{const br=C();if(!br||br.connected||br.connecting||br.reconnecting||br.llmBusy||br.llmChecking)return;br.selectedLlmId=String(_rtLlmSelEl.value||"").trim();br.llmErr="";_rtPrevLlmSig="";_applyRtLlmDom(window.__owuiVoiceLlmSnap);br.options.change()});',
        '_rtLlmSelEl&&S("change",_rtLlmSelEl,()=>{const br=C();if(!br||br.connected||br.connecting||br.reconnecting||br.llmBusy||br.llmChecking)return;const next=String(_rtLlmSelEl.value||"").trim();br.selectedLlmId=next;br.llmErr="";_rtPrevLlmSig="";_applyRtLlmDom(window.__owuiVoiceLlmSnap);br.options.change();next&&window.__owuiEmitVoiceSelectLlm?.(next)});',
        "t3 _rtLlmSelEl change immediately syncs Chat model selector",
    )

    content = _replace_once(
        content,
        '++_rtLlmEp}}),Dr(),dr();',
        '++_rtLlmEp}}),J(()=>(h(F())),()=>{const br=E();if(!br||br.connected||br.connecting||br.reconnecting||br.llmBusy||br.llmChecking)return;const _cElig=window.__owuiFindEligibleVoiceModel?.(window.__owuiVoiceLlmSnap,F())||"";if(_cElig&&_cElig!==br.selectedLlmId){br.selectedLlmId=_cElig;br.llmErr="";br.options.change()}}),Dr(),dr();',
        "a3 watches Chat F() modelId changes while idle",
    )

    content = _replace_once(
        content,
        'throw new Error("Could not save voice metadata")};Ys(()=>(r(_t,new C2(',
        'throw new Error("Could not save voice metadata")};const _syncVoiceChatModel=want0=>{const want=String(want0||"").trim();if(!want)return"";const all=m()??[],wl=want.toLowerCase();const mt=all.find(x=>x.id===want)||all.find(x=>String(x.id||"").toLowerCase()===wl)||all.find(x=>String(x.name||"").toLowerCase()===wl)||all.find(x=>{const xl=String(x.id||"").toLowerCase();return xl.endsWith("."+wl)||xl.endsWith("/"+wl)});const tgt=mt?mt.id:want;if(e(Ur)!==void 0)r(Ur,void 0);const curW=e(Wt),changed=!Array.isArray(curW)||curW.length!==1||curW[0]!==tgt;if(changed)r(Wt,[tgt]);const curB=e(Br);if(!Array.isArray(curB)||curB.length!==1||curB[0]!==tgt)r(Br,[tgt]);if(changed){try{typeof ca==="function"&&ca()}catch{}try{typeof ni==="function"&&typeof a==="function"&&a()&&e(pa)?.id===a()&&Promise.resolve(ni([tgt])).catch(()=>{})}catch{}}return tgt};Ys(()=>(r(_t,new C2(',
        "Chat _syncVoiceChatModel instance-local helper",
    )

    content = _replace_once(
        content,
        'error:_=>Nt.error(_)})),(()=>{const _onVoiceSel=ev=>{const want=String(ev?.detail?.modelId||"").trim();if(!want)return;const all=m()??[];const mt=all.find(x=>x.id===want)||all.find(x=>String(x.id||"").toLowerCase()===want.toLowerCase())||all.find(x=>String(x.name||"").toLowerCase()===want.toLowerCase());const tgt=mt?mt.id:want;if(e(Ur)!==void 0)r(Ur,void 0);const curW=e(Wt);if(!Array.isArray(curW)||curW.length!==1||curW[0]!==tgt)r(Wt,[tgt]);const curB=e(Br);if(!Array.isArray(curB)||curB.length!==1||curB[0]!==tgt)r(Br,[tgt])};window.addEventListener("owui:voice-select-llm",_onVoiceSel);',
        'error:_=>Nt.error(_)})),(()=>{const _onVoiceSel=ev=>{if(!re?.())_syncVoiceChatModel(ev?.detail?.modelId)};window.addEventListener("owui:voice-select-llm",_onVoiceSel);const _bootStdM=L()&&e(tt)==="current"&&!e(_t)?.connected&&!re?.()?(window.__owuiGetActiveStdVoiceModelId?.()||""):"";_bootStdM&&_syncVoiceChatModel(_bootStdM);',
        "Chat _onVoiceSel shared _syncVoiceChatModel & mount sync",
    )

    content = _replace_once(
        content,
        'cs=async(_,H,Ce=null)=>{if(e(Wt).includes(""))throw new Error(b().t("Model not selected"));if(w()&&!a()&&!Ce)return e(Os)?.openFeatureTab("chat",!1,_,H)?(r(Ur,void 0),{status:"submitted"}):(Tr(_),ne(H),qt()?.setText(Tr()),{status:"deferred"});',
        'cs=async(_,H,Ce=null,_voiceM=null)=>{if(e(Wt).includes("")&&!_voiceM)throw new Error(b().t("Model not selected"));if(w()&&!a()&&!Ce&&!_voiceM)return e(Os)?.openFeatureTab("chat",!1,_,H)?(r(Ur,void 0),{status:"submitted"}):(Tr(_),ne(H),qt()?.setText(Tr()),{status:"deferred"});',
        "Chat cs accepts _voiceM and bypasses folder tab hijack",
    )

    content = _replace_once(
        content,
        'return va===null?(!ea&&e(we)===Pt&&await Pa(mt),{status:"rejected"}):await Cd(e(we),mt,{modelId:Ce?.modelId??null})}',
        'return va===null?(!ea&&e(we)===Pt&&await Pa(mt),{status:"rejected"}):await Cd(e(we),mt,{modelId:Ce?.modelId??_voiceM??null})}',
        "Chat cs passes _voiceM to Cd",
    )

    content = _replace_once(
        content,
        'co=async(_,{_raw:H=!1,bridge:Ce=null}={})=>{if(re()&&Qe())try{await Qe()()}catch(fa){return Nt.error(String(fa)),{status:"rejected"}}if(ha==="uploading")return{status:"deferred"};if(m()===null)return{status:"deferred"};if(Ao(!1),Ce&&(e(Br).length!==1||!Ce.modelId))return{status:"rejected"};const Ge=e(Wt).map(fa=>fa.startsWith("agent:")||(m()??[]).map(fr=>fr.id).includes(fa)?fa:"");if(to(e(Wt),Ge)||r(Wt,Ge),',
        'co=async(_,{_raw:H=!1,bridge:Ce=null,modelId:_optVoiceModelId=null}={})=>{if(re()&&Qe())try{await Qe()()}catch(fa){return Nt.error(String(fa)),{status:"rejected"}}if(ha==="uploading")return{status:"deferred"};if(m()===null)return{status:"deferred"};if(Ao(!1),Ce&&(e(Br).length!==1||!Ce.modelId))return{status:"rejected"};const _rawVoiceMid=!Ce?(String(_optVoiceModelId||"").trim()||((L()&&e(tt)==="current"&&!e(_t)?.connected&&window.__owuiGetActiveStdVoiceModelId?.())||"")):"";const _pinnedVoiceMid=_rawVoiceMid?_syncVoiceChatModel(_rawVoiceMid):null;const Ge=e(Wt).map(fa=>fa.startsWith("agent:")||(m()??[]).map(fr=>fr.id).includes(fa)?fa:"");if(to(e(Wt),Ge)||r(Wt,Ge),',
        "Chat co accepts modelId & syncs Standard Voice model",
    )

    content = _replace_once(
        content,
        'return ne([]),qt()?.setText(""),await cs(_,va,Ce)??{status:"rejected"}}',
        'return ne([]),qt()?.setText(""),await cs(_,va,Ce,_pinnedVoiceMid)??{status:"rejected"}}',
        "Chat co forwards _pinnedVoiceMid to cs",
    )

    content = _replace_once(
        content,
        '!Ge&&e(Ur)&&(r(Wt,[e(Ur).id]),r(Ur,void 0));const Pt=Ge?[Ge]:e(Wt);!Ge&&e(we).messages[H]&&Na(we,e(we).messages[H].models=[...Pt]);',
        '!Ge&&e(Ur)&&(r(Wt,[e(Ur).id]),r(Ur,void 0));const Pt=Ge?[Ge]:e(Wt);e(we).messages[H]&&Na(we,e(we).messages[H].models=[...Pt]);',
        "Chat Cd records Pt in user message models",
    )

    content = _replace_once(
        content,
        'Bm=()=>{let _={};return E()?.features&&(_={voice:L()&&e(tt)==="current"||!!e(_t)?.connected,',
        'Bm=(_mList=null)=>{const _effM=Array.isArray(_mList)&&_mList.length?_mList:e(Wt);let _={};return E()?.features&&(_={voice:L()&&e(tt)==="current"||!!e(_t)?.connected,',
        "Chat Bm accepts model override list",
    )

    content = _replace_once(
        content,
        '...(!L()&&!e(_t)?.connected&&window.__owuiConsumeChatAudioOutConfig?(()=>{const _nao=window.__owuiConsumeChatAudioOutConfig(e(Wt));return _nao?{native_audio_out:_nao}:{}})():{}),...(L()&&e(tt)==="current"&&!e(_t)?.connected&&window.__owuiConsumeCallAudioOutConfig?(()=>{const _vn=window.__owuiConsumeCallAudioOutConfig(e(Wt));return _vn?{native_audio_out:_vn}:{}})():{}),',
        '...(!L()&&!e(_t)?.connected&&window.__owuiConsumeChatAudioOutConfig?(()=>{const _nao=window.__owuiConsumeChatAudioOutConfig(_effM);return _nao?{native_audio_out:_nao}:{}})():{}),...(L()&&e(tt)==="current"&&!e(_t)?.connected&&window.__owuiConsumeCallAudioOutConfig?(()=>{const _vn=window.__owuiConsumeCallAudioOutConfig(_effM);return _vn?{native_audio_out:_vn}:{}})():{}),',
        "Chat Bm uses _effM for native_audio_out config",
    )

    content = _replace_once(
        content,
        'machine_cwd:Pe?void 0:Ds,features:Bm(),',
        'machine_cwd:Pe?void 0:Ds,features:Bm([_.id]),',
        "Chat Qu forwards resolved model to Bm",
    )

    return content


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", type=Path, default=DEFAULT_PATH)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    original = args.path.read_text(encoding="utf-8")
    updated = apply_stage_e_native_and_voice_patch(original)
    if not args.check and updated != original:
        args.path.write_text(updated, encoding="utf-8")
    print(f"path={args.path}")
    print(f"already_patched={original == updated and PATCH_MARKER in original}")
    print(f"sha256={hashlib.sha256(updated.encode('utf-8')).hexdigest()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
