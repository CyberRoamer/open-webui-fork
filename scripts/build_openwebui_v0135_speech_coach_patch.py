#!/usr/bin/env python3
"""Deterministically patch Open WebUI v0.13.5 B1EqPYAs.js for Speech Coach Live Mode.

Layers cleanly on top of build_openwebui_v0135_call_askuser_patch.py without
interfering with ask_user guards or Realtime Voice bridge mode.
"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

PATCH_MARKER = "/*OWUI_SPEECH_COACH_V1*/"

DEFAULT_PATCHED_PATH = (
    Path(__file__).resolve().parent.parent / "patches" / "v0.13.5" / "B1EqPYAs.js"
)

SPEECH_COACH_RUNTIME_JS = r"""
/*OWUI_SPEECH_COACH_V1*/
if (typeof window !== "undefined" && !window.__speech_coach_initialized) {
    window.__speech_coach_initialized = true;
    window.__speech_coach_target_languages = [
        { code: "en", name: "English" },
        { code: "hi", name: "Hindi" },
        { code: "es", name: "Spanish" },
        { code: "fr", name: "French" },
        { code: "de", name: "German" },
        { code: "it", name: "Italian" },
        { code: "pt", name: "Portuguese" },
        { code: "ru", name: "Russian" },
        { code: "zh", name: "Chinese" },
        { code: "ar", name: "Arabic" },
        { code: "ja", name: "Japanese" },
        { code: "ko", name: "Korean" },
    ];
    window.__speech_coach_practice_sentences = {
        en: [
            "The weather is very warm today.",
            "I would like to practice speaking clearly and naturally.",
            "Technology helps connect people from around the world.",
            "Practice makes progress when speaking a new language."
        ],
        es: [
            "Hola, buenos días. ¿Cómo estás hoy?",
            "El clima está muy agradable esta tarde.",
            "Me gustaría practicar mi pronunciación en español.",
            "Cada día aprendo nuevas palabras y frases."
        ],
        fr: [
            "Bonjour tout le monde, j'espère que vous allez bien.",
            "Il fait très beau aujourd'hui.",
            "La pratique régulière améliore la prononciation.",
            "C'est un plaisir de discuter avec vous."
        ],
        de: [
            "Guten Tag, wie geht es Ihnen heute?",
            "Das Wetter ist heute wirklich sehr schön.",
            "Ich möchte mein Deutsch im Alltag verbessern.",
            "Übung macht den Meister beim Sprechen."
        ],
        hi: [
            "नमस्ते, आज आप कैसे हैं?",
            "आज का मौसम बहुत अच्छा है।",
            "मैं हिंदी में बातचीत का अभ्यास कर रहा हूँ।",
            "अभ्यास से भाषा में निपुणता आती है।"
        ],
        ja: [
            "こんにちは、今日の天気はとてもいいですね。",
            "日本語の発音を練習しています。"
        ],
        zh: [
            "你好，今天的天气非常好。",
            "我正在练习用中文清楚地说话。"
        ]
    };

    const _scEsc = (val) => String(val ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");

    window.__cleanupSpeechCoachUI = function() {
        const container = document.getElementById("speech-coach-live-container");
        if (container) container.remove();
    };

    window.__initSpeechCoachUI = function() {
        if (document.querySelector(".bridge-call")) return;
        const overlay = document.querySelector(".max-w-lg.w-full");
        if (!overlay) return;
        let coachContainer = document.getElementById("speech-coach-live-container");
        if (!coachContainer) {
            coachContainer = document.createElement("div");
            coachContainer.id = "speech-coach-live-container";
            coachContainer.className = "flex flex-col items-center gap-2 w-full px-4 mb-2 z-20 shrink-0 max-h-[34vh] overflow-y-auto";
            const bottomBar = overlay.lastElementChild;
            if (bottomBar) {
                overlay.insertBefore(coachContainer, bottomBar);
            } else {
                overlay.appendChild(coachContainer);
            }
        }
        window.__renderSpeechCoachLivePill();
    };

    window.__renderSpeechCoachLivePill = function() {
        const container = document.getElementById("speech-coach-live-container");
        if (!container) return;
        const enabled = localStorage.getItem("speech_coach_enabled") === "true";
        const mode = localStorage.getItem("speech_coach_mode") || "interactive";
        const targetLang = localStorage.getItem("speech_coach_target_lang") || "en";
        const defaultSents = window.__speech_coach_practice_sentences[targetLang] || window.__speech_coach_practice_sentences.en;
        const refText = localStorage.getItem("speech_coach_practice_target") || defaultSents[0];
        const langObj = window.__speech_coach_target_languages.find(l => l.code === targetLang) || { name: targetLang.toUpperCase() };

        if (!enabled) {
            container.innerHTML = `
                <div class="flex items-center gap-2">
                    <button type="button" id="speech-coach-toggle-btn"
                        class="px-3 py-1.5 text-xs rounded-full bg-gray-100 dark:bg-gray-800 text-gray-600 dark:text-gray-300 hover:text-gray-900 dark:hover:text-white transition flex items-center gap-1.5 border border-gray-200 dark:border-gray-700 shadow-sm cursor-pointer">
                        <span>🎓</span>
                        <span>Speech Coach: <strong class="text-gray-500">OFF</strong></span>
                    </button>
                </div>
            `;
        } else {
            const modeColors = {
                passive: "bg-blue-50 dark:bg-blue-950/40 text-blue-700 dark:text-blue-300 border-blue-200 dark:border-blue-800",
                interactive: "bg-emerald-50 dark:bg-emerald-950/40 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800",
                practice: "bg-amber-50 dark:bg-amber-950/40 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-800",
            };
            const currentStyle = modeColors[mode] || modeColors.interactive;
            const modeNames = { passive: "Passive", interactive: "Interactive", practice: "Practice" };

            let practiceHtml = "";
            if (mode === "practice") {
                practiceHtml = `
                    <div class="w-full bg-amber-500/10 border border-amber-500/20 rounded-xl p-2.5 text-center mt-1">
                        <div class="text-[11px] text-amber-600 dark:text-amber-400 font-medium">Target Phrase (${_scEsc(langObj.name)}):</div>
                        <div class="text-sm font-semibold text-gray-900 dark:text-gray-100 mt-0.5">"${_scEsc(refText)}"</div>
                        <div class="flex items-center justify-center gap-2 mt-2">
                            <button type="button" id="speech-coach-listen-btn" class="px-2.5 py-1 text-xs rounded-lg bg-amber-500 text-white font-medium hover:bg-amber-600 transition flex items-center gap-1 cursor-pointer">
                                <span>🔊</span> <span>Listen Example</span>
                            </button>
                            <button type="button" id="speech-coach-next-btn" class="px-2.5 py-1 text-xs rounded-lg bg-gray-200 dark:bg-gray-800 text-gray-800 dark:text-gray-200 hover:bg-gray-300 transition cursor-pointer">
                                <span>Next Phrase ❯</span>
                            </button>
                        </div>
                        <div id="speech-coach-feedback-box" class="mt-2 text-xs text-left hidden"></div>
                    </div>
                `;
            }

            container.innerHTML = `
                <div class="flex flex-col items-center gap-1.5 w-full">
                    <div class="flex items-center gap-1.5 flex-wrap justify-center">
                        <button type="button" id="speech-coach-toggle-btn"
                            class="px-3 py-1.5 text-xs rounded-full ${currentStyle} border font-medium flex items-center gap-1.5 transition shadow-sm cursor-pointer">
                            <span>🎓</span>
                            <span>Coach: <strong>${_scEsc(modeNames[mode] || mode)}</strong></span>
                        </button>
                        <button type="button" id="speech-coach-lang-btn"
                            class="px-2.5 py-1.5 text-xs rounded-full bg-gray-100 dark:bg-gray-800 text-gray-700 dark:text-gray-300 hover:bg-gray-200 border border-gray-200 dark:border-gray-700 transition flex items-center gap-1 cursor-pointer">
                            <span>🌐</span>
                            <span>${_scEsc(langObj.name)}</span>
                        </button>
                        <button type="button" id="speech-coach-mode-btn"
                            class="px-2.5 py-1.5 text-xs rounded-full bg-gray-100 dark:bg-gray-800 text-gray-700 dark:text-gray-300 hover:bg-gray-200 border border-gray-200 dark:border-gray-700 transition cursor-pointer">
                            <span>⚙️ Switch Mode</span>
                        </button>
                    </div>
                    ${practiceHtml}
                </div>
            `;
        }

        const toggleBtn = document.getElementById("speech-coach-toggle-btn");
        if (toggleBtn) {
            toggleBtn.onclick = function() {
                const nowEnabled = localStorage.getItem("speech_coach_enabled") === "true";
                localStorage.setItem("speech_coach_enabled", nowEnabled ? "false" : "true");
                window.__renderSpeechCoachLivePill();
            };
        }
        const modeBtn = document.getElementById("speech-coach-mode-btn");
        if (modeBtn) {
            modeBtn.onclick = function() {
                const modes = ["interactive", "practice", "passive"];
                const curr = localStorage.getItem("speech_coach_mode") || "interactive";
                const next = modes[(modes.indexOf(curr) + 1) % modes.length];
                localStorage.setItem("speech_coach_mode", next);
                window.__renderSpeechCoachLivePill();
            };
        }
        const langBtn = document.getElementById("speech-coach-lang-btn");
        if (langBtn) {
            langBtn.onclick = function() {
                const langs = window.__speech_coach_target_languages.map(l => l.code);
                const curr = localStorage.getItem("speech_coach_target_lang") || "en";
                const next = langs[(langs.indexOf(curr) + 1) % langs.length];
                localStorage.setItem("speech_coach_target_lang", next);
                const sents = window.__speech_coach_practice_sentences[next] || window.__speech_coach_practice_sentences.en;
                localStorage.setItem("speech_coach_practice_target", sents[0]);
                window.__renderSpeechCoachLivePill();
            };
        }
        const nextBtn = document.getElementById("speech-coach-next-btn");
        if (nextBtn) {
            nextBtn.onclick = function() {
                const currLang = localStorage.getItem("speech_coach_target_lang") || "en";
                const sents = window.__speech_coach_practice_sentences[currLang] || window.__speech_coach_practice_sentences.en;
                const currSent = localStorage.getItem("speech_coach_practice_target") || sents[0];
                const nextSent = sents[(sents.indexOf(currSent) + 1) % sents.length];
                localStorage.setItem("speech_coach_practice_target", nextSent);
                window.__renderSpeechCoachLivePill();
            };
        }
        const listenBtn = document.getElementById("speech-coach-listen-btn");
        if (listenBtn) {
            listenBtn.onclick = async function() {
                listenBtn.disabled = true;
                listenBtn.innerHTML = "<span>⏳</span> <span>Playing...</span>";
                const tText = localStorage.getItem("speech_coach_practice_target") || "The weather is very warm today.";
                const tLang = localStorage.getItem("speech_coach_target_lang") || "en";
                try {
                    const activeTts = typeof window.__owuiGetActiveTtsConfig === "function" ? window.__owuiGetActiveTtsConfig() : null;
                    const reqBody = {
                        input: tText,
                        model: activeTts?.model || "tts-1",
                        voice: activeTts?.voice || ((activeTts?.engine || (activeTts?.model && activeTts.model !== "tts-1")) ? "auto" : "alloy"),
                        ...(activeTts?.engine ? { engine: activeTts.engine } : {}),
                        ...(tLang ? { language: tLang } : (activeTts?.language ? { language: activeTts.language } : {})),
                        ...(activeTts?.enforce_language && tLang ? { enforce_language: true } : {}),
                        ...(activeTts?.speed != null ? { speed: activeTts.speed } : {}),
                        ...(activeTts?.pitch != null ? { pitch: activeTts.pitch } : {})
                    };
                    const resp = await fetch("/api/v1/audio/speech", {
                        method: "POST",
                        headers: { "Content-Type": "application/json", "Authorization": "Bearer " + localStorage.token },
                        body: JSON.stringify(reqBody)
                    });
                    if (resp.ok) {
                        const blob = await resp.blob();
                        const objUrl = URL.createObjectURL(blob);
                        const audio = new Audio(objUrl);
                        const resetBtn = () => {
                            URL.revokeObjectURL(objUrl);
                            listenBtn.disabled = false;
                            listenBtn.innerHTML = "<span>🔊</span> <span>Listen Example</span>";
                        };
                        audio.onended = resetBtn;
                        audio.onerror = resetBtn;
                        await audio.play();
                    } else {
                        listenBtn.disabled = false;
                        listenBtn.innerHTML = "<span>🔊</span> <span>Listen Example</span>";
                    }
                } catch (e) {
                    console.error("Speech playback error:", e);
                    listenBtn.disabled = false;
                    listenBtn.innerHTML = "<span>🔊</span> <span>Listen Example</span>";
                }
            };
        }
    };

    window.__updateSpeechCoachUI = function(analysis) {
        const box = document.getElementById("speech-coach-feedback-box");
        if (!box || !analysis) return;
        const pron = analysis.pronunciation || {};
        const acc = pron.accuracy_score != null ? Math.round(pron.accuracy_score * 100) : 100;
        const metrics = analysis.metrics || {};
        const tips = pron.phonetic_tips || [];

        let tipsHtml = "";
        if (tips.length > 0) {
            tipsHtml = `<div class="mt-1 text-[11px] text-amber-800 dark:text-amber-200"><strong>Pronunciation Tip:</strong> ${_scEsc(tips[0].tip)}</div>`;
        }

        box.className = "mt-2 p-2 bg-white/70 dark:bg-gray-900/70 border border-gray-200 dark:border-gray-800 rounded-lg text-xs text-left block";
        box.innerHTML = `
            <div class="flex items-center justify-between font-semibold">
                <span class="${acc >= 80 ? 'text-emerald-600' : 'text-amber-600'}">Accuracy: ${acc}%</span>
                <span class="text-gray-500">${Number(metrics.speech_rate_wpm || 0)} WPM</span>
            </div>
            ${tipsHtml}
        `;
    };

    window.__owuiTranscribeCoach = async function(token, file, language) {
        const coachMode = localStorage.getItem("speech_coach_mode") || "interactive";
        const targetLang = localStorage.getItem("speech_coach_target_lang") || "en";
        const defaultSents = window.__speech_coach_practice_sentences[targetLang] || window.__speech_coach_practice_sentences.en;
        const refText = localStorage.getItem("speech_coach_practice_target") || defaultSents[0];
        const fd = new FormData();
        fd.append("file", file);
        if (language) fd.append("language", language);
        fd.append("speech_coach", "true");
        fd.append("speech_coach_mode", coachMode);
        fd.append("target_language", targetLang);
        if (coachMode === "practice" && refText) {
            fd.append("reference_text", refText);
        }
        const resp = await fetch("/api/v1/audio/transcriptions", {
            method: "POST",
            headers: { Accept: "application/json", authorization: `Bearer ${token}` },
            body: fd,
        });
        if (!resp.ok) {
            let errDetail = `${resp.status}`;
            try {
                const payload = await resp.json();
                errDetail = payload?.detail || JSON.stringify(payload);
            } catch {}
            throw errDetail;
        }
        return await resp.json();
    };

    window.__owuiFormatCoachPrompt = function(result) {
        if (!result || !result.text) return "";
        const isCoach = localStorage.getItem("speech_coach_enabled") === "true";
        if (!isCoach || !result.speech_analysis) return result.text;
        const coachMode = localStorage.getItem("speech_coach_mode") || "interactive";
        const targetLang = localStorage.getItem("speech_coach_target_lang") || "en";
        const defaultSents = window.__speech_coach_practice_sentences[targetLang] || window.__speech_coach_practice_sentences.en;
        const refText = localStorage.getItem("speech_coach_practice_target") || defaultSents[0];
        const sa = result.speech_analysis;
        window.__last_speech_coach_analysis = sa;
        if (window.__updateSpeechCoachUI) window.__updateSpeechCoachUI(sa);
        if (coachMode === "practice") {
            const acc = sa.pronunciation?.accuracy_score != null ? Math.round(sa.pronunciation.accuracy_score * 100) : 100;
            const flagged = (sa.pronunciation?.flagged_words || []).join(", ");
            const tips = (sa.pronunciation?.phonetic_tips || []).map(t => `${t.word}: ${t.tip}`).join("; ");
            return `[Speech Coach: Practice Mode]\nTarget Sentence: "${refText}"\nSpoken Sentence: "${result.text}"\nMeasured Accuracy: ${acc}%\nSpeaking Rate: ${sa.metrics?.speech_rate_wpm || 0} WPM\nFlagged Words: ${flagged || "None"}\nPhonetic Guidance: ${tips || "Clear articulation"}\nPlease provide constructive feedback on this pronunciation attempt, and suggest the next practice sentence for me in ${targetLang}.`;
        }
        if (coachMode === "interactive") {
            const wpm = sa.metrics?.speech_rate_wpm || 0;
            const fluency = sa.fluency?.rating || "good";
            return `${result.text}\n\n[Speech Coach Context: Mode="Interactive", Target Language="${targetLang}", Detected Language="${sa.language?.detected || "auto"}", WPM=${wpm}, Fluency="${fluency}"]\n(Coach note: If there is a natural grammar, vocabulary, or pronunciation improvement in ${targetLang}, gently mention it in one brief sentence before continuing the conversation naturally.)`;
        }
        return result.text;
    };

    setInterval(() => {
        const overlay = document.querySelector(".max-w-lg.w-full");
        const isBridge = Boolean(document.querySelector(".bridge-call"));
        if (overlay && !isBridge && !document.getElementById("speech-coach-live-container")) {
            window.__initSpeechCoachUI();
        } else if ((!overlay || isBridge) && document.getElementById("speech-coach-live-container")) {
            window.__cleanupSpeechCoachUI();
        }
    }, 400);
}
"""


def _replace_once(text: str, target: str, replacement: str, label: str) -> str:
    count = text.count(target)
    if count != 1:
        raise RuntimeError(
            f"Expected exactly 1 match for {label!r}, found {count}"
        )
    return text.replace(target, replacement, 1)


def apply_speech_coach_patch(content: str) -> str:
    if PATCH_MARKER in content:
        return content

    # 1. Prepend Speech Coach global runtime safely
    content = SPEECH_COACH_RUNTIME_JS.lstrip() + "\n" + content

    # 2. Wire CallOverlay (G4) transcription handler to forward Speech Coach opts when enabled
    #    while preserving ask_user blocking guard (_auBlk()).
    content = _replace_once(
        content,
        'zt=async vt=>{if(!vt||vt.size<100)return;await $a();const xt=bp(vt,"recording.wav"),Qe=await im(localStorage.token,xt,c()?.audio?.stt?.language).catch(pt=>(Nt.error(`${pt}`),null));if(Qe&&(Qe.text,Qe.text!=="")){if(_auBlk())return;const pt=await U()(Qe.text,{_raw:!0})}}',
        'zt=async vt=>{if(!vt||vt.size<100)return;await $a();const xt=bp(vt,"recording.wav"),_scOn=localStorage.getItem("speech_coach_enabled")==="true",Qe=await(_scOn&&window.__owuiTranscribeCoach?window.__owuiTranscribeCoach(localStorage.token,xt,c()?.audio?.stt?.language):im(localStorage.token,xt,c()?.audio?.stt?.language)).catch(pt=>(Nt.error(`${pt}`),null));if(Qe&&(Qe.text,Qe.text!=="")){if(_auBlk())return;const pt=await U()(window.__owuiFormatCoachPrompt?window.__owuiFormatCoachPrompt(Qe):Qe.text,{_raw:!0})}}',
        "G4 transcribeHandler Speech Coach wiring",
    )

    # 3. Clean up Speech Coach live container on CallOverlay unmount
    content = _replace_once(
        content,
        'gn(async()=>{_auClr();if(me()){document.removeEventListener("keydown",ht);return}',
        'gn(async()=>{_auClr();window.__cleanupSpeechCoachUI?.();if(me()){document.removeEventListener("keydown",ht);return}',
        "G4 onDestroy cleanup Speech Coach UI",
    )

    # 4. Initialize Speech Coach UI immediately when CallOverlay mounts in Standard mode
    content = _replace_once(
        content,
        'J(()=>Boolean(_auCur()),()=>{_auCur()&&(clearTimeout(_auTmr),_auTmr=null,r(_auRes,!1),e(z)&&(r(z,!1),Ie=!1,Se=[],te&&te.state==="recording"&&te.stop()))}),Dr(),dr();',
        'J(()=>Boolean(_auCur()),()=>{_auCur()&&(clearTimeout(_auTmr),_auTmr=null,r(_auRes,!1),e(z)&&(r(z,!1),Ie=!1,Se=[],te&&te.state==="recording"&&te.stop()))}),$a().then(()=>window.__initSpeechCoachUI?.()),Dr(),dr();',
        "G4 init Speech Coach UI on mount",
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
    updated = apply_speech_coach_patch(original)

    if not args.check and updated != original:
        args.path.write_text(updated, encoding="utf-8")

    sha256 = hashlib.sha256(updated.encode("utf-8")).hexdigest()
    print(f"path={args.path}")
    print(f"already_patched={original == updated and PATCH_MARKER in original}")
    print(f"sha256={sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
