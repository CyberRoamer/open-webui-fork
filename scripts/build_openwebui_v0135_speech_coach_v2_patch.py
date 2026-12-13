#!/usr/bin/env python3
"""Deterministically apply Speech Coach V2 fixes to Open WebUI v0.13.5 B1EqPYAs.js.

Layered cleanly on top of:
1. build_openwebui_v0135_call_askuser_patch.py
2. build_openwebui_v0135_speech_coach_patch.py (V1)
3. build_openwebui_v0135_voice_fixes_patch.py (V2)
4. build_openwebui_v0135_voice_remediation_patch.py (V3)

Improvements (idempotent via /*OWUI_SPEECH_COACH_V2*/ marker while preserving /*OWUI_SPEECH_COACH_V1*/):
- Practice Mode target synchronization: extracts the next suggested practice sentence from
  the assistant's completed reply (`chat:finish`), updates `speech_coach_practice_target` in
  localStorage, marks coach-updated status, and immediately re-renders the Speech Coach card
  while preserving current attempt feedback.
- Passive Mode live telemetry: renders a non-intrusive live metrics bar (WPM, detected language,
  pauses, fillers, and session averages with Reset control) without interrupting LLM replies.
- Interactive Mode live UI & authoritative telemetry: renders fluency/WPM/fillers/pauses/tips
  in CallOverlay and passes structured acoustic telemetry via `features.speech_coach` in `Bm()`
  so `middleware.py` enforces system-level coaching instructions while keeping saved user
  messages clean.
"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

V1_MARKER = "/*OWUI_SPEECH_COACH_V1*/"
PATCH_MARKER = "/*OWUI_SPEECH_COACH_V2*/"
DEFAULT_PATH = (
    Path(__file__).resolve().parent.parent / "patches" / "v0.13.5" / "B1EqPYAs.js"
)

V1_RUNTIME_END_ANCHOR = "    setInterval(() => {\n        const overlay = document.querySelector(\".max-w-lg.w-full\");\n        const isBridge = Boolean(document.querySelector(\".bridge-call\"));\n        if (overlay && !isBridge && !document.getElementById(\"speech-coach-live-container\")) {\n            window.__initSpeechCoachUI();\n        } else if ((!overlay || isBridge) && document.getElementById(\"speech-coach-live-container\")) {\n            window.__cleanupSpeechCoachUI();\n        }\n    }, 400);\n}"
V2_RUNTIME_END_ANCHOR = "    window.__owuiSyncCoachOverlayState = function() {\n        const overlay = document.querySelector(\".max-w-lg.w-full\");\n        const isBridge = Boolean(document.querySelector(\".bridge-call\"));\n        if (overlay && !isBridge && !document.getElementById(\"speech-coach-live-container\")) {\n            window.__initSpeechCoachUI();\n        } else if ((!overlay || isBridge) && document.getElementById(\"speech-coach-live-container\")) {\n            window.__cleanupSpeechCoachUI();\n        }\n    };\n}"

SPEECH_COACH_V2_RUNTIME_JS = r"""/*OWUI_SPEECH_COACH_V1*/
/*OWUI_SPEECH_COACH_V2*/
if (typeof window !== "undefined" && !window.__speech_coach_v2_initialized) {
    window.__speech_coach_initialized = true;
    window.__speech_coach_v2_initialized = true;
    window.__speech_coach_target_languages = [
        { code: "en", name: "English" },
        { code: "hi", name: "हिन्दी" },
        { code: "ne", name: "नेपाली" },
        { code: "es", name: "Español" },
        { code: "fr", name: "Français" },
        { code: "de", name: "Deutsch" },
        { code: "it", name: "Italiano" },
        { code: "pt", name: "Português" },
        { code: "ru", name: "Русский" },
        { code: "zh", name: "中文" },
        { code: "ar", name: "العربية" },
        { code: "ja", name: "日本語" },
        { code: "ko", name: "한국어" },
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
        ne: [
            "नमस्ते, आज तपाईंलाई कस्तो छ?",
            "आजको मौसम धेरै राम्रो छ।",
            "म नेपालीमा स्पष्ट बोल्ने अभ्यास गर्दैछु।",
            "नियमित अभ्यासले भाषामा निपुणता ल्याउँछ।"
        ],
        it: [
            "Ciao, buongiorno! Come stai oggi?",
            "Il tempo è davvero piacevole questa mattina.",
            "Vorrei esercitarmi a parlare italiano con chiarezza."
        ],
        pt: [
            "Olá, bom dia! Como você está hoje?",
            "O tempo está muito agradável esta tarde.",
            "Quero praticar minha pronúncia em português."
        ],
        ru: [
            "Здравствуйте! Как ваши дела сегодня?",
            "Сегодня на улице очень приятная погода.",
            "Я хочу попрактиковать чёткое произношение на русском языке."
        ],
        zh: [
            "你好，今天的天气非常好。",
            "我正在练习用中文清楚地说话。",
            "每天坚持练习会让口语越来越流利。"
        ],
        ar: [
            "مرحباً، كيف حالك اليوم؟",
            "الطقس جميل جداً هذا الصباح.",
            "أرغب في ممارسة التحدث باللغة العربية بوضوح."
        ],
        ja: [
            "こんにちは、今日の天気はとてもいいですね。",
            "日本語の発音を練習しています。",
            "毎日の練習で自然な会話ができるようになります。"
        ],
        ko: [
            "안녕하세요, 오늘 날씨가 정말 좋네요.",
            "한국어 발음을 또렷하게 연습하고 있습니다.",
            "꾸준히 연습하면 자연스럽게 말할 수 있습니다."
        ]
    };

    const _SC_UI = {
        en: {
            speechCoach: "Speech Coach", off: "OFF", coach: "Coach",
            passive: "Passive", interactive: "Interactive", practice: "Practice",
            switchMode: "Switch Mode", targetPhrase: "Target Phrase", updatedByCoach: "Updated by coach",
            listenExample: "Listen Example", playing: "Playing...", nextPhrase: "Next Phrase ❯",
            interactiveCoach: "Interactive Coach", liveFluency: "Live fluency & feedback",
            interactiveHint: "Speak naturally — coaching tips and fluency telemetry update after each turn.",
            passiveMetrics: "Passive Metrics", reset: "Reset",
            passiveHint: "Tracking pace, pauses, and fillers quietly without interrupting chat.",
            accuracy: "Accuracy", focusWords: "Focus words", tip: "Tip", missed: "missed",
            fluency: "Fluency", fillers: "fillers", pauses: "pauses", session: "Session",
            turn: "turn", turns: "turns", avg: "avg", keepSpeaking: "Keep speaking naturally.",
            ratings: { fluent: "fluent", good: "good", developing: "developing" }
        },
        hi: {
            speechCoach: "स्पीच कोच", off: "बंद", coach: "कोच",
            passive: "निष्क्रिय", interactive: "इंटरैक्टिव", practice: "अभ्यास",
            switchMode: "मोड बदलें", targetPhrase: "लक्ष्य वाक्य", updatedByCoach: "कोच द्वारा अपडेट",
            listenExample: "उदाहरण सुनें", playing: "चल रहा है...", nextPhrase: "अगला वाक्य ❯",
            interactiveCoach: "इंटरैक्टिव कोच", liveFluency: "लाइव प्रवाह व सुझाव",
            interactiveHint: "स्वाभाविक रूप से बोलें — हर बारी के बाद कोचिंग सुझाव अपडेट होते हैं।",
            passiveMetrics: "निष्क्रिय मेट्रिक्स", reset: "रीसेट",
            passiveHint: "बातचीत में रुकावट डाले बिना गति, विराम और फिलर शब्दों की निगरानी।",
            accuracy: "सटीकता", focusWords: "ध्यान देने वाले शब्द", tip: "सुझाव", missed: "छूटा",
            fluency: "प्रवाह", fillers: "फिलर", pauses: "विराम", session: "सत्र",
            turn: "बारी", turns: "बारियाँ", avg: "औसत", keepSpeaking: "स्वाभाविक रूप से बोलना जारी रखें।",
            ratings: { fluent: "धाराप्रवाह", good: "अच्छा", developing: "विकासशील" }
        },
        es: {
            speechCoach: "Entrenador de voz", off: "APAGADO", coach: "Entrenador",
            passive: "Pasivo", interactive: "Interactivo", practice: "Práctica",
            switchMode: "Cambiar modo", targetPhrase: "Frase objetivo", updatedByCoach: "Actualizado",
            listenExample: "Escuchar ejemplo", playing: "Reproduciendo...", nextPhrase: "Siguiente frase ❯",
            interactiveCoach: "Entrenador interactivo", liveFluency: "Fluidez y consejos en vivo",
            interactiveHint: "Habla con naturalidad: los consejos se actualizan tras cada turno.",
            passiveMetrics: "Métricas pasivas", reset: "Reiniciar",
            passiveHint: "Midiendo ritmo, pausas y muletillas sin interrumpir la conversación.",
            accuracy: "Precisión", focusWords: "Palabras clave", tip: "Consejo", missed: "omitida",
            fluency: "Fluidez", fillers: "muletillas", pauses: "pausas", session: "Sesión",
            turn: "turno", turns: "turnos", avg: "prom.", keepSpeaking: "Sigue hablando con naturalidad.",
            ratings: { fluent: "fluido", good: "bueno", developing: "en desarrollo" }
        },
        fr: {
            speechCoach: "Coach vocal", off: "DÉSACTIVÉ", coach: "Coach",
            passive: "Passif", interactive: "Interactif", practice: "Pratique",
            switchMode: "Changer de mode", targetPhrase: "Phrase cible", updatedByCoach: "Mis à jour",
            listenExample: "Écouter l'exemple", playing: "Lecture...", nextPhrase: "Phrase suivante ❯",
            interactiveCoach: "Coach interactif", liveFluency: "Fluidité et conseils en direct",
            interactiveHint: "Parlez naturellement — les conseils s'affichent après chaque tour.",
            passiveMetrics: "Mesures passives", reset: "Réinitialiser",
            passiveHint: "Suivi discret du débit, des pauses et des hésitations.",
            accuracy: "Précision", focusWords: "Mots à travailler", tip: "Conseil", missed: "omise",
            fluency: "Fluidité", fillers: "hésitations", pauses: "pauses", session: "Session",
            turn: "tour", turns: "tours", avg: "moy.", keepSpeaking: "Continuez à parler naturellement.",
            ratings: { fluent: "courant", good: "bon", developing: "en progrès" }
        },
        de: {
            speechCoach: "Sprachcoach", off: "AUS", coach: "Coach",
            passive: "Passiv", interactive: "Interaktiv", practice: "Übung",
            switchMode: "Modus wechseln", targetPhrase: "Zielsatz", updatedByCoach: "Aktualisiert",
            listenExample: "Beispiel anhören", playing: "Wiedergabe...", nextPhrase: "Nächster Satz ❯",
            interactiveCoach: "Interaktiver Coach", liveFluency: "Live-Flüssigkeit & Tipps",
            interactiveHint: "Sprechen Sie natürlich — Feedback wird nach jedem Beitrag aktualisiert.",
            passiveMetrics: "Passive Metriken", reset: "Zurücksetzen",
            passiveHint: "Erfasst Tempo, Pausen und Füllwörter im Hintergrund.",
            accuracy: "Genauigkeit", focusWords: "Fokuswörter", tip: "Tipp", missed: "ausgelassen",
            fluency: "Flüssigkeit", fillers: "Füllwörter", pauses: "Pausen", session: "Sitzung",
            turn: "Zug", turns: "Züge", avg: "Ø", keepSpeaking: "Sprechen Sie einfach natürlich weiter.",
            ratings: { fluent: "fließend", good: "gut", developing: "ausbaufähig" }
        },
        it: {
            speechCoach: "Coach vocale", off: "SPENTO", coach: "Coach",
            passive: "Passivo", interactive: "Interattivo", practice: "Pratica",
            switchMode: "Cambia modalità", targetPhrase: "Frase obiettivo", updatedByCoach: "Aggiornato",
            listenExample: "Ascolta esempio", playing: "Riproduzione...", nextPhrase: "Prossima frase ❯",
            interactiveCoach: "Coach interattivo", liveFluency: "Fluidità e consigli dal vivo",
            interactiveHint: "Parla in modo naturale — i consigli si aggiornano dopo ogni turno.",
            passiveMetrics: "Metriche passive", reset: "Reimposta",
            passiveHint: "Monitoraggio discreto di ritmo, pause e riempitivi.",
            accuracy: "Accuratezza", focusWords: "Parole chiave", tip: "Consiglio", missed: "omessa",
            fluency: "Fluidità", fillers: "riempitivi", pauses: "pause", session: "Sessione",
            turn: "turno", turns: "turni", avg: "media", keepSpeaking: "Continua a parlare con naturalezza.",
            ratings: { fluent: "fluente", good: "buono", developing: "in crescita" }
        },
        pt: {
            speechCoach: "Treinador de voz", off: "DESLIGADO", coach: "Treinador",
            passive: "Passivo", interactive: "Interativo", practice: "Prática",
            switchMode: "Trocar modo", targetPhrase: "Frase alvo", updatedByCoach: "Atualizado",
            listenExample: "Ouvir exemplo", playing: "Reproduzindo...", nextPhrase: "Próxima frase ❯",
            interactiveCoach: "Treinador interativo", liveFluency: "Fluência e dicas ao vivo",
            interactiveHint: "Fale naturalmente — as dicas atualizam após cada turno.",
            passiveMetrics: "Métricas passivas", reset: "Reiniciar",
            passiveHint: "Acompanhando ritmo, pausas e preenchimentos sem interromper.",
            accuracy: "Precisão", focusWords: "Palavras de foco", tip: "Dica", missed: "omitida",
            fluency: "Fluência", fillers: "vícios", pauses: "pausas", session: "Sessão",
            turn: "turno", turns: "turnos", avg: "média", keepSpeaking: "Continue falando naturalmente.",
            ratings: { fluent: "fluente", good: "bom", developing: "em desenvolvimento" }
        },
        ru: {
            speechCoach: "Речевой тренер", off: "ВЫКЛ", coach: "Тренер",
            passive: "Пассивный", interactive: "Интерактивный", practice: "Практика",
            switchMode: "Сменить режим", targetPhrase: "Целевая фраза", updatedByCoach: "Обновлено",
            listenExample: "Прослушать", playing: "Воспроизведение...", nextPhrase: "Следующая ❯",
            interactiveCoach: "Интерактивный тренер", liveFluency: "Беглость и советы",
            interactiveHint: "Говорите естественно — подсказки обновляются после каждого ответа.",
            passiveMetrics: "Пассивные метрики", reset: "Сброс",
            passiveHint: "Тихое отслеживание темпа, пауз и слов-паразитов.",
            accuracy: "Точность", focusWords: "Слова для внимания", tip: "Совет", missed: "пропущено",
            fluency: "Беглость", fillers: "паразиты", pauses: "паузы", session: "Сессия",
            turn: "ход", turns: "ходов", avg: "средн.", keepSpeaking: "Продолжайте говорить естественно.",
            ratings: { fluent: "свободная", good: "хорошая", developing: "развивается" }
        },
        zh: {
            speechCoach: "语音教练", off: "关闭", coach: "教练",
            passive: "被动", interactive: "互动", practice: "练习",
            switchMode: "切换模式", targetPhrase: "目标句", updatedByCoach: "教练已更新",
            listenExample: "收听示范", playing: "播放中...", nextPhrase: "下一句 ❯",
            interactiveCoach: "互动教练", liveFluency: "实时流畅度与建议",
            interactiveHint: "自然地说话 — 每次对话后会自动更新指导建议。",
            passiveMetrics: "被动统计", reset: "重置",
            passiveHint: "在不打断对话的情况下记录语速、停顿与填充词。",
            accuracy: "准确度", focusWords: "重点词", tip: "提示", missed: "漏读",
            fluency: "流畅度", fillers: "填充词", pauses: "停顿", session: "本次会话",
            turn: "轮", turns: "轮", avg: "平均", keepSpeaking: "请继续自然表达。",
            ratings: { fluent: "流利", good: "良好", developing: "提升中" }
        },
        ar: {
            speechCoach: "مدرب النطق", off: "إيقاف", coach: "المدرب",
            passive: "صامت", interactive: "تفاعلي", practice: "تدريب",
            switchMode: "تبديل الوضع", targetPhrase: "الجملة المستهدفة", updatedByCoach: "تم التحديث",
            listenExample: "استمع للمثال", playing: "جارٍ التشغيل...", nextPhrase: "الجملة التالية ❯",
            interactiveCoach: "المدرب التفاعلي", liveFluency: "الطلاقة والملاحظات المباشرة",
            interactiveHint: "تحدث بطبيعية — تتحدث الملاحظات تلقائياً بعد كل جولة.",
            passiveMetrics: "المقاييس الصامتة", reset: "إعادة ضبط",
            passiveHint: "تتبع الوتيرة والتوقفات وكلمات الحشو بهدوء دون مقاطعة.",
            accuracy: "الدقة", focusWords: "كلمات التركيز", tip: "نصيحة", missed: "مفقودة",
            fluency: "الطلاقة", fillers: "حشو", pauses: "توقفات", session: "الجلسة",
            turn: "دور", turns: "أدوار", avg: "متوسط", keepSpeaking: "واصل التحدث بطبيعية.",
            ratings: { fluent: "طليق", good: "جيد", developing: "قيد التحسن" }
        },
        ja: {
            speechCoach: "スピーチコーチ", off: "オフ", coach: "コーチ",
            passive: "パッシブ", interactive: "対話", practice: "練習",
            switchMode: "モード切替", targetPhrase: "目標フレーズ", updatedByCoach: "コーチ更新",
            listenExample: "お手本を聞く", playing: "再生中...", nextPhrase: "次の文 ❯",
            interactiveCoach: "対話コーチ", liveFluency: "流暢さとフィードバック",
            interactiveHint: "自然に話してください — 発話ごとにアドバイスが更新されます。",
            passiveMetrics: "パッシブ計測", reset: "リセット",
            passiveHint: "会話を妨げずに話速・休止・フィラーを静かに計測します。",
            accuracy: "正確さ", focusWords: "注目単語", tip: "ヒント", missed: "抜け",
            fluency: "流暢さ", fillers: "フィラー", pauses: "休止", session: "セッション",
            turn: "回", turns: "回", avg: "平均", keepSpeaking: "自然に話し続けてください。",
            ratings: { fluent: "流暢", good: "良好", developing: "成長中" }
        },
        ko: {
            speechCoach: "스피치 코치", off: "꺼짐", coach: "코치",
            passive: "패시브", interactive: "대화", practice: "연습",
            switchMode: "모드 전환", targetPhrase: "목표 문장", updatedByCoach: "코치 업데이트",
            listenExample: "예시 듣기", playing: "재생 중...", nextPhrase: "다음 문장 ❯",
            interactiveCoach: "대화형 코치", liveFluency: "실시간 유창성 및 피드백",
            interactiveHint: "자연스럽게 말하세요 — 매 차례 후 코칭 피드백이 업데이트됩니다.",
            passiveMetrics: "패시브 지표", reset: "초기화",
            passiveHint: "대화를 방해하지 않고 속도, 멈춤, 간투사를 조용히 기록합니다.",
            accuracy: "정확도", focusWords: "집중 단어", tip: "팁", missed: "누락",
            fluency: "유창성", fillers: "간투사", pauses: "멈춤", session: "세션",
            turn: "회", turns: "회", avg: "평균", keepSpeaking: "자연스럽게 계속 말씀하세요.",
            ratings: { fluent: "유창함", good: "좋음", developing: "향상 중" }
        },
        ne: {
            speechCoach: "स्पीच कोच", off: "बन्द", coach: "कोच",
            passive: "निष्क्रिय", interactive: "अन्तरक्रियात्मक", practice: "अभ्यास",
            switchMode: "मोड बदल्नुहोस्", targetPhrase: "लक्ष्य वाक्य", updatedByCoach: "कोचद्वारा अद्यावधिक",
            listenExample: "उदाहरण सुन्नुहोस्", playing: "बज्दैछ...", nextPhrase: "अर्को वाक्य ❯",
            interactiveCoach: "अन्तरक्रियात्मक कोच", liveFluency: "लाइभ प्रवाह र सुझाव",
            interactiveHint: "स्वाभाविक रूपमा बोल्नुहोस् — हरेक पालोपछि कोच सुझाव अद्यावधिक हुन्छ।",
            passiveMetrics: "निष्क्रिय सूचकहरू", reset: "रिसेट",
            passiveHint: "कुराकानीमा बाधा नपुर्याई गति, विराम र भराव शब्दहरू मापन गर्दै।",
            accuracy: "शुद्धता", focusWords: "ध्यान दिनुपर्ने शब्द", tip: "सुझाव", missed: "छुटेको",
            fluency: "प्रवाह", fillers: "भराव शब्द", pauses: "विराम", session: "सत्र",
            turn: "पालो", turns: "पालो", avg: "औसत", keepSpeaking: "स्वाभाविक रूपमा बोल्न जारी राख्नुहोस्।",
            ratings: { fluent: "धाराप्रवाह", good: "राम्रो", developing: "विकासोन्मुख" }
        }
    };

    const _scLangBase = (lang) => String(lang || "en").trim().toLowerCase().split("-")[0].split("_")[0] || "en";
    const _scOptLangBase = (lang) => {
        const s = String(lang ?? "").trim().toLowerCase();
        return (!s || s === "auto" || s === "detect" || s === "automatic") ? "" : _scLangBase(s);
    };
    const _scUi = (lang) => _SC_UI[_scLangBase(lang)] || _SC_UI.en;

    window.__speech_coach_session_stats = window.__speech_coach_session_stats || {
        turns: 0,
        totalWpm: 0,
        totalFillers: 0,
        totalPauses: 0,
        totalSpeechSec: 0,
        lastLang: ""
    };
    window.__owuiPendingCoachTelemetry = null;
    window.__speech_coach_target_source = window.__speech_coach_target_source || "preset";

    const _scEsc = (val) => String(val ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");

    const _scNorm = (val) => String(val ?? "")
        .normalize("NFKC")
        .toLowerCase()
        .replace(/[\u0610-\u061A\u0640\u064B-\u065F\u0670]/g, "")
        .replace(/[\u2018\u2019\u201C\u201D"«»「」『』]/g, "")
        .replace(/[.,!?;:।॥。？！…]+$/g, "")
        .replace(/\s+/g, " ")
        .trim();

    window.__speech_coach_stt_mode = window.__speech_coach_stt_mode || "auto";
    window.__speech_coach_stt_lang = window.__speech_coach_stt_lang || "";
    window.__speech_coach_detected_lang = window.__speech_coach_detected_lang || "";

    const _scReadSttDomLang = () => {
        if (typeof document === "undefined") return null;
        const sel = document.querySelector('[data-testid="call-stt-language"]');
        if (!sel) return null;
        const raw = String(sel.value || "").trim().toLowerCase();
        return (!raw || raw === "auto" || raw === "detect" || raw === "automatic") ? "" : _scLangBase(raw);
    };

    const _scIsAutoMode = () => {
        const domL = _scReadSttDomLang();
        if (domL !== null) return domL === "";
        if (window.__speech_coach_stt_mode === "auto") return true;
        return !String(window.__speech_coach_stt_lang || "").trim();
    };

    const _scGetEffectiveLang = () => {
        const domL = _scReadSttDomLang();
        if (domL !== null) {
            return domL ? domL : _scOptLangBase(window.__speech_coach_detected_lang);
        }
        if (window.__speech_coach_stt_lang) return _scOptLangBase(window.__speech_coach_stt_lang);
        return _scOptLangBase(window.__speech_coach_detected_lang);
    };

    const _scGetLangLabel = (code) => {
        const c = _scOptLangBase(code);
        if (!c) return "Auto";
        const known = window.__speech_coach_target_languages.find(l => l.code === c);
        if (known) return known.name;
        if (typeof document !== "undefined") {
            const sel = document.querySelector('[data-testid="call-stt-language"]');
            if (sel && sel.options) {
                for (const op of sel.options) {
                    if (_scLangBase(op.value) === c && String(op.textContent || "").trim()) {
                        return String(op.textContent).trim();
                    }
                }
            }
        }
        return c.toUpperCase();
    };

    window.__owuiGetCoachTtsLanguage = function() {
        if (localStorage.getItem("speech_coach_enabled") !== "true") return null;
        const eff = _scGetEffectiveLang();
        return eff || null;
    };

    window.__owuiSyncCoachLangFromStt = function(sttLang) {
        const raw = String(sttLang ?? "").trim().toLowerCase();
        const isAuto = !raw || raw === "auto" || raw === "detect" || raw === "automatic";
        if (isAuto) {
            const wasFixed = window.__speech_coach_stt_mode !== "auto" || Boolean(window.__speech_coach_stt_lang);
            window.__speech_coach_stt_mode = "auto";
            window.__speech_coach_stt_lang = "";
            if (wasFixed) {
                window.__speech_coach_detected_lang = "";
                window.__last_speech_coach_analysis = null;
                if (localStorage.getItem("speech_coach_enabled") === "true") {
                    window.__renderSpeechCoachLivePill?.();
                }
            }
            return wasFixed;
        }
        const base = _scLangBase(raw);
        const prev = window.__speech_coach_stt_lang || "";
        const prevMode = window.__speech_coach_stt_mode || "";
        window.__speech_coach_stt_mode = "fixed";
        window.__speech_coach_stt_lang = base;
        window.__speech_coach_detected_lang = "";
        localStorage.setItem("speech_coach_target_lang", base);
        if (prev !== base || prevMode !== "fixed") {
            const sents = window.__speech_coach_practice_sentences[base] || window.__speech_coach_practice_sentences.en;
            localStorage.setItem("speech_coach_practice_target", sents[0]);
            window.__speech_coach_target_source = "preset";
            window.__last_speech_coach_analysis = null;
            if (localStorage.getItem("speech_coach_enabled") === "true") {
                window.__renderSpeechCoachLivePill?.();
            }
            return true;
        }
        return false;
    };

    window.__resetSpeechCoachSessionStats = function() {
        window.__speech_coach_session_stats = {
            turns: 0,
            totalWpm: 0,
            totalFillers: 0,
            totalPauses: 0,
            totalSpeechSec: 0,
            lastLang: ""
        };
        window.__last_speech_coach_analysis = null;
        window.__renderSpeechCoachLivePill?.();
    };

    window.__cleanupSpeechCoachUI = function() {
        window.__owuiPendingCoachTelemetry = null;
        const container = document.getElementById("speech-coach-live-container");
        if (container) container.remove();
    };

    const _scHasRetryCue = (raw) => {
        return /(?:^|\n)\s*(?:\*\*|__)?retry\s+(?:practice\s+)?(?:sentence|phrase)(?:\*\*|__)?\s*[:\-—]|try\s+(?:the\s+|this\s+|that\s+|it\s+)?(?:sentence|phrase)?\s*again|repeat\s+(?:the\s+)?same\s+(?:sentence|phrase)|फिर से बोल|दोहराएं|फेरि\s+भन्नुहोस्|दोहोर्याउनुहोस्|inténtalo\s+de\s+nuevo|intenta\s+(?:la\s+frase\s+)?de\s+nuevo|réessaie|essayez\s+encore|noch\s+einmal|riprova|tente\s+novamente|попробуйте\s+снова|повтори\s+ещё\s+раз|再试一次|حاول\s+مرة\s+أخرى|もう一度|다시\s+말해/i.test(String(raw ?? ""));
    };

    window.__owuiExtractNextPracticeSentence = function(assistantText, previousTarget, spokenText, targetLang) {
        const raw = String(assistantText ?? "").trim();
        if (!raw) return null;
        const prevNorm = _scNorm(previousTarget);
        const spokenNorm = _scNorm(spokenText);
        const isCompactScript = ["ja", "zh", "ko", "hi", "ne", "ar", "ru"].includes(_scLangBase(targetLang));

        const isPlausible = (cand) => {
            const clean = String(cand ?? "")
                .replace(/^[*_`>\-\s]+|[*_`]+$/g, "")
                .replace(/^["“«「『]+|["”»」』]+$/g, "")
                .trim();
            if (!clean || clean.length < 4 || clean.length > 240) return null;
            const norm = _scNorm(clean);
            if (!norm || norm === prevNorm || norm === spokenNorm) return null;
            if (/^(none|n\/a|practice mode|next sentence|new sentence|retry sentence)$/i.test(norm)) return null;
            const wordCnt = clean.split(/\s+/).filter(Boolean).length;
            if (!isCompactScript && wordCnt < 3) return null;
            if (isCompactScript && clean.length < 4) return null;
            return clean;
        };

        const cuePrefix = "(?:(?:next|new)\\s+(?:practice\\s+)?(?:sentence|phrase)|try\\s+saying|now\\s+(?:try|say|repeat|pronounce)|repeat\\s+after\\s+me|your\\s+(?:next|new)\\s+(?:practice\\s+)?(?:sentence|phrase)\\s+is|practice\\s+(?:this|sentence|phrase)|say\\s+this|अगला\\s+वाक्य|नया\\s+वाक्य|अर्को\\s+वाक्य|नयाँ\\s+वाक्य|siguiente\\s+frase|nueva\\s+(?:frase|oración)|phrase\\s+suivante|nouvelle\\s+phrase|nächster\\s+satz|neuer\\s+satz|prossima\\s+frase|nuova\\s+frase|próxima\\s+frase|nova\\s+frase|следующее\\s+предложение|новая\\s+фраза|下一句|الجملة\\s+التالية|次の文|다음\\s+문장)";

        // 1. Explicit labeled cue with quotes
        const cueQuotedRe = new RegExp(`${cuePrefix}\\s*[:：\\-—]?\\s*["“«「『]([^"”»」』\\n]{3,240})["”»」』]`, "gi");
        let match;
        let lastCueQuoted = null;
        while ((match = cueQuotedRe.exec(raw)) !== null) {
            const ok = isPlausible(match[1]);
            if (ok) lastCueQuoted = ok;
        }
        if (lastCueQuoted) return lastCueQuoted;

        // 2. Explicit labeled cue (on its own line or inline after punctuation/whitespace, with or without quotes)
        const cueLineRe = new RegExp(`(?:^|[\\n\\s.!?。？！।॥])(?:\\*\\*|__)?${cuePrefix}(?:\\*\\*|__)?\\s*[:：\\-—]\\s*([^\\n]{4,240})`, "gi");
        let lastCueLine = null;
        while ((match = cueLineRe.exec(raw)) !== null) {
            const ok = isPlausible(match[1]);
            if (ok) lastCueLine = ok;
        }
        if (lastCueLine) return lastCueLine;

        // Do not fall back to arbitrary quoted text when the reply asks the user to retry.
        if (_scHasRetryCue(raw)) return null;

        // 3. Quoted phrase fallback (excluding single flagged words, previous target, and spoken text)
        const quoteRe = /["“«「『]([^"”»」』\n]{4,240})["”»」』]/g;
        let lastQuote = null;
        while ((match = quoteRe.exec(raw)) !== null) {
            const ok = isPlausible(match[1]);
            if (ok) lastQuote = ok;
        }
        return lastQuote;
    };

    window.__owuiSyncPracticeTargetFromReply = function(assistantText) {
        if (localStorage.getItem("speech_coach_enabled") !== "true") return false;
        const mode = localStorage.getItem("speech_coach_mode") || "interactive";
        if (mode !== "practice") return false;
        const raw = String(assistantText ?? "").trim();
        if (!raw) return false;
        const lastPron = window.__last_speech_coach_analysis?.pronunciation;
        const lastAcc = lastPron?.accuracy_score != null ? Number(lastPron.accuracy_score) : null;
        if (_scHasRetryCue(raw) && (lastAcc === null || lastAcc < 0.80)) return false;

        const targetLang = _scGetEffectiveLang() || _scLangBase(localStorage.getItem("speech_coach_target_lang") || "en");
        const defaultSents = window.__speech_coach_practice_sentences[targetLang] || window.__speech_coach_practice_sentences.en;
        const prevTarget = localStorage.getItem("speech_coach_practice_target") || defaultSents[0];
        const spokenText = window.__last_speech_coach_analysis?.transcript || "";
        const nextSent = window.__owuiExtractNextPracticeSentence(raw, prevTarget, spokenText, targetLang);
        if (!nextSent || _scNorm(nextSent) === _scNorm(prevTarget)) return false;
        if (lastAcc !== null && lastAcc < 0.80) {
            const explicitNextCue = /(?:^|\n|\s|[.!?。？！।॥])(?:(?:next|new)\s+(?:practice\s+)?(?:sentence|phrase)|अगला\s+वाक्य|नया\s+वाक्य|siguiente\s+frase|phrase\s+suivante|nächster\s+satz|prossima\s+frase|próxima\s+frase|следующее\s+предложение|下一句|الجملة\s+التالية|次の文|다음\s+문장)\s*[:：\-—]/i.test(raw);
            if (!explicitNextCue || _scHasRetryCue(raw)) return false;
        }
        localStorage.setItem("speech_coach_practice_target", nextSent);
        window.__speech_coach_target_source = "coach";
        window.__renderSpeechCoachLivePill?.();
        return true;
    };

    window.__initSpeechCoachUI = function() {
        if (document.querySelector(".bridge-call")) return;
        const overlay = document.querySelector(".max-w-lg.w-full");
        if (!overlay) return;
        let coachContainer = document.getElementById("speech-coach-live-container");
        if (!coachContainer) {
            coachContainer = document.createElement("div");
            coachContainer.id = "speech-coach-live-container";
            coachContainer.className = "flex flex-col items-center gap-2 w-full px-4 mb-2 z-20 shrink-0 max-h-[36vh] overflow-y-auto";
            const bottomBar = overlay.lastElementChild;
            if (bottomBar) {
                overlay.insertBefore(coachContainer, bottomBar);
            } else {
                overlay.appendChild(coachContainer);
            }
        }
        const initStt = _scReadSttDomLang();
        if (initStt !== null) {
            window.__owuiSyncCoachLangFromStt?.(initStt);
        }
        window.__renderSpeechCoachLivePill();
    };

    window.__renderSpeechCoachLivePill = function() {
        const container = document.getElementById("speech-coach-live-container");
        if (!container) return;
        const enabled = localStorage.getItem("speech_coach_enabled") === "true";
        const mode = localStorage.getItem("speech_coach_mode") || "interactive";
        const domSttLang = _scReadSttDomLang();
        const isAuto = domSttLang !== null ? (domSttLang === "") : _scIsAutoMode();
        const effLang = domSttLang ? domSttLang : (isAuto ? _scOptLangBase(window.__speech_coach_detected_lang) : _scOptLangBase(window.__speech_coach_stt_lang));
        const targetLang = effLang || "en";
        const ui = _scUi(targetLang);
        const defaultSents = window.__speech_coach_practice_sentences[targetLang] || window.__speech_coach_practice_sentences.en;
        const refText = localStorage.getItem("speech_coach_practice_target") || defaultSents[0];
        const langDisplay = isAuto
            ? (effLang ? `Auto · ${_scGetLangLabel(effLang)}` : "Auto")
            : _scGetLangLabel(effLang);
        const langObj = { name: langDisplay };

        const th = (() => {
            const dk = typeof document !== "undefined" && Boolean(
                document.documentElement?.classList?.contains("dark") || document.body?.classList?.contains("dark")
            );
            return {
                dk,
                neutralPill: dk ? "background-color:#1f2937;color:#f3f4f6;border-color:#374151;" : "background-color:#f3f4f6;color:#111827;border-color:#d1d5db;",
                modes: {
                    passive: dk ? "background-color:#1e3a8a;color:#dbeafe;border-color:#3b82f6;" : "background-color:#dbeafe;color:#1e3a8a;border-color:#93c5fd;",
                    interactive: dk ? "background-color:#064e3b;color:#d1fae5;border-color:#10b981;" : "background-color:#d1fae5;color:#065f46;border-color:#6ee7b7;",
                    practice: dk ? "background-color:#78350f;color:#fef3c7;border-color:#f59e0b;" : "background-color:#fef3c7;color:#78350f;border-color:#fcd34d;",
                },
                cards: {
                    practice: dk ? "background-color:rgba(120,53,15,0.55);border-color:rgba(245,158,11,0.45);color:#fef3c7;" : "background-color:#fffbeb;border-color:#fcd34d;color:#78350f;",
                    interactive: dk ? "background-color:rgba(6,78,59,0.55);border-color:rgba(16,185,129,0.45);color:#d1fae5;" : "background-color:#ecfdf5;border-color:#6ee7b7;color:#064e3b;",
                    passive: dk ? "background-color:rgba(30,58,138,0.55);border-color:rgba(59,130,246,0.45);color:#dbeafe;" : "background-color:#eff6ff;border-color:#93c5fd;color:#1e3a8a;",
                },
                headers: {
                    practice: dk ? "color:#fcd34d;" : "color:#b45309;",
                    interactive: dk ? "color:#6ee7b7;" : "color:#047857;",
                    passive: dk ? "color:#93c5fd;" : "color:#1d4ed8;",
                },
                refText: dk ? "color:#f9fafb;" : "color:#111827;",
                bodyText: dk ? "color:#e5e7eb;" : "color:#1f2937;",
                mutedText: dk ? "color:#9ca3af;" : "color:#4b5563;",
                nextBtn: dk ? "background-color:#374151;color:#f3f4f6;border-color:#4b5563;" : "background-color:#e5e7eb;color:#111827;border-color:#d1d5db;",
                badge: dk ? "background-color:rgba(16,185,129,0.22);color:#a7f3d0;" : "background-color:rgba(16,185,129,0.16);color:#065f46;",
            };
        })();

        if (!enabled) {
            container.innerHTML = `
                <div class="flex items-center gap-2">
                    <button type="button" id="speech-coach-toggle-btn"
                        style="${th.neutralPill}"
                        class="px-3 py-1.5 text-xs rounded-full transition flex items-center gap-1.5 border shadow-sm cursor-pointer">
                        <span>🎓</span>
                        <span>${_scEsc(ui.speechCoach)}: <strong style="color:inherit;">${_scEsc(ui.off)}</strong></span>
                    </button>
                </div>
            `;
        } else {
            const currentInlineStyle = th.modes[mode] || th.modes.interactive;
            const modeNames = { passive: ui.passive, interactive: ui.interactive, practice: ui.practice };
            const coachBadge = window.__speech_coach_target_source === "coach"
                ? `<span style="${th.badge}" class="ml-1.5 px-1.5 py-0.5 text-[10px] rounded-full font-semibold">${_scEsc(ui.updatedByCoach)}</span>`
                : "";

            let modeBodyHtml = "";
            if (mode === "practice") {
                modeBodyHtml = `
                    <div style="${th.cards.practice}" class="w-full border rounded-xl p-2.5 text-center mt-1">
                        <div style="${th.headers.practice}" class="text-[11px] font-medium">${_scEsc(ui.targetPhrase)} (${_scEsc(langObj.name)}):${coachBadge}</div>
                        <div style="${th.refText}" class="text-sm font-semibold mt-0.5" data-testid="speech-coach-target-phrase">"${_scEsc(refText)}"</div>
                        <div class="flex items-center justify-center gap-2 mt-2">
                            <button type="button" id="speech-coach-listen-btn" style="background-color:#d97706;color:#ffffff;" class="px-2.5 py-1 text-xs rounded-lg font-medium hover:opacity-90 transition flex items-center gap-1 cursor-pointer">
                                <span>🔊</span> <span>${_scEsc(ui.listenExample)}</span>
                            </button>
                            <button type="button" id="speech-coach-next-btn" style="${th.nextBtn}" class="px-2.5 py-1 text-xs rounded-lg border transition cursor-pointer">
                                <span>${_scEsc(ui.nextPhrase)}</span>
                            </button>
                        </div>
                        <div id="speech-coach-feedback-box" class="mt-2 text-xs text-left hidden"></div>
                    </div>
                `;
            } else if (mode === "interactive") {
                modeBodyHtml = `
                    <div style="${th.cards.interactive}" class="w-full border rounded-xl p-2 text-left mt-1">
                        <div style="${th.headers.interactive}" class="flex items-center justify-between text-[11px] font-medium">
                            <span>${_scEsc(ui.interactiveCoach)} (${_scEsc(langObj.name)})</span>
                            <span style="opacity:0.85;">${_scEsc(ui.liveFluency)}</span>
                        </div>
                        <div id="speech-coach-feedback-box" style="${th.bodyText}" class="mt-1.5 text-xs">
                            <span class="text-[11px]" style="opacity:0.85;">${_scEsc(ui.interactiveHint)}</span>
                        </div>
                    </div>
                `;
            } else {
                modeBodyHtml = `
                    <div style="${th.cards.passive}" class="w-full border rounded-xl p-2 text-left mt-1">
                        <div style="${th.headers.passive}" class="flex items-center justify-between text-[11px] font-medium">
                            <span>${_scEsc(ui.passiveMetrics)} (${_scEsc(langObj.name)})</span>
                            <button type="button" id="speech-coach-reset-stats-btn" style="color:inherit;" class="text-[10px] underline opacity-85 hover:opacity-100 cursor-pointer">${_scEsc(ui.reset)}</button>
                        </div>
                        <div id="speech-coach-feedback-box" style="${th.bodyText}" class="mt-1.5 text-xs">
                            <span class="text-[11px]" style="opacity:0.85;">${_scEsc(ui.passiveHint)}</span>
                        </div>
                    </div>
                `;
            }

            container.innerHTML = `
                <div class="flex flex-col items-center gap-1.5 w-full">
                    <div class="flex items-center gap-1.5 flex-wrap justify-center">
                        <button type="button" id="speech-coach-toggle-btn"
                            style="${currentInlineStyle}"
                            class="px-3 py-1.5 text-xs rounded-full border font-medium flex items-center gap-1.5 transition shadow-sm cursor-pointer">
                            <span>🎓</span>
                            <span>${_scEsc(ui.coach)}: <strong>${_scEsc(modeNames[mode] || mode)}</strong></span>
                        </button>
                        <span id="speech-coach-lang-btn" title="${_scEsc(isAuto ? 'Follows STT language (Auto / detected)' : 'Follows STT language')}"
                            style="${th.neutralPill}"
                            class="px-2.5 py-1.5 text-xs rounded-full border flex items-center gap-1 select-none">
                            <span>🌐</span>
                            <span>${_scEsc(langObj.name)}</span>
                        </span>
                        <button type="button" id="speech-coach-mode-btn"
                            style="${th.neutralPill}"
                            class="px-2.5 py-1.5 text-xs rounded-full border transition cursor-pointer">
                            <span>⚙️ ${_scEsc(ui.switchMode)}</span>
                        </button>
                    </div>
                    ${modeBodyHtml}
                </div>
            `;
        }

        const toggleBtn = document.getElementById("speech-coach-toggle-btn");
        if (toggleBtn) {
            toggleBtn.onclick = function() {
                const nowEnabled = localStorage.getItem("speech_coach_enabled") === "true";
                const enabling = !nowEnabled;
                localStorage.setItem("speech_coach_enabled", enabling ? "true" : "false");
                if (!enabling) {
                    window.__owuiPendingCoachTelemetry = null;
                } else {
                    const sttVal = _scReadSttDomLang();
                    window.__owuiSyncCoachLangFromStt?.(sttVal || "");
                }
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
                window.__owuiPendingCoachTelemetry = null;
                window.__renderSpeechCoachLivePill();
            };
        }
        const nextBtn = document.getElementById("speech-coach-next-btn");
        if (nextBtn) {
            nextBtn.onclick = function() {
                const currLang = _scGetEffectiveLang() || "en";
                const sents = window.__speech_coach_practice_sentences[currLang] || window.__speech_coach_practice_sentences.en;
                const currSent = localStorage.getItem("speech_coach_practice_target") || sents[0];
                const nextSent = sents[(sents.indexOf(currSent) + 1) % sents.length];
                localStorage.setItem("speech_coach_practice_target", nextSent);
                window.__speech_coach_target_source = "preset";
                window.__last_speech_coach_analysis = null;
                window.__renderSpeechCoachLivePill();
            };
        }
        const resetStatsBtn = document.getElementById("speech-coach-reset-stats-btn");
        if (resetStatsBtn) {
            resetStatsBtn.onclick = function() {
                window.__resetSpeechCoachSessionStats?.();
            };
        }
        const listenBtn = document.getElementById("speech-coach-listen-btn");
        if (listenBtn) {
            listenBtn.onclick = async function() {
                listenBtn.disabled = true;
                const tLang = _scGetEffectiveLang() || "en";
                const lUi = _scUi(tLang);
                listenBtn.innerHTML = `<span>⏳</span> <span>${_scEsc(lUi.playing)}</span>`;
                const defaultSents = window.__speech_coach_practice_sentences[tLang] || window.__speech_coach_practice_sentences.en;
                const tText = localStorage.getItem("speech_coach_practice_target") || defaultSents[0];
                try {
                    const activeTts = (typeof window.__owuiGetActiveTtsConfig === "function" ? window.__owuiGetActiveTtsConfig() : null) || {};
                    const ttsLang = String(activeTts.language || tLang || "").trim();
                    const ttsPayload = {
                        input: tText,
                        model: activeTts.model || "tts-1",
                        ...(activeTts.engine ? { engine: activeTts.engine } : {}),
                        ...(ttsLang ? { language: ttsLang } : {}),
                        ...(ttsLang && activeTts.enforce_language ? { enforce_language: true } : {}),
                        voice: activeTts.voice || "alloy"
                    };
                    const resp = await fetch("/api/v1/audio/speech", {
                        method: "POST",
                        headers: { "Content-Type": "application/json", "Authorization": "Bearer " + localStorage.token },
                        body: JSON.stringify(ttsPayload)
                    });
                    if (resp.ok) {
                        const blob = await resp.blob();
                        const objUrl = URL.createObjectURL(blob);
                        const audio = new Audio(objUrl);
                        const resetBtn = () => {
                            URL.revokeObjectURL(objUrl);
                            listenBtn.disabled = false;
                            listenBtn.innerHTML = `<span>🔊</span> <span>${_scEsc(lUi.listenExample)}</span>`;
                        };
                        audio.onended = resetBtn;
                        audio.onerror = resetBtn;
                        await audio.play();
                    } else {
                        listenBtn.disabled = false;
                        listenBtn.innerHTML = `<span>🔊</span> <span>${_scEsc(lUi.listenExample)}</span>`;
                    }
                } catch (e) {
                    console.error("Speech playback error:", e);
                    listenBtn.disabled = false;
                    listenBtn.innerHTML = `<span>🔊</span> <span>${_scEsc(lUi.listenExample)}</span>`;
                }
            };
        }

        if (enabled && window.__last_speech_coach_analysis) {
            window.__updateSpeechCoachUI(window.__last_speech_coach_analysis);
        }
    };

    window.__updateSpeechCoachUI = function(analysis) {
        const box = document.getElementById("speech-coach-feedback-box");
        if (!box || !analysis) return;
        const mode = localStorage.getItem("speech_coach_mode") || "interactive";
        const targetLang = _scLangBase(analysis.language?.effective || localStorage.getItem("speech_coach_target_lang") || "en");
        const ui = _scUi(targetLang);
        const metrics = analysis.metrics || {};
        const wpm = Math.round(Number(metrics.speech_rate_wpm || 0));
        const pauses = Number(metrics.pause_count || 0);
        const fillers = Array.isArray(metrics.filler_words)
            ? metrics.filler_words.length
            : (Array.isArray(analysis.fluency?.filler_words) ? analysis.fluency.filler_words.length : 0);

        const dk = typeof document !== "undefined" && Boolean(
            document.documentElement?.classList?.contains("dark") || document.body?.classList?.contains("dark")
        );
        const fbStyle = dk
            ? "background-color:rgba(17,24,39,0.92);color:#f3f4f6;border-color:#374151;"
            : "background-color:rgba(255,255,255,0.96);color:#111827;border-color:#d1d5db;";
        const mutedStyle = dk ? "color:#9ca3af;" : "color:#4b5563;";

        if (mode === "practice") {
            const pron = analysis.pronunciation || {};
            const acc = pron.accuracy_score != null ? Math.round(pron.accuracy_score * 100) : 100;
            const flagged = Array.isArray(pron.flagged_words) ? pron.flagged_words : [];
            const wordAnalysis = Array.isArray(pron.word_analysis) ? pron.word_analysis : [];
            const focusItems = wordAnalysis.length
                ? wordAnalysis
                    .filter(w => w && (w.status === "mispronounced" || w.status === "omitted"))
                    .slice(0, 4)
                    .map(w => w.status === "omitted"
                        ? `${w.word} (${ui.missed})`
                        : (w.recognized_as && w.recognized_as !== w.word ? `${w.word} → "${w.recognized_as}"` : w.word))
                : flagged.slice(0, 4);
            const tips = Array.isArray(pron.phonetic_tips) ? pron.phonetic_tips : [];
            const sug = Array.isArray(analysis.practice_suggestions) ? analysis.practice_suggestions : [];
            const tipText = (tips.length > 0 && tips[0]?.tip) ? tips[0].tip : (sug[0] || "");
            const focusStyle = dk ? "color:#fcd34d;" : "color:#92400e;";
            const tipStyle = dk ? "color:#fde68a;" : "color:#78350f;";
            const accStyle = acc >= 80
                ? (dk ? "color:#34d399;" : "color:#047857;")
                : (dk ? "color:#fbbf24;" : "color:#b45309;");
            const flaggedHtml = focusItems.length
                ? `<div style="${focusStyle}" class="mt-1 text-[11px]"><strong>${_scEsc(ui.focusWords)}:</strong> ${_scEsc(focusItems.join(", "))}</div>`
                : "";
            const tipsHtml = tipText
                ? `<div style="${tipStyle}" class="mt-1 text-[11px]"><strong>${_scEsc(ui.tip)}:</strong> ${_scEsc(tipText)}</div>`
                : "";

            box.setAttribute?.("style", fbStyle);
            box.className = "mt-2 p-2 border rounded-lg text-xs text-left block";
            box.innerHTML = `
                <div class="flex items-center justify-between font-semibold">
                    <span style="${accStyle}">${_scEsc(ui.accuracy)}: ${acc}%</span>
                    <span style="${mutedStyle}">${wpm} WPM</span>
                </div>
                ${flaggedHtml}
                ${tipsHtml}
            `;
            return;
        }

        if (mode === "interactive") {
            const fluencyKey = String(analysis.fluency?.rating || "good");
            const fluencyDisplay = analysis.fluency?.localized_rating || ui.ratings?.[fluencyKey] || fluencyKey;
            const obs = Array.isArray(analysis.fluency?.observations) ? analysis.fluency.observations : [];
            const fb = Array.isArray(analysis.feedback) ? analysis.feedback : [];
            const note = fb[0] || obs[0] || ui.keepSpeaking;
            const badgeStyle = fluencyKey === "fluent"
                ? (dk ? "color:#34d399;" : "color:#047857;")
                : (fluencyKey === "good" ? (dk ? "color:#60a5fa;" : "color:#1d4ed8;") : (dk ? "color:#fbbf24;" : "color:#b45309;"));
            const noteStyle = dk ? "color:#e5e7eb;" : "color:#1f2937;";

            box.setAttribute?.("style", fbStyle);
            box.className = "mt-1.5 p-2 border rounded-lg text-xs text-left block";
            box.innerHTML = `
                <div class="flex items-center justify-between gap-2 font-semibold flex-wrap">
                    <span style="${badgeStyle}">${_scEsc(ui.fluency)}: ${_scEsc(fluencyDisplay)}</span>
                    <span style="${mutedStyle}" class="text-[11px]">${wpm} WPM · ${fillers} ${_scEsc(ui.fillers)} · ${pauses} ${_scEsc(ui.pauses)}</span>
                </div>
                <div style="${noteStyle}" class="mt-1 text-[11px]">${_scEsc(note)}</div>
            `;
            return;
        }

        // Passive mode
        const detLang = String(analysis.language?.detected || "auto").toUpperCase();
        const stats = window.__speech_coach_session_stats || { turns: 0, totalWpm: 0, totalFillers: 0, totalPauses: 0 };
        const avgWpm = stats.turns > 0 ? Math.round(stats.totalWpm / stats.turns) : wpm;
        const passHeadStyle = dk ? "color:#60a5fa;" : "color:#1d4ed8;";
        const passBodyStyle = dk ? "color:#d1d5db;" : "color:#374151;";

        box.setAttribute?.("style", fbStyle);
        box.className = "mt-1.5 p-2 border rounded-lg text-xs text-left block";
        box.innerHTML = `
            <div class="flex items-center justify-between gap-2 font-semibold flex-wrap">
                <span style="${passHeadStyle}">${wpm} WPM (${_scEsc(detLang)})</span>
                <span style="${mutedStyle}" class="text-[11px]">${pauses} ${_scEsc(ui.pauses)} · ${fillers} ${_scEsc(ui.fillers)}</span>
            </div>
            <div style="${passBodyStyle}" class="mt-1 text-[11px]">
                ${_scEsc(ui.session)} (${stats.turns} ${_scEsc(stats.turns === 1 ? ui.turn : ui.turns)}): ${_scEsc(ui.avg)} ${avgWpm} WPM · ${stats.totalFillers} ${_scEsc(ui.fillers)} · ${stats.totalPauses} ${_scEsc(ui.pauses)}
            </div>
        `;
    };

    window.__owuiTranscribeCoach = async function(token, file, language, enforceLanguage, sttModel) {
        const coachMode = localStorage.getItem("speech_coach_mode") || "interactive";
        const rawL = String(language || "").trim().toLowerCase();
        const effLang = (rawL && rawL !== "auto" && rawL !== "detect" && rawL !== "automatic") ? _scLangBase(rawL) : "";
        const targetLang = effLang || _scLangBase(window.__speech_coach_detected_lang || "") || "en";
        const defaultSents = window.__speech_coach_practice_sentences[targetLang] || window.__speech_coach_practice_sentences.en;
        const refText = localStorage.getItem("speech_coach_practice_target") || defaultSents[0];
        const fd = new FormData();
        fd.append("file", file);
        if (effLang) fd.append("language", effLang);
        if (effLang && enforceLanguage) fd.append("enforce_language", "true");
        if (sttModel && String(sttModel).trim()) fd.append("stt_model", String(sttModel).trim());
        fd.append("speech_coach", "true");
        fd.append("speech_coach_mode", coachMode);
        if (effLang) {
            fd.append("target_language", effLang);
        }
        if (coachMode === "practice" && refText) {
            fd.append("reference_text", refText);
        }
        const _vsid = typeof window.__owuiGetActiveStdVoiceSessionId === "function" ? String(window.__owuiGetActiveStdVoiceSessionId() || "").trim() : "";
        if (_vsid) fd.append("voice_session_id", _vsid);
        const ctrl = new AbortController();
        const tid = setTimeout(() => ctrl.abort(new Error("Speech Coach STT timed out after 35s")), 35000);
        try {
            const resp = await fetch("/api/v1/audio/transcriptions", {
                method: "POST",
                headers: { Accept: "application/json", authorization: `Bearer ${token}`, ...(_vsid ? { "X-Voice-Session-ID": _vsid, "X-Voice-Mode": "true" } : {}) },
                body: fd,
                signal: ctrl.signal,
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
        } finally {
            clearTimeout(tid);
        }
    };

    window.__owuiConsumeCoachConfig = function() {
        if (localStorage.getItem("speech_coach_enabled") !== "true") {
            window.__owuiPendingCoachTelemetry = null;
            return null;
        }
        const mode = localStorage.getItem("speech_coach_mode") || "interactive";
        const targetLang = _scGetEffectiveLang() || _scLangBase(localStorage.getItem("speech_coach_target_lang") || "en");
        const pending = window.__owuiPendingCoachTelemetry;
        window.__owuiPendingCoachTelemetry = null;
        if (mode === "passive") {
            return { enabled: true, mode: "passive", target_language: targetLang, telemetry: null };
        }
        const freshTelemetry = (pending && (Date.now() - Number(pending.ts || 0) < 30000)) ? pending.telemetry : null;
        return {
            enabled: true,
            mode,
            target_language: targetLang,
            telemetry: freshTelemetry
        };
    };

    window.__owuiFormatCoachPrompt = function(result) {
        if (!result || !result.text) return "";
        const isCoach = localStorage.getItem("speech_coach_enabled") === "true";
        if (!isCoach || !result.speech_analysis) return result.text;

        const coachMode = localStorage.getItem("speech_coach_mode") || "interactive";
        const sa = result.speech_analysis;
        const detRaw = sa.language?.detected || sa.language?.effective || result.language || "";
        const detLang = (detRaw && String(detRaw).trim().toLowerCase() !== "auto") ? _scLangBase(detRaw) : "";
        if (_scIsAutoMode() && detLang) {
            const prevDet = _scLangBase(window.__speech_coach_detected_lang || "");
            window.__speech_coach_detected_lang = detLang;
            localStorage.setItem("speech_coach_target_lang", detLang);
            if (prevDet !== detLang && window.__speech_coach_target_source !== "coach") {
                const detSents = window.__speech_coach_practice_sentences[detLang] || window.__speech_coach_practice_sentences.en;
                localStorage.setItem("speech_coach_practice_target", detSents[0]);
            }
            window.__renderSpeechCoachLivePill?.();
        }
        const targetLang = _scGetEffectiveLang() || detLang || _scLangBase(localStorage.getItem("speech_coach_target_lang") || "en");
        const defaultSents = window.__speech_coach_practice_sentences[targetLang] || window.__speech_coach_practice_sentences.en;
        const refText = localStorage.getItem("speech_coach_practice_target") || defaultSents[0];
        const scoredTarget = sa.target_sentence || refText;
        const metrics = sa.metrics || {};
        const fluency = sa.fluency || {};
        const pron = sa.pronunciation || {};
        const wpm = Math.round(Number(metrics.speech_rate_wpm || 0));
        const fillersArr = Array.isArray(metrics.filler_words)
            ? metrics.filler_words
            : (Array.isArray(fluency.filler_words) ? fluency.filler_words : []);
        const pauseCount = Number(metrics.pause_count || 0);
        const longPauseCount = Number(metrics.long_pause_count || 0);

        const stats = window.__speech_coach_session_stats || (window.__speech_coach_session_stats = {
            turns: 0, totalWpm: 0, totalFillers: 0, totalPauses: 0, totalSpeechSec: 0, lastLang: ""
        });
        stats.turns += 1;
        stats.totalWpm += wpm;
        stats.totalFillers += fillersArr.length;
        stats.totalPauses += pauseCount;
        stats.totalSpeechSec += Number(metrics.speech_duration_seconds || 0);
        stats.lastLang = sa.language?.detected || targetLang;

        window.__last_speech_coach_analysis = sa;
        window.__updateSpeechCoachUI?.(sa);

        if (coachMode === "passive") {
            window.__owuiPendingCoachTelemetry = null;
            return result.text;
        }

        if (coachMode === "practice") {
            const accPct = pron.accuracy_score != null ? Math.round(pron.accuracy_score * 100) : 100;
            const flaggedWords = Array.isArray(pron.flagged_words) ? pron.flagged_words : [];
            const wordAnalysis = Array.isArray(pron.word_analysis) ? pron.word_analysis : [];
            const wordDetails = wordAnalysis
                .filter(w => w && (w.status === "mispronounced" || w.status === "omitted"))
                .slice(0, 6)
                .map(w => w.status === "omitted"
                    ? `${w.word} (omitted)`
                    : (w.recognized_as && w.recognized_as !== w.word ? `${w.word} (heard "${w.recognized_as}")` : w.word))
                .join(", ");
            const phoneticTips = Array.isArray(pron.phonetic_tips)
                ? pron.phonetic_tips.map(t => `${t.word}: ${t.tip}`)
                : [];
            window.__owuiPendingCoachTelemetry = {
                ts: Date.now(),
                telemetry: {
                    mode: "practice",
                    target_language: targetLang,
                    detected_language: sa.language?.detected || "auto",
                    reference_text: scoredTarget,
                    spoken_text: result.text,
                    accuracy_pct: accPct,
                    wpm,
                    flagged_words: flaggedWords,
                    word_details: wordDetails,
                    phonetic_tips: phoneticTips
                }
            };
            return result.text;
        }

        // Interactive mode: keep saved user message clean, attach rich telemetry for middleware system prompt
        window.__owuiPendingCoachTelemetry = {
            ts: Date.now(),
            telemetry: {
                mode: "interactive",
                target_language: targetLang,
                detected_language: sa.language?.detected || "auto",
                wpm,
                rate_category: metrics.rate_category || "optimal",
                fluency_rating: fluency.rating || "good",
                filler_words: fillersArr,
                pause_count: pauseCount,
                long_pause_count: longPauseCount,
                clarity_score: metrics.clarity_score,
                observations: Array.isArray(fluency.observations) ? fluency.observations : [],
                feedback: Array.isArray(sa.feedback) ? sa.feedback : []
            }
        };
        return result.text;
    };

    window.__owuiSyncCoachOverlayState = function() {
        const overlay = document.querySelector(".max-w-lg.w-full");
        const isBridge = Boolean(document.querySelector(".bridge-call"));
        if (overlay && !isBridge && !document.getElementById("speech-coach-live-container")) {
            window.__initSpeechCoachUI();
        } else if ((!overlay || isBridge) && document.getElementById("speech-coach-live-container")) {
            window.__cleanupSpeechCoachUI();
        }
    };
}"""


def _replace_once(content: str, target: str, replacement: str, label: str) -> str:
    cnt = content.count(target)
    if cnt != 1:
        raise RuntimeError(f"Expected 1 match for {label!r}, found {cnt}")
    return content.replace(target, replacement, 1)


def apply_speech_coach_v2_patch(content: str) -> str:
    if PATCH_MARKER in content:
        v1_start = content.index(V1_MARKER)
        end_anchor = V2_RUNTIME_END_ANCHOR if V2_RUNTIME_END_ANCHOR in content[v1_start:] else V1_RUNTIME_END_ANCHOR
        v1_end_idx = content.index(end_anchor, v1_start) + len(end_anchor)
        if content[v1_start:v1_end_idx] == SPEECH_COACH_V2_RUNTIME_JS:
            return content
        return content[:v1_start] + SPEECH_COACH_V2_RUNTIME_JS + content[v1_end_idx:]

    if V1_MARKER not in content:
        raise RuntimeError("Missing V1 Speech Coach runtime marker in B1EqPYAs.js")

    # 1. Replace V1 Speech Coach runtime block cleanly with V2 (preserving V1 marker)
    v1_start = content.index(V1_MARKER)
    v1_end_idx = content.index(V1_RUNTIME_END_ANCHOR, v1_start) + len(V1_RUNTIME_END_ANCHOR)
    content = content[:v1_start] + SPEECH_COACH_V2_RUNTIME_JS + content[v1_end_idx:]

    # 2. Wire Je (chat:finish) to sync Practice Mode target sentence from completed assistant reply
    old_je = (
        'Je=async vt=>{const{id:xt,chatId:ct}=vt.detail||{};if(ct&&ue()&&ct!==ue())return;'
        'if(xt&&Fe&&xt!==Fe){st[xt]=!0;_syncDbg();return}'
        '_auMatchTurn(xt,ue())&&(_auActiveTurn&&(_auActiveTurn.finishedEarly=!0));'
        'r(_auRes,!1),r(_srvBusy,!1),xt&&(st[xt]=!0),ie=!1,'
        '_ttsLoopActive!==Fe&&!_hasActiveTtsFor(Fe)&&!_auCur()&&(r(fe,!1),r(_hasSpoken,!1)),_syncDbg()},'
    )
    new_je = (
        'Je=async vt=>{const{id:xt,content:ctTxt,chatId:ct}=vt.detail||{};if(ct&&ue()&&ct!==ue())return;'
        'if(xt&&Fe&&xt!==Fe){st[xt]=!0;_syncDbg();return}'
        '_auMatchTurn(xt,ue())&&(_auActiveTurn&&(_auActiveTurn.finishedEarly=!0));'
        'r(_auRes,!1),r(_srvBusy,!1),xt&&(st[xt]=!0),ie=!1,'
        'ctTxt&&window.__owuiSyncPracticeTargetFromReply?.(ctTxt),'
        '_ttsLoopActive!==Fe&&!_hasActiveTtsFor(Fe)&&!_auCur()&&(r(fe,!1),r(_hasSpoken,!1)),_syncDbg()},'
    )
    content = _replace_once(content, old_je, new_je, "G4 Je chat:finish Practice target sync")

    # 3. Clear pending coach telemetry on chat switch inside CallOverlay effect (preserve on initial unsaved->created chat transition)
    old_chat_switch = 'const a0=ue();a0!==_auPrevChat&&(_auPrevChat=a0,_auClr(),r(_auKey,0))'
    new_chat_switch = 'const a0=ue();a0!==_auPrevChat&&(_auPrevChat&&(window.__owuiPendingCoachTelemetry=null),_auPrevChat=a0,_auClr(),r(_auKey,0))'
    content = _replace_once(content, old_chat_switch, new_chat_switch, "G4 clear pending coach telemetry on chat switch")

    # 3b. Event-driven CallOverlay mount/unmount synchronization (replaces 400ms setInterval polling)
    old_d_effect = 'J(()=>d(),()=>{d()||_auClr()}),'
    new_d_effect = 'J(()=>d(),()=>{d()?queueMicrotask(()=>window.__owuiSyncCoachOverlayState?.()):(_auClr(),window.__cleanupSpeechCoachUI?.())}),'
    content = _replace_once(content, old_d_effect, new_d_effect, "G4 d() event-driven Speech Coach mount/cleanup")

    # 4. Attach features.speech_coach in Bm() when Standard CallOverlay is active
    old_bm = (
        'Bm=()=>{let _={};return E()?.features&&(_={voice:L()&&e(tt)==="current"||!!e(_t)?.connected,'
        'image_generation:E()?.features?.enable_image_generation&&(d()?.role==="admin"||d()?.permissions?.features?.image_generation)&&e(ja)?e(Xa)?{model:e(Xa)}:!0:!1,'
        'video_generation:E()?.features?.enable_video_generation&&(d()?.role==="admin"||d()?.permissions?.features?.video_generation)&&e(cr)?e(Fr)?{model:e(Fr)}:!0:!1,'
        'code_interpreter:E()?.features?.enable_code_interpreter&&(d()?.role==="admin"||d()?.permissions?.features?.code_interpreter)?e(ps):!1,'
        'web_search:e(Zs)}),'
    )
    new_bm = (
        'Bm=()=>{let _={};return E()?.features&&(_={voice:L()&&e(tt)==="current"||!!e(_t)?.connected,'
        '...(L()&&e(tt)==="current"&&!e(_t)?.connected&&window.__owuiConsumeCoachConfig?(()=>{const _sc=window.__owuiConsumeCoachConfig();return _sc?{speech_coach:_sc}:{}})():{}),'
        'image_generation:E()?.features?.enable_image_generation&&(d()?.role==="admin"||d()?.permissions?.features?.image_generation)&&e(ja)?e(Xa)?{model:e(Xa)}:!0:!1,'
        'video_generation:E()?.features?.enable_video_generation&&(d()?.role==="admin"||d()?.permissions?.features?.video_generation)&&e(cr)?e(Fr)?{model:e(Fr)}:!0:!1,'
        'code_interpreter:E()?.features?.enable_code_interpreter&&(d()?.role==="admin"||d()?.permissions?.features?.code_interpreter)?e(ps):!1,'
        'web_search:e(Zs)}),'
    )
    content = _replace_once(content, old_bm, new_bm, "Bm() attach features.speech_coach")

    return content


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", type=Path, default=DEFAULT_PATH)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    original = args.path.read_text(encoding="utf-8")
    updated = apply_speech_coach_v2_patch(original)
    if not args.check and updated != original:
        args.path.write_text(updated, encoding="utf-8")
    sha256 = hashlib.sha256(updated.encode("utf-8")).hexdigest()
    print(f"path={args.path}")
    print(f"already_patched={original == updated and PATCH_MARKER in original}")
    print(f"sha256={sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
