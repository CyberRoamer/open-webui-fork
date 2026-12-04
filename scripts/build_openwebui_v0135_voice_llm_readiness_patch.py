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
    'window.__owuiSetVisible=(el,show,disp="inline-flex")=>{if(!el)return;el.classList.toggle("hidden",!show);el.style.display=show?disp:"none"};'
    "window.__owuiVoiceLlmSnap=null;const _ls=new Set;"
    "window.__owuiVoiceControlsLocked=!1;"
    "window.__owuiOnVoiceLlmSnap=fn=>{_ls.add(fn);if(window.__owuiVoiceLlmSnap)try{fn(window.__owuiVoiceLlmSnap)}catch{};return()=>_ls.delete(fn)};"
    "const _pub=sn=>{const prev=window.__owuiVoiceLlmSnap;if(sn&&!Array.isArray(sn.eligible_models)&&Array.isArray(prev?.eligible_models))sn={...sn,eligible_models:prev.eligible_models};window.__owuiVoiceLlmSnap=sn;for(const fn of _ls)try{fn(sn)}catch{}return sn};"
    'window.__owuiGetActiveEligibleId=sn=>{const act=String(sn?.active_model||"").trim();if(!act)return"";const ls=Array.isArray(sn?.eligible_models)?sn.eligible_models:[];if(ls.length){const hit=ls.find(m=>String(m?.id||"").trim().toLowerCase()===act.toLowerCase());return hit?String(hit.id||act).trim():""}return sn?.ready?act:""};'
    'window.__owuiApplyVoiceLockDom=(locked,els)=>{const lk=Boolean(locked);window.__owuiVoiceControlsLocked=lk;'
    'if(typeof window.__renderSpeechCoachLivePill==="function"&&!window.__renderSpeechCoachLivePill.__owuiWrapped){'
    'const _origSc=window.__renderSpeechCoachLivePill;'
    'const _wrSc=function(){const rs=_origSc.apply(this,arguments);window.__owuiApplyVoiceLockDom?.(Boolean(window.__owuiVoiceControlsLocked));return rs};'
    '_wrSc.__owuiWrapped=!0;window.__renderSpeechCoachLivePill=_wrSc}'
    'const sc=document.getElementById("speech-coach-live-container");'
    'if(sc){for(const el of sc.querySelectorAll("button, select, input")){el.disabled=lk;el.classList.toggle("opacity-50",lk);el.classList.toggle("cursor-not-allowed",lk);el.classList.toggle("pointer-events-none",lk)}}'
    'if(!els)return;'
    'if(els.sttSel)els.sttSel.disabled=lk;'
    'if(els.sttModel)els.sttModel.disabled=lk;'
    'if(els.sttCb){els.sttCb.disabled=lk||!els.sttLv}'
    'if(els.sttCbW){const cd=lk||!els.sttLv;els.sttCbW.classList.toggle("opacity-40",cd);els.sttCbW.classList.toggle("cursor-not-allowed",cd)}'
    'if(els.ttsSel)els.ttsSel.disabled=lk;'
    'if(els.ttsCb){els.ttsCb.disabled=lk||!els.ttsTl}'
    'if(els.ttsCbW){const cd=lk||!els.ttsTl;els.ttsCbW.classList.toggle("opacity-40",cd);els.ttsCbW.classList.toggle("cursor-not-allowed",cd)}'
    'if(els.syncBtn){els.syncBtn.disabled=lk;els.syncBtn.classList.toggle("opacity-50",lk)}'
    'if(els.sttPill)els.sttPill.classList.toggle("opacity-60",lk);'
    'if(els.ttsPill)els.ttsPill.classList.toggle("opacity-60",lk);'
    'if(els.rtSel)els.rtSel.disabled=Boolean(lk||els.rtBusy)};'
    'window.__owuiSyncVoiceLlmControls=(dom,sn,st)=>{const{selEl,loadBtn,toggleBtn}=dom||{};const cfg=st||{};'
    'const elList=Array.isArray(sn?.eligible_models)?sn.eligible_models:[];'
    'const actId=String(cfg.activeModel??window.__owuiGetActiveEligibleId(sn)??"").trim();'
    'let selVal=String(cfg.selectedModel||"").trim();'
    'if(selEl&&sn){selVal=window.__owuiFillVoiceLlmSelect(selEl,sn,selVal||actId||"")||""}'
    'else if(selEl&&selVal){selEl.value=selVal}'
    'const busy=Boolean(cfg.checking||cfg.loading),running=Boolean(cfg.listening);'
    'const hasActive=Boolean(actId&&(cfg.mode!=="realtime"||sn?.voice_pipeline_ready!==!1));'
    'const isSelLoaded=Boolean(selVal&&actId&&selVal.toLowerCase()===actId.toLowerCase()&&!busy);'
    'if(selEl)selEl.disabled=Boolean(busy||running||!elList.length);'
    'if(loadBtn){if(cfg.checking){loadBtn.textContent="Checking...";loadBtn.disabled=!0;loadBtn.style.backgroundColor="";loadBtn.style.color=""}'
    'else if(cfg.loading){loadBtn.textContent=sn?.status==="switching"?"Switching...":"Loading...";loadBtn.disabled=!0;loadBtn.style.backgroundColor="";loadBtn.style.color=""}'
    'else if(isSelLoaded){loadBtn.textContent="Ready";loadBtn.disabled=!0;loadBtn.style.backgroundColor="";loadBtn.style.color=""}'
    'else{loadBtn.textContent="Load";loadBtn.disabled=Boolean(running||!selVal);'
    'loadBtn.style.backgroundColor=loadBtn.disabled?"":"#2563eb";loadBtn.style.color=loadBtn.disabled?"":"#fff"}}'
    'if(toggleBtn){if(running){toggleBtn.textContent="Stop";toggleBtn.disabled=!1;toggleBtn.style.backgroundColor="#dc2626";toggleBtn.style.color="#fff"}'
    'else{toggleBtn.textContent="Start";toggleBtn.disabled=Boolean(busy||!hasActive);toggleBtn.style.backgroundColor="#059669";toggleBtn.style.color="#fff"}}};'
    'window.__owuiCheckVoiceLlm=async(model="",mode="standard",vmId="")=>{'
    'const q=new URLSearchParams({mode:String(mode||"standard")});'
    'if(model&&String(model).trim())q.set("model",String(model).trim());'
    'if(vmId&&String(vmId).trim())q.set("voice_model_id",String(vmId).trim());'
    'const r=await fetch(`/api/v1/audio/voice/readiness?${q.toString()}`,{headers:_hdr(!1)});'
    "const d=await r.json().catch(()=>null);"
    'if(!r.ok){const m=d?.detail?.message||d?.detail||`HTTP ${r.status}`;throw new Error(typeof m==="string"?m:JSON.stringify(m))}'
    "return _pub(d)};"
    'window.__owuiPrepareVoiceLlm=async(model="",mode="standard",vmId="")=>{'
    'const r=await fetch("/api/v1/audio/voice/prepare",{method:"POST",headers:_hdr(!0),'
    'body:JSON.stringify({model:model?String(model).trim():null,mode:String(mode||"standard"),voice_model_id:vmId?String(vmId).trim():null})});'
    "const d=await r.json().catch(()=>null);"
    'if(!r.ok){const det=d?.detail;const m=(typeof det==="object"?det?.message:det)||`HTTP ${r.status}`;'
    'throw Object.assign(new Error(typeof m==="string"?m:JSON.stringify(m)),{readiness:typeof det==="object"?det?.readiness:null})}'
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
    "window.__owuiVoiceLlmBadgeText=sn=>{"
    'if(!sn)return"Checking...";'
    'if(sn.ready)return"Ready";'
    'if(sn.loading||sn.status==="loading"||sn.status==="switching")return sn.status==="switching"?"Switching...":"Loading...";'
    'if(sn.status==="failed"||sn.status==="unavailable")return"Failed";'
    'if(sn.status==="selection_required")return"Select model";'
    'return sn.switch_required?"Switch needed":"Load needed"};'
    "window.__owuiEnsureVoiceLlmReady=async(mode,reqModel,onUpd,shouldAbort,opts)=>{"
    "const pollMs=Math.max(100,Number(opts?.pollMs??600)),timeoutMs=Math.max(1e3,Number(opts?.timeoutMs??12e4));"
    'const aborted=()=>typeof shouldAbort==="function"&&Boolean(shouldAbort()),emit=s=>typeof onUpd==="function"&&onUpd(s);'
    'let sn=await window.__owuiCheckVoiceLlm(reqModel||"",mode,opts?.voiceModelId||"");'
    "if(aborted())return null;emit(sn);if(sn?.ready)return sn;"
    "if(!sn?.selected_model&&!reqModel)return{...sn,needsSelection:!0};"
    'const tgt=String(reqModel||sn?.selected_model||"").trim();if(!tgt)return{...sn,needsSelection:!0};'
    'let prep=await window.__owuiPrepareVoiceLlm(tgt,mode,opts?.voiceModelId||"");'
    "if(aborted())return null;emit(prep);if(prep?.ready)return prep;"
    'if(prep?.status==="failed"||prep?.status==="unavailable")throw new Error(prep?.error?.message||`Model "${tgt}" unavailable`);'
    "const deadline=Date.now()+timeoutMs;let latest=prep;"
    "for(;Date.now()<deadline;){"
    "await new Promise(res=>setTimeout(res,Math.min(pollMs,Math.max(50,deadline-Date.now()))));"
    "if(aborted())return null;"
    'latest=await window.__owuiCheckVoiceLlm(tgt,mode,opts?.voiceModelId||"");'
    "if(aborted())return null;emit(latest);if(latest?.ready)return latest;"
    'if(latest?.status==="failed"||latest?.status==="unavailable")throw new Error(latest?.error?.message||`Failed loading "${tgt}"`)}'
    'throw new Error(`Timed out waiting for model "${tgt}" to become ready.`)};'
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
        '<div data-testid="call-llm-model-wrap" class="inline-flex items-center justify-center gap-1.5 max-w-full rounded-full bg-base-50/90 dark:bg-base-900/90 border border-base-200/70 dark:border-base-800 px-2.5 py-1 text-xs text-base-700 dark:text-base-200">'
        '<span class="opacity-70 shrink-0 whitespace-nowrap">LLM</span>'
        '<select aria-label="Conversational model" data-testid="call-llm-model" style="max-width:min(11.5rem,40vw);min-width:0;flex-shrink:1" class="bg-transparent text-xs font-medium outline-none cursor-pointer truncate disabled:opacity-50 disabled:cursor-not-allowed"></select>'
        '<button type="button" data-testid="call-llm-load" disabled class="shrink-0 whitespace-nowrap text-[11px] font-medium px-2 py-0.5 rounded-full bg-base-200/80 dark:bg-base-800 hover:bg-base-300/80 dark:hover:bg-base-700 disabled:opacity-50 disabled:cursor-not-allowed transition cursor-pointer">Checking...</button>'
        '<button type="button" data-testid="call-voice-toggle" disabled style="background-color:#059669;color:#fff" class="shrink-0 whitespace-nowrap text-[11px] font-semibold px-2.5 py-0.5 rounded-full disabled:opacity-50 disabled:cursor-not-allowed transition cursor-pointer">Start</button>'
        '</div>'
        '<div data-testid="call-rt-model-wrap" style="display:none" class="hidden items-center gap-1.5 max-w-full rounded-full bg-base-50/90 dark:bg-base-900/90 border border-base-200/70 dark:border-base-800 px-2.5 py-1 text-xs text-base-700 dark:text-base-200">'
        '<span class="opacity-70 shrink-0 whitespace-nowrap">Voice</span>'
        '<select aria-label="Realtime voice model" data-testid="call-realtime-model" style="max-width:min(10rem,45vw);min-width:0;flex-shrink:1" class="bg-transparent text-xs font-medium outline-none cursor-pointer truncate disabled:opacity-50 disabled:cursor-not-allowed"></select>'
        '</div>'
        '<div data-testid="call-stt-pill" class="inline-flex items-center justify-center gap-1.5 max-w-full rounded-full bg-base-50/90 dark:bg-base-900/90 border border-base-200/70 dark:border-base-800 px-2.5 py-1 text-xs text-base-700 dark:text-base-200">'
        '<span class="opacity-70 shrink-0 whitespace-nowrap">STT</span>'
        '<select aria-label="Speech recognition language" data-testid="call-stt-language" style="max-width:min(6rem,24vw);min-width:0;flex-shrink:1" class="bg-transparent text-xs font-medium outline-none cursor-pointer truncate disabled:opacity-50 disabled:cursor-not-allowed"></select>'
        '<select aria-label="Speech recognition model" data-testid="call-stt-model" title="Whisper STT model" style="max-width:min(6.75rem,28vw);min-width:0;flex-shrink:1" class="bg-transparent text-xs font-medium outline-none cursor-pointer truncate disabled:opacity-50 disabled:cursor-not-allowed pl-1.5 border-l border-base-200/70 dark:border-base-700/70"></select>'
        '<label data-testid="call-stt-enforce-wrap" class="inline-flex items-center gap-1 shrink-0 whitespace-nowrap pl-1.5 border-l border-base-200/70 dark:border-base-700/70 text-[11px] select-none cursor-pointer">'
        '<input type="checkbox" data-testid="call-stt-enforce" aria-label="Enforce STT language" class="rounded accent-blue-600 cursor-pointer shrink-0" />'
        '<span class="whitespace-nowrap">Enforce</span></label></div>'
        '<button type="button" data-testid="call-lang-sync" aria-label="Sync STT and TTS language" title="Sync STT & TTS language" class="inline-flex items-center gap-1 shrink-0 whitespace-nowrap rounded-full bg-base-50/90 dark:bg-base-900/90 border border-base-200/70 dark:border-base-800 px-2.5 py-1 text-xs font-medium text-base-700 dark:text-base-200 hover:bg-base-100 dark:hover:bg-base-800 disabled:opacity-50 disabled:cursor-not-allowed transition cursor-pointer">⇄ Sync</button>'
        '<div data-testid="call-tts-pill" class="inline-flex items-center justify-center gap-1.5 max-w-full rounded-full bg-base-50/90 dark:bg-base-900/90 border border-base-200/70 dark:border-base-800 px-2.5 py-1 text-xs text-base-700 dark:text-base-200">'
        '<span class="opacity-70 shrink-0 whitespace-nowrap">TTS</span>'
        '<select aria-label="Text to speech language" data-testid="call-tts-language" style="max-width:min(6rem,26vw);min-width:0;flex-shrink:1" class="bg-transparent text-xs font-medium outline-none cursor-pointer truncate disabled:opacity-50 disabled:cursor-not-allowed"></select>'
        '<label data-testid="call-tts-enforce-wrap" class="inline-flex items-center gap-1 shrink-0 whitespace-nowrap pl-1.5 border-l border-base-200/70 dark:border-base-700/70 text-[11px] select-none cursor-pointer">'
        '<input type="checkbox" data-testid="call-tts-enforce" aria-label="Enforce TTS language" class="rounded accent-blue-600 cursor-pointer shrink-0" />'
        '<span class="whitespace-nowrap">Enforce</span></label></div></div>'
    )
    content = _replace_once(content, old_stt_wrap, new_stt_wrap, "_sttWrap layout + shared LLM pill")

    # 3. G4 signals & explicit Load + Start/Stop lifecycle (no auto-listen / no auto-switch on change)
    old_g4_sig = (
        '_ttsLocal=u(_sttNorm(c()?.audio?.tts?.language)),_ttsEnforce=u(Boolean(c()?.audio?.tts?.enforceLanguage)),'
    )
    new_g4_sig = (
        '_ttsLocal=u(_sttNorm(c()?.audio?.tts?.language)),_ttsEnforce=u(Boolean(c()?.audio?.tts?.enforceLanguage)),'
        '_voiceRunning=u(!1),_llmChecking=u(!0),_llmReady=u(!1),_llmLoading=u(!1),_llmStatusText=u("Checking active model..."),_llmErr=u(""),_llmSel=u(""),_activeLlm=u(""),_llmEpBox={v:0},'
        '_initStdVoice=async()=>{const myEp=++_llmEpBox.v;r(_voiceRunning,!1);r(_llmErr,"");r(_llmChecking,!0);r(_llmLoading,!1);r(_llmStatusText,"Checking active model...");'
        'window.__owuiApplyVoiceLockDom?.(!1);try{await $a()}catch{}'
        'try{const st0=await window.__owuiCheckVoiceLlm("","standard");if(myEp!==_llmEpBox.v||!d()||e(xe))return;'
        'const actId=window.__owuiGetActiveEligibleId(st0);r(_activeLlm,actId);r(_llmReady,Boolean(actId));'
        'const elList=Array.isArray(st0?.eligible_models)?st0.eligible_models:[];'
        'if(actId){r(_llmSel,actId);window.dispatchEvent(new CustomEvent("owui:voice-select-llm",{detail:{modelId:actId}}));r(_llmStatusText,"")}'
        'else{const curChat=String(W()||"").trim();const mChat=curChat&&elList.find(m0=>String(m0.id||"").toLowerCase()===curChat.toLowerCase());'
        'r(_llmSel,mChat?mChat.id:"");r(_llmStatusText,st0?.progress?.message||"Select a model and click Load")}'
        'r(_llmChecking,!1)}catch(err){if(myEp!==_llmEpBox.v||!d()||e(xe))return;'
        'const msg=String(err?.message||err||"Failed checking voice models");r(_llmChecking,!1);r(_llmErr,msg);r(_llmStatusText,msg)}},'
        '_loadStdLlm=async()=>{const tgt=String(e(_llmSel)||"").trim();const curAct=String(e(_activeLlm)||"").trim();'
        'if(!tgt||e(_voiceRunning)||e(_llmLoading)||e(_llmChecking))return;'
        'if(curAct&&tgt.toLowerCase()===curAct.toLowerCase())return;'
        'const myEp=++_llmEpBox.v;r(_llmErr,"");r(_llmLoading,!0);r(_llmStatusText,`Loading ${tgt}...`);'
        'try{const readySn=await window.__owuiEnsureVoiceLlmReady("standard",tgt,sn=>{'
        'if(myEp!==_llmEpBox.v||!d()||e(xe))return;'
        'const actN=window.__owuiGetActiveEligibleId(sn);if(actN)r(_activeLlm,actN);'
        'r(_llmStatusText,sn?.progress?.message||(sn?.status==="switching"?`Switching to ${sn?.selected_model||tgt}...`:`Loading ${sn?.selected_model||tgt}...`))'
        '},()=>myEp!==_llmEpBox.v||!d()||e(xe));'
        'if(myEp!==_llmEpBox.v||!d()||e(xe)||!readySn)return;'
        'const finalId=String(window.__owuiGetActiveEligibleId(readySn)||readySn.active_model||readySn.selected_model||tgt).trim();'
        'r(_activeLlm,finalId);r(_llmSel,finalId);r(_llmReady,Boolean(finalId));r(_llmLoading,!1);r(_llmStatusText,"");'
        'finalId&&window.dispatchEvent(new CustomEvent("owui:voice-select-llm",{detail:{modelId:finalId}}))'
        '}catch(err){if(myEp!==_llmEpBox.v||!d()||e(xe))return;'
        'const msg=String(err?.message||err||"Model failed to load");'
        'try{const stC=await window.__owuiCheckVoiceLlm("","standard");if(myEp===_llmEpBox.v&&d()&&!e(xe)){const aC=window.__owuiGetActiveEligibleId(stC);r(_activeLlm,aC);r(_llmReady,Boolean(aC))}}catch{}'
        'r(_llmLoading,!1);r(_llmErr,msg);r(_llmStatusText,msg);Nt.error(msg)}},'
        '_toggleStdVoice=async()=>{if(e(_llmLoading)||e(_llmChecking))return;'
        'if(e(_voiceRunning)){++_llmEpBox.v;r(_voiceRunning,!1);r(D,!1);window.__owuiApplyVoiceLockDom?.(!1);try{await $e(!0)}catch{}try{await Ue()}catch{}r(_llmStatusText,"");return}'
        'const myEp=++_llmEpBox.v;r(_llmErr,"");r(_llmChecking,!0);r(_llmStatusText,"Verifying active model...");'
        'try{const st0=await window.__owuiCheckVoiceLlm("","standard");if(myEp!==_llmEpBox.v||!d()||e(xe))return;'
        'const actId=window.__owuiGetActiveEligibleId(st0);r(_llmChecking,!1);r(_activeLlm,actId);r(_llmReady,Boolean(actId));'
        'if(!actId){const msg="No active conversational model loaded. Select a model and click Load.";r(_llmErr,msg);r(_llmStatusText,msg);Nt.error(msg);return}'
        'r(_llmSel,actId);window.dispatchEvent(new CustomEvent("owui:voice-select-llm",{detail:{modelId:actId}}));'
        'r(_llmErr,"");r(_llmStatusText,"");r(_voiceRunning,!0);window.__owuiApplyVoiceLockDom?.(!0);'
        'await lt();if(myEp!==_llmEpBox.v||!d()||e(xe))return;'
        'if(!q){r(_voiceRunning,!1);window.__owuiApplyVoiceLockDom?.(!1)}'
        '}catch(err){if(myEp!==_llmEpBox.v||!d()||e(xe))return;'
        'r(_llmChecking,!1);r(_voiceRunning,!1);window.__owuiApplyVoiceLockDom?.(!1);const msg=String(err?.message||err||"Could not start listening");r(_llmErr,msg);Nt.error(msg)}},'
    )
    content = _replace_once(content, old_g4_sig, new_g4_sig, "G4 explicit Load + Start/Stop lifecycle")

    # 4. Replace initial G4 mic auto-start `lt()` with `_initStdVoice()`, guard Mute & cleanup
    old_g4_ys = 'return lt(),j().addEventListener("chat:start",ye)'
    new_g4_ys = 'return _initStdVoice(),j().addEventListener("chat:start",ye)'
    content = _replace_once(content, old_g4_ys, new_g4_ys, "G4 initStdVoice in Ys without auto-listening")

    old_g4_nt_ht = (
        'nt=()=>{if(me())return me().mute();r(D,!e(D)),e(D)&&e(z)&&(r(z,!1),Ie=!1,Se=[],te&&te.state==="recording"&&te.stop())};'
        'let gt=u(!1);const ht=vt=>{if(vt.key==="m"||vt.key==="M"){const xt=vt.target;xt.tagName!=="INPUT"&&xt.tagName!=="TEXTAREA"&&!xt.isContentEditable&&(vt.preventDefault(),nt())}};'
    )
    new_g4_nt_ht = (
        'nt=()=>{if(me())return me().mute();if(!e(_voiceRunning))return;r(D,!e(D)),e(D)&&e(z)&&(r(z,!1),Ie=!1,Se=[],te&&te.state==="recording"&&te.stop())};'
        'let gt=u(!1);const ht=vt=>{if(vt.key==="m"||vt.key==="M"){if(!me()&&!e(_voiceRunning))return;const xt=vt.target;xt.tagName!=="INPUT"&&xt.tagName!=="TEXTAREA"&&!xt.isContentEditable&&(vt.preventDefault(),nt())}};'
    )
    content = _replace_once(content, old_g4_nt_ht, new_g4_nt_ht, "G4 guard Mute & M hotkey when stopped")

    old_g4_gn = 'gn(async()=>{_auClr();window.__cleanupSpeechCoachUI?.();'
    new_g4_gn = 'gn(async()=>{_auClr();window.__owuiApplyVoiceLockDom?.(!1);window.__cleanupSpeechCoachUI?.();'
    content = _replace_once(content, old_g4_gn, new_g4_gn, "G4 unlock controls on unmount")

    old_g4_mute_btn = 'y(wa,"aria-label",qa)},[()=>(e(D),E(),t(()=>e(D)?E().t("Unmute"):E().t("Mute")))]),S("click",wa,nt)'
    new_g4_mute_btn = 'wa.disabled=!me()&&!e(_voiceRunning),wa.classList.toggle("opacity-50",Boolean(wa.disabled)),wa.classList.toggle("cursor-not-allowed",Boolean(wa.disabled)),y(wa,"aria-label",qa)},[()=>(e(D),E(),t(()=>e(D)?E().t("Unmute"):E().t("Mute")))]),S("click",wa,nt)'
    content = _replace_once(content, old_g4_mute_btn, new_g4_mute_btn, "G4 disable mute button when stopped")

    # 5. Wire G4 `_sttRender` to `call-llm-model`, `call-llm-load`, `call-voice-toggle`, and lock STT/TTS/Coach when running
    old_g4_render_head = (
        'var _sttRender=ot=>{var bt=_sttWrap(),'
        '_sel=bt.querySelector(\'[data-testid="call-stt-language"]\'),'
        '_mSel=bt.querySelector(\'[data-testid="call-stt-model"]\'),'
        '_sttCb=bt.querySelector(\'[data-testid="call-stt-enforce"]\'),'
        '_sttCbW=bt.querySelector(\'[data-testid="call-stt-enforce-wrap"]\'),'
        '_syncBtn=bt.querySelector(\'[data-testid="call-lang-sync"]\'),'
        '_tSel=bt.querySelector(\'[data-testid="call-tts-language"]\'),'
        '_ttsCb=bt.querySelector(\'[data-testid="call-tts-enforce"]\'),'
        '_ttsCbW=bt.querySelector(\'[data-testid="call-tts-enforce-wrap"]\'),'
    )
    new_g4_render_head = (
        'var _sttRender=ot=>{var bt=_sttWrap(),'
        '_llmSelEl=bt.querySelector(\'[data-testid="call-llm-model"]\'),'
        '_llmLoadBtn=bt.querySelector(\'[data-testid="call-llm-load"]\'),'
        '_voiceToggleBtn=bt.querySelector(\'[data-testid="call-voice-toggle"]\'),'
        '_sttPill=bt.querySelector(\'[data-testid="call-stt-pill"]\'),'
        '_ttsPill=bt.querySelector(\'[data-testid="call-tts-pill"]\'),'
        '_sel=bt.querySelector(\'[data-testid="call-stt-language"]\'),'
        '_mSel=bt.querySelector(\'[data-testid="call-stt-model"]\'),'
        '_sttCb=bt.querySelector(\'[data-testid="call-stt-enforce"]\'),'
        '_sttCbW=bt.querySelector(\'[data-testid="call-stt-enforce-wrap"]\'),'
        '_syncBtn=bt.querySelector(\'[data-testid="call-lang-sync"]\'),'
        '_tSel=bt.querySelector(\'[data-testid="call-tts-language"]\'),'
        '_ttsCb=bt.querySelector(\'[data-testid="call-tts-enforce"]\'),'
        '_ttsCbW=bt.querySelector(\'[data-testid="call-tts-enforce-wrap"]\'),'
    )
    content = _replace_once(content, old_g4_render_head, new_g4_render_head, "G4 _sttRender controls query")

    old_g4_render_tail = (
        '_syncBtn&&S("click",_syncBtn,()=>{_syncSttTtsLang()});'
        'f(()=>{const lv=_sttNorm(e(_sttLocal)),tl=_sttNorm(e(_ttsLocal)),mv=_effSttModel(),se=Boolean(e(_sttEnforce)),te0=Boolean(e(_ttsEnforce)),cr=e(_capRole),ct0=e(_capText);'
        'if(_sel&&_sel.value!==lv)_sel.value=lv;if(_mSel&&_mSel.value!==mv)_mSel.value=mv;'
        'if(_sttCb){_sttCb.checked=se;_sttCb.disabled=!lv;_sttCbW&&(_sttCbW.classList.toggle("opacity-40",!lv),_sttCbW.classList.toggle("cursor-not-allowed",!lv))}'
        'if(_tSel&&_tSel.value!==tl)_tSel.value=tl;'
        'if(_ttsCb){_ttsCb.checked=te0;_ttsCb.disabled=!tl;_ttsCbW&&(_ttsCbW.classList.toggle("opacity-40",!tl),_ttsCbW.classList.toggle("cursor-not-allowed",!tl))}'
        'if(_capBox){_capBox.classList.toggle("hidden",!ct0);if(_capREl){'
    )
    new_g4_render_tail = (
        '_syncBtn&&S("click",_syncBtn,()=>{e(_voiceRunning)||_syncSttTtsLang()});'
        '_llmSelEl&&S("change",_llmSelEl,()=>{if(e(_voiceRunning)||e(_llmLoading)||e(_llmChecking))return;const next=String(_llmSelEl.value||"").trim();r(_llmSel,next);r(_llmErr,"")});'
        '_llmLoadBtn&&S("click",_llmLoadBtn,()=>{_loadStdLlm()});'
        '_voiceToggleBtn&&S("click",_voiceToggleBtn,()=>{_toggleStdVoice()});'
        'const _syncG4Ui=sn=>{window.__owuiSyncVoiceLlmControls({selEl:_llmSelEl,loadBtn:_llmLoadBtn,toggleBtn:_voiceToggleBtn},sn,{selectedModel:e(_llmSel),activeModel:e(_activeLlm),checking:e(_llmChecking),loading:e(_llmLoading),listening:e(_voiceRunning),mode:"standard"})};'
        'window.__owuiOnVoiceLlmSnap(sn=>{_syncG4Ui(sn)});'
        'f(()=>{const lv=_sttNorm(e(_sttLocal)),tl=_sttNorm(e(_ttsLocal)),mv=_effSttModel(),se=Boolean(e(_sttEnforce)),te0=Boolean(e(_ttsEnforce)),cr=e(_capRole),ct0=e(_capText),lk=Boolean(e(_voiceRunning));'
        '_syncG4Ui(window.__owuiVoiceLlmSnap);'
        'if(_sel&&_sel.value!==lv)_sel.value=lv;if(_mSel&&_mSel.value!==mv)_mSel.value=mv;'
        'if(_sttCb)_sttCb.checked=se;if(_tSel&&_tSel.value!==tl)_tSel.value=tl;if(_ttsCb)_ttsCb.checked=te0;'
        'window.__owuiApplyVoiceLockDom(lk,{sttPill:_sttPill,ttsPill:_ttsPill,sttSel:_sel,sttModel:_mSel,sttCb:_sttCb,sttCbW:_sttCbW,sttLv:Boolean(lv),ttsSel:_tSel,ttsCb:_ttsCb,ttsCbW:_ttsCbW,ttsTl:Boolean(tl),syncBtn:_syncBtn});'
        'if(_capBox){_capBox.classList.toggle("hidden",!ct0);if(_capREl){'
    )
    content = _replace_once(content, old_g4_render_tail, new_g4_render_tail, "G4 _sttRender Load/Start/Stop + section locking")

    # 6. Show truthful status in G4 `sa` & retry Load on error tap when stopped
    old_g4_sa = 'sa=ot=>{var bt=cn();f(jt=>g(bt,jt),[()=>(E(),t(()=>E().t("Listening...")))]),l(ot,bt)}'
    new_g4_sa = (
        'sa=ot=>{var bt=cn();f(jt=>g(bt,jt),[()=>(e(_voiceRunning)?(E(),t(()=>E().t("Listening..."))):(e(_llmStatusText)||(e(_activeLlm)?"Ready — click Start":"Select a model and click Load")))]),l(ot,bt)}'
    )
    content = _replace_once(content, old_g4_sa, new_g4_sa, "G4 sa status reflects started vs stopped")

    old_g4_ft_click = 'S("click",Ft,()=>{e(fe)&&$e()})'
    new_g4_ft_click = 'S("click",Ft,()=>{if(!e(_voiceRunning)&&e(_llmErr)){_loadStdLlm();return}e(_voiceRunning)&&e(fe)&&$e()})'
    content = _replace_once(content, old_g4_ft_click, new_g4_ft_click, "G4 Ft click retry Load when stopped")

    # 7. Update t3 status label + Retry + `_rtMW` + `_livePill` + explicit Load & Start/Stop + lock STT/TTS/Voice when running
    old_t3_status = (
        'br.connecting?d().t("Connecting..."):br.speaking?d().t("Speaking"):br.askUser?.active?"Waiting for your input":br.muted?d().t("Microphone off"):d().t("Listening")'
    )
    new_t3_status = (
        'br.connecting?d().t("Connecting..."):!br.connected?(br.llmChecking?"Checking active model...":br.llmBusy?(br.liveDetail||"Loading model..."):br.activeLlmId?"Ready — click Start":"Select a model and click Load"):br.speaking?d().t("Speaking"):br.askUser?.active?"Waiting for your input":br.muted?d().t("Microphone off"):d().t("Listening")'
    )
    content = _replace_once(content, old_t3_status, new_t3_status, "t3 stopped vs listening status label")

    old_t3_retry = 'S("click",Ne,()=>{const br=C();br.connecting||br.connected||br.reconnecting||br.connect(localStorage.token)})'
    new_t3_retry = 'S("click",Ne,()=>{const br=C();if(br.connecting||br.connected||br.reconnecting||br.llmBusy)return;if(typeof window.__owuiStartRealtimeVoice==="function")window.__owuiStartRealtimeVoice();else br.connect(localStorage.token)})'
    content = _replace_once(content, old_t3_retry, new_t3_retry, "t3 Retry delegates to __owuiStartRealtimeVoice")

    old_t3_rtmw = (
        '_rtMW&&_rtMW.classList.remove("hidden");'
        'const _applyRtModels=cat=>{if(!_rtMSel||!cat)return;'
    )
    new_t3_rtmw = (
        'window.__owuiSetVisible(_rtMW,!0,"inline-flex");'
        'const _rtLlmSelEl=_sttEl.querySelector(\'[data-testid="call-llm-model"]\'),'
        '_rtLoadBtn=_sttEl.querySelector(\'[data-testid="call-llm-load"]\'),'
        '_rtToggleBtn=_sttEl.querySelector(\'[data-testid="call-voice-toggle"]\'),'
        '_rtSttPill=_sttEl.querySelector(\'[data-testid="call-stt-pill"]\'),'
        '_rtTtsPill=_sttEl.querySelector(\'[data-testid="call-tts-pill"]\');'
        'const _applyRtLlmDom=sn=>{const br=C();const liveOn=Boolean(br?.connected||br?.connecting||br?.reconnecting);'
        'const actId=String(br?.activeLlmId??window.__owuiGetActiveEligibleId(sn)??"").trim();'
        'const selId=String(br?.selectedLlmId||actId||"").trim();'
        'window.__owuiSyncVoiceLlmControls({selEl:_rtLlmSelEl,loadBtn:_rtLoadBtn,toggleBtn:_rtToggleBtn},sn,{selectedModel:selId,activeModel:actId,checking:Boolean(br?.llmChecking),loading:Boolean(br?.llmBusy),listening:liveOn,mode:"realtime"})};'
        'window.__owuiOnVoiceLlmSnap(_applyRtLlmDom);'
        '_rtLlmSelEl&&S("change",_rtLlmSelEl,()=>{const br=C();if(!br||br.connected||br.connecting||br.reconnecting||br.llmBusy||br.llmChecking)return;br.selectedLlmId=String(_rtLlmSelEl.value||"").trim();br.llmErr="";br.options.change()});'
        '_rtLoadBtn&&S("click",_rtLoadBtn,()=>{const br=C();const sel=String(br?.selectedLlmId||_rtLlmSelEl?.value||"").trim();if(sel&&typeof window.__owuiLoadRealtimeLlm==="function")window.__owuiLoadRealtimeLlm(sel)});'
        '_rtToggleBtn&&S("click",_rtToggleBtn,()=>{const br=C();const liveOn=Boolean(br?.connected||br?.connecting||br?.reconnecting);if(liveOn){window.__owuiStopRealtimeVoice?.()}else{window.__owuiStartRealtimeVoice?.()}});'
        'const _applyRtModels=cat=>{if(!_rtMSel||!cat)return;'
    )
    content = _replace_once(content, old_t3_rtmw, new_t3_rtmw, "t3 shared Load + Start/Stop wiring")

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
        'D&&D.appendChild(_livePill);J(()=>(h(C())),()=>{const br=C(),ls=br?.liveState||"";'
        '_applyRtLlmDom(window.__owuiVoiceLlmSnap);'
        'if(_livePill){const meta=window.__owuiLiveStateMeta?window.__owuiLiveStateMeta(ls,br?.liveDetail):{label:ls};'
        'const showPill=Boolean(ls);window.__owuiSetVisible(_livePill,showPill,"inline-flex");'
        '_livePill.setAttribute("data-live-state",ls);_livePill.textContent=meta.label||""}});'
    )
    content = _replace_once(content, old_t3_livepill, new_t3_livepill, "t3 _livePill visibility fix")

    old_t3_stt_lock = (
        'J(()=>(h(_rtSt()),h(C())),()=>{const br=C(),au=_rtSt()?.audio||{},lv=_rtN(au.stt?.language),tl=_rtN(au.tts?.language),mv=_effRtSttModel(),se=Boolean(au.stt?.enforceLanguage),te0=Boolean(au.tts?.enforceLanguage),cr=br?.captionRole||"",ct0=String(br?.captionText||"").trim();'
        'if(_sel&&_sel.value!==lv)_sel.value=lv;if(_mSel&&_mSel.value!==mv)_mSel.value=mv;'
        'if(_sttCb){_sttCb.checked=se;_sttCb.disabled=!lv;_sttCbW&&(_sttCbW.classList.toggle("opacity-40",!lv),_sttCbW.classList.toggle("cursor-not-allowed",!lv))}'
        'if(_tSel&&_tSel.value!==tl)_tSel.value=tl;'
        'if(_ttsCb){_ttsCb.checked=te0;_ttsCb.disabled=!tl;_ttsCbW&&(_ttsCbW.classList.toggle("opacity-40",!tl),_ttsCbW.classList.toggle("cursor-not-allowed",!tl))}'
    )
    new_t3_stt_lock = (
        'J(()=>(h(_rtSt()),h(C())),()=>{const br=C(),au=_rtSt()?.audio||{},lv=_rtN(au.stt?.language),tl=_rtN(au.tts?.language),mv=_effRtSttModel(),se=Boolean(au.stt?.enforceLanguage),te0=Boolean(au.tts?.enforceLanguage),cr=br?.captionRole||"",ct0=String(br?.captionText||"").trim(),'
        'lk=Boolean(br?.connected||br?.connecting||br?.reconnecting);'
        'if(_sel&&_sel.value!==lv)_sel.value=lv;if(_mSel&&_mSel.value!==mv)_mSel.value=mv;'
        'if(_sttCb)_sttCb.checked=se;if(_tSel&&_tSel.value!==tl)_tSel.value=tl;if(_ttsCb)_ttsCb.checked=te0;'
        'window.__owuiApplyVoiceLockDom(lk,{sttPill:_rtSttPill,ttsPill:_rtTtsPill,sttSel:_sel,sttModel:_mSel,sttCb:_sttCb,sttCbW:_sttCbW,sttLv:Boolean(lv),ttsSel:_tSel,ttsCb:_ttsCb,ttsCbW:_ttsCbW,ttsTl:Boolean(tl),syncBtn:_syncBtn,rtSel:_rtMSel,rtBusy:Boolean(br?.llmBusy||br?.llmChecking)});'
    )
    content = _replace_once(content, old_t3_stt_lock, new_t3_stt_lock, "t3 lock STT/TTS/Voice/Coach when running")

    # 8. Chat `Br` update listener (`owui:voice-select-llm`) next to C2 registration
    old_chat_c2_tail = 'error:_=>Nt.error(_)})),()=>e(_t)?.end()));'
    new_chat_c2_tail = (
        'error:_=>Nt.error(_)})),(()=>{const _onVoiceSel=ev=>{const want=String(ev?.detail?.modelId||"").trim();'
        'if(!want)return;const all=m()??[];const mt=all.find(x=>x.id===want)||all.find(x=>String(x.id||"").toLowerCase()===want.toLowerCase())||all.find(x=>String(x.name||"").toLowerCase()===want.toLowerCase());'
        'const tgt=mt?mt.id:want;if(e(Br)?.[0]!==tgt)r(Br,[tgt])};'
        'window.addEventListener("owui:voice-select-llm",_onVoiceSel);'
        'return()=>{window.removeEventListener("owui:voice-select-llm",_onVoiceSel);e(_t)?.end()}})()));'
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
        'br.llmChecking=!0;br.llmErr="";br.error="";br._setLiveState?.("checking_availability","Verifying active conversational model...");'
        'try{const st0=await window.__owuiCheckVoiceLlm("","realtime",vmSel);if(ep!==_rtLlmEp)return;'
        'const actId=window.__owuiGetActiveEligibleId(st0);br.llmChecking=!1;br.activeLlmId=actId;'
        'if(!actId||st0?.voice_pipeline_ready===!1){'
        'const msg=st0?.voice_pipeline_error||"No active conversational model loaded. Select a model and click Load.";'
        'br.llmErr=msg;br._setLiveState?.("model_unavailable",msg);Nt.error(msg);return}'
        'br.selectedLlmId=actId;window.dispatchEvent(new CustomEvent("owui:voice-select-llm",{detail:{modelId:actId}}));'
        'br._setLiveState?.("","");br.options.change();br.connect(localStorage.token)'
        '}catch(err){if(ep!==_rtLlmEp)return;'
        'br.llmChecking=!1;const msg=String(err?.message||err||"Could not start live mode");br.llmErr=msg;br._setLiveState?.("session_failed",msg);Nt.error(msg)}};'
        'const _stopRtVoice=()=>{++_rtLlmEp;const br=E();r(_rtLlmBusy,!1);if(br){br.llmBusy=!1;br.llmChecking=!1;br.end()}window.__owuiApplyVoiceLockDom?.(!1)};'
        'Ys(()=>{window.__owuiLoadRealtimeLlm=_loadRtLlm;window.__owuiStartRealtimeVoice=_startRtVoice;window.__owuiStopRealtimeVoice=_stopRtVoice;'
        'if(b(E()?.connected||E()?.connecting||a()?.audio?.realtime?.enabled?"bridge":"current"),b()==="bridge")_initRt();'
        'else if(a()?.audio?.stt?.engine==="web"){Nt.error(d().t("Call feature is not supported when using Web STT engine")),G();return}'
        'r(j,!0);return()=>{window.__owuiLoadRealtimeLlm=null;window.__owuiStartRealtimeVoice=null;window.__owuiStopRealtimeVoice=null;window.__owuiApplyVoiceLockDom?.(!1);++_rtLlmEp}}),'
    )
    content = _replace_once(content, old_a3_ys, new_a3_ys, "a3 explicit Load + Start/Stop for Realtime Live Mode")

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
