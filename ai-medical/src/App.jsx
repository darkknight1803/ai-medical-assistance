import { useEffect, useMemo, useRef, useState } from "react";
import { AnimatePresence, MotionConfig, motion, useScroll, useSpring } from "framer-motion";
import {
  ArrowRight,
  BarChart3,
  BellRing,
  ChevronRight,
  FileSearch,
  FolderKanban,
  ImagePlus,
  LayoutDashboard,
  ShieldAlert,
} from "lucide-react";
import languages from "./languages";
import {
  COLOR_PALETTES,
  DEFAULT_PALETTE,
  DEFAULT_THEME,
  applyPaletteToDocument,
} from "./themes";
import Sidebar from "./components/Sidebar";
import TopHeader from "./components/TopHeader";
import HeroAnalysisRow from "./components/HeroAnalysisRow";
import UploadWorkspace from "./components/UploadWorkspace";
import DrawingAnalyzer from "./components/DrawingAnalyzer";
import Tilt3DCard from "./components/Tilt3DCard";
import {
  ClayBriefcase3D,
  ClayBulb3D,
  ClayChart3D,
  ClayDoc3D,
  ClayShield3D,
  ClaySparkle3D,
  ClayTarget3D,
} from "./components/Clay3DIcons";
import {
  DetailedReportView,
  GuidesView,
  LibraryView,
  SafetyHelpView,
  SettingsProfileView,
  TrendsView,
} from "./components/SubPages";
import ReminderCenter from "./components/ReminderCenter";
import AuthModal from "./components/AuthModal";
import EmergencyBanner from "./components/EmergencyBanner";
import {
  AUTH_CHANGE_EVENT,
  getStoredSession,
  isSupabaseConfigured,
  signOut as supabaseSignOut,
} from "./services/auth";
import {
  analyzeDocument,
  analyzeDocuments,
  apiConfigError,
  DEFAULT_VISION_PROVIDER,
  deleteDocumentRecord,
  fetchHealth,
  fetchHistory,
  fetchNotifications,
  fetchResultById,
  isApiConfigured,
  translateAnalysis,
  VISION_PROVIDERS,
} from "./services/api";
import "./App.css";

const ALLOWED_TYPES = [
  "image/jpeg",
  "image/png",
  "image/webp",
  "application/pdf",
];

const MAX_FILE_SIZE = 10 * 1024 * 1024; // 10 MB

const FEATURE_HIGHLIGHTS = [
  {
    title: "Medical Safety",
    desc: "Zero-diagnosis informational clarity",
    icon: <ClayShield3D size={30} />,
  },
  {
    title: "Visual Analysis",
    desc: "Reads reports & prescriptions",
    icon: <ClayChart3D size={30} />,
  },
  {
    title: "Simple Language",
    desc: "50+ Indian & global languages",
    icon: <ClayBulb3D size={30} />,
  },
  {
    title: "Validation Check",
    desc: "Checks extracted terminology",
    icon: <ClayTarget3D size={30} />,
  },
  {
    title: "PDF & Image Support",
    desc: "JPG, PNG, WEBP & PDF up to 10 MB",
    icon: <ClayDoc3D size={30} />,
  },
];

const HOW_IT_WORKS = [
  {
    step: "01",
    title: "Upload",
    desc: "Upload your medical report or prescription.",
    icon: <ClayDoc3D size={30} />,
  },
  {
    step: "02",
    title: "Vision AI",
    desc: "Analyze the visual content of the document.",
    icon: <ClaySparkle3D size={28} />,
  },
  {
    step: "03",
    title: "Validation",
    desc: "Check extracted values and information.",
    icon: <ClayChart3D size={30} />,
  },
  {
    step: "04",
    title: "Explanation",
    desc: "Explain accepted information clearly.",
    icon: <ClayTarget3D size={30} />,
  },
];

function getStoredTheme() {
  try {
    const saved = window.localStorage.getItem("ai-medical-theme");
    return saved === "dark" || saved === "light" ? saved : DEFAULT_THEME;
  } catch {
    return DEFAULT_THEME;
  }
}

function getStoredPalette() {
  try {
    const saved = window.localStorage.getItem("ai-medical-color-palette");
    return saved && COLOR_PALETTES.some((p) => p.id === saved)
      ? saved
      : DEFAULT_PALETTE;
  } catch {
    return DEFAULT_PALETTE;
  }
}

function getStoredSidebarFold() {
  try {
    return window.localStorage.getItem("ai-medical-sidebar-folded") === "true";
  } catch {
    return false;
  }
}

function getStoredVisionProvider() {
  try {
    const saved = window.localStorage.getItem("ai-medical-vision-provider");
    return saved && VISION_PROVIDERS.some((p) => p.id === saved)
      ? saved
      : DEFAULT_VISION_PROVIDER;
  } catch {
    return DEFAULT_VISION_PROVIDER;
  }
}

