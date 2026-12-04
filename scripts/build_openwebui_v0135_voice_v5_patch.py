#!/usr/bin/env python3
"""
Deterministic, idempotent builder for Open WebUI v0.13.5 B1EqPYAs.js Voice Mode v5 patch.

Layered cleanly on top of /*OWUI_VOICE_V4*/:
1. Adds dynamic audio capabilities loader (`GET /api/v1/audio/capabilities` via LiteLLM -> AI Gateway)
   for STT models, STT supported languages, and TTS supported languages.
2. Adds an STT Model `<select data-testid="call-stt-model">` beside STT Language in both Standard
   (G4) and Realtime (t3) CallOverlay controls, defaulting to `small` for English (`en`) and
   `large-v3-turbo` for all other languages / Auto.
3. Forwards `stt_model` across Standard STT (`_owuiTranscribeStd`), Speech Coach
   (`window.__owuiTranscribeCoach`), and Realtime Bridge (`C2` auth + `setSttModel`).
"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

DEFAULT_PATH = (
    Path(__file__).resolve().parent.parent / "patches" / "v0.13.5" / "B1EqPYAs.js"
)
REQUIRED_MARKER = "/*OWUI_VOICE_V4*/"
PATCH_MARKER = "/*OWUI_VOICE_V5*/"

CAPS_HELPER_JS = (
    '/*OWUI_VOICE_V5*/(()=>{if(typeof window==="undefined"||window.__owuiVoiceCapsInit)return;'
    'window.__owuiVoiceCapsInit=!0;window.__owuiAudioCapsCache=null;window.__owuiAudioCapsPromise=null;'
    'window.__owuiResolveDefaultSttModel=(lang,caps)=>"";'
    'window.__owuiPickEffectiveSttModel=(saved,lang,caps)=>{'
    'const presets=Array.isArray(caps?.stt_presets)?caps.stt_presets.map(p=>typeof p==="string"?p.trim():String(p?.id||"").trim()).filter(Boolean):[];'
    'const raw=Array.isArray(caps?.stt_models)?caps.stt_models.map(m=>String(m||"").trim()).filter(Boolean):[];'
    'const list=(presets.length||raw.length)?[...presets,...raw]:null;'
    'const m=String(saved||"").trim();if(m&&(!list||list.includes(m)))return m;return ""};'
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
    'el.value=target};'
    'window.__owuiGetAudioCaps=async(force=!1)=>{if(!force&&window.__owuiAudioCapsCache)return window.__owuiAudioCapsCache;'
    'if(!force&&window.__owuiAudioCapsPromise)return window.__owuiAudioCapsPromise;'
    'const hdrs={Accept:"application/json"};if(typeof localStorage<"u"&&localStorage.token)hdrs.Authorization=`Bearer ${localStorage.token}`;'
    'window.__owuiAudioCapsPromise=fetch("/api/v1/audio/capabilities",{method:"GET",headers:hdrs})'
    '.then(r=>{if(!r.ok)throw new Error(`HTTP ${r.status}`);return r.json()})'
    '.then(d=>{if(d&&typeof d==="object"){window.__owuiAudioCapsCache=d;return d}return null})'
    '.catch(err=>{window.__owuiAudioCapsPromise=null;console.warn("[OWUI_VOICE_V5] capabilities fetch fallback:",err);return null});'
    'return window.__owuiAudioCapsPromise}})();'
)


def _replace_once(content: str, target: str, replacement: str, label: str) -> str:
    cnt = content.count(target)
    if cnt != 1:
        raise RuntimeError(f"Expected 1 match for {label!r}, found {cnt}")
    return content.replace(target, replacement, 1)


def _replace_once_or_already_applied(
    content: str,
    target: str,
    replacement: str,
    label: str,
) -> str:
    """Apply target->replacement once, or confirm replacement is already present without duplicating."""
    pre_count = content.count(target)
    post_count = content.count(replacement)
    if pre_count == 1 and post_count == 0:
        return content.replace(target, replacement, 1)
    if pre_count == 0 and post_count == 1:
        return content
    raise RuntimeError(
        f"Unexpected state for {label!r}: expected 1 pre-patch or 1 already-patched match, "
        f"found pre={pre_count}, post={post_count}"
    )


def apply_voice_v5_patch(content: str) -> str:
    if PATCH_MARKER in content:
        return content
    if REQUIRED_MARKER not in content:
        raise RuntimeError(f"Missing required {REQUIRED_MARKER!r} base patch in target file")

    # 1. Update window.__owuiTranscribeCoach to forward sttModel (idempotent if Step 5 already embedded sttModel)
    old_coach_fn = (
        '    window.__owuiTranscribeCoach = async function(token, file, language, enforceLanguage) {\n'
        '        const coachMode = localStorage.getItem("speech_coach_mode") || "interactive";\n'
        '        const rawL = String(language || "").trim().toLowerCase();\n'
        '        const effLang = (rawL && rawL !== "auto" && rawL !== "detect" && rawL !== "automatic") ? _scLangBase(rawL) : "";\n'
        '        const targetLang = effLang || _scLangBase(window.__speech_coach_detected_lang || "") || "en";\n'
        '        const defaultSents = window.__speech_coach_practice_sentences[targetLang] || window.__speech_coach_practice_sentences.en;\n'
        '        const refText = localStorage.getItem("speech_coach_practice_target") || defaultSents[0];\n'
        '        const fd = new FormData();\n'
        '        fd.append("file", file);\n'
        '        if (effLang) fd.append("language", effLang);\n'
        '        if (effLang && enforceLanguage) fd.append("enforce_language", "true");'
    )
    new_coach_fn = (
        '    window.__owuiTranscribeCoach = async function(token, file, language, enforceLanguage, sttModel) {\n'
        '        const coachMode = localStorage.getItem("speech_coach_mode") || "interactive";\n'
        '        const rawL = String(language || "").trim().toLowerCase();\n'
        '        const effLang = (rawL && rawL !== "auto" && rawL !== "detect" && rawL !== "automatic") ? _scLangBase(rawL) : "";\n'
        '        const targetLang = effLang || _scLangBase(window.__speech_coach_detected_lang || "") || "en";\n'
        '        const defaultSents = window.__speech_coach_practice_sentences[targetLang] || window.__speech_coach_practice_sentences.en;\n'
        '        const refText = localStorage.getItem("speech_coach_practice_target") || defaultSents[0];\n'
        '        const fd = new FormData();\n'
        '        fd.append("file", file);\n'
        '        if (effLang) fd.append("language", effLang);\n'
        '        if (effLang && enforceLanguage) fd.append("enforce_language", "true");\n'
        '        if (sttModel && String(sttModel).trim()) fd.append("stt_model", String(sttModel).trim());'
    )
    content = _replace_once_or_already_applied(
        content, old_coach_fn, new_coach_fn, "Speech Coach __owuiTranscribeCoach sttModel"
    )

    # 2. C2 Realtime auth + setSttModel
    old_c2_auth = 'tts_language:d.ttsLanguage||"auto",tts_enforce:Boolean(d.ttsEnforce),capabilities:["ask_user"],ask_user:!0'
    new_c2_auth = 'tts_language:d.ttsLanguage||"auto",tts_enforce:Boolean(d.ttsEnforce),stt_model:d.sttModel||"",capabilities:["ask_user"],ask_user:!0'
    content = _replace_once(content, old_c2_auth, new_c2_auth, "C2 auth stt_model")

    old_c2_set = 'setTtsLanguage(o,e0){if(this.connected)this.send({type:"bridge.tts_language",language:o||"auto",...(e0!==void 0?{enforce:Boolean(e0)}:{})})}'
    new_c2_set = (
        'setTtsLanguage(o,e0){if(this.connected)this.send({type:"bridge.tts_language",language:o||"auto",...(e0!==void 0?{enforce:Boolean(e0)}:{})})}'
        'setSttModel(m0){if(this.connected)this.send({type:"bridge.stt_model",stt_model:String(m0||"")})}'
    )
    content = _replace_once(content, old_c2_set, new_c2_set, "C2 setSttModel")

    # 3. Chat -> C2 context sttModel (Option A defaults to Auto "" so Active STT Preset resolves cleanly)
    old_c2_ctx = (
        'sttLanguage:sL,sttEnforce:sL!=="auto"&&Boolean(c()?.audio?.stt?.enforceLanguage),'
        'ttsLanguage:tL,ttsEnforce:tL!=="auto"&&Boolean(c()?.audio?.tts?.enforceLanguage),'
    )
    new_c2_ctx = (
        'sttLanguage:sL,sttEnforce:sL!=="auto"&&Boolean(c()?.audio?.stt?.enforceLanguage),'
        'ttsLanguage:tL,ttsEnforce:tL!=="auto"&&Boolean(c()?.audio?.tts?.enforceLanguage),'
        'sttModel:String(c()?.audio?.stt?.whisperModel||"").trim(),'
    )
    content = _replace_once(content, old_c2_ctx, new_c2_ctx, "Chat C2 context sttModel")

    # 4. CallOverlay _sttWrap: inject STT Model <select> alongside STT Language,
    # and place capabilities helper IIFE safely OUTSIDE the `var` declaration list before function G4.
    old_stt_wrap = (
        '/*OWUI_VOICE_V4*/_sttWrap=v(\'<div class="z-10 flex flex-col items-center gap-2 w-full px-2">'
        '<div data-testid="call-live-captions" aria-live="polite" class="hidden max-w-md w-full px-3.5 py-2 rounded-2xl bg-base-950/75 dark:bg-base-900/90 text-white backdrop-blur-md border border-white/10 shadow-sm text-center text-sm leading-snug">'
        '<div data-testid="call-caption-role" class="text-[10px] uppercase tracking-wider font-semibold opacity-75 mb-0.5"></div>'
        '<div data-testid="call-caption-text" class="line-clamp-3 break-words"></div>'
        '</div>'
        '<div class="flex flex-wrap items-center justify-center gap-1.5">'
        '<div class="inline-flex items-center gap-1.5 rounded-full bg-base-50/90 dark:bg-base-900/90 border border-base-200/70 dark:border-base-800 px-2.5 py-1 text-xs text-base-700 dark:text-base-200">'
        '<span class="opacity-70">STT</span>'
        '<select aria-label="Speech recognition language" data-testid="call-stt-language" class="bg-transparent text-xs font-medium outline-none cursor-pointer"></select>'
        '<label data-testid="call-stt-enforce-wrap"'
    )
    new_stt_wrap = (
        '/*OWUI_VOICE_V4*/_sttWrap=v(\'<div class="z-10 flex flex-col items-center gap-2 w-full px-2">'
        '<div data-testid="call-live-captions" aria-live="polite" class="hidden max-w-md w-full px-3.5 py-2 rounded-2xl bg-base-950/75 dark:bg-base-900/90 text-white backdrop-blur-md border border-white/10 shadow-sm text-center text-sm leading-snug">'
        '<div data-testid="call-caption-role" class="text-[10px] uppercase tracking-wider font-semibold opacity-75 mb-0.5"></div>'
        '<div data-testid="call-caption-text" class="line-clamp-3 break-words"></div>'
        '</div>'
        '<div class="flex flex-wrap items-center justify-center gap-1.5">'
        '<div class="inline-flex items-center gap-1.5 rounded-full bg-base-50/90 dark:bg-base-900/90 border border-base-200/70 dark:border-base-800 px-2.5 py-1 text-xs text-base-700 dark:text-base-200">'
        '<span class="opacity-70">STT</span>'
        '<select aria-label="Speech recognition language" data-testid="call-stt-language" class="bg-transparent text-xs font-medium outline-none cursor-pointer"></select>'
        '<select aria-label="Speech recognition model" data-testid="call-stt-model" title="Whisper STT model" class="bg-transparent text-xs font-medium outline-none cursor-pointer pl-1.5 border-l border-base-200/70 dark:border-base-700/70"></select>'
        '<label data-testid="call-stt-enforce-wrap"'
    )
    content = _replace_once(content, old_stt_wrap, new_stt_wrap, "_sttWrap + STT Model select")

    old_before_g4 = "</div></div></div>',1);function G4(O,o){"
    new_before_g4 = f"</div></div></div>',1);{CAPS_HELPER_JS}function G4(O,o){{"
    content = _replace_once(content, old_before_g4, new_before_g4, "caps helper after var declaration before G4")

    # 5. G4 signals, language-change smart model default switching, and setters
    old_g4_signals = (
        '_sttLocal=u(_sttNorm(c()?.audio?.stt?.language)),'
        '_sttEnforce=u(Boolean(c()?.audio?.stt?.enforceLanguage)),'
        '_ttsLocal=u(_sttNorm(c()?.audio?.tts?.language)),'
        '_ttsEnforce=u(Boolean(c()?.audio?.tts?.enforceLanguage)),'
        '_persistAudio=async upd=>{const cur=c()||{},curA=cur.audio||{},nextA={...curA,...(upd.stt?{stt:{...(curA.stt||{}),...upd.stt}}:{}),...(upd.tts?{tts:{...(curA.tts||{}),...upd.tts}}:{})};'
        'Bn.set({...cur,audio:nextA});if(localStorage?.token){try{await ic(localStorage.token,{ui:{audio:nextA}})}catch(err){Nt.error(String(err))}}},'
        '_setSttLang=async v=>{const next=_sttNorm(v);r(_sttLocal,next);me()?.setSttLanguage?.(next||"auto",next?Boolean(e(_sttEnforce)):!1);'
        'if(typeof window<"u")window.__owuiSyncCoachLangFromStt?.(next);await _persistAudio({stt:{language:next}})},'
    )
    new_g4_signals = (
        '_sttLocal=u(_sttNorm(c()?.audio?.stt?.language)),'
        '_sttModelLocal=u(String(c()?.audio?.stt?.whisperModel||"").trim()),'
        '_sttEnforce=u(Boolean(c()?.audio?.stt?.enforceLanguage)),'
        '_ttsLocal=u(_sttNorm(c()?.audio?.tts?.language)),'
        '_ttsEnforce=u(Boolean(c()?.audio?.tts?.enforceLanguage)),'
        '_effSttModel=(caps0)=>{const cp=caps0||window.__owuiAudioCapsCache,sl=_sttNorm(e(_sttLocal)??c()?.audio?.stt?.language);'
        'return window.__owuiPickEffectiveSttModel(e(_sttModelLocal),sl,cp)},'
        '_persistAudio=async upd=>{const cur=c()||{},curA=cur.audio||{},nextA={...curA,...(upd.stt?{stt:{...(curA.stt||{}),...upd.stt}}:{}),...(upd.tts?{tts:{...(curA.tts||{}),...upd.tts}}:{})};'
        'Bn.set({...cur,audio:nextA});if(localStorage?.token){try{await ic(localStorage.token,{ui:{audio:nextA}})}catch(err){Nt.error(String(err))}}},'
        '_setSttModel=async v=>{const next=String(v||"").trim();r(_sttModelLocal,next);me()?.setSttModel?.(next);await _persistAudio({stt:{whisperModel:next}})},'
        '_setSttLang=async v=>{const next=_sttNorm(v);r(_sttLocal,next);me()?.setSttLanguage?.(next||"auto",next?Boolean(e(_sttEnforce)):!1);'
        'if(typeof window<"u")window.__owuiSyncCoachLangFromStt?.(next);'
        'await _persistAudio({stt:{language:next}})},'
    )
    content = _replace_once(content, old_g4_signals, new_g4_signals, "G4 _sttModelLocal Option A preset-first switching")

    # 6. Standard STT _owuiTranscribeStd + zt forwarding stt_model
    old_g4_std_tx = (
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
    )
    new_g4_std_tx = (
        '_owuiTranscribeStd=async(tok,file,lang,enf,sttM)=>{const fd=new FormData;fd.append("file",file);'
        'if(lang){fd.append("language",lang);if(enf)fd.append("enforce_language","true")}'
        'if(sttM&&String(sttM).trim())fd.append("stt_model",String(sttM).trim());'
        'const ctrl=new AbortController,tid=setTimeout(()=>ctrl.abort(new Error("STT request timed out after 35s")),35e3);'
        'try{const res=await fetch(`${B0}/transcriptions`,{method:"POST",headers:{Accept:"application/json",authorization:`Bearer ${tok}`},body:fd,signal:ctrl.signal});'
        'if(!res.ok){let msg=`HTTP ${res.status}`;try{const j0=await res.json();msg=j0?.detail||msg}catch{}throw msg}return await res.json()}finally{clearTimeout(tid)}},'
        'zt=async vt=>{if(!vt||vt.size<100)return;await $a();const xt=bp(vt,_blobName(vt)),'
        '_scOn=localStorage.getItem("speech_coach_enabled")==="true",'
        '_sttLang=_sttNorm(e(_sttLocal)??c()?.audio?.stt?.language)||void 0,'
        '_sttEnf=Boolean(_sttLang&&(e(_sttEnforce)??c()?.audio?.stt?.enforceLanguage)),'
        '_sttMod=_effSttModel(),'
        'Qe=await(_scOn&&window.__owuiTranscribeCoach?window.__owuiTranscribeCoach(localStorage.token,xt,_sttLang,_sttEnf,_sttMod):_owuiTranscribeStd(localStorage.token,xt,_sttLang,_sttEnf,_sttMod)).catch(pt=>(Nt.error(`${pt}`),null));'
    )
    content = _replace_once(content, old_g4_std_tx, new_g4_std_tx, "G4 _owuiTranscribeStd + zt stt_model")

    # 7. G4 settings sync effect for whisperModel
    old_g4_watch = 'J(()=>c()?.audio?.stt?.language,()=>{r(_sttLocal,_sttNorm(c()?.audio?.stt?.language))}),'
    new_g4_watch = (
        'J(()=>c()?.audio?.stt?.language,()=>{r(_sttLocal,_sttNorm(c()?.audio?.stt?.language))}),'
        'J(()=>c()?.audio?.stt?.whisperModel,()=>{r(_sttModelLocal,String(c()?.audio?.stt?.whisperModel||"").trim())}),'
    )
    content = _replace_once(content, old_g4_watch, new_g4_watch, "G4 watch whisperModel")

    # 8. G4 _sttRender dynamic capabilities + call-stt-model wiring
    old_g4_render = (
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
    )
    new_g4_render = (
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
        '_applyG4Caps(window.__owuiAudioCapsCache);'
        'window.__owuiGetAudioCaps().then(cp=>{cp&&_applyG4Caps(cp)});'
        '_sel&&S("change",_sel,()=>{_setSttLang(_sel.value)});'
        '_mSel&&S("change",_mSel,()=>{_setSttModel(_mSel.value)});'
        '_sttCb&&S("change",_sttCb,()=>{_setSttEnforce(_sttCb.checked)});'
        '_tSel&&S("change",_tSel,()=>{_setTtsLang(_tSel.value)});'
        '_ttsCb&&S("change",_ttsCb,()=>{_setTtsEnforce(_ttsCb.checked)});'
        '_syncBtn&&S("click",_syncBtn,()=>{_syncSttTtsLang()});'
        'f(()=>{const lv=_sttNorm(e(_sttLocal)),tl=_sttNorm(e(_ttsLocal)),mv=_effSttModel(),se=Boolean(e(_sttEnforce)),te0=Boolean(e(_ttsEnforce)),cr=e(_capRole),ct0=e(_capText);'
        'if(_sel&&_sel.value!==lv)_sel.value=lv;'
        'if(_mSel&&_mSel.value!==mv)_mSel.value=mv;'
        'if(_sttCb){_sttCb.checked=se;_sttCb.disabled=!lv;_sttCbW&&(_sttCbW.classList.toggle("opacity-40",!lv),_sttCbW.classList.toggle("cursor-not-allowed",!lv))}'
        'if(_tSel&&_tSel.value!==tl)_tSel.value=tl;'
    )
    content = _replace_once(content, old_g4_render, new_g4_render, "G4 _sttRender dynamic caps + sttModel")

    # 9. Realtime CallOverlay t3 dynamic capabilities + call-stt-model wiring
    old_t3_rt = (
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
    )
    new_t3_rt = (
        '_effRtSttModel=(cp)=>{const au=_rtSt()?.audio||{},lv=_rtN(au.stt?.language);'
        'return window.__owuiPickEffectiveSttModel(au.stt?.whisperModel,lv,cp||window.__owuiAudioCapsCache)},'
        '_setRtSttModel=async v0=>{const next=String(v0||"").trim();C()?.setSttModel?.(next);await _persistRt({stt:{whisperModel:next}})},'
        '_setRtStt=async v0=>{const next=_rtN(v0),enf=Boolean(_rtSt()?.audio?.stt?.enforceLanguage);C()?.setSttLanguage?.(next||"auto",next?enf:!1);'
        'if(typeof window<"u")window.__owuiSyncCoachLangFromStt?.(next);'
        'await _persistRt({stt:{language:next}})},'
        '_setRtSttEnf=async chk=>{const sl=_rtN(_rtSt()?.audio?.stt?.language),ev=Boolean(chk);C()?.setSttLanguage?.(sl||"auto",sl?ev:!1);await _persistRt({stt:{enforceLanguage:ev}})},'
        '_setRtTts=async v0=>{const next=_rtN(v0),enf=Boolean(_rtSt()?.audio?.tts?.enforceLanguage);C()?.setTtsLanguage?.(next||"auto",next?enf:!1);await _persistRt({tts:{language:next}})},'
        '_setRtTtsEnf=async chk=>{const tl=_rtN(_rtSt()?.audio?.tts?.language),ev=Boolean(chk);C()?.setTtsLanguage?.(tl||"auto",tl?ev:!1);await _persistRt({tts:{enforceLanguage:ev}})},'
        '_syncRtLangs=async()=>{const sL=_rtN(_rtSt()?.audio?.stt?.language),tL=_rtN(_rtSt()?.audio?.tts?.language);if(sL){await _setRtTts(sL)}else if(tL){await _setRtStt(tL)}};'
        'const _sttEl=_sttWrap(),'
        '_sel=_sttEl.querySelector(\'[data-testid="call-stt-language"]\'),'
        '_mSel=_sttEl.querySelector(\'[data-testid="call-stt-model"]\'),'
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
        'const _applyRtCaps=cp=>{const au0=_rtSt()?.audio||{},lv0=_rtN(au0.stt?.language),tl0=_rtN(au0.tts?.language),mv0=_effRtSttModel(cp);'
        'window.__owuiFillLangSelect(_sel,cp?.stt_languages,lv0,_rtL);'
        'window.__owuiFillLangSelect(_tSel,cp?.tts_languages,tl0,_rtL);'
        'window.__owuiFillModelSelect(_mSel,cp,mv0)};'
        '_applyRtCaps(window.__owuiAudioCapsCache);'
        'window.__owuiGetAudioCaps().then(cp=>{cp&&_applyRtCaps(cp)});'
        'S("change",_sel,()=>{_setRtStt(_sel.value)});'
        '_mSel&&S("change",_mSel,()=>{_setRtSttModel(_mSel.value)});'
        '_sttCb&&S("change",_sttCb,()=>{_setRtSttEnf(_sttCb.checked)});'
        '_tSel&&S("change",_tSel,()=>{_setRtTts(_tSel.value)});'
        '_ttsCb&&S("change",_ttsCb,()=>{_setRtTtsEnf(_ttsCb.checked)});'
        '_syncBtn&&S("click",_syncBtn,()=>{_syncRtLangs()});'
        'J(()=>(h(_rtSt()),h(C())),()=>{const br=C(),au=_rtSt()?.audio||{},lv=_rtN(au.stt?.language),tl=_rtN(au.tts?.language),mv=_effRtSttModel(),se=Boolean(au.stt?.enforceLanguage),te0=Boolean(au.tts?.enforceLanguage),cr=br?.captionRole||"",ct0=String(br?.captionText||"").trim();'
        'if(_sel&&_sel.value!==lv)_sel.value=lv;'
        'if(_mSel&&_mSel.value!==mv)_mSel.value=mv;'
    )
    content = _replace_once(content, old_t3_rt, new_t3_rt, "t3 Realtime dynamic caps + sttModel")

    return content


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", type=Path, default=DEFAULT_PATH)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    original = args.path.read_text(encoding="utf-8")
    updated = apply_voice_v5_patch(original)
    if not args.check and updated != original:
        args.path.write_text(updated, encoding="utf-8")
    sha256 = hashlib.sha256(updated.encode("utf-8")).hexdigest()
    print(f"path={args.path}")
    print(f"already_patched={original == updated and PATCH_MARKER in original}")
    print(f"sha256={sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
