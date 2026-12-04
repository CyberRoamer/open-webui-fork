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
    "window.__owuiOnVoiceLlmSnap=fn=>{_ls.add(fn);if(window.__owuiVoiceLlmSnap)try{fn(window.__owuiVoiceLlmSnap)}catch{};return()=>_ls.delete(fn)};"
    "const _pub=sn=>{window.__owuiVoiceLlmSnap=sn;for(const fn of _ls)try{fn(sn)}catch{}return sn};"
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
    "el.replaceChildren();"
    'if(!list.length){const op=document.createElement("option");op.value="";op.disabled=!0;op.textContent="No eligible LLM models";el.appendChild(op);return""}'
    'if(!actId&&!pref){const ph=document.createElement("option");ph.value="";ph.disabled=!0;ph.textContent="Select conversational model...";el.appendChild(ph)}'
    'let mPref="",mAct="";'
    "for(const m of list){"
    'const id0=String(m.id||"").trim();if(!id0)continue;'
    'const op=document.createElement("option");op.value=id0;'
    "const base=String(m.display_name||m.name||id0),isAct=Boolean(actId&&id0.toLowerCase()===actId.toLowerCase());"
    "op.textContent=isAct?`${base} (Active / Ready)`:base;"
    "if(isAct)mAct=id0;if(pref&&id0.toLowerCase()===pref.toLowerCase())mPref=id0;"
    "el.appendChild(op)}"
    'el.value=mPref||mAct||"";return el.value};'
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
        '<select aria-label="Conversational model" data-testid="call-llm-model" style="max-width:min(13rem,52vw);min-width:0;flex-shrink:1" class="bg-transparent text-xs font-medium outline-none cursor-pointer truncate"></select>'
        '<span data-testid="call-llm-status" class="shrink-0 whitespace-nowrap text-[11px] font-medium px-1.5 py-0.5 rounded-full bg-base-200/70 dark:bg-base-800">Checking...</span>'
        '</div>'
        '<div data-testid="call-rt-model-wrap" style="display:none" class="hidden items-center gap-1.5 max-w-full rounded-full bg-base-50/90 dark:bg-base-900/90 border border-base-200/70 dark:border-base-800 px-2.5 py-1 text-xs text-base-700 dark:text-base-200">'
        '<span class="opacity-70 shrink-0 whitespace-nowrap">Voice</span>'
        '<select aria-label="Realtime voice model" data-testid="call-realtime-model" style="max-width:min(10rem,45vw);min-width:0;flex-shrink:1" class="bg-transparent text-xs font-medium outline-none cursor-pointer truncate"></select>'
        '</div>'
        '<div class="inline-flex items-center justify-center gap-1.5 max-w-full rounded-full bg-base-50/90 dark:bg-base-900/90 border border-base-200/70 dark:border-base-800 px-2.5 py-1 text-xs text-base-700 dark:text-base-200">'
        '<span class="opacity-70 shrink-0 whitespace-nowrap">STT</span>'
        '<select aria-label="Speech recognition language" data-testid="call-stt-language" style="max-width:min(6rem,24vw);min-width:0;flex-shrink:1" class="bg-transparent text-xs font-medium outline-none cursor-pointer truncate"></select>'
        '<select aria-label="Speech recognition model" data-testid="call-stt-model" title="Whisper STT model" style="max-width:min(6.75rem,28vw);min-width:0;flex-shrink:1" class="bg-transparent text-xs font-medium outline-none cursor-pointer truncate pl-1.5 border-l border-base-200/70 dark:border-base-700/70"></select>'
        '<label data-testid="call-stt-enforce-wrap" class="inline-flex items-center gap-1 shrink-0 whitespace-nowrap pl-1.5 border-l border-base-200/70 dark:border-base-700/70 text-[11px] select-none cursor-pointer">'
        '<input type="checkbox" data-testid="call-stt-enforce" aria-label="Enforce STT language" class="rounded accent-blue-600 cursor-pointer shrink-0" />'
        '<span class="whitespace-nowrap">Enforce</span></label></div>'
        '<button type="button" data-testid="call-lang-sync" aria-label="Sync STT and TTS language" title="Sync STT & TTS language" class="inline-flex items-center gap-1 shrink-0 whitespace-nowrap rounded-full bg-base-50/90 dark:bg-base-900/90 border border-base-200/70 dark:border-base-800 px-2.5 py-1 text-xs font-medium text-base-700 dark:text-base-200 hover:bg-base-100 dark:hover:bg-base-800 transition cursor-pointer">⇄ Sync</button>'
        '<div class="inline-flex items-center justify-center gap-1.5 max-w-full rounded-full bg-base-50/90 dark:bg-base-900/90 border border-base-200/70 dark:border-base-800 px-2.5 py-1 text-xs text-base-700 dark:text-base-200">'
        '<span class="opacity-70 shrink-0 whitespace-nowrap">TTS</span>'
        '<select aria-label="Text to speech language" data-testid="call-tts-language" style="max-width:min(6rem,26vw);min-width:0;flex-shrink:1" class="bg-transparent text-xs font-medium outline-none cursor-pointer truncate"></select>'
        '<label data-testid="call-tts-enforce-wrap" class="inline-flex items-center gap-1 shrink-0 whitespace-nowrap pl-1.5 border-l border-base-200/70 dark:border-base-700/70 text-[11px] select-none cursor-pointer">'
        '<input type="checkbox" data-testid="call-tts-enforce" aria-label="Enforce TTS language" class="rounded accent-blue-600 cursor-pointer shrink-0" />'
        '<span class="whitespace-nowrap">Enforce</span></label></div></div>'
    )
    content = _replace_once(content, old_stt_wrap, new_stt_wrap, "_sttWrap layout + shared LLM pill")

    # 3. G4 signals & readiness-gated mic startup + LLM switching
    old_g4_sig = (
        '_ttsLocal=u(_sttNorm(c()?.audio?.tts?.language)),_ttsEnforce=u(Boolean(c()?.audio?.tts?.enforceLanguage)),'
    )
    new_g4_sig = (
        '_ttsLocal=u(_sttNorm(c()?.audio?.tts?.language)),_ttsEnforce=u(Boolean(c()?.audio?.tts?.enforceLanguage)),'
        '_llmReady=u(!1),_llmLoading=u(!1),_llmStatusText=u("Checking active model..."),_llmErr=u(""),_llmSel=u(""),_llmEpBox={v:0},'
        '_syncLlmDom=(selEl,stEl,sn,selVal,busy,errTxt)=>{'
        'if(selEl&&sn){window.__owuiFillVoiceLlmSelect(selEl,sn,selVal||"");selEl.disabled=Boolean(busy)}'
        'if(stEl){stEl.textContent=errTxt?"Failed":(sn?window.__owuiVoiceLlmBadgeText(sn):(busy?"Checking...":"Ready"))}},'
        '_selectAndPrepareStdLlm=async(pickedModel,isUserPick=!1)=>{'
        'const myEp=++_llmEpBox.v;r(_llmErr,"");r(_llmReady,!1);r(_llmLoading,!0);'
        'r(_llmStatusText,pickedModel?`Checking ${pickedModel}...`:"Checking active model...");'
        'try{await $a();await $e()}catch{}'
        'try{'
        'let initReq=String(pickedModel||"").trim();'
        'if(!initReq&&!isUserPick){'
        'const st0=await window.__owuiCheckVoiceLlm("","standard");'
        'if(myEp!==_llmEpBox.v||!d()||e(xe))return;'
        'const elList=Array.isArray(st0?.eligible_models)?st0.eligible_models:[];'
        'if(st0?.active_model&&st0?.ready){'
        'r(_llmSel,st0.active_model);'
        'window.dispatchEvent(new CustomEvent("owui:voice-select-llm",{detail:{modelId:st0.active_model}}));'
        'r(_llmReady,!0);r(_llmLoading,!1);r(_llmStatusText,"");lt();return}'
        'const curChat=String(W()||"").trim();'
        'const mChat=curChat&&elList.find(m0=>String(m0.id||"").toLowerCase()===curChat.toLowerCase());'
        'if(mChat){initReq=mChat.id}'
        'else{r(_llmSel,"");r(_llmLoading,!1);r(_llmStatusText,st0?.progress?.message||"Select a model to load");return}'
        '}'
        'r(_llmSel,initReq);'
        'const readySn=await window.__owuiEnsureVoiceLlmReady("standard",initReq,sn=>{'
        'if(myEp!==_llmEpBox.v||!d()||e(xe))return;'
        'if(sn?.selected_model)r(_llmSel,sn.selected_model);'
        'r(_llmStatusText,sn?.progress?.message||(sn?.status==="switching"?`Switching to ${sn?.selected_model||initReq}...`:`Loading ${sn?.selected_model||initReq}...`))'
        '},()=>myEp!==_llmEpBox.v||!d()||e(xe));'
        'if(myEp!==_llmEpBox.v||!d()||e(xe)||!readySn)return;'
        'if(readySn.needsSelection){r(_llmLoading,!1);r(_llmStatusText,readySn?.progress?.message||"Select a model to load");return}'
        'const finalId=String(readySn.selected_model||readySn.active_model||initReq).trim();'
        'r(_llmSel,finalId);'
        'window.dispatchEvent(new CustomEvent("owui:voice-select-llm",{detail:{modelId:finalId}}));'
        'r(_llmReady,!0);r(_llmLoading,!1);r(_llmStatusText,"");lt()'
        '}catch(err){'
        'if(myEp!==_llmEpBox.v||!d()||e(xe))return;'
        'const msg=String(err?.message||err||"Model failed to load");'
        'r(_llmReady,!1);r(_llmLoading,!1);r(_llmErr,msg);r(_llmStatusText,`${msg} (tap to retry)`);Nt.error(msg)'
        '}},'
    )
    content = _replace_once(content, old_g4_sig, new_g4_sig, "G4 _selectAndPrepareStdLlm signals")

    # 4. Gate G4 initial mic startup `lt()` inside `Ys` behind `_selectAndPrepareStdLlm("", !1)`
    old_g4_ys = 'return lt(),j().addEventListener("chat:start",ye)'
    new_g4_ys = 'return _selectAndPrepareStdLlm("",!1),j().addEventListener("chat:start",ye)'
    content = _replace_once(content, old_g4_ys, new_g4_ys, "G4 gate Ys mic startup behind readiness")

    # 5. Wire G4 `_sttRender` to `call-llm-model` and `call-llm-status`
    old_g4_render_head = (
        'var _sttRender=ot=>{var bt=_sttWrap(),'
        '_sel=bt.querySelector(\'[data-testid="call-stt-language"]\'),'
    )
    new_g4_render_head = (
        'var _sttRender=ot=>{var bt=_sttWrap(),'
        '_llmSelEl=bt.querySelector(\'[data-testid="call-llm-model"]\'),'
        '_llmStEl=bt.querySelector(\'[data-testid="call-llm-status"]\'),'
        '_sel=bt.querySelector(\'[data-testid="call-stt-language"]\'),'
    )
    content = _replace_once(content, old_g4_render_head, new_g4_render_head, "G4 _sttRender LLM query")

    old_g4_render_sync = '_syncBtn&&S("click",_syncBtn,()=>{_syncSttTtsLang()});'
    new_g4_render_sync = (
        '_syncBtn&&S("click",_syncBtn,()=>{_syncSttTtsLang()});'
        '_llmSelEl&&S("change",_llmSelEl,()=>{const next=String(_llmSelEl.value||"").trim();next&&_selectAndPrepareStdLlm(next,!0)});'
        'window.__owuiOnVoiceLlmSnap(sn=>{_syncLlmDom(_llmSelEl,_llmStEl,sn,e(_llmSel),e(_llmLoading),e(_llmErr))});'
        'f(()=>{_syncLlmDom(_llmSelEl,_llmStEl,window.__owuiVoiceLlmSnap,e(_llmSel),e(_llmLoading),e(_llmErr))});'
    )
    content = _replace_once(content, old_g4_render_sync, new_g4_render_sync, "G4 _sttRender LLM wire")

    # 6. Show G4 model loading/switching/error state in `sa` & allow Ft tap-to-retry on load error
    old_g4_sa = 'sa=ot=>{var bt=cn();f(jt=>g(bt,jt),[()=>(E(),t(()=>E().t("Listening...")))]),l(ot,bt)}'
    new_g4_sa = (
        'sa=ot=>{var bt=cn();f(jt=>g(bt,jt),[()=>(!e(_llmReady)?(e(_llmStatusText)||(E(),t(()=>E().t("Preparing model...")))):(E(),t(()=>E().t("Listening..."))))]),l(ot,bt)}'
    )
    content = _replace_once(content, old_g4_sa, new_g4_sa, "G4 sa status reflects LLM preparation")

    old_g4_ft_click = 'S("click",Ft,()=>{e(fe)&&$e()})'
    new_g4_ft_click = 'S("click",Ft,()=>{if(!e(_llmReady)&&e(_llmErr)){_selectAndPrepareStdLlm(e(_llmSel),!0);return}e(fe)&&$e()})'
    content = _replace_once(content, old_g4_ft_click, new_g4_ft_click, "G4 Ft click retry on LLM failure")

    # 7. Fix t3 `_rtMW` + `_livePill` hidden/inline-flex visibility and wire t3 shared `call-llm-model`
    old_t3_rtmw = (
        '_rtMW&&_rtMW.classList.remove("hidden");'
        'const _applyRtModels=cat=>{if(!_rtMSel||!cat)return;'
    )
    new_t3_rtmw = (
        'window.__owuiSetVisible(_rtMW,!0,"inline-flex");'
        'const _rtLlmSelEl=_sttEl.querySelector(\'[data-testid="call-llm-model"]\'),_rtLlmStEl=_sttEl.querySelector(\'[data-testid="call-llm-status"]\');'
        'const _applyRtLlmDom=sn=>{const br=C();'
        'const pref=String(br?.selectedLlmId||F()||sn?.active_model||"").trim();'
        'const busy=Boolean(br?.llmBusy);'
        'if(_rtLlmSelEl&&sn){window.__owuiFillVoiceLlmSelect(_rtLlmSelEl,sn,pref);_rtLlmSelEl.disabled=busy}'
        'if(_rtLlmStEl){_rtLlmStEl.textContent=br?.llmErr?"Failed":(sn?window.__owuiVoiceLlmBadgeText(sn):(busy?"Checking...":"Ready"))}};'
        'window.__owuiOnVoiceLlmSnap(_applyRtLlmDom);'
        '_rtLlmSelEl&&S("change",_rtLlmSelEl,()=>{const next=String(_rtLlmSelEl.value||"").trim();if(next&&typeof window.__owuiSwitchRealtimeLlm==="function")window.__owuiSwitchRealtimeLlm(next)});'
        'const _applyRtModels=cat=>{if(!_rtMSel||!cat)return;'
    )
    content = _replace_once(content, old_t3_rtmw, new_t3_rtmw, "t3 visibility helper + shared LLM selector")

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
        'if(_rtMSel)_rtMSel.disabled=Boolean(br?.connecting||br?.connected||br?.reconnecting||br?.llmBusy);'
        'if(window.__owuiVoiceLlmSnap)_applyRtLlmDom(window.__owuiVoiceLlmSnap);'
        'if(_livePill){const meta=window.__owuiLiveStateMeta?window.__owuiLiveStateMeta(ls,br?.liveDetail):{label:ls};'
        'const showPill=Boolean(ls);window.__owuiSetVisible(_livePill,showPill,"inline-flex");'
        '_livePill.setAttribute("data-live-state",ls);_livePill.textContent=meta.label||""}});'
    )
    content = _replace_once(content, old_t3_livepill, new_t3_livepill, "t3 _livePill visibility fix")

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

    # 9. Gate `a3` Realtime startup on shared LLM readiness and expose `__owuiSwitchRealtimeLlm`
    old_a3_ys = (
        'Ys(()=>{if(b(E()?.connected||E()?.connecting||a()?.audio?.realtime?.enabled?"bridge":"current"),b()==="bridge")'
        'E().connect(localStorage.token);'
        'else if(a()?.audio?.stt?.engine==="web"){Nt.error(d().t("Call feature is not supported when using Web STT engine")),G();return}'
        'r(j,!0)}),J(()=>(e(j),h(b()),h(E())),()=>{e(j)&&b()==="bridge"&&!E()?.connected&&!E()?.connecting&&!E()?.error&&G()}),'
    )
    new_a3_ys = (
        'let _rtLlmEp=0,_rtLlmBusy=u(!1);'
        'const _startRtWithLlm=async(pickedModel,isUserPick=!1)=>{'
        'const br=E();if(!br)return;'
        'const ep=++_rtLlmEp;r(_rtLlmBusy,!0);br.llmBusy=!0;br.llmErr="";'
        'br.error="";br._setLiveState?.("checking_availability","Checking active conversational model...");'
        'try{'
        'let initReq=String(pickedModel||"").trim();'
        'const vmSel=String(a()?.audio?.realtime?.model||"").trim();'
        'if(!initReq&&!isUserPick){'
        'const st0=await window.__owuiCheckVoiceLlm("","realtime",vmSel);'
        'if(ep!==_rtLlmEp)return;'
        'const elList=Array.isArray(st0?.eligible_models)?st0.eligible_models:[];'
        'if(st0?.active_model&&st0?.ready){'
        'br.selectedLlmId=st0.active_model;window.dispatchEvent(new CustomEvent("owui:voice-select-llm",{detail:{modelId:st0.active_model}}));'
        'br.llmBusy=!1;r(_rtLlmBusy,!1);br.connect(localStorage.token);return}'
        'const curChat=String(F()||"").trim();'
        'const mChat=curChat&&elList.find(m0=>String(m0.id||"").toLowerCase()===curChat.toLowerCase());'
        'if(mChat){initReq=mChat.id}'
        'else{br.llmBusy=!1;r(_rtLlmBusy,!1);br._setLiveState?.("model_unavailable","Select a conversational LLM to begin.");return}'
        '}'
        'br.selectedLlmId=initReq;'
        'const readySn=await window.__owuiEnsureVoiceLlmReady("realtime",initReq,sn=>{'
        'if(ep!==_rtLlmEp)return;'
        'if(sn?.selected_model)br.selectedLlmId=sn.selected_model;'
        'br._setLiveState?.("loading_model",sn?.progress?.message||`Preparing ${sn?.selected_model||initReq}...`)'
        '},()=>ep!==_rtLlmEp,{voiceModelId:vmSel});'
        'if(ep!==_rtLlmEp||!readySn)return;'
        'const finalId=String(readySn.selected_model||readySn.active_model||initReq).trim();'
        'br.selectedLlmId=finalId;window.dispatchEvent(new CustomEvent("owui:voice-select-llm",{detail:{modelId:finalId}}));'
        'br.llmBusy=!1;r(_rtLlmBusy,!1);br.connect(localStorage.token)'
        '}catch(err){'
        'if(ep!==_rtLlmEp)return;'
        'const msg=String(err?.message||err||"Failed to prepare conversational LLM");'
        'br.llmBusy=!1;br.llmErr=msg;r(_rtLlmBusy,!1);br.fail(msg,"load_failed")'
        '}};'
        'Ys(()=>{window.__owuiSwitchRealtimeLlm=mId=>{E()?.end?.();_startRtWithLlm(mId,!0)};'
        'if(b(E()?.connected||E()?.connecting||a()?.audio?.realtime?.enabled?"bridge":"current"),b()==="bridge")'
        '{if(E()?.connected||E()?.connecting)window.__owuiCheckVoiceLlm("","realtime",String(a()?.audio?.realtime?.model||"")).catch(()=>{});else _startRtWithLlm("",!1)}'
        'else if(a()?.audio?.stt?.engine==="web"){Nt.error(d().t("Call feature is not supported when using Web STT engine")),G();return}'
        'r(j,!0);return()=>{window.__owuiSwitchRealtimeLlm=null;++_rtLlmEp}}),'
        'J(()=>(e(j),h(b()),h(E()),e(_rtLlmBusy)),()=>{e(j)&&b()==="bridge"&&!e(_rtLlmBusy)&&!E()?.connected&&!E()?.connecting&&!E()?.error&&E()?.liveState!=="model_unavailable"&&G()}),'
    )
    content = _replace_once(content, old_a3_ys, new_a3_ys, "a3 gate Realtime connect behind shared LLM readiness")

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
