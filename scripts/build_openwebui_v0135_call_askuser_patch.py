#!/usr/bin/env python3
"""Deterministically patch Open WebUI v0.13.5 B1EqPYAs.js for Standard Voice ask_user support.

Preserves the existing AudioWorklet patch relative to B1EqPYAs.js.orig and applies
clean, anchor-verified edits across Chat, Tabs, CallPanel (a3), and CallOverlay (G4).
"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

PATCH_MARKER = "/*OWUI_STANDARD_VOICE_ASK_USER_V1*/"

DEFAULT_PATCHED_PATH = (
    Path(__file__).resolve().parent.parent / "patches" / "v0.13.5" / "B1EqPYAs.js"
)


def _replace_once(text: str, target: str, replacement: str, label: str) -> str:
    count = text.count(target)
    if count != 1:
        raise RuntimeError(
            f"Expected exactly 1 match for {label!r}, found {count}"
        )
    return text.replace(target, replacement, 1)


def apply_standard_voice_ask_user_patch(content: str) -> str:
    if PATCH_MARKER in content:
        return content

    # 1. V4 template: add flex min-h-0 on center orb container and an AskUserCard anchor
    #    between status (kt) and control bar (oa). Also add a scrollable wrapper template.
    content = _replace_once(
        content,
        'V4=v(\'<audio class="hidden"></audio> <div class="max-w-lg w-full h-full max-h-[100dvh] flex flex-col justify-between px-3 pb-3 md:px-6 md:pb-6"><!> <div class="flex justify-center items-center flex-1 h-full w-full max-h-full"><!></div> <div class="flex flex-col items-center gap-4 pb-4 w-full"><div class="z-10 line-clamp-1 text-sm font-normal" role="status" aria-live="polite"><button type="button"><!></button></div> <div class="flex items-center justify-center gap-4 z-10"><!> <!> <!> <button class="p-3 rounded-full bg-base-50 dark:bg-base-900" type="button">',
        PATCH_MARKER
        + '_auCardWrap=v(\'<div class="w-full max-h-[46vh] overflow-y-auto px-1 text-left z-20"><!></div>\'),'
        + 'V4=v(\'<audio class="hidden"></audio> <div class="max-w-lg w-full h-full max-h-[100dvh] flex flex-col justify-between px-3 pb-3 md:px-6 md:pb-6"><!> <div class="flex justify-center items-center flex-1 min-h-0 h-full w-full max-h-full"><!></div> <div class="flex flex-col items-center gap-4 pb-4 w-full"><div class="z-10 line-clamp-1 text-sm font-normal" role="status" aria-live="polite"><button type="button"><!></button></div> <!> <div class="flex items-center justify-center gap-4 z-10"><!> <!> <!> <button class="p-3 rounded-full bg-base-50 dark:bg-base-900" type="button">',
        "V4 template",
    )

    # 2. G4 props + askUser state + helpers
    content = _replace_once(
        content,
        'me=p(o,"bridge",8,void 0),K=u(null),',
        'me=p(o,"bridge",8,void 0),_auProp=p(o,"askUser",8,null),_auSub=u(!1),_auRes=u(!1),_auKey=u(0),K=u(null),',
        "G4 askUser prop and signals",
    )

    content = _replace_once(
        content,
        'ae,Y,Ve,Re=0;const Le=()=>{',
        'ae,Y,Ve,Re=0;let _auTmr=null,_auPrevChat=ue();const _auCur=()=>{const a0=_auProp?.();return a0?.show&&!me()?a0:null},_auClr=()=>{clearTimeout(_auTmr),_auTmr=null,r(_auSub,!1),r(_auRes,!1)},_auBlk=()=>Boolean(_auCur())||e(_auSub),_auRun=async(kind,detail)=>{const cur=_auCur();if(!cur||e(_auSub))return;const isSaved=cur.mode==="saved";r(_auSub,!0),clearTimeout(_auTmr),_auTmr=null;try{const out=kind==="confirm"?await cur.onConfirm?.(detail):await cur.onCancel?.();const ok=out===void 0?!0:typeof out==="object"&&out!==null?Boolean(out.ok):Boolean(out);if(!ok){r(_auKey,e(_auKey)+1);return}const resumed=typeof out==="object"&&out!==null&&"resumed"in out?Boolean(out.resumed):isSaved;isSaved&&resumed&&d()&&!e(xe)&&(r(_auRes,!0),_auTmr=setTimeout(()=>{_auTmr=null,r(_auRes,!1)},15e3))}catch{r(_auKey,e(_auKey)+1)}finally{r(_auSub,!1)}};const Le=()=>{',
        "G4 askUser helpers",
    )

    # 3. Pause/drop recording & VAD when askUser is pending or submitting
    content = _replace_once(
        content,
        'if(Qe&&(Qe.text,Qe.text!=="")){const pt=await U()(Qe.text,{_raw:!0})}',
        'if(Qe&&(Qe.text,Qe.text!=="")){if(_auBlk())return;const pt=await U()(Qe.text,{_raw:!0})}',
        "G4 transcribeHandler guard",
    )

    content = _replace_once(
        content,
        'if(Se=[],te=!1,vt&&lt(),Ie){if(r(ee,!0),r(P,null),B){const pt=it();De([{type:"image",url:pt}])}const Qe=new Blob(xt,{type:"audio/wav"});await zt(Qe),Ie=!1,r(ee,!1)}',
        'if(Se=[],te=!1,vt&&lt(),Ie){if(_auBlk())Ie=!1;else{if(r(ee,!0),r(P,null),B){const pt=it();De([{type:"image",url:pt}])}const Qe=new Blob(xt,{type:"audio/wav"});await zt(Qe),Ie=!1,r(ee,!1)}}',
        "G4 stopRecordingCallback guard",
    )

    content = _replace_once(
        content,
        'if(e(D)||e(fe)&&!(c()?.voiceInterruption??!1)?(Qe.maxDecibels=0,Qe.minDecibels=-1):(Qe.minDecibels=Ct,Qe.maxDecibels=-30),Qe.getByteTimeDomainData(Qt),Qe.getByteFrequencyData(Dt),r(he,Ze(Qt)),(e(D)||e(fe)&&!(c()?.voiceInterruption??!1))&&r(he,0),Dt.some(Yt=>Yt>0)&&(te&&te.state!=="recording"&&te.start(),e(z)||(r(z,!0),$e()),ga=Date.now()),e(z)&&Date.now()-ga>2e3&&(Ie=!0,te)){te.stop();return}',
        'const _ab=_auBlk();if(e(D)||_ab||e(fe)&&!(c()?.voiceInterruption??!1)?(Qe.maxDecibels=0,Qe.minDecibels=-1):(Qe.minDecibels=Ct,Qe.maxDecibels=-30),Qe.getByteTimeDomainData(Qt),Qe.getByteFrequencyData(Dt),r(he,Ze(Qt)),(e(D)||_ab||e(fe)&&!(c()?.voiceInterruption??!1))&&r(he,0),(e(D)||_ab)&&e(z)&&(r(z,!1),Ie=!1,Se=[],te&&te.state==="recording"&&te.stop()),!_ab&&!e(D)&&Dt.some(Yt=>Yt>0)&&(te&&te.state!=="recording"&&te.start(),e(z)||(r(z,!0),$e()),ga=Date.now()),e(z)&&Date.now()-ga>2e3&&(Ie=!0,te)){te.stop();return}',
        "G4 detectSound VAD suppression",
    )

    # 4. Clear _auRes on chat:start, chat:finish, unmount
    content = _replace_once(
        content,
        'ye=async vt=>{const{id:xt}=vt.detail;ie=!0,',
        'ye=async vt=>{clearTimeout(_auTmr),_auTmr=null,r(_auRes,!1);const{id:xt}=vt.detail;ie=!0,',
        "G4 chatStartHandler clear _auRes",
    )

    content = _replace_once(
        content,
        'Je=async vt=>{const{id:xt,content:Qe}=vt.detail;st[xt]=!0,ie=!1}',
        'Je=async vt=>{clearTimeout(_auTmr),_auTmr=null,r(_auRes,!1);const{id:xt,content:Qe}=vt.detail;st[xt]=!0,ie=!1}',
        "G4 chatFinishHandler clear _auRes",
    )

    content = _replace_once(
        content,
        'gn(async()=>{if(me()){document.removeEventListener("keydown",ht);return}',
        'gn(async()=>{_auClr();if(me()){document.removeEventListener("keydown",ht);return}',
        "G4 onDestroy clear askUser state",
    )

    # 5. Reactive effects for $voiceCall close, chatId switch, and new askUser prompt
    content = _replace_once(
        content,
        'J(()=>(h(me()),e(fe),e(gt),e(D)),()=>{me()||(e(fe)&&!e(gt)?r(gt,!0):!e(fe)&&e(gt)&&(r(gt,!1),e(D)&&r(D,!1)))}),Dr(),dr();',
        'J(()=>(h(me()),e(fe),e(gt),e(D)),()=>{me()||(e(fe)&&!e(gt)?r(gt,!0):!e(fe)&&e(gt)&&(r(gt,!1),e(D)&&r(D,!1)))}),J(()=>d(),()=>{d()||_auClr()}),J(()=>ue(),()=>{const a0=ue();a0!==_auPrevChat&&(_auPrevChat=a0,_auClr(),r(_auKey,0))}),J(()=>Boolean(_auCur()),()=>{_auCur()&&(clearTimeout(_auTmr),_auTmr=null,r(_auRes,!1),e(z)&&(r(z,!1),Ie=!1,Se=[],te&&te.state==="recording"&&te.stop()))}),Dr(),dr();',
        "G4 askUser lifecycle effects",
    )

    # 6. Camera mini-orb and main center orb: suppress Thinking dots when _auCur() is pending
    content = _replace_once(
        content,
        'x(jt,Ea=>{e(P)?Ea(wa):e(ee)||e(fe)?Ea(ya,1):Ea(la,-1)})',
        'x(jt,Ea=>{const th=e(ee)||e(_auSub)||e(_auRes),au=Boolean(_auCur());e(P)?Ea(wa):th&&!au||e(fe)?Ea(ya,1):Ea(la,-1)})',
        "G4 camera mini-orb spinner condition",
    )

    content = _replace_once(
        content,
        'x(Jr,ir=>{e(P)?ir(or):e(ee)||e(fe)?ir(Sa,1):ir(Cr,-1)})',
        'x(Jr,ir=>{const th=e(ee)||e(_auSub)||e(_auRes),au=Boolean(_auCur());e(P)?ir(or):th&&!au||e(fe)?ir(Sa,1):ir(Cr,-1)})',
        "G4 main orb spinner condition",
    )

    # 7. Status indicator (Vt) and inline AskUserCard slot (_auSlot)
    content = _replace_once(
        content,
        'Da=ot=>{var bt=cn();f(jt=>g(bt,jt),[()=>(E(),t(()=>E().t("Waiting for approval")))]),l(ot,bt)},wt=ot=>{var bt=cn();f(jt=>g(bt,jt),[()=>(E(),t(()=>E().t("Thinking...")))]),l(ot,bt)},Gt=ot=>{var bt=cn();f(jt=>g(bt,jt),[()=>(E(),t(()=>E().t("Muted")))]),l(ot,bt)},Ht=ot=>{var bt=cn();f(jt=>g(bt,jt),[()=>(E(),t(()=>E().t("Tap to interrupt")))]),l(ot,bt)},sa=ot=>{var bt=cn();f(jt=>g(bt,jt),[()=>(E(),t(()=>E().t("Listening...")))]),l(ot,bt)};x(Vt,ot=>{h(me()),t(()=>me()?.connecting)?ot(et):(h(me()),t(()=>me()?.approval)?ot(Da,1):e(ee)?ot(wt,2):e(D)?ot(Gt,3):e(fe)?ot(Ht,4):ot(sa,-1))})}s(Ft),s(kt);var oa=i(kt,2),Va=n(oa);',
        'Da=ot=>{var bt=cn();f(jt=>g(bt,jt),[()=>(E(),t(()=>E().t("Waiting for approval")))]),l(ot,bt)},_auSt=ot=>{var bt=cn();f(jt=>g(bt,jt),[()=>(E(),t(()=>E().t("Waiting for your input")))]),l(ot,bt)},wt=ot=>{var bt=cn();f(jt=>g(bt,jt),[()=>(E(),t(()=>E().t("Thinking...")))]),l(ot,bt)},Gt=ot=>{var bt=cn();f(jt=>g(bt,jt),[()=>(E(),t(()=>E().t("Muted")))]),l(ot,bt)},Ht=ot=>{var bt=cn();f(jt=>g(bt,jt),[()=>(E(),t(()=>E().t("Tap to interrupt")))]),l(ot,bt)},sa=ot=>{var bt=cn();f(jt=>g(bt,jt),[()=>(E(),t(()=>E().t("Listening...")))]),l(ot,bt)};x(Vt,ot=>{h(me()),t(()=>me()?.connecting)?ot(et):(h(me()),t(()=>me()?.approval)?ot(Da,1):_auCur()?ot(_auSt,5):e(ee)||e(_auSub)||e(_auRes)?ot(wt,2):e(D)?ot(Gt,3):e(fe)?ot(Ht,4):ot(sa,-1))})}s(Ft),s(kt);var _auSlot=i(kt,2);{var _auRender=ot=>{var bt=_auCardWrap(),jt=n(bt);Un(jt,()=>(h(_auCur()),e(_auKey),t(()=>`${_auCur()?.id??""}:${e(_auKey)}`)),wa=>{My(wa,{get show(){return Boolean(_auCur()?.show)},get questions(){return _auCur()?.questions??[]},get allowOther(){return _auCur()?.allowOther??!0},get timeoutMs(){return _auCur()?.timeoutMs??null},$$events:{confirm:ya=>{_auRun("confirm",ya.detail)},cancel:()=>{_auRun("cancel")}}})}),s(bt),l(ot,bt)};x(_auSlot,ot=>{_auCur()&&ot(_auRender)})}var oa=i(_auSlot,2),Va=n(oa);',
        "G4 status label and inline AskUserCard slot",
    )

    # 8. CallPanel (a3): accept askUser and forward to CallOverlay (G4)
    content = _replace_once(
        content,
        'function a3(O,o){sr(o,!1);const a=()=>rt(Jn,"$config",c),d=()=>rt(m,"$i18n",c),[c,w]=wr(),m=Ka("i18n");let E=p(o,"bridge",8),b=p(o,"callMode",12,"current"),I=p(o,"files",12),k=p(o,"submitPrompt",8),C=p(o,"stopResponse",8),F=p(o,"modelId",8),L=p(o,"chatId",8),N=p(o,"eventTarget",8),j=u(!1);',
        'function a3(O,o){sr(o,!1);const a=()=>rt(Jn,"$config",c),d=()=>rt(m,"$i18n",c),[c,w]=wr(),m=Ka("i18n");let E=p(o,"bridge",8),b=p(o,"callMode",12,"current"),I=p(o,"files",12),k=p(o,"submitPrompt",8),C=p(o,"stopResponse",8),F=p(o,"modelId",8),L=p(o,"chatId",8),N=p(o,"eventTarget",8),_auPanelProp=p(o,"askUser",8,null),j=u(!1);',
        "a3 askUser prop",
    )

    content = _replace_once(
        content,
        'ke=fe=>{G4(fe,{get submitPrompt(){return k()},get stopResponse(){return C()},get modelId(){return F()},get chatId(){return L()},get eventTarget(){return N()},get files(){return I()},set files(D){I(D)},$$events:{close(D){po.call(this,o,D)}},$$legacy:!0})}',
        'ke=fe=>{G4(fe,{get submitPrompt(){return k()},get stopResponse(){return C()},get modelId(){return F()},get chatId(){return L()},get eventTarget(){return N()},get askUser(){return _auPanelProp()},get files(){return I()},set files(D){I(D)},$$events:{close(D){po.call(this,o,D)}},$$legacy:!0})}',
        "a3 forwards askUser to G4",
    )

    # 9. Tabs: accept askUser prop and forward to CallPanel (a3)
    content = _replace_once(
        content,
        'Fe=p(o,"bridge",8,void 0),Ye=p(o,"callMode",12,"current"),',
        'Fe=p(o,"bridge",8,void 0),Ye=p(o,"callMode",12,"current"),_auTabProp=p(o,"askUser",8,null),',
        "Tabs askUser prop",
    )

    content = _replace_once(
        content,
        'Qs=es=>{{let Ar=A(()=>lt()??"");a3(es,{get bridge(){return Fe()},get submitPrompt(){return de()},get stopResponse(){return Me()},get modelId(){return ce()},get chatId(){return e(Ar)},get eventTarget(){return Te()},get callMode(){return Ye()},set callMode(Ms){Ye(Ms)},get files(){return at()},set files(Ms){at(Ms)},$$events:{close:()=>Js(e(M).id)},$$legacy:!0})}}',
        'Qs=es=>{{let Ar=A(()=>lt()??"");a3(es,{get bridge(){return Fe()},get submitPrompt(){return de()},get stopResponse(){return Me()},get modelId(){return ce()},get chatId(){return e(Ar)},get eventTarget(){return Te()},get askUser(){return _auTabProp()},get callMode(){return Ye()},set callMode(Ms){Ye(Ms)},get files(){return at()},set files(Ms){at(Ms)},$$events:{close:()=>Js(e(M).id)},$$legacy:!0})}}',
        "Tabs forwards askUser to a3",
    )

    # 10. Chat: canonical askUser id, mode, boolean/resumed resolution, optimistic completion, and pass askUser to Tabs
    content = _replace_once(
        content,
        'const ir=(_,H)=>{e(Sa).includes(_)&&(r(Sa,e(Sa).filter(Ce=>Ce!==_)),_.callback(H))},',
        'const ir=(_,H)=>{if(!e(Sa).includes(_))return!1;return r(Sa,e(Sa).filter(Ce=>Ce!==_)),_.callback(H),!0},',
        "Chat ir returns boolean",
    )

    content = _replace_once(
        content,
        'Rr=async(_,H,Ce,Ge=!1)=>{if(!a()||!_||!H)return;const Pe=await Fc(localStorage.token,a(),_,H,"answer",{answers:Ce,timed_out:Ge}).catch(async dt=>{Nt.error(`${dt}`),await es()});Gr(Pe)},Mr=async(_,H)=>{if(!a()||!_||!H)return;const Ce=await Fc(localStorage.token,a(),_,H,"reject").catch(async Ge=>{Nt.error(`${Ge}`),await es()});Gr(Ce)}',
        '_auResolve=async(_,H,Ce,Ge)=>{if(!a()||!_||!H)return{ok:!1,resumed:!1};const Pe=await(Ge?Fc(localStorage.token,a(),_,H,Ce,Ge):Fc(localStorage.token,a(),_,H,Ce)).catch(async dt=>(Nt.error(`${dt}`),await es(),null));if(!Pe)return{ok:!1,resumed:!1};const dt=e(we),mt=dt?.messages?.[_];if(mt&&Array.isArray(mt.output)){const At=mt.output.map(ea=>ea?.type==="function_call"&&ea?.name==="ask_user"&&ea?.status==="pending"&&(ea?.call_id===H||ea?.id===H)?{...ea,status:Ce==="reject"?"rejected":"completed"}:ea);r(we,{...dt,messages:{...dt.messages,[_]:{...mt,output:At}}})}return Gr(Pe),{ok:!0,resumed:Boolean((Pe?.task_ids?.length??0)>0||Pe?.task_id)}},Rr=(_,H,Ce,Ge=!1)=>_auResolve(_,H,"answer",{answers:Ce,timed_out:Ge}),Mr=(_,H)=>_auResolve(_,H,"reject")',
        "Chat Rr/Mr return status and optimistically mark pending ask_user resolved",
    )

    content = _replace_once(
        content,
        'J(()=>e($),()=>{r(T,e($)?{show:!0,questions:Array.isArray(e($).args?.questions)?e($).args.questions:[],allowOther:e($).args?.allow_other!==!1,timeoutMs:null,onConfirm:_=>{Rr(e($).message.id,e($).call.call_id||e($).call.id,_?.answers??{},!1)},onCancel:()=>{Mr(e($).message.id,e($).call.call_id||e($).call.id)}}:null)}),J(()=>e(q),()=>{r(le,(_=>({id:_?.id,show:_?.type==="request:user_input",questions:_?.data?.questions??[],allowOther:_?.data?.allow_other??!0,timeoutMs:_?.data?.timeout_ms??null,onConfirm:H=>_&&ir(_,H),onCancel:()=>_&&ir(_,{status:"cancelled",answers:{}})}))(e(q)))})',
        'J(()=>e($),()=>{const _ap=e($);r(T,_ap?{id:`${_ap.message.id}:${_ap.call.call_id||_ap.call.id}`,mode:"saved",show:!0,questions:Array.isArray(_ap.args?.questions)?_ap.args.questions:[],allowOther:_ap.args?.allow_other!==!1,timeoutMs:null,onConfirm:_=>Rr(_ap.message.id,_ap.call.call_id||_ap.call.id,_?.answers??{},!1),onCancel:()=>Mr(_ap.message.id,_ap.call.call_id||_ap.call.id)}:null)}),J(()=>e(q),()=>{r(le,(_=>({id:_?.id,mode:"socket",show:_?.type==="request:user_input",questions:_?.data?.questions??[],allowOther:_?.data?.allow_other??!0,timeoutMs:_?.data?.timeout_ms??null,onConfirm:H=>Boolean(_&&ir(_,H)),onCancel:()=>Boolean(_&&ir(_,{status:"cancelled",answers:{}}))}))(e(q)))})',
        "Chat T/le include id, mode, and return promises/booleans",
    )

    content = _replace_once(
        content,
        'get bridge(){return e(_t)},showMessage:Yo,get eventTarget(){return Fa},',
        'get bridge(){return e(_t)},get askUser(){return(e(T)?.show?e(T):null)??(e(le)?.show?e(le):null)},showMessage:Yo,get eventTarget(){return Fa},',
        "Chat passes canonical askUser to Tabs",
    )

    return content


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--path",
        type=Path,
        default=DEFAULT_PATCHED_PATH,
        help="Path to v0.13.5 B1EqPYAs.js to patch in-place.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Check cleanly without modifying the file; exit 0 if already patched or patchable.",
    )
    args = parser.parse_args()

    original = args.path.read_text(encoding="utf-8")
    updated = apply_standard_voice_ask_user_patch(original)

    if not args.check and updated != original:
        args.path.write_text(updated, encoding="utf-8")

    sha256 = hashlib.sha256(updated.encode("utf-8")).hexdigest()
    print(f"path={args.path}")
    print(f"already_patched={original == updated and PATCH_MARKER in original}")
    print(f"sha256={sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
