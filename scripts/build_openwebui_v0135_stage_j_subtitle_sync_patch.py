#!/usr/bin/env python3
"""Build idempotent Stage J audio-accurate subtitle synchronization patch for Open WebUI v0.13.5 B1EqPYAs.js.

Fixes both Standard Voice and Realtime Live Mode subtitle synchronization:
1. Shared audio cue timeline + sentence/phrase cue unit splitter so transcript progression tracks
   authoritative audio consumption (AudioWorklet rendered 24kHz samples in Realtime Live Mode,
   WebAudio AudioContext scheduled sample time in streaming Standard Voice Native Audio Out,
   and HTMLAudioElement currentTime / Web Speech onboundary in Standard Voice TTS) rather than
   wall-clock heuristics or delayed end-of-generation batches.
2. Updates both RealtimeAudioProcessor AudioWorklets (native 24kHz base64 and inline resampler Blob)
   to include `paused`, `playing`, `activeKey`, and `rendered` 24kHz sample counters on every
   `playback` tick.
3. Hardens Realtime C2 against stale captions, early transcript deltas ahead of playback, paused
   drifts, buffering, and interrupted/cancelled responses during barge-in.
4. Streams Standard Voice Native Audio Out chunks incrementally during SSE (`chat:audio_chunk` /
   `chat:text_sync`) via a gapless WebAudio player (`__owuiCreateNativeStreamPlayer`) so captions
   and speech start on early chunks and clear cleanly when playback finishes, aborts, or errors.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import re
from pathlib import Path

REQUIRED_MARKER = "/*OWUI_STAGE_E_NATIVE_VOICE_V11*/"
PATCH_MARKER = "/*OWUI_STAGE_J_SUBTITLE_SYNC_V12*/"
DEFAULT_TARGET = Path(__file__).resolve().parent.parent / "patches" / "v0.13.5" / "B1EqPYAs.js"

STAGE_J_HELPER_JS = (
    PATCH_MARKER
    + "(()=>{"
    + "if(typeof window==='undefined'||window.__owuiStageJInit)return;"
    + "window.__owuiStageJInit=!0;"
    # 1. Sentence/phrase-preserving cue unit splitter
    + "const _splitCueUnits=(rawText,maxChars=145)=>{"
    + "const mc=Math.max(48,Number(maxChars)||145);"
    + "const raw=String(rawText||'');"
    + "const t=raw.replace(/\\s+/g,' ').trim();"
    + "if(!t)return{segments:[],weights:[],charOffsets:[]};"
    + "let sents=[];"
    + "try{if(typeof Intl!=='undefined'&&typeof Intl.Segmenter==='function'){"
    + "const seg=new Intl.Segmenter('en',{granularity:'sentence'});"
    + "sents=[...seg.segment(t)].map(x=>String(x.segment||'').trim()).filter(Boolean)"
    + "}}catch{}"
    + "if(!sents.length){sents=t.split(/(?<=[.!?\\u3002\\uff01\\uff1f\\n])\\s+/).map(x=>x.trim()).filter(Boolean)}"
    + "if(!sents.length)sents=[t];"
    + "const pieces=[];"
    + "const pushWords=str=>{"
    + "const ws=str.split(/\\s+/).filter(Boolean);"
    + "let buf='';"
    + "for(const w of ws){"
    + "if(!buf){if(w.length>mc){for(let i=0;i<w.length;i+=mc)pieces.push(w.slice(i,i+mc))}else{buf=w}}"
    + "else if(buf.length+1+w.length<=mc){buf+=` ${w}`}"
    + "else{pieces.push(buf);if(w.length>mc){for(let i=0;i<w.length;i+=mc)pieces.push(w.slice(i,i+mc));buf=''}else{buf=w}}}"
    + "if(buf)pieces.push(buf)};"
    + "for(const sn of sents){"
    + "if(sn.length<=mc){pieces.push(sn);continue}"
    + "const cls=sn.split(/(?<=[,;:\\u2014-])\\s+/).map(x=>x.trim()).filter(Boolean);"
    + "if(cls.length>1){let cb='';for(const cl of cls){if(cl.length>mc){if(cb){pieces.push(cb);cb=''}pushWords(cl)}else if(!cb){cb=cl}else if(cb.length+1+cl.length<=mc){cb+=` ${cl}`}else{pieces.push(cb);cb=cl}}if(cb)pieces.push(cb)}"
    + "else{pushWords(sn)}}"
    # Preserve sentence boundaries: only merge tiny fragments (<=14 chars) so normal sentences remain independent synced captions
    + "const segments=[];"
    + "for(const pc of pieces){"
    + "const last=segments[segments.length-1];"
    + "if(last&&last.length<=14&&last.length+1+pc.length<=mc){segments[segments.length-1]=`${last} ${pc}`}"
    + "else if(last&&pc.length<=14&&last.length+1+pc.length<=mc){segments[segments.length-1]=`${last} ${pc}`}"
    + "else{segments.push(pc)}}"
    + "const charOffsets=[];"
    + "let curPos=0;"
    + "const rawLower=raw;"
    + "for(const sg of segments){"
    + "const tok=sg.split(/\\s+/)[0]||'';"
    + "let st0=tok?rawLower.indexOf(tok,curPos):-1;"
    + "if(st0<0)st0=curPos;"
    + "const ed0=Math.min(rawLower.length,st0+sg.length);"
    + "charOffsets.push({start:st0,end:ed0});"
    + "curPos=Math.max(curPos,ed0)}"
    + "const tot=Math.max(1,segments.reduce((a,s)=>a+s.length,0));"
    + "let run=0;"
    + "const weights=segments.map(s=>{run+=s.length;return run/tot});"
    + "return{segments,weights,charOffsets}};"
    + "window.__owuiSplitCueUnits=_splitCueUnits;"
    # 2. Audio-sample-driven Cue Timeline
    + "window.__owuiCreateAudioCueTimeline=()=>{"
    + "const items=new Map();"
    + "const interruptedResps=new Set();"
    + "const ensure=(key,meta={})=>{"
    + "let it=items.get(key);"
    + "if(!it){it={key,responseId:String(meta.responseId||''),itemId:String(meta.itemId||''),contentIndex:Number(meta.contentIndex??0),sampleRate:Number(meta.sampleRate)||24000,text:'',pendingTextStart:0,sentSamples:0,cues:[],done:!1,audioDone:!1,interrupted:!1};items.set(key,it)}"
    + "else{if(meta.responseId&&!it.responseId)it.responseId=String(meta.responseId);if(meta.itemId&&!it.itemId)it.itemId=String(meta.itemId);if(meta.sampleRate)it.sampleRate=Number(meta.sampleRate)||it.sampleRate}"
    + "return it};"
    + "const noteTextDelta=(key,deltaStr,meta={})=>{"
    + "if(!key)return null;"
    + "const rid=String(meta.responseId||'');"
    + "if(rid&&interruptedResps.has(rid))return null;"
    + "const it=ensure(key,meta);"
    + "if(it.interrupted)return it;"
    + "if(meta.fullText!==void 0){"
    + "const next=String(meta.fullText||'');"
    + "it.text=next;"
    + "if(it.cues.length===1){it.cues[0].textStart=0;it.cues[0].textEnd=next.length}"
    + "else if(it.cues.length>1){const lc=it.cues[it.cues.length-1];for(const c0 of it.cues){c0.textStart=Math.min(c0.textStart,next.length);c0.textEnd=Math.min(c0.textEnd,next.length)}if(next.length>lc.textEnd)lc.textEnd=next.length}"
    + "it.pendingTextStart=Math.min(it.pendingTextStart,next.length);"
    + "return it}"
    + "const d=String(deltaStr||'');"
    + "if(!d)return it;"
    + "const prevLen=it.text.length;"
    + "it.text+=d;"
    + "const newLen=it.text.length;"
    + "const lc=it.cues[it.cues.length-1];"
    + "if(lc&&lc.textStart===lc.textEnd&&!lc.closed&&it.pendingTextStart===prevLen){"
    + "lc.textStart=prevLen;lc.textEnd=newLen;it.pendingTextStart=newLen}"
    + "return it};"
    + "const noteAudioDelta=(key,chunkSamples,meta={})=>{"
    + "if(!key||!(chunkSamples>0))return null;"
    + "const rid=String(meta.responseId||'');"
    + "if(rid&&interruptedResps.has(rid))return null;"
    + "const it=ensure(key,meta);"
    + "if(it.interrupted)return it;"
    + "const prev=it.sentSamples,next=prev+Number(chunkSamples);"
    + "it.sentSamples=next;"
    + "if(it.pendingTextStart<it.text.length){"
    + "for(const c0 of it.cues)c0.closed=!0;"
    + "it.cues.push({audioStart:prev,audioEnd:next,textStart:it.pendingTextStart,textEnd:it.text.length,closed:!1});"
    + "it.pendingTextStart=it.text.length}"
    + "else if(it.cues.length>0){"
    + "it.cues[it.cues.length-1].audioEnd=next}"
    + "else{"
    + "it.cues.push({audioStart:prev,audioEnd:next,textStart:0,textEnd:0,closed:!1})}"
    + "return it};"
    + "const markDone=key=>{"
    + "const it=items.get(key);"
    + "if(!it)return;"
    + "it.done=!0;it.audioDone=!0;"
    + "if(it.pendingTextStart<it.text.length){"
    + "const lc=it.cues[it.cues.length-1];"
    + "if(lc&&it.sentSamples>0){lc.textEnd=it.text.length;it.pendingTextStart=it.text.length}"
    + "else if(!it.cues.length){it.cues.push({audioStart:0,audioEnd:0,textStart:0,textEnd:it.text.length,closed:!0});it.pendingTextStart=it.text.length}}"
    + "for(const c0 of it.cues)c0.closed=!0};"
    + "const markResponseDone=rid=>{const s=String(rid||'');if(!s)return;for(const[k,it]of items.entries()){if(it.responseId===s||k.startsWith(`${s}:`))markDone(k)}};"
    + "const interruptResponse=rid=>{const s=String(rid||'');if(!s)return;interruptedResps.add(s);for(const[k,it]of items.entries()){if(it.responseId===s||k.startsWith(`${s}:`)){it.interrupted=!0;items.delete(k)}}};"
    + "const interruptKey=key=>{const it=items.get(key);if(it){it.interrupted=!0;items.delete(key)}};"
    + "const reset=()=>{items.clear();interruptedResps.clear()};"
    + "const _avgSamplesPerChar=(it,rate)=>{"
    + "const sr=it.sampleRate||24000;"
    + "const base=Math.round((0.068*sr)/Math.max(0.25,Number(rate||1)));"
    + "let cSmp=0,cChr=0;"
    + "for(const c0 of it.cues){if(!c0.closed)continue;const ch=Math.max(0,it.text.slice(c0.textStart,c0.textEnd).trim().length);const sp=Math.max(0,c0.audioEnd-c0.audioStart);if(ch>0&&sp>0){cSmp+=sp;cChr+=ch}}"
    + "if(cChr>=8&&cSmp>0){return Math.max(Math.round(sr*0.035),Math.min(Math.round(sr*0.12),cSmp/cChr))}"
    + "return base};"
    + "const resolveCaptionAtSample=(key,playedSamples,opts={})=>{"
    + "const it=items.get(key);"
    + "if(!it||it.interrupted)return{text:'',visible:!1,done:!1};"
    + "const ps=Math.max(0,Number(playedSamples||0));"
    + "if(it.sentSamples>0&&ps<=0)return{text:'',visible:!1,done:!1,waitingAudio:!0};"
    + "if(it.sentSamples===0){return{text:'',visible:!1,done:Boolean(it.audioDone),waitingAudio:!it.audioDone}}"
    + "if(it.audioDone&&ps>=it.sentSamples&&!opts.playbackActive&&!(Number(opts.queued||0)>0)&&!opts.paused){"
    + "return{text:'',visible:!1,done:!0}}"
    + "let cue=null;"
    + "for(let i=0;i<it.cues.length;i++){"
    + "const c0=it.cues[i];"
    + "if(ps>=c0.audioStart&&ps<c0.audioEnd){cue=c0;break}"
    + "if(ps>=c0.audioStart)cue=c0}"
    + "if(!cue&&it.cues.length)cue=it.cues[0];"
    + "if(!cue)return{text:'',visible:!1,done:!1};"
    + "let cueText=it.text.slice(cue.textStart,cue.textEnd).trim();"
    + "if(!cueText){"
    + "for(let i=it.cues.length-1;i>=0;i--){if(it.cues[i].audioStart<=ps){const cand=it.text.slice(it.cues[i].textStart,it.cues[i].textEnd).trim();if(cand){cue=it.cues[i];cueText=cand;break}}}}"
    + "if(!cueText)return{text:'',visible:!1,done:!1};"
    + "const{segments,weights}=_splitCueUnits(cueText,opts.maxChars||145);"
    + "if(segments.length<=1)return{text:segments[0]||cueText,visible:!0,done:!1};"
    + "const localPlayed=Math.max(0,ps-cue.audioStart);"
    + "const actualDur=Math.max(1,cue.audioEnd-cue.audioStart);"
    + "const denom=cue.closed?actualDur:Math.max(actualDur,Math.round(cueText.length*_avgSamplesPerChar(it,opts.playbackRate||1)));"
    + "const ratio=Math.min(1,Math.max(0,localPlayed/Math.max(1,denom)));"
    + "let idx=weights.findIndex(w=>ratio<=w);"
    + "if(idx<0)idx=segments.length-1;"
    + "return{text:segments[idx]||cueText,visible:!0,done:!1}};"
    + "const resolveTurnCaption=(orderedKeys,renderedList,opts={})=>{"
    + "const rMap=new Map();"
    + "let totalRendered=0;"
    + "for(const r0 of(Array.isArray(renderedList)?renderedList:[])){"
    + "if(!r0||interruptedResps.has(String(r0.response_id||'')))continue;"
    + "const k=`${r0.response_id}:${r0.item_id}:${r0.content_index??0}`;"
    + "const smp=Math.max(0,Number(r0.samples||0));"
    + "rMap.set(k,(rMap.get(k)||0)+smp);totalRendered+=smp}"
    + "const activeKeys=[];let totalSent=0;"
    + "for(const k of(Array.isArray(orderedKeys)?orderedKeys:[])){"
    + "const it=items.get(k);if(!it||it.interrupted)continue;"
    + "activeKeys.push(k);totalSent+=it.sentSamples}"
    + "if(!activeKeys.length||totalRendered<=0)return{activeKey:'',text:'',visible:!1,allDone:!1};"
    + "const rawLat=Math.max(0,Number(opts.outputLatencySamples||0));"
    + "const lat=Math.min(rawLat,Math.max(0,Math.floor(totalSent*0.35)),4800);"
    + "if(totalRendered<=lat)return{activeKey:'',text:'',visible:!1,allDone:!1};"
    + "const cumAcoustic=totalRendered-lat;"
    + "const allAudioDone=activeKeys.every(k=>{const it=items.get(k);return it&&it.audioDone});"
    + "if(allAudioDone&&totalSent>0&&totalRendered>=totalSent&&!opts.playbackActive&&!(Number(opts.queued||0)>0)&&!opts.paused){"
    + "return{activeKey:'',text:'',visible:!1,allDone:!0}}"
    + "let cursor=0,chosenKey='',chosenSample=0;"
    + "for(const k of activeKeys){"
    + "const it=items.get(k),itemR=rMap.get(k)||0;"
    + "if(it.sentSamples<=0&&itemR<=0)continue;"
    + "const span=Math.max(it.sentSamples,itemR);"
    + "if(cumAcoustic<cursor+span||k===activeKeys[activeKeys.length-1]){"
    + "chosenKey=k;chosenSample=Math.min(itemR,Math.max(0,cumAcoustic-cursor));break}"
    + "cursor+=span}"
    + "if(!chosenKey)return{activeKey:'',text:'',visible:!1,allDone:!1};"
    + "const res=resolveCaptionAtSample(chosenKey,chosenSample,opts);"
    + "return{activeKey:chosenKey,text:res.text,visible:res.visible,allDone:Boolean(res.done&&allAudioDone)}};"
    + "return{noteTextDelta,noteAudioDelta,markDone,markResponseDone,interruptResponse,interruptKey,reset,getItem:k=>items.get(k),resolveCaptionAtSample,resolveTurnCaption,isResponseInterrupted:rid=>interruptedResps.has(String(rid||''))}};"
    # 3. Audio-first __owuiDriveAudioCaptions & no-wall-clock-drift __owuiRenderLiveCaptions
    + "window.__owuiDriveAudioCaptions=(text,opts,onSeg,sig)=>{"
    + "const{segments,weights,charOffsets}=_splitCueUnits(text,opts?.maxChars||145);"
    + "if(!segments.length){try{onSeg?.('')}catch{}return()=>{}}"
    + "let idx=-1,stopped=!1,rafId=0,pollId=0,boundEl=null,waitingFlag=!1;"
    + "let ssStarted=!1,ssPaused=!1,ssHasBoundary=!1,ssActiveStartMs=0,ssPausedAccumMs=0,ssPausedAtMs=0;"
    + "const emit=i=>{if(stopped)return;if(i===idx)return;idx=i;try{onSeg?.(segments[i]||'')}catch{}};"
    + "if(!opts?.deferInitialEmit)emit(0);"
    + "const expectKey=opts?.expectedKey?String(opts.expectedKey):'';"
    + "const getEl=()=>{try{return typeof opts?.getAudioEl==='function'?opts.getAudioEl():opts?.audioEl||null}catch{return null}};"
    + "const detachEl=el=>{"
    + "if(!el||typeof el.removeEventListener!=='function')return;"
    + "for(const evN of['timeupdate','playing','waiting','stalled','pause','ended','error','loadedmetadata','ratechange'])el.removeEventListener(evN,onElEv)};"
    + "const isElMatches=el=>{"
    + "if(!el)return !1;"
    + "if(expectKey&&el.dataset?.ttsKey&&String(el.dataset.ttsKey)!==expectKey)return !1;"
    + "if(expectKey&&!el.dataset?.ttsKey&&!(el.src))return !1;"
    + "return !0};"
    + "const attachEl=el=>{"
    + "if(el===boundEl)return;"
    + "detachEl(boundEl);boundEl=el;waitingFlag=Boolean(el?.__owuiWaiting);"
    + "if(el&&typeof el.addEventListener==='function'){"
    + "for(const evN of['timeupdate','playing','waiting','stalled','pause','ended','error','loadedmetadata','ratechange'])el.addEventListener(evN,onElEv)}};"
    + "const pick=()=>{"
    + "if(stopped)return;"
    + "const aEl=getEl();"
    + "if(aEl){"
    + "attachEl(aEl);"
    + "if(!isElMatches(aEl))return;"
    + "if(aEl.ended){try{opts?.onComplete?.('ended')}catch{}return}"
    + "if(aEl.error){return}"
    + "if(waitingFlag||aEl.__owuiWaiting)return;"
    + "if(aEl.paused===!0)return;"
    + "if(Number.isFinite(aEl.duration)&&aEl.duration>0.05&&aEl.src){"
    + "const ratio=Math.min(1,Math.max(0,Number(aEl.currentTime||0)/aEl.duration));"
    + "let ni=weights.findIndex(w=>ratio<=w);if(ni<0)ni=segments.length-1;"
    + "emit(ni);if(idx<0)emit(0);return}"
    + "return}"
    + "if(opts?.speechSynthesis||(!opts?.expectAudioEl&&!aEl)){"
    + "if(!ssStarted||ssPaused||ssHasBoundary)return;"
    + "const rate=Math.max(0.25,Number(opts?.rate||1));"
    + "const estMs=Math.max(1500,Math.round(String(text||'').length*(68/rate)));"
    + "const elapsed=ssPausedAccumMs+(Date.now()-ssActiveStartMs);"
    + "const ratio=Math.min(1,Math.max(0,elapsed/estMs));"
    + "let ni=weights.findIndex(w=>ratio<=w);if(ni<0)ni=segments.length-1;emit(ni)}};"
    + "const onElEv=ev=>{"
    + "if(stopped)return;"
    + "const t0=ev?.type||'';"
    + "if(t0==='waiting'||t0==='stalled'){waitingFlag=!0;return}"
    + "if(t0==='playing'||t0==='timeupdate'){waitingFlag=!1}"
    + "pick()};"
    + "const tickLoop=()=>{"
    + "if(stopped)return;"
    + "pick();"
    + "if(segments.length>1||idx<0){"
    + "if(typeof requestAnimationFrame==='function')rafId=requestAnimationFrame(tickLoop);"
    + "else pollId=setTimeout(tickLoop,60)}};"
    + "if(opts?.bindTracker&&typeof opts.bindTracker==='function'){"
    + "opts.bindTracker({"
    + "onStart:()=>{if(stopped)return;ssStarted=!0;ssPaused=!1;ssActiveStartMs=Date.now();ssPausedAccumMs=0;emit(0);pick()},"
    + "onPause:()=>{if(stopped||!ssStarted||ssPaused)return;ssPaused=!0;ssPausedAtMs=Date.now();ssPausedAccumMs+=Math.max(0,ssPausedAtMs-ssActiveStartMs)},"
    + "onResume:()=>{if(stopped||!ssPaused)return;ssPaused=!1;ssActiveStartMs=Date.now();pick()},"
    + "onBoundary:ci=>{if(stopped||typeof ci!=='number'||ci<0)return;ssStarted=!0;ssHasBoundary=!0;let hit=charOffsets.findIndex(c=>ci>=c.start&&ci<c.end);if(hit<0){for(let k=charOffsets.length-1;k>=0;k--)if(ci>=charOffsets[k].start){hit=k;break}}if(hit<0)hit=0;emit(hit)},"
    + "onEnd:()=>{stop()}})"
    + "}"
    + "if(typeof requestAnimationFrame==='function'){rafId=requestAnimationFrame(tickLoop)}"
    + "else{pollId=setInterval(pick,60)}"
    + "const stop=()=>{"
    + "if(stopped)return;stopped=!0;"
    + "if(rafId&&typeof cancelAnimationFrame==='function')cancelAnimationFrame(rafId);"
    + "if(pollId){clearInterval(pollId);clearTimeout(pollId)}"
    + "detachEl(boundEl);boundEl=null;"
    + "sig?.removeEventListener?.('abort',stop)};"
    + "sig?.addEventListener?.('abort',stop,{once:!0});"
    + "return stop};"
    + "window.__owuiRenderLiveCaptions=(capBox,capREl,capTEl,role,rawText,st0)=>{"
    + "const st=st0||(window.__owuiDefaultCapSt||(window.__owuiDefaultCapSt={}));"
    + "clearTimeout(st.timer);st.timer=null;"
    + "const cr=String(role||''),txt=String(rawText||'').trim();"
    + "capBox?.classList?.toggle?.('hidden',!txt);"
    + "if(!txt){st.role='';st.fullText='';st.idx=0;st.shownAt=0;st.segs=[];if(capREl)capREl.textContent='';if(capTEl)capTEl.textContent='';return}"
    + "if(capREl){capREl.textContent=cr==='You'?'You':(cr==='Assistant'?'Speaking':'');capREl.classList?.toggle?.('text-sky-300',cr==='You');capREl.classList?.toggle?.('text-emerald-300',cr==='Assistant')}"
    + "if(!capTEl)return;"
    + "if(cr!=='Assistant'){"
    + "const chg=st.role!==cr||st.fullText!==txt;st.role=cr;st.fullText=txt;st.idx=0;st.segs=[txt];"
    + "capTEl.classList?.toggle?.('text-left',txt.length>85||txt.includes('\\n'));"
    + "if(capTEl.textContent!==txt)capTEl.textContent=txt;if(chg)capTEl.scrollTop=0;return}"
    + "const{segments}=_splitCueUnits(txt,145);"
    + "const disp=segments.length<=1?(segments[0]||txt):(segments[0]||txt);"
    + "const chg=st.role!==cr||st.fullText!==disp;"
    + "st.role='Assistant';st.fullText=txt;st.idx=0;st.segs=segments;"
    + "capTEl.classList?.toggle?.('text-left',disp.length>85||disp.includes('\\n'));"
    + "if(capTEl.textContent!==disp){capTEl.textContent=disp;if(chg)capTEl.scrollTop=0}};"
    # 4. Mobile-safe WAV/PCM16 builder (RIFF header even on single-chunk pcm16 + Blob URL), media priming,
    #    and Standard Voice Native Audio Out incremental streamer (SSE sync + gapless WebAudio + <audio> fallback)
    + "const _b64ToU8=b=>{"
    + "try{const bin=atob(String(b||''));const u8=new Uint8Array(bin.length);for(let i=0;i<bin.length;i++)u8[i]=bin.charCodeAt(i);return u8}catch{return new Uint8Array(0)}};"
    + "const _u8ToB64=u8=>{let bin='';for(let i=0;i<u8.length;i+=8192)bin+=String.fromCharCode(...u8.subarray(i,i+8192));return btoa(bin)};"
    + "const _isRiffWav=u8=>Boolean(u8&&u8.length>=44&&u8[0]===0x52&&u8[1]===0x49&&u8[2]===0x46&&u8[3]===0x46&&u8[8]===0x57&&u8[9]===0x41&&u8[10]===0x56&&u8[11]===0x45);"
    + "const _writeRiffHeader=(dv,pcmLen,sr)=>{const ws=(o,t)=>{for(let i=0;i<t.length;i++)dv.setUint8(o+i,t.charCodeAt(i))};ws(0,'RIFF');dv.setUint32(4,36+pcmLen,!0);ws(8,'WAVE');ws(12,'fmt ');dv.setUint32(16,16,!0);dv.setUint16(20,1,!0);dv.setUint16(22,1,!0);dv.setUint32(24,sr,!0);dv.setUint32(28,sr*2,!0);dv.setUint16(32,2,!0);dv.setUint16(34,16,!0);ws(36,'data');dv.setUint32(40,pcmLen,!0)};"
    + "const _extractPcmFromChunk=u8=>{"
    + "if(!_isRiffWav(u8))return u8;"
    + "const dv=new DataView(u8.buffer,u8.byteOffset,u8.byteLength);"
    + "let pos=12;while(pos+8<=u8.length){const cid=String.fromCharCode(u8[pos],u8[pos+1],u8[pos+2],u8[pos+3]);const clen=dv.getUint32(pos+4,!0);if(cid==='data')return u8.subarray(pos+8,Math.min(u8.length,pos+8+clen));pos+=8+clen+(clen%2)}"
    + "return u8.subarray(44)};"
    + "const _buildWavPayload=aud=>{"
    + "if(!aud||typeof aud!=='object')return null;"
    + "const list=Array.isArray(aud.chunks)&&aud.chunks.length?aud.chunks:(aud.data?String(aud.data).split(',').filter(Boolean):[]);"
    + "if(!list.length)return null;"
    + "const fmt=String(aud.format||'wav').trim().toLowerCase();"
    + "const sr=Math.max(8000,Number(aud.sample_rate)||24000);"
    + "if(list.length===1){"
    + "const u8=_b64ToU8(list[0]);if(!u8.length)return null;"
    + "if(['mp3','opus','ogg','aac','flac','webm'].includes(fmt))return{bytes:u8,mime:fmt==='mp3'?'audio/mpeg':`audio/${fmt}`};"
    + "if(_isRiffWav(u8))return{bytes:u8,mime:'audio/wav'};"
    + "const out=new Uint8Array(44+u8.length);_writeRiffHeader(new DataView(out.buffer),u8.length,sr);out.set(u8,44);"
    + "return{bytes:out,mime:'audio/wav'}}"
    + "let hdr=null,pcmParts=[],totalLen=0;"
    + "for(const item of list){const u8=_b64ToU8(item);if(!u8.length)continue;if(_isRiffWav(u8)){if(!hdr)hdr=u8.slice(0,44);const pl=_extractPcmFromChunk(u8);pcmParts.push(pl);totalLen+=pl.length}else{pcmParts.push(u8);totalLen+=u8.length}}"
    + "if(!totalLen)return null;"
    + "const out=new Uint8Array(44+totalLen);"
    + "if(hdr)out.set(hdr,0);else _writeRiffHeader(new DataView(out.buffer),totalLen,sr);"
    + "const dv=new DataView(out.buffer);dv.setUint32(4,36+totalLen,!0);dv.setUint32(40,totalLen,!0);"
    + "let off=44;for(const pl of pcmParts){out.set(pl,off);off+=pl.length}"
    + "return{bytes:out,mime:'audio/wav'}};"
    + "window.__owuiBuildWavDataUri=aud=>{const res=_buildWavPayload(aud);if(!res)return'';return`data:${res.mime};base64,${_u8ToB64(res.bytes)}`};"
    + "window.__owuiBuildWavPlaybackUrl=aud=>{"
    + "const res=_buildWavPayload(aud);if(!res)return{url:'',blobCreated:!1};"
    + "try{if(typeof Blob==='function'&&typeof URL!=='undefined'&&typeof URL.createObjectURL==='function'){"
    + "return{url:URL.createObjectURL(new Blob([res.bytes],{type:res.mime})),blobCreated:!0}}}catch{}"
    + "return{url:`data:${res.mime};base64,${_u8ToB64(res.bytes)}`,blobCreated:!1}};"
    + "window.__owuiPlayNativeChatAudio=msgObj=>{try{if(!msgObj?.audio)return !1;"
    + "const built=window.__owuiBuildWavPlaybackUrl(msgObj.audio);if(!built?.url)return !1;"
    + "if(window.__owuiActiveNativeChatAudio){try{const prev=window.__owuiActiveNativeChatAudio;prev.pause();if(prev.__owuiBlobUrl&&typeof URL?.revokeObjectURL==='function')URL.revokeObjectURL(prev.__owuiBlobUrl)}catch{}}"
    + "if(typeof Audio==='function'){const el=new Audio(built.url);try{el.setAttribute('playsinline','');el.setAttribute('webkit-playsinline','')}catch{};if(built.blobCreated)el.__owuiBlobUrl=built.url;"
    + "const rev=()=>{if(el.__owuiBlobUrl){try{URL.revokeObjectURL(el.__owuiBlobUrl)}catch{}el.__owuiBlobUrl=''}};el.addEventListener?.('ended',rev,{once:!0});el.addEventListener?.('error',rev,{once:!0});"
    + "window.__owuiActiveNativeChatAudio=el;el.play().catch(()=>{});return !0}if(built.blobCreated)try{URL.revokeObjectURL(built.url)}catch{}return !1}catch{return !1}};"
    + "let _stdPlayCtx=null,_silentWavData='';"
    + "const _getSilentWavUri=()=>{if(_silentWavData)return _silentWavData;const b=new Uint8Array(46);_writeRiffHeader(new DataView(b.buffer),2,22050);_silentWavData=`data:audio/wav;base64,${_u8ToB64(b)}`;return _silentWavData};"
    + "const _primeCtxSilent=ctx=>{if(!ctx||ctx.state==='closed')return;try{if(ctx.state!=='running')ctx.resume?.().catch(()=>{})}catch{}"
    + "try{if(typeof ctx.createBuffer==='function'&&typeof ctx.createBufferSource==='function'){const b=ctx.createBuffer(1,1,Math.max(22050,Math.min(48000,Number(ctx.sampleRate)||24000))),s=ctx.createBufferSource();s.buffer=b;s.connect(ctx.destination);s.start(0)}}catch{}};"
    + "window.__owuiGetStdPlaybackCtx=()=>{try{const AC=window.AudioContext||window.webkitAudioContext;if(!AC)return null;if(!_stdPlayCtx||_stdPlayCtx.state==='closed'){_stdPlayCtx=new AC()}return _stdPlayCtx}catch{return null}};"
    + "window.__owuiPrimeStdPlayback=audioEl=>{"
    + "const ctx=window.__owuiGetStdPlaybackCtx();_primeCtxSilent(ctx);"
    + "if(audioEl){try{audioEl.setAttribute?.('playsinline','');audioEl.setAttribute?.('webkit-playsinline','')}catch{}"
    + "try{if(audioEl.paused&&!audioEl.src){const su=_getSilentWavUri();audioEl.muted=!0;audioEl.src=su;const p=audioEl.play?.();if(p&&typeof p.then==='function'){p.then(()=>{if(audioEl.src===su){audioEl.pause();audioEl.currentTime=0;try{audioEl.removeAttribute?.('src');audioEl.src=''}catch{}audioEl.muted=!1;audioEl.__owuiPrimed=!0}}).catch(()=>{if(audioEl.src===su){try{audioEl.removeAttribute?.('src');audioEl.src=''}catch{}audioEl.muted=!1}})}}}catch{}}};"
    + "window.__owuiResumeStdMobileMedia=(audioEl,micCtx,visCtx)=>{"
    + "for(const c0 of[_stdPlayCtx,micCtx,visCtx]){if(c0&&c0.state!=='running'&&c0.state!=='closed'){_primeCtxSilent(c0)}}"
    + "if(audioEl&&!audioEl.__owuiPrimed&&audioEl.paused&&!audioEl.src){window.__owuiPrimeStdPlayback(audioEl)}};"
    + "window.__owuiPrimeRealtimeAudio=br=>{"
    + "try{const AC=window.AudioContext||window.webkitAudioContext;if(!AC)return null;"
    + "let ctx=br?._prewarmedContext||br?.context||null;"
    + "if(!ctx||ctx.state==='closed'){try{ctx=new AC({sampleRate:24e3})}catch{ctx=new AC()}}"
    + "_primeCtxSilent(ctx);"
    + "if(br)br._prewarmedContext=ctx;"
    + "return ctx}catch{return null}};"
    + "window.__owuiAttachRealtimeAudio=br=>{"
    + "if(!br||!br.context)return;"
    + "const syncSusp=()=>{const next=Boolean(br.context&&br.context.state!=='running');if(br.audioSuspended!==next){br.audioSuspended=next;try{br.options?.change?.()}catch{}}};"
    + "try{br.context.onstatechange=()=>{syncSusp()}}catch{}"
    + "syncSusp();"
    + "try{br._rtGestureOff?.()}catch{}"
    + "if(typeof document==='undefined')return;"
    + "const onG=()=>{if(!br.context||br.context.state==='closed')return;if(br.context.state!=='running'){_primeCtxSilent(br.context);syncSusp()}};"
    + "document.addEventListener('pointerdown',onG,!0);document.addEventListener('touchend',onG,!0);document.addEventListener('keydown',onG,!0);"
    + "br._rtGestureOff=()=>{try{document.removeEventListener('pointerdown',onG,!0);document.removeEventListener('touchend',onG,!0);document.removeEventListener('keydown',onG,!0)}catch{}}};"
    + "const _decodePcm16F32=(b64,defaultSr=24000)=>{"
    + "const u8=_b64ToU8(b64);if(u8.length<2)return{f32:new Float32Array(0),sampleRate:defaultSr};"
    + "let pcm=u8,sr=Number(defaultSr)||24000;"
    + "if(_isRiffWav(u8)){const dvH=new DataView(u8.buffer,u8.byteOffset,u8.byteLength);const parsedSr=dvH.getUint32(24,!0);if(parsedSr>=8000&&parsedSr<=192000)sr=parsedSr;pcm=_extractPcmFromChunk(u8)}"
    + "const n=Math.floor(pcm.length/2);const f32=new Float32Array(n);const dv=new DataView(pcm.buffer,pcm.byteOffset,n*2);"
    + "for(let i=0;i<n;i++)f32[i]=dv.getInt16(i*2,!0)/32768;"
    + "return{f32,sampleRate:sr}};"
    + "const _resampleF32=(src,inSr,outSr)=>{if(!outSr||inSr===outSr||src.length<2)return{data:src,rate:inSr};const ratio=inSr/outSr,len=Math.max(1,Math.floor(src.length/ratio)),out=new Float32Array(len);for(let i=0;i<len;i++){const pos=i*ratio,i0=Math.min(src.length-1,Math.floor(pos)),i1=Math.min(src.length-1,i0+1),frac=pos-i0;out[i]=src[i0]+(src[i1]-src[i0])*frac}return{data:out,rate:outSr}};"
    + "window.__owuiEmitNativeAudioSync=(msgObj,payload,ctx)=>{"
    + "if(!msgObj||!ctx||ctx.shared||!ctx.inCall||ctx.rtConnected)return !1;"
    + "if(!window.__owuiShouldUseVoiceNativeAudioOut?.(msgObj?.model,msgObj))return !1;"
    + "const txt=String(ctx.text||'');"
    + "const prevLen=Number(msgObj.__owuiSyncPrevLen||0);"
    + "const deltaText=txt.length>prevLen?txt.slice(prevLen):'';"
    + "if(txt.length>prevLen)msgObj.__owuiSyncPrevLen=txt.length;"
    + "const raw=(payload&&(payload.audio||payload.choices?.[0]?.delta?.audio||payload.choices?.[0]?.message?.audio))||null;"
    + "const hasAud=Boolean(raw&&typeof raw==='object'&&raw.data);"
    + "if(hasAud){"
    + "if(ctx.done&&!msgObj.__owuiNativeStreamed)return !1;"
    + "msgObj.__owuiNativeStreamed=!0;"
    + "if(msgObj.audio&&typeof msgObj.audio==='object')msgObj.audio.__owuiNativeStreamed=!0;"
    + "ctx.dispatch?.(new CustomEvent('chat:audio_chunk',{detail:{id:msgObj.id,data:raw.data,format:raw.format||'pcm16',sampleRate:Number(raw.sample_rate)||24000,deltaText,text:txt,done:Boolean(ctx.done)}}));"
    + "return !0}"
    + "if(deltaText){"
    + "ctx.dispatch?.(new CustomEvent('chat:text_sync',{detail:{id:msgObj.id,deltaText,text:txt,done:Boolean(ctx.done)}}))}"
    + "return !1};"
    + "window.__owuiCreateNativeStreamPlayer=(opts={})=>{"
    + "const msgId=String(opts.msgId||'');const tl=window.__owuiCreateAudioCueTimeline();"
    + "let stopped=!1,settled=!1,streamDone=!1,paused=!1,audioElMode=!1,nextSec=0,totalSamples=0,sampleRate=24000,rafId=0,pollId=0,watchTimer=0,firstSchedWall=0,firstSchedCtxTime=0;"
    + "let segments=[];let activeNodes=[];let nodesEnded=0;let backupChunks=[];let analyser=null,gainNode=null,analyserData=null;"
    + "let lastCap='';"
    + "const emitCap=tx=>{const c0=String(tx||'');if(c0!==lastCap){lastCap=c0;try{opts.onCaption?.(c0)}catch{}}};"
    + "const getRate=()=>{try{return Math.max(0.25,Math.min(4,Number(opts.getPlaybackRate?.()||1)))}catch{return 1}};"
    + "const clearWatch=()=>{if(watchTimer){clearTimeout(watchTimer);watchTimer=0}};"
    + "const cancelNodes=()=>{for(const n of activeNodes){try{n.onended=null;n.stop()}catch{}try{n.disconnect()}catch{}}activeNodes=[];try{gainNode?.disconnect()}catch{}gainNode=null;analyser=null;segments=[];nodesEnded=0};"
    + "const ensureGraph=ctx=>{"
    + "if(!ctx||ctx.state==='closed'||typeof ctx.createBuffer!=='function'||typeof ctx.createBufferSource!=='function')return !1;"
    + "if(!gainNode){try{gainNode=ctx.createGain();if(typeof ctx.createAnalyser==='function'){analyser=ctx.createAnalyser();analyser.fftSize=256;analyserData=new Float32Array(analyser.fftSize);gainNode.connect(analyser);analyser.connect(ctx.destination)}else{gainNode.connect(ctx.destination)}}catch{gainNode=null;analyser=null;return !1}}"
    + "return !0};"
    + "const computePlayedSamples=ctx=>{"
    + "if(!segments.length)return{played:0,remaining:0,buffering:!1};"
    + "const now=Number(ctx?.currentTime||0);"
    + "let played=0;let active=!1;"
    + "for(const s of segments){"
    + "if(now>=s.endSec){played=s.endSample}"
    + "else if(now>s.startSec){const frac=(now-s.startSec)/Math.max(1e-6,s.endSec-s.startSec);played=s.startSample+Math.floor(frac*(s.endSample-s.startSample));active=!0;break}"
    + "else{break}}"
    + "const remaining=Math.max(0,totalSamples-played);"
    + "const lastEnd=segments[segments.length-1]?.endSec||0;"
    + "const buffering=Boolean(!streamDone&&totalSamples>0&&!active&&now>=lastEnd&&remaining===0);"
    + "return{played,remaining,buffering,active}};"
    + "const settle=(status='ended')=>{"
    + "if(settled)return;settled=!0;clearWatch();"
    + "if(rafId&&typeof cancelAnimationFrame==='function')cancelAnimationFrame(rafId);"
    + "if(pollId){clearInterval(pollId);clearTimeout(pollId)}"
    + "rafId=0;pollId=0;"
    + "emitCap('');try{opts.onLevel?.(0,!1)}catch{}"
    + "try{opts.onEnded?.({status})}catch{}};"
    + "const flushToAudioFallback=fullText=>{"
    + "if(stopped||settled||!backupChunks.length)return !1;"
    + "clearWatch();cancelNodes();audioElMode=!0;"
    + "if(rafId&&typeof cancelAnimationFrame==='function')cancelAnimationFrame(rafId);"
    + "if(pollId){clearInterval(pollId);clearTimeout(pollId)}"
    + "rafId=0;pollId=0;"
    + "const items=backupChunks.splice(0,backupChunks.length);"
    + "const built=window.__owuiBuildWavPlaybackUrl?.({chunks:items.map(c0=>c0.b64),format:'pcm16',sample_rate:items[0]?.sr||sampleRate});"
    + "if(!built?.url)return !1;"
    + "const clipText=fullText!==void 0?String(fullText):items.map(c0=>c0.text||'').join('');"
    + "emitCap('');settled=Boolean(streamDone);"
    + "opts.onFallbackAudio?.(built.url,clipText,Boolean(built.blobCreated),Boolean(streamDone));"
    + "return !0};"
    + "const tick=()=>{"
    + "if(stopped||settled||audioElMode)return;"
    + "const ctx=opts.getAudioCtx?.()||null;"
    + "if(!ctx){if(streamDone&&backupChunks.length){flushToAudioFallback();return}if(streamDone&&!backupChunks.length)settle('ended');return}"
    + "if(paused||ctx.state!=='running'){"
    + "try{opts.onLevel?.(0,!1)}catch{}"
    + "if(ctx.state!=='running'&&!paused&&backupChunks.length&&firstSchedWall>0&&(Date.now()-firstSchedWall)>=220){if(flushToAudioFallback())return}"
    + "scheduleTick();return}"
    + "const st=computePlayedSamples(ctx);"
    + "if(st.played>256&&backupChunks.length&&streamDone){backupChunks.length=0}"
    + "const latSmp=Math.max(0,Math.round((Number(ctx.baseLatency||0)+Number(ctx.outputLatency||0))*sampleRate));"
    + "const effLat=Math.min(latSmp,Math.max(0,Math.floor(totalSamples*0.35)),Math.round(sampleRate*0.2));"
    + "const spkPlayed=st.played>effLat?(st.played-effLat):0;"
    + "const res=tl.resolveCaptionAtSample(msgId,spkPlayed,{playbackActive:st.active,queued:st.remaining,paused,playbackRate:getRate()});"
    + "if(res.visible)emitCap(res.text);else if(res.done)emitCap('');"
    + "if(analyser&&analyserData&&st.active){try{analyser.getFloatTimeDomainData(analyserData);let sq=0;for(let i=0;i<analyserData.length;i++)sq+=analyserData[i]*analyserData[i];opts.onLevel?.(Math.sqrt(sq/analyserData.length),!0)}catch{}}else{opts.onLevel?.(0,Boolean(st.active))}"
    + "const allPlayed=Boolean(streamDone&&segments.length&&(Number(ctx.currentTime||0)>=segments[segments.length-1].endSec||nodesEnded>=segments.length));"
    + "if(allPlayed){settle('ended');return}"
    + "scheduleTick()};"
    + "const scheduleTick=()=>{"
    + "if(stopped||settled||audioElMode)return;"
    + "if(typeof requestAnimationFrame==='function'){rafId=requestAnimationFrame(tick)}"
    + "else{pollId=setTimeout(tick,40)}};"
    + "const pushText=(deltaText,fullText)=>{"
    + "if(stopped)return;"
    + "if(deltaText)tl.noteTextDelta(msgId,deltaText,{sampleRate});"
    + "else if(fullText!==void 0)tl.noteTextDelta(msgId,'',{fullText,sampleRate})};"
    + "const pushAudio=(b64Data,fmt,srHint,deltaText,fullText)=>{"
    + "if(stopped)return;"
    + "if(deltaText)pushText(deltaText);else if(fullText!==void 0)pushText('',fullText);"
    + "const{f32,sampleRate:decSr}=_decodePcm16F32(b64Data,srHint||sampleRate);"
    + "if(!f32.length)return;"
    + "sampleRate=decSr;"
    + "tl.noteAudioDelta(msgId,f32.length,{sampleRate});"
    + "if(audioElMode){"
    + "const built=window.__owuiBuildWavPlaybackUrl?.({chunks:[String(b64Data)],format:'pcm16',sample_rate:sampleRate});"
    + "if(built?.url)opts.onFallbackAudio?.(built.url,deltaText||fullText||'',Boolean(built.blobCreated),!1);"
    + "return}"
    + "backupChunks.push({b64:String(b64Data),sr:sampleRate,text:String(deltaText||'')});"
    + "const ctx=opts.getAudioCtx?.()||null;"
    + "if(!ensureGraph(ctx)){return}"
    + "try{if(ctx.state!=='running')ctx.resume?.().catch(()=>{})}catch{}"
    + "if(ctx.state!=='running'&&!firstSchedWall){firstSchedWall=Date.now();firstSchedCtxTime=Number(ctx.currentTime||0);if(!watchTimer){watchTimer=setTimeout(()=>{watchTimer=0;if(!stopped&&!settled&&!audioElMode&&ctx.state!=='running'&&backupChunks.length){flushToAudioFallback(fullText)}},220)}}"
    + "if(ctx.state!=='running')return;"
    + "clearWatch();if(!firstSchedWall){firstSchedWall=Date.now();firstSchedCtxTime=Number(ctx.currentTime||0)}"
    + "let buf=null,bufF32=f32,bufSr=sampleRate;"
    + "try{buf=ctx.createBuffer(1,bufF32.length,bufSr)}catch{try{const rs=_resampleF32(bufF32,bufSr,Number(ctx.sampleRate)||48000);buf=ctx.createBuffer(1,rs.data.length,rs.rate)}catch{flushToAudioFallback(fullText);return}}"
    + "if(typeof buf.copyToChannel==='function')buf.copyToChannel(buf.length===bufF32.length?bufF32:_resampleF32(f32,sampleRate,buf.sampleRate).data,0);"
    + "else{const ch=buf.getChannelData(0);ch.set(buf.length===bufF32.length?bufF32:_resampleF32(f32,sampleRate,buf.sampleRate).data)}"
    + "const src=ctx.createBufferSource();src.buffer=buf;"
    + "const rate=getRate();if(src.playbackRate)src.playbackRate.value=rate;"
    + "src.connect(gainNode);"
    + "const now=Number(ctx.currentTime||0);"
    + "const startSec=segments.length?Math.max(now+0.005,nextSec):Math.max(now+0.02,nextSec);"
    + "const durSec=buf.duration/rate;"
    + "const endSec=startSec+durSec;"
    + "const startSample=totalSamples;const endSample=totalSamples+f32.length;"
    + "totalSamples=endSample;nextSec=endSec;"
    + "segments.push({startSec,endSec,startSample,endSample,sampleRate});"
    + "activeNodes.push(src);"
    + "src.onended=()=>{nodesEnded+=1;activeNodes=activeNodes.filter(x=>x!==src);tick()};"
    + "try{src.start(startSec)}catch{try{src.start()}catch{}}"
    + "opts.onPlaying?.();"
    + "if(!rafId&&!pollId)scheduleTick()};"
    + "const markComplete=fullText=>{"
    + "if(stopped)return;"
    + "if(fullText!==void 0)tl.noteTextDelta(msgId,'',{fullText,sampleRate});"
    + "tl.markDone(msgId);streamDone=!0;"
    + "const ctx=opts.getAudioCtx?.()||null;"
    + "const ctxStalled=Boolean(!ctx||ctx.state!=='running'||!segments.length||(firstSchedWall&&Date.now()-firstSchedWall>=250&&Number(ctx.currentTime||0)<=firstSchedCtxTime&&!paused));"
    + "if(audioElMode){settled=!0;return}"
    + "if(backupChunks.length&&ctxStalled){if(flushToAudioFallback(fullText))return}"
    + "if(!segments.length||!ctx||(streamDone&&segments.length&&Number(ctx.currentTime||0)>=segments[segments.length-1].endSec)){tick()}else if(!rafId&&!pollId){scheduleTick()}};"
    + "const pause=()=>{paused=!0;const ctx=opts.getAudioCtx?.();try{ctx?.suspend?.()}catch{}};"
    + "const resume=()=>{paused=!1;const ctx=opts.getAudioCtx?.();try{ctx?.resume?.()}catch{};scheduleTick()};"
    + "const stop=(reason='interrupted')=>{"
    + "if(stopped)return;stopped=!0;clearWatch();cancelNodes();backupChunks=[];"
    + "tl.interruptKey(msgId);"
    + "settle(reason)};"
    + "return{msgId,pushText,pushAudio,markComplete,pause,resume,stop,isSettled:()=>settled,getState:()=>({totalSamples,streamDone,paused,settled,stopped,audioElMode})}};"
    + "})();"
)


def _replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count == 0:
        raise RuntimeError(f"Expected anchor not found for {label}: {old[:120]!r}")
    if count > 1:
        raise RuntimeError(f"Expected single anchor for {label}, found {count}: {old[:120]!r}")
    return text.replace(old, new, 1)


def _patch_24khz_worklet_b64(text: str) -> str:
    pattern = re.compile(
        r'(this\.context\.sampleRate===24e3\)\{await this\.context\.audioWorklet\.addModule\(new URL\("data:text/javascript;base64,)([A-Za-z0-9+/=]+)(",import\.meta\.url\)\)\})'
    )
    matches = list(pattern.finditer(text))
    if len(matches) != 1:
        raise RuntimeError(f"Expected 1 24kHz AudioWorklet B64 match, found {len(matches)}")
    m = matches[0]
    decoded = base64.b64decode(m.group(2)).decode("utf-8")

    decoded = _replace_once(
        decoded,
        "\t\tthis.clearId = 0;\n",
        "\t\tthis.clearId = 0;\n\t\tthis.lastActiveKey = '';\n",
        "24kHz worklet constructor lastActiveKey",
    )
    decoded = _replace_once(
        decoded,
        "\t\t\t\tthis.rendered.clear();\n\t\t\t\tthis.ended.clear();\n",
        "\t\t\t\tthis.rendered.clear();\n\t\t\t\tthis.ended.clear();\n\t\t\t\tthis.lastActiveKey = '';\n",
        "24kHz worklet clear lastActiveKey",
    )
    decoded = _replace_once(
        decoded,
        "\t\t\t\tconst key = `${chunk.item_id}:${chunk.content_index}`;\n",
        "\t\t\t\tthis.lastActiveKey = `${chunk.response_id}:${chunk.item_id}:${chunk.content_index}`;\n\t\t\t\tconst key = `${chunk.item_id}:${chunk.content_index}`;\n",
        "24kHz worklet record lastActiveKey",
    )
    decoded = _replace_once(
        decoded,
        "\t\t\tthis.port.postMessage({\n"
        "\t\t\t\ttype: 'playback',\n"
        "\t\t\t\tclearId: this.clearId,\n"
        "\t\t\t\tplaybackActive: this.playbackSamples > 0,\n"
        "\t\t\t\tqueued: this.queued,\n"
        "\t\t\t\treceived: this.received,\n"
        "\t\t\t\tinputLevel: Math.sqrt(this.inputEnergy / this.levelSamples),\n"
        "\t\t\t\toutputLevel: Math.sqrt(this.outputEnergy / this.levelSamples)\n"
        "\t\t\t});",
        "\t\t\tthis.port.postMessage({\n"
        "\t\t\t\ttype: 'playback',\n"
        "\t\t\t\tclearId: this.clearId,\n"
        "\t\t\t\tpaused: Boolean(this.paused),\n"
        "\t\t\t\tplaying: Boolean(this.playing),\n"
        "\t\t\t\tplaybackActive: this.playbackSamples > 0,\n"
        "\t\t\t\tqueued: this.queued,\n"
        "\t\t\t\treceived: this.received,\n"
        "\t\t\t\tactiveKey: this.queue[0] ? `${this.queue[0].response_id}:${this.queue[0].item_id}:${this.queue[0].content_index}` : (this.lastActiveKey || ''),\n"
        "\t\t\t\trendered: [...this.rendered.values()],\n"
        "\t\t\t\tinputLevel: Math.sqrt(this.inputEnergy / this.levelSamples),\n"
        "\t\t\t\toutputLevel: Math.sqrt(this.outputEnergy / this.levelSamples)\n"
        "\t\t\t});",
        "24kHz worklet playback message includes paused/rendered/activeKey",
    )

    reencoded = base64.b64encode(decoded.encode("utf-8")).decode("ascii")
    return text[: m.start(2)] + reencoded + text[m.end(2) :]


def apply_stage_j_subtitle_sync_patch(content: str) -> str:
    if PATCH_MARKER in content:
        return content
    if REQUIRED_MARKER not in content:
        raise RuntimeError(f"Expected {REQUIRED_MARKER} before applying Stage J patch")

    # 1. Inject Stage J helpers as top-level initializer after Steps 9/10/11 (before module export)
    content = _replace_once(
        content,
        "return se(),f0}export{vm as A,",
        "return se(),f0}" + STAGE_J_HELPER_JS + "export{vm as A,",
        "Inject Stage J helpers before module export",
    )

    # 2. Update 24kHz base64 AudioWorklet
    content = _patch_24khz_worklet_b64(content)

    # 3. Update inline resampler Blob AudioWorklet (non-24kHz sampleRate e.g. 48kHz)
    content = _replace_once(
        content,
        "this.clearId=0;this.inPhase=0;",
        "this.clearId=0;this.lastActiveKey=\"\";this.inPhase=0;",
        "Resampler worklet constructor lastActiveKey",
    )
    content = _replace_once(
        content,
        "this.rendered.clear();this.ended.clear();this.outPhase=0;this.hasOutPair=false}}",
        "this.rendered.clear();this.ended.clear();this.lastActiveKey=\"\";this.outPhase=0;this.hasOutPair=false}}",
        "Resampler worklet clear lastActiveKey",
    )
    content = _replace_once(
        content,
        "_pop24(){if(!this.queue.length)return null;const ch=this.queue[0],s=ch.samples[ch.offset++];this.queued--;this.playbackSamples++;const k=ch.item_id+\":\"+ch.content_index,",
        "_pop24(){if(!this.queue.length)return null;const ch=this.queue[0],s=ch.samples[ch.offset++];this.queued--;this.playbackSamples++;this.lastActiveKey=ch.response_id+\":\"+ch.item_id+\":\"+ch.content_index;const k=ch.item_id+\":\"+ch.content_index,",
        "Resampler worklet _pop24 records lastActiveKey",
    )
    content = _replace_once(
        content,
        "if(++this.ticks%8===0){this.port.postMessage({type:\"playback\",clearId:this.clearId,playbackActive:this.playbackSamples>0,queued:this.queued,received:this.received,inputLevel:Math.sqrt(this.inputEnergy/this.levelSamples),outputLevel:Math.sqrt(this.outputEnergy/this.levelSamples)});",
        "if(++this.ticks%8===0){this.port.postMessage({type:\"playback\",clearId:this.clearId,paused:Boolean(this.paused),playing:Boolean(this.playing),playbackActive:this.playbackSamples>0,queued:this.queued,received:this.received,activeKey:this.queue[0]?this.queue[0].response_id+\":\"+this.queue[0].item_id+\":\"+this.queue[0].content_index:(this.lastActiveKey||\"\"),rendered:[...this.rendered.values()],inputLevel:Math.sqrt(this.inputEnergy/this.levelSamples),outputLevel:Math.sqrt(this.outputEnergy/this.levelSamples)});",
        "Resampler worklet playback message includes paused/rendered/activeKey",
    )

    # 4. C2 constructor fields, mobile AudioContext lifecycle, audio-synced caption helper, audioEvent, event, stopSpeaking, cleanup
    content = _replace_once(
        content,
        "clearId=0;sentSamples=0;clears=new Map;",
        "clearId=0;sentSamples=0;clears=new Map;audioSuspended=!1;_prewarmedContext=null;_rtGestureOff=null;_rtCapSync=null;_rtPaused=!1;_rtRendered=[];_rtActiveKey=\"\";_rtItemOrder=[];"
        "_ensureRtCap(){return this._rtCapSync||(this._rtCapSync=window.__owuiCreateAudioCueTimeline?.()||null)}"
        "_syncRealtimeCaptions(o){"
        "if(this.clears.size>0)return!1;"
        "const prevR=this.captionRole,prevT=this.captionText;"
        "if(!this._rtCapSync){"
        "if(prevR===\"Assistant\"&&o&&!this.speaking&&!o.playbackActive&&(o.queued??0)===0&&!this.activeResponse&&!this.responseRequested&&!this._rtPaused){this.captionRole=\"\";this.captionText=\"\";return prevR!==this.captionRole||prevT!==this.captionText}"
        "return!1}"
        "if(prevR===\"You\"&&!this._rtRendered.some(r0=>!this.interrupted.has(r0.response_id)&&r0.samples>0))return!1;"
        "const outLatSec=Math.max(0,Number(this.context?.baseLatency??0)+Number(this.context?.outputLatency??0));"
        "const outLatSamples=Math.round(outLatSec*24e3);"
        "const res=this._rtCapSync.resolveTurnCaption(this._rtItemOrder,this._rtRendered,{outputLatencySamples:outLatSamples,playbackActive:this.playbackActive,queued:o?.queued??0,paused:this._rtPaused,activeKey:this._rtActiveKey});"
        "if(res.visible&&res.text){this.captionRole=\"Assistant\";this.captionText=res.text}"
        "else if(prevR===\"Assistant\"&&!this._rtPaused&&(res.allDone||(!this.speaking&&!this.playbackActive&&(o?.queued??0)===0&&!this.activeResponse&&!this.responseRequested))){this.captionRole=\"\";this.captionText=\"\"}"
        "return prevR!==this.captionRole||prevT!==this.captionText}",
        "C2 caption synchronization fields and _syncRealtimeCaptions",
    )

    content = _replace_once(
        content,
        "this.error=\"\",this.captionRole=\"\",this.captionText=\"\",this.connecting=!0,",
        "this.error=\"\",this.captionRole=\"\",this.captionText=\"\",this._rtCapSync=null,this._rtPaused=!1,this._rtRendered=[],this._rtActiveKey=\"\",this._rtItemOrder=[],this.connecting=!0,",
        "C2 connect resets caption sync state",
    )

    content = _replace_once(
        content,
        "else if(o.type===\"playback\"){if((o.clearId??0)<this.clearId)return;const a=!!o.playbackActive,d=this.playbackActive!==a;this.playbackActive=a;const c=this.muted?0:o.inputLevel??0,w=o.outputLevel??0,m=Math.abs(c-this.inputLevel)>.002||Math.abs(w-this.outputLevel)>.002,E=o.queued>0||this.sentSamples>o.received,b=this.speaking!==E;this.speaking=E,!this.speaking&&!this.activeResponse&&!this.responseRequested&&this.speakingResponses.clear(),(m||b||d)&&(this.inputLevel=c,this.outputLevel=w,this.options.change()),this.flush()}",
        "else if(o.type===\"playback\"){if((o.clearId??0)<this.clearId)return;this._rtPaused=Boolean(o.paused);if(Array.isArray(o.rendered))this._rtRendered=o.rendered;if(typeof o.activeKey===\"string\")this._rtActiveKey=o.activeKey;const a=!!o.playbackActive,d=this.playbackActive!==a;this.playbackActive=a;const c=this.muted?0:o.inputLevel??0,w=o.outputLevel??0,m=Math.abs(c-this.inputLevel)>.002||Math.abs(w-this.outputLevel)>.002,E=o.queued>0||this.sentSamples>o.received,b=this.speaking!==E;this.speaking=E,!this.speaking&&!this.activeResponse&&!this.responseRequested&&this.speakingResponses.clear();const capChg=this._syncRealtimeCaptions(o);if(m||b||d||capChg){this.inputLevel=c,this.outputLevel=w,this.options.change()}this.flush()}",
        "C2 audioEvent playback updates _rtRendered/_rtPaused and syncs captions",
    )

    content = _replace_once(
        content,
        "else if(a===\"input_audio_buffer.speech_started\"){if(this.muted)return;if(this.captionRole===\"Assistant\"){this.captionRole=\"\",this.captionText=\"\",this.options.change()}this.receivingSpeech=o.item_id,this.userSpeaking=!this.muted,this.audio?.port.postMessage({type:\"pause\",paused:!0})}",
        "else if(a===\"input_audio_buffer.speech_started\"){if(this.muted)return;this._rtPaused=!0;this.receivingSpeech=o.item_id,this.userSpeaking=!this.muted,this.audio?.port.postMessage({type:\"pause\",paused:!0})}",
        "C2 speech_started freezes paused playback caption cleanly",
    )

    content = _replace_once(
        content,
        "this.receivingSpeech||this.audio?.port.postMessage({type:\"pause\",paused:!1});",
        "if(!this.receivingSpeech){this._rtPaused=!1;this.audio?.port.postMessage({type:\"pause\",paused:!1});this._syncRealtimeCaptions()}",
        "C2 clears _rtPaused when unpausing after transcription failure",
    )

    content = _replace_once(
        content,
        "this.responses.get(o.response_id)?.audio.set(`${o.item_id}:${o.content_index}`,{item_id:o.item_id,content_index:o.content_index}),this.sentSamples+=w.length,this.speakingResponses.add(o.response_id),this.speaking=!0,this.audio?.port.postMessage({type:\"audio\",samples:w,response_id:o.response_id,item_id:o.item_id,content_index:o.content_index},[w.buffer])",
        "const _ciA=o.content_index??0,_ckA=`${o.response_id}:${o.item_id}:${_ciA}`;this.context&&this.context.state!==\"running\"&&this.context.state!==\"closed\"&&this.context.resume?.().catch(()=>{});this._rtItemOrder.includes(_ckA)||this._rtItemOrder.push(_ckA);this._ensureRtCap()?.noteAudioDelta(_ckA,w.length,{responseId:o.response_id,itemId:o.item_id,contentIndex:_ciA,sampleRate:24e3});this.responses.get(o.response_id)?.audio.set(`${o.item_id}:${_ciA}`,{item_id:o.item_id,content_index:_ciA}),this.sentSamples+=w.length,this.speakingResponses.add(o.response_id),this.speaking=!0,this.audio?.port.postMessage({type:\"audio\",samples:w,response_id:o.response_id,item_id:o.item_id,content_index:_ciA},[w.buffer])",
        "C2 response.output_audio.delta feeds audio timeline",
    )

    content = _replace_once(
        content,
        "else if(a===\"response.output_audio_transcript.delta\"){const d=this.responses.get(o.response_id);const nt=(d?.speech.get(o.item_id)??\"\")+o.delta;d&&d.speech.set(o.item_id,nt);if(nt.trim()){this.captionRole=\"Assistant\";this.captionText=nt;this.options.change()}}else if(a===\"response.output_audio_transcript.done\"){this.responses.get(o.response_id)?.speech.set(o.item_id,o.transcript);if(String(o.transcript||\"\").trim()){this.captionRole=\"Assistant\";this.captionText=o.transcript;this.options.change()}}",
        "else if(a===\"response.output_audio_transcript.delta\"){if(this.interrupted.has(o.response_id))return;const d=this.responses.get(o.response_id);const nt=(d?.speech.get(o.item_id)??\"\")+o.delta;d&&d.speech.set(o.item_id,nt);const _ciT=o.content_index??0,_ckT=`${o.response_id}:${o.item_id}:${_ciT}`;this._rtItemOrder.includes(_ckT)||this._rtItemOrder.push(_ckT);this._ensureRtCap()?.noteTextDelta(_ckT,o.delta,{responseId:o.response_id,itemId:o.item_id,contentIndex:_ciT,sampleRate:24e3});this._syncRealtimeCaptions()}else if(a===\"response.output_audio_transcript.done\"){if(this.interrupted.has(o.response_id))return;this.responses.get(o.response_id)?.speech.set(o.item_id,o.transcript);const _ciD=o.content_index??0,_ckD=`${o.response_id}:${o.item_id}:${_ciD}`;this._rtItemOrder.includes(_ckD)||this._rtItemOrder.push(_ckD);this._ensureRtCap()?.noteTextDelta(_ckD,\"\",{responseId:o.response_id,itemId:o.item_id,contentIndex:_ciD,fullText:o.transcript,sampleRate:24e3});this._syncRealtimeCaptions()}",
        "C2 transcript.delta/.done synchronize via audio timeline and reject interrupted deltas",
    )

    content = _replace_once(
        content,
        "else if(a===\"response.done\"){this.activeResponse===o.response.id&&(this.activeResponse=\"\"),this.responseRequested=!1,this.audio?.port.postMessage({type:\"done\",response_id:o.response.id});const d=this.responses.get(o.response.id);d&&(d.done=!0,",
        "else if(a===\"response.done\"){this.activeResponse===o.response.id&&(this.activeResponse=\"\"),this.responseRequested=!1,this.audio?.port.postMessage({type:\"done\",response_id:o.response.id});this._rtCapSync?.markResponseDone(o.response.id);if([\"cancelled\",\"failed\"].includes(o.response.status)){this._rtCapSync?.interruptResponse(o.response.id);this._rtItemOrder=this._rtItemOrder.filter(k=>!k.startsWith(`${o.response.id}:`));if(this.captionRole===\"Assistant\"&&!this.speaking){this.captionRole=\"\";this.captionText=\"\"}}this._syncRealtimeCaptions();const d=this.responses.get(o.response.id);d&&(d.done=!0,",
        "C2 response.done marks audio timeline complete and cleans cancelled captions",
    )

    content = _replace_once(
        content,
        "this.speakingResponses.clear(),this.speaking=!1,this.playbackActive=!1,this.outputLevel=0;const a=++this.clearId;this.clears.set(a,o),this.audio?.port.postMessage({type:\"clear\",id:a}),this.commands=this.commands.filter(d=>d.type!==\"bridge.status\"&&d.type!==\"bridge.animation.respond\"),this.options.change()}",
        "for(const rid of o)this._rtCapSync?.interruptResponse(rid);this.activeResponse&&this._rtCapSync?.interruptResponse(this.activeResponse);for(const k of this._rtItemOrder)this._rtCapSync?.interruptResponse(k.split(\":\")[0]);this._rtRendered=[];this._rtActiveKey=\"\";this._rtPaused=!1;this._rtItemOrder=[];if(this.captionRole===\"Assistant\"){this.captionRole=\"\";this.captionText=\"\"}this.speakingResponses.clear(),this.speaking=!1,this.playbackActive=!1,this.outputLevel=0;const a=++this.clearId;this.clears.set(a,o),this.audio?.port.postMessage({type:\"clear\",id:a}),this.commands=this.commands.filter(d=>d.type!==\"bridge.status\"&&d.type!==\"bridge.animation.respond\"),this.options.change()}",
        "C2 stopSpeaking clears assistant caption and interrupts active audio caption timeline",
    )

    content = _replace_once(
        content,
        "this.muted&&(this.inputLevel=0,this.userSpeaking=!1,this.receivingSpeech=\"\",this.audio?.port.postMessage({type:\"pause\",paused:!1})),",
        "this.muted&&(this.inputLevel=0,this.userSpeaking=!1,this.receivingSpeech=\"\",this._rtPaused=!1,this.audio?.port.postMessage({type:\"pause\",paused:!1}),this._syncRealtimeCaptions()),",
        "C2 mute clears _rtPaused and re-syncs caption state",
    )

    content = _replace_once(
        content,
        "try{this.context=new AudioContext({sampleRate:24e3})}catch{this.context=new AudioContext}if(!this.context?.audioWorklet)throw new Error(\"This browser cannot use AudioWorklet audio. Use Standard call mode.\");await this.context.resume();",
        "const _RtAC=window.AudioContext||window.webkitAudioContext;"
        "if(this._prewarmedContext&&this._prewarmedContext.state!==\"closed\"){this.context=this._prewarmedContext;this._prewarmedContext=null}"
        "else{try{this.context=new _RtAC({sampleRate:24e3})}catch{this.context=new _RtAC}}"
        "if(!this.context?.audioWorklet)throw new Error(\"This browser cannot use AudioWorklet audio. Use Standard call mode.\");"
        "await Promise.race([Promise.resolve(this.context.resume?.()).catch(()=>{}),new Promise(rs=>setTimeout(rs,250))]);"
        "window.__owuiAttachRealtimeAudio?.(this);",
        "C2 connect reuses prewarmed mobile AudioContext without hanging and attaches resume lifecycle",
    )

    content = _replace_once(
        content,
        "this.audio=new AudioWorkletNode(this.context,\"realtime-audio\",{outputChannelCount:[1]}),this.source=this.context.createMediaStreamSource(c),this.source.connect(this.audio),this.audio.connect(this.context.destination),",
        "this.context.state!==\"running\"&&this.context.resume?.().catch(()=>{});"
        "this.audio=new AudioWorkletNode(this.context,\"realtime-audio\",{outputChannelCount:[1]}),this.source=this.context.createMediaStreamSource(c),this.source.connect(this.audio),this.audio.connect(this.context.destination),"
        "this.context.state!==\"running\"&&this.context.resume?.().catch(()=>{});",
        "C2 connect resumes AudioContext after getUserMedia and worklet destination connect on mobile",
    )

    content = _replace_once(
        content,
        "this.clears.clear(),this.clearId=0}",
        "this.clears.clear();try{this._rtGestureOff?.()}catch{}this._rtGestureOff=null;try{this._prewarmedContext&&this._prewarmedContext.state!==\"closed\"&&this._prewarmedContext.close().catch(()=>{})}catch{}this._prewarmedContext=null;this.audioSuspended=!1;this.clearId=0,this._rtCapSync=null,this._rtPaused=!1,this._rtRendered=[],this._rtActiveKey=\"\",this._rtItemOrder=[],this.captionRole=\"\",this.captionText=\"\"}",
        "C2 _cleanupResources clears caption state and mobile gesture listener",
    )

    content = _replace_once(
        content,
        "const _startRtVoice=async()=>{const br=E();if(!br||br.connected||br.connecting||br.reconnecting||br.llmBusy||br.llmChecking)return;",
        "const _startRtVoice=async()=>{const br=E();if(!br||br.connected||br.connecting||br.reconnecting||br.llmBusy||br.llmChecking)return;window.__owuiPrimeRealtimeAudio?.(br);",
        "a3 _startRtVoice synchronously primes AudioContext on Start tap for mobile",
    )

    content = _replace_once(
        content,
        "const _stopRtVoice=()=>{++_rtLlmEp;window.__owuiRealtimeActiveFlag=!1;const br=E();r(_rtLlmBusy,!1);if(br){br.llmBusy=!1;br.llmChecking=!1;br.end()}",
        "const _stopRtVoice=()=>{++_rtLlmEp;window.__owuiRealtimeActiveFlag=!1;const br=E();r(_rtLlmBusy,!1);if(br){try{br._prewarmedContext&&br._prewarmedContext.state!==\"closed\"&&br._prewarmedContext.close().catch(()=>{})}catch{}br._prewarmedContext=null;br.llmBusy=!1;br.llmChecking=!1;br.end()}",
        "a3 _stopRtVoice closes unused _prewarmedContext cleanly",
    )

    # 5. Chat zr Native Audio Out incremental streaming hook
    content = _replace_once(
        content,
        "if(At&&!ea&&(H.content=At,!Ge&&navigator.vibrate&&(c()?.hapticFeedback??!1)&&navigator.vibrate(5),Ge||Sn(H)),va&&(H.selectedModelId=va,H.strategy=fa??null),Ds&&(H.usage=Ds,$m(H)),Na(we,e(we).messages[H.id]=H),r(we,e(we)),dt){",
        "if(At&&!ea&&(H.content=At,!Ge&&navigator.vibrate&&(c()?.hapticFeedback??!1)&&navigator.vibrate(5),Ge||Sn(H)),va&&(H.selectedModelId=va,H.strategy=fa??null),Ds&&(H.usage=Ds,$m(H)),Na(we,e(we).messages[H.id]=H),r(we,e(we)),"
        "window.__owuiEmitNativeAudioSync?.(H,_,{inCall:L(),rtConnected:Boolean(e(_t)?.connected),done:Boolean(dt),shared:Boolean(Ge),text:qo(H?.output)||Fd(H?.content??\"\"),dispatch:ev=>Fa.dispatchEvent(ev)}),"
        "dt){",
        "zr dispatches incremental chat:audio_chunk and chat:text_sync during Native Audio Out",
    )

    # 6. G4 Standard Voice: native stream player, audio-first waiting/boundary tracking, clean completion clearing
    content = _replace_once(
        content,
        "_syncAcSusp=()=>{const s0=Boolean(_e&&_e.state===\"suspended\");if(e(_acSusp)!==s0)r(_acSusp,s0);return s0},",
        "_syncAcSusp=()=>{const _pb=window.__owuiGetStdPlaybackCtx?.();const s0=Boolean((_e&&_e.state!==\"running\"&&_e.state!==\"closed\")||(_pb&&_pb.state!==\"running\"&&_pb.state!==\"closed\"));if(e(_acSusp)!==s0)r(_acSusp,s0);return s0},",
        "G4 _syncAcSusp detects suspended and mobile interrupted AudioContext states",
    )

    content = _replace_once(
        content,
        "_onStdGesture=()=>{try{if(!e(_voiceRunning))return;_e&&_e.state===\"suspended\"&&_e.resume().then(()=>_syncAcSusp()).catch(()=>{});ae&&ae.state===\"suspended\"&&ae.resume().catch(()=>{})}catch{}},",
        "_onStdGesture=()=>{try{if(!e(_voiceRunning))return;window.__owuiResumeStdMobileMedia?.(typeof V!==\"undefined\"?e(V):null,_e,typeof ae!==\"undefined\"?ae:null);_e&&_e.state!==\"running\"&&_e.state!==\"closed\"&&_e.resume().then(()=>_syncAcSusp()).catch(()=>{});ae&&ae.state!==\"running\"&&ae.state!==\"closed\"&&ae.resume().catch(()=>{});_syncAcSusp()}catch{}},",
        "G4 _onStdGesture resumes mobile capture, playback, visualizer AudioContexts and <audio>",
    )

    content = _replace_once(
        content,
        "_bindStdGesture=on=>{try{if(typeof document===\"undefined\")return;document.removeEventListener(\"pointerdown\",_onStdGesture,!0);document.removeEventListener(\"keydown\",_onStdGesture,!0);if(on){document.addEventListener(\"pointerdown\",_onStdGesture,!0);document.addEventListener(\"keydown\",_onStdGesture,!0)}}catch{}},",
        "_bindStdGesture=on=>{try{if(typeof document===\"undefined\")return;document.removeEventListener(\"pointerdown\",_onStdGesture,!0);document.removeEventListener(\"touchend\",_onStdGesture,!0);document.removeEventListener(\"keydown\",_onStdGesture,!0);if(on){document.addEventListener(\"pointerdown\",_onStdGesture,!0);document.addEventListener(\"touchend\",_onStdGesture,!0);document.addEventListener(\"keydown\",_onStdGesture,!0)}}catch{}},",
        "G4 _bindStdGesture listens for mobile touchend in addition to pointerdown/keydown",
    )

    content = _replace_once(
        content,
        "_unlockStdAudioCtx();_bindStdGesture(!0);",
        "_unlockStdAudioCtx();_bindStdGesture(!0);window.__owuiPrimeStdPlayback?.(e(V));",
        "G4 _toggleStdVoice synchronously primes dedicated playback AudioContext and <audio> on tap",
    )

    content = _replace_once(
        content,
        "e(_voiceRunning)?(e(_acSusp)?\"Mic paused — click or tap to resume\":(E(),t(()=>E().t(\"Listening...\")))):",
        "(me()?.connected&&me()?.audioSuspended)?\"Audio paused — click or tap to resume\":e(_voiceRunning)?(e(_acSusp)?\"Mic paused — click or tap to resume\":(E(),t(()=>E().t(\"Listening...\")))):",
        "G4 status banner surfaces mobile Realtime audioSuspended tap-to-resume prompt",
    )

    content = _replace_once(
        content,
        "const _hasActiveTtsFor=mid=>Boolean(mid&&(_ttsPlayingMsg===mid||(_playCtrl&&!_playCtrl.settled&&(!_playCtrl.msgId||_playCtrl.msgId===mid))||(pe[mid]&&pe[mid].some(r0=>!r0.cancelled&&r0.status!==\"failed\"&&r0.status!==\"cancelled\"))||_ttsPendingSynth.some(j0=>j0.msgId===mid&&!j0.rec.cancelled)||[..._ttsInFlight].some(k0=>k0.startsWith(`${mid}:`))))",
        "let _natPlayCtrl=null;const _natStreamedIds=new Set();"
        "const _hasActiveTtsFor=mid=>Boolean(mid&&(_ttsPlayingMsg===mid||(_natPlayCtrl&&!_natPlayCtrl.isSettled()&&_natPlayCtrl.msgId===mid)||(_playCtrl&&!_playCtrl.settled&&(!_playCtrl.msgId||_playCtrl.msgId===mid))||(pe[mid]&&pe[mid].some(r0=>!r0.cancelled&&r0.status!==\"failed\"&&r0.status!==\"cancelled\"))||_ttsPendingSynth.some(j0=>j0.msgId===mid&&!j0.rec.cancelled)||[..._ttsInFlight].some(k0=>k0.startsWith(`${mid}:`))))",
        "G4 _hasActiveTtsFor includes _natPlayCtrl",
    )

    content = _replace_once(
        content,
        "de=(vt,sig=Me.signal)=>{if(!d())return Promise.resolve({status:\"aborted\"});return new Promise(Qe=>{let pt=null,settled=!1;const Dt=(st0={status:\"ended\"})=>{if(settled)return;settled=!0,clearInterval(Qt),sig?.removeEventListener(\"abort\",onA),Ye===pt&&(Le(),Ye=null),Qe(st0)},onA=()=>{try{speechSynthesis.cancel()}catch{}Dt({status:\"aborted\"})},Qt=setInterval(()=>{const ga=speechSynthesis.getVoices();if(!ga.length)return;clearInterval(Qt);if(sig?.aborted){onA();return}pt=new SpeechSynthesisUtterance(vt),Ye=pt,pt.rate=c().audio?.tts?.playbackRate??1;const Zt=ga.find(Mt=>Mt.voiceURI===Te());Zt&&(pt.voice=Zt),pt.onstart=pt.onresume=()=>{Ye===pt&&!sig?.aborted&&r(oe,!0)},pt.onpause=()=>{Ye===pt&&Le()},pt.onend=()=>Dt({status:\"ended\"}),pt.onerror=()=>Dt({status:\"error\"}),speechSynthesis.speak(pt)},100);sig?.addEventListener(\"abort\",onA,{once:!0}),sig?.aborted&&onA()})}",
        "de=(vt,sig=Me.signal,tracker=null)=>{if(!d())return Promise.resolve({status:\"aborted\"});return new Promise(Qe=>{let pt=null,settled=!1;const Dt=(st0={status:\"ended\"})=>{if(settled)return;settled=!0,clearInterval(Qt),sig?.removeEventListener(\"abort\",onA);tracker?.onEnd?.(st0?.status||\"ended\");Ye===pt&&(Le(),Ye=null),Qe(st0)},onA=()=>{try{speechSynthesis.cancel()}catch{}Dt({status:\"aborted\"})},Qt=setInterval(()=>{const ga=speechSynthesis.getVoices();if(!ga.length)return;clearInterval(Qt);if(sig?.aborted){onA();return}pt=new SpeechSynthesisUtterance(vt),Ye=pt,pt.rate=c().audio?.tts?.playbackRate??1;const Zt=ga.find(Mt=>Mt.voiceURI===Te());Zt&&(pt.voice=Zt);let _ssWasP=!1;pt.onstart=()=>{Ye===pt&&!sig?.aborted&&(r(oe,!0),tracker?.onStart?.())},pt.onresume=()=>{Ye===pt&&!sig?.aborted&&(r(oe,!0),_ssWasP&&(tracker?.onResume?.(),_ssWasP=!1))},pt.onpause=()=>{Ye===pt&&(Le(),_ssWasP=!0,tracker?.onPause?.())},pt.onboundary=ev=>{Ye===pt&&!sig?.aborted&&typeof ev?.charIndex===\"number\"&&tracker?.onBoundary?.(ev.charIndex,ev)},pt.onend=()=>Dt({status:\"ended\"}),pt.onerror=()=>Dt({status:\"error\"}),speechSynthesis.speak(pt)},100);sig?.addEventListener(\"abort\",onA,{once:!0}),sig?.aborted&&onA()})}",
        "G4 de() wires onstart/onpause/onresume/onboundary to caption tracker",
    )

    content = _replace_once(
        content,
        "cleanup=()=>{clearTimeout(ctrl.pauseTimer),ctrl.pauseTimer=null,Qe.onplaying=null,Qe.onwaiting=null,Qe.onended=null,Qe.onerror=null,Qe.onpause=null,sig?.removeEventListener(\"abort\",onAbort),_playCtrl===ctrl&&(_playCtrl=null),typeof vt===\"object\"&&_revokeRecUrl(vt)}",
        "cleanup=()=>{clearTimeout(ctrl.pauseTimer),ctrl.pauseTimer=null,Qe.__owuiWaiting=!1,Qe.onplaying=null,Qe.onwaiting=null,Qe.onended=null,Qe.onerror=null,Qe.onpause=null,sig?.removeEventListener(\"abort\",onAbort),_playCtrl===ctrl&&(_playCtrl=null),typeof vt===\"object\"&&_revokeRecUrl(vt)}",
        "G4 Ae() clears __owuiWaiting on cleanup",
    )

    content = _replace_once(
        content,
        "Qe.onplaying=()=>{if(!ctrl.settled){ctrl.resumeTried=!1,clearTimeout(ctrl.pauseTimer),ctrl.pauseTimer=null,le(Qe)}},Qe.onwaiting=Le,",
        "Qe.onplaying=()=>{if(!ctrl.settled){ctrl.resumeTried=!1,Qe.__owuiWaiting=!1,clearTimeout(ctrl.pauseTimer),ctrl.pauseTimer=null,le(Qe)}},Qe.onwaiting=()=>{Qe.__owuiWaiting=!0;Le()},",
        "G4 Ae() marks __owuiWaiting during audio buffering",
    )

    content = _replace_once(
        content,
        "$e=async(vt=!0)=>{if(me())return me().stopSpeaking();if(vt&&!_auCur()&&Fe)_ttsUserAbortedMsg=Fe;_ttsPlayingMsg=\"\";_ttsLoopActive=\"\";_ttsLoopSig=null;r(fe,!1),r(_hasSpoken,!1),Le(),$();",
        "$e=async(vt=!0)=>{if(me())return me().stopSpeaking();if(vt&&!_auCur()&&Fe)_ttsUserAbortedMsg=Fe;if(_natPlayCtrl){const np=_natPlayCtrl;_natPlayCtrl=null;try{np.stop(vt?\"interrupted\":\"aborted\")}catch{}}e(_capRole)===\"Assistant\"&&_setCap(\"\",\"\");_ttsPlayingMsg=\"\";_ttsLoopActive=\"\";_ttsLoopSig=null;r(fe,!1),r(_hasSpoken,!1),Le(),$();",
        "G4 $e() aborts active native stream player and clears assistant caption",
    )

    content = _replace_once(
        content,
        "const _capDrv=window.__owuiDriveAudioCaptions?.(rec.text,{getAudioEl:()=>rec.synthFallback?null:e(V),rate:c().audio?.tts?.playbackRate??1},sg=>_setCap(\"Assistant\",sg),xt);try{if(rec.synthFallback){playRes=await de(rec.text,xt)}else{playRes=await Ae(rec,xt)}}finally{_capDrv?.();if(_ttsPlayingMsg===vt)_ttsPlayingMsg=\"\"}if(playRes.status===\"ended\"){const mm=_ttsMsgMeta[vt];mm&&(mm.completed+=1)}else if(playRes.status===\"aborted\"||playRes.status===\"replaced\"){break}await new Promise(rs=>setTimeout(rs,80))}else if((st[vt]||_auCur())&&(!q0||q0.length===0)){if(!_hasActiveTtsFor(vt)){r(fe,!1);break}",
        "let _ssTrk=null;const _capDrv=window.__owuiDriveAudioCaptions?.(rec.text,{getAudioEl:()=>rec.synthFallback?null:e(V),expectAudioEl:!rec.synthFallback,speechSynthesis:Boolean(rec.synthFallback),expectedKey:rec.key,bindTracker:t0=>{_ssTrk=t0},rate:c().audio?.tts?.playbackRate??1},sg=>_setCap(\"Assistant\",sg),xt);try{if(rec.synthFallback){playRes=await de(rec.text,xt,_ssTrk)}else{playRes=await Ae(rec,xt)}}finally{_capDrv?.();if(_ttsPlayingMsg===vt)_ttsPlayingMsg=\"\"}if(playRes.status===\"ended\"){const mm=_ttsMsgMeta[vt];mm&&(mm.completed+=1);const _qLeft=pe[vt];if((!_qLeft||!_qLeft.length)&&!_hasActiveTtsFor(vt)&&st[vt]){e(_capRole)===\"Assistant\"&&_setCap(\"\",\"\")}}else{e(_capRole)===\"Assistant\"&&_setCap(\"\",\"\");if(playRes.status===\"aborted\"||playRes.status===\"replaced\")break}await new Promise(rs=>setTimeout(rs,80))}else if((st[vt]||_auCur())&&(!q0||q0.length===0)){if(!_hasActiveTtsFor(vt)){r(fe,!1);e(_capRole)===\"Assistant\"&&_setCap(\"\",\"\");break}",
        "G4 Xe() syncs caption driver with expectedKey/speechTracker and clears finished/failed captions",
    )

    content = _replace_once(
        content,
        "r(fe,!0),r(_hasSpoken,!0),_syncDbg();const _auCapDrv=window.__owuiDriveAudioCaptions?.(txt,{getAudioEl:()=>(c().audio?.tts?.engine!==\"browser-kokoro\"&&!w()?.audio?.tts?.engine)?null:e(V),rate:c().audio?.tts?.playbackRate??1},sg=>_setCap(\"Assistant\",sg),sig);try{if(c().audio?.tts?.engine!==\"browser-kokoro\"&&!w()?.audio?.tts?.engine){await de(txt,sig)}else{const ok=await _ttsSynthesizeWithRetry(rec,sig);if(ok&&!sig.aborted&&epoch===_auVoiceEpoch){await Ae(rec,sig)}}}catch{}finally{_auCapDrv?.();rec.cancelled=!0;",
        "r(fe,!0),r(_hasSpoken,!0),_syncDbg();let _auCapDrv=null;try{if(c().audio?.tts?.engine!==\"browser-kokoro\"&&!w()?.audio?.tts?.engine){let _auTrk=null;_auCapDrv=window.__owuiDriveAudioCaptions?.(txt,{getAudioEl:()=>null,speechSynthesis:!0,bindTracker:t0=>{_auTrk=t0},rate:c().audio?.tts?.playbackRate??1},sg=>_setCap(\"Assistant\",sg),sig);await de(txt,sig,_auTrk)}else{const ok=await _ttsSynthesizeWithRetry(rec,sig);if(ok&&!sig.aborted&&epoch===_auVoiceEpoch){_auCapDrv=window.__owuiDriveAudioCaptions?.(txt,{getAudioEl:()=>e(V),expectAudioEl:!0,expectedKey:rec.key,rate:c().audio?.tts?.playbackRate??1},sg=>_setCap(\"Assistant\",sg),sig);await Ae(rec,sig)}}}catch{}finally{_auCapDrv?.();if(epoch===_auVoiceEpoch)e(_capRole)===\"Assistant\"&&_setCap(\"\",\"\");rec.cancelled=!0;",
        "G4 _speakAskPromptText delays caption start until audio begins and clears on finish",
    )

    content = _replace_once(
        content,
        "_maybeTriggerAskUserAfterPlayback=()=>{const cur=_auCur();if(!cur||cur.id===_auLastPromptId||_playCtrl||(pe[Fe]&&pe[Fe].length>0))return;",
        "_maybeTriggerAskUserAfterPlayback=()=>{const cur=_auCur();if(!cur||cur.id===_auLastPromptId||_playCtrl||(_natPlayCtrl&&!_natPlayCtrl.isSettled())||(pe[Fe]&&pe[Fe].length>0))return;",
        "G4 _maybeTriggerAskUserAfterPlayback waits for _natPlayCtrl",
    )

    content = _replace_once(
        content,
        ",ye=async vt=>{const{id:xt}=vt.detail||{};_ttsUserAbortedMsg=\"\";_auMatchTurn(xt,ue())&&(r(_auRes,!1),_auActiveTurn&&(_auActiveTurn.finishedEarly=!0));r(_srvBusy,!0),r(_hasSpoken,!1);ie=!0,Fe!==xt&&(_cancelTtsJobs(xt),_stopActiveAudioElement(\"replaced\"),Me.abort(),Fe=xt,ke=!1,Me=new AbortController,_ttsEpoch+=1,st[xt]=!1,_ttsMsgMeta[xt]={epoch:_ttsEpoch,nextIdx:0,completed:0,failedIndices:[]},_ttsDiagnostics[xt]=[],pe[xt]=_ttsQueues[xt]=[],r(fe,!0),Xe(xt,Me.signal))},",
        ",_ensureNatPlayer=xt=>{"
        "if(_natPlayCtrl&&_natPlayCtrl.msgId===xt&&!_natPlayCtrl.isSettled())return _natPlayCtrl;"
        "if(_natPlayCtrl){try{_natPlayCtrl.stop(\"replaced\")}catch{}_natPlayCtrl=null}"
        "const np=window.__owuiCreateNativeStreamPlayer?.({"
        "msgId:xt,"
        "getAudioCtx:()=>window.__owuiGetStdPlaybackCtx?.()||_unlockStdAudioCtx(),"
        "getPlaybackRate:()=>c()?.audio?.tts?.playbackRate??1,"
        "onPlaying:()=>{if(Fe===xt){r(_srvBusy,!1);r(fe,!0);r(_hasSpoken,!0);_ttsPlayingMsg=xt;try{r(oe,!0)}catch{}}},"
        "onLevel:(rms,act)=>{if(Fe===xt){try{r(oe,Boolean(act));r(X,act?rms:0)}catch{}}},"
        "onCaption:sg=>{if(Fe===xt){if(sg)_setCap(\"Assistant\",sg);else if(e(_capRole)===\"Assistant\")_setCap(\"\",\"\")}},"
        "onFallbackAudio:(uri,fullText,blobCreated,isFinal)=>{if(Fe===xt&&_ttsUserAbortedMsg!==xt&&e(_voiceRunning)){const mm=_ttsMsgMeta[xt]||(_ttsMsgMeta[xt]={epoch:++_ttsEpoch,nextIdx:0,completed:0,failedIndices:[]});const q0=pe[xt]??(pe[xt]=_ttsQueues[xt]=[]);const idx=mm.nextIdx++;q0.push({key:`${xt}:${idx}`,msgId:xt,epoch:mm.epoch,idx,text:String(fullText??\"\"),status:\"ready\",attempts:1,audioUrl:uri,blobCreated:Boolean(blobCreated),emoji:null,abortCtrl:null,cancelled:!1});if(isFinal)st[xt]=!0;r(fe,!0),r(_hasSpoken,!0);if(_ttsLoopActive!==xt)Xe(xt,Me.signal)}},"
        "onEnded:()=>{if(_natPlayCtrl===np)_natPlayCtrl=null;if(_ttsPlayingMsg===xt)_ttsPlayingMsg=\"\";try{Le()}catch{};if(Fe===xt){e(_capRole)===\"Assistant\"&&_setCap(\"\",\"\");if(!_hasActiveTtsFor(xt)&&_ttsLoopActive!==xt&&!_auCur()){r(fe,!1)}_syncDbg();_maybeTriggerAskUserAfterPlayback()}}"
        "})||null;"
        "_natPlayCtrl=np;return np},"
        "_onNatTextSync=vt=>{const{id:xt,deltaText,text:fullT}=vt?.detail||{};if(!xt||xt!==Fe||_ttsUserAbortedMsg===xt||!e(_voiceRunning))return;const np=_natPlayCtrl&&_natPlayCtrl.msgId===xt?_natPlayCtrl:_ensureNatPlayer(xt);np?.pushText(deltaText,fullT)},"
        "_onNatAudioChunk=vt=>{const{id:xt,data:d0,format:fmt0,sampleRate:sr0,deltaText,text:fullT}=vt?.detail||{};if(!xt||xt!==Fe||_ttsUserAbortedMsg===xt||!e(_voiceRunning)||!d0)return;_natStreamedIds.add(xt);_auMatchTurn(xt,ue())&&(r(_auRes,!1),_auActiveTurn&&(_auActiveTurn.finishedEarly=!0));r(_auRes,!1),r(_srvBusy,!1),r(_hasSpoken,!0),r(fe,!0);const np=_ensureNatPlayer(xt);np?.pushAudio(d0,fmt0,sr0,deltaText,fullT)},"
        "ye=async vt=>{const{id:xt}=vt.detail||{};_ttsUserAbortedMsg=\"\";_auMatchTurn(xt,ue())&&(r(_auRes,!1),_auActiveTurn&&(_auActiveTurn.finishedEarly=!0));r(_srvBusy,!0),r(_hasSpoken,!1);ie=!0,Fe!==xt&&(_natPlayCtrl&&(_natPlayCtrl.stop(\"replaced\"),_natPlayCtrl=null),e(_capRole)===\"Assistant\"&&_setCap(\"\",\"\"),_natStreamedIds.delete(xt),_cancelTtsJobs(xt),_stopActiveAudioElement(\"replaced\"),Me.abort(),Fe=xt,ke=!1,Me=new AbortController,_ttsEpoch+=1,st[xt]=!1,_ttsMsgMeta[xt]={epoch:_ttsEpoch,nextIdx:0,completed:0,failedIndices:[]},_ttsDiagnostics[xt]=[],pe[xt]=_ttsQueues[xt]=[],r(fe,!0),Xe(xt,Me.signal))},",
        "G4 adds native audio chunk/text sync handlers and updates ye",
    )

    content = _replace_once(
        content,
        "if(aud0&&xt&&Fe===xt&&_ttsUserAbortedMsg!==xt&&e(_voiceRunning)){const _nUri=window.__owuiBuildWavDataUri?.(aud0);",
        "if(aud0&&xt&&Fe===xt&&_ttsUserAbortedMsg!==xt&&e(_voiceRunning)){if((aud0.__owuiNativeStreamed||_natStreamedIds.has(xt))&&_natPlayCtrl&&_natPlayCtrl.msgId===xt&&(!_natPlayCtrl.isSettled()||_natPlayCtrl.getState?.().audioElMode)){_natPlayCtrl.markComplete(ctTxt);st[xt]=!0;_syncDbg();return}if(aud0.__owuiNativeStreamed||_natStreamedIds.has(xt)){_natStreamedIds.delete(xt);st[xt]=!0;if(!_hasActiveTtsFor(xt)&&_ttsLoopActive!==xt)r(fe,!1);_syncDbg();return}const _nBuilt=window.__owuiBuildWavPlaybackUrl?.(aud0),_nUri=_nBuilt?.url||window.__owuiBuildWavDataUri?.(aud0);",
        "G4 Je finalizes active native stream player / fallback audio and uses Blob WAV URL",
    )

    content = _replace_once(
        content,
        "q0.push({key:`${xt}:${idx}`,msgId:xt,epoch:mm.epoch,idx,text:String(ctTxt??\"\"),status:\"ready\",attempts:1,audioUrl:_nUri,blobCreated:!1,emoji:null,abortCtrl:null,cancelled:!1});",
        "q0.push({key:`${xt}:${idx}`,msgId:xt,epoch:mm.epoch,idx,text:String(ctTxt??\"\"),status:\"ready\",attempts:1,audioUrl:_nUri,blobCreated:Boolean(_nBuilt?.blobCreated),emoji:null,abortCtrl:null,cancelled:!1});",
        "G4 Je tracks blobCreated on WAV fallback URL for clean revocation",
    )

    content = _replace_once(
        content,
        "}else if(_isSyncEnd){ie=!1,r(ee,!1),!_hasActiveTtsFor(Fe)&&_ttsLoopActive!==Fe&&!_auCur()&&(r(fe,!1),r(_hasSpoken,!1))}_syncDbg()",
        "}else if(_isSyncEnd){ie=!1,r(ee,!1),!_hasActiveTtsFor(Fe)&&_ttsLoopActive!==Fe&&!_auCur()&&(r(fe,!1),r(_hasSpoken,!1),e(_capRole)===\"Assistant\"&&_setCap(\"\",\"\"))}_syncDbg()",
        "G4 _onTurnEnd sync_idle clears stale assistant caption when idle",
    )

    content = _replace_once(
        content,
        "j().addEventListener(\"chat:start\",ye),j().addEventListener(\"chat\",ge),j().addEventListener(\"chat:finish\",Je),j().addEventListener(\"chat:turn_end\",_onTurnEnd)",
        "j().addEventListener(\"chat:start\",ye),j().addEventListener(\"chat:text_sync\",_onNatTextSync),j().addEventListener(\"chat:audio_chunk\",_onNatAudioChunk),j().addEventListener(\"chat\",ge),j().addEventListener(\"chat:finish\",Je),j().addEventListener(\"chat:turn_end\",_onTurnEnd)",
        "G4 registers chat:text_sync and chat:audio_chunk listeners",
    )

    content = _replace_once(
        content,
        "j().removeEventListener(\"chat:start\",ye),j().removeEventListener(\"chat\",ge),j().removeEventListener(\"chat:finish\",Je),j().removeEventListener(\"chat:turn_end\",_onTurnEnd),document.removeEventListener(\"keydown\",ht),Me.abort(),await $a(),await $e(),await yt(!1),await ut()}",
        "j().removeEventListener(\"chat:start\",ye),j().removeEventListener(\"chat:text_sync\",_onNatTextSync),j().removeEventListener(\"chat:audio_chunk\",_onNatAudioChunk),j().removeEventListener(\"chat\",ge),j().removeEventListener(\"chat:finish\",Je),j().removeEventListener(\"chat:turn_end\",_onTurnEnd),document.removeEventListener(\"keydown\",ht),Me.abort(),await $a(),await $e(),await yt(!1),await ut()}",
        "G4 mount cleanup removes chat:text_sync and chat:audio_chunk listeners",
    )

    content = _replace_once(
        content,
        "j().removeEventListener(\"chat:start\",ye),j().removeEventListener(\"chat\",ge),j().removeEventListener(\"chat:finish\",Je),j().removeEventListener(\"chat:turn_end\",_onTurnEnd),document.removeEventListener(\"keydown\",ht),Me.abort(),await $a(),await $e()}),",
        "j().removeEventListener(\"chat:start\",ye),j().removeEventListener(\"chat:text_sync\",_onNatTextSync),j().removeEventListener(\"chat:audio_chunk\",_onNatAudioChunk),j().removeEventListener(\"chat\",ge),j().removeEventListener(\"chat:finish\",Je),j().removeEventListener(\"chat:turn_end\",_onTurnEnd),document.removeEventListener(\"keydown\",ht),Me.abort(),await $a(),await $e()}),",
        "G4 unmount cleanup removes chat:text_sync and chat:audio_chunk listeners",
    )

    return content


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", type=Path, default=DEFAULT_TARGET, help="Target B1EqPYAs.js file")
    parser.add_argument("--check", action="store_true", help="Verify patch can apply or is already applied without writing")
    args = parser.parse_args(argv)

    original = args.path.read_text(encoding="utf-8")
    updated = apply_stage_j_subtitle_sync_patch(original)
    if args.check:
        if PATCH_MARKER not in updated:
            raise RuntimeError("Stage J check failed")
        print(f"OK (patched={PATCH_MARKER in original}) {args.path}")
        return 0

    if updated != original:
        args.path.write_text(updated, encoding="utf-8")
    digest = hashlib.sha256(updated.encode("utf-8")).hexdigest()
    print(f"Applied Stage J patch to {args.path} (sha256={digest})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
