#!/usr/bin/env python3
"""Deterministically patch Open WebUI v0.13.5 CaoI0pp2.js for clean TTS speech sanitization.

Replaces naive per-sentence Markdown stripping in CaoI0pp2.js (`ul`, `kr`, `dl`, `pl`, `Du`)
so Markdown, LaTeX, links/URLs, tables, HTML, and unpaired delimiters are normalized BEFORE
sentence/paragraph splitting while preserving C#, currency ($10), arithmetic (5 * 3),
sentence boundaries, natural paragraph pauses, and Devanagari/multilingual scripts.
"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

PATCH_MARKER = "/*OWUI_TTS_SANITIZER_V1*/"
DEFAULT_PATH = (
    Path(__file__).resolve().parent.parent / "patches" / "v0.13.5" / "CaoI0pp2.js"
)

ORIG_SNIPPET = (
    'ul=e=>e.replace(/(```[\\s\\S]*?```)/g,"").replace(/^\\|.*\\|$/gm,"")'
    '.replace(/(?:\\*\\*|__)(.*?)(?:\\*\\*|__)/g,"$1")'
    '.replace(/(?:[*_])(.*?)(?:[*_])/g,"$1")'
    '.replace(/~~(.*?)~~/g,"$1").replace(/`([^`]+)`/g,"$1")'
    '.replace(/!?\\[([^\\]]*)\\](?:\\([^)]+\\)|\\[[^\\]]*\\])/g,"$1")'
    '.replace(/^\\[[^\\]]+\\]:\\s*.*$/gm,"").replace(/^#{1,6}\\s+/gm,"")'
    '.replace(/^\\s*[-*+]\\s+/gm,"").replace(/^\\s*(?:\\d+\\.)\\s+/gm,"")'
    '.replace(/^\\s*>[> ]*/gm,"").replace(/^\\s*:\\s+/gm,"")'
    '.replace(/\\[\\^[^\\]]*\\]/g,"").replace(/\\n{2,}/g,`\n`),'
    'kr=e=>ul(cl(e.trim()))'
)

ORIG_SPLIT_SNIPPET = (
    'bo=/```[\\s\\S]*?```/g,'
    'dl=e=>{const t=[];let n=0;e=e.replace(bo,a=>{const o=`\\0${n}\\0`;return t[n++]=a,o});'
    'let r=e.split(/(?<=[.!?])\\s+|\\n+/);'
    'return r=r.map(a=>a.replace(/\\u0000(\\d+)\\u0000/g,(o,s)=>t[s])),r.map(kr).filter(Boolean)},'
    'pl=e=>{const t=[];let n=0;e=e.replace(bo,a=>{const o=`\\0${n}\\0`;return t[n++]=a,o});'
    'let r=e.split(/\\n+/);'
    'return r=r.map(a=>a.replace(/\\u0000(\\d+)\\u0000/g,(o,s)=>t[s])),r.map(kr).filter(Boolean)},'
    'fl=e=>dl(e).reduce((t,n)=>{const r=t.length-1;if(r>=0){const a=t[r],o=a.split(/\\s+/).length,s=a.length;o<4||s<50?t[r]=a+" "+n:t.push(n)}else t.push(n);return t},[]),'
    'Du=(e,t="punctuation")=>{e=e.replace(/<details[^>]*>[\\s\\S]*?<\\/details>/gi,"");const n=[];switch(t){default:case pn.PUNCTUATION:n.push(...fl(e));break;case pn.PARAGRAPHS:n.push(...pl(e));break;case pn.NONE:n.push(kr(e));break}return n}'
)

SANITIZER_JS = (
    PATCH_MARKER
    + '_ttsTermPunc=/[.!?;:\\u0964\\u0965\\u3002\\uff1f\\uff01\\u2026]/,'
    + '_ttsLatexMap={times:" times ",cdot:" times ",div:" divided by ",pm:" plus or minus ",mp:" minus or plus ",leq:" less than or equal to ",le:" less than or equal to ",geq:" greater than or equal to ",ge:" greater than or equal to ",neq:" not equal to ",ne:" not equal to ",approx:" approximately equal to ",equiv:" equivalent to ",to:" to ",rightarrow:" to ",Rightarrow:" implies ",leftarrow:" from ",infty:" infinity ",pi:" pi ",alpha:" alpha ",beta:" beta ",gamma:" gamma ",delta:" delta ",Delta:" delta ",theta:" theta ",lambda:" lambda ",mu:" mu ",sigma:" sigma ",Sigma:" sigma ",omega:" omega ",Omega:" omega ",sum:" sum ",prod:" product ",int:" integral ",partial:" partial ",forall:" for all ",exists:" there exists ",in:" in ",notin:" not in ",subset:" subset of ",cup:" union ",cap:" intersection ",percent:" percent "},'
    + '_ttsConvertLatex=e=>{let s=String(e??"").trim();if(!s)return"";for(let i=0;i<3;i++)s=s.replace(/\\\\(?:text|textrm|textbf|textit|mathrm|mathbf|mathit|mathsf|operatorname)\\s*\\{([^{}]+)\\}/g,"$1").replace(/\\\\(?:d|t)?frac\\s*\\{([^{}]+)\\}\\s*\\{([^{}]+)\\}/g," $1 over $2 ").replace(/\\\\sqrt(?:\\[[^\\]]+\\])?\\s*\\{([^{}]+)\\}/g," square root of $1 ");return s=s.replace(/\\\\(?:left|right|big|Big|bigg|Bigg)\\b/g,"").replace(/\\\\([A-Za-z]+)/g,(_,c)=>_ttsLatexMap[c]??` ${c} `).replace(/\\^\\{([^{}]+)\\}/g,(_,p)=>p.trim()==="2"?" squared":p.trim()==="3"?" cubed":` to the power of ${p.trim()}`).replace(/\\^([23])\\b/g,(_,p)=>p==="2"?" squared":" cubed").replace(/_\\{([^{}]+)\\}/g," $1").replace(/\\\\[,;:! ]/g," ").replace(/[{}\\\\]/g," ").replace(/\\s+/g," ").trim(),s},'
    + '_ttsIsCurrencyPair=(inner,full,endPos)=>{const t=inner.trim();if(!t)return!0;const after=full.slice(endPos,endPos+16);if(/^\\s*\\d/.test(after)&&/^\\d[\\d,]*(?:\\.\\d+)?(?:\\s*(?:k|m|b|million|billion))?\\s+(?:and|or|to|vs|versus|per|for|minus|plus)\\b/i.test(t))return!0;return!t.includes("\\\\")&&!/[=^_{}\\[\\]]|[A-Za-z]\\s*[+\\-*\\/]|[+\\-*\\/]\\s*[A-Za-z]/.test(t)&&/^\\d[\\d,.\\s]*(?:\\s+[A-Za-z]+)+\\s*$/.test(t)},'
    + '_ttsSanitize=(raw,keepLines=!1)=>{if(typeof raw!=="string")return"";let s=raw.normalize("NFC");if(!s.trim())return"";s=s.replace(/\\r\\n?|\\u200b|\\ufeff/g,"\\n").replace(/\\u200b|\\ufeff/g,"").replace(/<details\\b[^>]*>[\\s\\S]*?<\\/details>/gi," ").replace(/<(?:think|thought)\\b[^>]*>[\\s\\S]*?<\\/(?:think|thought)>/gi," ").replace(/<((?:https?:\\/\\/|mailto:)[^>\\s]+)>/gi," $1 ").replace(/<\\/?(?:br|p|div|li|tr|td|th|h[1-6]|blockquote|section|article|pre|hr)\\b[^>]*>/gi,"\\n").replace(/<!--([\\s\\S]*?)-->|<(?=[A-Za-z\\/!])[^>]*>/g," ").replace(/&nbsp;/gi," ").replace(/&amp;/gi,"&").replace(/&lt;/gi,"<").replace(/&gt;/gi,">").replace(/&quot;/gi,\'"\').replace(/&#39;/gi,"\'");'
    + 's=s.replace(/\\$\\$([\\s\\S]+?)\\$\\$/g,(_,a)=>` ${_ttsConvertLatex(a)} `).replace(/\\\\\\[([\\s\\S]+?)\\\\\\]/g,(_,a)=>` ${_ttsConvertLatex(a)} `).replace(/\\\\\\(([\\s\\S]+?)\\\\\\)/g,(_,a)=>` ${_ttsConvertLatex(a)} `).replace(/(?<!\\\\)\\$(?!\\s)([^$\\n]+?)(?<!\\s)(?<!\\\\)\\$/g,(m,a,off,str)=>_ttsIsCurrencyPair(a,str,off+m.length)?m:` ${_ttsConvertLatex(a)} `);'
    + 'const stash=[];const put=v=>{const k=`\\uE000P${stash.length}\\uE001`;stash.push(v);return k};'
    + 's=s.replace(/(?<![A-Za-z0-9])[A-Ga-g]#(?![A-Za-z0-9#])/g,m=>put(m)).replace(/(?<![\\\\\\w])(?:\\b[A-Z]{1,3})?\\$[ \\t]*\\d[\\d,]*(?:\\.\\d+)?(?:\\s*(?:k|K|m|M|b|B|million|billion|thousand)\\b)?/g,m=>put(m.replace(/\\s+/g," ").trim()));'
    + 'for(let prev="";prev!==s;)prev=s,s=s.replace(/(?<=[\\w\\d)\\]])[ \\t]+\\*[ \\t]+(?=[\\w\\d(\\[])/g,()=>put(" * ")).replace(/(?<=\\d)\\*(?=\\d)/g,()=>put("*"));'
    + 's=s.replace(/^[ \\t]*\\[[^\\]]+\\]:[ \\t]*\\S+.*$/gm,"");'
    + 'for(let i=0;i<2;i++)s=s.replace(/!\\[([^\\]]*)\\]\\([^)\\n]+\\)|!\\[([^\\]]*)\\]\\[[^\\]]*\\]/g,(_,a,b)=>(a||b||"").trim()).replace(/\\[([^\\]]+)\\]\\((?:[^()\\n]|\\([^)\\n]*\\))+\\)|\\[([^\\]]+)\\]\\[[^\\]]*\\]/g,(_,a,b)=>(a||b||"").trim());'
    + 's=s.replace(/\\bhttps?:\\/\\/(?:www\\.)?([A-Za-z0-9.-]+(?::\\d+)?)[^\\s)>\\]]*/gi,"$1").replace(/\\bwww\\.([A-Za-z0-9.-]+\\.[A-Za-z]{2,})[^\\s)>\\]]*/gi,"$1");'
    + 's=s.replace(/^[ \\t]*(?:```+|~~~+)[^\\n]*$/gm,"").replace(/(?:```+|~~~+)[A-Za-z0-9_+-]*/g,"").replace(/^[ \\t]*(?:[-*_][ \\t]*){3,}$/gm,"\\n\\n").replace(/^[ \\t]*\\|?(?:[ \\t]*:?-{2,}:?[ \\t]*\\|)+[ \\t]*:?-{2,}:?[ \\t]*\\|?[ \\t]*$/gm,"").replace(/^[ \\t]*\\|(.+)\\|[ \\t]*$/gm,(_,row)=>row.split("|").map(c=>c.trim()).filter(Boolean).join(", ")).replace(/^[ \\t]*(?:>[ \\t]?)+/gm,"");'
    + 'const ls=s.split("\\n");for(let i=0;i<ls.length;i++){const hm=ls[i].match(/^[ \\t]*#{1,6}[ \\t]+(.+?)[ \\t]*#*[ \\t]*$/);if(hm){let b=hm[1].trim();const more=ls.slice(i+1).some(x=>x.trim().length>0);if(more&&b&&!_ttsTermPunc.test(b.slice(-1)))b+=".";ls[i]=b}}s=ls.join("\\n");'
    + 's=s.replace(/^[ \\t]*[-*+\\u2022\\u25aa\\u25ab\\u25e6][ \\t]+/gm,"").replace(/^[ \\t]*\\d{1,3}[.)][ \\t]+/gm,"").replace(/\\[\\^[^\\]]*\\]/g,"").replace(/^[ \\t]*:[ \\t]+/gm,"").replace(/\\\\([*_`~#\\[\\]|>{}\\\\-])/g,"$1").replace(/(`{1,2})([\\s\\S]+?)\\1/g,"$2");'
    + 'for(let i=0;i<3;i++){const p=s;s=s.replace(/~~([\\s\\S]+?)~~/g,"$1").replace(/\\*\\*\\*(?=\\S)([\\s\\S]+?)(?<=\\S)\\*\\*\\*/g,"$1").replace(/___(?=\\S)([\\s\\S]+?)(?<=\\S)___/g,"$1").replace(/\\*\\*(?=\\S)([\\s\\S]+?)(?<=\\S)\\*\\*/g,"$1").replace(/__(?=\\S)([\\s\\S]+?)(?<=\\S)__/g,"$1").replace(/(?<!\\*)\\*(?=\\S)(?!\\*)([\\s\\S]+?)(?<=\\S)(?<!\\*)\\*(?!\\*)/g,"$1").replace(/(?<![\\w_])_(?=\\S)(?!_)([\\s\\S]+?)(?<=\\S)(?<!_)_(?![\\w_])/g,"$1");if(s===p)break}'
    + 's=s.replace(/[`~*]/g,"").replace(/#+/g," ").replace(/(?<![\\w])_+|_+(?![\\w])/g,"").replace(/\\s*\\|\\s*/g,", ").replace(/\\uE000P(\\d+)\\uE001/g,(_,idx)=>stash[Number(idx)]??"");'
    + 'const paras=s.split(/\\n{2,}/).map(p=>p.split("\\n").map(l=>l.replace(/[ \\t]+/g," ").trim()).filter(Boolean).join(keepLines?"\\n":" ")).filter(Boolean);if(!paras.length)return"";'
    + 'for(let i=0;i<paras.length-1;i++){const last=paras[i].slice(-1);if(last&&!_ttsTermPunc.test(last))paras[i]+="."}'
    + 'const out=(keepLines?paras.join("\\n\\n"):paras.join(" ")).replace(keepLines?/[ \\t]+/g:/\\s+/g," ").replace(/^[,;\\s]+/,"").trim();'
    + 'return /[\\p{L}\\p{N}]/u.test(out)?out:""},'
    + 'ul=e=>_ttsSanitize(cl(String(e??"")),!1),'
    + 'kr=e=>_ttsSanitize(cl(String(e??"").trim()),!1)'
)

NEW_SPLIT_JS = (
    'bo=/```[\\s\\S]*?```/g,'
    'dl=e=>{const n=_ttsSanitize(cl(String(e??"")),!0);if(!n)return[];return n.split(/(?<=[.!?\\u0964\\u0965\\u3002\\uff1f\\uff01\\u2026])\\s+|\\n+/).map(a=>kr(a)).filter(Boolean)},'
    'pl=e=>{const n=_ttsSanitize(cl(String(e??"")),!0);if(!n)return[];return n.split(/\\n+/).map(a=>kr(a)).filter(Boolean)},'
    'fl=e=>dl(e).reduce((t,n)=>{const r=t.length-1;if(r>=0){const a=t[r],o=a.split(/\\s+/).length,s=a.length;o<4||s<50?t[r]=a+" "+n:t.push(n)}else t.push(n);return t},[]),'
    'Du=(e,t="punctuation")=>{const clean=String(e??"").replace(/<details[^>]*>[\\s\\S]*?<\\/details>/gi,"");const n=[];switch(t){default:case pn.PUNCTUATION:n.push(...fl(clean));break;case pn.PARAGRAPHS:n.push(...pl(clean));break;case pn.NONE:{const s=kr(clean);s&&n.push(s);break}}return n}'
)


def _replace_once(text: str, target: str, replacement: str, label: str) -> str:
    cnt = text.count(target)
    if cnt != 1:
        raise RuntimeError(f"Expected 1 match for {label!r}, found {cnt}")
    return text.replace(target, replacement, 1)


def apply_tts_sanitizer_patch(content: str) -> str:
    if PATCH_MARKER in content:
        return content
    content = _replace_once(content, ORIG_SNIPPET, SANITIZER_JS, "CaoI0pp2 ul/kr")
    content = _replace_once(content, ORIG_SPLIT_SNIPPET, NEW_SPLIT_JS, "CaoI0pp2 dl/pl/fl/Du")
    return content


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", type=Path, default=DEFAULT_PATH)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    original = args.path.read_text(encoding="utf-8")
    updated = apply_tts_sanitizer_patch(original)
    if not args.check and updated != original:
        args.path.write_text(updated, encoding="utf-8")
    print(f"path={args.path}")
    print(f"already_patched={original == updated and PATCH_MARKER in original}")
    print(f"sha256={hashlib.sha256(updated.encode('utf-8')).hexdigest()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
