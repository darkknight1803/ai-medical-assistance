import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  ChevronLeft,
  ChevronRight,
  FileText,
  Languages,
  Loader2,
  MessageCircle,
  Mic,
  MicOff,
  Pause,
  Play,
  RefreshCw,
  Send,
  ShieldCheck,
  Sparkles,
  Square,
  Volume2,
} from "lucide-react";
import languages from "../languages";
import {
  askDocumentChat,
  explainDocumentByVoice,
  explainSelectedMedicalItem,
  synthesizeDrawingSpeech,
  synthesizeVoiceSpeech,
  transcribeVoiceQuestion,
} from "../services/api";
import {
  getSpeechLocale,
  getVoicesForLanguage,
  isSpeechRecognitionSupported,
  isSpeechSynthesisSupported,
  pickBestVoice,
  splitIntoSentences,
  startBrowserSpeechRecognition,
} from "../services/voiceEngine";
import EmergencyBanner from "./EmergencyBanner";

const VOICE_QUICK_QUESTIONS = {
  en: [
    "What does my blood report mean?",
    "Explain my prescription.",
    "Which values need confirmation?",
    "What does this diagram show?",
  ],
  hi: [
    "मेरी रिपोर्ट का सरल भाषा में क्या मतलब है?",
    "मेरा पर्चा समझाएं।",
    "किन मानों की पुष्टि ज़रूरी है?",
  ],
  bn: [
    "আমার রিপোর্টের সহজ অর্থ কী?",
    "আমার প্রেসক্রিপশন বুঝিয়ে দিন।",
    "কোন তথ্যগুলো যাচাই করা দরকার?",
  ],
  or: [
    "ମୋ ରିପୋର୍ଟର ସରଳ ଅର୍ଥ କ'ଣ?",
    "ଏହି ଚିତ୍ରଟି କ'ଣ ଦେଖାଉଛି?",
    "କେଉଁ ତଥ୍ୟଗୁଡ଼ିକ ଡାକ୍ତରଙ୍କ ସହିତ ଯାଞ୍ଚ କରିବା ଉଚିତ?",
  ],
};

