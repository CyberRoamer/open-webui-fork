#!/usr/bin/env python3
"""Open WebUI v0.13.5 Step 9 patcher: Shared Voice LLM readiness, selection & Call Overlay CSS fixes.

Fixes:
1. CSS visibility conflict (`hidden inline-flex`) where `.inline-flex` overrides `.hidden`
   in compiled Tailwind (`0.BroNcNG9.css`) for `call-rt-model-wrap` and `call-live-state`.
2. STT/TTS control pill wrapping/truncation layout (`STT` / `Enforce` vertical squeeze)
   using constrained select widths and `shrink-0 whitespace-nowrap` labels.
3. Shared Gateway-backed conversational LLM readiness & model selector (`call-llm-model`,
   `call-llm-status`) across BOTH Standard Voice (`G4`) and Realtime Live Mode (`a3`/`t3`),
   defaulting to active resident LLM if eligible, showing live backend loading/switching
   status, and gating mic capture / WebSocket startup until ready.
"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

PATCH_MARKER = "/*OWUI_VOICE_LLM_READINESS_V7*/"
REQUIRED_MARKER = "/*OWUI_LIVE_MODE_V6*/"
DEFAULT_PATH = Path(__file__).resolve().parent.parent / "patches" / "v0.13.5" / "B1EqPYAs.js"

VOICE_LLM_HELPER_JS = (
    f"{PATCH_MARKER}(()=>{{if(typeof window===\"undefined\"||window.__owuiVoiceLlmInit)return;window.__owuiVoiceLlmInit=!0;"
    'const _hdr=j0=>({...(j0?{"Content-Type":"application/json"}:{}),Accept:"application/json",...(typeof localStorage<"u"&&localStorage?.token?{authorization:`Bearer ${localStorage.token}`}:{})});'
    'window.__owuiSetVisible=(el,show,disp="inline-flex")=>{if(!el)return;el.classList?.toggle?.("hidden",!show);if(el.style)el.style.display=show?disp:"none"};'
    "window.__owuiVoiceLlmSnap=null;const _ls=new Set;"
    "window.__owuiActiveTtsCfg=null;"
    "window.__owuiGetActiveTtsConfig=()=>window.__owuiActiveTtsCfg;"
    "window.__owuiVoiceControlsLocked=!1;"
    'window.__owuiGetVoiceControlsLockEnabled=()=>{try{return typeof localStorage>"u"||localStorage.getItem("owui_voice_lock_controls")!=="false"}catch{return !0}};'
    'window.__owuiSetVoiceControlsLockEnabled=val=>{try{typeof localStorage<"u"&&localStorage.setItem("owui_voice_lock_controls",val?"true":"false")}catch{}return window.__owuiGetVoiceControlsLockEnabled()};'
    'window.__owuiShouldLockVoiceControls=running=>Boolean(running&&window.__owuiGetVoiceControlsLockEnabled());'
    'window.__owuiIsNativeAudioInEnabled=()=>{try{return typeof localStorage>"u"||localStorage.getItem("owui_voice_native_audio_in")!=="false"}catch{return !0}};'
    'window.__owuiSetNativeAudioInEnabled=val=>{try{typeof localStorage<"u"&&localStorage.setItem("owui_voice_native_audio_in",val?"true":"false")}catch{}return window.__owuiIsNativeAudioInEnabled()};'
    'window.__owuiIsNativeAudioOutEnabled=()=>{try{return typeof localStorage>"u"||localStorage.getItem("owui_voice_native_audio_out")!=="false"}catch{return !0}};'
    'window.__owuiSetNativeAudioOutEnabled=val=>{try{typeof localStorage<"u"&&localStorage.setItem("owui_voice_native_audio_out",val?"true":"false")}catch{}return window.__owuiIsNativeAudioOutEnabled()};'
    'window.__owuiIsNativeAudioWorkflowEnabled=()=>window.__owuiIsNativeAudioInEnabled();'
    'window.__owuiSetNativeAudioWorkflowEnabled=val=>window.__owuiSetNativeAudioInEnabled(val);'
    'window.__owuiGetVoiceTtsVramEnabled=()=>{try{return typeof localStorage>"u"||localStorage.getItem("owui_voice_tts_vram")!=="false"}catch{return !0}};'
    'window.__owuiSetVoiceTtsVramEnabled=val=>{try{typeof localStorage<"u"&&localStorage.setItem("owui_voice_tts_vram",val?"true":"false")}catch{}return window.__owuiGetVoiceTtsVramEnabled()};'
    'window.__owuiGetVoiceSttVramEnabled=()=>{try{return typeof localStorage>"u"||localStorage.getItem("owui_voice_stt_vram")!=="false"}catch{return !0}};'
    'window.__owuiSetVoiceSttVramEnabled=val=>{try{typeof localStorage<"u"&&localStorage.setItem("owui_voice_stt_vram",val?"true":"false")}catch{}return window.__owuiGetVoiceSttVramEnabled()};'
    'window.__owuiGetVoiceClientId=()=>{try{if(typeof sessionStorage<"u"){let id=sessionStorage.getItem("owui_voice_client_id");if(!id){id=`cid-${Date.now().toString(36)}_${Math.random().toString(36).slice(2,8)}`;sessionStorage.setItem("owui_voice_client_id",id)}if(typeof BroadcastChannel<"u"&&!window.__owuiCidBcInit){window.__owuiCidBcInit=!0;try{const tid=window.__owuiTabTid||(window.__owuiTabTid=`tid-${Date.now().toString(36)}_${Math.random().toString(36).slice(2,8)}`),born=window.__owuiTabBorn||(window.__owuiTabBorn=Date.now()),bc=new BroadcastChannel("owui_voice_cid");window.__owuiCidBc=bc;bc.onmessage=ev=>{const d=ev?.data;if(!d||d.tid===tid)return;const cur=sessionStorage.getItem("owui_voice_client_id")||"";if(!cur||d.cid!==cur)return;const liveActive=Boolean(window.__owuiActiveStdVoiceSid||window.__owuiRealtimeActiveFlag);if(d.type==="probe"){if(liveActive||born<Number(d.born||0))bc.postMessage({type:"ack",cid:cur,tid,born,active:liveActive});else if(Number(d.born||0)<born){const nxt=`cid-${Date.now().toString(36)}_${Math.random().toString(36).slice(2,8)}`;sessionStorage.setItem("owui_voice_client_id",nxt);window.__owuiVoiceClientId=nxt}}else if(d.type==="ack"&&!liveActive&&(d.active||Number(d.born||born)<=born)){const nxt=`cid-${Date.now().toString(36)}_${Math.random().toString(36).slice(2,8)}`;sessionStorage.setItem("owui_voice_client_id",nxt);window.__owuiVoiceClientId=nxt}};bc.postMessage({type:"probe",cid:id,tid,born})}catch{}}return id}}catch{}if(!window.__owuiVoiceClientId)window.__owuiVoiceClientId=`cid-${Date.now().toString(36)}_${Math.random().toString(36).slice(2,8)}`;return window.__owuiVoiceClientId};'
    'window.__owuiActiveStdVoiceSid="";'
    'window.__owuiGetActiveStdVoiceSessionId=()=>window.__owuiActiveStdVoiceSid||"";'
    'window.__owuiSetActiveStdVoiceSessionId=sid=>{window.__owuiActiveStdVoiceSid=String(sid||"").trim();return window.__owuiActiveStdVoiceSid};'
    'window.__owuiReleaseVoiceSession=async(sid,mode="standard",keepalive=!1)=>{'
    'const s=String(sid||window.__owuiActiveStdVoiceSid||"").trim(),cid=String(window.__owuiGetVoiceClientId?.()||"").trim();'
    'if(!s)return null;'
    'if(s===window.__owuiActiveStdVoiceSid)window.__owuiActiveStdVoiceSid="";'
    'try{const r=await fetch("/api/v1/audio/voice/prepare",{method:"POST",headers:_hdr(!0),keepalive:Boolean(keepalive),'
    'body:JSON.stringify({mode:String(mode||"standard"),action:"release",session_id:s,...(cid?{client_id:cid}:{})})});'
    'return await r.json().catch(()=>null)}catch{return null}};'
    'window.__owuiGetRealtimeAudioInputMode=modelId=>(modelId&&window.__owuiModelSupportsRawAudio?.(modelId)&&window.__owuiIsNativeAudioInEnabled?.())?"raw_audio":"transcript_only";'
    "window.__owuiOnVoiceLlmSnap=fn=>{_ls.add(fn);if(window.__owuiVoiceLlmSnap)try{fn(window.__owuiVoiceLlmSnap)}catch{};return()=>_ls.delete(fn)};"
    "const _pub=sn=>{const prev=window.__owuiVoiceLlmSnap;if(sn&&!Array.isArray(sn.eligible_models)&&Array.isArray(prev?.eligible_models))sn={...sn,eligible_models:prev.eligible_models};window.__owuiVoiceLlmSnap=sn;for(const fn of _ls)try{fn(sn)}catch{}return sn};"
    'window.__owuiGetActiveEligibleId=sn=>{const act=String(sn?.active_model||"").trim();if(!act)return"";const ls=Array.isArray(sn?.eligible_models)?sn.eligible_models:[];if(ls.length){const hit=ls.find(m=>String(m?.id||"").trim().toLowerCase()===act.toLowerCase());return hit?String(hit.id||act).trim():""}return sn?.ready?act:""};'
    'window.__owuiIsCoachSupported=cp=>{const c=cp||window.__owuiAudioCapsCache;if(!c||typeof c!=="object")return !1;return Boolean(c.features?c.features.speech_coach:c.gateway_supported)};'
    'window.__owuiSyncCoachVisibility=cp=>{const ok=window.__owuiIsCoachSupported(cp),sc=document.getElementById("speech-coach-live-container");if(sc)window.__owuiSetVisible(sc,ok,"inline-flex");return ok};'
    'window.__owuiSyncVoiceFeatureDom=(dom,cp,isRt)=>{'
    'const c=cp&&typeof cp==="object"?cp:null;'
    'const f=c&&typeof c.features==="object"?c.features:null;'
    'const hasStt=Boolean(c&&(f?(isRt?(f.realtime_stt_selection??f.stt_selection):f.stt_selection):(c.gateway_supported||(Array.isArray(c.stt_presets)&&c.stt_presets.length))));'
    'const hasTts=Boolean(c&&(f?(isRt?(f.realtime_tts_selection??f.tts_selection):f.tts_selection):(c.gateway_supported||(Array.isArray(c.tts_presets)&&c.tts_presets.length)||(Array.isArray(c.tts_engines)&&c.tts_engines.length))));'
    'window.__owuiSetVisible(dom?.sttPill,hasStt,"inline-flex");'
    'window.__owuiSetVisible(dom?.ttsPill,hasTts,"inline-flex");'
    'window.__owuiSetVisible(dom?.syncBtn,hasStt&&hasTts,"inline-flex");'
    'const hasCoach=window.__owuiSyncCoachVisibility(c);'
    'if(dom?.lockWrap)window.__owuiSetVisible(dom.lockWrap,Boolean(hasStt||hasTts||hasCoach),"inline-flex");'
    'return{stt:hasStt,tts:hasTts,coach:hasCoach}};'
    'window.__owuiApplyVoiceLockDom=(locked,els)=>{const lk=Boolean(locked);window.__owuiVoiceControlsLocked=lk;'
    'if(typeof window.__initSpeechCoachUI==="function"&&!window.__initSpeechCoachUI.__owuiWrapped){'
    'const _origScI=window.__initSpeechCoachUI;'
    'const _wrScI=function(){const rs=_origScI.apply(this,arguments);window.__owuiSyncCoachVisibility?.();window.__owuiApplyVoiceLockDom?.(Boolean(window.__owuiVoiceControlsLocked));return rs};'
    '_wrScI.__owuiWrapped=!0;window.__initSpeechCoachUI=_wrScI}'
    'if(typeof window.__renderSpeechCoachLivePill==="function"&&!window.__renderSpeechCoachLivePill.__owuiWrapped){'
    'const _origSc=window.__renderSpeechCoachLivePill;'
    'const _wrSc=function(){const rs=_origSc.apply(this,arguments);window.__owuiSyncCoachVisibility?.();window.__owuiApplyVoiceLockDom?.(Boolean(window.__owuiVoiceControlsLocked));return rs};'
    '_wrSc.__owuiWrapped=!0;window.__renderSpeechCoachLivePill=_wrSc}'
    'window.__owuiSyncCoachVisibility?.();'
    'const sc=document.getElementById("speech-coach-live-container");'
    'if(sc){for(const el of sc.querySelectorAll("button, select, input")){el.disabled=lk;el.classList.toggle("opacity-50",lk);el.classList.toggle("cursor-not-allowed",lk);el.classList.toggle("pointer-events-none",lk)}}'
    'if(!els)return;'
    'if(els.sttModel)els.sttModel.disabled=lk;'
    'if(els.sttSel)els.sttSel.disabled=lk;'
    'if(els.sttCb){els.sttCb.disabled=lk||!els.sttLv}'
    'if(els.sttCbW){const cd=lk||!els.sttLv;els.sttCbW.classList.toggle("opacity-40",cd);els.sttCbW.classList.toggle("cursor-not-allowed",cd)}'
    'if(els.ttsEngineSel)els.ttsEngineSel.disabled=lk;'
    'if(els.ttsSel)els.ttsSel.disabled=lk;'
    'if(els.ttsVoiceSel)els.ttsVoiceSel.disabled=lk;'
    'if(els.ttsSpeed)els.ttsSpeed.disabled=lk;'
    'if(els.ttsPitch)els.ttsPitch.disabled=lk;'
    'if(els.ttsTuneReset)els.ttsTuneReset.disabled=lk;'
    'if(els.ttsCb){els.ttsCb.disabled=lk||!els.ttsTl}'
    'if(els.ttsCbW){const cd=lk||!els.ttsTl;els.ttsCbW.classList.toggle("opacity-40",cd);els.ttsCbW.classList.toggle("cursor-not-allowed",cd)}'
    'if(els.syncBtn){els.syncBtn.disabled=lk;els.syncBtn.classList.toggle("opacity-50",lk)}'
    'if(els.sttPill)els.sttPill.classList.toggle("opacity-60",lk);'
    'if(els.ttsPill)els.ttsPill.classList.toggle("opacity-60",lk);'
    'if(els.rtSel)els.rtSel.disabled=Boolean(els.rtLive??(lk||els.rtBusy));'
    'if(els.lockCb)els.lockCb.disabled=!1;'
    'if(els.nativeInCb)els.nativeInCb.disabled=!1;'
    'if(els.nativeOutCb)els.nativeOutCb.disabled=!1;'
    'if(els.nativeCb)els.nativeCb.disabled=!1};'
    'const _nLang=v=>{const s=String(v||"").trim().toLowerCase();return(!s||s==="auto")?"":s};'
    'window.__owuiNormTtsId=v=>{const s=String(v||"").trim(),lo=s.toLowerCase();return(!s||lo==="auto"||lo==="default")?"":s};'
    'window.__owuiNormTtsEng=v=>window.__owuiNormTtsId(v).toLowerCase();'
    'window.__owuiNormTtsNum=(v,lo,hi)=>{if(v==null||v===""||v==="auto"||v==="default"||typeof v==="boolean")return null;const n=Number(v);return Number.isFinite(n)&&n>=lo&&n<=hi?Math.round(n*100)/100:null};'
    'const _langLblMap=(cp,fb)=>{const mp=new Map;'
    'if(Array.isArray(fb))for(const it of fb){const k=_nLang(Array.isArray(it)?it[0]:it?.code);if(k&&!mp.has(k))mp.set(k,String(Array.isArray(it)?it[1]:it?.label||k))}'
    'for(const arr of[cp?.stt_languages,cp?.tts_languages]){if(!Array.isArray(arr))continue;for(const it of arr){const k=_nLang(Array.isArray(it)?it[0]:it?.code);if(k)mp.set(k,String(Array.isArray(it)?it[1]:it?.label||k))}}'
    'return mp};'
    'window.__owuiFillFilteredSelect=(el,rows,curVal)=>{if(!el)return"";'
    'const arr=Array.isArray(rows)&&rows.length?rows:[["","Auto"]];'
    'const sig=arr.map(r=>`${String(r[0]??"")}\\0${String(r[1]??r[0]??"")}`).join("\\n");'
    'if(el.__owuiOptSig!==sig){el.replaceChildren();for(const[v0,l0]of arr){const op=document.createElement("option");op.value=String(v0??"");op.textContent=String(l0??v0??"");el.appendChild(op)}el.__owuiOptSig=sig}'
    'const want=String(curVal??"");const ok=arr.some(r=>String(r[0]??"")===want);const tgt=ok?want:String(arr[0]?.[0]??"");'
    'if(el.value!==tgt)el.value=tgt;return el.value};'
    'window.__owuiFillGroupedSelect=(el,topRows,groups,curVal)=>{if(!el)return"";'
    'const top=Array.isArray(topRows)&&topRows.length?topRows:[["","Auto"]];'
    'const grps=Array.isArray(groups)?groups.filter(g=>g&&Array.isArray(g.rows)&&g.rows.length):[];'
    'const allVals=new Set(top.map(r=>String(r[0]??"")));for(const g of grps)for(const r of g.rows)allVals.add(String(r[0]??""));'
    'const sig=top.map(r=>`${r[0]}\\0${r[1]}`).join("|")+"||"+grps.map(g=>`${g.label}:`+g.rows.map(r=>`${r[0]}\\0${r[1]}`).join(",")).join("||");'
    'if(el.__owuiOptSig!==sig){el.replaceChildren();'
    'for(const[v0,l0]of top){const op=document.createElement("option");op.value=String(v0??"");op.textContent=String(l0??v0??"");el.appendChild(op)}'
    'for(const g of grps){const grp=document.createElement("optgroup");grp.label=String(g.label||"");'
    'for(const[v0,l0]of g.rows){const op=document.createElement("option");op.value=String(v0??"");op.textContent=String(l0??v0??"");grp.appendChild(op)}'
    'el.appendChild(grp)}el.__owuiOptSig=sig}'
    'const want=String(curVal??"");const tgt=allVals.has(want)?want:String(top[0]?.[0]??"");'
    'if(el.value!==tgt)el.value=tgt;return el.value};'
    'window.__owuiFillModelSelect=(el,capsOrArr,curVal)=>{if(!el)return;'
    'const isObj=capsOrArr&&!Array.isArray(capsOrArr)&&typeof capsOrArr==="object";'
    'const presets=isObj&&Array.isArray(capsOrArr.stt_presets)?capsOrArr.stt_presets:[];'
    'const raw=isObj?(Array.isArray(capsOrArr.stt_models)?capsOrArr.stt_models:[]):(Array.isArray(capsOrArr)?capsOrArr:[]);'
    'const optList=isObj&&Array.isArray(capsOrArr.stt_model_options)?capsOrArr.stt_model_options:[];'
    'const optMap=new Map;for(const o of optList){const oid=String(o?.id||"").trim();if(oid)optMap.set(oid,o)}'
    'const target=String(curVal||"").trim(),activeId=isObj?String(capsOrArr.active_stt_preset||"").trim():"";'
    'const known=new Set;for(const it of[...presets,...raw]){const id=typeof it==="string"?it.trim():String(it?.id||"").trim();if(id)known.add(id)}'
    'const pSig=presets.map(p=>typeof p==="string"?p:String(p?.id||"")+"|"+String(p?.display_name||p?.name||"")+"|"+String(p?.language_count??(Array.isArray(p?.supported_languages)?p.supported_languages.length:""))).join(",");'
    'const rSig=raw.map(m=>{const id=typeof m==="string"?m:String(m?.id||"");const mo=optMap.get(id);return id+"|"+String(mo?.language_count??(Array.isArray(mo?.supported_languages)?mo.supported_languages.length:""))}).join(",");'
    'const extra=(target&&!known.has(target))?target:"";'
    'const sig=`${activeId}||${pSig}||${rSig}||${extra}`;'
    'if(el.__owuiOptSig!==sig){const seen=new Set;el.replaceChildren();'
    'const autoOp=document.createElement("option");autoOp.value="";autoOp.textContent=activeId?`Auto (${activeId})`:"Auto (Active STT Preset)";el.appendChild(autoOp);'
    'const addGrp=(label,items)=>{const rows=[];for(const it of items){const id=typeof it==="string"?it.trim():String(it?.id||"").trim();if(!id||seen.has(id))continue;seen.add(id);'
    'const mo=typeof it==="object"?it:optMap.get(id);'
    'const base=mo&&(mo.display_name||mo.name)?`${mo.display_name||mo.name} (${id})`:id;'
    'const lc=mo?(mo.language_count??(Array.isArray(mo.supported_languages)?mo.supported_languages.length:0)):0;'
    'const lbl=lc>0?`${base} · ${lc} ${lc===1?"lang":"langs"}`:base;rows.push([id,lbl])}if(!rows.length)return;'
    'const grp=document.createElement("optgroup");grp.label=label;for(const[val,txt]of rows){const op=document.createElement("option");op.value=val;op.textContent=txt;grp.appendChild(op)}el.appendChild(grp)};'
    'addGrp("STT Presets",presets);addGrp("Raw Models",raw);'
    'if(extra){const op=document.createElement("option");op.value=extra;op.textContent=extra;el.appendChild(op)}'
    'el.__owuiOptSig=sig}if(el.value!==target)el.value=target};'
    'window.__owuiGetSttLangOptions=(cp,sttModVal,fbArr)=>{'
    'const lMap=_langLblMap(cp,fbArr);'
    'if(!cp||typeof cp!=="object"){'
    'const rows=[["","Auto"]],seen=new Set([""]);'
    'if(Array.isArray(fbArr))for(const it of fbArr){const k=_nLang(Array.isArray(it)?it[0]:it?.code);if(k&&!seen.has(k)){seen.add(k);rows.push([k,String(Array.isArray(it)?it[1]:it?.label||k)])}}'
    'return{capsLoaded:!1,supportsAuto:!0,defaultLanguage:"",allowedSet:seen,rows}}'
    'const sel=String(sttModVal||"").trim();'
    'if(!sel){return{capsLoaded:!0,supportsAuto:!0,defaultLanguage:"",allowedSet:new Set([""]),rows:[["","Auto"]]}}'
    'const pList=Array.isArray(cp.stt_presets)?cp.stt_presets:[],mList=Array.isArray(cp.stt_model_options)?cp.stt_model_options:[];'
    'const item=pList.find(p=>p&&typeof p==="object"&&String(p.id||"").trim()===sel)||mList.find(m=>m&&typeof m==="object"&&String(m.id||"").trim()===sel)||null;'
    'let enOnly=!1,supAuto=!0,defL="",rawCodes=[];'
    'if(item){enOnly=Boolean(item.english_only);supAuto=item.supports_auto!==void 0?Boolean(item.supports_auto):!enOnly;'
    'defL=_nLang(item.default_language||(enOnly?"en":""));'
    'rawCodes=Array.isArray(item.supported_languages)?item.supported_languages.map(_nLang).filter(Boolean):[]}'
    'else{enOnly=sel.toLowerCase().endsWith(".en");supAuto=!enOnly;defL=enOnly?"en":"";rawCodes=enOnly?["en"]:[]}'
    'if(!rawCodes.length){if(enOnly)rawCodes=[defL||"en"];'
    'else if(Array.isArray(cp.stt_languages))rawCodes=cp.stt_languages.map(x=>_nLang(Array.isArray(x)?x[0]:x?.code)).filter(Boolean);'
    'else if(Array.isArray(fbArr))rawCodes=fbArr.map(x=>_nLang(Array.isArray(x)?x[0]:x?.code)).filter(Boolean)}'
    'const rows=[],seen=new Set;if(supAuto){rows.push(["","Auto"]);seen.add("")}'
    'for(const c0 of rawCodes){if(!c0||seen.has(c0))continue;seen.add(c0);rows.push([c0,lMap.get(c0)||c0.toUpperCase()])}'
    'if(!rows.length){rows.push(["en",lMap.get("en")||"English"]);seen.add("en")}'
    'return{capsLoaded:!0,supportsAuto:supAuto,defaultLanguage:defL,allowedSet:seen,rows}};'
    'window.__owuiApplySttCascade=(cp,sttModVal,curLang,fbArr)=>{'
    'const meta=window.__owuiGetSttLangOptions(cp,sttModVal,fbArr),cur=_nLang(curLang);'
    'if(!meta.capsLoaded)return{...meta,nextLang:cur,coerced:!1};'
    'let nextLang=cur;if(!meta.allowedSet.has(cur)){'
    'nextLang=(meta.defaultLanguage&&meta.allowedSet.has(meta.defaultLanguage))?meta.defaultLanguage:(meta.supportsAuto?"":String(meta.rows[0]?.[0]??"en"))}'
    'return{...meta,nextLang,coerced:nextLang!==cur}};'
    'window.__owuiParseTtsTarget=(val,fallbackP="",fallbackE="")=>{if(val===void 0||val===null){const p0=window.__owuiNormTtsId(fallbackP),e0=window.__owuiNormTtsEng(fallbackE);return p0?{preset:p0,engine:""}:(e0?{preset:"",engine:e0}:{preset:"",engine:""})}'
    'const s=String(val).trim();if(!s||s.toLowerCase()==="auto"||s.toLowerCase()==="default")return{preset:"",engine:""};'
    'if(s.startsWith("preset:"))return{preset:window.__owuiNormTtsId(s.slice(7)),engine:""};'
    'if(s.startsWith("engine:"))return{preset:"",engine:window.__owuiNormTtsEng(s.slice(7))};'
    'return{preset:window.__owuiNormTtsId(s),engine:""}};'
    'window.__owuiGetTtsCascadeMeta=(cp,st,fbArr)=>{'
    'const parsed=window.__owuiParseTtsTarget(st?.target,st?.preset,st?.engine);'
    'const reqP=parsed.preset,reqE=parsed.engine,reqL=_nLang(st?.language),reqV=window.__owuiNormTtsId(st?.voice);'
    'if(!cp||typeof cp!=="object"){'
    'const lRows=[["","Auto"]],lSeen=new Set([""]);'
    'if(Array.isArray(fbArr))for(const it of fbArr){const k=_nLang(Array.isArray(it)?it[0]:it?.code);if(k&&!lSeen.has(k)){lSeen.add(k);lRows.push([k,String(Array.isArray(it)?it[1]:it?.label||k)])}}'
    'const reqT=reqP?`preset:${reqP}`:(reqE?`engine:${reqE}`:"");'
    'return{capsLoaded:!1,targetTopRows:[["","Auto"]],targetGroups:[],nextTarget:reqT,langRows:lRows,voiceRows:[["","Auto"]],nextPreset:reqP,nextEngine:reqE,nextLang:reqL,nextVoice:reqV,allowedLangSet:lSeen,coerced:!1,allowSpeed:!0,allowPitch:!1,defaultSpeed:1,defaultPitch:null,comboKey:`${reqP}|${reqE}|${reqL}|${reqV}`}}'
    'const lMap=_langLblMap(cp,fbArr);'
    'const presets=(Array.isArray(cp.tts_presets)?cp.tts_presets:[]).filter(p=>p&&typeof p==="object"&&String(p.id||"").trim());'
    'const engines=(Array.isArray(cp.tts_engines)?cp.tts_engines:[]).filter(e=>e&&typeof e==="object"&&String(e.engine_name||"").trim());'
    'const voices=(Array.isArray(cp.tts_voices)?cp.tts_voices:[]).filter(v=>v&&typeof v==="object"&&String(v.id||"").trim()&&String(v.engine||"").trim());'
    'const actP=String(cp.active_tts_preset||"").trim(),defP=String(cp.default_tts_preset||"").trim(),pMap=new Map,eMap=new Map;'
    'const pRows=[];for(const p of presets){const id=String(p.id).trim();if(!pMap.has(id)){pMap.set(id,p);const dn=String(p.display_name||p.name||id).trim();pRows.push([`preset:${id}`,dn===id?id:`${dn} (${id})`])}}'
    'const eRows=[];for(const eng of engines){const en=window.__owuiNormTtsEng(eng.engine_name);if(en&&!eMap.has(en)){eMap.set(en,eng);const lc=Array.isArray(eng.supported_languages)?eng.supported_languages.length:0;const dn=String(eng.display_name||en);eRows.push([`engine:${en}`,lc?`${dn} (${lc} ${lc===1?"lang":"langs"})`:dn])}}'
    'const targetTopRows=[["",actP?`Auto (${actP})`:"Auto (Active TTS Preset)"]];'
    'const targetGroups=[{label:"TTS Presets",rows:pRows},{label:"TTS Engines",rows:eRows}];'
    'const _resolveTuning=(pList,engHint,langHint,voiceHint,pool)=>{'
    'const eLow=window.__owuiNormTtsEng(engHint),lLow=_nLang(langHint),vLow=String(voiceHint||"").trim().toLowerCase();'
    'const vObj=voices.find(v=>(!eLow||window.__owuiNormTtsEng(v.engine)===eLow)&&String(v.id||"").trim().toLowerCase()===vLow)||null;'
    'const effE=eLow||window.__owuiNormTtsEng(vObj?.engine)||"";'
    'const effEObj=effE?eMap.get(effE):null;'
    'const engPool=effEObj?[effEObj]:(pool&&pool.length?pool:engines);'
    'const allowSpeed=engPool.length?engPool.some(e=>e?.features?.speed_control!==!1):!0;'
    'const allowPitch=engPool.some(e=>Boolean(e?.features?.pitch_control));'
    'const pick=(param,lo,hi,ok,fb)=>{if(!ok)return null;'
    'for(const p of pList){if(!p)continue;'
    'const rts=p.language_routes,pl=lLow||_nLang(p.default_language);'
    'const ov=(pl&&rts&&typeof rts==="object")?rts[pl]:null;'
    'if(ov&&typeof ov==="object"){'
    'const pe=window.__owuiNormTtsEng(ov.primary_engine),pv=String(ov.primary_voice||"").trim().toLowerCase();'
    'const fe=window.__owuiNormTtsEng(ov.fallback_engine),fv=String(ov.fallback_voice||"").trim().toLowerCase();'
    'if(pe&&(!effE||effE===pe)&&(!vLow||!pv||vLow===pv)){const c0=window.__owuiNormTtsNum(ov[`primary_${param}`],lo,hi);if(c0!==null)return c0}'
    'if(fe&&(!effE||effE===fe)&&(!vLow||!fv||vLow===fv)){const c1=window.__owuiNormTtsNum(ov[`fallback_${param}`],lo,hi);if(c1!==null)return c1}'
    'if(!effE||effE===pe||effE===fe){const c2=window.__owuiNormTtsNum(ov[param],lo,hi);if(c2!==null)return c2}}'
    'const pc=window.__owuiNormTtsNum(p[param],lo,hi);if(pc!==null)return pc}'
    'if(vObj){const vc=window.__owuiNormTtsNum(vObj[param],lo,hi);if(vc!==null)return vc;'
    'const vd=window.__owuiNormTtsNum(vObj[`default_${param}`],lo,hi);if(vd!==null)return vd}'
    'return fb};'
    'return{allowSpeed,allowPitch,defaultSpeed:pick("speed",0.25,4,allowSpeed,1)??1,defaultPitch:pick("pitch",0.5,2,allowPitch,1)}};'
    'let nextPreset="",nextEngine="";'
    'if(reqP&&pMap.has(reqP))nextPreset=reqP;'
    'else if(reqE&&eMap.has(reqE))nextEngine=reqE;'
    'const nextTarget=nextPreset?`preset:${nextPreset}`:(nextEngine?`engine:${nextEngine}`:"");'
    'if(!nextTarget){'
    'const coerced=Boolean(reqP||reqE||reqL||reqV);'
    'const autoChain=[pMap.get(actP),pMap.get(defP)].filter((p,i,a)=>p&&a.indexOf(p)===i);'
    'const autoP=autoChain[0]||null;'
    'const autoEngs=(Array.isArray(autoP?.supported_engines)&&autoP.supported_engines.length)?autoP.supported_engines.map(x=>eMap.get(window.__owuiNormTtsEng(x))).filter(Boolean):engines;'
    'const t0=_resolveTuning(autoChain,autoP?.pinned_engine,autoP?.default_language,autoP?.default_voice,autoEngs);'
    'return{capsLoaded:!0,targetTopRows,targetGroups,nextTarget:"",langRows:[["","Auto"]],voiceRows:[["","Auto"]],nextPreset:"",nextEngine:"",nextLang:"",nextVoice:"",allowedLangSet:new Set([""]),coerced,...t0,comboKey:"|||"}}'
    'let poolEngs=[];'
    'if(nextEngine){poolEngs=[eMap.get(nextEngine)]}'
    'else{const selP=pMap.get(nextPreset);'
    'const pEngSet=(Array.isArray(selP?.supported_engines)&&selP.supported_engines.length)?new Set(selP.supported_engines.map(window.__owuiNormTtsEng).filter(Boolean)):null;'
    'poolEngs=pEngSet?engines.filter(e=>pEngSet.has(window.__owuiNormTtsEng(e.engine_name))):engines}'
    'const selP=nextPreset?pMap.get(nextPreset):null;'
    'const unionL=new Set;for(const eng of poolEngs){for(const c0 of(Array.isArray(eng?.supported_languages)?eng.supported_languages:[])){const nl=_nLang(c0);if(nl)unionL.add(nl)}}'
    'if(selP&&Array.isArray(selP.supported_languages)&&selP.supported_languages.length){'
    'const pSet=new Set(selP.supported_languages.map(_nLang).filter(Boolean));const inter=[...unionL].filter(x=>pSet.has(x));'
    'if(inter.length){unionL.clear();for(const x of inter)unionL.add(x)}}'
    'const ordL=[],addedL=new Set;'
    'if(Array.isArray(cp.tts_languages))for(const it of cp.tts_languages){const k=_nLang(Array.isArray(it)?it[0]:it?.code);if(k&&unionL.has(k)&&!addedL.has(k)){addedL.add(k);ordL.push(k)}}'
    'for(const k of[...unionL].sort()){if(!addedL.has(k)){addedL.add(k);ordL.push(k)}}'
    'const langRows=[["","Auto"]];for(const k of ordL)langRows.push([k,lMap.get(k)||k.toUpperCase()]);'
    'const nextLang=(!reqL||addedL.has(reqL))?reqL:(addedL.has("en")?"en":(ordL[0]||""));'
    'const poolENames=new Set(poolEngs.map(e=>window.__owuiNormTtsEng(e.engine_name)));'
    'const _isMultiV=v=>{const vl=_nLang(v?.language);return vl==="multilingual"||vl==="multi"||Boolean(v?.multilingual)||(Array.isArray(v?.supported_languages)&&v.supported_languages.length>1)};'
    'const _vSupp=v=>{if(_isMultiV(v))return !0;if(!nextLang)return !1;if(_nLang(v.language)===nextLang)return !0;return Array.isArray(v.supported_languages)&&v.supported_languages.map(_nLang).includes(nextLang)};'
    'const filtV=voices.filter(v=>poolENames.has(window.__owuiNormTtsEng(v.engine))&&_vSupp(v));'
    'const multiE=poolEngs.length>1,voiceRows=[["","Auto"]],vSet=new Set;'
    'for(const v of filtV){const vid=String(v.id).trim();if(!vid||vSet.has(vid))continue;vSet.add(vid);'
    'const bn=String(v.name||vid).trim(),et=window.__owuiNormTtsEng(v.engine),isM=_isMultiV(v),lt=isM?"Multilingual":_nLang(v.language).toUpperCase();'
    'const ex=[];if(multiE&&et)ex.push(et);if(!nextLang&&lt)ex.push(lt);'
    'voiceRows.push([vid,ex.length?`${bn} (${ex.join(" \\u00b7 ")})`:bn])}'
    'const nextVoice=(reqV&&vSet.has(reqV))?reqV:"";'
    'const coerced=(nextPreset!==reqP)||(nextEngine!==reqE)||(nextLang!==reqL)||(nextVoice!==reqV);'
    'const pChain=[selP,pMap.get(actP),pMap.get(defP)].filter((p,i,a)=>p&&a.indexOf(p)===i);'
    'const vSelObj=nextVoice?filtV.find(v=>String(v.id||"").trim()===nextVoice):null;'
    'const effEng=nextEngine||(vSelObj?.engine)||(nextLang&&selP?.language_routes?.[nextLang]?.primary_engine)||selP?.pinned_engine||(poolEngs.length===1?poolEngs[0]?.engine_name:"");'
    'const t1=_resolveTuning(pChain,effEng,nextLang||selP?.default_language,nextVoice||selP?.default_voice,poolEngs);'
    'return{capsLoaded:!0,targetTopRows,targetGroups,nextTarget,langRows,voiceRows,nextPreset,nextEngine,nextLang,nextVoice,allowedLangSet:addedL,coerced,...t1,comboKey:`${nextPreset}|${nextEngine}|${nextLang}|${nextVoice}`}};'
    'window.__owuiSyncTtsTuningUi=(dom,tCas,curSp,curPt)=>{'
    'const as0=tCas?Boolean(tCas.allowSpeed):!0,ap0=Boolean(tCas?.allowPitch);'
    'window.__owuiSetVisible(dom?.spWrap,as0,"inline-flex");'
    'window.__owuiSetVisible(dom?.ptWrap,ap0,"inline-flex");'
    'window.__owuiSetVisible(dom?.tuneReset,as0||ap0,"inline-flex");'
    'if(dom?.spEl){const sv=window.__owuiNormTtsNum(curSp,0.25,4)??tCas?.defaultSpeed??1;if(Math.abs(Number(dom.spEl.value)-sv)>0.001)dom.spEl.value=String(sv);if(dom.spVal)dom.spVal.textContent=`${Number(sv).toFixed(2).replace(/\\.00$/,".0").replace(/(\\.[1-9])0$/,"$1")}x`}'
    'if(dom?.ptEl){const pv=window.__owuiNormTtsNum(curPt,0.5,2)??tCas?.defaultPitch??1;if(Math.abs(Number(dom.ptEl.value)-pv)>0.001)dom.ptEl.value=String(pv);if(dom.ptVal)dom.ptVal.textContent=`${Number(pv).toFixed(2).replace(/\\.00$/,".0").replace(/(\\.[1-9])0$/,"$1")}x`}};'
    'window.__owuiSyncSttToTtsLang=async(sttLang,ttsLang,ttsMeta,fbArr,setTtsLang,onErr)=>{'
    'const sL=_nLang(sttLang),tL=_nLang(ttsLang),cp=window.__owuiAudioCapsCache;'
    'if(sL){if(!window.__owuiNormTtsId(ttsMeta?.preset)&&!window.__owuiNormTtsEng(ttsMeta?.engine)){onErr?.("Select a TTS preset or engine before syncing language");return !1}'
    'const cas=window.__owuiGetTtsCascadeMeta(cp,{preset:ttsMeta?.preset,engine:ttsMeta?.engine,language:sL,voice:ttsMeta?.voice},fbArr);'
    'if(cas.capsLoaded&&cas.nextLang!==sL){onErr?.(`Selected TTS engine/preset does not support language "${sL}"`);return !1}'
    'await setTtsLang(sL);return !0}'
    'if(tL){await setTtsLang("");return !0}'
    'return !1};'
    'window.__owuiIsLegacyLlmSnap=sn=>Boolean(sn&&(sn._legacy_gateway||sn.llm_selection_supported===!1||(sn.status==="unavailable"&&sn.error?.code==="gateway_unconfigured")));'
    'window.__owuiSyncVoiceLlmControls=(dom,sn,st)=>{const{selWrap,selEl,toggleBtn,ttsVramWrap,ttsVramCb,sttVramWrap,sttVramCb}=dom||{};const cfg=st||{};'
    'const _wrapP=dom?.wrapEl||selWrap?.parentElement||null;'
    'const _lockWrap=dom?.lockWrap||_wrapP?.querySelector?.(\'[data-testid="call-lock-controls-wrap"]\')||null;'
    'const _lockCb=dom?.lockCb||_wrapP?.querySelector?.(\'[data-testid="call-lock-controls"]\')||null;'
    'const _nativeInWrap=dom?.nativeInWrap||dom?.nativeWrap||_wrapP?.querySelector?.(\'[data-testid="call-native-audio-in-wrap"]\')||null;'
    'const _nativeInCb=dom?.nativeInCb||dom?.nativeCb||_wrapP?.querySelector?.(\'[data-testid="call-native-audio-in"]\')||null;'
    'const _nativeOutWrap=dom?.nativeOutWrap||_wrapP?.querySelector?.(\'[data-testid="call-native-audio-out-wrap"]\')||null;'
    'const _nativeOutCb=dom?.nativeOutCb||_wrapP?.querySelector?.(\'[data-testid="call-native-audio-out"]\')||null;'
    'const _ttsVramWrap=ttsVramWrap||_wrapP?.querySelector?.(\'[data-testid="call-tts-vram-wrap"]\')||null;'
    'const _ttsVramCb=ttsVramCb||_wrapP?.querySelector?.(\'[data-testid="call-tts-vram"]\')||null;'
    'const _sttVramWrap=sttVramWrap||_wrapP?.querySelector?.(\'[data-testid="call-stt-vram-wrap"]\')||null;'
    'const _sttVramCb=sttVramCb||_wrapP?.querySelector?.(\'[data-testid="call-stt-vram"]\')||null;'
    'const elList=Array.isArray(sn?.eligible_models)?sn.eligible_models:[];'
    'const isLegacy=window.__owuiIsLegacyLlmSnap(sn),showLlm=Boolean(sn&&!isLegacy);'
    'if(selWrap)window.__owuiSetVisible(selWrap,showLlm,"inline-flex");'
    'const actId=isLegacy?"":String(cfg.activeModel??window.__owuiGetActiveEligibleId(sn)??"").trim();'
    'let selVal=String(cfg.selectedModel||"").trim();'
    'if(selEl&&sn&&showLlm){selVal=window.__owuiFillVoiceLlmSelect(selEl,sn,selVal||actId||"")||""}'
    'else if(selEl&&selVal){selEl.value=selVal}'
    'const chkId=selVal||actId;'
    'const hasNativeIn=Boolean(!isLegacy&&chkId&&window.__owuiModelSupportsRawAudio?.(chkId,sn));'
    'const hasNativeOut=Boolean(!isLegacy&&chkId&&window.__owuiModelSupportsRawAudioOutput?.(chkId,sn));'
    'if(_nativeInWrap)window.__owuiSetVisible(_nativeInWrap,hasNativeIn,"inline-flex");'
    'if(_nativeInCb)_nativeInCb.checked=Boolean(window.__owuiIsNativeAudioInEnabled?.());'
    'if(_nativeOutWrap)window.__owuiSetVisible(_nativeOutWrap,hasNativeOut,"inline-flex");'
    'if(_nativeOutCb)_nativeOutCb.checked=Boolean(window.__owuiIsNativeAudioOutEnabled?.());'
    'if(_lockCb)_lockCb.checked=Boolean(window.__owuiGetVoiceControlsLockEnabled?.());'
    'const busy=Boolean(cfg.checking||cfg.loading),running=Boolean(cfg.listening);'
    'const showVramOpts=Boolean(!isLegacy&&(cfg.mode==="standard"||cfg.mode==="realtime"));'
    'const _natOutActive=Boolean(hasNativeOut&&(_nativeOutCb?_nativeOutCb.checked:window.__owuiIsNativeAudioOutEnabled?.()));'
    'if(_ttsVramWrap){window.__owuiSetVisible(_ttsVramWrap,showVramOpts,"inline-flex");'
    '_ttsVramWrap.classList.toggle("opacity-50",Boolean(_natOutActive));'
    '_ttsVramWrap.classList.toggle("cursor-not-allowed",Boolean(_natOutActive));'
    '_ttsVramWrap.title=_natOutActive?"External Qwen3-TTS skipped while Native Audio Out is active":"Load Qwen3-TTS into GPU VRAM when starting Live/Voice mode"}'
    'if(_ttsVramCb){_ttsVramCb.checked=Boolean(!_natOutActive&&window.__owuiGetVoiceTtsVramEnabled?.());_ttsVramCb.disabled=Boolean(busy||running||_natOutActive)}'
    'if(_sttVramWrap)window.__owuiSetVisible(_sttVramWrap,showVramOpts,"inline-flex");'
    'if(_sttVramCb){_sttVramCb.checked=Boolean(window.__owuiGetVoiceSttVramEnabled?.());_sttVramCb.disabled=Boolean(busy||running)}'
    'const canStart=isLegacy?!0:Boolean((selVal||actId)&&(cfg.mode!=="realtime"||sn?.voice_pipeline_ready!==!1));'
    'if(selEl)selEl.disabled=Boolean(busy||running||!elList.length);'
    'if(toggleBtn){if(running){toggleBtn.textContent="Stop";toggleBtn.disabled=!1;toggleBtn.style.backgroundColor="#dc2626";toggleBtn.style.color="#fff"}'
    'else if(busy){toggleBtn.textContent=cfg.checking?"Checking...":(sn?.status==="switching"?"Switching...":"Loading...");toggleBtn.disabled=!0;toggleBtn.style.backgroundColor="#2563eb";toggleBtn.style.color="#fff"}'
    'else{toggleBtn.textContent="Start";toggleBtn.disabled=Boolean(!canStart);toggleBtn.style.backgroundColor="#059669";toggleBtn.style.color="#fff"}}};'
    'window.__owuiCheckVoiceLlm=async(model="",mode="standard",vmId="")=>{'
    'const q=new URLSearchParams({mode:String(mode||"standard")});'
    'if(model&&String(model).trim())q.set("model",String(model).trim());'
    'if(vmId&&String(vmId).trim())q.set("voice_model_id",String(vmId).trim());'
    'const r=await fetch(`/api/v1/audio/voice/readiness?${q.toString()}`,{headers:_hdr(!1)});'
    "const d=await r.json().catch(()=>null);"
    'if(!r.ok){const m=d?.detail?.message||d?.detail||`HTTP ${r.status}`;throw new Error(typeof m==="string"?m:JSON.stringify(m))}'
    "return _pub(d)};"
    'window.__owuiPrepareVoiceLlm=async(model="",mode="standard",vmId="",opts)=>{'
    'const mClean=String(mode||"standard").trim().toLowerCase();'
    'const hasVram=Boolean(mClean==="realtime"||opts?.ttsVram!==void 0||opts?.sttVram!==void 0);'
    'const tv=opts?.ttsVram!==void 0?Boolean(opts.ttsVram):Boolean(window.__owuiGetVoiceTtsVramEnabled?.());'
    'const sv=opts?.sttVram!==void 0?Boolean(opts.sttVram):Boolean(window.__owuiGetVoiceSttVramEnabled?.());'
    'const sid=opts?.sessionId?String(opts.sessionId).trim():"",cid=String(opts?.clientId||window.__owuiGetVoiceClientId?.()||"").trim();'
    'const act=opts?.action?String(opts.action).trim().toLowerCase():"";'
    'const r=await fetch("/api/v1/audio/voice/prepare",{method:"POST",headers:_hdr(!0),'
    'body:JSON.stringify({model:model?String(model).trim():null,mode:String(mode||"standard"),voice_model_id:vmId?String(vmId).trim():null,...(hasVram?{tts_vram:tv,stt_vram:sv}:{}),...(sid?{session_id:sid}:{}),...(cid?{client_id:cid}:{}),...(act?{action:act}:{}),...(opts?.ttsEngine?{tts_engine:String(opts.ttsEngine).trim()}:{}),...(opts?.ttsVariant?{tts_variant:String(opts.ttsVariant).trim()}:{}),...(opts?.sttModel?{stt_model:String(opts.sttModel).trim()}:{})})});'
    "const d=await r.json().catch(()=>null);"
    'if(!r.ok){const det=d?.detail;const m=(typeof det==="object"?det?.message:det)||`HTTP ${r.status}`;'
    'throw Object.assign(new Error(typeof m==="string"?m:JSON.stringify(m)),{status:r.status,readiness:typeof det==="object"?det?.readiness:null})}'
    "return _pub(d)};"
    'window.__owuiFillVoiceLlmSelect=(el,sn,prefId="")=>{'
    "if(!el)return\"\";"
    "const list=Array.isArray(sn?.eligible_models)?sn.eligible_models:[];"
    'const actId=String(sn?.active_model||"").trim(),pref=String(prefId||"").trim();'
    'const sig=`${actId.toLowerCase()}||${pref?"":(actId?"":"__ph__")}||`+list.map(m=>String(m?.id||"").trim()).filter(Boolean).join(",");'
    "if(el.__owuiListSig!==sig){"
    "el.replaceChildren();"
    'if(!list.length){const op=document.createElement("option");op.value="";op.disabled=!0;op.textContent="No eligible LLM models";el.appendChild(op);el.__owuiListSig=sig;return""}'
    'if(!actId&&!pref){const ph=document.createElement("option");ph.value="";ph.disabled=!0;ph.textContent="Select conversational model...";el.appendChild(ph)}'
    "for(const m of list){"
    'const id0=String(m.id||"").trim();if(!id0)continue;'
    'const op=document.createElement("option");op.value=id0;'
    "const base=String(m.display_name||m.name||id0),isAct=Boolean(actId&&id0.toLowerCase()===actId.toLowerCase());"
    "op.textContent=isAct?`${base} (Active / Ready)`:base;"
    "el.appendChild(op)}el.__owuiListSig=sig}"
    'if(!list.length)return"";'
    'let mPref="",mAct="";'
    "for(const m of list){"
    'const id0=String(m.id||"").trim();if(!id0)continue;'
    "if(actId&&id0.toLowerCase()===actId.toLowerCase())mAct=id0;"
    "if(pref&&id0.toLowerCase()===pref.toLowerCase())mPref=id0}"
    'const tgt=mPref||mAct||"";if(el.value!==tgt)el.value=tgt;return el.value};'
    "window.__owuiEnsureVoiceLlmReady=async(mode,reqModel,onUpd,shouldAbort,opts)=>{"
    "const pollMs=Math.max(100,Number(opts?.pollMs??600)),timeoutMs=Math.max(1e3,Number(opts?.timeoutMs??24e4));"
    'const aborted=()=>typeof shouldAbort==="function"&&Boolean(shouldAbort()),emit=s=>typeof onUpd==="function"&&onUpd(s);'
    'let sn=await window.__owuiCheckVoiceLlm(reqModel||"",mode,opts?.voiceModelId||"");'
    "if(aborted())return null;emit(sn);if(sn?.ready&&!opts?.forcePrepare)return sn;"
    "if(!sn?.selected_model&&!reqModel)return{...sn,needsSelection:!0};"
    'const tgt=String(reqModel||sn?.selected_model||"").trim();if(!tgt)return{...sn,needsSelection:!0};'
    'let prep=await window.__owuiPrepareVoiceLlm(tgt,mode,opts?.voiceModelId||"",opts);'
    "if(aborted())return null;emit(prep);if(prep?.ready)return prep;"
    'if(prep?.status==="failed"||prep?.status==="unavailable")throw new Error(prep?.error?.message||`Model "${tgt}" unavailable`);'
    "const deadline=Date.now()+timeoutMs;let latest=prep,stallIdle=0;"
    "for(;Date.now()<deadline;){"
    "await new Promise(res=>setTimeout(res,Math.min(pollMs,Math.max(50,deadline-Date.now()))));"
    "if(aborted())return null;"
    'latest=await window.__owuiCheckVoiceLlm(tgt,mode,opts?.voiceModelId||"");'
    "if(aborted())return null;emit(latest);if(latest?.ready)return latest;"
    'if(latest?.status==="failed"||latest?.status==="unavailable")throw new Error(latest?.error?.message||`Failed loading "${tgt}"`);'
    'if(!latest?.loading&&["switch_required","load_required","selection_required"].includes(String(latest?.status||""))){stallIdle+=1;if(stallIdle>=2)throw new Error(latest?.progress?.message||latest?.error?.message||`Model "${tgt}" load was cancelled or superseded.`)}else{stallIdle=0}}'
    'throw new Error(`Timed out waiting for model "${tgt}" to become ready.`)};'
    'window.__owuiSplitCaptionSegments=(raw,maxChars=145)=>{'
    'const txt=String(raw||"").replace(/[ \\t\\r]+/g," ").replace(/\\n{3,}/g,"\\n\\n").trim();'
    'if(!txt)return{segments:[],weights:[]};'
    'const mc=Math.max(40,Number(maxChars)||145);'
    'if(txt.length<=mc)return{segments:[txt],weights:[1]};'
    'const sents=txt.split(/(?<=[.!?\\u0964\\u3002\\uff01\\uff1f])\\s+|\\n+/).map(x=>x.trim()).filter(Boolean);'
    'const pieces=[];'
    'const pushWords=s=>{const ws=s.split(/\\s+/).filter(Boolean);let cur="";'
    'for(const w of ws){if(!cur){cur=w}else if(cur.length+1+w.length<=mc){cur+=` ${w}`}else{pieces.push(cur);cur=w}}if(cur)pieces.push(cur)};'
    'for(const sn of sents){if(sn.length<=mc){pieces.push(sn);continue}'
    'const cls=sn.split(/(?<=[,;:\\u2014-])\\s+/).map(x=>x.trim()).filter(Boolean);'
    'if(cls.length>1){let cb="";for(const cl of cls){if(cl.length>mc){if(cb){pieces.push(cb);cb=""}pushWords(cl)}else if(!cb){cb=cl}else if(cb.length+1+cl.length<=mc){cb+=` ${cl}`}else{pieces.push(cb);cb=cl}}if(cb)pieces.push(cb)}else{pushWords(sn)}}'
    'const segments=[];let acc="";'
    'for(const pc of pieces){if(!acc){acc=pc}else if(acc.length+1+pc.length<=mc){acc+=` ${pc}`}else{segments.push(acc);acc=pc}}'
    'if(acc)segments.push(acc);'
    'const tot=Math.max(1,segments.reduce((a,s)=>a+s.length,0));let run=0;'
    'const weights=segments.map(s=>{run+=s.length;return run/tot});'
    'return{segments,weights}};'
    'window.__owuiDriveAudioCaptions=(text,opts,onSeg,sig)=>{'
    'const {segments,weights}=window.__owuiSplitCaptionSegments(text,opts?.maxChars||145);'
    'if(!segments.length){try{onSeg?.("")}catch{}return()=>{}}'
    'let idx=0,stopped=!1;const emit=i=>{if(stopped)return;idx=i;try{onSeg?.(segments[i]||"")}catch{}};'
    'emit(0);if(segments.length<=1)return()=>{stopped=!0};'
    'const t0=Date.now(),rate=Math.max(.5,Number(opts?.rate||1)),estMs=Math.max(2e3,Math.round(String(text||"").length*(68/rate)));'
    'const pick=()=>{if(stopped)return;const aEl=typeof opts?.getAudioEl==="function"?opts.getAudioEl():opts?.audioEl;'
    'let ratio=0;if(aEl&&Number.isFinite(aEl.duration)&&aEl.duration>.25&&aEl.src){ratio=Math.min(1,Math.max(0,aEl.currentTime/aEl.duration))}'
    'else{ratio=Math.min(1,Math.max(0,(Date.now()-t0)/estMs))}'
    'let ni=weights.findIndex(w=>ratio<=w);if(ni<0)ni=segments.length-1;if(ni!==idx)emit(ni)};'
    'const iv=setInterval(pick,150);'
    'const stop=()=>{if(stopped)return;stopped=!0;clearInterval(iv);sig?.removeEventListener?.("abort",stop)};'
    'sig?.addEventListener?.("abort",stop,{once:!0});return stop};'
    'window.__owuiRenderLiveCaptions=(capBox,capREl,capTEl,role,rawText,st0)=>{'
    'const st=st0||(window.__owuiDefaultCapSt||(window.__owuiDefaultCapSt={}));'
    'const cr=String(role||""),txt=String(rawText||"").trim();'
    'capBox?.classList?.toggle?.("hidden",!txt);'
    'if(!txt){clearTimeout(st.timer);st.timer=null;st.role="";st.fullText="";st.idx=0;st.shownAt=0;st.segs=[];if(capTEl)capTEl.textContent="";return}'
    'if(capREl){capREl.textContent=cr==="You"?"You":(cr==="Assistant"?"Speaking":"");capREl.classList?.toggle?.("text-sky-300",cr==="You");capREl.classList?.toggle?.("text-emerald-300",cr==="Assistant")}'
    'if(!capTEl)return;'
    'if(cr!=="Assistant"){clearTimeout(st.timer);st.timer=null;const chg=st.role!==cr||st.fullText!==txt;'
    'st.role=cr;st.fullText=txt;st.idx=0;st.shownAt=Date.now();st.segs=[txt];'
    'capTEl.classList?.toggle?.("text-left",txt.length>85||txt.includes("\\n"));'
    'if(capTEl.textContent!==txt)capTEl.textContent=txt;if(chg)capTEl.scrollTop=0;return}'
    'const{segments}=window.__owuiSplitCaptionSegments(txt,145);'
    'if(segments.length<=1){clearTimeout(st.timer);st.timer=null;const showTxt=segments[0]||txt;'
    'st.role=cr;st.fullText=txt;st.idx=0;st.shownAt=Date.now();st.segs=segments;'
    'capTEl.classList?.toggle?.("text-left",showTxt.length>85||showTxt.includes("\\n"));'
    'if(capTEl.textContent!==showTxt)capTEl.textContent=showTxt;return}'
    'const prevPref=String(st.fullText||"").slice(0,Math.min(20,txt.length));'
    'const sameTurn=st.role==="Assistant"&&prevPref&&txt.slice(0,prevPref.length)===prevPref;'
    'if(!sameTurn){st.idx=0;st.shownAt=Date.now()}'
    'st.role="Assistant";st.fullText=txt;st.segs=segments;st.idx=Math.max(0,Math.min(st.idx||0,segments.length-1));'
    'const now=Date.now(),durOf=s=>Math.max(1800,Math.min(9e3,Math.round(String(s||"").length*68)));'
    'let segMs=durOf(segments[st.idx]),el=Math.max(0,now-(st.shownAt||now));'
    'for(;st.idx<segments.length-1&&el>=segMs;){st.idx+=1;st.shownAt=(st.shownAt||now)+segMs;el=Math.max(0,now-st.shownAt);segMs=durOf(segments[st.idx])}'
    'clearTimeout(st.timer);st.timer=null;'
    'if(st.idx<segments.length-1){st.timer=setTimeout(()=>window.__owuiRenderLiveCaptions(capBox,capREl,capTEl,cr,st.fullText,st),Math.max(80,segMs-el))}'
    'const disp=segments[st.idx]||txt;'
    'capTEl.classList?.toggle?.("text-left",disp.length>85||disp.includes("\\n"));'
    'if(capTEl.textContent!==disp){capTEl.textContent=disp;capTEl.scrollTop=0}};'
    'window.__owuiPendingVoiceInputAudio=null;'
    'window.__owuiModelSupportsRawAudioOutput=(modelId,sn)=>{const m=String(modelId||"").trim().toLowerCase();if(!m)return !1;'
    'const ls=Array.isArray(sn?.eligible_models)?sn.eligible_models:(Array.isArray(window.__owuiVoiceLlmSnap?.eligible_models)?window.__owuiVoiceLlmSnap.eligible_models:[]);'
    'const hit=ls.find(x=>String(x?.id||"").trim().toLowerCase()===m||String(x?.name||"").trim().toLowerCase()===m);'
    'return Boolean(hit?.raw_audio_output)};'
    'window.__owuiModelSupportsRawAudio=(modelId,sn)=>{const m=String(modelId||"").trim().toLowerCase();if(!m)return !1;'
    'const ls=Array.isArray(sn?.eligible_models)?sn.eligible_models:(Array.isArray(window.__owuiVoiceLlmSnap?.eligible_models)?window.__owuiVoiceLlmSnap.eligible_models:[]);'
    'const hit=ls.find(x=>String(x?.id||"").trim().toLowerCase()===m||String(x?.name||"").trim().toLowerCase()===m);'
    'return Boolean(hit?.raw_audio_input)};'
    'window.__owuiConsumeVoiceInputAudio=()=>{const v=window.__owuiPendingVoiceInputAudio||null;window.__owuiPendingVoiceInputAudio=null;return v};'
    'window.__owuiStageVoiceInputAudio=async(blob,modelId)=>{window.__owuiPendingVoiceInputAudio=null;'
    'if(!blob||blob.size<100||!window.__owuiModelSupportsRawAudio(modelId))return null;'
    'try{let ab=null;const tp=String(blob.type||"").toLowerCase();'
    'if(tp.includes("wav")){ab=await blob.arrayBuffer()}'
    'else if(typeof AudioContext<"u"||typeof webkitAudioContext<"u"){const AC=typeof AudioContext<"u"?AudioContext:webkitAudioContext,ctx=new AC;'
    'try{const raw=await blob.arrayBuffer(),dec=await ctx.decodeAudioData(raw.slice(0)),tgtSr=16e3,ch0=dec.getChannelData(0),lenOut=Math.max(1,Math.floor(dec.duration*tgtSr)),'
    'buf=new ArrayBuffer(44+lenOut*2),dv=new DataView(buf),ws=(off,st)=>{for(let i=0;i<st.length;i++)dv.setUint8(off+i,st.charCodeAt(i))};'
    'ws(0,"RIFF");dv.setUint32(4,36+lenOut*2,!0);ws(8,"WAVE");ws(12,"fmt ");dv.setUint32(16,16,!0);dv.setUint16(20,1,!0);dv.setUint16(22,1,!0);dv.setUint32(24,tgtSr,!0);dv.setUint32(28,tgtSr*2,!0);dv.setUint16(32,2,!0);dv.setUint16(34,16,!0);ws(36,"data");dv.setUint32(40,lenOut*2,!0);'
    'const ratio=dec.sampleRate/tgtSr;let p0=44;for(let i=0;i<lenOut;i++){const si=Math.min(ch0.length-1,Math.floor(i*ratio)),s=Math.max(-1,Math.min(1,ch0[si]||0));dv.setInt16(p0,s<0?s*32768:s*32767,!0);p0+=2}ab=buf}finally{try{await ctx.close()}catch{}}}'
    'if(!ab||ab.byteLength>192e4)return null;const u8=new Uint8Array(ab);let bin="";'
    'for(let i=0;i<u8.length;i+=8192)bin+=String.fromCharCode(...u8.subarray(i,i+8192));'
    'const res={data:btoa(bin),format:"wav"};window.__owuiPendingVoiceInputAudio=res;const wavBlob=typeof Blob<"u"?new Blob([ab],{type:"audio/wav"}):null;return{...res,wavBlob}}catch{window.__owuiPendingVoiceInputAudio=null;return null}};'
    "})();"
)


def _replace_once(content: str, target: str, replacement: str, label: str) -> str:
    cnt = content.count(target)
    if cnt != 1:
        raise RuntimeError(f"Expected 1 match for {label!r}, found {cnt}")
    return content.replace(target, replacement, 1)


def apply_voice_llm_readiness_patch(content: str) -> str:
    if PATCH_MARKER in content:
        return content
    if REQUIRED_MARKER not in content:
        raise RuntimeError(f"Missing required {REQUIRED_MARKER!r} base patch in target file")

    # 1. Inject VOICE_LLM_HELPER_JS right before `function G4(O,o){`
    g4_anchor = "function G4(O,o){"
    content = _replace_once(
        content,
        g4_anchor,
        f"{VOICE_LLM_HELPER_JS}{g4_anchor}",
        "VOICE_LLM_HELPER_JS before G4",
    )

    # 2. Fix _sttWrap hidden/inline-flex CSS + constrained STT selects + shared LLM selector pill
    old_stt_wrap = (
        '<div class="flex flex-wrap items-center justify-center gap-1.5">'
        '<div data-testid="call-rt-model-wrap" class="hidden inline-flex items-center gap-1.5 rounded-full bg-base-50/90 dark:bg-base-900/90 border border-base-200/70 dark:border-base-800 px-2.5 py-1 text-xs text-base-700 dark:text-base-200">'
        '<span class="opacity-70">Model</span>'
        '<select aria-label="Realtime voice model" data-testid="call-realtime-model" class="bg-transparent text-xs font-medium outline-none cursor-pointer max-w-[11rem] truncate"></select>'
        '</div>'
        '<div class="inline-flex items-center gap-1.5 rounded-full bg-base-50/90 dark:bg-base-900/90 border border-base-200/70 dark:border-base-800 px-2.5 py-1 text-xs text-base-700 dark:text-base-200">'
        '<span class="opacity-70">STT</span>'
        '<select aria-label="Speech recognition language" data-testid="call-stt-language" class="bg-transparent text-xs font-medium outline-none cursor-pointer"></select>'
        '<select aria-label="Speech recognition model" data-testid="call-stt-model" title="Whisper STT model" class="bg-transparent text-xs font-medium outline-none cursor-pointer pl-1.5 border-l border-base-200/70 dark:border-base-700/70"></select>'
        '<label data-testid="call-stt-enforce-wrap" class="inline-flex items-center gap-1 pl-1.5 border-l border-base-200/70 dark:border-base-700/70 text-[11px] select-none cursor-pointer">'
        '<input type="checkbox" data-testid="call-stt-enforce" aria-label="Enforce STT language" class="rounded accent-blue-600 cursor-pointer" />'
        '<span>Enforce</span></label></div>'
        '<button type="button" data-testid="call-lang-sync" aria-label="Sync STT and TTS language" title="Sync STT & TTS language" class="inline-flex items-center gap-1 rounded-full bg-base-50/90 dark:bg-base-900/90 border border-base-200/70 dark:border-base-800 px-2.5 py-1 text-xs font-medium text-base-700 dark:text-base-200 hover:bg-base-100 dark:hover:bg-base-800 transition cursor-pointer">⇄ Sync</button>'
        '<div class="inline-flex items-center gap-1.5 rounded-full bg-base-50/90 dark:bg-base-900/90 border border-base-200/70 dark:border-base-800 px-2.5 py-1 text-xs text-base-700 dark:text-base-200">'
        '<span class="opacity-70">TTS</span>'
        '<select aria-label="Text to speech language" data-testid="call-tts-language" class="bg-transparent text-xs font-medium outline-none cursor-pointer"></select>'
        '<label data-testid="call-tts-enforce-wrap" class="inline-flex items-center gap-1 pl-1.5 border-l border-base-200/70 dark:border-base-700/70 text-[11px] select-none cursor-pointer">'
        '<input type="checkbox" data-testid="call-tts-enforce" aria-label="Enforce TTS language" class="rounded accent-blue-600 cursor-pointer" />'
        '<span>Enforce</span></label></div></div>'
    )
    new_stt_wrap = (
        '<div class="flex flex-wrap items-center justify-center gap-1.5 max-w-full">'
        '<div data-testid="call-llm-model-wrap" class="inline-flex flex-wrap items-center justify-center gap-x-2 gap-y-1 max-w-full rounded-2xl bg-base-50/90 dark:bg-base-900/90 border border-base-200/70 dark:border-base-800 px-3 py-1.5 text-xs text-base-700 dark:text-base-200">'
        '<div class="inline-flex items-center justify-center gap-1.5 max-w-full shrink-0">'
        '<span data-testid="call-llm-select-wrap" style="display:none" class="hidden items-center gap-1.5 min-w-0 max-w-full">'
        '<span class="opacity-70 shrink-0 whitespace-nowrap">LLM</span>'
        '<select aria-label="Conversational model" data-testid="call-llm-model" style="min-width:8rem;max-width:min(14rem,56vw)" class="bg-transparent text-xs font-medium outline-none cursor-pointer truncate disabled:opacity-50 disabled:cursor-not-allowed"></select>'
        '</span>'
        '<button type="button" data-testid="call-voice-toggle" disabled style="background-color:#059669;color:#fff" class="shrink-0 whitespace-nowrap text-[11px] font-semibold px-2.5 py-0.5 rounded-full disabled:opacity-50 disabled:cursor-not-allowed transition cursor-pointer">Start</button>'
        '</div>'
        '<label data-testid="call-native-audio-in-wrap" style="display:none" title="Native Audio In: checked = direct audio \\u2192 model + background STT | unchecked = STT \\u2192 model" class="hidden items-center gap-1 shrink-0 whitespace-nowrap text-[11px] select-none cursor-pointer">'
        '<input type="checkbox" data-testid="call-native-audio-in" aria-label="Native audio input" checked class="rounded accent-blue-600 cursor-pointer shrink-0" />'
        '<span class="whitespace-nowrap">Native Audio In</span></label>'
        '<label data-testid="call-native-audio-out-wrap" style="display:none" title="Native Audio Out: checked = model native speech output | unchecked = external TTS pipeline" class="hidden items-center gap-1 shrink-0 whitespace-nowrap text-[11px] select-none cursor-pointer">'
        '<input type="checkbox" data-testid="call-native-audio-out" aria-label="Native audio output" checked class="rounded accent-blue-600 cursor-pointer shrink-0" />'
        '<span class="whitespace-nowrap">Native Audio Out</span></label>'
        '<label data-testid="call-tts-vram-wrap" style="display:none" title="Load Qwen3-TTS into GPU VRAM when starting Live/Voice mode" class="hidden items-center gap-1 shrink-0 whitespace-nowrap text-[11px] select-none cursor-pointer">'
        '<input type="checkbox" data-testid="call-tts-vram" aria-label="Load TTS in VRAM" checked class="rounded accent-blue-600 cursor-pointer shrink-0" />'
        '<span class="whitespace-nowrap">TTS VRAM</span></label>'
        '<label data-testid="call-stt-vram-wrap" style="display:none" title="Best-effort load Whisper STT into GPU VRAM when starting Live/Voice mode" class="hidden items-center gap-1 shrink-0 whitespace-nowrap text-[11px] select-none cursor-pointer">'
        '<input type="checkbox" data-testid="call-stt-vram" aria-label="Load STT in VRAM" checked class="rounded accent-blue-600 cursor-pointer shrink-0" />'
        '<span class="whitespace-nowrap">STT VRAM</span></label>'
        '<label data-testid="call-lock-controls-wrap" title="Lock STT, TTS, and Voice Coach controls mid-conversation" class="inline-flex items-center gap-1 shrink-0 whitespace-nowrap text-[11px] select-none cursor-pointer">'
        '<input type="checkbox" data-testid="call-lock-controls" aria-label="Lock STT, TTS, and Voice Coach controls mid-conversation" checked class="rounded accent-blue-600 cursor-pointer shrink-0" />'
        '<span class="whitespace-nowrap">Lock</span></label>'
        '</div>'
        '<div data-testid="call-rt-model-wrap" style="display:none" class="hidden items-center gap-1.5 max-w-full rounded-full bg-base-50/90 dark:bg-base-900/90 border border-base-200/70 dark:border-base-800 px-2.5 py-1 text-xs text-base-700 dark:text-base-200">'
        '<span class="opacity-70 shrink-0 whitespace-nowrap">Voice</span>'
        '<select aria-label="Realtime voice model" data-testid="call-realtime-model" style="max-width:min(10rem,45vw);min-width:0;flex-shrink:1" class="bg-transparent text-xs font-medium outline-none cursor-pointer truncate disabled:opacity-50 disabled:cursor-not-allowed"></select>'
        '</div>'
        '<div data-testid="call-stt-pill" style="display:none" class="hidden flex-wrap items-center justify-center gap-x-2 gap-y-1 max-w-full rounded-2xl bg-base-50/90 dark:bg-base-900/90 border border-base-200/70 dark:border-base-800 px-3 py-1 text-xs text-base-700 dark:text-base-200">'
        '<span class="opacity-70 shrink-0 whitespace-nowrap">STT</span>'
        '<select aria-label="Speech recognition engine or preset" data-testid="call-stt-model" title="STT preset or Whisper model" style="max-width:min(10.5rem,42vw);min-width:0;flex-shrink:1" class="bg-transparent text-xs font-medium outline-none cursor-pointer truncate disabled:opacity-50 disabled:cursor-not-allowed"></select>'
        '<select aria-label="Speech recognition language" data-testid="call-stt-language" style="max-width:min(6.5rem,26vw);min-width:0;flex-shrink:1" class="bg-transparent text-xs font-medium outline-none cursor-pointer truncate disabled:opacity-50 disabled:cursor-not-allowed"></select>'
        '<label data-testid="call-stt-enforce-wrap" class="inline-flex items-center gap-1 shrink-0 whitespace-nowrap text-[11px] select-none cursor-pointer">'
        '<input type="checkbox" data-testid="call-stt-enforce" aria-label="Enforce STT language" class="rounded accent-blue-600 cursor-pointer shrink-0" />'
        '<span class="whitespace-nowrap">Enforce</span></label></div>'
        '<button type="button" data-testid="call-lang-sync" style="display:none" aria-label="Sync STT and TTS language" title="Sync STT & TTS language" class="hidden items-center gap-1 shrink-0 whitespace-nowrap rounded-full bg-base-50/90 dark:bg-base-900/90 border border-base-200/70 dark:border-base-800 px-2.5 py-1 text-xs font-medium text-base-700 dark:text-base-200 hover:bg-base-100 dark:hover:bg-base-800 disabled:opacity-50 disabled:cursor-not-allowed transition cursor-pointer">⇄ Sync</button>'
        '<div data-testid="call-tts-pill" style="display:none" class="hidden flex-wrap items-center justify-center gap-x-2 gap-y-1 max-w-full rounded-2xl bg-base-50/90 dark:bg-base-900/90 border border-base-200/70 dark:border-base-800 px-3 py-1.5 text-xs text-base-700 dark:text-base-200">'
        '<span class="opacity-70 shrink-0 whitespace-nowrap">TTS</span>'
        '<select aria-label="Text to speech preset or engine" data-testid="call-tts-engine" title="TTS preset or engine" style="max-width:min(10.5rem,40vw);min-width:0;flex-shrink:1" class="bg-transparent text-xs font-medium outline-none cursor-pointer truncate disabled:opacity-50 disabled:cursor-not-allowed"></select>'
        '<select aria-label="Text to speech language" data-testid="call-tts-language" title="TTS language" style="max-width:min(6.5rem,26vw);min-width:0;flex-shrink:1" class="bg-transparent text-xs font-medium outline-none cursor-pointer truncate disabled:opacity-50 disabled:cursor-not-allowed"></select>'
        '<select aria-label="Text to speech voice" data-testid="call-tts-voice" title="TTS voice" style="max-width:min(10.5rem,40vw);min-width:0;flex-shrink:1" class="bg-transparent text-xs font-medium outline-none cursor-pointer truncate disabled:opacity-50 disabled:cursor-not-allowed"></select>'
        '<label data-testid="call-tts-speed-wrap" style="display:none" title="TTS speech speed" class="hidden items-center gap-1 shrink-0 whitespace-nowrap text-[11px] select-none">'
        '<span class="opacity-70">Speed</span>'
        '<input type="range" min="0.25" max="4" step="0.05" value="1" data-testid="call-tts-speed" aria-label="Text to speech speed" class="w-14 accent-blue-600 cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed" />'
        '<span data-testid="call-tts-speed-val" class="tabular-nums w-8 text-right">1.0x</span></label>'
        '<label data-testid="call-tts-pitch-wrap" style="display:none" title="TTS speech pitch" class="hidden items-center gap-1 shrink-0 whitespace-nowrap text-[11px] select-none">'
        '<span class="opacity-70">Pitch</span>'
        '<input type="range" min="0.5" max="2" step="0.05" value="1" data-testid="call-tts-pitch" aria-label="Text to speech pitch" class="w-14 accent-blue-600 cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed" />'
        '<span data-testid="call-tts-pitch-val" class="tabular-nums w-8 text-right">1.0x</span></label>'
        '<button type="button" data-testid="call-tts-tune-reset" style="display:none" title="Reset speech speed & pitch to default" aria-label="Reset speech speed and pitch to default" class="hidden shrink-0 whitespace-nowrap text-[11px] font-medium opacity-75 hover:opacity-100 disabled:opacity-40 disabled:cursor-not-allowed transition cursor-pointer">↺ Reset</button>'
        '<label data-testid="call-tts-enforce-wrap" class="inline-flex items-center gap-1 shrink-0 whitespace-nowrap text-[11px] select-none cursor-pointer">'
        '<input type="checkbox" data-testid="call-tts-enforce" aria-label="Enforce TTS language" class="rounded accent-blue-600 cursor-pointer shrink-0" />'
        '<span class="whitespace-nowrap">Enforce</span></label></div></div>'
    )
    content = _replace_once(content, old_stt_wrap, new_stt_wrap, "_sttWrap layout + shared LLM pill")

    # 3. G4 signals & explicit Load + Start/Stop lifecycle + STT/TTS cascading state
    old_g4_sig = (
        '_ttsLocal=u(_sttNorm(c()?.audio?.tts?.language)),_ttsEnforce=u(Boolean(c()?.audio?.tts?.enforceLanguage)),'
    )
    new_g4_sig = (
        '_ttsPresetLocal=u(window.__owuiNormTtsId(c()?.audio?.tts?.gatewayPreset)),'
        '_ttsEngineLocal=u(window.__owuiNormTtsEng(c()?.audio?.tts?.gatewayEngine)),'
        '_ttsLocal=u(_sttNorm(c()?.audio?.tts?.language)),'
        '_ttsVoiceLocal=u(window.__owuiNormTtsId(c()?.audio?.tts?.gatewayVoice)),'
        '_ttsSpeedLocal=u(window.__owuiNormTtsNum(c()?.audio?.tts?.gatewaySpeed,0.25,4)),'
        '_ttsPitchLocal=u(window.__owuiNormTtsNum(c()?.audio?.tts?.gatewayPitch,0.5,2)),'
        '_ttsTuneCombo=u(""),'
        '_ttsEnforce=u(Boolean(c()?.audio?.tts?.enforceLanguage)),'
        '_voiceRunning=u(!1),_acSusp=u(!1),_llmChecking=u(!0),_llmReady=u(!1),_llmLoading=u(!1),_llmStatusText=u("Checking active model..."),_llmErr=u(""),_llmSel=u(""),_activeLlm=u(""),_llmEpBox={v:0},_stdSttBox={v:null},'
        '_syncAcSusp=()=>{const s0=Boolean(_e&&_e.state==="suspended");if(e(_acSusp)!==s0)r(_acSusp,s0);return s0},'
        '_unlockStdAudioCtx=()=>{try{const _AC=window.AudioContext||window.webkitAudioContext;if(!_AC)return null;if(!_e||_e.state==="closed"){_e=new _AC;try{_e.onstatechange=()=>{_syncAcSusp()}}catch{}}if(_e.state==="suspended")_e.resume().then(()=>_syncAcSusp()).catch(()=>{});_syncAcSusp();return _e}catch{return null}},'
        '_onStdGesture=()=>{try{if(!e(_voiceRunning))return;_e&&_e.state==="suspended"&&_e.resume().then(()=>_syncAcSusp()).catch(()=>{});ae&&ae.state==="suspended"&&ae.resume().catch(()=>{})}catch{}},'
        '_bindStdGesture=on=>{try{if(typeof document==="undefined")return;document.removeEventListener("pointerdown",_onStdGesture,!0);document.removeEventListener("keydown",_onStdGesture,!0);if(on){document.addEventListener("pointerdown",_onStdGesture,!0);document.addEventListener("keydown",_onStdGesture,!0)}}catch{}},'
        '_abortStartCleanup=async()=>{if(!e(_voiceRunning)){_bindStdGesture(!1);r(_acSusp,!1);try{await Ue()}catch{}}},'
        '_abortStdStt=()=>{if(_stdSttBox.v){try{_stdSttBox.v.abort(new Error("Voice stopped"))}catch{}_stdSttBox.v=null}},'
        '_initStdVoice=async()=>{const myEp=++_llmEpBox.v;_abortStdStt();r(_voiceRunning,!1);r(_acSusp,!1);_bindStdGesture(!1);r(_llmErr,"");r(_llmChecking,!0);r(_llmLoading,!1);r(_llmStatusText,"Checking active model...");'
        'window.__owuiApplyVoiceLockDom?.(!1);try{await $a()}catch{}'
        'try{const st0=await window.__owuiCheckVoiceLlm("","standard");if(myEp!==_llmEpBox.v||!d()||e(xe))return;'
        'if(window.__owuiIsLegacyLlmSnap?.(st0)){r(_activeLlm,"");r(_llmReady,!0);r(_llmSel,"");r(_llmStatusText,"");r(_llmChecking,!1);return}'
        'const actId=window.__owuiGetActiveEligibleId(st0);r(_activeLlm,actId);r(_llmReady,Boolean(actId));'
        'const elList=Array.isArray(st0?.eligible_models)?st0.eligible_models:[];'
        'if(actId){r(_llmSel,actId);window.dispatchEvent(new CustomEvent("owui:voice-select-llm",{detail:{modelId:actId}}));r(_llmStatusText,"")}'
        'else{const curChat=String(W()||"").trim();const mChat=curChat&&elList.find(m0=>String(m0.id||"").toLowerCase()===curChat.toLowerCase());'
        'r(_llmSel,mChat?mChat.id:"");r(_llmStatusText,st0?.progress?.message||"Select a model and click Start")}'
        'r(_llmChecking,!1)}catch(err){if(myEp!==_llmEpBox.v||!d()||e(xe))return;'
        'const msg=String(err?.message||err||"Failed checking voice models");r(_llmChecking,!1);r(_llmErr,msg);r(_llmStatusText,msg)}},'
        '_toggleStdVoice=async()=>{if(e(_llmLoading)||e(_llmChecking))return;'
        'if(e(_voiceRunning)){++_llmEpBox.v;r(_voiceRunning,!1);r(D,!1);_bindStdGesture(!1);r(_acSusp,!1);window.__owuiApplyVoiceLockDom?.(!1);_abortStdStt();r(z,!1);Ie=!1;_cap.rec=!1;_cap.segs=[];_cap.total=0;Se=[];try{te&&te.state==="recording"&&te.stop()}catch{}r(_srvBusy,!1);r(ee,!1);try{await $e(!0)}catch{}try{await Ue()}catch{}window.__owuiReleaseVoiceSession?.(window.__owuiGetActiveStdVoiceSessionId?.(),"standard");r(_llmStatusText,"");return}'
        'const myEp=++_llmEpBox.v;r(_llmErr,"");r(_llmChecking,!0);r(_llmStatusText,"Verifying active model...");'
        '_unlockStdAudioCtx();_bindStdGesture(!0);'
        'try{const st0=await window.__owuiCheckVoiceLlm("","standard");if(myEp!==_llmEpBox.v||!d()||e(xe)){await _abortStartCleanup();return}'
        'const isLeg=Boolean(window.__owuiIsLegacyLlmSnap?.(st0));'
        'let actId=isLeg?"":window.__owuiGetActiveEligibleId(st0);r(_llmChecking,!1);r(_activeLlm,actId);r(_llmReady,isLeg||Boolean(actId));'
        'const selTgt=String(e(_llmSel)||actId||"").trim();'
        'if(!isLeg&&!selTgt){const msg="Select a conversational model and click Start.";r(_llmErr,msg);r(_llmStatusText,msg);await _abortStartCleanup();Nt.error(msg);return}'
        'let _stdSid="";'
        'if(!isLeg&&selTgt){'
        '_stdSid=`std-${Date.now().toString(36)}_${Math.random().toString(36).slice(2,8)}`;'
        'window.__owuiSetActiveStdVoiceSessionId?.(_stdSid);'
        'const _sameLlm=Boolean(actId&&selTgt.toLowerCase()===actId.toLowerCase());'
        'const _useNatOut=Boolean(window.__owuiModelSupportsRawAudioOutput?.(selTgt,st0)&&window.__owuiIsNativeAudioOutEnabled?.());'
        'const _selTtsEng=window.__owuiNormTtsEng(e(_ttsEngineLocal)??c()?.audio?.tts?.gatewayEngine);'
        'r(_llmLoading,!0);r(_llmStatusText,_sameLlm?`Preparing voice session for ${selTgt}...`:`Loading ${selTgt}...`);'
        'try{const readySn=await window.__owuiEnsureVoiceLlmReady("standard",selTgt,sn=>{'
        'if(myEp!==_llmEpBox.v||!d()||e(xe))return;'
        'const actN=window.__owuiGetActiveEligibleId(sn);if(actN)r(_activeLlm,actN);'
        'r(_llmStatusText,sn?.progress?.message||(sn?.status==="switching"?`Switching to ${sn?.selected_model||selTgt}...`:(_sameLlm?(_useNatOut?`Preparing voice session for ${selTgt}...`:`Preparing voice TTS/STT for ${selTgt}...`):`Loading ${sn?.selected_model||selTgt}...`)))'
        '},()=>myEp!==_llmEpBox.v||!d()||e(xe),{forcePrepare:!0,sessionId:_stdSid,ttsVram:Boolean(!_useNatOut&&window.__owuiGetVoiceTtsVramEnabled?.()),sttVram:Boolean(window.__owuiGetVoiceSttVramEnabled?.()),ttsEngine:_useNatOut?"native_audio":(_selTtsEng||void 0),sttModel:_effSttModel()||void 0,timeoutMs:24e4});'
        'if(myEp!==_llmEpBox.v||!d()||e(xe)||!readySn){r(_llmLoading,!1);window.__owuiReleaseVoiceSession?.(_stdSid,"standard");await _abortStartCleanup();return}'
        'actId=String(window.__owuiGetActiveEligibleId(readySn)||readySn.active_model||readySn.selected_model||selTgt).trim();'
        'r(_activeLlm,actId);r(_llmSel,actId);r(_llmReady,Boolean(actId));r(_llmLoading,!1)}'
        'catch(lErr){if(lErr?.status!==409)window.__owuiReleaseVoiceSession?.(_stdSid,"standard");else if(window.__owuiGetActiveStdVoiceSessionId?.()===_stdSid)window.__owuiSetActiveStdVoiceSessionId?.("");if(myEp!==_llmEpBox.v||!d()||e(xe)){await _abortStartCleanup();return}r(_llmLoading,!1);const msg=String(lErr?.message||lErr||"Model failed to load");r(_llmErr,msg);r(_llmStatusText,msg);await _abortStartCleanup();Nt.error(msg);return}}'
        'if(actId){r(_llmSel,actId);window.dispatchEvent(new CustomEvent("owui:voice-select-llm",{detail:{modelId:actId}}))}'
        'r(_llmErr,"");r(_llmStatusText,"");r(_voiceRunning,!0);window.__owuiApplyVoiceLockDom?.(Boolean(window.__owuiShouldLockVoiceControls?.(!0)));'
        'await lt();if(myEp!==_llmEpBox.v||!d()||e(xe)){r(_voiceRunning,!1);window.__owuiApplyVoiceLockDom?.(!1);window.__owuiReleaseVoiceSession?.(_stdSid,"standard");await _abortStartCleanup();return}'
        'if(!q){r(_voiceRunning,!1);window.__owuiApplyVoiceLockDom?.(!1);window.__owuiReleaseVoiceSession?.(_stdSid,"standard");await _abortStartCleanup()}'
        '}catch(err){if(err?.status!==409)window.__owuiReleaseVoiceSession?.(window.__owuiGetActiveStdVoiceSessionId?.(),"standard");else window.__owuiSetActiveStdVoiceSessionId?.("");r(_voiceRunning,!1);window.__owuiApplyVoiceLockDom?.(!1);await _abortStartCleanup();if(myEp!==_llmEpBox.v||!d()||e(xe))return;'
        'r(_llmChecking,!1);const msg=String(err?.message||err||"Could not start listening");r(_llmErr,msg);Nt.error(msg)}},'
    )
    content = _replace_once(content, old_g4_sig, new_g4_sig, "G4 explicit Load + Start/Stop lifecycle")

    # 3b. G4 STT model/lang cascade, TTS preset/engine/lang/voice cascade, watchers, and Standard /speech payload
    old_g4_setters = (
        '_setSttModel=async v=>{const next=String(v||"").trim();r(_sttModelLocal,next);me()?.setSttModel?.(next);await _persistAudio({stt:{whisperModel:next}})},'
        '_setSttLang=async v=>{const next=_sttNorm(v);r(_sttLocal,next);me()?.setSttLanguage?.(next||"auto",next?Boolean(e(_sttEnforce)):!1);if(typeof window<"u")window.__owuiSyncCoachLangFromStt?.(next);await _persistAudio({stt:{language:next}})},'
        '_setSttEnforce=async v0=>{const chk=Boolean(v0);r(_sttEnforce,chk);const sl=_sttNorm(e(_sttLocal));me()?.setSttLanguage?.(sl||"auto",sl?chk:!1);await _persistAudio({stt:{enforceLanguage:chk}})},'
        '_setTtsLang=async v=>{const next=_sttNorm(v);r(_ttsLocal,next);me()?.setTtsLanguage?.(next||"auto",next?Boolean(e(_ttsEnforce)):!1);await _persistAudio({tts:{language:next}})},'
        '_setTtsEnforce=async v0=>{const chk=Boolean(v0);r(_ttsEnforce,chk);const tl=_sttNorm(e(_ttsLocal));me()?.setTtsLanguage?.(tl||"auto",tl?chk:!1);await _persistAudio({tts:{enforceLanguage:chk}})},'
        '_syncSttTtsLang=async()=>{const sL=_sttNorm(e(_sttLocal)),tL=_sttNorm(e(_ttsLocal));if(sL){await _setTtsLang(sL)}else if(tL){await _setSttLang(tL)}},'
    )
    new_g4_setters = (
        '_setSttModel=async v=>{const next=String(v||"").trim();r(_sttModelLocal,next);me()?.setSttModel?.(next);'
        'const cp=window.__owuiAudioCapsCache,cas=window.__owuiApplySttCascade?.(cp,next,e(_sttLocal),_STT_LANGS);'
        'if(cas?.coerced){r(_sttLocal,cas.nextLang);me()?.setSttLanguage?.(cas.nextLang||"auto",cas.nextLang?Boolean(e(_sttEnforce)):!1);window.__owuiSyncCoachLangFromStt?.(cas.nextLang);await _persistAudio({stt:{whisperModel:next,language:cas.nextLang}})}'
        'else{await _persistAudio({stt:{whisperModel:next}})}},'
        '_setSttLang=async v=>{const next=_sttNorm(v);r(_sttLocal,next);me()?.setSttLanguage?.(next||"auto",next?Boolean(e(_sttEnforce)):!1);if(typeof window<"u")window.__owuiSyncCoachLangFromStt?.(next);await _persistAudio({stt:{language:next}})},'
        '_setSttEnforce=async v0=>{const chk=Boolean(v0);r(_sttEnforce,chk);const sl=_sttNorm(e(_sttLocal));me()?.setSttLanguage?.(sl||"auto",sl?chk:!1);await _persistAudio({stt:{enforceLanguage:chk}})},'
        '_updG4Tts=async u0=>{const cp=window.__owuiAudioCapsCache,'
        'tg=u0.target!==void 0?window.__owuiParseTtsTarget(u0.target):null,'
        'rp=tg?tg.preset:window.__owuiNormTtsId(e(_ttsPresetLocal)),'
        're0=tg?tg.engine:window.__owuiNormTtsEng(e(_ttsEngineLocal)),'
        'rl=_sttNorm(u0.language!==void 0?u0.language:e(_ttsLocal)),'
        'rv=window.__owuiNormTtsId(u0.gatewayVoice!==void 0?u0.gatewayVoice:e(_ttsVoiceLocal));'
        'const cas=window.__owuiGetTtsCascadeMeta(cp,{preset:rp,engine:re0,language:rl,voice:rv},_TTS_LANGS);'
        'const fp=cas.capsLoaded?cas.nextPreset:rp,fe0=cas.capsLoaded?cas.nextEngine:re0,fl=cas.capsLoaded?cas.nextLang:rl,fv=cas.capsLoaded?cas.nextVoice:rv;'
        'const comboChg=Boolean(u0.resetTuning)||tg!==null||u0.language!==void 0||u0.gatewayVoice!==void 0||(cas.capsLoaded&&e(_ttsTuneCombo)!==cas.comboKey);'
        'let fsp=u0.gatewaySpeed!==void 0?window.__owuiNormTtsNum(u0.gatewaySpeed,0.25,4):(comboChg?(cas.allowSpeed?cas.defaultSpeed:null):e(_ttsSpeedLocal));'
        'let fpt=u0.gatewayPitch!==void 0?window.__owuiNormTtsNum(u0.gatewayPitch,0.5,2):(comboChg?(cas.allowPitch?cas.defaultPitch:null):e(_ttsPitchLocal));'
        'if(cas.capsLoaded){if(!cas.allowSpeed)fsp=null;else if(fsp===null)fsp=cas.defaultSpeed;if(!cas.allowPitch)fpt=null;else if(fpt===null)fpt=cas.defaultPitch;r(_ttsTuneCombo,cas.comboKey)}'
        'r(_ttsPresetLocal,fp);r(_ttsEngineLocal,fe0);r(_ttsLocal,fl);r(_ttsVoiceLocal,fv);r(_ttsSpeedLocal,fsp);r(_ttsPitchLocal,fpt);'
        'me()?.setTtsLanguage?.(fl||"auto",fl?Boolean(e(_ttsEnforce)):!1);'
        'await _persistAudio({tts:{gatewayPreset:fp,gatewayEngine:fe0,language:fl,gatewayVoice:fv,gatewaySpeed:fsp,gatewayPitch:fpt}})},'
        '_setTtsTarget=v=>_updG4Tts({target:v}),'
        '_setTtsLang=v=>_updG4Tts({language:v}),'
        '_setTtsVoice=v=>_updG4Tts({gatewayVoice:v}),'
        '_setTtsSpeed=v=>_updG4Tts({gatewaySpeed:v}),'
        '_setTtsPitch=v=>_updG4Tts({gatewayPitch:v}),'
        '_resetTtsTuning=()=>_updG4Tts({resetTuning:!0}),'
        '_setTtsEnforce=async v0=>{const chk=Boolean(v0);r(_ttsEnforce,chk);const tl=_sttNorm(e(_ttsLocal));me()?.setTtsLanguage?.(tl||"auto",tl?chk:!1);await _persistAudio({tts:{enforceLanguage:chk}})},'
        '_syncSttTtsLang=()=>window.__owuiSyncSttToTtsLang(e(_sttLocal),e(_ttsLocal),{preset:e(_ttsPresetLocal),engine:e(_ttsEngineLocal),voice:e(_ttsVoiceLocal)},_TTS_LANGS,_setTtsLang,m=>Nt.error(m)),'
    )
    content = _replace_once(content, old_g4_setters, new_g4_setters, "G4 STT/TTS cascade setters + Sync guard")

    old_g4_tts_watchers = (
        'J(()=>c()?.audio?.tts?.language,()=>{r(_ttsLocal,_sttNorm(c()?.audio?.tts?.language))}),'
        'J(()=>c()?.audio?.tts?.enforceLanguage,()=>{r(_ttsEnforce,Boolean(c()?.audio?.tts?.enforceLanguage))}),'
    )
    new_g4_tts_watchers = (
        'J(()=>c()?.audio?.tts?.gatewayPreset,()=>{r(_ttsPresetLocal,window.__owuiNormTtsId(c()?.audio?.tts?.gatewayPreset))}),'
        'J(()=>c()?.audio?.tts?.gatewayEngine,()=>{r(_ttsEngineLocal,window.__owuiNormTtsEng(c()?.audio?.tts?.gatewayEngine))}),'
        'J(()=>c()?.audio?.tts?.language,()=>{r(_ttsLocal,_sttNorm(c()?.audio?.tts?.language))}),'
        'J(()=>c()?.audio?.tts?.gatewayVoice,()=>{r(_ttsVoiceLocal,window.__owuiNormTtsId(c()?.audio?.tts?.gatewayVoice))}),'
        'J(()=>c()?.audio?.tts?.gatewaySpeed,()=>{const s0=window.__owuiNormTtsNum(c()?.audio?.tts?.gatewaySpeed,0.25,4);if(s0!==null)r(_ttsSpeedLocal,s0)}),'
        'J(()=>c()?.audio?.tts?.gatewayPitch,()=>{const p0=window.__owuiNormTtsNum(c()?.audio?.tts?.gatewayPitch,0.5,2);if(p0!==null)r(_ttsPitchLocal,p0)}),'
        'J(()=>c()?.audio?.tts?.enforceLanguage,()=>{r(_ttsEnforce,Boolean(c()?.audio?.tts?.enforceLanguage))}),'
    )
    content = _replace_once(content, old_g4_tts_watchers, new_g4_tts_watchers, "G4 TTS gatewayPreset/Engine/Voice watchers")

    old_g4_speech_once = (
        'const _ttsExp=_sttNorm(e(_ttsLocal)??c()?.audio?.tts?.language),_coachTtsLang=typeof window<"u"?window.__owuiGetCoachTtsLanguage?.():null,_ttsLang=_ttsExp||_coachTtsLang||"",_ttsEnf=Boolean(_ttsExp&&(e(_ttsEnforce)??c()?.audio?.tts?.enforceLanguage));'
        'const res=await fetch(`${B0}/speech`,{method:"POST",headers:{Authorization:`Bearer ${localStorage.token}`,"Content-Type":"application/json"},body:JSON.stringify({input:text,voice:Te(),...(_ttsLang?{language:_ttsLang}:{}),...(_ttsLang&&_ttsEnf?{enforce_language:!0}:{})}),signal:sig});'
    )
    new_g4_speech_once = (
        'const _ttsExp=_sttNorm(e(_ttsLocal)??c()?.audio?.tts?.language),'
        '_ttsPreset=window.__owuiNormTtsId(e(_ttsPresetLocal)??c()?.audio?.tts?.gatewayPreset),'
        '_ttsEng=window.__owuiNormTtsEng(e(_ttsEngineLocal)??c()?.audio?.tts?.gatewayEngine),'
        '_ttsVoice=window.__owuiNormTtsId(e(_ttsVoiceLocal)??c()?.audio?.tts?.gatewayVoice),'
        '_ttsSpeed=window.__owuiNormTtsNum(e(_ttsSpeedLocal)??c()?.audio?.tts?.gatewaySpeed,0.25,4),'
        '_ttsPitch=window.__owuiNormTtsNum(e(_ttsPitchLocal)??c()?.audio?.tts?.gatewayPitch,0.5,2),'
        '_coachTtsLang=typeof window<"u"?window.__owuiGetCoachTtsLanguage?.():null,'
        '_ttsLang=_ttsExp||_coachTtsLang||"",'
        '_ttsEnf=Boolean(_ttsExp&&(e(_ttsEnforce)??c()?.audio?.tts?.enforceLanguage)),'
        '_reqVoice=_ttsVoice||((_ttsPreset||_ttsEng||(_ttsLang&&_ttsLang!=="en"))?"auto":Te()),'
        '_vSid=window.__owuiGetActiveStdVoiceSessionId?.()||"",_vCid=window.__owuiGetVoiceClientId?.()||"";'
        'const res=await fetch(`${B0}/speech`,{method:"POST",headers:{Authorization:`Bearer ${localStorage.token}`,"Content-Type":"application/json",...(_vSid?{"X-Voice-Session-ID":_vSid,"X-Voice-Mode":"true"}:{}),...(_vCid?{"X-Voice-Client-ID":_vCid}:{})},'
        'body:JSON.stringify({input:text,voice:_reqVoice,...(_ttsPreset?{model:_ttsPreset}:{}),...(_ttsEng?{engine:_ttsEng}:{}),...(_ttsLang?{language:_ttsLang}:{}),...(_ttsLang&&_ttsEnf?{enforce_language:!0}:{}),...(_ttsSpeed!==null?{speed:_ttsSpeed}:{}),...(_ttsPitch!==null?{pitch:_ttsPitch}:{})}),signal:sig});'
    )
    content = _replace_once(content, old_g4_speech_once, new_g4_speech_once, "G4 _ttsSynthesizeOnce forwards preset/engine/language/voice")

    # 4. Replace initial G4 mic auto-start `lt()` with `_initStdVoice()`, guard Mute & cleanup
    old_g4_ys = 'return lt(),j().addEventListener("chat:start",ye)'
    new_g4_ys = (
        'window.__owuiOnVoicePageHide=ev=>{const _pSid=window.__owuiGetActiveStdVoiceSessionId?.()||"";'
        'if(ev?.persisted){++_llmEpBox.v;r(_voiceRunning,!1);r(D,!1);_bindStdGesture?.(!1);_abortStdStt?.();try{te&&te.state==="recording"&&te.stop()}catch{}r(_srvBusy,!1);r(ee,!1);try{$e?.(!0)}catch{}try{Ue?.()}catch{}}'
        '_pSid&&window.__owuiReleaseVoiceSession?.(_pSid,"standard",!0)};'
        'window.__owuiOnVoicePageShow=ev=>{if(ev?.persisted)_initStdVoice?.()};'
        'window.addEventListener("pagehide",window.__owuiOnVoicePageHide);'
        'window.addEventListener("pageshow",window.__owuiOnVoicePageShow);'
        'return _initStdVoice(),j().addEventListener("chat:start",ye)'
    )
    content = _replace_once(content, old_g4_ys, new_g4_ys, "G4 initStdVoice in Ys without auto-listening")

    old_g4_nt_ht = (
        'nt=()=>{if(me())return me().mute();r(D,!e(D)),e(D)&&e(z)&&(r(z,!1),Ie=!1,Se=[],te&&te.state==="recording"&&te.stop())};'
        'let gt=u(!1);const ht=vt=>{if(vt.key==="m"||vt.key==="M"){const xt=vt.target;xt.tagName!=="INPUT"&&xt.tagName!=="TEXTAREA"&&!xt.isContentEditable&&(vt.preventDefault(),nt())}};'
    )
    new_g4_nt_ht = (
        'nt=()=>{if(me())return me().mute();if(!e(_voiceRunning))return;'
        'const _nextMute=!e(D);'
        'if(_nextMute){const _wasRec=Boolean(e(z)||(te&&te.state==="recording"));'
        'if(_wasRec){r(z,!1);Ie=!0;r(D,!0);te&&te.state==="recording"&&te.stop()}else{r(D,!0);_cap.preN=0;_cap.preW=0;_cap.mrPre=[]}}'
        'else{r(D,!1)}};'
        'const ht=vt=>{if(vt.key==="m"||vt.key==="M"){if(!me()&&!e(_voiceRunning))return;const xt=vt.target;xt.tagName!=="INPUT"&&xt.tagName!=="TEXTAREA"&&!xt.isContentEditable&&(vt.preventDefault(),nt())}};'
    )
    content = _replace_once(content, old_g4_nt_ht, new_g4_nt_ht, "G4 guard Mute & M hotkey when stopped")

    old_g4_gn = 'gn(async()=>{_auClr();window.__cleanupSpeechCoachUI?.();'
    new_g4_gn = 'gn(async()=>{_auClr();window.__owuiApplyVoiceLockDom?.(!1);window.__cleanupSpeechCoachUI?.();'
    content = _replace_once(content, old_g4_gn, new_g4_gn, "G4 unlock controls on unmount")

    old_g4_mute_btn = 'y(wa,"aria-label",qa)},[()=>(e(D),E(),t(()=>e(D)?E().t("Unmute"):E().t("Mute")))]),S("click",wa,nt)'
    new_g4_mute_btn = 'wa.disabled=!me()&&!e(_voiceRunning),wa.classList.toggle("opacity-50",Boolean(wa.disabled)),wa.classList.toggle("cursor-not-allowed",Boolean(wa.disabled)),y(wa,"aria-label",qa)},[()=>(e(D),E(),t(()=>e(D)?E().t("Unmute"):E().t("Mute")))]),S("click",wa,nt)'
    content = _replace_once(content, old_g4_mute_btn, new_g4_mute_btn, "G4 disable mute button when stopped")

    # 5. Wire G4 `_sttRender` to `call-llm-model`, `call-llm-load`, `call-voice-toggle`, STT/TTS cascade, and lock STT/TTS/Coach when running
    old_g4_render_block = (
        'var _sttRender=ot=>{var bt=_sttWrap(),'
        '_sel=bt.querySelector(\'[data-testid="call-stt-language"]\'),'
        '_mSel=bt.querySelector(\'[data-testid="call-stt-model"]\'),'
        '_sttCb=bt.querySelector(\'[data-testid="call-stt-enforce"]\'),'
        '_sttCbW=bt.querySelector(\'[data-testid="call-stt-enforce-wrap"]\'),'
        '_syncBtn=bt.querySelector(\'[data-testid="call-lang-sync"]\'),'
        '_tSel=bt.querySelector(\'[data-testid="call-tts-language"]\'),'
        '_ttsCb=bt.querySelector(\'[data-testid="call-tts-enforce"]\'),'
        '_ttsCbW=bt.querySelector(\'[data-testid="call-tts-enforce-wrap"]\'),'
        '_capBox=bt.querySelector(\'[data-testid="call-live-captions"]\'),'
        '_capREl=bt.querySelector(\'[data-testid="call-caption-role"]\'),'
        '_capTEl=bt.querySelector(\'[data-testid="call-caption-text"]\');'
        'const _applyG4Caps=cp=>{const lv0=_sttNorm(e(_sttLocal)),tl0=_sttNorm(e(_ttsLocal)),mv0=_effSttModel(cp);'
        'window.__owuiFillLangSelect(_sel,cp?.stt_languages,lv0,_STT_LANGS);'
        'window.__owuiFillLangSelect(_tSel,cp?.tts_languages,tl0,_TTS_LANGS);'
        'window.__owuiFillModelSelect(_mSel,cp,mv0)};'
        '_applyG4Caps(window.__owuiAudioCapsCache);window.__owuiGetAudioCaps().then(cp=>{cp&&_applyG4Caps(cp)});'
        '_sel&&S("change",_sel,()=>{_setSttLang(_sel.value)});'
        '_mSel&&S("change",_mSel,()=>{_setSttModel(_mSel.value)});'
        '_sttCb&&S("change",_sttCb,()=>{_setSttEnforce(_sttCb.checked)});'
        '_tSel&&S("change",_tSel,()=>{_setTtsLang(_tSel.value)});'
        '_ttsCb&&S("change",_ttsCb,()=>{_setTtsEnforce(_ttsCb.checked)});'
        '_syncBtn&&S("click",_syncBtn,()=>{_syncSttTtsLang()});'
        'f(()=>{const lv=_sttNorm(e(_sttLocal)),tl=_sttNorm(e(_ttsLocal)),mv=_effSttModel(),se=Boolean(e(_sttEnforce)),te0=Boolean(e(_ttsEnforce)),cr=e(_capRole),ct0=e(_capText);'
        'if(_sel&&_sel.value!==lv)_sel.value=lv;if(_mSel&&_mSel.value!==mv)_mSel.value=mv;'
        'if(_sttCb){_sttCb.checked=se;_sttCb.disabled=!lv;_sttCbW&&(_sttCbW.classList.toggle("opacity-40",!lv),_sttCbW.classList.toggle("cursor-not-allowed",!lv))}'
        'if(_tSel&&_tSel.value!==tl)_tSel.value=tl;'
        'if(_ttsCb){_ttsCb.checked=te0;_ttsCb.disabled=!tl;_ttsCbW&&(_ttsCbW.classList.toggle("opacity-40",!tl),_ttsCbW.classList.toggle("cursor-not-allowed",!tl))}'
        'if(_capBox){_capBox.classList.toggle("hidden",!ct0);if(_capREl){'
    )
    new_g4_render_block = (
        'var _sttRender=ot=>{var bt=_sttWrap(),'
        '_llmSelWrap=bt.querySelector(\'[data-testid="call-llm-select-wrap"]\'),'
        '_llmSelEl=bt.querySelector(\'[data-testid="call-llm-model"]\'),'
        '_voiceToggleBtn=bt.querySelector(\'[data-testid="call-voice-toggle"]\'),'
        '_lockWrap=bt.querySelector(\'[data-testid="call-lock-controls-wrap"]\'),'
        '_lockCb=bt.querySelector(\'[data-testid="call-lock-controls"]\'),'
        '_nativeInWrap=bt.querySelector(\'[data-testid="call-native-audio-in-wrap"]\'),'
        '_nativeInCb=bt.querySelector(\'[data-testid="call-native-audio-in"]\'),'
        '_nativeOutWrap=bt.querySelector(\'[data-testid="call-native-audio-out-wrap"]\'),'
        '_nativeOutCb=bt.querySelector(\'[data-testid="call-native-audio-out"]\'),'
        '_ttsVramWrap=bt.querySelector(\'[data-testid="call-tts-vram-wrap"]\'),'
        '_ttsVramCb=bt.querySelector(\'[data-testid="call-tts-vram"]\'),'
        '_sttVramWrap=bt.querySelector(\'[data-testid="call-stt-vram-wrap"]\'),'
        '_sttVramCb=bt.querySelector(\'[data-testid="call-stt-vram"]\'),'
        '_lockControls=u(Boolean(window.__owuiGetVoiceControlsLockEnabled?.())),'
        '_nativeAudioInWf=u(Boolean(window.__owuiIsNativeAudioInEnabled?.())),'
        '_nativeAudioOutWf=u(Boolean(window.__owuiIsNativeAudioOutEnabled?.())),'
        '_sttPill=bt.querySelector(\'[data-testid="call-stt-pill"]\'),'
        '_ttsPill=bt.querySelector(\'[data-testid="call-tts-pill"]\'),'
        '_sel=bt.querySelector(\'[data-testid="call-stt-language"]\'),'
        '_mSel=bt.querySelector(\'[data-testid="call-stt-model"]\'),'
        '_sttCb=bt.querySelector(\'[data-testid="call-stt-enforce"]\'),'
        '_sttCbW=bt.querySelector(\'[data-testid="call-stt-enforce-wrap"]\'),'
        '_syncBtn=bt.querySelector(\'[data-testid="call-lang-sync"]\'),'
        '_teSel=bt.querySelector(\'[data-testid="call-tts-engine"]\'),'
        '_tSel=bt.querySelector(\'[data-testid="call-tts-language"]\'),'
        '_tvSel=bt.querySelector(\'[data-testid="call-tts-voice"]\'),'
        '_tspW=bt.querySelector(\'[data-testid="call-tts-speed-wrap"]\'),_tspEl=bt.querySelector(\'[data-testid="call-tts-speed"]\'),_tspV=bt.querySelector(\'[data-testid="call-tts-speed-val"]\'),'
        '_tptW=bt.querySelector(\'[data-testid="call-tts-pitch-wrap"]\'),_tptEl=bt.querySelector(\'[data-testid="call-tts-pitch"]\'),_tptV=bt.querySelector(\'[data-testid="call-tts-pitch-val"]\'),'
        '_tResetBtn=bt.querySelector(\'[data-testid="call-tts-tune-reset"]\'),'
        '_ttsCb=bt.querySelector(\'[data-testid="call-tts-enforce"]\'),'
        '_ttsCbW=bt.querySelector(\'[data-testid="call-tts-enforce-wrap"]\'),'
        '_capBox=bt.querySelector(\'[data-testid="call-live-captions"]\'),'
        '_capREl=bt.querySelector(\'[data-testid="call-caption-role"]\'),'
        '_capTEl=bt.querySelector(\'[data-testid="call-caption-text"]\'),_g4CapSt={};'
        'const _renderG4Opts=(cp,persistCoerce)=>{'
        'window.__owuiSyncVoiceFeatureDom?.({sttPill:_sttPill,ttsPill:_ttsPill,syncBtn:_syncBtn,lockWrap:_lockWrap},cp,!1);'
        'const mv0=_effSttModel(cp),sCas=window.__owuiApplySttCascade(cp,mv0,e(_sttLocal),_STT_LANGS);'
        'window.__owuiFillModelSelect(_mSel,cp,mv0);'
        'window.__owuiFillFilteredSelect(_sel,sCas.rows,sCas.nextLang);'
        'window.__owuiSyncCoachLangFromStt?.(sCas.nextLang);'
        'const tCas=window.__owuiGetTtsCascadeMeta(cp,{preset:e(_ttsPresetLocal),engine:e(_ttsEngineLocal),language:e(_ttsLocal),voice:e(_ttsVoiceLocal)},_TTS_LANGS);'
        'window.__owuiFillGroupedSelect(_teSel,tCas.targetTopRows,tCas.targetGroups,tCas.nextTarget);'
        'window.__owuiFillFilteredSelect(_tSel,tCas.langRows,tCas.nextLang);'
        'window.__owuiFillFilteredSelect(_tvSel,tCas.voiceRows,tCas.nextVoice);'
        'if(tCas.capsLoaded&&e(_ttsTuneCombo)!==tCas.comboKey){'
        'r(_ttsTuneCombo,tCas.comboKey);'
        'const nSp=tCas.allowSpeed?tCas.defaultSpeed:null,nPt=tCas.allowPitch?tCas.defaultPitch:null;'
        'r(_ttsSpeedLocal,nSp);r(_ttsPitchLocal,nPt)}'
        'window.__owuiSyncTtsTuningUi?.({spWrap:_tspW,spEl:_tspEl,spVal:_tspV,ptWrap:_tptW,ptEl:_tptEl,ptVal:_tptV,tuneReset:_tResetBtn},tCas,e(_ttsSpeedLocal),e(_ttsPitchLocal));'
        'if(persistCoerce&&cp&&d()&&!e(xe)&&!e(_voiceRunning)){'
        'if(sCas.coerced){r(_sttLocal,sCas.nextLang);window.__owuiSyncCoachLangFromStt?.(sCas.nextLang);_persistAudio({stt:{language:sCas.nextLang}})}'
        'if(tCas.coerced){r(_ttsPresetLocal,tCas.nextPreset);r(_ttsEngineLocal,tCas.nextEngine);r(_ttsLocal,tCas.nextLang);r(_ttsVoiceLocal,tCas.nextVoice);'
        '_persistAudio({tts:{gatewayPreset:tCas.nextPreset,gatewayEngine:tCas.nextEngine,language:tCas.nextLang,gatewayVoice:tCas.nextVoice}})}}};'
        '_renderG4Opts(window.__owuiAudioCapsCache,!1);window.__owuiGetAudioCaps(!0).then(cp=>{cp&&_renderG4Opts(cp,!0)});'
        '_sel&&S("change",_sel,()=>{_setSttLang(_sel.value)});'
        '_mSel&&S("change",_mSel,()=>{_setSttModel(_mSel.value)});'
        '_sttCb&&S("change",_sttCb,()=>{_setSttEnforce(_sttCb.checked)});'
        '_teSel&&S("change",_teSel,()=>{_setTtsTarget(_teSel.value)});'
        '_tSel&&S("change",_tSel,()=>{_setTtsLang(_tSel.value)});'
        '_tvSel&&S("change",_tvSel,()=>{_setTtsVoice(_tvSel.value)});'
        '_tspEl&&S("input",_tspEl,()=>{if(_tspV)_tspV.textContent=`${Number(_tspEl.value).toFixed(2).replace(/\\.00$/,".0").replace(/(\\.[1-9])0$/,"$1")}x`});'
        '_tspEl&&S("change",_tspEl,()=>{_setTtsSpeed(_tspEl.value)});'
        '_tptEl&&S("input",_tptEl,()=>{if(_tptV)_tptV.textContent=`${Number(_tptEl.value).toFixed(2).replace(/\\.00$/,".0").replace(/(\\.[1-9])0$/,"$1")}x`});'
        '_tptEl&&S("change",_tptEl,()=>{_setTtsPitch(_tptEl.value)});'
        '_tResetBtn&&S("click",_tResetBtn,()=>{_resetTtsTuning()});'
        '_ttsCb&&S("change",_ttsCb,()=>{_setTtsEnforce(_ttsCb.checked)});'
        '_syncBtn&&S("click",_syncBtn,()=>{if(e(_voiceRunning)&&e(_lockControls))return;_syncSttTtsLang()});'
        '_lockCb&&S("change",_lockCb,()=>{const nl=Boolean(window.__owuiSetVoiceControlsLockEnabled?.(_lockCb.checked));r(_lockControls,nl)});'
        '_nativeInCb&&S("change",_nativeInCb,()=>{const nn=Boolean(window.__owuiSetNativeAudioInEnabled?.(_nativeInCb.checked));r(_nativeAudioInWf,nn)});'
        '_nativeOutCb&&S("change",_nativeOutCb,()=>{const no=Boolean(window.__owuiSetNativeAudioOutEnabled?.(_nativeOutCb.checked));r(_nativeAudioOutWf,no);_syncG4Ui(window.__owuiVoiceLlmSnap)});'
        '_ttsVramCb&&S("change",_ttsVramCb,()=>{window.__owuiSetVoiceTtsVramEnabled?.(_ttsVramCb.checked)});'
        '_sttVramCb&&S("change",_sttVramCb,()=>{window.__owuiSetVoiceSttVramEnabled?.(_sttVramCb.checked)});'
        '_llmSelEl&&S("change",_llmSelEl,()=>{if(e(_voiceRunning)||e(_llmLoading)||e(_llmChecking))return;const next=String(_llmSelEl.value||"").trim();r(_llmSel,next);r(_llmErr,"");_syncG4Ui(window.__owuiVoiceLlmSnap)});'
        '_voiceToggleBtn&&S("click",_voiceToggleBtn,()=>{_toggleStdVoice()});'
        'const _syncG4Ui=sn=>{window.__owuiSyncVoiceLlmControls({selWrap:_llmSelWrap,selEl:_llmSelEl,toggleBtn:_voiceToggleBtn,lockWrap:_lockWrap,lockCb:_lockCb,nativeInWrap:_nativeInWrap,nativeInCb:_nativeInCb,nativeOutWrap:_nativeOutWrap,nativeOutCb:_nativeOutCb,ttsVramWrap:_ttsVramWrap,ttsVramCb:_ttsVramCb,sttVramWrap:_sttVramWrap,sttVramCb:_sttVramCb},sn,{selectedModel:e(_llmSel),activeModel:e(_activeLlm),checking:e(_llmChecking),loading:e(_llmLoading),listening:e(_voiceRunning),mode:"standard"})};'
        'window.__owuiOnVoiceLlmSnap(sn=>{_syncG4Ui(sn)});'
        'f(()=>{const lv=_sttNorm(e(_sttLocal)),tl=_sttNorm(e(_ttsLocal)),se=Boolean(e(_sttEnforce)),te0=Boolean(e(_ttsEnforce)),lk=Boolean(e(_voiceRunning)&&e(_lockControls));'
        'const _tp=window.__owuiNormTtsId(e(_ttsPresetLocal)??c()?.audio?.tts?.gatewayPreset),'
        '_te=window.__owuiNormTtsEng(e(_ttsEngineLocal)??c()?.audio?.tts?.gatewayEngine),'
        '_tv=window.__owuiNormTtsId(e(_ttsVoiceLocal)??c()?.audio?.tts?.gatewayVoice),'
        '_tsp=window.__owuiNormTtsNum(e(_ttsSpeedLocal)??c()?.audio?.tts?.gatewaySpeed,0.25,4),'
        '_tpt=window.__owuiNormTtsNum(e(_ttsPitchLocal)??c()?.audio?.tts?.gatewayPitch,0.5,2),'
        '_texp=_sttNorm(e(_ttsLocal)??c()?.audio?.tts?.language),'
        '_tlang=_texp||window.__owuiGetCoachTtsLanguage?.()||"",'
        '_tenf=Boolean(_texp&&(e(_ttsEnforce)??c()?.audio?.tts?.enforceLanguage));'
        'window.__owuiActiveTtsCfg={model:_tp||"tts-1",...(_te?{engine:_te}:{}),...(_tlang?{language:_tlang}:{}),...(_tlang&&_tenf?{enforce_language:!0}:{}),...(_tsp!==null?{speed:_tsp}:{}),...(_tpt!==null?{pitch:_tpt}:{}),voice:_tv||((_tp||_te||(_tlang&&_tlang!=="en"))?"auto":Te())};'
        '_syncG4Ui(window.__owuiVoiceLlmSnap);_renderG4Opts(window.__owuiAudioCapsCache,!1);'
        'if(_sttCb)_sttCb.checked=se;if(_ttsCb)_ttsCb.checked=te0;'
        'window.__owuiApplyVoiceLockDom(lk,{sttPill:_sttPill,ttsPill:_ttsPill,sttSel:_sel,sttModel:_mSel,sttCb:_sttCb,sttCbW:_sttCbW,sttLv:Boolean(_sel?.value||lv),ttsEngineSel:_teSel,ttsSel:_tSel,ttsVoiceSel:_tvSel,ttsSpeed:_tspEl,ttsPitch:_tptEl,ttsTuneReset:_tResetBtn,ttsCb:_ttsCb,ttsCbW:_ttsCbW,ttsTl:Boolean(_tSel?.value||tl),syncBtn:_syncBtn,lockCb:_lockCb,nativeInCb:_nativeInCb,nativeOutCb:_nativeOutCb})});'
        'f(()=>{window.__owuiRenderLiveCaptions?.(_capBox,_capREl,_capTEl,e(_capRole),e(_capText),_g4CapSt)});l(ot,bt)}'
    )
    old_g4_render_block_full = old_g4_render_block + '_capREl.textContent=cr==="You"?"You":(cr==="Assistant"?"Speaking":"");_capREl.classList.toggle("text-sky-300",cr==="You");_capREl.classList.toggle("text-emerald-300",cr==="Assistant")}if(_capTEl)_capTEl.textContent=ct0}});l(ot,bt)}'
    content = _replace_once(content, old_g4_render_block_full, new_g4_render_block, "G4 _sttRender STT/TTS cascade + Load/Start/Stop + section locking")

    # 6. Show truthful status in G4 `sa` & retry Load on error tap when stopped
    old_g4_sa = 'sa=ot=>{var bt=cn();f(jt=>g(bt,jt),[()=>(E(),t(()=>E().t("Listening...")))]),l(ot,bt)}'
    new_g4_sa = (
        'sa=ot=>{var bt=cn();f(jt=>g(bt,jt),[()=>(e(_voiceRunning)?(e(_acSusp)?"Mic paused — click or tap to resume":(E(),t(()=>E().t("Listening...")))):(e(_llmStatusText)||(window.__owuiIsLegacyLlmSnap?.(window.__owuiVoiceLlmSnap)?"Click Start":(e(_activeLlm)?"Ready — click Start":"Select a model and click Start"))))]) ,l(ot,bt)}'
    )
    content = _replace_once(content, old_g4_sa, new_g4_sa, "G4 sa status reflects started vs stopped")

    old_g4_ft_click = 'S("click",Ft,()=>{e(fe)&&$e()})'
    new_g4_ft_click = 'S("click",Ft,()=>{if(!e(_voiceRunning)&&e(_llmErr)){_toggleStdVoice();return}e(_voiceRunning)&&e(fe)&&$e()})'
    content = _replace_once(content, old_g4_ft_click, new_g4_ft_click, "G4 Ft click retry Load when stopped")

    # 7. Update t3 status label + Retry + STT/TTS cascading + `_rtMW` + `_livePill` + explicit Load & Start/Stop + lock STT/TTS/Voice when running
    old_t3_setters = (
        '_setRtSttModel=async v0=>{const next=String(v0||"").trim();C()?.setSttModel?.(next);await _persistRt({stt:{whisperModel:next}})},'
        '_setRtStt=async v0=>{const next=_rtN(v0),enf=Boolean(_rtSt()?.audio?.stt?.enforceLanguage);C()?.setSttLanguage?.(next||"auto",next?enf:!1);if(typeof window<"u")window.__owuiSyncCoachLangFromStt?.(next);await _persistRt({stt:{language:next}})},'
        '_setRtSttEnf=async chk=>{const sl=_rtN(_rtSt()?.audio?.stt?.language),ev=Boolean(chk);C()?.setSttLanguage?.(sl||"auto",sl?ev:!1);await _persistRt({stt:{enforceLanguage:ev}})},'
        '_setRtTts=async v0=>{const next=_rtN(v0),enf=Boolean(_rtSt()?.audio?.tts?.enforceLanguage);C()?.setTtsLanguage?.(next||"auto",next?enf:!1);await _persistRt({tts:{language:next}})},'
        '_setRtTtsEnf=async chk=>{const tl=_rtN(_rtSt()?.audio?.tts?.language),ev=Boolean(chk);C()?.setTtsLanguage?.(tl||"auto",tl?ev:!1);await _persistRt({tts:{enforceLanguage:ev}})},'
        '_syncRtLangs=async()=>{const sL=_rtN(_rtSt()?.audio?.stt?.language),tL=_rtN(_rtSt()?.audio?.tts?.language);if(sL){await _setRtTts(sL)}else if(tL){await _setRtStt(tL)}};'
    )
    new_t3_setters = (
        '_setRtSttModel=async v0=>{const next=String(v0||"").trim(),au=_rtSt()?.audio||{},cp=window.__owuiAudioCapsCache;'
        'C()?.setSttModel?.(next);'
        'const cas=window.__owuiApplySttCascade?.(cp,next,au.stt?.language,_rtL);'
        'if(cas?.coerced){C()?.setSttLanguage?.(cas.nextLang||"auto",cas.nextLang?Boolean(au.stt?.enforceLanguage):!1);window.__owuiSyncCoachLangFromStt?.(cas.nextLang);await _persistRt({stt:{whisperModel:next,language:cas.nextLang}})}'
        'else{await _persistRt({stt:{whisperModel:next}})}},'
        '_setRtStt=async v0=>{const next=_rtN(v0),enf=Boolean(_rtSt()?.audio?.stt?.enforceLanguage);C()?.setSttLanguage?.(next||"auto",next?enf:!1);if(typeof window<"u")window.__owuiSyncCoachLangFromStt?.(next);await _persistRt({stt:{language:next}})},'
        '_setRtSttEnf=async chk=>{const sl=_rtN(_rtSt()?.audio?.stt?.language),ev=Boolean(chk);C()?.setSttLanguage?.(sl||"auto",sl?ev:!1);await _persistRt({stt:{enforceLanguage:ev}})};'
        'let _rtTuneCombo="";'
        'const _updRtTts=async u0=>{const au=_rtSt()?.audio||{},t0=au.tts||{},cp=window.__owuiAudioCapsCache,'
        'tg=u0.target!==void 0?window.__owuiParseTtsTarget(u0.target):null,'
        'rp=tg?tg.preset:window.__owuiNormTtsId(t0.gatewayPreset),'
        're0=tg?tg.engine:window.__owuiNormTtsEng(t0.gatewayEngine),'
        'rl=_rtN(u0.language!==void 0?u0.language:t0.language),'
        'rv=window.__owuiNormTtsId(u0.gatewayVoice!==void 0?u0.gatewayVoice:t0.gatewayVoice);'
        'const cas=window.__owuiGetTtsCascadeMeta(cp,{preset:rp,engine:re0,language:rl,voice:rv},_rtL);'
        'const fp=cas.capsLoaded?cas.nextPreset:rp,fe0=cas.capsLoaded?cas.nextEngine:re0,fl=cas.capsLoaded?cas.nextLang:rl,fv=cas.capsLoaded?cas.nextVoice:rv;'
        'const comboChg=Boolean(u0.resetTuning)||tg!==null||u0.language!==void 0||u0.gatewayVoice!==void 0||(cas.capsLoaded&&_rtTuneCombo!==cas.comboKey);'
        'let fsp=u0.gatewaySpeed!==void 0?window.__owuiNormTtsNum(u0.gatewaySpeed,0.25,4):(comboChg?(cas.allowSpeed?cas.defaultSpeed:null):window.__owuiNormTtsNum(t0.gatewaySpeed,0.25,4));'
        'let fpt=u0.gatewayPitch!==void 0?window.__owuiNormTtsNum(u0.gatewayPitch,0.5,2):(comboChg?(cas.allowPitch?cas.defaultPitch:null):window.__owuiNormTtsNum(t0.gatewayPitch,0.5,2));'
        'if(cas.capsLoaded){if(!cas.allowSpeed)fsp=null;else if(fsp===null)fsp=cas.defaultSpeed;if(!cas.allowPitch)fpt=null;else if(fpt===null)fpt=cas.defaultPitch;_rtTuneCombo=cas.comboKey}'
        'if(C()?.setTtsConfig){C().setTtsConfig({tts_preset:fp||"auto",tts_engine:fe0||"auto",tts_voice:fv||"auto",tts_speed:fsp??"auto",tts_pitch:fpt??"auto",language:fl||"auto",enforce:Boolean(fl&&t0.enforceLanguage)})}'
        'else{C()?.setTtsLanguage?.(fl||"auto",fl?Boolean(t0.enforceLanguage):!1)}'
        'await _persistRt({tts:{gatewayPreset:fp,gatewayEngine:fe0,language:fl,gatewayVoice:fv,gatewaySpeed:fsp,gatewayPitch:fpt}})},'
        '_setRtTtsTarget=v0=>_updRtTts({target:v0}),'
        '_setRtTts=v0=>_updRtTts({language:v0}),'
        '_setRtTtsVoice=v0=>_updRtTts({gatewayVoice:v0}),'
        '_setRtTtsSpeed=v0=>_updRtTts({gatewaySpeed:v0}),'
        '_setRtTtsPitch=v0=>_updRtTts({gatewayPitch:v0}),'
        '_resetRtTtsTuning=()=>_updRtTts({resetTuning:!0}),'
        '_setRtTtsEnf=async chk=>{const tl=_rtN(_rtSt()?.audio?.tts?.language),ev=Boolean(chk);C()?.setTtsLanguage?.(tl||"auto",tl?ev:!1);await _persistRt({tts:{enforceLanguage:ev}})},'
        '_syncRtLangs=()=>{const au=_rtSt()?.audio||{},t0=au.tts||{};return window.__owuiSyncSttToTtsLang(au.stt?.language,t0.language,{preset:t0.gatewayPreset,engine:t0.gatewayEngine,voice:t0.gatewayVoice},_rtL,_setRtTts,m=>Nt.error(m))};'
    )
    content = _replace_once(content, old_t3_setters, new_t3_setters, "t3 STT/TTS cascade setters + Sync guard")

    old_t3_tsel = '_tSel=_sttEl.querySelector(\'[data-testid="call-tts-language"]\'),'
    new_t3_tsel = (
        '_teSel=_sttEl.querySelector(\'[data-testid="call-tts-engine"]\'),'
        '_tSel=_sttEl.querySelector(\'[data-testid="call-tts-language"]\'),'
        '_tvSel=_sttEl.querySelector(\'[data-testid="call-tts-voice"]\'),'
        '_tspW=_sttEl.querySelector(\'[data-testid="call-tts-speed-wrap"]\'),_tspEl=_sttEl.querySelector(\'[data-testid="call-tts-speed"]\'),_tspV=_sttEl.querySelector(\'[data-testid="call-tts-speed-val"]\'),'
        '_tptW=_sttEl.querySelector(\'[data-testid="call-tts-pitch-wrap"]\'),_tptEl=_sttEl.querySelector(\'[data-testid="call-tts-pitch"]\'),_tptV=_sttEl.querySelector(\'[data-testid="call-tts-pitch-val"]\'),'
        '_tResetBtn=_sttEl.querySelector(\'[data-testid="call-tts-tune-reset"]\'),'
    )
    content = _replace_once(content, old_t3_tsel, new_t3_tsel, "t3 TTS preset/engine/lang/voice select queries")

    old_t3_status = (
        'br.connecting?d().t("Connecting..."):br.speaking?d().t("Speaking"):br.askUser?.active?"Waiting for your input":br.muted?d().t("Microphone off"):d().t("Listening")'
    )
    new_t3_status = (
        'br.connecting?d().t("Connecting..."):!br.connected?(br.llmChecking?"Checking active model...":br.llmBusy?(br.liveDetail||"Loading model..."):window.__owuiIsLegacyLlmSnap?.(window.__owuiVoiceLlmSnap)?"Click Start":br.activeLlmId?"Ready — click Start":"Select a model and click Start"):br.speaking?d().t("Speaking"):br.askUser?.active?"Waiting for your input":br.muted?d().t("Microphone off"):d().t("Listening")'
    )
    content = _replace_once(content, old_t3_status, new_t3_status, "t3 stopped vs listening status label")

    old_t3_retry = 'S("click",Ne,()=>{const br=C();br.connecting||br.connected||br.reconnecting||br.connect(localStorage.token)})'
    new_t3_retry = 'S("click",Ne,()=>{const br=C();if(br.connecting||br.connected||br.reconnecting||br.llmBusy)return;if(typeof window.__owuiStartRealtimeVoice==="function")window.__owuiStartRealtimeVoice();else br.connect(localStorage.token)})'
    content = _replace_once(content, old_t3_retry, new_t3_retry, "t3 Retry delegates to __owuiStartRealtimeVoice")

    old_t3_rtmw = (
        'const _applyRtCaps=cp=>{const au0=_rtSt()?.audio||{},lv0=_rtN(au0.stt?.language),tl0=_rtN(au0.tts?.language),mv0=_effRtSttModel(cp);'
        'window.__owuiFillLangSelect(_sel,cp?.stt_languages,lv0,_rtL);'
        'window.__owuiFillLangSelect(_tSel,cp?.tts_languages,tl0,_rtL);'
        'window.__owuiFillModelSelect(_mSel,cp,mv0)};'
        '_rtMW&&_rtMW.classList.remove("hidden");'
        'const _applyRtModels=cat=>{if(!_rtMSel||!cat)return;'
    )
    new_t3_rtmw = (
        'const _renderRtOpts=(cp,persistCoerce)=>{'
        'window.__owuiSyncVoiceFeatureDom?.({sttPill:_rtSttPill,ttsPill:_rtTtsPill,syncBtn:_syncBtn,lockWrap:_rtLockWrap},cp,!0);'
        'const au0=_rtSt()?.audio||{},t0=au0.tts||{},mv0=_effRtSttModel(cp);'
        'const sCas=window.__owuiApplySttCascade(cp,mv0,au0.stt?.language,_rtL);'
        'window.__owuiFillModelSelect(_mSel,cp,mv0);'
        'window.__owuiFillFilteredSelect(_sel,sCas.rows,sCas.nextLang);'
        'window.__owuiSyncCoachLangFromStt?.(sCas.nextLang);'
        'const tCas=window.__owuiGetTtsCascadeMeta(cp,{preset:t0.gatewayPreset,engine:t0.gatewayEngine,language:t0.language,voice:t0.gatewayVoice},_rtL);'
        'window.__owuiFillGroupedSelect(_teSel,tCas.targetTopRows,tCas.targetGroups,tCas.nextTarget);'
        'window.__owuiFillFilteredSelect(_tSel,tCas.langRows,tCas.nextLang);'
        'window.__owuiFillFilteredSelect(_tvSel,tCas.voiceRows,tCas.nextVoice);'
        'let curSp=window.__owuiNormTtsNum(t0.gatewaySpeed,0.25,4),curPt=window.__owuiNormTtsNum(t0.gatewayPitch,0.5,2),tuneChg=!1;'
        'if(tCas.capsLoaded&&_rtTuneCombo!==tCas.comboKey){_rtTuneCombo=tCas.comboKey;curSp=tCas.allowSpeed?tCas.defaultSpeed:null;curPt=tCas.allowPitch?tCas.defaultPitch:null;tuneChg=!0}'
        'window.__owuiSyncTtsTuningUi?.({spWrap:_tspW,spEl:_tspEl,spVal:_tspV,ptWrap:_tptW,ptEl:_tptEl,ptVal:_tptV,tuneReset:_tResetBtn},tCas,curSp,curPt);'
        'window.__owuiActiveTtsCfg={model:tCas.nextPreset||"tts-1",...(tCas.nextEngine?{engine:tCas.nextEngine}:{}),...(tCas.nextLang?{language:tCas.nextLang}:{}),...(curSp!==null?{speed:curSp}:{}),...(curPt!==null?{pitch:curPt}:{}),voice:tCas.nextVoice||((tCas.nextPreset||tCas.nextEngine||(tCas.nextLang&&tCas.nextLang!=="en"))?"auto":"alloy")};'
        'const br0=C(),live0=Boolean(br0?.connected||br0?.connecting||br0?.reconnecting);'
        'if(persistCoerce&&cp&&!live0){'
        'if(sCas.coerced){window.__owuiSyncCoachLangFromStt?.(sCas.nextLang);_persistRt({stt:{language:sCas.nextLang}})}'
        'if(tCas.coerced||tuneChg){_persistRt({tts:{gatewayPreset:tCas.nextPreset,gatewayEngine:tCas.nextEngine,language:tCas.nextLang,gatewayVoice:tCas.nextVoice,gatewaySpeed:curSp,gatewayPitch:curPt}})}}};'
        'const _applyRtCaps=cp=>_renderRtOpts(cp,!0);'
        'const _rtLlmSelWrap=_sttEl.querySelector(\'[data-testid="call-llm-select-wrap"]\'),'
        '_rtLlmSelEl=_sttEl.querySelector(\'[data-testid="call-llm-model"]\'),'
        '_rtToggleBtn=_sttEl.querySelector(\'[data-testid="call-voice-toggle"]\'),'
        '_rtLockWrap=_sttEl.querySelector(\'[data-testid="call-lock-controls-wrap"]\'),'
        '_rtLockCb=_sttEl.querySelector(\'[data-testid="call-lock-controls"]\'),'
        '_rtNativeInWrap=_sttEl.querySelector(\'[data-testid="call-native-audio-in-wrap"]\'),'
        '_rtNativeInCb=_sttEl.querySelector(\'[data-testid="call-native-audio-in"]\'),'
        '_rtNativeOutWrap=_sttEl.querySelector(\'[data-testid="call-native-audio-out-wrap"]\'),'
        '_rtNativeOutCb=_sttEl.querySelector(\'[data-testid="call-native-audio-out"]\'),'
        '_rtTtsVramWrap=_sttEl.querySelector(\'[data-testid="call-tts-vram-wrap"]\'),'
        '_rtTtsVramCb=_sttEl.querySelector(\'[data-testid="call-tts-vram"]\'),'
        '_rtSttVramWrap=_sttEl.querySelector(\'[data-testid="call-stt-vram-wrap"]\'),'
        '_rtSttVramCb=_sttEl.querySelector(\'[data-testid="call-stt-vram"]\'),'
        '_rtSttPill=_sttEl.querySelector(\'[data-testid="call-stt-pill"]\'),'
        '_rtTtsPill=_sttEl.querySelector(\'[data-testid="call-tts-pill"]\');'
        'const _applyRtLlmDom=sn=>{const br=C();const liveOn=Boolean(br?.connected||br?.connecting||br?.reconnecting);'
        'const actId=String(br?.activeLlmId??window.__owuiGetActiveEligibleId(sn)??"").trim();'
        'const selId=String(br?.selectedLlmId||actId||"").trim();'
        'window.__owuiSyncVoiceLlmControls({selWrap:_rtLlmSelWrap,selEl:_rtLlmSelEl,toggleBtn:_rtToggleBtn,lockWrap:_rtLockWrap,lockCb:_rtLockCb,nativeInWrap:_rtNativeInWrap,nativeInCb:_rtNativeInCb,nativeOutWrap:_rtNativeOutWrap,nativeOutCb:_rtNativeOutCb,ttsVramWrap:_rtTtsVramWrap,ttsVramCb:_rtTtsVramCb,sttVramWrap:_rtSttVramWrap,sttVramCb:_rtSttVramCb},sn,{selectedModel:selId,activeModel:actId,checking:Boolean(br?.llmChecking),loading:Boolean(br?.llmBusy),listening:liveOn,mode:"realtime"})};'
        'let _rtPrevLlmSig="";'
        'window.__owuiOnVoiceLlmSnap(sn=>{_rtPrevLlmSig="";_applyRtLlmDom(sn)});'
        'let _rtPrevCfgSig="";'
        '_rtNativeInCb&&S("change",_rtNativeInCb,()=>{window.__owuiSetNativeAudioInEnabled?.(_rtNativeInCb.checked);_rtPrevLlmSig="";_rtPrevCfgSig="";const br=C();if(br?.connected){const mid=String(br.activeLlmId||br.selectedLlmId||"").trim();br.setAudioInputMode?.(window.__owuiGetRealtimeAudioInputMode?.(mid)||"transcript_only")}});'
        '_rtNativeOutCb&&S("change",_rtNativeOutCb,()=>{window.__owuiSetNativeAudioOutEnabled?.(_rtNativeOutCb.checked);_rtPrevLlmSig="";_rtPrevCfgSig="";const br=C();if(br?.connected){const mid=String(br.activeLlmId||br.selectedLlmId||"").trim();br.setAudioOutputMode?.(window.__owuiGetRealtimeAudioOutputMode?.(mid)||"tts_pipeline")}});'
        '_rtTtsVramCb&&S("change",_rtTtsVramCb,()=>{window.__owuiSetVoiceTtsVramEnabled?.(_rtTtsVramCb.checked);_rtPrevLlmSig="";_applyRtLlmDom(window.__owuiVoiceLlmSnap)});'
        '_rtSttVramCb&&S("change",_rtSttVramCb,()=>{window.__owuiSetVoiceSttVramEnabled?.(_rtSttVramCb.checked);_rtPrevLlmSig="";_applyRtLlmDom(window.__owuiVoiceLlmSnap)});'
        '_rtLlmSelEl&&S("change",_rtLlmSelEl,()=>{const br=C();if(!br||br.connected||br.connecting||br.reconnecting||br.llmBusy||br.llmChecking)return;br.selectedLlmId=String(_rtLlmSelEl.value||"").trim();br.llmErr="";_rtPrevLlmSig="";_applyRtLlmDom(window.__owuiVoiceLlmSnap);br.options.change()});'
        '_rtToggleBtn&&S("click",_rtToggleBtn,()=>{const br=C();const liveOn=Boolean(br?.connected||br?.connecting||br?.reconnecting);if(liveOn){window.__owuiStopRealtimeVoice?.()}else{window.__owuiStartRealtimeVoice?.()}});'
        'const _applyRtModels=cat=>{const hasRt=Boolean(Array.isArray(cat?.models)&&cat.models.some(m=>m&&m.realtime_compatible!==!1)&&cat?.source!=="gateway_unreachable"&&cat?.source!=="unsupported");'
        'window.__owuiSetVisible(_rtMW,hasRt,"inline-flex");if(!hasRt||!_rtMSel||!cat)return;'
    )
    content = _replace_once(content, old_t3_rtmw, new_t3_rtmw, "t3 _applyRtCaps cascade + shared Load + Start/Stop wiring")

    old_t3_livepill = (
        'const _livePill=document.createElement("div");_livePill.setAttribute("data-testid","call-live-state");'
        '_livePill.className="hidden inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-medium bg-base-100/80 dark:bg-base-800/80 text-base-700 dark:text-base-200 mt-1";'
        'D&&D.appendChild(_livePill);J(()=>(h(C())),()=>{const br=C(),ls=br?.liveState||"";'
        'if(_rtMSel)_rtMSel.disabled=Boolean(br?.connecting||br?.connected||br?.reconnecting);'
        'if(_livePill){const meta=window.__owuiLiveStateMeta?window.__owuiLiveStateMeta(ls,br?.liveDetail):{label:ls};'
        'const showPill=Boolean(ls);_livePill.classList.toggle("hidden",!showPill);'
        '_livePill.setAttribute("data-live-state",ls);_livePill.textContent=meta.label||""}});'
    )
    new_t3_livepill = (
        'const _livePill=document.createElement("div");_livePill.setAttribute("data-testid","call-live-state");'
        '_livePill.style.display="none";'
        '_livePill.className="hidden items-center px-2 py-0.5 rounded-full text-[11px] font-medium bg-base-100/80 dark:bg-base-800/80 text-base-700 dark:text-base-200 mt-1";'
        'D&&D.appendChild(_livePill);J(()=>(h(C())),()=>{const br=C(),ls=br?.liveState||"",sn=window.__owuiVoiceLlmSnap;'
        'const llmSig=`${Boolean(br?.connected||br?.connecting||br?.reconnecting)}|${br?.activeLlmId||""}|${br?.selectedLlmId||""}|${Boolean(br?.llmChecking)}|${Boolean(br?.llmBusy)}|${ls}|${br?.liveDetail||""}|${Boolean(window.__owuiIsNativeAudioInEnabled?.())}|${Boolean(window.__owuiIsNativeAudioOutEnabled?.())}|${Boolean(window.__owuiGetVoiceTtsVramEnabled?.())}|${Boolean(window.__owuiGetVoiceSttVramEnabled?.())}|${Boolean(window.__owuiGetVoiceControlsLockEnabled?.())}|${sn?.status||""}|${sn?.active_model||""}`;'
        'if(llmSig!==_rtPrevLlmSig){_rtPrevLlmSig=llmSig;_applyRtLlmDom(sn);'
        'if(_livePill){const meta=window.__owuiLiveStateMeta?window.__owuiLiveStateMeta(ls,br?.liveDetail):{label:ls};'
        'const showPill=Boolean(ls);window.__owuiSetVisible(_livePill,showPill,"inline-flex");'
        '_livePill.setAttribute("data-live-state",ls);_livePill.textContent=meta.label||""}}});'
    )
    content = _replace_once(content, old_t3_livepill, new_t3_livepill, "t3 _livePill visibility fix")

    old_t3_stt_lock = (
        '_applyRtCaps(window.__owuiAudioCapsCache);window.__owuiGetAudioCaps().then(cp=>{cp&&_applyRtCaps(cp)});'
        'S("change",_sel,()=>{_setRtStt(_sel.value)});'
        '_mSel&&S("change",_mSel,()=>{_setRtSttModel(_mSel.value)});'
        '_sttCb&&S("change",_sttCb,()=>{_setRtSttEnf(_sttCb.checked)});'
        '_tSel&&S("change",_tSel,()=>{_setRtTts(_tSel.value)});'
        '_ttsCb&&S("change",_ttsCb,()=>{_setRtTtsEnf(_ttsCb.checked)});'
        '_syncBtn&&S("click",_syncBtn,()=>{_syncRtLangs()});'
        'J(()=>(h(_rtSt()),h(C())),()=>{const br=C(),au=_rtSt()?.audio||{},lv=_rtN(au.stt?.language),tl=_rtN(au.tts?.language),mv=_effRtSttModel(),se=Boolean(au.stt?.enforceLanguage),te0=Boolean(au.tts?.enforceLanguage),cr=br?.captionRole||"",ct0=String(br?.captionText||"").trim();'
        'if(_sel&&_sel.value!==lv)_sel.value=lv;if(_mSel&&_mSel.value!==mv)_mSel.value=mv;'
        'if(_sttCb){_sttCb.checked=se;_sttCb.disabled=!lv;_sttCbW&&(_sttCbW.classList.toggle("opacity-40",!lv),_sttCbW.classList.toggle("cursor-not-allowed",!lv))}'
        'if(_tSel&&_tSel.value!==tl)_tSel.value=tl;'
        'if(_ttsCb){_ttsCb.checked=te0;_ttsCb.disabled=!tl;_ttsCbW&&(_ttsCbW.classList.toggle("opacity-40",!tl),_ttsCbW.classList.toggle("cursor-not-allowed",!tl))}'
    )
    new_t3_stt_lock = (
        '_renderRtOpts(window.__owuiAudioCapsCache,!1);window.__owuiGetAudioCaps(!0).then(cp=>{if(cp){_rtPrevCfgSig="";_renderRtOpts(cp,!0)}});'
        'S("change",_sel,()=>{_setRtStt(_sel.value)});'
        '_mSel&&S("change",_mSel,()=>{_setRtSttModel(_mSel.value)});'
        '_sttCb&&S("change",_sttCb,()=>{_setRtSttEnf(_sttCb.checked)});'
        '_teSel&&S("change",_teSel,()=>{_setRtTtsTarget(_teSel.value)});'
        '_tSel&&S("change",_tSel,()=>{_setRtTts(_tSel.value)});'
        '_tvSel&&S("change",_tvSel,()=>{_setRtTtsVoice(_tvSel.value)});'
        '_tspEl&&S("input",_tspEl,()=>{if(_tspV)_tspV.textContent=`${Number(_tspEl.value).toFixed(2).replace(/\\.00$/,".0").replace(/(\\.[1-9])0$/,"$1")}x`});'
        '_tspEl&&S("change",_tspEl,()=>{_setRtTtsSpeed(_tspEl.value)});'
        '_tptEl&&S("input",_tptEl,()=>{if(_tptV)_tptV.textContent=`${Number(_tptEl.value).toFixed(2).replace(/\\.00$/,".0").replace(/(\\.[1-9])0$/,"$1")}x`});'
        '_tptEl&&S("change",_tptEl,()=>{_setRtTtsPitch(_tptEl.value)});'
        '_tResetBtn&&S("click",_tResetBtn,()=>{_resetRtTtsTuning()});'
        '_ttsCb&&S("change",_ttsCb,()=>{_setRtTtsEnf(_ttsCb.checked)});'
        '_syncBtn&&S("click",_syncBtn,()=>{const br=C(),liveOn=Boolean(br?.connected||br?.connecting||br?.reconnecting);if(liveOn&&window.__owuiGetVoiceControlsLockEnabled?.())return;_syncRtLangs()});'
        'const _applyRtLock=()=>{const br=C(),au=_rtSt()?.audio||{},lv=_rtN(au.stt?.language),tl=_rtN(au.tts?.language),liveOn=Boolean(br?.connected||br?.connecting||br?.reconnecting),lk=Boolean(liveOn&&window.__owuiGetVoiceControlsLockEnabled?.());'
        'window.__owuiApplyVoiceLockDom(lk,{sttPill:_rtSttPill,ttsPill:_rtTtsPill,sttSel:_sel,sttModel:_mSel,sttCb:_sttCb,sttCbW:_sttCbW,sttLv:Boolean(_sel?.value||lv),ttsEngineSel:_teSel,ttsSel:_tSel,ttsVoiceSel:_tvSel,ttsSpeed:_tspEl,ttsPitch:_tptEl,ttsTuneReset:_tResetBtn,ttsCb:_ttsCb,ttsCbW:_ttsCbW,ttsTl:Boolean(_tSel?.value||tl),syncBtn:_syncBtn,rtSel:_rtMSel,rtLive:liveOn,rtBusy:Boolean(br?.llmBusy||br?.llmChecking),lockCb:_rtLockCb,nativeInCb:_rtNativeInCb,nativeOutCb:_rtNativeOutCb})};'
        '_rtLockCb&&S("change",_rtLockCb,()=>{window.__owuiSetVoiceControlsLockEnabled?.(_rtLockCb.checked);_rtPrevCfgSig="";_rtPrevLlmSig="";_applyRtLock()});'
        'J(()=>(h(_rtSt()),h(C())),()=>{const br=C(),au=_rtSt()?.audio||{},se=Boolean(au.stt?.enforceLanguage),te0=Boolean(au.tts?.enforceLanguage),liveOn=Boolean(br?.connected||br?.connecting||br?.reconnecting);'
        'const cfgSig=`${au.stt?.whisperModel||""}|${au.stt?.language||""}|${se}|${au.tts?.gatewayPreset||""}|${au.tts?.gatewayEngine||""}|${au.tts?.language||""}|${au.tts?.gatewayVoice||""}|${au.tts?.gatewaySpeed??""}|${au.tts?.gatewayPitch??""}|${te0}|${liveOn}|${Boolean(br?.llmBusy||br?.llmChecking)}|${Boolean(window.__owuiGetVoiceControlsLockEnabled?.())}|${Boolean(window.__owuiIsNativeAudioInEnabled?.())}|${Boolean(window.__owuiIsNativeAudioOutEnabled?.())}|${window.__owuiAudioCapsCache?1:0}`;'
        'if(cfgSig!==_rtPrevCfgSig){_rtPrevCfgSig=cfgSig;_renderRtOpts(window.__owuiAudioCapsCache,!1);'
        'if(_sttCb)_sttCb.checked=se;if(_ttsCb)_ttsCb.checked=te0;_applyRtLock()}});'
        'let _rtPrevCap="";J(()=>(h(C())),()=>{const br=C(),cr=br?.captionRole||"",ct0=String(br?.captionText||"").trim(),ck=`${cr}\\0${ct0}`;'
    )
    content = _replace_once(content, old_t3_stt_lock, new_t3_stt_lock, "t3 cascade events + lock STT/TTS/Voice/Coach when running")

    # 8. Forward ttsPreset, ttsEngine, ttsVoice through Chat -> C2 -> WebSocket auth + Chat `Br` update listener
    old_chat_ctx = 'sttModel:String(c()?.audio?.stt?.whisperModel||"").trim(),voiceModel:c()?.audio?.realtime?.model||E()?.audio?.realtime?.model,'
    new_chat_ctx = (
        'sttModel:String(c()?.audio?.stt?.whisperModel||"").trim(),'
        'ttsPreset:window.__owuiNormTtsId?.(c()?.audio?.tts?.gatewayPreset)||"",'
        'ttsEngine:window.__owuiNormTtsEng?.(c()?.audio?.tts?.gatewayEngine)||"",'
        'ttsVoice:window.__owuiNormTtsId?.(c()?.audio?.tts?.gatewayVoice)||"",'
        'ttsSpeed:window.__owuiNormTtsNum?.(c()?.audio?.tts?.gatewaySpeed,0.25,4),'
        'ttsPitch:window.__owuiNormTtsNum?.(c()?.audio?.tts?.gatewayPitch,0.5,2),'
        'voiceModel:c()?.audio?.realtime?.model||E()?.audio?.realtime?.model,'
    )
    content = _replace_once(content, old_chat_ctx, new_chat_ctx, "Chat C2 context forwards ttsPreset/ttsEngine/ttsVoice")

    old_c2_setters = 'setSttModel(m0){if(this.connected)this.send({type:"bridge.stt_model",stt_model:String(m0||"")})}'
    new_c2_setters = (
        'setSttModel(m0){if(this.connected)this.send({type:"bridge.stt_model",stt_model:String(m0||"")})}'
        'setTtsConfig(cfg){if(this.connected&&cfg&&typeof cfg==="object")this.send({type:"bridge.tts_config",...cfg})}'
        'setAudioInputMode(m0){if(this.connected)this.send({type:"bridge.audio_input_mode",mode:m0==="raw_audio"?"raw_audio":"transcript_only"})}'
    )
    content = _replace_once(content, old_c2_setters, new_c2_setters, "C2 setTtsConfig + setAudioInputMode")

    old_c2_mute = 'mute(){this.muted=!this.muted,this.muted&&(this.inputLevel=0,this.userSpeaking=!1,this.receivingSpeech="",this.audio?.port.postMessage({type:"pause",paused:!1})),this.stream?.getAudioTracks().forEach(o=>{o.enabled=!this.muted}),this.audio?.port.postMessage({type:"capture",enabled:this.connected&&!this.muted}),this.muted&&(this.send({type:"input_audio_buffer.clear"}),this.flush()),this.options.change()}'
    new_c2_mute = (
        'mute(){this.muted=!this.muted,this.muted&&(this.inputLevel=0,this.userSpeaking=!1,this.receivingSpeech="",this.audio?.port.postMessage({type:"pause",paused:!1})),'
        'this.stream?.getAudioTracks().forEach(o=>{o.enabled=!this.muted}),'
        'this.audio?.port.postMessage({type:"capture",enabled:this.connected&&!this.muted}),'
        'this.muted&&(this.send({type:this.connected?"input_audio_buffer.commit":"input_audio_buffer.clear"}),this.flush()),'
        'this.options.change()}'
    )
    content = _replace_once(content, old_c2_mute, new_c2_mute, "C2 mute commits speech as end-of-turn instead of clearing")

    old_c2_wait = (
        'const readyInfo=await window.__owuiWaitRealtimeModelReady(d.voiceModel,(st,info)=>{a===this.session&&st!=="model_unavailable"&&st!=="load_failed"&&st!=="session_failed"&&this._setLiveState(st,info?.message||"")},()=>a!==this.session||this.manualEnd);'
    )
    new_c2_wait = (
        'const readyInfo=await window.__owuiWaitRealtimeModelReady(d.voiceModel,(st,info)=>{a===this.session&&st!=="model_unavailable"&&st!=="load_failed"&&st!=="session_failed"&&this._setLiveState(st,info?.message||"")},()=>a!==this.session||this.manualEnd,{timeoutMs:24e4});'
    )
    content = _replace_once(content, old_c2_wait, new_c2_wait, "C2 waitRealtimeModelReady 240s timeout")

    old_c2_ctx_open = 'if(this.context=new AudioContext({sampleRate:24e3}),this.context.sampleRate!==24e3||!this.context.audioWorklet)throw new Error("This browser cannot use 24 kHz AudioWorklet audio. Use Standard call mode.");'
    new_c2_ctx_open = (
        'try{this.context=new AudioContext({sampleRate:24e3})}catch{this.context=new AudioContext}'
        'if(!this.context?.audioWorklet)throw new Error("This browser cannot use AudioWorklet audio. Use Standard call mode.");'
    )
    content = _replace_once(content, old_c2_ctx_open, new_c2_ctx_open, "C2 AudioContext allow system sampleRate fallback")

    aw_marker = '",import.meta.url)),a!==this.session)return;'
    old_c2_aw_prefix = 'if(this.stream=c,await this.context.audioWorklet.addModule(new URL("'
    aw_pos = content.find(old_c2_aw_prefix)
    aw_end_pos = content.find(aw_marker, aw_pos) if aw_pos >= 0 else -1
    if aw_pos < 0 or aw_end_pos < 0:
        raise RuntimeError("Could not locate AudioWorklet addModule call in C2.connect")
    orig_worklet_url = content[aw_pos + len(old_c2_aw_prefix):aw_end_pos]
    resamp_js = (
        'class RealtimeAudioProcessor extends AudioWorkletProcessor{'
        'constructor(){super();this.capture=new Float32Array(960);this.captureLength=0;this.enabled=false;this.paused=false;'
        'this.queue=[];this.queued=0;this.received=0;this.playing=false;this.rendered=new Map();this.ended=new Set();'
        'this.ticks=0;this.inputEnergy=0;this.outputEnergy=0;this.levelSamples=0;this.playbackSamples=0;this.clearId=0;'
        'this.inPhase=0;this.prevIn=0;this.hasPrevIn=false;this.outPhase=0;this.curOut=0;this.nextOut=0;this.hasOutPair=false;'
        'this.port.onmessage=({data})=>{'
        'if(data.type==="capture"){this.enabled=data.enabled;this.captureLength=0;this.hasPrevIn=false}'
        'else if(data.type==="pause"){this.paused=data.paused}'
        'else if(data.type==="audio"){this.received+=data.samples.length;this.queue.push({...data,offset:0});this.queued+=data.samples.length}'
        'else if(data.type==="done"){this.ended.add(data.response_id)}'
        'else if(data.type==="clear"){this.clearId=data.id;this.playbackSamples=this.outputEnergy=0;'
        'this.port.postMessage({type:"cleared",id:data.id,rendered:[...this.rendered.values()]});'
        'this.queue=[];this.queued=0;this.playing=false;this.rendered.clear();this.ended.clear();this.outPhase=0;this.hasOutPair=false}'
        '}}'
        '_pop24(){if(!this.queue.length)return null;const ch=this.queue[0],s=ch.samples[ch.offset++];this.queued--;this.playbackSamples++;'
        'const k=ch.item_id+":"+ch.content_index,p=this.rendered.get(k)??{response_id:ch.response_id,item_id:ch.item_id,content_index:ch.content_index,samples:0};'
        'p.samples++;this.rendered.set(k,p);if(ch.offset>=ch.samples.length)this.queue.shift();return s}'
        'process(inputs,outputs){const input=inputs[0]?.[0],output=outputs[0][0],ratio=sampleRate/24000,outStep=24000/sampleRate;'
        'if(this.enabled&&input&&input.length){const pushCap=v=>{this.capture[this.captureLength++]=v;'
        'if(this.captureLength===960){const pcm=new ArrayBuffer(1920),dv=new DataView(pcm);'
        'for(let i=0;i<960;i++){const x=Math.max(-1,Math.min(1,this.capture[i]));dv.setInt16(i*2,x*(x<0?32768:32767),true)}'
        'this.port.postMessage({type:"input",pcm},[pcm]);this.captureLength=0}};'
        'for(let i=0;i<input.length;i++){const cur=input[i];if(!this.hasPrevIn){this.prevIn=cur;this.hasPrevIn=true;this.inPhase=ratio;pushCap(cur);continue}'
        'while(this.inPhase<=1){pushCap(this.prevIn+(cur-this.prevIn)*Math.max(0,this.inPhase));this.inPhase+=ratio}this.inPhase-=1;this.prevIn=cur}}'
        'if(!this.playing&&(this.queued>=1920||this.ended.has(this.queue[0]?.response_id)))this.playing=true;'
        'if(this.playing&&!this.paused){for(let i=0;i<output.length;i++){if(!this.hasOutPair){const a=this._pop24();if(a===null){this.playing=false;break}'
        'const b=this._pop24();this.curOut=a;this.nextOut=b===null?a:b;this.hasOutPair=true;this.outPhase=0}'
        'while(this.outPhase>=1){this.curOut=this.nextOut;const b=this._pop24();if(b===null){this.hasOutPair=false;break}this.nextOut=b;this.outPhase-=1}'
        'if(!this.hasOutPair)break;output[i]=this.curOut+(this.nextOut-this.curOut)*this.outPhase;this.outPhase+=outStep}'
        'if(!this.queued)this.playing=false}'
        'for(let i=0;i<output.length;i++){const s=this.enabled?(input?.[i]??0):0;this.inputEnergy+=s*s;this.outputEnergy+=output[i]*output[i]}'
        'this.levelSamples+=output.length;'
        'if(++this.ticks%8===0){this.port.postMessage({type:"playback",clearId:this.clearId,playbackActive:this.playbackSamples>0,queued:this.queued,received:this.received,'
        'inputLevel:Math.sqrt(this.inputEnergy/this.levelSamples),outputLevel:Math.sqrt(this.outputEnergy/this.levelSamples)});'
        'this.inputEnergy=this.outputEnergy=this.levelSamples=this.playbackSamples=0}return true}}'
        'registerProcessor("realtime-audio",RealtimeAudioProcessor);'
    )
    resamp_escaped = resamp_js.replace('\\', '\\\\').replace("'", "\\'")
    old_c2_aw_full = old_c2_aw_prefix + orig_worklet_url + aw_marker
    new_c2_aw_full = (
        f'if(this.stream=c,this.context.sampleRate===24e3){{await this.context.audioWorklet.addModule(new URL("{orig_worklet_url}",import.meta.url))}}'
        f'else{{const _wb=new Blob([\'{resamp_escaped}\'],{{type:"application/javascript"}}),_wu=URL.createObjectURL(_wb);try{{await this.context.audioWorklet.addModule(_wu)}}finally{{URL.revokeObjectURL(_wu)}}}}'
        'if(a!==this.session)return;'
    )
    content = _replace_once(content, old_c2_aw_full, new_c2_aw_full, "C2 AudioWorklet 24kHz native or dynamic resampler")

    old_c2_auth = 'tts_language:d.ttsLanguage||"auto",tts_enforce:Boolean(d.ttsEnforce),stt_model:d.sttModel||"",capabilities:["ask_user"],ask_user:!0'
    new_c2_auth = (
        'tts_language:d.ttsLanguage||"auto",tts_enforce:Boolean(d.ttsEnforce),stt_model:d.sttModel||"",'
        '...(d.ttsPreset?{tts_preset:d.ttsPreset}:{}),...(d.ttsEngine?{tts_engine:d.ttsEngine}:{}),'
        '...(d.ttsVoice||(d.ttsPreset||d.ttsEngine)?{tts_voice:d.ttsVoice||"auto"}:{}),'
        '...(d.ttsSpeed!==void 0&&d.ttsSpeed!==null?{tts_speed:d.ttsSpeed}:{}),'
        '...(d.ttsPitch!==void 0&&d.ttsPitch!==null?{tts_pitch:d.ttsPitch}:{}),'
        '...(String(this._preparedVoiceSessionId||this.callId||"").trim()?{session_id:String(this._preparedVoiceSessionId||this.callId||"").trim()}:{}),'
        '...(window.__owuiGetVoiceClientId?.()?{client_id:window.__owuiGetVoiceClientId()}:{}),'
        'audio_input_mode:window.__owuiGetRealtimeAudioInputMode?.(window.__owuiGetActiveEligibleId?.(window.__owuiVoiceLlmSnap)||d.modelId)||"transcript_only",'
        'tts_vram:Boolean(!(window.__owuiModelSupportsRawAudioOutput?.(window.__owuiGetActiveEligibleId?.(window.__owuiVoiceLlmSnap)||d.modelId,window.__owuiVoiceLlmSnap)&&window.__owuiIsNativeAudioOutEnabled?.())&&window.__owuiGetVoiceTtsVramEnabled?.()),'
        'stt_vram:Boolean(window.__owuiGetVoiceSttVramEnabled?.()),'
        'capabilities:["ask_user"],ask_user:!0'
    )
    content = _replace_once(content, old_c2_auth, new_c2_auth, "C2 auth frame forwards tts_preset/tts_engine/tts_voice/session_id/natOut-aware tts_vram")

    old_c2_timer = 'this.timer=setInterval(()=>{!this.connected&&Date.now()-E>45e3?this.fail("Voice connection timed out.","session_failed"):this.connected&&(Date.now()-this.lastPong>45e3?this._handleConnectionDrop("Voice connection stopped responding."):this.send({type:"bridge.ping"}))},1e4)'
    new_c2_timer = 'this.timer=setInterval(()=>{!this.connected&&Date.now()-E>24e4?this.fail("Voice connection timed out.","session_failed"):this.connected&&(Date.now()-this.lastPong>45e3?this._handleConnectionDrop("Voice connection stopped responding."):this.send({type:"bridge.ping"}))},1e4)'
    content = _replace_once(content, old_c2_timer, new_c2_timer, "C2 handshake timer 240s")

    old_c2_end = 'fail(o,code="session_failed"){clearTimeout(this.reconnectTimer),this.reconnectTimer=null,this.reconnecting=!1,this.error=o,this._cleanupResources(),this._setLiveState(code||"session_failed",o),this.options.error(o)}end(){this.manualEnd=!0,clearTimeout(this.reconnectTimer),this.reconnectTimer=null,this.reconnecting=!1,this.reconnectAttempts=0,this.error="",this.liveState="",this.liveDetail="",this._cleanupResources(),this.options.change()}'
    new_c2_end = (
        'fail(o,code="session_failed"){clearTimeout(this.reconnectTimer),this.reconnectTimer=null,this.reconnecting=!1;'
        'const _failRelSid=String(this._preparedVoiceSessionId||(this.connected||this.connecting?this.callId:"")||"").trim();'
        'this._preparedVoiceSessionId="";window.__owuiRealtimeActiveFlag=!1;'
        '_failRelSid&&!String(code||"").toLowerCase().includes("conflict")&&window.__owuiReleaseVoiceSession?.(_failRelSid,"realtime",!0);'
        'this.error=o,this._cleanupResources(),this._setLiveState(code||"session_failed",o),this.options.error(o)}'
        'end(){this.manualEnd=!0;window.__owuiRealtimeActiveFlag=!1;'
        'const _relSid=String(this._preparedVoiceSessionId||(this.connected||this.connecting?this.callId:"")||"").trim();'
        'this._preparedVoiceSessionId="";_relSid&&window.__owuiReleaseVoiceSession?.(_relSid,"realtime",!0);'
        'clearTimeout(this.reconnectTimer),this.reconnectTimer=null,this.reconnecting=!1,this.reconnectAttempts=0,this.error="",this.liveState="",this.liveDetail="",this._cleanupResources(),this.options.change()}'
    )
    content = _replace_once(content, old_c2_end, new_c2_end, "C2 end releases realtime voice session")

    # 8. Chat `Br` update listener (`owui:voice-select-llm`) next to C2 registration
    old_chat_c2_tail = 'error:_=>Nt.error(_)})),()=>e(_t)?.end()));'
    new_chat_c2_tail = (
        'error:_=>Nt.error(_)})),(()=>{const _onVoiceSel=ev=>{const want=String(ev?.detail?.modelId||"").trim();'
        'if(!want)return;const all=m()??[];const mt=all.find(x=>x.id===want)||all.find(x=>String(x.id||"").toLowerCase()===want.toLowerCase())||all.find(x=>String(x.name||"").toLowerCase()===want.toLowerCase());'
        'const tgt=mt?mt.id:want;if(e(Ur)!==void 0)r(Ur,void 0);const curW=e(Wt);if(!Array.isArray(curW)||curW.length!==1||curW[0]!==tgt)r(Wt,[tgt]);const curB=e(Br);if(!Array.isArray(curB)||curB.length!==1||curB[0]!==tgt)r(Br,[tgt])};'
        'window.addEventListener("owui:voice-select-llm",_onVoiceSel);'
        'const _onVoiceTx=ev=>{const uId=String(ev?.detail?.userMessageId||"").trim(),txt=String(ev?.detail?.text||"").trim(),cId=String(ev?.detail?.chatId||"").trim();'
        'if(!uId||!txt)return;const hist=e(we),msg=hist?.messages?.[uId];if(!msg)return;msg.content=txt;Na(we,hist.messages[uId]=msg);'
        'const cur=hist.currentId?hist.messages[hist.currentId]:null;if(cId&&a()===cId&&(!cur||cur.role!=="assistant"||cur.done))Id(cId,hist).catch(()=>{})};'
        'window.addEventListener("owui:voice-transcript-update",_onVoiceTx);'
        'return()=>{window.removeEventListener("owui:voice-select-llm",_onVoiceSel);window.removeEventListener("owui:voice-transcript-update",_onVoiceTx);e(_t)?.end()}})()));'
    )
    content = _replace_once(content, old_chat_c2_tail, new_chat_c2_tail, "Chat Br owui:voice-select-llm sync")

    # 9. Replace `a3` auto-connect with explicit `_initRt`, `__owuiLoadRealtimeLlm`, `__owuiStartRealtimeVoice`, `__owuiStopRealtimeVoice`
    old_a3_ys = (
        'Ys(()=>{if(b(E()?.connected||E()?.connecting||a()?.audio?.realtime?.enabled?"bridge":"current"),b()==="bridge")'
        'E().connect(localStorage.token);'
        'else if(a()?.audio?.stt?.engine==="web"){Nt.error(d().t("Call feature is not supported when using Web STT engine")),G();return}'
        'r(j,!0)}),J(()=>(e(j),h(b()),h(E())),()=>{e(j)&&b()==="bridge"&&!E()?.connected&&!E()?.connecting&&!E()?.error&&G()}),'
    )
    new_a3_ys = (
        'let _rtLlmEp=0,_rtLlmBusy=u(!1);'
        'const _initRt=async()=>{const br=E();if(!br)return;const ep=++_rtLlmEp;'
        'const vmSel=String(a()?.audio?.realtime?.model||"").trim();'
        'br.llmChecking=!0;br.llmBusy=!1;br.llmErr="";br.options.change();'
        'try{const st0=await window.__owuiCheckVoiceLlm("","realtime",vmSel);if(ep!==_rtLlmEp)return;'
        'if(window.__owuiIsLegacyLlmSnap?.(st0)){br.activeLlmId="";br.selectedLlmId="";br.llmChecking=!1;br.options.change();return}'
        'const actId=window.__owuiGetActiveEligibleId(st0);br.activeLlmId=actId;'
        'const elList=Array.isArray(st0?.eligible_models)?st0.eligible_models:[];'
        'if(actId){br.selectedLlmId=actId;window.dispatchEvent(new CustomEvent("owui:voice-select-llm",{detail:{modelId:actId}}))}'
        'else{const curChat=String(F()||"").trim();const mChat=curChat&&elList.find(m0=>String(m0.id||"").toLowerCase()===curChat.toLowerCase());'
        'br.selectedLlmId=mChat?mChat.id:""}'
        'br.llmChecking=!1;br.options.change()'
        '}catch(err){if(ep!==_rtLlmEp)return;br.llmChecking=!1;br.llmErr=String(err?.message||err||"Failed to check models");br.options.change()}};'
        'const _loadRtLlm=async(pickedModel)=>{const br=E();if(!br||br.connected||br.connecting||br.reconnecting||br.llmBusy)return;'
        'const tgt=String(pickedModel||br.selectedLlmId||"").trim();'
        'const curAct=String(br.activeLlmId||"").trim();'
        'if(!tgt||(curAct&&tgt.toLowerCase()===curAct.toLowerCase()))return;'
        'const ep=++_rtLlmEp;r(_rtLlmBusy,!0);br.llmBusy=!0;br.llmErr="";br.error="";'
        'br._setLiveState?.("loading_model",`Loading ${tgt}...`);'
        'const vmSel=String(a()?.audio?.realtime?.model||"").trim();'
        'try{br.selectedLlmId=tgt;'
        'const readySn=await window.__owuiEnsureVoiceLlmReady("realtime",tgt,sn=>{'
        'if(ep!==_rtLlmEp)return;const aN=window.__owuiGetActiveEligibleId(sn);if(aN)br.activeLlmId=aN;'
        'br._setLiveState?.("loading_model",sn?.progress?.message||`Preparing ${sn?.selected_model||tgt}...`)'
        '},()=>ep!==_rtLlmEp,{voiceModelId:vmSel});'
        'if(ep!==_rtLlmEp||!readySn)return;'
        'const finalId=String(window.__owuiGetActiveEligibleId(readySn)||readySn.active_model||readySn.selected_model||tgt).trim();'
        'br.activeLlmId=finalId;br.selectedLlmId=finalId;'
        'finalId&&window.dispatchEvent(new CustomEvent("owui:voice-select-llm",{detail:{modelId:finalId}}));'
        'br.llmBusy=!1;r(_rtLlmBusy,!1);br._setLiveState?.("","")'
        '}catch(err){if(ep!==_rtLlmEp)return;'
        'const msg=String(err?.message||err||"Failed to load conversational LLM");'
        'try{const stC=await window.__owuiCheckVoiceLlm("","realtime",vmSel);if(ep===_rtLlmEp)br.activeLlmId=window.__owuiGetActiveEligibleId(stC)}catch{}'
        'br.llmBusy=!1;br.llmErr=msg;r(_rtLlmBusy,!1);br._setLiveState?.("load_failed",msg);Nt.error(msg)}};'
        'const _startRtVoice=async()=>{const br=E();if(!br||br.connected||br.connecting||br.reconnecting||br.llmBusy||br.llmChecking)return;'
        'const ep=++_rtLlmEp;const vmSel=String(a()?.audio?.realtime?.model||"").trim();'
        'const domSel=String(document?.querySelector?.(\'[data-testid="call-llm-model"]\')?.value||"").trim();'
        'const tgt=String(br.selectedLlmId||domSel||br.activeLlmId||"").trim();'
        'br.llmChecking=!0;br.llmErr="";br.error="";br._setLiveState?.("checking_availability","Checking Voice & LLM readiness...");'
        'try{const st0=await window.__owuiCheckVoiceLlm("","realtime",vmSel);if(ep!==_rtLlmEp)return;'
        'const isLeg=Boolean(window.__owuiIsLegacyLlmSnap?.(st0));'
        'let actId=isLeg?"":window.__owuiGetActiveEligibleId(st0);br.llmChecking=!1;br.activeLlmId=actId;'
        'const pick=String(tgt||actId||"").trim();'
        'if(!isLeg&&(st0?.voice_pipeline_ready===!1||!pick)){'
        'const msg=st0?.voice_pipeline_error||"Select a conversational model and click Start.";'
        'br.llmErr=msg;br._setLiveState?.("model_unavailable",msg);Nt.error(msg);return}'
        'if(!isLeg&&pick){'
        'const _useNatOutRt=Boolean(window.__owuiModelSupportsRawAudioOutput?.(pick,st0)&&window.__owuiIsNativeAudioOutEnabled?.());'
        'const _rtTtsEng=window.__owuiNormTtsEng?.(a()?.audio?.tts?.gatewayEngine);'
        'const _rtSttMod=String(a()?.audio?.stt?.whisperModel||"").trim();'
        'const _rtSid=`rt-${Date.now().toString(36)}_${Math.random().toString(36).slice(2,8)}`;'
        'br._preparedVoiceSessionId=_rtSid;window.__owuiRealtimeActiveFlag=!0;'
        'br.selectedLlmId=pick;r(_rtLlmBusy,!0);br.llmBusy=!0;'
        'br._setLiveState?.("loading_model",`Preparing ${pick} & GPU voice resources...`);'
        'const readySn=await window.__owuiEnsureVoiceLlmReady("realtime",pick,sn=>{'
        'if(ep!==_rtLlmEp)return;const aN=window.__owuiGetActiveEligibleId(sn);if(aN)br.activeLlmId=aN;'
        'br._setLiveState?.("loading_model",sn?.progress?.message||`Preparing ${sn?.selected_model||pick}...`)'
        '},()=>ep!==_rtLlmEp,{voiceModelId:vmSel,sessionId:_rtSid,ttsVram:Boolean(!_useNatOutRt&&window.__owuiGetVoiceTtsVramEnabled?.()),sttVram:Boolean(window.__owuiGetVoiceSttVramEnabled?.()),ttsEngine:_useNatOutRt?"native_audio":(_rtTtsEng||void 0),...(_rtSttMod?{sttModel:_rtSttMod}:{}),forcePrepare:!0,timeoutMs:24e4});'
        'if(ep!==_rtLlmEp||!readySn){br.llmBusy=!1;r(_rtLlmBusy,!1);if(br._preparedVoiceSessionId===_rtSid){br._preparedVoiceSessionId="";window.__owuiReleaseVoiceSession?.(_rtSid,"realtime")}return}'
        'actId=String(window.__owuiGetActiveEligibleId(readySn)||readySn.active_model||readySn.selected_model||pick).trim();'
        'br.activeLlmId=actId;br.selectedLlmId=actId;'
        'br.llmBusy=!1;r(_rtLlmBusy,!1)}'
        'if(actId){br.selectedLlmId=actId;window.dispatchEvent(new CustomEvent("owui:voice-select-llm",{detail:{modelId:actId}}))}'
        'br._setLiveState?.("","");br.options.change();br.connect(localStorage.token)'
        '}catch(err){if(ep!==_rtLlmEp)return;'
        'const _abSid=String(br._preparedVoiceSessionId||"").trim();br._preparedVoiceSessionId="";window.__owuiRealtimeActiveFlag=!1;if(err?.status!==409&&_abSid)window.__owuiReleaseVoiceSession?.(_abSid,"realtime");'
        'br.llmChecking=!1;br.llmBusy=!1;r(_rtLlmBusy,!1);const msg=String(err?.message||err||"Could not start live mode");br.llmErr=msg;br._setLiveState?.("session_failed",msg);Nt.error(msg)}};'
        'const _stopRtVoice=()=>{++_rtLlmEp;window.__owuiRealtimeActiveFlag=!1;const br=E();r(_rtLlmBusy,!1);if(br){br.llmBusy=!1;br.llmChecking=!1;br.end()}window.__owuiApplyVoiceLockDom?.(!1)};'
        'Ys(()=>{window.__owuiLoadRealtimeLlm=_loadRtLlm;window.__owuiStartRealtimeVoice=_startRtVoice;window.__owuiStopRealtimeVoice=_stopRtVoice;'
        'const _onRtPageHide=()=>{window.__owuiStopRealtimeVoice?.()};'
        'const _onRtPageShow=ev=>{if(ev?.persisted)_initRt()};'
        'window.addEventListener("pagehide",_onRtPageHide);'
        'window.addEventListener("pageshow",_onRtPageShow);'
        'if(b(E()?.connected||E()?.connecting||a()?.audio?.realtime?.enabled?"bridge":"current"),b()==="bridge")_initRt();'
        'else if(a()?.audio?.stt?.engine==="web"){Nt.error(d().t("Call feature is not supported when using Web STT engine")),G();return}'
        'r(j,!0);return()=>{window.removeEventListener("pagehide",_onRtPageHide);window.removeEventListener("pageshow",_onRtPageShow);const _brU=E();if(_brU&&(_brU.connected||_brU.connecting||_brU.reconnecting||_brU._preparedVoiceSessionId))_stopRtVoice();window.__owuiLoadRealtimeLlm=null;window.__owuiStartRealtimeVoice=null;window.__owuiStopRealtimeVoice=null;window.__owuiApplyVoiceLockDom?.(!1);++_rtLlmEp}}),'
    )
    content = _replace_once(content, old_a3_ys, new_a3_ys, "a3 explicit Load + Start/Stop for Realtime Live Mode")

    # 10. Gate Speech Coach transcription call in G4 on backend Speech Coach support
    content = _replace_once(
        content,
        '_scOn=localStorage.getItem("speech_coach_enabled")==="true",',
        '_scOn=localStorage.getItem("speech_coach_enabled")==="true"&&Boolean(window.__owuiIsCoachSupported?.()),',
        "G4 gate speech_coach transcription on API support",
    )

    # 11. Scrollable user captions + timed segmented response captions across G4 & t3
    content = _replace_once(
        content,
        '<div data-testid="call-caption-text" class="line-clamp-3 break-words"></div>',
        '<div data-testid="call-caption-text" class="max-h-24 sm:max-h-28 overflow-y-auto break-words whitespace-pre-wrap overscroll-contain px-0.5"></div>',
        "call-caption-text scrollable without line-clamp ellipsis",
    )
    content = _replace_once(
        content,
        'if(_capBox){_capBox.classList.toggle("hidden",!ct0);if(_capREl){_capREl.textContent=cr==="You"?"You":(cr==="Assistant"?"Speaking":"");_capREl.classList.toggle("text-sky-300",cr==="You");_capREl.classList.toggle("text-emerald-300",cr==="Assistant")}if(_capTEl)_capTEl.textContent=ct0}});xe.insertBefore(_sttEl,ze)',
        'if(ck!==_rtPrevCap){_rtPrevCap=ck;window.__owuiRenderLiveCaptions?.(_capBox,_capREl,_capTEl,cr,ct0,_rtCapSt)}});xe.insertBefore(_sttEl,ze),window.__owuiSyncCoachOverlayState?.()',
        "t3 live captions segmented timer renderer",
    )
    content = _replace_once(
        content,
        '_rtTtsPill=_sttEl.querySelector(\'[data-testid="call-tts-pill"]\');',
        '_rtTtsPill=_sttEl.querySelector(\'[data-testid="call-tts-pill"]\'),_rtCapSt={};',
        "t3 _rtCapSt state",
    )
    content = _replace_once(
        content,
        '_ttsPlayingMsg=vt;_setCap("Assistant",rec.text);try{if(rec.synthFallback){playRes=await de(rec.text,xt)}else{playRes=await Ae(rec,xt)}}finally{if(_ttsPlayingMsg===vt)_ttsPlayingMsg=""}',
        '_ttsPlayingMsg=vt;const _capDrv=window.__owuiDriveAudioCaptions?.(rec.text,{getAudioEl:()=>rec.synthFallback?null:e(V),rate:c().audio?.tts?.playbackRate??1},sg=>_setCap("Assistant",sg),xt);try{if(rec.synthFallback){playRes=await de(rec.text,xt)}else{playRes=await Ae(rec,xt)}}finally{_capDrv?.();if(_ttsPlayingMsg===vt)_ttsPlayingMsg=""}',
        "G4 Xe synchronized audio-driven response captions",
    )
    content = _replace_once(
        content,
        '_setCap("Assistant",txt),r(fe,!0),r(_hasSpoken,!0),_syncDbg();try{if(c().audio?.tts?.engine!=="browser-kokoro"&&!w()?.audio?.tts?.engine){await de(txt,sig)}else{const ok=await _ttsSynthesizeWithRetry(rec,sig);if(ok&&!sig.aborted&&epoch===_auVoiceEpoch){await Ae(rec,sig)}}}catch{}finally{',
        'r(fe,!0),r(_hasSpoken,!0),_syncDbg();const _auCapDrv=window.__owuiDriveAudioCaptions?.(txt,{getAudioEl:()=>(c().audio?.tts?.engine!=="browser-kokoro"&&!w()?.audio?.tts?.engine)?null:e(V),rate:c().audio?.tts?.playbackRate??1},sg=>_setCap("Assistant",sg),sig);try{if(c().audio?.tts?.engine!=="browser-kokoro"&&!w()?.audio?.tts?.engine){await de(txt,sig)}else{const ok=await _ttsSynthesizeWithRetry(rec,sig);if(ok&&!sig.aborted&&epoch===_auVoiceEpoch){await Ae(rec,sig)}}}catch{}finally{_auCapDrv?.();',
        "G4 ask_user synchronized audio-driven response captions",
    )

    # 12. Forward current-turn raw WAV audio immediately without waiting for STT when LLM supports raw_audio_input and native workflow is enabled
    content = _replace_once(
        content,
        'if(_cap.mr.state==="recording"&&e(z))Se.push(ev.data);',
        'if((_cap.mr.state==="recording"&&e(z))||Ie)Se.push(ev.data);',
        "G4 preserve final MediaRecorder chunk on mute end-of-turn",
    )
    content = _replace_once(
        content,
        'J(()=>(h(me()),e(fe),e(gt),e(D)),()=>{me()||(e(fe)&&!e(gt)?r(gt,!0):!e(fe)&&e(gt)&&(r(gt,!1),e(D)&&r(D,!1)))}),',
        '',
        "G4 keep user mute persistent across TTS completion and drop dead gt watcher",
    )
    content = _replace_once(
        content,
        'const xt=bp(vt,_blobName(vt)),_scOn=localStorage.getItem("speech_coach_enabled")==="true"&&Boolean(window.__owuiIsCoachSupported?.()),_sttLang=_sttNorm(e(_sttLocal)??c()?.audio?.stt?.language)||void 0,_sttEnf=Boolean(_sttLang&&(e(_sttEnforce)??c()?.audio?.stt?.enforceLanguage)),_sttMod=_effSttModel(),Qe=await(_scOn&&window.__owuiTranscribeCoach?window.__owuiTranscribeCoach(localStorage.token,xt,_sttLang,_sttEnf,_sttMod):_owuiTranscribeStd(localStorage.token,xt,_sttLang,_sttEnf,_sttMod)).catch(pt=>(Nt.error(`${pt}`),null));if(Qe&&(Qe.text,Qe.text!=="")){_setCap("You",Qe.text);if(_auCur()){if(e(_auSub)||e(_auVoiceSt)==="submitting"||e(_auVoiceSt)==="cancelling_topic")return;await _auHandleVoiceAnswer(Qe.text);return}if(_auBlk())return;r(_srvBusy,!0),r(_hasSpoken,!1);try{const pt=await U()(window.__owuiFormatCoachPrompt?window.__owuiFormatCoachPrompt(Qe):Qe.text,{_raw:!0});if(!pt||pt.status!=="submitted")r(_srvBusy,!1)}catch(err){r(_srvBusy,!1);throw err}}',
        'const xt=bp(vt,_blobName(vt)),_scOn=localStorage.getItem("speech_coach_enabled")==="true"&&Boolean(window.__owuiIsCoachSupported?.()),_sttLang=_sttNorm(e(_sttLocal)??c()?.audio?.stt?.language)||void 0,_sttEnf=Boolean(_sttLang&&(e(_sttEnforce)??c()?.audio?.stt?.enforceLanguage)),_sttMod=_effSttModel(),_actLlm=e(_activeLlm)||e(_llmSel)||W(),_scMode=localStorage.getItem("speech_coach_mode")||"interactive",_needsCoachWait=_scOn&&_scMode!=="passive",_useNativeAudio=Boolean(window.__owuiModelSupportsRawAudio?.(_actLlm)&&window.__owuiIsNativeAudioInEnabled?.());'
        'if(!_auCur()&&!_auBlk()&&!_needsCoachWait&&_useNativeAudio){'
        'const _stagedRaw=await window.__owuiStageVoiceInputAudio?.(vt,_actLlm);'
        'if(_stagedRaw){'
        '_setCap("You","\\u{1F399}\\uFE0F Voice message");r(_srvBusy,!0),r(_hasSpoken,!1);'
        'const _sttFile=_stagedRaw.wavBlob?bp(_stagedRaw.wavBlob,"recording.wav"):xt;'
        'let _bgU="",_bgC="",_bgT="",_bgDone=!1,_bgSent=!1,_bgCap=!1;const _syncBgTx=()=>{if(_bgDone&&!_bgCap){_bgCap=!0;if(e(_capRole)==="You")_setCap("You",_bgT||"Voice audio (untranscribed)")}if(!_bgDone||!_bgU||_bgSent)return;_bgSent=!0;const tx=_bgT||"[Voice audio — transcript unavailable]";window.dispatchEvent(new CustomEvent("owui:voice-transcript-update",{detail:{userMessageId:_bgU,chatId:_bgC,text:tx}}))};'
        '(_scOn&&window.__owuiTranscribeCoach?window.__owuiTranscribeCoach(localStorage.token,_sttFile,_sttLang,_sttEnf,_sttMod):_owuiTranscribeStd(localStorage.token,_sttFile,_sttLang,_sttEnf,_sttMod)).then(qRes=>{_bgT=String(qRes?.text||"").trim();_bgDone=!0;_syncBgTx()}).catch(()=>{_bgT="";_bgDone=!0;_syncBgTx()});'
        'try{const pt=await U()("\\u{1F399}\\uFE0F Voice message",{_raw:!0});if(!pt||pt.status!=="submitted"){window.__owuiConsumeVoiceInputAudio?.();r(_srvBusy,!1)}else if(pt.userMessageId){_bgU=pt.userMessageId;_bgC=pt.chatId||"";_syncBgTx()}}catch(err){window.__owuiConsumeVoiceInputAudio?.();r(_srvBusy,!1);throw err}'
        'return}}'
        'const Qe=await(_scOn&&window.__owuiTranscribeCoach?window.__owuiTranscribeCoach(localStorage.token,xt,_sttLang,_sttEnf,_sttMod):_owuiTranscribeStd(localStorage.token,xt,_sttLang,_sttEnf,_sttMod)).catch(pt=>(Nt.error(`${pt}`),null));if(Qe&&(Qe.text,Qe.text!=="")){_setCap("You",Qe.text);if(_auCur()){if(e(_auSub)||e(_auVoiceSt)==="submitting"||e(_auVoiceSt)==="cancelling_topic")return;await _auHandleVoiceAnswer(Qe.text);return}if(_auBlk())return;r(_srvBusy,!0),r(_hasSpoken,!1);_useNativeAudio&&await window.__owuiStageVoiceInputAudio?.(vt,_actLlm);try{const pt=await U()(window.__owuiFormatCoachPrompt?window.__owuiFormatCoachPrompt(Qe):Qe.text,{_raw:!0});if(!pt||pt.status!=="submitted"){window.__owuiConsumeVoiceInputAudio?.();r(_srvBusy,!1)}}catch(err){window.__owuiConsumeVoiceInputAudio?.();r(_srvBusy,!1);throw err}}',
        "G4 direct raw input_audio gated by Native Audio workflow checkbox",
    )
    content = _replace_once(
        content,
        '...(L()&&e(tt)==="current"&&!e(_t)?.connected&&window.__owuiConsumeCoachConfig?(()=>{const _sc=window.__owuiConsumeCoachConfig();return _sc?{speech_coach:_sc}:{}})():{})',
        '...(L()&&e(tt)==="current"&&!e(_t)?.connected&&window.__owuiConsumeCoachConfig?(()=>{const _sc=window.__owuiConsumeCoachConfig();return _sc?{speech_coach:_sc}:{}})():{}),...(L()&&e(tt)==="current"&&!e(_t)?.connected&&window.__owuiGetActiveStdVoiceSessionId?.()?(()=>{const _vsid=window.__owuiGetActiveStdVoiceSessionId();return _vsid?{voice_session_id:_vsid}:{}})():{}),...(L()&&e(tt)==="current"&&!e(_t)?.connected&&window.__owuiConsumeVoiceInputAudio?(()=>{const _va=window.__owuiConsumeVoiceInputAudio();return _va?{voice_input_audio:_va}:{}})():{})',
        "Bm attach transient voice_input_audio feature",
    )
    content = _replace_once(
        content,
        'gn(async()=>{_auClr();window.__owuiApplyVoiceLockDom?.(!1);window.__cleanupSpeechCoachUI?.();',
        'gn(async()=>{_auClr();window.__owuiConsumeVoiceInputAudio?.();window.__owuiActiveTtsCfg=null;if(window.__owuiOnVoicePageHide){window.removeEventListener("pagehide",window.__owuiOnVoicePageHide);window.__owuiOnVoicePageHide=null}if(window.__owuiOnVoicePageShow){window.removeEventListener("pageshow",window.__owuiOnVoicePageShow);window.__owuiOnVoicePageShow=null}window.__owuiReleaseVoiceSession?.(window.__owuiGetActiveStdVoiceSessionId?.(),"standard",!0);window.__owuiApplyVoiceLockDom?.(!1);window.__cleanupSpeechCoachUI?.();',
        "G4 clear pending raw audio on unmount",
    )

    # 13. Strip obsolete Step 7 __owuiFillLangSelect and shadowed __owuiFillModelSelect once all anchors are consumed
    content = _replace_once(
        content,
        'window.__owuiFillLangSelect=(el,items,curVal,fallbackArr)=>{if(!el)return;'
        'const rows=(Array.isArray(items)&&items.length)?items.map(it=>Array.isArray(it)?[String(it[0]??""),String(it[1]??it[0]??"")]:[String(it?.code??""),String(it?.label??it?.code??"")]):fallbackArr;'
        'const seen=new Set,norm=[];for(const[v0,l0]of rows){if(seen.has(v0))continue;seen.add(v0);norm.push([v0,l0])}'
        'if(!seen.has(""))norm.unshift(["","Auto"]);el.replaceChildren();'
        'for(const[v0,l0]of norm){const op=document.createElement("option");op.value=v0;op.textContent=l0;el.appendChild(op)}'
        'const target=String(curVal??"").trim().toLowerCase();if(seen.has(target)||target==="")el.value=target};'
        'window.__owuiFillModelSelect=(el,capsOrArr,curVal)=>{if(!el)return;'
        'const isObj=capsOrArr&&!Array.isArray(capsOrArr)&&typeof capsOrArr==="object";'
        'const presets=isObj&&Array.isArray(capsOrArr.stt_presets)?capsOrArr.stt_presets:[];'
        'const raw=isObj?(Array.isArray(capsOrArr.stt_models)?capsOrArr.stt_models:[]):(Array.isArray(capsOrArr)?capsOrArr:[]);'
        'const target=String(curVal||"").trim(),seen=new Set;el.replaceChildren();'
        'const activeId=isObj?String(capsOrArr.active_stt_preset||"").trim():"";'
        'const autoOp=document.createElement("option");autoOp.value="";autoOp.textContent=activeId?`Auto (${activeId})`:"Auto (Active STT Preset)";el.appendChild(autoOp);'
        'const addGrp=(label,items)=>{const rows=[];for(const it of items){const id=typeof it==="string"?it.trim():String(it?.id||"").trim();if(!id||seen.has(id))continue;seen.add(id);'
        'const lbl=typeof it==="object"&&(it?.display_name||it?.name)?`${it.display_name||it.name} (${id})`:id;rows.push([id,lbl])}if(!rows.length)return;'
        'const grp=document.createElement("optgroup");grp.label=label;for(const[val,txt]of rows){const op=document.createElement("option");op.value=val;op.textContent=txt;grp.appendChild(op)}el.appendChild(grp)};'
        'addGrp("STT Presets",presets);addGrp("Raw Artifacts",raw);'
        'if(target&&!seen.has(target)){const op=document.createElement("option");op.value=target;op.textContent=target;el.appendChild(op)}'
        'el.value=target};',
        '',
        "Strip dead/shadowed Step 7 helpers from CAPS_HELPER_JS",
    )

    # 12. Harden G4 Stop / unmount lifecycle so mic/VAD/STT/submit never leak after Stop
    content = _replace_once(
        content,
        '_owuiTranscribeStd=async(tok,file,lang,enf,sttM)=>{const fd=new FormData;fd.append("file",file);if(lang){fd.append("language",lang);if(enf)fd.append("enforce_language","true")}if(sttM&&String(sttM).trim())fd.append("stt_model",String(sttM).trim());const ctrl=new AbortController,tid=setTimeout(()=>ctrl.abort(new Error("STT request timed out after 35s")),35e3);try{const res=await fetch(`${B0}/transcriptions`,{method:"POST",headers:{Accept:"application/json",authorization:`Bearer ${tok}`},body:fd,signal:ctrl.signal});if(!res.ok){let msg=`HTTP ${res.status}`;try{const j0=await res.json();msg=j0?.detail||msg}catch{}throw msg}return await res.json()}finally{clearTimeout(tid)}}',
        '_owuiTranscribeStd=async(tok,file,lang,enf,sttM,extSig)=>{const _vSid=window.__owuiGetActiveStdVoiceSessionId?.()||"",_vCid=window.__owuiGetVoiceClientId?.()||"";const fd=new FormData;fd.append("file",file);if(lang){fd.append("language",lang);if(enf)fd.append("enforce_language","true")}if(sttM&&String(sttM).trim())fd.append("stt_model",String(sttM).trim());if(_vSid)fd.append("voice_session_id",_vSid);const ctrl=new AbortController,tid=setTimeout(()=>ctrl.abort(new Error("STT request timed out after 35s")),35e3),onExt=()=>ctrl.abort(extSig?.reason||new Error("Voice stopped"));if(extSig){if(extSig.aborted)onExt();else extSig.addEventListener("abort",onExt,{once:!0})}try{const res=await fetch(`${B0}/transcriptions`,{method:"POST",headers:{Accept:"application/json",authorization:`Bearer ${tok}`,...(_vSid?{"X-Voice-Session-ID":_vSid,"X-Voice-Mode":"true"}:{}),...(_vCid?{"X-Voice-Client-ID":_vCid}:{})},body:fd,signal:ctrl.signal});if(!res.ok){let msg=`HTTP ${res.status}`;try{const j0=await res.json();msg=j0?.detail||msg}catch{}throw msg}return await res.json()}finally{clearTimeout(tid);extSig?.removeEventListener("abort",onExt)}}',
        "G4 _owuiTranscribeStd external abort signal",
    )
    content = _replace_once(
        content,
        'zt=async vt=>{if(!vt||vt.size<100)return;await $a();const xt=bp(vt,_blobName(vt)),_scOn=localStorage.getItem("speech_coach_enabled")==="true"&&Boolean(window.__owuiIsCoachSupported?.()),_sttLang=_sttNorm(e(_sttLocal)??c()?.audio?.stt?.language)||void 0,_sttEnf=Boolean(_sttLang&&(e(_sttEnforce)??c()?.audio?.stt?.enforceLanguage)),_sttMod=_effSttModel(),_actLlm=e(_activeLlm)||e(_llmSel)||W(),_scMode=localStorage.getItem("speech_coach_mode")||"interactive",_needsCoachWait=_scOn&&_scMode!=="passive",_useNativeAudio=Boolean(window.__owuiModelSupportsRawAudio?.(_actLlm)&&window.__owuiIsNativeAudioInEnabled?.());'
        'if(!_auCur()&&!_auBlk()&&!_needsCoachWait&&_useNativeAudio){'
        'const _stagedRaw=await window.__owuiStageVoiceInputAudio?.(vt,_actLlm);'
        'if(_stagedRaw){'
        '_setCap("You","\\u{1F399}\\uFE0F Voice message");r(_srvBusy,!0),r(_hasSpoken,!1);'
        'const _sttFile=_stagedRaw.wavBlob?bp(_stagedRaw.wavBlob,"recording.wav"):xt;'
        'let _bgU="",_bgC="",_bgT="",_bgDone=!1,_bgSent=!1,_bgCap=!1;const _syncBgTx=()=>{if(_bgDone&&!_bgCap){_bgCap=!0;if(e(_capRole)==="You")_setCap("You",_bgT||"Voice audio (untranscribed)")}if(!_bgDone||!_bgU||_bgSent)return;_bgSent=!0;const tx=_bgT||"[Voice audio — transcript unavailable]";window.dispatchEvent(new CustomEvent("owui:voice-transcript-update",{detail:{userMessageId:_bgU,chatId:_bgC,text:tx}}))};'
        '(_scOn&&window.__owuiTranscribeCoach?window.__owuiTranscribeCoach(localStorage.token,_sttFile,_sttLang,_sttEnf,_sttMod):_owuiTranscribeStd(localStorage.token,_sttFile,_sttLang,_sttEnf,_sttMod)).then(qRes=>{_bgT=String(qRes?.text||"").trim();_bgDone=!0;_syncBgTx()}).catch(()=>{_bgT="";_bgDone=!0;_syncBgTx()});'
        'try{const pt=await U()("\\u{1F399}\\uFE0F Voice message",{_raw:!0});if(!pt||pt.status!=="submitted"){window.__owuiConsumeVoiceInputAudio?.();r(_srvBusy,!1)}else if(pt.userMessageId){_bgU=pt.userMessageId;_bgC=pt.chatId||"";_syncBgTx()}}catch(err){window.__owuiConsumeVoiceInputAudio?.();r(_srvBusy,!1);throw err}'
        'return}}'
        'const Qe=await(_scOn&&window.__owuiTranscribeCoach?window.__owuiTranscribeCoach(localStorage.token,xt,_sttLang,_sttEnf,_sttMod):_owuiTranscribeStd(localStorage.token,xt,_sttLang,_sttEnf,_sttMod)).catch(pt=>(Nt.error(`${pt}`),null));if(Qe&&(Qe.text,Qe.text!=="")){_setCap("You",Qe.text);if(_auCur()){if(e(_auSub)||e(_auVoiceSt)==="submitting"||e(_auVoiceSt)==="cancelling_topic")return;await _auHandleVoiceAnswer(Qe.text);return}if(_auBlk())return;r(_srvBusy,!0),r(_hasSpoken,!1);_useNativeAudio&&await window.__owuiStageVoiceInputAudio?.(vt,_actLlm);try{const pt=await U()(window.__owuiFormatCoachPrompt?window.__owuiFormatCoachPrompt(Qe):Qe.text,{_raw:!0});if(!pt||pt.status!=="submitted"){window.__owuiConsumeVoiceInputAudio?.();r(_srvBusy,!1)}}catch(err){window.__owuiConsumeVoiceInputAudio?.();r(_srvBusy,!1);throw err}}}',
        'zt=async vt=>{const _runEp=_llmEpBox.v;if(!vt||vt.size<100||!d()||e(xe)||!e(_voiceRunning))return;await $a();if(!d()||e(xe)||!e(_voiceRunning)||_runEp!==_llmEpBox.v)return;const _sttCtrl=new AbortController;_abortStdStt();_stdSttBox.v=_sttCtrl;try{const xt=bp(vt,_blobName(vt)),_scOn=localStorage.getItem("speech_coach_enabled")==="true"&&Boolean(window.__owuiIsCoachSupported?.()),_sttLang=_sttNorm(e(_sttLocal)??c()?.audio?.stt?.language)||void 0,_sttEnf=Boolean(_sttLang&&(e(_sttEnforce)??c()?.audio?.stt?.enforceLanguage)),_sttMod=_effSttModel(),_actLlm=e(_activeLlm)||e(_llmSel)||W(),_scMode=localStorage.getItem("speech_coach_mode")||"interactive",_needsCoachWait=_scOn&&_scMode!=="passive",_useNativeAudio=Boolean(window.__owuiModelSupportsRawAudio?.(_actLlm)&&window.__owuiIsNativeAudioInEnabled?.());'
        'if(!_auCur()&&!_auBlk()&&!_needsCoachWait&&_useNativeAudio){'
        'const _stagedRaw=await window.__owuiStageVoiceInputAudio?.(vt,_actLlm);'
        'if(!d()||e(xe)||!e(_voiceRunning)||_runEp!==_llmEpBox.v||_sttCtrl.signal.aborted){window.__owuiConsumeVoiceInputAudio?.();return}'
        'if(_stagedRaw){'
        '_setCap("You","\\u{1F399}\\uFE0F Voice message");r(_srvBusy,!0),r(_hasSpoken,!1);'
        'const _sttFile=_stagedRaw.wavBlob?bp(_stagedRaw.wavBlob,"recording.wav"):xt;'
        'let _bgU="",_bgC="",_bgT="",_bgDone=!1,_bgSent=!1,_bgCap=!1;const _syncBgTx=()=>{if(_bgDone&&!_bgCap){_bgCap=!0;if(e(_capRole)==="You")_setCap("You",_bgT||"Voice audio (untranscribed)")}if(!_bgDone||!_bgU||_bgSent)return;_bgSent=!0;const tx=_bgT||"[Voice audio — transcript unavailable]";window.dispatchEvent(new CustomEvent("owui:voice-transcript-update",{detail:{userMessageId:_bgU,chatId:_bgC,text:tx}}))};'
        '(_scOn&&window.__owuiTranscribeCoach?window.__owuiTranscribeCoach(localStorage.token,_sttFile,_sttLang,_sttEnf,_sttMod):_owuiTranscribeStd(localStorage.token,_sttFile,_sttLang,_sttEnf,_sttMod,_sttCtrl.signal)).then(qRes=>{_bgT=String(qRes?.text||"").trim();_bgDone=!0;_syncBgTx()}).catch(()=>{_bgT="";_bgDone=!0;_syncBgTx()});'
        'try{if(!d()||e(xe)||!e(_voiceRunning)||_runEp!==_llmEpBox.v){window.__owuiConsumeVoiceInputAudio?.();r(_srvBusy,!1);return}'
        'const pt=await U()("\\u{1F399}\\uFE0F Voice message",{_raw:!0});if(!pt||pt.status!=="submitted"){window.__owuiConsumeVoiceInputAudio?.();r(_srvBusy,!1)}else if(pt.userMessageId){_bgU=pt.userMessageId;_bgC=pt.chatId||"";_syncBgTx()}}catch(err){window.__owuiConsumeVoiceInputAudio?.();r(_srvBusy,!1);throw err}'
        'return}}'
        'const Qe=await(_scOn&&window.__owuiTranscribeCoach?window.__owuiTranscribeCoach(localStorage.token,xt,_sttLang,_sttEnf,_sttMod):_owuiTranscribeStd(localStorage.token,xt,_sttLang,_sttEnf,_sttMod,_sttCtrl.signal)).catch(pt=>((_sttCtrl.signal.aborted||!e(_voiceRunning)||_runEp!==_llmEpBox.v)?null:(Nt.error(`${pt}`),null)));'
        'if(_sttCtrl.signal.aborted||!d()||e(xe)||!e(_voiceRunning)||_runEp!==_llmEpBox.v)return;'
        'if(Qe&&(Qe.text,Qe.text!=="")){_setCap("You",Qe.text);if(_auCur()){if(e(_auSub)||e(_auVoiceSt)==="submitting"||e(_auVoiceSt)==="cancelling_topic")return;await _auHandleVoiceAnswer(Qe.text);return}if(_auBlk())return;r(_srvBusy,!0),r(_hasSpoken,!1);_useNativeAudio&&await window.__owuiStageVoiceInputAudio?.(vt,_actLlm);if(!d()||e(xe)||!e(_voiceRunning)||_runEp!==_llmEpBox.v){window.__owuiConsumeVoiceInputAudio?.();r(_srvBusy,!1);return}try{const pt=await U()(window.__owuiFormatCoachPrompt?window.__owuiFormatCoachPrompt(Qe):Qe.text,{_raw:!0});if(!pt||pt.status!=="submitted"){window.__owuiConsumeVoiceInputAudio?.();r(_srvBusy,!1)}}catch(err){window.__owuiConsumeVoiceInputAudio?.();r(_srvBusy,!1);throw err}}}finally{if(_stdSttBox.v===_sttCtrl)_stdSttBox.v=null}}',
        "G4 zt Stop/epoch/abort guard",
    )
    content = _replace_once(
        content,
        'yt=async(vt=!0)=>{if(d()&&!e(xe)){const wav=_cap.mode==="pcm"&&Ie?_wavBlob(_cap.segs,_cap.total):null;const mrChunks=_cap.mode==="mr"&&Ie?Se.slice(0):[];_cap.segs=[];_cap.total=0;Se=[];_cap.rec=!1;if(Ie){Ie=!1;const payload=wav||(mrChunks.length?new Blob(mrChunks,{type:_cap.mrMime||"audio/webm"}):null);const _auCanCap=Boolean(_auCur())&&!e(_auSub)&&!e(_auRes)&&!e(_auAnsStt)&&(e(_auVoiceSt)==="listening_answer"||((c()?.voiceInterruption??!1)&&(e(_auVoiceSt)==="speaking_question"||e(_auVoiceSt)==="retrying")));if(payload&&(!_auBlk()||_auCanCap)){const _auCapTurn=Boolean(_auCur());_auCapTurn?r(_auAnsStt,!0):r(ee,!0);r(P,null);if(B){const pt=it();De([{type:"image",url:pt}])}try{await zt(payload)}catch(err){console.error("[OWUI_VOICE_V4] capture/submit error:",err);r(_srvBusy,!1);r(fe,!1)}finally{_auCapTurn?r(_auAnsStt,!1):r(ee,!1)}}}vt&&d()&&!e(xe)&&lt()}else{_cap.rec=!1;_cap.segs=[];_cap.total=0;Se=[];te=null;Ue()}}',
        'yt=async(vt=!0)=>{const _runEp=_llmEpBox.v;if(d()&&!e(xe)&&e(_voiceRunning)){const wav=_cap.mode==="pcm"&&Ie?_wavBlob(_cap.segs,_cap.total):null;const mrChunks=_cap.mode==="mr"&&Ie?Se.slice(0):[];_cap.segs=[];_cap.total=0;Se=[];_cap.rec=!1;if(Ie){Ie=!1;const payload=wav||(mrChunks.length?new Blob(mrChunks,{type:_cap.mrMime||"audio/webm"}):null);const _auCanCap=Boolean(_auCur())&&!e(_auSub)&&!e(_auRes)&&!e(_auAnsStt)&&(e(_auVoiceSt)==="listening_answer"||((c()?.voiceInterruption??!1)&&(e(_auVoiceSt)==="speaking_question"||e(_auVoiceSt)==="retrying")));if(payload&&(!_auBlk()||_auCanCap)){const _auCapTurn=Boolean(_auCur());_auCapTurn?r(_auAnsStt,!0):r(ee,!0);r(P,null);if(B){const pt=it();De([{type:"image",url:pt}])}try{await zt(payload)}catch(err){console.error("[OWUI_VOICE_V4] capture/submit error:",err);r(_srvBusy,!1);r(fe,!1)}finally{_auCapTurn?r(_auAnsStt,!1):r(ee,!1)}}}vt&&d()&&!e(xe)&&e(_voiceRunning)&&_runEp===_llmEpBox.v&&lt()}else{_cap.rec=!1;_cap.segs=[];_cap.total=0;Se=[];te=null;Ue()}}',
        "G4 yt Stop/epoch guard before lt()",
    )
    content = _replace_once(
        content,
        '_onDevChg=()=>{if(!d()||e(xe))return;',
        '_onDevChg=()=>{if(!d()||e(xe)||!e(_voiceRunning))return;',
        "G4 _onDevChg guard on _voiceRunning",
    )
    content = _replace_once(
        content,
        'lt=async()=>{if(!d()||e(xe))return;try{if(!q||q.getAudioTracks().every(t0=>t0.readyState==="ended")){q=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:!0,noiseSuppression:!0,autoGainControl:!0}});_cap.streamId=q.id||String(Date.now());for(const t0 of q.getAudioTracks())t0.onended=()=>{if(d()&&!e(xe))_onDevChg()}}}catch(err){Nt.error(String(err?.message||err||"Microphone unavailable"));q=null;te=null;return}',
        'lt=async()=>{const _runEp=_llmEpBox.v;if(!d()||e(xe)||!e(_voiceRunning))return;try{if(!q||q.getAudioTracks().every(t0=>t0.readyState==="ended")){const _ms=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:!0,noiseSuppression:!0,autoGainControl:!0}});if(!d()||e(xe)||!e(_voiceRunning)||_runEp!==_llmEpBox.v){_ms.getAudioTracks().forEach(t0=>{try{t0.stop()}catch{}});return}q=_ms;_cap.streamId=q.id||String(Date.now());for(const t0 of q.getAudioTracks())t0.onended=()=>{if(d()&&!e(xe)&&e(_voiceRunning))_onDevChg()}}}catch(err){Nt.error(String(err?.message||err||"Microphone unavailable"));q=null;te=null;return}if(!d()||e(xe)||!e(_voiceRunning)||_runEp!==_llmEpBox.v){Ue();return}',
        "G4 lt _voiceRunning & post-getUserMedia guard",
    )
    content = _replace_once(
        content,
        'raf:0,streamId:"",boundStreamId:"",devBound:!1}',
        'raf:0,vadSeq:0,streamId:"",boundStreamId:"",devBound:!1}',
        "G4 _cap add vadSeq",
    )
    content = _replace_once(
        content,
        'Be=()=>{cancelAnimationFrame(_cap.raf);_cap.raf=0;_cap.startVad=null;try{_cap.wk&&(_cap.wk.port.onmessage=null,_cap.wk.disconnect())}catch{}try{_cap.sp&&(_cap.sp.onaudioprocess=null,_cap.sp.disconnect())}catch{}try{_cap.zg&&_cap.zg.disconnect()}catch{}try{_cap.src&&_cap.src.disconnect()}catch{}try{_cap.mr&&_cap.mr.state==="recording"&&_cap.mr.stop()}catch{}_cap.wk=null;_cap.sp=null;_cap.zg=null;_cap.src=null;_cap.mr=null;_cap.mode="none";_cap.rec=!1;_cap.segs=[];_cap.total=0;_cap.preN=0;_cap.preW=0;_cap.mrPre=[];try{_e?.close()}catch{}_e=void 0},'
        'Ue=async()=>{if(_cap.devBound&&navigator.mediaDevices?.removeEventListener){navigator.mediaDevices.removeEventListener("devicechange",_onDevChg);_cap.devBound=!1}Ie=!1;Be();q&&(q.getAudioTracks().forEach(function(vt){try{vt.onended=null,vt.stop()}catch{}}),q=null);_cap.streamId="";_cap.boundStreamId=""},'
        'Ze=vt=>{let xt=0;for(let Qe=0;Qe<vt.length;Qe++){const pt=(vt[Qe]-128)/128;xt+=pt*pt}return Math.sqrt(xt/vt.length)},'
        're=vt=>{Be();const _AC=window.AudioContext||window.webkitAudioContext;_e=new _AC;_e.state==="suspended"&&_e.resume().catch(()=>{});_cap.boundStreamId=vt.id||_cap.streamId;const xt=_e.createMediaStreamSource(vt),Qe=_e.createAnalyser();Qe.minDecibels=Ct;xt.connect(Qe);_cap.src=xt;const zg=_e.createGain();zg.gain.value=0;zg.connect(_e.destination);_cap.zg=zg;const initSp=()=>{if(_cap.mode!=="none"||!_e||_e.state==="closed")return!1;if(typeof _e.createScriptProcessor==="function"){const sp=_e.createScriptProcessor(4096,1,1);sp.onaudioprocess=ev=>{const ch=ev.inputBuffer?.getChannelData?.(0);ch&&_pushPcm(ch)};xt.connect(sp);sp.connect(zg);_cap.sp=sp;_cap.mode="pcm";return!0}return!1},initMr=()=>{if(_cap.mode!=="none"||typeof MediaRecorder==="undefined")return;const mimes=["audio/webm;codecs=opus","audio/webm","audio/ogg;codecs=opus","audio/mp4"],picked=mimes.find(m=>!MediaRecorder.isTypeSupported||MediaRecorder.isTypeSupported(m))||"";const mr=picked?new MediaRecorder(vt,{mimeType:picked}):new MediaRecorder(vt);_cap.mrMime=mr.mimeType||picked||"audio/webm";_cap.mr=mr;_cap.mode="mr";mr.onstart=()=>{Se=[]};mr.ondataavailable=ev=>{if(ev.data&&ev.data.size>0){if((_cap.mr.state==="recording"&&e(z))||Ie)Se.push(ev.data);else{_cap.mrPre.push(ev.data);if(_cap.mrPre.length>_cap.mrPreMax)_cap.mrPre.shift()}}};mr.onstop=()=>{yt(!0)}};if(_e.audioWorklet&&typeof AudioWorkletNode==="function"){const srcCode="class P extends AudioWorkletProcessor{process(i){const c=i[0]?.[0];if(c&&c.length)this.port.postMessage(new Float32Array(c));return true}}registerProcessor(\'owui-pcm-cap\',P);";let bUrl=URL.createObjectURL(new Blob([srcCode],{type:"application/javascript"}));_e.audioWorklet.addModule(bUrl).then(()=>{URL.revokeObjectURL(bUrl);if(!_e||_e.state==="closed"||_cap.src!==xt)return;const wk=new AudioWorkletNode(_e,"owui-pcm-cap");wk.port.onmessage=ev=>{ev.data&&_pushPcm(ev.data)};xt.connect(wk);wk.connect(zg);_cap.wk=wk;_cap.mode="pcm"}).catch(()=>{try{URL.revokeObjectURL(bUrl)}catch{}initSp()||initMr()})}else{initSp()||initMr()}const pt=Qe.frequencyBinCount,Dt=new Uint8Array(pt),Qt=new Uint8Array(Qe.fftSize);let ga=Date.now();_cap.startVad=()=>{cancelAnimationFrame(_cap.raf);_cap.raf=0;ga=Date.now();r(z,!1);const Mt=()=>{if(!te||!d()||e(xe))return;if(_e&&_e.state==="suspended"&&Date.now()-_acResTs>1500){_acResTs=Date.now();_e.resume().catch(()=>{})}const _auCanListen=_auListenAllowed(),_ab=_auBlk()&&!_auCanListen,_busy=e(D)||_ab||e(_auRes)||e(_auSub)||e(_auAnsStt)||(!_auCanListen&&(e(ee)||((e(_srvBusy)||e(fe))&&!(c()?.voiceInterruption??!1))));_busy?(Qe.maxDecibels=0,Qe.minDecibels=-1):(Qe.minDecibels=Ct,Qe.maxDecibels=-30);Qe.getByteTimeDomainData(Qt),Qe.getByteFrequencyData(Dt),r(he,Ze(Qt)),_busy&&r(he,0),(e(D)||_ab||_busy)&&e(z)&&(r(z,!1),Ie=!1,Se=[],te&&te.state==="recording"&&te.stop()),!_busy&&_cap.mode!=="none"&&Dt.some(Yt=>Yt>0)&&(te&&te.state!=="recording"&&te.start(),e(z)||(e(_capRole)==="Assistant"&&_setCap("",""),r(z,!0),_auCur()?((e(_auVoiceSt)==="speaking_question"||e(_auVoiceSt)==="retrying")&&(_auVoiceStopPrompt(),r(_auVoiceSt,"listening_answer")),$e(!1)):$e()),ga=Date.now());if(e(z)&&Date.now()-ga>2e3&&(Ie=!0,te)){te.stop();return}_cap.raf=window.requestAnimationFrame(Mt)};_cap.raf=window.requestAnimationFrame(Mt)};_cap.startVad()}',
        'Be=(keepCtx=!1)=>{cancelAnimationFrame(_cap.raf);_cap.raf=0;_cap.vadSeq=(_cap.vadSeq||0)+1;_cap.startVad=null;try{_cap.wk&&(_cap.wk.port.onmessage=null,_cap.wk.disconnect())}catch{}try{_cap.sp&&(_cap.sp.onaudioprocess=null,_cap.sp.disconnect())}catch{}try{_cap.zg&&_cap.zg.disconnect()}catch{}try{_cap.src&&_cap.src.disconnect()}catch{}try{_cap.mr&&_cap.mr.state==="recording"&&_cap.mr.stop()}catch{}_cap.wk=null;_cap.sp=null;_cap.zg=null;_cap.src=null;_cap.mr=null;_cap.mode="none";_cap.rec=!1;_cap.segs=[];_cap.total=0;_cap.preN=0;_cap.preW=0;_cap.mrPre=[];if(!keepCtx){try{_e&&_e.state!=="closed"&&_e.close().catch(()=>{})}catch{}_e=void 0;r(_acSusp,!1)}},'
        'Ue=async()=>{if(_cap.devBound&&navigator.mediaDevices?.removeEventListener){navigator.mediaDevices.removeEventListener("devicechange",_onDevChg);_cap.devBound=!1}Ie=!1;_bindStdGesture(!1);Be(!1);q&&(q.getAudioTracks().forEach(function(vt){try{vt.onended=null,vt.stop()}catch{}}),q=null);_cap.streamId="";_cap.boundStreamId=""},'
        'Ze=vt=>{let xt=0;for(let Qe=0;Qe<vt.length;Qe++){const pt=(vt[Qe]-128)/128;xt+=pt*pt}return Math.sqrt(xt/vt.length)},'
        're=vt=>{Be(!0);const _AC=window.AudioContext||window.webkitAudioContext;if(!_e||_e.state==="closed"){_e=new _AC;try{_e.onstatechange=()=>{_syncAcSusp()}}catch{}}_e.state==="suspended"&&_e.resume().then(()=>_syncAcSusp()).catch(()=>{});_syncAcSusp();_cap.boundStreamId=vt.id||_cap.streamId;const xt=_e.createMediaStreamSource(vt),Qe=_e.createAnalyser();Qe.minDecibels=Ct;xt.connect(Qe);_cap.src=xt;const zg=_e.createGain();zg.gain.value=0;zg.connect(_e.destination);_cap.zg=zg;const initSp=()=>{if(_cap.mode!=="none"||!_e||_e.state==="closed"||_cap.src!==xt)return!1;if(typeof _e.createScriptProcessor==="function"){const sp=_e.createScriptProcessor(4096,1,1);sp.onaudioprocess=ev=>{const ch=ev.inputBuffer?.getChannelData?.(0);ch&&_pushPcm(ch)};xt.connect(sp);sp.connect(zg);_cap.sp=sp;_cap.mode="pcm";return!0}return!1},initMr=()=>{if(_cap.mode!=="none"||_cap.src!==xt||typeof MediaRecorder==="undefined")return!1;const mimes=["audio/webm;codecs=opus","audio/webm","audio/ogg;codecs=opus","audio/mp4"],picked=mimes.find(m=>!MediaRecorder.isTypeSupported||MediaRecorder.isTypeSupported(m))||"";const mr=picked?new MediaRecorder(vt,{mimeType:picked}):new MediaRecorder(vt);_cap.mrMime=mr.mimeType||picked||"audio/webm";_cap.mr=mr;_cap.mode="mr";mr.onstart=()=>{Se=[]};mr.ondataavailable=ev=>{if(ev.data&&ev.data.size>0){if((_cap.mr.state==="recording"&&e(z))||Ie)Se.push(ev.data);else{_cap.mrPre.push(ev.data);if(_cap.mrPre.length>_cap.mrPreMax)_cap.mrPre.shift()}}};mr.onstop=()=>{yt(!0)};return!0};if(_e.audioWorklet&&typeof AudioWorkletNode==="function"){const srcCode="class P extends AudioWorkletProcessor{process(i){const c=i[0]?.[0];if(c&&c.length)this.port.postMessage(new Float32Array(c));return true}}registerProcessor(\'owui-pcm-cap\',P);";let bUrl=URL.createObjectURL(new Blob([srcCode],{type:"application/javascript"}));let _awDone=!1;const _awTm=setTimeout(()=>{if(_awDone||_cap.src!==xt||_cap.mode!=="none")return;_awDone=!0;try{URL.revokeObjectURL(bUrl)}catch{}initSp()||initMr()},1500);_e.audioWorklet.addModule(bUrl).then(()=>{clearTimeout(_awTm);if(_awDone)return;_awDone=!0;try{URL.revokeObjectURL(bUrl)}catch{}if(!_e||_e.state==="closed"||_cap.src!==xt||_cap.mode!=="none")return;const wk=new AudioWorkletNode(_e,"owui-pcm-cap");wk.port.onmessage=ev=>{ev.data&&_pushPcm(ev.data)};xt.connect(wk);wk.connect(zg);_cap.wk=wk;_cap.mode="pcm"}).catch(()=>{clearTimeout(_awTm);if(_awDone)return;_awDone=!0;try{URL.revokeObjectURL(bUrl)}catch{}initSp()||initMr()})}else{initSp()||initMr()}const pt=Qe.frequencyBinCount,Dt=new Uint8Array(pt),Qt=new Uint8Array(Qe.fftSize);const _hasSp=(dt,rms)=>{if(rms>=0.025)return!0;let hits=0;const s0=dt.length>16?3:0;for(let k=s0;k<dt.length;k++){if(dt[k]>=12&&++hits>=3)return!0}return!1};let ga=Date.now(),_segStart=0;_cap.startVad=()=>{cancelAnimationFrame(_cap.raf);_cap.raf=0;const _vid=++_cap.vadSeq;ga=Date.now();_segStart=0;r(z,!1);const Mt=()=>{if(!te||!d()||e(xe)||!e(_voiceRunning)){if(!e(_voiceRunning)){e(z)&&r(z,!1);_segStart=0;Ie=!1;Se=[]}return}if(_vid!==_cap.vadSeq)return;if(_e&&_e.state==="suspended"&&Date.now()-_acResTs>1500){_acResTs=Date.now();_e.resume().then(()=>_syncAcSusp()).catch(()=>{})}_syncAcSusp();const _auCanListen=_auListenAllowed(),_ab=_auBlk()&&!_auCanListen,_busy=e(D)||_ab||e(_auRes)||e(_auSub)||e(_auAnsStt)||(!_auCanListen&&(e(ee)||((e(_srvBusy)||e(fe))&&!(c()?.voiceInterruption??!1))));_busy?(Qe.maxDecibels=0,Qe.minDecibels=-1):(Qe.minDecibels=Ct,Qe.maxDecibels=-30);Qe.getByteTimeDomainData(Qt),Qe.getByteFrequencyData(Dt);const _rms=Ze(Qt);r(he,_rms),_busy&&r(he,0);if((e(D)||_ab||_busy)&&e(z)){r(z,!1);_segStart=0;Ie=!1;Se=[];te&&te.state==="recording"&&te.stop()}const _spOn=!_busy&&_cap.mode!=="none"&&_hasSp(Dt,_rms);if(_spOn){te&&te.state!=="recording"&&te.start();if(!e(z)){_segStart=Date.now();e(_capRole)==="Assistant"&&_setCap("",""),r(z,!0),_auCur()?((e(_auVoiceSt)==="speaking_question"||e(_auVoiceSt)==="retrying")&&(_auVoiceStopPrompt(),r(_auVoiceSt,"listening_answer")),$e(!1)):$e()}ga=Date.now()}if(e(z)){const _silEnd=Date.now()-ga>2e3,_maxDurEnd=(_segStart&&Date.now()-_segStart>45e3)||(_cap.mode==="pcm"&&_cap.total>=_CAP_SR*45);if(_silEnd||_maxDurEnd){_segStart=0;if(te&&te.state==="recording"){Ie=!0;te.stop();return}r(z,!1);Ie=!1;Se=[]}}if(_vid===_cap.vadSeq)_cap.raf=window.requestAnimationFrame(Mt)};_cap.raf=window.requestAnimationFrame(Mt)};_cap.startVad()}',
        "G4 preserve unlocked AudioContext + harden VAD & RAF loop",
    )
    content = _replace_once(
        content,
        'Me.abort(),vt&&ie&&!_auCur()&&G()()',
        'Me.abort(),vt&&(ie||e(_srvBusy))&&!_auCur()&&G()()',
        "G4 $e abort active request when _srvBusy or ie",
    )
    content = _replace_once(
        content,
        'if(epoch===_auVoiceEpoch&&!sig.aborted&&_auCur()&&!e(xe)&&d()){',
        'if(epoch===_auVoiceEpoch&&!sig.aborted&&_auCur()&&!e(xe)&&d()&&e(_voiceRunning)){',
        "G4 _speakAskPromptText guard on _voiceRunning",
    )
    content = _replace_once(
        content,
        'ge=async vt=>{const{id:xt,content:Qe}=vt.detail||{};if(Fe===xt&&_ttsUserAbortedMsg!==xt){',
        'ge=async vt=>{const{id:xt,content:Qe}=vt.detail||{};if(Fe===xt&&_ttsUserAbortedMsg!==xt&&(e(_voiceRunning)||_auCur())){',
        "G4 ge ignore chunks when stopped",
    )
    content = _replace_once(
        content,
        'gn(async()=>{_auClr();',
        'gn(async()=>{++_llmEpBox.v;r(_voiceRunning,!1);_abortStdStt();_auClr();',
        "G4 unmount increments epoch & aborts STT",
    )
    return content


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", type=Path, default=DEFAULT_PATH)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    original = args.path.read_text(encoding="utf-8")
    updated = apply_voice_llm_readiness_patch(original)
    if not args.check and updated != original:
        args.path.write_text(updated, encoding="utf-8")
    sha256 = hashlib.sha256(updated.encode("utf-8")).hexdigest()
    print(f"path={args.path}")
    print(f"already_patched={original == updated and PATCH_MARKER in original}")
    print(f"sha256={sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