function App() {
  // =========================
  // UI THEME, SIDEBAR FOLD & NAVIGATION STATE
  // =========================

  const [theme, setTheme] = useState(getStoredTheme);
  const [palette, setPalette] = useState(getStoredPalette);
  const [isSidebarFolded, setIsSidebarFolded] = useState(getStoredSidebarFold);
  const [visionProvider, setVisionProvider] = useState(getStoredVisionProvider);
  const [activePage, setActivePage] = useState(() => (
    typeof window !== "undefined" &&
    new URLSearchParams(window.location.search).get("view") === "reminders"
      ? "reminders"
      : "dashboard"
  ));
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [authSession, setAuthSession] = useState(() => getStoredSession());
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [sessionHistory, setSessionHistory] = useState([]);
  const [unreadNotificationCount, setUnreadNotificationCount] = useState(0);

  const authUser = authSession?.user || null;
  const authUserId = authUser?.id || null;
  const supabaseConfigured = isSupabaseConfigured();
  const apiConfigured = isApiConfigured();
  const apiError = apiConfigError();
  // When sign-in exists, analysis/chat require it; in demo mode (no Supabase
  // configured) the guest session is used and the UI says so explicitly.
  const requiresSignIn = supabaseConfigured && !authUser;

  const uploadSectionRef = useRef(null);
  const howItWorksRef = useRef(null);

  const { scrollYProgress } = useScroll();
  const scaleX = useSpring(scrollYProgress, {
    stiffness: 220,
    damping: 30,
    restDelta: 0.001,
  });

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    applyPaletteToDocument(palette, theme);
    try {
      window.localStorage.setItem("ai-medical-theme", theme);
      window.localStorage.setItem("ai-medical-color-palette", palette);
    } catch {
      // Ignore storage failures
    }
  }, [theme, palette]);

  useEffect(() => {
    try {
      window.localStorage.setItem(
        "ai-medical-sidebar-folded",
        String(isSidebarFolded)
      );
    } catch {
      // Ignore storage failures
    }
  }, [isSidebarFolded]);

  useEffect(() => {
    try {
      window.localStorage.setItem("ai-medical-vision-provider", visionProvider);
    } catch {
      // Ignore storage failures
    }
  }, [visionProvider]);

  // =========================
  // CORE DOCUMENT & LANGUAGE STATE
  // =========================

  const [file, setFile] = useState(null);
  const [files, setFiles] = useState([]);

  const [documentType, setDocumentType] = useState("Medical Report");

  // Actual selected language
  const [language, setLanguage] = useState("en");

  // Search text only
  const [languageSearch, setLanguageSearch] = useState("");

  const [message, setMessage] = useState("");

  const [isAnalyzing, setIsAnalyzing] = useState(false);

  const [uploadProgress, setUploadProgress] = useState(0);

  const [analysisStarted, setAnalysisStarted] = useState(false);

  const [analysisResult, setAnalysisResult] = useState(null);

  const [analysisError, setAnalysisError] = useState(null);

  const [backendHealth, setBackendHealth] = useState(null);

  const [translatedResult, setTranslatedResult] = useState(null);

  const [isTranslating, setIsTranslating] = useState(false);

  const [translateError, setTranslateError] = useState("");

  // Identity change (sign-in / sign-out / account switch): clear every local
  // trace of the previous user's work during render, before anything paints,
  // so one user's history/analysis can never flash for another user. The
  // fetch effect below then reloads history for the new identity.
  const [prevAuthUserId, setPrevAuthUserId] = useState(authUserId);
  if (prevAuthUserId !== authUserId) {
    setPrevAuthUserId(authUserId);
    setSessionHistory([]);
    setUnreadNotificationCount(0);
    setAnalysisResult(null);
    setAnalysisStarted(false);
    setAnalysisError(null);
    setTranslatedResult(null);
    setTranslateError("");
    setFile(null);
    setFiles([]);
    setMessage("");
  }

  // Keep React state in sync with the stored Supabase session (sign-in,
  // sign-out, token refresh clearing an expired session, other tabs).
  useEffect(() => {
    const syncSession = () => setAuthSession(getStoredSession());
    window.addEventListener(AUTH_CHANGE_EVENT, syncSession);
    window.addEventListener("storage", syncSession);
    return () => {
      window.removeEventListener(AUTH_CHANGE_EVENT, syncSession);
      window.removeEventListener("storage", syncSession);
    };
  }, []);

  // Identity-scoped data fetch: reload health/history for the current
  // identity whenever it changes (local state was cleared above).
  useEffect(() => {
    let cancelled = false;

    fetchHealth()
      .then((health) => {
        if (!cancelled) setBackendHealth(health);
      })
      .catch(() => {
        if (!cancelled) setBackendHealth(null);
      });

    fetchHistory()
      .then((items) => {
        if (!cancelled && Array.isArray(items)) {
          setSessionHistory(
            items.map((item) => ({
              id: item.analysis_id,
              fileName: item.filename,
              documentType: item.document_type,
              languageLabel: item.language,
              time: item.created_at
                ? new Date(item.created_at).toLocaleTimeString([], {
                  hour: "2-digit",
                  minute: "2-digit",
                })
                : "Saved",
              summary: item.summary,
              fromBackend: true,
            }))
          );
        }
      })
      .catch(() => {
        // Backend optional until started locally / sign-in required (401).
        if (!cancelled) setSessionHistory([]);
      });

    return () => {
      cancelled = true;
    };
  }, [authUserId]);

  useEffect(() => {
    let active = true;
    const refreshNotificationCount = () => {
      fetchNotifications()
        .then((result) => {
          if (active) setUnreadNotificationCount(result.unread_count || 0);
        })
        .catch(() => {
          if (active) setUnreadNotificationCount(0);
        });
    };
    refreshNotificationCount();
    const intervalId = window.setInterval(refreshNotificationCount, 60000);
    return () => {
      active = false;
      window.clearInterval(intervalId);
    };
  }, [authUserId]);

  // =========================
  // SAFE IMAGE PREVIEW URL
  // =========================

  const imagePreviewUrl = useMemo(() => {
    if (!file || !file.type.startsWith("image/")) {
      return null;
    }
    return URL.createObjectURL(file);
  }, [file]);

  useEffect(() => {
    return () => {
      if (imagePreviewUrl) {
        URL.revokeObjectURL(imagePreviewUrl);
      }
    };
  }, [imagePreviewUrl]);

  // =========================
  // FILTER LANGUAGES
  // =========================

  const filteredLanguages = useMemo(() => {
    const search = languageSearch.toLowerCase().trim();

    if (!search) {
      return languages;
    }

    const filtered = languages.filter((item) => {
      return (
        item.name.toLowerCase().includes(search) ||
        item.nativeName.toLowerCase().includes(search) ||
        item.code.toLowerCase().includes(search)
      );
    });

    // Always keep the currently selected language inside the dropdown.
    const selected = languages.find((item) => item.code === language);

    if (selected && !filtered.some((item) => item.code === selected.code)) {
      return [selected, ...filtered];
    }

    return filtered;
  }, [languageSearch, language]);

  // =========================
  // SELECTED LANGUAGE
  // =========================

  const selectedLanguage = languages.find((item) => item.code === language);

  // =========================
  // FILE UPLOAD
  // =========================

  const validateAndSelectFile = (selectedFile) => {
    setMessage("");
    setAnalysisStarted(false);
    setAnalysisResult(null);
    setAnalysisError(null);
    setTranslatedResult(null);
    setTranslateError("");
    setUploadProgress(0);

    if (!selectedFile) {
      setFile(null);
      return;
    }

    // File type validation
    if (!ALLOWED_TYPES.includes(selectedFile.type)) {
      setFile(null);
      setMessage("Please upload JPG, PNG, WEBP or PDF.");
      return;
    }

    // File size validation
    if (selectedFile.size > MAX_FILE_SIZE) {
      setFile(null);
      setMessage("File size must be less than 10 MB.");
      return;
    }

    setFile(selectedFile);
  };

  const handleFileChange = (event) => {
    const selectedFiles = Array.from(event.target.files || []);
    // Reset the input so re-selecting the same file(s) fires onChange again.
    event.target.value = "";
    if (selectedFiles.length > 10) {
      setMessage("A maximum of 10 documents can be analyzed together.");
      return;
    }
    if (selectedFiles.length === 0) {
      setFiles([]);
      validateAndSelectFile(null);
      return;
    }
    // Validate EVERY selected file, not just the first, before accepting.
    const invalidType = selectedFiles.find((f) => !ALLOWED_TYPES.includes(f.type));
    if (invalidType) {
      setFiles([]);
      validateAndSelectFile(null);
      setMessage(`"${invalidType.name}" is not supported. Please upload JPG, PNG, WEBP or PDF.`);
      return;
    }
    const oversized = selectedFiles.find((f) => f.size > MAX_FILE_SIZE);
    if (oversized) {
      setFiles([]);
      validateAndSelectFile(null);
      setMessage(`"${oversized.name}" is larger than 10 MB.`);
      return;
    }
    setFiles(selectedFiles);
    validateAndSelectFile(selectedFiles[0]);
  };

  // =========================
  // REMOVE FILE
  // =========================

  const removeFile = () => {
    setFile(null);
    setFiles([]);
    setMessage("");
    setAnalysisStarted(false);
    setAnalysisResult(null);
    setAnalysisError(null);
    setTranslatedResult(null);
    setTranslateError("");
    setUploadProgress(0);
  };

  // =========================
  // LANGUAGE CHANGE
  // =========================

  const handleLanguageChange = (event) => {
    const selectedCode = event.target.value;

    // Update actual selected language
    setLanguage(selectedCode);

    // Clear search after selection
    setLanguageSearch("");

    // Remove previous messages
    setMessage("");
  };

  // =========================
  // CLEAR LANGUAGE SEARCH
  // =========================

  const clearLanguageSearch = () => {
    setLanguageSearch("");
  };

  // =========================
  // ANALYZE DOCUMENT
  // =========================

  const handleAnalyze = async () => {
    if (!apiConfigured) {
      setMessage(apiError || "Backend is not configured for this deployment.");
      return;
    }
    if (requiresSignIn) {
      setMessage("Please sign in before analysing a document.");
      setAuthModalOpen(true);
      return;
    }
    if (!file) {
      setMessage("Please upload a medical document first.");
      return;
    }

    setMessage("");
    setAnalysisError(null);
    setTranslatedResult(null);
    setTranslateError("");
    setUploadProgress(0);
    setIsAnalyzing(true);
    setAnalysisStarted(false);

    try {
      const result = files.length > 1
        ? await analyzeDocuments({
            files,
            documentType,
            language,
            visionProvider,
            onProgress: (pct) => setUploadProgress(pct),
          })
        : await analyzeDocument({
            file,
            documentType,
            language,
            visionProvider,
            onProgress: (pct) => setUploadProgress(pct),
          });

      setAnalysisResult(result);
      setAnalysisStarted(true);
      setSessionHistory((prev) => [
        {
          id: result.analysis_id || `${Date.now()}-${file.name}`,
          fileName: file.name,
          documentType: result.document_type || documentType,
          languageLabel: selectedLanguage?.name || language,
          time: "Just now",
          summary: result.summary,
          fromBackend: true,
        },
        ...prev.filter((item) => item.id !== result.analysis_id),
      ]);
    } catch (err) {
      setAnalysisResult(null);
      setAnalysisStarted(false);
      setAnalysisError({
        status: err.status || 0,
        code: err.code || "api_error",
        message: err.message || "Analysis request failed.",
        validatedDocument: err.validatedDocument || null,
      });
    } finally {
      setIsAnalyzing(false);
    }
  };

  const handleTranslateLanguage = async (targetCode) => {
    if (!analysisResult) return;
    setIsTranslating(true);
    setTranslateError("");
    try {
      const res = await translateAnalysis(
        analysisResult,
        targetCode,
        visionProvider
      );
      setTranslatedResult(res);
    } catch (err) {
      setTranslateError(err.message || "Translation failed.");
    } finally {
      setIsTranslating(false);
    }
  };

  const handleOpenHistoryItem = async (analysisId) => {
    try {
      const record = await fetchResultById(analysisId);
      setFile(null);
      setFiles([]);
      setAnalysisResult(record);
      setAnalysisStarted(true);
      setAnalysisError(null);
      setTranslatedResult(null);
      setActivePage(
        record.requested_document_type === "Medical Drawing" ? "drawing" : "report"
      );
      if (record.requested_document_type === "Medical Drawing") {
        setDocumentType("Medical Drawing");
      }
    } catch (err) {
      setMessage(err.message || "Could not load saved analysis.");
    }
  };

  const handleDeleteHistoryItem = async (analysisId, fromBackend) => {
    if (fromBackend) {
      try {
        await deleteDocumentRecord(analysisId);
      } catch {
        // Still remove stale item cleanly if not found
      }
    }
    setSessionHistory((prev) => prev.filter((item) => item.id !== analysisId));
    if (analysisResult?.analysis_id === analysisId) {
      setAnalysisResult(null);
      setAnalysisStarted(false);
    }
  };

  const handleDrawingAnalysisComplete = (result, selectedFile) => {
    setAnalysisResult(result);
    setAnalysisStarted(true);
    setFile(selectedFile);
    setFiles([selectedFile]);
    setDocumentType("Medical Drawing");
    setSessionHistory((prev) => [
      {
        id: result.analysis_id,
        fileName: selectedFile.name,
        documentType: "Medical Drawing",
        languageLabel: languages.find((item) => item.code === result.language)?.name || result.language,
        time: "Just now",
        summary: result.summary,
        fromBackend: true,
      },
      ...prev.filter((item) => item.id !== result.analysis_id),
    ]);
  };

  const jumpToUpload = () => {
    if (activePage !== "dashboard" && activePage !== "analyze") {
      setActivePage("dashboard");
      setTimeout(() => {
        uploadSectionRef.current?.scrollIntoView({
          behavior: "smooth",
          block: "start",
        });
      }, 120);
      return;
    }
    uploadSectionRef.current?.scrollIntoView({
      behavior: "smooth",
      block: "start",
    });
  };

  const jumpToHowItWorks = () => {
    if (activePage !== "dashboard") {
      setActivePage("dashboard");
      setTimeout(() => {
        howItWorksRef.current?.scrollIntoView({
          behavior: "smooth",
          block: "start",
        });
      }, 120);
      return;
    }
    howItWorksRef.current?.scrollIntoView({
      behavior: "smooth",
      block: "start",
    });
  };

  const handleSelectPage = (page) => {
    setActivePage(page);
    setMobileMenuOpen(false);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const handleSignOut = async () => {
    await supabaseSignOut();
    setAuthSession(null);
  };

  const uploadProps = {
    file,
    imagePreviewUrl,
    documentType,
    onSelectDocumentType: setDocumentType,
    language,
    languageSearch,
    onLanguageSearchChange: setLanguageSearch,
    onClearLanguageSearch: clearLanguageSearch,
    filteredLanguages,
    selectedLanguage,
    onLanguageChange: handleLanguageChange,
    onFileInputChange: handleFileChange,
    onFileDrop: (droppedFile) => {
      setFiles(droppedFile ? [droppedFile] : []);
      validateAndSelectFile(droppedFile);
    },
    onRemoveFile: removeFile,
    message,
    isAnalyzing,
    uploadProgress,
    analysisStarted,
    analysisResult,
    analysisError,
    backendHealth,
    visionProvider,
    apiConfigured,
    apiError,
    requiresSignIn,
    onOpenAuth: () => setAuthModalOpen(true),
    onAnalyze: handleAnalyze,
    onOpenDetailedReport: () => setActivePage("report"),
    onOpenSettings: () => setActivePage("settings"),
  };

  return (
    <MotionConfig reducedMotion="user">
      <div
        className={`app-layout ${isSidebarFolded ? "sidebar-is-folded" : ""
          }`}
      >
        <motion.div
          className="scroll-progress-bar"
          style={{ scaleX }}
          aria-hidden="true"
        />

        {/* Fixed Collapsible Dark Chocolate Sidebar */}
        <Sidebar
          activePage={activePage}
          onSelectPage={handleSelectPage}
          isOpen={mobileMenuOpen}
          onCloseMobile={() => setMobileMenuOpen(false)}
          isFolded={isSidebarFolded}
          onToggleFold={() => setIsSidebarFolded((prev) => !prev)}
          authUser={authUser}
          supabaseConfigured={supabaseConfigured}
          onOpenAuth={() => setAuthModalOpen(true)}
          onSignOut={handleSignOut}
        />

        {mobileMenuOpen && (
          <div
            className="sidebar-backdrop"
            onClick={() => setMobileMenuOpen(false)}
          />
        )}

        <div className="workspace-shell">
          <TopHeader
            theme={theme}
            onToggleTheme={() =>
              setTheme((prev) => (prev === "light" ? "dark" : "light"))
            }
            globalSearch={languageSearch}
            onGlobalSearchChange={setLanguageSearch}
            onOpenMobileMenu={() => setMobileMenuOpen(true)}
            onJumpToAnalyze={jumpToUpload}
            onSelectPage={handleSelectPage}
            selectedLanguage={selectedLanguage}
            isSidebarFolded={isSidebarFolded}
            onToggleSidebarFold={() => setIsSidebarFolded((prev) => !prev)}
            unreadNotificationCount={unreadNotificationCount}
            authUser={authUser}
            supabaseConfigured={supabaseConfigured}
            onOpenAuth={() => setAuthModalOpen(true)}
            onSignOut={handleSignOut}
          />

          <main className="main-content">
            {!apiConfigured && (
              <div className="config-error-banner" role="alert">
                <ShieldAlert size={18} aria-hidden="true" />
                <span>
                  <strong>Configuration error.</strong> {apiError}
                </span>
              </div>
            )}
            {!supabaseConfigured && (
              <div className="demo-mode-banner" role="status">
                <ShieldAlert size={18} aria-hidden="true" />
                <span>
                  <strong>Demo mode — not signed in.</strong> Do not upload real
                  medical reports. History is tied only to this browser&apos;s
                  guest session.
                </span>
              </div>
            )}
            {requiresSignIn && (
              <div className="demo-mode-banner" role="status">
                <ShieldAlert size={18} aria-hidden="true" />
                <span>
                  <strong>Not signed in.</strong> Sign in so your documents and
                  history stay private to your account.
                </span>
                <button
                  type="button"
                  className="btn-clay-primary demo-banner-btn"
                  onClick={() => setAuthModalOpen(true)}
                >
                  Sign in
                </button>
              </div>
            )}
            {analysisResult?.emergency_alert && activePage !== "report" && (
              <EmergencyBanner alert={analysisResult.emergency_alert} />
            )}
            <AnimatePresence mode="wait">
              {activePage === "dashboard" && (
                <motion.div
                  key="page-dashboard"
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -8 }}
                  transition={{ duration: 0.28 }}
                  style={{ display: "flex", flexDirection: "column", gap: 20 }}
                >
                  {/* 1. Hero Banner + Analysis Gauge Row */}
                  <HeroAnalysisRow
                    file={file}
                    documentType={documentType}
                    selectedLanguage={selectedLanguage}
                    isAnalyzing={isAnalyzing}
                    analysisStarted={analysisStarted}
                    onJumpToUpload={jumpToUpload}
                    onJumpToHowItWorks={jumpToHowItWorks}
                    onViewFullReport={() => setActivePage("report")}
                  />

                  {/* 2. 5-Card 3D Feature Highlight Strip */}
                  <section
                    className="features-strip-grid"
                    aria-label="Key capabilities"
                  >
                    {FEATURE_HIGHLIGHTS.map((item, idx) => (
                      <Tilt3DCard
                        key={item.title}
                        className="feature-clay-pill"
                        intensity={7}
                        lift={-5}
                        initial={{ opacity: 0, y: 14 }}
                        animate={{ opacity: 1, y: 0 }}
                        transition={{
                          duration: 0.4,
                          delay: 0.05 + idx * 0.05,
                        }}
                      >
                        <motion.div
                          className="feature-clay-icon"
                          whileHover={{
                            rotate: [0, -10, 10, 0],
                            scale: 1.12,
                          }}
                          transition={{ duration: 0.45 }}
                        >
                          {item.icon}
                        </motion.div>
                        <div>
                          <h4>{item.title}</h4>
                          <p>{item.desc}</p>
                        </div>
                      </Tilt3DCard>
                    ))}
                  </section>

                  {/* 3. Upload Studio + How It Works Row */}
                  <div
                    className={`dashboard-middle-grid ${analysisStarted && (analysisResult || analysisError)
                        ? "is-expanded"
                        : ""
                      }`}
                    ref={uploadSectionRef}
                  >
                    <UploadWorkspace {...uploadProps} />

                    <Tilt3DCard
                      ref={howItWorksRef}
                      className="clay-card how-it-works-card"
                      intensity={3}
                      lift={-3}
                    >
                      <div className="card-header-row">
                        <div className="card-title-group">
                          <motion.span
                            whileHover={{ rotate: -8, scale: 1.1 }}
                            style={{ display: "inline-flex" }}
                          >
                            <ClayBriefcase3D size={28} />
                          </motion.span>
                          <h3>How It Works</h3>
                        </div>
                        <span
                          style={{
                            fontSize: 12.5,
                            color: "var(--text-muted)",
                          }}
                        >
                          4-step safe pipeline
                        </span>
                      </div>

                      <div className="how-steps-wrapper">
                        <motion.div
                          className="how-dotted-connector"
                          aria-hidden="true"
                          initial={{ scaleX: 0 }}
                          whileInView={{ scaleX: 1 }}
                          viewport={{ once: true, amount: 0.35 }}
                          transition={{
                            duration: 0.85,
                            ease: [0.22, 1, 0.36, 1],
                          }}
                        >
                          <motion.span
                            className="how-travel-dot"
                            animate={{ left: ["0%", "100%"] }}
                            transition={{
                              duration: 3.4,
                              repeat: Infinity,
                              ease: "easeInOut",
                            }}
                          />
                        </motion.div>

                        {HOW_IT_WORKS.map((step, idx) => (
                          <motion.div
                            key={step.step}
                            className="how-step-item"
                            initial={{ opacity: 0, y: 16 }}
                            whileInView={{ opacity: 1, y: 0 }}
                            viewport={{ once: true, amount: 0.25 }}
                            transition={{ duration: 0.4, delay: idx * 0.1 }}
                            whileHover={{ y: -5 }}
                          >
                            <motion.div
                              className="how-step-icon-box"
                              whileHover={{
                                scale: 1.1,
                                rotate: [0, -6, 6, 0],
                              }}
                              transition={{ duration: 0.35 }}
                            >
                              {step.icon}
                            </motion.div>
                            <span className="how-step-num">
                              STEP {step.step}
                            </span>
                            <h4>{step.title}</h4>
                            <p>{step.desc}</p>
                          </motion.div>
                        ))}
                      </div>

                      <div
                        className="next-step-box"
                        style={{ marginTop: 18 }}
                      >
                        <strong>Multilingual Ready:</strong> Currently set to{" "}
                        <strong>
                          {selectedLanguage?.name} (
                          {selectedLanguage?.nativeName})
                        </strong>{" "}
                        for {documentType} explanations.
                      </div>
                    </Tilt3DCard>
                  </div>

                  {/* 4. Bottom Row: Session Activity, Supported Formats & Safety Notice */}
                  <div className="dashboard-bottom-grid">
                    {/* Recent Session Uploads */}
                    <Tilt3DCard
                      className="clay-card bottom-clay-card"
                      intensity={4}
                      lift={-3}
                    >
                      <div>
                        <div
                          className="card-header-row"
                          style={{ marginBottom: 8 }}
                        >
                          <div className="card-title-group">
                            <ClayDoc3D size={24} />
                            <h3>Session Activity</h3>
                          </div>
                          <motion.button
                            type="button"
                            className="text-link-btn"
                            onClick={() => setActivePage("library")}
                            whileHover={{ x: 3 }}
                          >
                            <span>View All</span>
                            <ArrowRight size={13} />
                          </motion.button>
                        </div>

                        <div className="mini-list">
                          {sessionHistory.length > 0 ? (
                            sessionHistory.slice(0, 3).map((item) => (
                              <motion.div
                                key={item.id}
                                className="mini-list-row"
                                whileHover={{ x: 3 }}
                              >
                                <div style={{ minWidth: 0 }}>
                                  <div className="mini-row-title">
                                    {item.fileName}
                                  </div>
                                  <div className="mini-row-sub">
                                    {item.documentType} • {item.languageLabel}
                                  </div>
                                </div>
                                <span className="mint-pill">{item.time}</span>
                              </motion.div>
                            ))
                          ) : (
                            <>
                              <motion.div
                                className="mini-list-row"
                                whileHover={{ x: 4 }}
                              >
                                <div>
                                  <div className="mini-row-title">
                                    Medical Report Intake
                                  </div>
                                  <div className="mini-row-sub">
                                    Supports JPG, PNG, WEBP, PDF
                                  </div>
                                </div>
                                <ChevronRight
                                  size={16}
                                  color="var(--text-muted)"
                                />
                              </motion.div>
                              <motion.div
                                className="mini-list-row"
                                whileHover={{ x: 4 }}
                              >
                                <div>
                                  <div className="mini-row-title">
                                    Prescription Reader
                                  </div>
                                  <div className="mini-row-sub">
                                    Clear patient-friendly summary
                                  </div>
                                </div>
                                <ChevronRight
                                  size={16}
                                  color="var(--text-muted)"
                                />
                              </motion.div>
                            </>
                          )}
                        </div>
                      </div>
                    </Tilt3DCard>

                    {/* Document Guides Preview */}
                    <Tilt3DCard
                      className="clay-card bottom-clay-card"
                      intensity={4}
                      lift={-3}
                    >
                      <div>
                        <div
                          className="card-header-row"
                          style={{ marginBottom: 8 }}
                        >
                          <div className="card-title-group">
                            <ClayChart3D size={24} />
                            <h3>Supported Formats</h3>
                          </div>
                          <motion.button
                            type="button"
                            className="text-link-btn"
                            onClick={() => setActivePage("guides")}
                            whileHover={{ x: 3 }}
                          >
                            <span>Explore</span>
                            <ArrowRight size={13} />
                          </motion.button>
                        </div>

                        <div className="mini-template-row">
                          {[
                            { title: "Blood Panel", type: "Medical Report" },
                            { title: "Prescription", type: "Prescription" },
                            { title: "Scan Summary", type: "Medical Report" },
                          ].map((tpl) => (
                            <motion.div
                              key={tpl.title}
                              className="mini-template-card"
                              whileHover={{ y: -5, rotateZ: -2, scale: 1.03 }}
                              whileTap={{ scale: 0.96 }}
                              onClick={() => {
                                setDocumentType(tpl.type);
                                jumpToUpload();
                              }}
                            >
                              <div className="mini-template-sheet">
                                <div
                                  className="sheet-bar"
                                  style={{
                                    width: "60%",
                                    background: "var(--coral)",
                                  }}
                                />
                                <div
                                  className="sheet-bar"
                                  style={{ width: "90%" }}
                                />
                                <div
                                  className="sheet-bar"
                                  style={{
                                    width: "70%",
                                    background: "var(--mint)",
                                  }}
                                />
                              </div>
                              <span>{tpl.title}</span>
                            </motion.div>
                          ))}
                        </div>
                      </div>
                    </Tilt3DCard>

                    {/* Important Medical Safety Notice */}
                    <div className="safety-clay-card">
                      <div className="safety-clay-head">
                        <motion.span
                          animate={{ scale: [1, 1.14, 1] }}
                          transition={{
                            duration: 2.6,
                            repeat: Infinity,
                            ease: "easeInOut",
                          }}
                          style={{ display: "inline-flex" }}
                        >
                          <ShieldAlert size={19} />
                        </motion.span>
                        <h3>Important Medical Safety Notice</h3>
                      </div>
                      <p>
                        This system is designed for informational assistance
                        only. It does not diagnose diseases, prescribe new
                        medicines, change medication dosage, or tell users to
                        stop or start medication.
                      </p>
                      <p>
                        If information is unclear or uncertain, it should be
                        verified with a qualified healthcare professional.
                      </p>
                    </div>
                  </div>
                </motion.div>
              )}

              {activePage === "analyze" && (
                <motion.div
                  key="page-analyze"
                  initial={{ opacity: 0, y: 12 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -8 }}
                  transition={{ duration: 0.28 }}
                  style={{ display: "flex", flexDirection: "column", gap: 20 }}
                >
                  <div className="subpage-header-banner">
                    <div>
                      <h2>Analyse Medical Document</h2>
                      <p>
                        Upload a report or prescription, choose your language,
                        and prepare for Vision AI processing.
                      </p>
                    </div>
                  </div>
                  <UploadWorkspace {...uploadProps} />
                </motion.div>
              )}

              {activePage === "drawing" && (
                <DrawingAnalyzer
                  key={`page-drawing-${authUserId || "demo"}`}
                  visionProvider={visionProvider}
                  apiConfigured={apiConfigured}
                  requiresSignIn={requiresSignIn}
                  onOpenAuth={() => setAuthModalOpen(true)}
                  initialAnalysis={
                    analysisResult?.requested_document_type === "Medical Drawing"
                      ? analysisResult
                      : null
                  }
                  onAnalysisComplete={handleDrawingAnalysisComplete}
                />
              )}

              {activePage === "report" && (
                <DetailedReportView
                  key="page-report"
                  file={file}
                  theme={theme}
                  imagePreviewUrl={imagePreviewUrl}
                  documentType={documentType}
                  selectedLanguage={selectedLanguage}
                  analysisStarted={analysisStarted}
                  analysisResult={analysisResult}
                  analysisError={analysisError}
                  translatedResult={translatedResult}
                  isTranslating={isTranslating}
                  translateError={translateError}
                  visionProvider={visionProvider}
                  requiresSignIn={requiresSignIn}
                  onOpenAuth={() => setAuthModalOpen(true)}
                  onTranslateLanguage={handleTranslateLanguage}
                  onRetryAnalyze={handleAnalyze}
                  onGoToAnalyze={() => setActivePage("analyze")}
                />
              )}

              {activePage === "trends" && (
                <TrendsView key={`page-trends-${authUserId || "demo"}`} theme={theme} />
              )}

              {activePage === "reminders" && (
                <ReminderCenter
                  key={`page-reminders-${authUserId || "demo"}`}
                  analysis={analysisResult}
                  file={file}
                  imagePreviewUrl={imagePreviewUrl}
                  onOpenReport={handleOpenHistoryItem}
                  languageCode={selectedLanguage?.code || language}
                  visionProvider={visionProvider}
                />
              )}

              {activePage === "guides" && (
                <GuidesView
                  key="page-guides"
                  onUseDocumentType={(type) => {
                    setDocumentType(type);
                    setActivePage("analyze");
                  }}
                />
              )}

              {activePage === "library" && (
                <LibraryView
                  key="page-library"
                  history={sessionHistory}
                  onOpenHistoryItem={handleOpenHistoryItem}
                  onDeleteHistoryItem={handleDeleteHistoryItem}
                  onJumpToAnalyze={() => setActivePage("analyze")}
                />
              )}

              {activePage === "safety" && <SafetyHelpView key="page-safety" />}

              {activePage === "settings" && (
                <SettingsProfileView
                  key={`page-settings-${authUserId || "demo"}`}
                  authUser={authUser}
                  supabaseConfigured={supabaseConfigured}
                  onOpenAuth={() => setAuthModalOpen(true)}
                  onSignOut={handleSignOut}
                  theme={theme}
                  onToggleTheme={() =>
                    setTheme((prev) => (prev === "light" ? "dark" : "light"))
                  }
                  selectedLanguage={selectedLanguage}
                  palette={palette}
                  onSelectPalette={setPalette}
                  visionProvider={visionProvider}
                  onSelectVisionProvider={setVisionProvider}
                  backendHealth={backendHealth}
                />
              )}
            </AnimatePresence>
          </main>

          <footer className="clay-footer">
            <div>
              <strong>AI Medical</strong> — Medical Report &amp; Prescription
              Understanding System
            </div>
            <div>Academic Project • Vision AI • Multimodal AI</div>
          </footer>
        </div>

        <AuthModal
          open={authModalOpen}
          onClose={() => setAuthModalOpen(false)}
          onSignedIn={(session) => setAuthSession(session)}
        />

        {/* Mobile Bottom Navigation */}
        <nav className="mobile-bottom-nav" aria-label="Mobile Navigation">
          {[
            { id: "dashboard", label: "Home", icon: LayoutDashboard },
            { id: "analyze", label: "Analyse", icon: FileSearch },
            { id: "drawing", label: "Drawing", icon: ImagePlus },
            { id: "report", label: "Report", icon: BarChart3 },
            { id: "reminders", label: "Alerts", icon: BellRing },
            { id: "library", label: "Library", icon: FolderKanban },
          ].map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              className={`mobile-bottom-btn ${activePage === id ? "is-active" : ""
                }`}
              onClick={() => handleSelectPage(id)}
            >
              <Icon size={17} />
              <span>{label}</span>
            </button>
          ))}
        </nav>
      </div>
    </MotionConfig>
  );
}

export default App;
