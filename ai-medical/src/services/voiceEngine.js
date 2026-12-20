/**
 * Client-side Natural Speech Synthesis & Speech Recognition Engine
 * - Ranks available browser voices to prefer natural/neural/Google/Microsoft voices
 * - Speaks sentence-by-sentence for accurate live sentence highlighting
 * - Supports English, Hindi, Bengali, and 50+ app languages with graceful fallback
 */

const SPEECH_LOCALES = {
  en: "en-IN",
  hi: "hi-IN",
  bn: "bn-IN",
  te: "te-IN",
  ta: "ta-IN",
  mr: "mr-IN",
  gu: "gu-IN",
  kn: "kn-IN",
  ml: "ml-IN",
  pa: "pa-IN",
  or: "or-IN",
  as: "as-IN",
  ur: "ur-PK",
  ne: "ne-NP",
  es: "es-ES",
  fr: "fr-FR",
  de: "de-DE",
  it: "it-IT",
  pt: "pt-BR",
  ru: "ru-RU",
  ar: "ar-SA",
  zh: "zh-CN",
  ja: "ja-JP",
  ko: "ko-KR",
  tr: "tr-TR",
  vi: "vi-VN",
  id: "id-ID",
  th: "th-TH",
  nl: "nl-NL",
  pl: "pl-PL",
  uk: "uk-UA",
  fa: "fa-IR",
  he: "he-IL",
  sw: "sw-KE",
  ro: "ro-RO",
  el: "el-GR",
  cs: "cs-CZ",
  hu: "hu-HU",
  sv: "sv-SE",
  da: "da-DK",
  fi: "fi-FI",
  no: "nb-NO",
};

export function getSpeechLocale(langCode = "en") {
  const clean = (langCode || "en").toLowerCase().trim();
  return SPEECH_LOCALES[clean] || clean;
}

export function splitIntoSentences(text = "") {
  const clean = String(text).replace(/\s+/g, " ").trim();
  if (!clean) return [];
  const parts = clean
    .split(/(?<=[.!?।॥。！？])\s+/)
    .map((s) => s.trim())
    .filter(Boolean);
  return parts.length ? parts : [clean];
}

export function isSpeechSynthesisSupported() {
  return typeof window !== "undefined" && "speechSynthesis" in window && typeof SpeechSynthesisUtterance !== "undefined";
}

export function isSpeechRecognitionSupported() {
  if (typeof window === "undefined") return false;
  return Boolean(window.SpeechRecognition || window.webkitSpeechRecognition);
}

/**
 * Rank voices so natural / online / Google / Microsoft voices are chosen over robotic fallbacks.
 */
function scoreVoice(voice, targetLocale) {
  const vLang = (voice.lang || "").toLowerCase();
  const targetLow = (targetLocale || "en-IN").toLowerCase();
  const baseLang = targetLow.split("-")[0];
  const name = (voice.name || "").toLowerCase();

  let score = 0;
  if (vLang === targetLow) score += 100;
  else if (vLang.startsWith(`${baseLang}-`) || vLang === baseLang) score += 70;
  else return -1;

  if (name.includes("natural") || name.includes("neural")) score += 40;
  if (name.includes("google")) score += 30;
  if (name.includes("microsoft") && name.includes("online")) score += 28;
  if (name.includes("samantha") || name.includes("lekha") || name.includes("kalpana") || name.includes("tanisha") || name.includes("swara") || name.includes("bashkar")) {
    score += 20;
  }
  if (!voice.localService) score += 10;
  if (name.includes("espeak")) score -= 30;
  return score;
}

export function getVoicesForLanguage(langCode = "en") {
  if (!isSpeechSynthesisSupported()) return [];
  const targetLocale = getSpeechLocale(langCode);
  const voices = window.speechSynthesis.getVoices() || [];
  return voices
    .map((v) => ({ voice: v, score: scoreVoice(v, targetLocale) }))
    .filter((item) => item.score >= 0)
    .sort((a, b) => b.score - a.score)
    .map((item) => item.voice);
}

export function pickBestVoice(langCode = "en", preferredVoiceUri = "") {
  const matching = getVoicesForLanguage(langCode);
  if (!matching.length) return null;
  if (preferredVoiceUri) {
    const found = matching.find((v) => v.voiceURI === preferredVoiceUri);
    if (found) return found;
  }
  return matching[0];
}

export function startBrowserSpeechRecognition({
  langCode = "en",
  onResult,
  onError,
  onEnd,
}) {
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!Recognition) {
    onError?.("Browser speech recognition is not available here.");
    return null;
  }

  const recognition = new Recognition();
  recognition.lang = getSpeechLocale(langCode);
  recognition.interimResults = false;
  recognition.maxAlternatives = 1;

  recognition.onresult = (event) => {
    const transcript = event.results?.[0]?.[0]?.transcript || "";
    if (transcript.trim()) {
      onResult?.(transcript.trim());
    }
  };
  recognition.onerror = (event) => {
    const reason = event?.error === "not-allowed"
      ? "Microphone permission was denied. Please allow microphone access or type your question."
      : `Voice input error (${event?.error || "unknown"}). You can type your question instead.`;
    onError?.(reason);
  };
  recognition.onend = () => {
    onEnd?.();
  };

  try {
    recognition.start();
    return recognition;
  } catch (err) {
    onError?.(err?.message || "Could not start voice recognition.");
    return null;
  }
}