export default function VoiceAssistant({
  analysis,
  languageCode = "en",
  visionProvider = "auto",
  activeBoxKey = null,
  selectedItemRequest = null,
  useBrowserTtsOnly = false,
  useDrawingTtsFallback = false,
  requiresSignIn = false,
  onOpenAuth,
}) {
  const [customVoiceLang, setCustomVoiceLang] = useState(null);
  const voiceLang = customVoiceLang || languageCode || "en";
  const [docFilter, setDocFilter] = useState("all");
  const [segments, setSegments] = useState([]);
  const [segmentIndex, setSegmentIndex] = useState(0);
  const [sentenceIndex, setSentenceIndex] = useState(0);
  const [isLoading, setIsLoading] = useState(false);
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [isPaused, setIsPaused] = useState(false);
  const [isGeneratingAudio, setIsGeneratingAudio] = useState(false);
  const [audioProgress, setAudioProgress] = useState(0);
  const [activeSpeechProvider, setActiveSpeechProvider] = useState("");
  const [speed, setSpeed] = useState(1);
  const [volume, setVolume] = useState(0.95);
  const [voicesVersion, setVoicesVersion] = useState(0);
  const [selectedVoiceUri, setSelectedVoiceUri] = useState("");
  const [error, setError] = useState("");
  const [voiceNoticeOverride, setVoiceNoticeOverride] = useState("");
  const [selectedTitle, setSelectedTitle] = useState("");
  const [documentFacts, setDocumentFacts] = useState([]);
  const [educationalMeaning, setEducationalMeaning] = useState("");
  const [uncertaintyNote, setUncertaintyNote] = useState("");
  const [safetyNotice, setSafetyNotice] = useState("");

  // Interactive Voice + Text Q&A inside Assistant
  const [chatOpen, setChatOpen] = useState(false);
  const [chatQuestion, setChatQuestion] = useState("");
  const [chatMessages, setChatMessages] = useState([]);
  const [isAskingChat, setIsAskingChat] = useState(false);
  const [isListening, setIsListening] = useState(false);
  const [autoSpeakReplies, setAutoSpeakReplies] = useState(true);
  const chatBlocked = requiresSignIn;

  const speechSessionRef = useRef(0);
  const msgIdRef = useRef(0);
  const recognitionRef = useRef(null);
  const mediaRecorderRef = useRef(null);
  const lastHandledRequestNonceRef = useRef(null);
  const speakQueueRef = useRef(null);
  const audioRef = useRef(null);
  const audioCacheRef = useRef(new Map());
  const ttsAbortRef = useRef(null);

  const availableVoices = useMemo(() => {
    void voicesVersion;
    return getVoicesForLanguage(voiceLang);
  }, [voiceLang, voicesVersion]);


  const effectiveVoiceUri = useMemo(() => {
    if (!availableVoices.length) return "";
    if (selectedVoiceUri && availableVoices.some((v) => v.voiceURI === selectedVoiceUri)) {
      return selectedVoiceUri;
    }
    return availableVoices[0].voiceURI;
  }, [availableVoices, selectedVoiceUri]);

  const voiceNotice = voiceNoticeOverride;

  useEffect(() => {
    if (!isSpeechSynthesisSupported()) return undefined;
    const handleVoicesChanged = () => setVoicesVersion((v) => v + 1);
    window.speechSynthesis.onvoiceschanged = handleVoicesChanged;
    return () => {
      window.speechSynthesis.onvoiceschanged = null;
    };
  }, []);

  useEffect(() => {
    if (audioRef.current) {
      audioRef.current.playbackRate = speed;
      audioRef.current.volume = volume;
    }
  }, [speed, volume]);

  useEffect(() => {
    const cache = audioCacheRef.current;
    return () => {
      speechSessionRef.current += 1;
      if (ttsAbortRef.current) ttsAbortRef.current.abort();
      if (audioRef.current) {
        audioRef.current.pause();
        audioRef.current = null;
      }
      if (isSpeechSynthesisSupported()) window.speechSynthesis.cancel();
      cache.forEach((url) => URL.revokeObjectURL(url));
      cache.clear();
      if (recognitionRef.current) {
        try {
          recognitionRef.current.stop();
        } catch {
          // ignore
        }
      }
    };
  }, []);

  const segment = segments[segmentIndex] || null;
  const sentences = useMemo(() => {
    if (Array.isArray(segment?.sentences) && segment.sentences.length > 0) {
      return segment.sentences;
    }
    return splitIntoSentences(segment?.spoken_text || "");
  }, [segment]);

  const sourceDocs = analysis?.source_documents || [];

  const stopSpeech = useCallback(() => {
    speechSessionRef.current += 1;
    if (ttsAbortRef.current) {
      ttsAbortRef.current.abort();
      ttsAbortRef.current = null;
    }
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.currentTime = 0;
      audioRef.current = null;
    }
    if (isSpeechSynthesisSupported()) {
      window.speechSynthesis.cancel();
    }
    setIsSpeaking(false);
    setIsPaused(false);
    setIsGeneratingAudio(false);
  }, []);

  const fetchNeuralAudioUrl = useCallback(async (text, lang, signal) => {
    const cacheKey = `${lang}::${text}`;
    const existing = audioCacheRef.current.get(cacheKey);
    if (existing) return existing;
    const blob = await synthesizeVoiceSpeech({ text, language: lang, signal });
    const url = URL.createObjectURL(blob);
    audioCacheRef.current.set(cacheKey, url);
    return url;
  }, []);

  const fetchDrawingAudioUrl = useCallback(async (text, lang, signal) => {
    const cacheKey = `indic::${lang}::${text}`;
    const existing = audioCacheRef.current.get(cacheKey);
    if (existing) return existing;
    const blob = await synthesizeDrawingSpeech({ text, language: lang, signal });
    const url = URL.createObjectURL(blob);
    audioCacheRef.current.set(cacheKey, url);
    return url;
  }, []);

  const speakSentenceQueue = useCallback(
    async (segList, segIdx, sentIdx, overrideLang = voiceLang) => {
      const targetSeg = segList[segIdx];
      if (!targetSeg) {
        setIsSpeaking(false);
        setIsPaused(false);
        return;
      }

      const segSentences =
        Array.isArray(targetSeg.sentences) && targetSeg.sentences.length > 0
          ? targetSeg.sentences
          : splitIntoSentences(targetSeg.spoken_text || "");

      if (sentIdx >= segSentences.length) {
        if (segIdx < segList.length - 1) {
          const nextSegIdx = segIdx + 1;
          setSegmentIndex(nextSegIdx);
          setSentenceIndex(0);
          speakQueueRef.current?.(segList, nextSegIdx, 0, overrideLang);
        } else {
          setIsSpeaking(false);
          setIsPaused(false);
        }
        return;
      }

      const session = ++speechSessionRef.current;
      if (ttsAbortRef.current) ttsAbortRef.current.abort();
      if (audioRef.current) {
        audioRef.current.pause();
        audioRef.current = null;
      }
      if (isSpeechSynthesisSupported()) {
        window.speechSynthesis.cancel();
      }

      const textToSpeak = segSentences[sentIdx];
      setSegmentIndex(segIdx);
      setSentenceIndex(sentIdx);
      setIsSpeaking(true);
      setIsPaused(false);
      setVoiceNoticeOverride("");
      setAudioProgress(0);

      const chosenVoice = pickBestVoice(overrideLang, effectiveVoiceUri);
      if (
        useDrawingTtsFallback &&
        (!isSpeechSynthesisSupported() || !chosenVoice)
      ) {
        const controller = new AbortController();
        ttsAbortRef.current = controller;
        setIsGeneratingAudio(true);
        setActiveSpeechProvider("Self-hosted AI voice");
        try {
          const remainingText = segSentences.slice(sentIdx).join(" ");
          const audioUrl = await fetchDrawingAudioUrl(
            remainingText,
            overrideLang,
            controller.signal
          );
          if (speechSessionRef.current !== session) return;

          setIsGeneratingAudio(false);
          const audio = new Audio(audioUrl);
          audio.playbackRate = speed;
          audio.volume = volume;
          audioRef.current = audio;
          audio.ontimeupdate = () => {
            if (speechSessionRef.current !== session || !audio.duration) return;
            const progress = Math.min(100, (audio.currentTime / audio.duration) * 100);
            setAudioProgress(progress);
            const remainingSentences = segSentences.slice(sentIdx);
            let charsPlayed =
              (progress / 100) *
              remainingSentences.reduce(
                (total, sentence) => total + sentence.length,
                0
              );
            for (let index = 0; index < remainingSentences.length; index += 1) {
              charsPlayed -= remainingSentences[index].length;
              if (charsPlayed <= 0) {
                setSentenceIndex(sentIdx + index);
                break;
              }
            }
          };
          audio.onended = () => {
            if (speechSessionRef.current !== session) return;
            setAudioProgress(100);
            audioRef.current = null;
            speakQueueRef.current?.(
              segList,
              segIdx,
              segSentences.length,
              overrideLang
            );
          };
          audio.onerror = () => {
            if (speechSessionRef.current !== session) return;
            setIsSpeaking(false);
            setIsPaused(false);
            setVoiceNoticeOverride(
              "The multilingual voice service returned audio that this browser could not play. Your written explanation is still available."
            );
          };
          await audio.play();
          return;
        } catch (err) {
          if (err?.name === "AbortError" || speechSessionRef.current !== session) return;
          setIsGeneratingAudio(false);
          setIsSpeaking(false);
          setIsPaused(false);
          setVoiceNoticeOverride(
            `Voice generation is temporarily unavailable for ${
              languages.find((item) => item.code === overrideLang)?.name || overrideLang
            }. Your written explanation is still available. Please try again later.`
          );
          return;
        }
      }

      if (!useBrowserTtsOnly && !useDrawingTtsFallback) {
        const controller = new AbortController();
        ttsAbortRef.current = controller;
        try {
          const audioUrl = await fetchNeuralAudioUrl(
            textToSpeak,
            overrideLang,
            controller.signal
          );
          if (speechSessionRef.current !== session) return;

          const nextText = segSentences[sentIdx + 1] || segList[segIdx + 1]?.sentences?.[0];
          if (nextText) {
            fetchNeuralAudioUrl(nextText, overrideLang).catch(() => {});
          }

          const audio = new Audio(audioUrl);
          audio.playbackRate = speed;
          audio.volume = volume;
          audioRef.current = audio;
          setActiveSpeechProvider("Backend voice");
          audio.ontimeupdate = () => {
            if (!audio.duration) return;
            setAudioProgress(Math.min(100, (audio.currentTime / audio.duration) * 100));
          };

          audio.onended = () => {
            if (speechSessionRef.current !== session) return;
            speakQueueRef.current?.(segList, segIdx, sentIdx + 1, overrideLang);
          };
          audio.onerror = () => {
            if (speechSessionRef.current !== session) return;
            setIsSpeaking(false);
            setIsPaused(false);
            setVoiceNoticeOverride(
              "Audio playback could not start. Click Play or read the highlighted text below."
            );
          };

          await audio.play();
          return;
        } catch (err) {
          if (err?.name === "AbortError" || speechSessionRef.current !== session) return;
        }
      }

      if (!isSpeechSynthesisSupported() || !chosenVoice) {
        setIsSpeaking(false);
        setIsPaused(false);
        setVoiceNoticeOverride(
          "A compatible speech provider is not available. Your written explanation is still available."
        );
        return;
      }

      setActiveSpeechProvider("Browser voice");
      const utterance = new SpeechSynthesisUtterance(textToSpeak);
      utterance.lang = targetSeg.speech_locale || getSpeechLocale(overrideLang);
      utterance.rate = speed;
      utterance.volume = volume;
      utterance.voice = chosenVoice;

      utterance.onend = () => {
        if (speechSessionRef.current !== session) return;
        setAudioProgress(Math.min(100, ((sentIdx + 1) / segSentences.length) * 100));
        speakQueueRef.current?.(segList, segIdx, sentIdx + 1, overrideLang);
      };

      utterance.onerror = (ev) => {
        if (speechSessionRef.current !== session) return;
        if (ev?.error === "interrupted" || ev?.error === "canceled") return;
        setIsSpeaking(false);
        setIsPaused(false);
        setVoiceNoticeOverride(
          "Voice narration could not play this audio. The full written explanation is shown below."
        );
      };

      window.speechSynthesis.speak(utterance);
    },
    [
      effectiveVoiceUri,
      fetchDrawingAudioUrl,
      fetchNeuralAudioUrl,
      speed,
      useDrawingTtsFallback,
      useBrowserTtsOnly,
      voiceLang,
      volume,
    ]
  );

  useEffect(() => {
    speakQueueRef.current = speakSentenceQueue;
  }, [speakSentenceQueue]);

  const handleStartFull = useCallback(
    async (overrideLang = voiceLang, overrideDocFilter = docFilter) => {
      if (!analysis) return;
      stopSpeech();
      setError("");
      setSelectedTitle("");
      setDocumentFacts([]);
      setEducationalMeaning("");
      setUncertaintyNote("");
      setIsLoading(true);

      try {
        if (
          (useBrowserTtsOnly || useDrawingTtsFallback) &&
          analysis.drawing_explanation
        ) {
          const drawing = analysis.drawing_explanation;
          const drawingSections = [
            ["What the drawing shows", drawing.what_is_shown],
            ["Possible interpretation", drawing.possible_condition],
            ["How it can develop", drawing.how_it_develops],
            ["Possible symptoms", drawing.symptoms],
            ["What you can do next", drawing.patient_next_steps],
            ["General treatment information", drawing.treatment_options],
            ["Simple summary", drawing.simple_summary],
          ];
          const directSegments = drawingSections
            .filter(([, text]) => Boolean(text?.trim()))
            .map(([fallbackTitle, spoken_text], index) => ({
              id: `drawing-${index}`,
              title: drawing.localized_section_titles?.[index]?.trim() || fallbackTitle,
              category: "overview",
              spoken_text,
              sentences: splitIntoSentences(spoken_text),
              grounded_facts: [],
              needs_verification: true,
              speech_locale: getSpeechLocale(overrideLang),
            }));
          if (drawing.uncertainty_notes?.length) {
            const spoken_text = drawing.uncertainty_notes.join(" ");
            directSegments.push({
              id: "drawing-uncertainties",
              title: drawing.localized_section_titles?.[9] || "Unclear details",
              category: "uncertainty",
              spoken_text,
              sentences: splitIntoSentences(spoken_text),
              grounded_facts: [],
              needs_verification: true,
              speech_locale: getSpeechLocale(overrideLang),
            });
          }
          const regionNotes = drawing.visible_regions
            ?.map((region) => {
              const spokenLabel = overrideLang === "en" ? region.label : "";
              return [spokenLabel, region.explanation, region.uncertainty_note]
                .filter(Boolean)
                .join(". ");
            })
            .join(" ");
          if (regionNotes) {
            directSegments.push({
              id: "drawing-regions",
              title: drawing.localized_section_titles?.[7] || "Visible regions",
              category: "diagram",
              spoken_text: regionNotes,
              sentences: splitIntoSentences(regionNotes),
              grounded_facts: [],
              needs_verification: true,
              speech_locale: getSpeechLocale(overrideLang),
            });
          }
          if (drawing.educational_illustration_description) {
            const spoken_text = drawing.educational_illustration_description;
            directSegments.push({
              id: "drawing-educational-illustration",
              title:
                drawing.localized_section_titles?.[10] ||
                "Educational illustration concept",
              category: "diagram",
              spoken_text,
              sentences: splitIntoSentences(spoken_text),
              grounded_facts: [],
              needs_verification: true,
              speech_locale: getSpeechLocale(overrideLang),
            });
          }
          const safetyText =
            drawing.localized_disclaimer?.trim() ||
            (overrideLang === "en" ? analysis.disclaimer || "" : "");
          if (safetyText) {
            directSegments.push({
              id: "drawing-safety",
              title: "Safety reminder",
              category: "safety",
              spoken_text: safetyText,
              sentences: splitIntoSentences(safetyText),
              grounded_facts: [],
              needs_verification: false,
              speech_locale: getSpeechLocale(overrideLang),
            });
          }
          setSegments(directSegments);
          setSegmentIndex(0);
          setSentenceIndex(0);
          setSafetyNotice(safetyText);
          setIsLoading(false);
          speakSentenceQueue(directSegments, 0, 0, overrideLang);
          return;
        }

        const response = await explainDocumentByVoice({
          analysisContext: analysis,
          language: overrideLang,
          documentFilter: overrideDocFilter === "all" ? null : overrideDocFilter,
          visionProvider,
        });

        const fullSegments = [
          ...(response.intro_greeting
            ? [
                {
                  id: "greeting",
                  title: "Welcome & Overview",
                  category: "overview",
                  spoken_text: response.intro_greeting,
                  sentences: splitIntoSentences(response.intro_greeting),
                  grounded_facts: [],
                  needs_verification: false,
                  speech_locale: response.speech_locale,
                },
              ]
            : []),
          ...(response.segments || []).map((item) => ({
            ...item,
            sentences:
              item.sentences?.length > 0
                ? item.sentences
                : splitIntoSentences(item.spoken_text),
            speech_locale: response.speech_locale,
          })),
        ];

        const finalSegments = fullSegments.length
          ? fullSegments
          : [
              {
                id: "safety",
                title: "Medical Information",
                category: "safety",
                spoken_text: response.full_script || response.safety_notice,
                sentences: splitIntoSentences(
                  response.full_script || response.safety_notice
                ),
                grounded_facts: [],
                speech_locale: response.speech_locale,
              },
            ];

        setSegments(finalSegments);
        setSegmentIndex(0);
        setSentenceIndex(0);
        setSafetyNotice(response.safety_notice || "");
        setIsLoading(false);

        speakSentenceQueue(finalSegments, 0, 0, overrideLang);
      } catch (err) {
        setError(err.message || "Could not prepare the voice explanation.");
        setIsLoading(false);
      }
    },
    [
      analysis,
      docFilter,
      speakSentenceQueue,
      stopSpeech,
      useBrowserTtsOnly,
      useDrawingTtsFallback,
      visionProvider,
      voiceLang,
    ]
  );

  const handleExplainSelectedItem = useCallback(
    async (reqPayload) => {
      if (!analysis) return;
      stopSpeech();
      setError("");
      setIsLoading(true);

      try {
        const response = await explainSelectedMedicalItem({
          analysisContext: analysis,
          itemType: reqPayload.itemType,
          itemIndex: reqPayload.itemIndex ?? null,
          subValue: reqPayload.subValue || null,
          customText: reqPayload.customText || null,
          sourceFilename: reqPayload.sourceFilename || null,
          language: voiceLang,
          visionProvider,
        });

        const seg = {
          id: `selected-${Date.now()}`,
          title: response.item_title,
          category: reqPayload.itemType === "diagram" ? "diagram" : "test",
          spoken_text: response.spoken_text,
          sentences:
            response.sentences?.length > 0
              ? response.sentences
              : splitIntoSentences(response.spoken_text),
          grounded_facts: response.document_facts || [],
          needs_verification: response.needs_verification,
          speech_locale: response.speech_locale,
        };

        setSelectedTitle(response.item_title);
        setDocumentFacts(response.document_facts || []);
        setEducationalMeaning(response.educational_meaning || "");
        setUncertaintyNote(response.uncertainty_note || "");
        setSafetyNotice(response.safety_notice || "");
        setSegments([seg]);
        setSegmentIndex(0);
        setSentenceIndex(0);
        setIsLoading(false);

        speakSentenceQueue([seg], 0, 0, voiceLang);
      } catch (err) {
        setError(err.message || "Could not explain the selected item.");
        setIsLoading(false);
      }
    },
    [analysis, speakSentenceQueue, stopSpeech, visionProvider, voiceLang]
  );

  // Trigger automatically when user clicks "🔊 Explain This" on any card in StructuredFindingsView
  useEffect(() => {
    if (!selectedItemRequest || !selectedItemRequest.nonce) return;
    if (lastHandledRequestNonceRef.current === selectedItemRequest.nonce) return;
    lastHandledRequestNonceRef.current = selectedItemRequest.nonce;
    handleExplainSelectedItem(selectedItemRequest);
  }, [selectedItemRequest, handleExplainSelectedItem]);

  function handleExplainFromActiveBox() {
    if (!activeBoxKey) {
      setError("Click or select any test, medicine, or diagram card below first.");
      return;
    }
    const [kind, rawIndex] = activeBoxKey.split("-");
    const itemIndex = Number(rawIndex);
    const itemType =
      kind === "test"
        ? "test"
        : kind === "med"
          ? "medicine"
          : kind === "diag"
            ? "diagram"
            : "custom";
    handleExplainSelectedItem({ itemType, itemIndex });
  }

  function pauseSpeech() {
    if (audioRef.current && !audioRef.current.paused) {
      audioRef.current.pause();
      setIsPaused(true);
      return;
    }
    if (!isSpeechSynthesisSupported()) return;
    if (window.speechSynthesis.speaking && !window.speechSynthesis.paused) {
      window.speechSynthesis.pause();
      setIsPaused(true);
    }
  }

  function resumeSpeech() {
    if (audioRef.current && audioRef.current.paused) {
      audioRef.current.play().catch(() => {});
      setIsPaused(false);
      setIsSpeaking(true);
      return;
    }
    if (isSpeechSynthesisSupported() && window.speechSynthesis.paused) {
      window.speechSynthesis.resume();
      setIsPaused(false);
      setIsSpeaking(true);
    } else {
      speakSentenceQueue(segments, segmentIndex, sentenceIndex, voiceLang);
    }
  }

  function replaySpeech() {
    if (!segments.length) return;
    setSentenceIndex(0);
    speakSentenceQueue(segments, segmentIndex, 0, voiceLang);
  }

  function moveSegment(direction) {
    if (!segments.length) return;
    const next = Math.max(0, Math.min(segments.length - 1, segmentIndex + direction));
    setSegmentIndex(next);
    setSentenceIndex(0);
    if (isSpeaking) {
      speakSentenceQueue(segments, next, 0, voiceLang);
    }
  }

  function jumpToSegment(idx) {
    if (idx < 0 || idx >= segments.length) return;
    setSegmentIndex(idx);
    setSentenceIndex(0);
    speakSentenceQueue(segments, idx, 0, voiceLang);
  }

  function handleLanguageSwitch(nextLang) {
    setCustomVoiceLang(nextLang);
    setVoiceNoticeOverride("");
    if (segments.length > 0 && !selectedTitle) {
      handleStartFull(nextLang, docFilter);
    }
  }

  async function handleAskVoiceChat(promptText) {
    const clean = (promptText ?? chatQuestion).trim();
    if (clean.length < 2 || isAskingChat || !analysis) return;
    if (requiresSignIn) {
      setError("Please sign in before using document chat.");
      onOpenAuth?.();
      return;
    }

    setError("");
    const userMsgId = `u-${++msgIdRef.current}`;
    setChatMessages((prev) => [
      ...prev,
      { id: userMsgId, role: "user", text: clean },
    ]);
    if (!promptText) setChatQuestion("");
    setIsAskingChat(true);

    try {
      const res = await askDocumentChat({
        analysisId: analysis.analysis_id,
        analysisContext: analysis,
        question: clean,
        language: voiceLang,
        visionProvider,
      });

      const assistantMsgId = `a-${++msgIdRef.current}`;
      const assistantMsg = {
        id: assistantMsgId,
        role: "assistant",
        text: res.answer,
        blocked: Boolean(res.blocked_reason),
        groundedFields: res.grounded_fields || [],
        emergencyAlert: res.emergency_alert || null,
      };
      setChatMessages((prev) => [...prev, assistantMsg]);

      if (autoSpeakReplies && res.answer) {
        const replySeg = {
          id: `chat-reply-${assistantMsgId}`,
          title: "Voice Chat Answer",
          category: "overview",
          spoken_text: res.answer,
          sentences: splitIntoSentences(res.answer),
          grounded_facts: res.grounded_fields || [],
          speech_locale: getSpeechLocale(voiceLang),
        };
        setSegments((prev) => (prev.length ? prev : [replySeg]));
        speakSentenceQueue([replySeg], 0, 0, voiceLang);
      }
    } catch (err) {
      setError(err.message || "Could not answer your question right now.");
    } finally {
      setIsAskingChat(false);
    }
  }

  async function toggleMicListening() {
    if (isListening) {
      if (recognitionRef.current) {
        try {
          recognitionRef.current.stop();
        } catch {
          // ignore
        }
      }
      if (mediaRecorderRef.current && mediaRecorderRef.current.state === "recording") {
        mediaRecorderRef.current.stop();
      }
      setIsListening(false);
      return;
    }

    setError("");
    setChatOpen(true);

    if (isSpeechRecognitionSupported()) {
      setIsListening(true);
      recognitionRef.current = startBrowserSpeechRecognition({
        langCode: voiceLang,
        onResult: (transcript) => {
          setChatQuestion(transcript);
          handleAskVoiceChat(transcript);
        },
        onError: (msg) => {
          setError(msg);
          setIsListening(false);
        },
        onEnd: () => {
          setIsListening(false);
        },
      });
      return;
    }

    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setError(
        "Voice input is not supported in this browser. Please type your question below."
      );
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      const chunks = [];
      mediaRecorderRef.current = recorder;

      recorder.ondataavailable = (e) => {
        if (e.data?.size > 0) chunks.push(e.data);
      };
      recorder.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        setIsListening(false);
        const blob = new Blob(chunks, { type: "audio/webm" });
        if (blob.size === 0) return;
        try {
          setIsAskingChat(true);
          const tr = await transcribeVoiceQuestion({
            blob,
            language: voiceLang,
            visionProvider,
          });
          if (tr?.transcript) {
            setChatQuestion(tr.transcript);
            await handleAskVoiceChat(tr.transcript);
          }
        } catch (err) {
          setError(err.message || "Voice transcription unavailable. Please type your question.");
          setIsAskingChat(false);
        }
      };

      setIsListening(true);
      recorder.start();
    } catch {
      setError("Could not access microphone. Please check browser permissions or type your question.");
      setIsListening(false);
    }
  }

  const quickQuestions =
    VOICE_QUICK_QUESTIONS[voiceLang] || VOICE_QUICK_QUESTIONS.en;
  const activeLangMeta = languages.find((l) => l.code === voiceLang);
  const voiceLanguageOptions = useDrawingTtsFallback
    ? languages.filter((lang) => ["en", "hi", "bn", "or"].includes(lang.code))
    : languages;

  return (
    <div className="clay-card voice-assistant-card">
      <div className="voice-assistant-top-row">
        <div className="voice-assistant-header">
          <div className={`voice-mic-orb ${isSpeaking && !isPaused ? "is-active" : ""}`} aria-hidden="true">
            <Mic size={22} />
            {isSpeaking && !isPaused && <span className="voice-ripple" />}
          </div>
          <div>
            <h3>AI Medical Voice Assistant</h3>
            <p>
              {useDrawingTtsFallback
                ? "Listen to the medical drawing explanation in "
                : "Understand your medical documents easily in "}
              <strong>{activeLangMeta?.name || voiceLang.toUpperCase()}</strong>
            </p>
          </div>
        </div>

        <div className="voice-wave-status">
          <div className={`voice-sound-waves ${isSpeaking && !isPaused ? "is-playing" : ""}`} aria-hidden="true">
            <span />
            <span />
            <span />
            <span />
            <span />
          </div>
          <span className="mint-pill">
            {isLoading
              ? "Preparing..."
              : isGeneratingAudio
                ? `Generating ${activeLangMeta?.name || "selected-language"} audio...`
              : isSpeaking && !isPaused
                ? "Speaking"
                : isPaused
                  ? "Paused"
                  : "Ready"}
          </span>
        </div>
      </div>

      <div className="voice-assistant-actions">
        <button
          type="button"
          className="btn-clay-primary sheen-btn voice-main-cta"
          disabled={isLoading || !analysis}
          onClick={() => handleStartFull(voiceLang, docFilter)}
        >
          {isLoading ? (
            <Loader2 size={16} className="spin-icon" />
          ) : (
            <Sparkles size={16} />
          )}
          <span>
            {analysis?.drawing_explanation
              ? "🔊 Listen to Medical Explanation"
              : "🎙️ Explain My Report – Voice Assistant"}
          </span>
        </button>

        <button
          type="button"
          className="btn-clay-secondary"
          disabled={isLoading || !activeBoxKey}
          onClick={handleExplainFromActiveBox}
        >
          <Volume2 size={15} />
          <span>🔊 Explain This</span>
        </button>

        <button
          type="button"
          className={`filter-pill-btn ${chatOpen ? "is-active" : ""}`}
          onClick={() => setChatOpen((prev) => !prev)}
        >
          <MessageCircle size={14} />
          <span>Voice &amp; Text Q&amp;A</span>
        </button>
      </div>

      <div className="voice-settings-strip">
        <label className="voice-select-group">
          <span>
            <Languages size={13} /> Language
          </span>
          <select
            value={voiceLang}
            onChange={(e) => handleLanguageSwitch(e.target.value)}
            disabled={useBrowserTtsOnly || useDrawingTtsFallback}
            aria-label="Voice Assistant Language"
          >
            {voiceLanguageOptions.map((lang) => (
              <option key={lang.code} value={lang.code}>
                {lang.name} ({lang.nativeName})
              </option>
            ))}
          </select>
          {useDrawingTtsFallback && (
            <small className="voice-language-hint">
              {availableVoices.length
                ? "Uses a matching browser voice when available; otherwise the self-hosted AI voice service generates narration in the selected language."
                : "The self-hosted AI voice service will generate narration in the selected language."}
            </small>
          )}
        </label>

        {availableVoices.length > 0 && (
          <label className="voice-select-group">
            <span>
              <Volume2 size={13} /> Natural Voice
            </span>
            <select
              value={effectiveVoiceUri}
              onChange={(e) => setSelectedVoiceUri(e.target.value)}
              aria-label="Select Natural Voice"
            >
              {availableVoices.map((v) => (
                <option key={v.voiceURI} value={v.voiceURI}>
                  {v.name} ({v.lang})
                </option>
              ))}
            </select>
          </label>
        )}

        {sourceDocs.length > 1 && (
          <label className="voice-select-group">
            <span>
              <FileText size={13} /> Document
            </span>
            <select
              value={docFilter}
              onChange={(e) => {
                const val = e.target.value;
                setDocFilter(val);
                if (segments.length > 0) {
                  handleStartFull(voiceLang, val);
                }
              }}
              aria-label="Select Document to Explain"
            >
              <option value="all">All Documents ({sourceDocs.length})</option>
              {sourceDocs.map((doc) => (
                <option key={doc.document_id} value={doc.filename}>
                  {doc.filename}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>

      {voiceNotice && (
        <div className="voice-notice-pill" role="status">
          <AlertTriangle size={14} />
          <span>{voiceNotice}</span>
        </div>
      )}

      {selectedTitle && (
        <div className="voice-selected-chip">
          Focused Explanation: <strong>{selectedTitle}</strong>
        </div>
      )}

      {segments.length > 1 && (
        <div className="voice-segment-tabs" role="tablist" aria-label="Explanation Chapters">
          {segments.map((seg, idx) => (
            <button
              key={seg.id || idx}
              type="button"
              role="tab"
              aria-selected={idx === segmentIndex}
              className={`filter-pill-btn ${idx === segmentIndex ? "is-active" : ""}`}
              onClick={() => jumpToSegment(idx)}
            >
              {seg.title}
            </button>
          ))}
        </div>
      )}

      {segment && (
        <div className="voice-now-playing">
          <div className="voice-now-title">
            <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
              <strong>{segment.title}</strong>
              {segment.source_filename && (
                <span className="mint-pill">{segment.source_filename}</span>
              )}
              {segment.needs_verification && (
                <span className="badge-reliability is-warn">
                  Confirm with Doctor / Pharmacist
                </span>
              )}
            </div>
            {segments.length > 1 && (
              <span>
                {segmentIndex + 1} / {segments.length}
              </span>
            )}
          </div>

          <div className={`voice-sentence-list ${isSpeaking ? "is-speaking" : ""}`}>
            {sentences.map((sentence, idx) => (
              <span
                key={`${segmentIndex}-${idx}`}
                className={
                  idx === sentenceIndex && (isSpeaking || isPaused) ? "is-current" : ""
                }
                onClick={() => speakSentenceQueue(segments, segmentIndex, idx, voiceLang)}
                title="Click sentence to speak from here"
              >
                {sentence}{" "}
              </span>
            ))}
          </div>

          {(documentFacts.length > 0 || segment.grounded_facts?.length > 0 || educationalMeaning || uncertaintyNote) && (
            <div className="voice-facts-grid">
              {(documentFacts.length > 0 || segment.grounded_facts?.length > 0) && (
                <div className="voice-fact-box">
                  <span className="voice-fact-label">Document Facts</span>
                  <div className="tag-cloud">
                    {(documentFacts.length ? documentFacts : segment.grounded_facts).map((fact) => (
                      <span key={fact} className="mint-pill">
                        {fact}
                      </span>
                    ))}
                  </div>
                </div>
              )}
              {educationalMeaning && (
                <div className="voice-fact-box">
                  <span className="voice-fact-label">Simple Educational Meaning</span>
                  <p>{educationalMeaning}</p>
                </div>
              )}
              {uncertaintyNote && (
                <div className="voice-uncertainty-box">
                  <AlertTriangle size={14} />
                  <span>{uncertaintyNote}</span>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {segment && (
        <div className="voice-audio-progress">
          <div className="voice-audio-progress-label">
            <span>
              {activeSpeechProvider || "Ready"} · {activeLangMeta?.name || voiceLang}
            </span>
            <span>{Math.round(audioProgress)}%</span>
          </div>
          <div
            className="voice-audio-progress-track"
            role="progressbar"
            aria-label="Narration audio progress for this section"
            aria-valuemin="0"
            aria-valuemax="100"
            aria-valuenow={Math.round(audioProgress)}
          >
            <span style={{ width: `${audioProgress}%` }} />
          </div>
          {isGeneratingAudio && (
            <small>Generating secure audio for this section. This may take a little while.</small>
          )}
        </div>
      )}

      {segment && (
        <div className="voice-control-grid">
          <div className="voice-playback-controls">
            <button
              type="button"
              className="voice-icon-button"
              onClick={() => moveSegment(-1)}
              disabled={segmentIndex === 0}
              title="Previous explanation"
              aria-label="Previous explanation"
            >
              <ChevronLeft size={17} />
            </button>
            {!isSpeaking || isPaused ? (
              <button
                type="button"
                className="voice-icon-button primary"
                onClick={() =>
                  isPaused
                    ? resumeSpeech()
                    : speakSentenceQueue(segments, segmentIndex, sentenceIndex, voiceLang)
                }
                disabled={isGeneratingAudio}
                title={isPaused ? "Resume" : "Start speaking"}
                aria-label={isPaused ? "Resume" : "Start speaking"}
              >
                <Play size={17} />
              </button>
            ) : (
              <button
                type="button"
                className="voice-icon-button"
                onClick={pauseSpeech}
                disabled={isGeneratingAudio}
                title="Pause"
                aria-label="Pause"
              >
                <Pause size={17} />
              </button>
            )}
            <button
              type="button"
              className="voice-icon-button"
              onClick={stopSpeech}
              title="Stop"
              aria-label="Stop"
            >
              <Square size={15} />
            </button>
            <button
              type="button"
              className="voice-icon-button"
              onClick={replaySpeech}
              title="Replay"
              aria-label="Replay"
            >
              <RefreshCw size={16} />
            </button>
            <button
              type="button"
              className="voice-icon-button"
              onClick={() => moveSegment(1)}
              disabled={segmentIndex >= segments.length - 1}
              title="Next explanation"
              aria-label="Next explanation"
            >
              <ChevronRight size={17} />
            </button>
          </div>

          <label className="voice-range-control">
            <span>Speed {speed.toFixed(2)}×</span>
            <input
              type="range"
              min="0.7"
              max="1.5"
              step="0.05"
              value={speed}
              onChange={(e) => setSpeed(Number(e.target.value))}
            />
          </label>
          <label className="voice-range-control">
            <span>Volume {Math.round(volume * 100)}%</span>
            <input
              type="range"
              min="0"
              max="1"
              step="0.05"
              value={volume}
              onChange={(e) => setVolume(Number(e.target.value))}
            />
          </label>
        </div>
      )}

      {chatOpen && (
        <div className="voice-chat-drawer">
          <div className="voice-chat-header">
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <MessageCircle size={16} color="var(--terracotta)" />
              <strong>Ask the AI Voice Companion</strong>
            </div>
            <label className="voice-autospeak-toggle">
              <input
                type="checkbox"
                checked={autoSpeakReplies}
                onChange={(e) => setAutoSpeakReplies(e.target.checked)}
              />
              <span>Speak answers aloud</span>
            </label>
          </div>

          {requiresSignIn && (
            <p className="analysis-blocked-note" role="status">
              Sign in before using document chat.{" "}
              <button
                type="button"
                className="text-link-btn"
                style={{ display: "inline", padding: 0, fontSize: 12.5 }}
                onClick={onOpenAuth}
              >
                Sign in
              </button>
            </p>
          )}

          <div className="doc-chat-chips" style={{ marginTop: 8 }}>
            {quickQuestions.map((q) => (
              <button
                key={q}
                type="button"
                className="filter-pill-btn"
                disabled={isAskingChat || chatBlocked}
                onClick={() => handleAskVoiceChat(q)}
              >
                {q}
              </button>
            ))}
          </div>

          {chatMessages.length > 0 && (
            <div className="doc-chat-messages" style={{ maxHeight: 220 }}>
              {chatMessages.map((m) => (
                <div
                  key={m.id}
                  className={`doc-chat-bubble ${m.role} ${m.blocked ? "blocked" : ""}`}
                >
                  {m.emergencyAlert && (
                    <EmergencyBanner alert={m.emergencyAlert} />
                  )}
                  <div>{m.text}</div>
                  {m.role === "assistant" && (
                    <div className="voice-chat-reply-actions">
                      <button
                        type="button"
                        className="voice-mini-speak-btn"
                        onClick={() => {
                          const seg = {
                            id: m.id,
                            title: "Voice Chat Answer",
                            spoken_text: m.text,
                            sentences: splitIntoSentences(m.text),
                            speech_locale: getSpeechLocale(voiceLang),
                          };
                          speakSentenceQueue([seg], 0, 0, voiceLang);
                        }}
                      >
                        <Volume2 size={12} />
                        <span>Listen</span>
                      </button>
                      {m.groundedFields?.length > 0 && (
                        <span style={{ fontSize: 11, opacity: 0.75 }}>
                          Grounded in: {m.groundedFields.join(", ")}
                        </span>
                      )}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}

          <form
            className="doc-chat-form"
            onSubmit={(e) => {
              e.preventDefault();
              handleAskVoiceChat();
            }}
          >
            <div className="clay-input-row">
              <input
                type="text"
                placeholder="Ask by typing or tap the mic..."
                value={chatQuestion}
                onChange={(e) => setChatQuestion(e.target.value)}
                aria-label="Ask AI Medical Voice Assistant"
              />
            </div>
            <button
              type="button"
              className={`btn-clay-secondary voice-mic-input-btn ${isListening ? "is-listening" : ""}`}
              onClick={toggleMicListening}
              title={isListening ? "Stop listening" : "Speak your question"}
            >
              {isListening ? <MicOff size={15} /> : <Mic size={15} />}
              <span>{isListening ? "Listening..." : "Speak"}</span>
            </button>
            <button
              type="submit"
              className="btn-clay-primary"
              disabled={isAskingChat || chatBlocked || chatQuestion.trim().length < 2}
            >
              {isAskingChat ? (
                <Loader2 size={15} className="spin-icon" />
              ) : (
                <Send size={15} />
              )}
              <span>Ask</span>
            </button>
          </form>
        </div>
      )}

      {safetyNotice && (
        <div className="voice-safety-footer">
          <ShieldCheck size={14} />
          <span>{safetyNotice}</span>
        </div>
      )}

      {error && (
        <div className="voice-assistant-error" role="alert">
          {error}
        </div>
      )}
    </div>
  );
}
