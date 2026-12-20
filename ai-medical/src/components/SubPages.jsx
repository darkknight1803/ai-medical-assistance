import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceArea,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  ArrowRight,
  Check,
  CheckCircle2,
  Cpu,
  Download,
  Eye,
  FileText,
  Heart,
  HelpCircle,
  LogIn,
  LogOut,
  Moon,
  Palette,
  Printer,
  RotateCcw,
  ShieldAlert,
  Sun,
  Trash2,
  TrendingUp,
} from "lucide-react";
import avatar3d from "../assets/3d/avatar-3d.jpg";
import languages from "../languages";
import {
  fetchAuditLogs,
  fetchNlpStatus,
  fetchRetentionSetting,
  fetchTrendLabels,
  fetchTrendSeries,
  fetchUserProfile,
  getApiBaseUrl,
  isApiConfigured,
  saveRetentionSetting,
  saveUserProfile,
  VISION_PROVIDERS,
} from "../services/api";
import { COLOR_PALETTES, DEFAULT_PALETTE } from "../themes";
import {
  DocumentChatPanel,
  ProviderErrorCard,
  StructuredFindingsView,
} from "./AnalysisFindings";
import VoiceAssistant from "./VoiceAssistant";
import ReliabilityOverlay from "./ReliabilityOverlay";
import { getReliabilityPercent } from "../services/reliability";
import {
  ClayBulb3D,
  ClayChart3D,
  ClayDoc3D,
  ClayShield3D,
  ClayTarget3D,
} from "./Clay3DIcons";
import Tilt3DCard from "./Tilt3DCard";
import EmergencyBanner from "./EmergencyBanner";
import { getUserDisplayName } from "../services/auth";

const GUIDE_TEMPLATES = [
  {
    id: "cbc",
    title: "Complete Blood Count (CBC)",
    category: "Lab Reports",
    desc: "Learn how hemoglobin, WBC, RBC, and platelet sections are structured.",
  },
  {
    id: "lipid",
    title: "Lipid & Cholesterol Panel",
    category: "Lab Reports",
    desc: "Clear breakdown of HDL, LDL, triglycerides, and reference units.",
  },
  {
    id: "rx-standard",
    title: "Doctor Prescription Sheet",
    category: "Prescriptions",
    desc: "Understand medication schedules, timing symbols (OD/BD), and notes.",
  },
  {
    id: "thyroid",
    title: "Thyroid Function (TSH / T3 / T4)",
    category: "Lab Reports",
    desc: "Visual guide to hormone range indicators and lab formatting.",
  },
  {
    id: "discharge",
    title: "Clinical Discharge Summary",
    category: "Clinical",
    desc: "Navigate follow-up care notes, vitals tables, and instructions.",
  },
  {
    id: "imaging",
    title: "Radiology & Scan Report",
    category: "Imaging",
    desc: "Understand Impression vs Findings sections in diagnostic reports.",
  },
];

/**
 * Dedicated Split-Screen Detailed Report View
 */
export function DetailedReportView({
  file,
  theme = "light",
  imagePreviewUrl,
  documentType,
  selectedLanguage,
  analysisStarted,
  analysisResult = null,
  analysisError = null,
  translatedResult = null,
  isTranslating = false,
  translateError = "",
  visionProvider = "gemini",
  requiresSignIn = false,
  onOpenAuth,
  onTranslateLanguage,
  onRetryAnalyze,
  onGoToAnalyze,
}) {
  const [activeBoxKey, setActiveBoxKey] = useState(null);
  const [selectedItemRequest, setSelectedItemRequest] = useState(null);
  const [targetLangCode, setTargetLangCode] = useState(null);
  const effectiveTargetLang = targetLangCode || selectedLanguage?.code || "en";

  const overlayItems = [];
  if (analysisResult) {
    (analysisResult.tests || []).forEach((t, idx) => {
      if (Array.isArray(t.bbox) && t.bbox.length === 4) {
        overlayItems.push({
          key: `test-${idx}`,
          label: t.name || `Test ${idx + 1}`,
          valueText: t.value !== null && t.value !== undefined ? `${t.value} ${t.unit || ""}`.trim() : "",
          reliability: t.reliability,
          reliabilityPct: getReliabilityPercent(t.reliability),
          sourceText: t.source_text || "",
          pageNumber: t.page_number || 1,
          bbox: t.bbox,
        });
      }
    });
    (analysisResult.medicines || []).forEach((m, idx) => {
      if (Array.isArray(m.bbox) && m.bbox.length === 4) {
        overlayItems.push({
          key: `med-${idx}`,
          label: m.name || "Medicine",
          valueText: [m.dosage, m.frequency].filter(Boolean).join(" · "),
          reliability: m.reliability,
          reliabilityPct: getReliabilityPercent(m.reliability, m.visual_confidence),
          sourceText: m.source_text || "",
          pageNumber: m.page_number || 1,
          bbox: m.bbox,
        });
      }
    });
    (analysisResult.diagrams || []).forEach((d, idx) => {
      if (Array.isArray(d.bbox) && d.bbox.length === 4) {
        overlayItems.push({
          key: `diag-${idx}`,
          label: d.title || d.diagram_type,
          valueText: "",
          reliability: "high",
          reliabilityPct: 90,
          sourceText: "",
          pageNumber: d.page_number || 1,
          bbox: d.bbox,
        });
      }
    });
  }

  const handleSelectBoxFromOverlay = (key) => {
    setActiveBoxKey(key);
    const el = document.getElementById(`finding-${key}`);
    if (el) {
      el.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  };

  const sectionsChecked = [
    "Magic-Byte Signature & Size",
    "PyMuPDF / Pillow Page Intake",
    "Non-Destructive Quality Check",
    "Clinical Units & Range Guardrails",
    "Safety & Zero-Diagnosis Notice",
  ];

  return (
    <motion.div
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4 }}
      style={{ display: "flex", flexDirection: "column", gap: 20 }}
    >
      <div className="subpage-header-banner">
        <div>
          <h2>Detailed Document Report</h2>
          <p>
            Split-screen preview of your uploaded medical document, highlighted
            source regions, validated findings, and grounded document Q&amp;A.
          </p>
        </div>

        <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
          <motion.button
            type="button"
            className="btn-clay-secondary"
            onClick={() => window.print()}
            whileTap={{ scale: 0.96 }}
          >
            <Printer size={15} />
            <span>Print View</span>
          </motion.button>
          <motion.button
            type="button"
            className="btn-clay-primary"
            onClick={onGoToAnalyze}
            whileTap={{ scale: 0.96 }}
          >
            <span>Upload / Change File</span>
            <ArrowRight size={15} />
          </motion.button>
        </div>
      </div>

      {analysisResult?.emergency_alert && (
        <EmergencyBanner alert={analysisResult.emergency_alert} />
      )}

      {analysisResult && (
        <VoiceAssistant
          key={`${analysisResult.analysis_id}-${translatedResult?.target_language_code || translatedResult?.target_language || effectiveTargetLang}`}
          analysis={analysisResult}
          languageCode={
            translatedResult?.target_language_code ||
            translatedResult?.target_language ||
            effectiveTargetLang
          }
          visionProvider={visionProvider}
          requiresSignIn={requiresSignIn}
          onOpenAuth={onOpenAuth}
          activeBoxKey={activeBoxKey}
          selectedItemRequest={selectedItemRequest}
        />
      )}

      <div className="report-split-grid">
        {/* Left: Document Preview + Approximate Bounding Box Highlight Overlay */}
        <Tilt3DCard className="clay-card report-panel" intensity={2} lift={-2}>
          <div className="card-header-row">
            <div className="card-title-group">
              <ClayDoc3D size={28} />
              <h3>Original Document Preview</h3>
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <span className="mint-pill">
                {analysisResult?.document_type || documentType}
              </span>
            </div>
          </div>

          {imagePreviewUrl ? (
            <ReliabilityOverlay
              imagePreviewUrl={imagePreviewUrl}
              pages={analysisResult?.pages || []}
              items={overlayItems}
              activeBoxKey={activeBoxKey}
              onSelectBox={handleSelectBoxFromOverlay}
              theme={theme}
            />
          ) : file ? (
            <div className="pdf-file-box">
              <div className="pdf-badge-3d">
                <FileText size={22} />
              </div>
              <div>
                <strong>{file.name}</strong>
                <p>
                  PDF Document • {(file.size / (1024 * 1024)).toFixed(2)} MB
                  {analysisResult?.page_count
                    ? ` • ${analysisResult.page_count} page(s)`
                    : ""}
                </p>
              </div>
            </div>
          ) : (
            <div
              className="clay-dropzone"
              onClick={onGoToAnalyze}
              style={{ minHeight: 240 }}
            >
              <ClayDoc3D size={46} />
              <h4 style={{ marginTop: 10 }}>
                {analysisResult
                  ? "Original document preview not saved"
                  : "No document uploaded yet"}
              </h4>
              <p>
                {analysisResult
                  ? "Your extracted values and explanation are saved to your account. The original file preview is only available in the session where you uploaded it."
                  : "Click to go to the Upload Studio and attach a report or Rx."}
              </p>
            </div>
          )}

          {analysisResult?.pages?.length > 0 && (
            <div className="tag-cloud" style={{ marginTop: 14 }}>
              {analysisResult.pages.map((pg) => (
                <span key={pg.page_number} className="mint-pill">
                  Page {pg.page_number}: {pg.width}×{pg.height}px (Clarity{" "}
                  {Math.round((pg.quality?.quality_score || 0) * 100)}%)
                </span>
              ))}
            </div>
          )}
        </Tilt3DCard>

        {/* Right: Structured Vision AI Extraction & Translation */}
        <Tilt3DCard className="clay-card report-panel" intensity={2} lift={-2}>
          <div className="card-header-row">
            <div className="card-title-group">
              <ClayChart3D size={28} />
              <h3>
                {analysisResult
                  ? "Validated Multimodal Analysis"
                  : "Pipeline & Readiness Insights"}
              </h3>
            </div>
            <span className="mint-pill">
              {analysisResult
                ? "Completed"
                : analysisStarted
                  ? "Prepared"
                  : "Preview"}
            </span>
          </div>

          {analysisResult ? (
            <StructuredFindingsView
              analysis={analysisResult}
              translatedResult={translatedResult}
              activeBoxKey={activeBoxKey}
              onSelectBox={setActiveBoxKey}
              onExplainItem={(payload) =>
                setSelectedItemRequest({ ...payload, nonce: Date.now() })
              }
              targetLanguageCode={effectiveTargetLang}
              availableLanguages={languages}
              onChangeTargetLanguage={(code) => setTargetLangCode(code)}
              onTranslateLanguage={(code) => onTranslateLanguage?.(code)}
              isTranslating={isTranslating}
              translateError={translateError}
              visionProvider={visionProvider}
            />
          ) : (
            <>
              {analysisError && (
                <ProviderErrorCard
                  error={analysisError}
                  onRetry={onRetryAnalyze}
                />
              )}

              <div
                className="result-tiles-grid"
                style={{ gridTemplateColumns: "repeat(2, 1fr)", marginTop: 12 }}
              >
                <div className="result-clay-tile">
                  <span>Document Type</span>
                  <strong>{documentType}</strong>
                </div>
                <div className="result-clay-tile">
                  <span>Output Language</span>
                  <strong>
                    {selectedLanguage?.name} ({selectedLanguage?.nativeName})
                  </strong>
                </div>
              </div>

              <div style={{ marginTop: 18 }}>
                <div className="field-label">
                  <span>Active FastAPI Safety &amp; Intake Checks</span>
                </div>
                <div className="tag-cloud">
                  {sectionsChecked.map((tag) => (
                    <span key={tag} className="skill-tag-emerald">
                      <CheckCircle2 size={13} />
                      <span>{tag}</span>
                    </span>
                  ))}
                </div>
              </div>

              <div className="next-step-box" style={{ marginTop: 18 }}>
                <strong>Ready:</strong> Upload a document in the Upload Studio and
                click <strong>Analyse Document</strong> to view extracted lab
                tests, medications, diagrams, and grounded chat answers here.
              </div>
            </>
          )}
        </Tilt3DCard>
      </div>

      {analysisResult && (
        <DocumentChatPanel
          analysis={analysisResult}
          languageCode={
            translatedResult?.target_language_code ||
            translatedResult?.target_language ||
            effectiveTargetLang
          }
          visionProvider={visionProvider}
          requiresSignIn={requiresSignIn}
          onOpenAuth={onOpenAuth}
        />
      )}
    </motion.div>
  );
}

/**
 * Document Guides & Format Templates View with Category Filters & 3D Tilt
 */
export function GuidesView({ onUseDocumentType }) {
  const [category, setCategory] = useState("All");
  const [guideSearch, setGuideSearch] = useState("");
  const [favorites, setFavorites] = useState(["cbc", "rx-standard"]);

  const categories = ["All", "Lab Reports", "Prescriptions", "Clinical", "Imaging"];

  const filtered = GUIDE_TEMPLATES.filter((t) => {
    const inCategory = category === "All" || t.category === category;
    const q = guideSearch.trim().toLowerCase();
    const inSearch =
      !q ||
      t.title.toLowerCase().includes(q) ||
      t.desc.toLowerCase().includes(q) ||
      t.category.toLowerCase().includes(q);
    return inCategory && inSearch;
  });

  const toggleFav = (id) => {
    setFavorites((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4 }}
      style={{ display: "flex", flexDirection: "column", gap: 20 }}
    >
      <div className="subpage-header-banner">
        <div>
          <h2>Medical Document Guides</h2>
          <p>
            Explore common report formats and prescription layouts supported by
            AI Medical.
          </p>
        </div>

        <input
          type="search"
          value={guideSearch}
          onChange={(e) => setGuideSearch(e.target.value)}
          placeholder="Search guides, e.g. Thyroid"
          aria-label="Search guides"
          style={{ padding: "10px 14px", borderRadius: 12, border: "1px solid var(--border)", background: "var(--bg-card)", color: "var(--text-primary)", minWidth: 220 }}
        />
        <div className="filter-pills-row">
          {categories.map((cat) => (
            <button
              key={cat}
              type="button"
              className={`filter-pill-btn ${category === cat ? "is-active" : ""}`}
              onClick={() => setCategory(cat)}
            >
              {cat}
            </button>
          ))}
        </div>
      </div>

      <div className="templates-grid-3">
        {filtered.map((item, idx) => {
          const isFav = favorites.includes(item.id);
          return (
            <Tilt3DCard
              key={item.id}
              className="clay-card template-card-full"
              intensity={7}
              lift={-6}
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.35, delay: idx * 0.06 }}
            >
              <div>
                <div className="card-header-row" style={{ marginBottom: 10 }}>
                  <span className="mint-pill">{item.category}</span>
                  <button
                    type="button"
                    className="clay-icon-btn"
                    style={{ width: 34, height: 34 }}
                    onClick={() => toggleFav(item.id)}
                    aria-label={`Favorite ${item.title}`}
                  >
                    <Heart
                      size={15}
                      fill={isFav ? "var(--terracotta)" : "none"}
                      color={isFav ? "var(--terracotta)" : "var(--text-muted)"}
                    />
                  </button>
                </div>

                <div className="mini-template-sheet" style={{ height: 74 }}>
                  <div className="sheet-bar" style={{ width: "65%", background: "var(--coral)" }} />
                  <div className="sheet-bar" style={{ width: "92%" }} />
                  <div className="sheet-bar" style={{ width: "78%" }} />
                  <div className="sheet-bar" style={{ width: "50%", background: "var(--mint)" }} />
                </div>

                <h4
                  style={{
                    fontFamily: "Plus Jakarta Sans, sans-serif",
                    fontSize: 16,
                    fontWeight: 700,
                    marginTop: 10,
                  }}
                >
                  {item.title}
                </h4>
                <p style={{ fontSize: 13, color: "var(--text-muted)", marginTop: 4 }}>
                  {item.desc}
                </p>
              </div>

              <button
                type="button"
                className="btn-clay-secondary"
                style={{ width: "100%", justifyContent: "center" }}
                onClick={() =>
                  onUseDocumentType(
                    item.category === "Prescriptions"
                      ? "Prescription"
                      : "Medical Report"
                  )
                }
              >
                <Download size={14} />
                <span>Analyse This Type</span>
              </button>
            </Tilt3DCard>
          );
        })}
      </div>
    </motion.div>
  );
}

/**
 * History & Document Library View
 */
export function LibraryView({
  history,
  onJumpToAnalyze,
  onOpenHistoryItem,
  onDeleteHistoryItem,
}) {
  const [viewMode, setViewMode] = useState("grid");

  return (
    <motion.div
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4 }}
      style={{ display: "flex", flexDirection: "column", gap: 20 }}
    >
      <div className="subpage-header-banner">
        <div>
          <h2>My Document Library</h2>
          <p>
            Saved backend analyses and current session uploads appear here.
          </p>
        </div>

        <div className="filter-pills-row">
          <button
            type="button"
            className={`filter-pill-btn ${viewMode === "grid" ? "is-active" : ""}`}
            onClick={() => setViewMode("grid")}
          >
            Grid View
          </button>
          <button
            type="button"
            className={`filter-pill-btn ${viewMode === "list" ? "is-active" : ""}`}
            onClick={() => setViewMode("list")}
          >
            List View
          </button>
        </div>
      </div>

      {history.length === 0 ? (
        <div className="clay-card" style={{ padding: 40, textAlign: "center" }}>
          <div style={{ display: "inline-block", marginBottom: 12 }}>
            <ClayDoc3D size={56} />
          </div>
          <h3 style={{ fontFamily: "Plus Jakarta Sans, sans-serif", fontSize: 19 }}>
            No documents analysed yet
          </h3>
          <p style={{ fontSize: 14, color: "var(--text-muted)", marginTop: 6 }}>
            Upload a medical report or prescription and click Analyse Document
            to view and revisit it here.
          </p>
          <button
            type="button"
            className="btn-clay-primary"
            style={{ marginTop: 18 }}
            onClick={onJumpToAnalyze}
          >
            <span>Upload Your First Document</span>
            <ArrowRight size={15} />
          </button>
        </div>
      ) : (
        <div
          className={viewMode === "grid" ? "templates-grid-3" : "mini-list"}
        >
          {history.map((entry) => (
            <Tilt3DCard
              key={entry.id}
              className="clay-card template-card-full"
              intensity={4}
              lift={-3}
            >
              <div className="card-header-row" style={{ marginBottom: 4 }}>
                <span className="mint-pill">{entry.documentType}</span>
                <span style={{ fontSize: 12, color: "var(--text-muted)" }}>
                  {entry.time}
                </span>
              </div>
              <div>
                <h4 style={{ fontSize: 15, fontWeight: 700, wordBreak: "break-word" }}>
                  {entry.fileName}
                </h4>
                <p style={{ fontSize: 12.5, color: "var(--text-muted)", marginTop: 4 }}>
                  Language: {entry.languageLabel}
                </p>
                {entry.summary && (
                  <p style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 6 }}>
                    {entry.summary}
                  </p>
                )}
              </div>
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: 8,
                  marginTop: 8,
                  flexWrap: "wrap",
                }}
              >
                <span className="skill-tag-emerald">
                  <CheckCircle2 size={13} />
                  <span>{entry.fromBackend ? "Analyzed" : "Session"}</span>
                </span>
                <div style={{ display: "flex", gap: 6 }}>
                  {entry.fromBackend && onOpenHistoryItem && (
                    <button
                      type="button"
                      className="btn-clay-secondary"
                      onClick={() => onOpenHistoryItem(entry.id)}
                    >
                      <Eye size={13} />
                      <span>Open</span>
                    </button>
                  )}
                  {onDeleteHistoryItem && (
                    <button
                      type="button"
                      className="btn-clay-secondary"
                      aria-label={`Delete ${entry.fileName}`}
                      onClick={() => onDeleteHistoryItem(entry.id, entry.fromBackend)}
                    >
                      <Trash2 size={13} />
                    </button>
                  )}
                </div>
              </div>
            </Tilt3DCard>
          ))}
        </div>
      )}
    </motion.div>
  );
}

/**
 * Safety & Help Support View
 */
export function SafetyHelpView() {
  return (
    <motion.div
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4 }}
      style={{ display: "flex", flexDirection: "column", gap: 20 }}
    >
      <div className="safety-clay-card">
        <div className="safety-clay-head">
          <ShieldAlert size={22} />
          <h3>Important Medical Safety Notice</h3>
        </div>
        <p>
          This system is designed for informational assistance only. It does not
          diagnose diseases, prescribe new medicines, change medication dosage,
          or tell users to stop or start medication.
        </p>
        <p>
          If information is unclear or uncertain, it should be verified with a
          qualified healthcare professional.
        </p>
        <p>
          <strong>Emergency:</strong> In an emergency, do not wait for this
          app — call <a href="tel:112">112</a> or your local emergency number
          immediately.
        </p>
      </div>

      <div className="templates-grid-3">
        {[
          {
            icon: <ClayShield3D size={34} />,
            title: "Supported File Formats",
            text: "Upload clear JPG, PNG, WEBP images or PDF documents up to 10 MB.",
          },
          {
            icon: <ClayBulb3D size={34} />,
            title: "Multilingual Output",
            text: "Choose from 50+ Indian and international languages using search.",
          },
          {
            icon: <ClayTarget3D size={34} />,
            title: "Academic Vision AI Project",
            text: "Built to connect cleanly with a Python FastAPI Vision AI service.",
          },
        ].map((card) => (
          <Tilt3DCard
            key={card.title}
            className="clay-card"
            style={{ padding: 22 }}
            intensity={6}
            lift={-4}
          >
            <div className="feature-clay-icon" style={{ marginBottom: 12 }}>
              {card.icon}
            </div>
            <h4
              style={{
                fontFamily: "Plus Jakarta Sans, sans-serif",
                fontSize: 16,
                fontWeight: 700,
              }}
            >
              {card.title}
            </h4>
            <p style={{ fontSize: 13.5, color: "var(--text-secondary)", marginTop: 6 }}>
              {card.text}
            </p>
          </Tilt3DCard>
        ))}
      </div>
    </motion.div>
  );
}

/**
 * Settings & User Profile View with Live 13-Color-Palette Theme Selector
 */
export function SettingsProfileView({
  authUser = null,
  supabaseConfigured = false,
  onOpenAuth,
  onSignOut,
  theme,
  onToggleTheme,
  selectedLanguage,
  palette,
  onSelectPalette,
  visionProvider = "gemini",
  onSelectVisionProvider,
  backendHealth = null,
}) {
  const activePaletteMeta =
    COLOR_PALETTES.find((p) => p.id === palette) || COLOR_PALETTES[0];
  const activeEngineMeta =
    VISION_PROVIDERS.find((p) => p.id === visionProvider) || VISION_PROVIDERS[0];
  const displayName = getUserDisplayName(authUser);
  const [profileForm, setProfileForm] = useState({
    allergiesText: "",
    pregnant: false,
    kidney_issue: false,
    liver_issue: false,
    age: "",
  });
  const [profileStatus, setProfileStatus] = useState("");
  const [profileSaving, setProfileSaving] = useState(false);
  const [retentionMode, setRetentionMode] = useState("keep");
  const [retentionStatus, setRetentionStatus] = useState("");
  const [auditLogs, setAuditLogs] = useState([]);
  const [nlpStatus, setNlpStatus] = useState(null);

  useEffect(() => {
    let active = true;
    fetchUserProfile()
      .then((data) => {
        if (!active || !data) return;
        setProfileForm({
          allergiesText: (data.allergies || []).join(", "),
          pregnant: Boolean(data.pregnant),
          kidney_issue: Boolean(data.kidney_issue),
          liver_issue: Boolean(data.liver_issue),
          age: data.age != null ? String(data.age) : "",
        });
      })
      .catch(() => {});
    fetchRetentionSetting()
      .then((data) => {
        if (active && data?.mode) setRetentionMode(data.mode);
      })
      .catch(() => {});
    fetchAuditLogs()
      .then((rows) => {
        if (active && Array.isArray(rows)) setAuditLogs(rows);
      })
      .catch(() => {});
    fetchNlpStatus()
      .then((data) => {
        if (active && data) setNlpStatus(data);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  const handleRetentionChange = async (nextMode) => {
    setRetentionMode(nextMode);
    setRetentionStatus("");
    const days = nextMode === "keep" ? null : Number(nextMode);
    try {
      await saveRetentionSetting(days);
      setRetentionStatus("Retention setting saved.");
      const rows = await fetchAuditLogs().catch(() => null);
      if (Array.isArray(rows)) setAuditLogs(rows);
    } catch (err) {
      setRetentionStatus(err.message || "Could not update retention.");
    }
  };

  const handleSaveProfile = async (e) => {
    e.preventDefault();
    setProfileSaving(true);
    setProfileStatus("");
    try {
      const allergies = profileForm.allergiesText
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      await saveUserProfile({
        allergies,
        pregnant: Boolean(profileForm.pregnant),
        kidney_issue: Boolean(profileForm.kidney_issue),
        liver_issue: Boolean(profileForm.liver_issue),
        age: profileForm.age !== "" ? Number(profileForm.age) : null,
      });
      setProfileStatus("Health profile saved.");
    } catch (err) {
      setProfileStatus(err.message || "Could not save profile.");
    } finally {
      setProfileSaving(false);
    }
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4 }}
      style={{ display: "flex", flexDirection: "column", gap: 20 }}
    >
      <div className="subpage-header-banner">
        <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
          <img
            src={avatar3d}
            alt=""
            aria-hidden="true"
            style={{
              width: 68,
              height: 68,
              borderRadius: "50%",
              objectFit: "cover",
              border: "3px solid var(--surface)",
              boxShadow: "var(--clay-shadow)",
            }}
          />
          <div>
            <h2>{displayName ? `${displayName} — Settings` : "Demo — not signed in"}</h2>
            <p>
              AI Engine: <strong>{activeEngineMeta.shortLabel}</strong> • Theme:{" "}
              <strong>{activePaletteMeta.name}</strong> (
              {theme === "light" ? "Light Mode" : "Dark Mode"}) • Language:{" "}
              {selectedLanguage?.name}
            </p>
          </div>
        </div>

        {palette !== DEFAULT_PALETTE && (
          <motion.button
            type="button"
            className="btn-clay-secondary"
            onClick={() => onSelectPalette(DEFAULT_PALETTE)}
            whileHover={{ y: -2 }}
            whileTap={{ scale: 0.96 }}
          >
            <RotateCcw size={14} />
            <span>Reset to Default</span>
          </motion.button>
        )}
      </div>

      {/* Account / identity */}
      <div className="clay-card report-panel">
        <div className="card-header-row" style={{ marginBottom: 10 }}>
          <div className="card-title-group">
            <div>
              <h3>Account</h3>
              <p style={{ fontSize: 12.5, color: "var(--text-muted)" }}>
                {authUser
                  ? `Signed in as ${authUser.email || displayName}. Your documents and history are tied to this account.`
                  : supabaseConfigured
                    ? "You are not signed in. Sign in so your documents and history stay private to your account."
                    : "Demo mode — not signed in. Sign-in is not configured in this build (VITE_SUPABASE_URL / VITE_SUPABASE_ANON_KEY are not set). Do not upload real medical reports."}
              </p>
            </div>
          </div>
          <span className="mint-pill">{authUser ? "Signed in" : "Demo"}</span>
        </div>
        {authUser ? (
          <button type="button" className="btn-clay-secondary" onClick={onSignOut}>
            <LogOut size={15} aria-hidden="true" />
            <span>Sign out</span>
          </button>
        ) : (
          <button type="button" className="btn-clay-primary" onClick={onOpenAuth}>
            <LogIn size={15} aria-hidden="true" />
            <span>Sign in</span>
          </button>
        )}
      </div>

      {/* Gemini Vision configuration */}
      <div className="clay-card report-panel">
        <div className="card-header-row" style={{ marginBottom: 14 }}>
          <div className="card-title-group">
            <div
              style={{
                width: 36,
                height: 36,
                borderRadius: 12,
                background: "var(--surface-soft)",
                color: "var(--terracotta)",
                display: "grid",
                placeItems: "center",
              }}
            >
              <Cpu size={19} />
            </div>
            <div>
              <h3>Multimodal Vision AI Engine</h3>
              <p style={{ fontSize: 12.5, color: "var(--text-muted)" }}>
                Choose between Google Gemini Vision and OpenAI GPT-4o for visual document understanding, Q&amp;A, and translation.
              </p>
            </div>
          </div>

          <span className="mint-pill">{activeEngineMeta.shortLabel}</span>
        </div>

        <div className="palette-grid-settings">
          {VISION_PROVIDERS.map((engine) => {
            const isSelected = visionProvider === engine.id;
            const isReady = backendHealth?.available_providers
              ? Boolean(backendHealth.available_providers[engine.id])
              : null;

            return (
              <motion.button
                key={engine.id}
                type="button"
                className={`palette-theme-card ${
                  isSelected ? "is-selected" : ""
                }`}
                onClick={() => onSelectVisionProvider?.(engine.id)}
                whileHover={{ y: -3, scale: 1.01 }}
                whileTap={{ scale: 0.97 }}
                aria-pressed={isSelected}
              >
                <div className="palette-card-top">
                  <span className="palette-code-num">{engine.code}</span>
                  <div className="palette-badges-row">
                    <span
                      className={
                        isSelected
                          ? "mint-pill"
                          : isReady === false
                            ? "palette-rec-pill"
                            : "mint-pill"
                      }
                    >
                      {isReady === null
                        ? engine.badge
                        : isReady
                          ? "Ready"
                          : "Setup Needed"}
                    </span>
                    {isSelected && (
                      <motion.span
                        className="palette-active-check"
                        initial={{ scale: 0 }}
                        animate={{ scale: 1 }}
                        transition={{ type: "spring", stiffness: 420, damping: 20 }}
                      >
                        <Check size={12} strokeWidth={3} />
                      </motion.span>
                    )}
                  </div>
                </div>

                <div className="palette-card-title">{engine.name}</div>
                <div className="palette-card-desc">{engine.description}</div>
              </motion.button>
            );
          })}
        </div>

        {/* Hybrid Biomedical & NLI NLP Pipeline status */}
        <div
          className="next-step-box"
          style={{
            marginTop: 14,
            display: "flex",
            flexWrap: "wrap",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 10,
          }}
        >
          <div>
            <strong>Biomedical &amp; NLI NLP Pipeline:</strong>{" "}
            <span>
              BioBERT (NER) • BART-MNLI (Classification &amp; Safety) • BioGPT (Educational Notes)
            </span>
          </div>
          <span className="mint-pill">
            {nlpStatus?.status_label
              ? `${nlpStatus.status_label}${nlpStatus.error ? ` (${nlpStatus.error})` : ""}`
              : backendHealth?.nlp_models?.ready
              ? `Active (${backendHealth.nlp_models.mode})`
              : "Optional"}
          </span>
        </div>

      </div>

      {/* 13 Color Theme Palettes Picker */}
      <div className="clay-card report-panel">
        <div className="card-header-row" style={{ marginBottom: 14 }}>
          <div className="card-title-group">
            <div
              style={{
                width: 36,
                height: 36,
                borderRadius: 12,
                background: "var(--surface-soft)",
                color: "var(--terracotta)",
                display: "grid",
                placeItems: "center",
              }}
            >
              <Palette size={19} />
            </div>
            <div>
              <h3>Dashboard Color Palettes (Default + 13 Themes)</h3>
              <p style={{ fontSize: 12.5, color: "var(--text-muted)" }}>
                Click any palette below to change the entire website&apos;s
                colors instantly while keeping the layout unchanged.
              </p>
            </div>
          </div>

          <span className="mint-pill">{activePaletteMeta.name}</span>
        </div>

        <div className="palette-grid-settings">
          {COLOR_PALETTES.map((item, idx) => {
            const isSelected = palette === item.id;
            return (
              <motion.button
                key={item.id}
                type="button"
                className={`palette-theme-card ${
                  isSelected ? "is-selected" : ""
                }`}
                onClick={() => onSelectPalette(item.id)}
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.25, delay: idx * 0.025 }}
                whileHover={{ y: -4, scale: 1.015 }}
                whileTap={{ scale: 0.97 }}
                aria-pressed={isSelected}
              >
                <div className="palette-card-top">
                  <span className="palette-code-num">{item.code}</span>
                  <div className="palette-badges-row">
                    {item.badge && (
                      <span
                        className={
                          item.id === DEFAULT_PALETTE
                            ? "mint-pill"
                            : "palette-rec-pill"
                        }
                      >
                        {item.badge}
                      </span>
                    )}
                    {isSelected && (
                      <motion.span
                        className="palette-active-check"
                        initial={{ scale: 0 }}
                        animate={{ scale: 1 }}
                        transition={{ type: "spring", stiffness: 420, damping: 20 }}
                      >
                        <Check size={12} strokeWidth={3} />
                      </motion.span>
                    )}
                  </div>
                </div>

                <div className="palette-swatches-row">
                  {item.swatches.map((hex) => (
                    <span
                      key={hex}
                      className="palette-swatch-circle"
                      style={{ backgroundColor: hex }}
                      title={hex}
                    />
                  ))}
                </div>

                <div className="palette-card-title">{item.name}</div>
                <div className="palette-card-desc">{item.description}</div>
              </motion.button>
            );
          })}
        </div>
      </div>

      <div className="report-split-grid">
        <Tilt3DCard className="clay-card report-panel" intensity={4} lift={-3}>
          <h3 style={{ fontFamily: "Plus Jakarta Sans, sans-serif", marginBottom: 12 }}>
            Appearance Mode
          </h3>
          <p style={{ fontSize: 13.5, color: "var(--text-secondary)", marginBottom: 16 }}>
            Toggle between Light Mode and Dark Mode — works seamlessly with all
            13 color palettes above.
          </p>
          <button
            type="button"
            className="btn-clay-primary"
            onClick={onToggleTheme}
          >
            {theme === "light" ? <Moon size={16} /> : <Sun size={16} />}
            <span>
              Switch to {theme === "light" ? "Dark" : "Light"} Mode
            </span>
          </button>
        </Tilt3DCard>

        <Tilt3DCard className="clay-card report-panel" intensity={4} lift={-3}>
          <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 12 }}>
            <HelpCircle size={18} style={{ color: "var(--emerald)" }} />
            <h3 style={{ fontFamily: "Plus Jakarta Sans, sans-serif" }}>
              FastAPI Connection Info
            </h3>
          </div>
          <p style={{ fontSize: 13.5, color: "var(--text-secondary)" }}>
            Connected API:{" "}
            <code>
              {isApiConfigured()
                ? getApiBaseUrl() || "same-origin (proxy)"
                : "Not configured — set VITE_API_URL"}
            </code>{" "}
            • Selected Engine:{" "}
            <strong>{activeEngineMeta.name}</strong>
            {backendHealth
              ? ` • Backend Default: ${backendHealth.vision_provider} (${backendHealth.vision_model})`
              : " • Start uvicorn on port 8000 if offline."}
          </p>
        </Tilt3DCard>
      </div>

      <Tilt3DCard className="clay-card report-panel" intensity={4} lift={-2}>
        <h3 style={{ fontFamily: "Plus Jakarta Sans, sans-serif", marginBottom: 8 }}>
          Allergy &amp; Health Condition Profile
        </h3>
        <p style={{ fontSize: 13.5, color: "var(--text-secondary)", marginBottom: 14 }}>
          Used to flag potential medicine allergy or condition cautions during prescription analysis.
        </p>
        <form onSubmit={handleSaveProfile} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
            <span className="field-label">Allergies (comma-separated, e.g. Penicillin, Aspirin)</span>
            <input
              type="text"
              value={profileForm.allergiesText}
              onChange={(e) => setProfileForm((p) => ({ ...p, allergiesText: e.target.value }))}
              placeholder="e.g. Penicillin, Sulfa, Ibuprofen"
              style={{ padding: "8px 12px", borderRadius: 8 }}
            />
          </label>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 16, alignItems: "center" }}>
            <label style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
              <input
                type="checkbox"
                checked={profileForm.pregnant}
                onChange={(e) => setProfileForm((p) => ({ ...p, pregnant: e.target.checked }))}
              />
              <span>Pregnant</span>
            </label>
            <label style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
              <input
                type="checkbox"
                checked={profileForm.kidney_issue}
                onChange={(e) => setProfileForm((p) => ({ ...p, kidney_issue: e.target.checked }))}
              />
              <span>Kidney issue</span>
            </label>
            <label style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
              <input
                type="checkbox"
                checked={profileForm.liver_issue}
                onChange={(e) => setProfileForm((p) => ({ ...p, liver_issue: e.target.checked }))}
              />
              <span>Liver issue</span>
            </label>
            <label style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
              <span>Age:</span>
              <input
                type="number"
                min={0}
                max={130}
                value={profileForm.age}
                onChange={(e) => setProfileForm((p) => ({ ...p, age: e.target.value }))}
                style={{ width: 80, padding: "6px 8px", borderRadius: 8 }}
              />
            </label>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <button type="submit" className="btn-clay-primary" disabled={profileSaving}>
              <span>{profileSaving ? "Saving..." : "Save Health Profile"}</span>
            </button>
            {profileStatus && (
              <span style={{ fontSize: 13, color: "var(--emerald)" }}>{profileStatus}</span>
            )}
          </div>
        </form>
      </Tilt3DCard>

      <Tilt3DCard className="clay-card report-panel" intensity={4} lift={-2}>
        <h3 style={{ fontFamily: "Plus Jakarta Sans, sans-serif", marginBottom: 8 }}>
          Data Retention &amp; Privacy
        </h3>
        <p style={{ fontSize: 13.5, color: "var(--text-secondary)", marginBottom: 12 }}>
          Choose how long stored analyses and notifications are kept before automatic cleanup.
        </p>
        <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
          <select
            value={retentionMode}
            onChange={(e) => handleRetentionChange(e.target.value)}
            aria-label="Data retention setting"
          >
            <option value="keep">Keep indefinitely</option>
            <option value="7">7 days</option>
            <option value="30">30 days</option>
            <option value="90">90 days</option>
          </select>
          {retentionStatus && (
            <span style={{ fontSize: 13, color: "var(--emerald)" }}>{retentionStatus}</span>
          )}
        </div>
      </Tilt3DCard>

      <Tilt3DCard className="clay-card report-panel" intensity={4} lift={-2}>
        <h3 style={{ fontFamily: "Plus Jakarta Sans, sans-serif", marginBottom: 8 }}>
          Recent Security Audit Log (Last 50)
        </h3>
        {auditLogs.length === 0 ? (
          <p style={{ fontSize: 13.5, color: "var(--text-secondary)", margin: 0 }}>
            No audit events recorded yet.
          </p>
        ) : (
          <div style={{ maxHeight: 260, overflowY: "auto" }}>
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12.5 }}>
              <thead>
                <tr style={{ textAlign: "left", borderBottom: "1px solid var(--border)" }}>
                  <th style={{ padding: "6px 8px" }}>Action</th>
                  <th style={{ padding: "6px 8px" }}>Resource</th>
                  <th style={{ padding: "6px 8px" }}>IP Hash</th>
                  <th style={{ padding: "6px 8px" }}>Time (UTC)</th>
                </tr>
              </thead>
              <tbody>
                {auditLogs.map((entry) => (
                  <tr key={entry.id} style={{ borderBottom: "1px solid var(--border)" }}>
                    <td style={{ padding: "6px 8px" }}>{entry.action}</td>
                    <td style={{ padding: "6px 8px" }}>{entry.resource_id || "—"}</td>
                    <td style={{ padding: "6px 8px", fontFamily: "monospace" }}>
                      {entry.ip_hash || "—"}
                    </td>
                    <td style={{ padding: "6px 8px" }}>
                      {entry.created_at ? new Date(entry.created_at).toLocaleString() : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Tilt3DCard>
    </motion.div>
  );
}

/**
 * Lab Value Trends View with Recharts line chart, normal reference band, and out-of-range highlights.
 */
export function TrendsView({ theme = "light" }) {
  const [labels, setLabels] = useState([]);
  const [selectedLabel, setSelectedLabel] = useState("");
  const [series, setSeries] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    fetchTrendLabels()
      .then((items) => {
        if (!active) return;
        const list = Array.isArray(items) ? items : [];
        setLabels(list);
        if (list.length > 0) {
          setSelectedLabel(list[0]);
        } else {
          setLoading(false);
        }
      })
      .catch((err) => {
        if (active) {
          setError(err.message || "Could not load available lab trends.");
          setLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!selectedLabel) return;
    let active = true;
    fetchTrendSeries(selectedLabel)
      .then((data) => {
        if (active) {
          setSeries(data);
          setLoading(false);
        }
      })
      .catch((err) => {
        if (active) {
          setError(err.message || "Could not load trend data.");
          setLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, [selectedLabel]);

  const points = series?.points || [];
  const refBounds = points.find((p) => p.ref_low != null && p.ref_high != null);
  const isDark = theme === "dark";
  const gridColor = isDark ? "rgba(255,255,255,0.1)" : "rgba(0,0,0,0.08)";
  const axisColor = isDark ? "#c8b8b0" : "#5a4b52";
  const bandFill = isDark ? "rgba(101, 198, 165, 0.16)" : "rgba(41, 140, 118, 0.14)";

  const renderDot = (props) => {
    const { cx, cy, payload } = props;
    if (cx == null || cy == null) return null;
    const status = (payload?.range_status || "").toLowerCase();
    const outOfRange =
      status === "below_report_range" ||
      status === "above_report_range" ||
      (payload?.ref_low != null && payload.value < payload.ref_low) ||
      (payload?.ref_high != null && payload.value > payload.ref_high);
    return (
      <circle
        key={`${payload.analysis_id}-${payload.date}`}
        cx={cx}
        cy={cy}
        r={outOfRange ? 6 : 4}
        fill={outOfRange ? "#dc2626" : "var(--emerald)"}
        stroke={isDark ? "#1e191b" : "#ffffff"}
        strokeWidth={2}
      />
    );
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4 }}
      style={{ display: "flex", flexDirection: "column", gap: 20 }}
    >
      <div className="subpage-header-banner">
        <div>
          <h2>Lab Value Trends</h2>
          <p>
            Track how your recorded lab values change across multiple reports.
            Informational only — discuss any changes with your doctor.
          </p>
        </div>
      </div>

      <Tilt3DCard className="clay-card report-panel" intensity={4} lift={-2}>
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: 12,
            marginBottom: 16,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <TrendingUp size={18} style={{ color: "var(--emerald)" }} />
            <h3 style={{ margin: 0 }}>Test History</h3>
          </div>

          {labels.length > 0 && (
            <label style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <span className="field-label" style={{ marginBottom: 0 }}>
                Select Test
              </span>
              <select
                value={selectedLabel}
                onChange={(e) => { setLoading(true); setError(""); setSelectedLabel(e.target.value); }}
              >
                {labels.map((lbl) => (
                  <option key={lbl} value={lbl}>
                    {lbl}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>

        {error && (
          <div className="next-step-box" style={{ color: "#dc2626" }}>
            {error}
          </div>
        )}

        {!loading && !error && labels.length === 0 && (
          <div className="next-step-box">
            Upload at least 2 lab reports containing the same test to view a trend chart.
          </div>
        )}

        {!loading && !error && points.length === 1 && (
          <div className="next-step-box" style={{ marginBottom: 14 }}>
            Only 1 report with {selectedLabel || "this test"} so far
            {points[0]?.date ? ` (${points[0].date})` : ""}. Upload one more
            report with the same test and the trend line will appear here.
          </div>
        )}

        {!loading && points.length > 0 && (
          <>
            {series?.summary && (
              <p
                style={{
                  fontSize: 14,
                  color: "var(--text-primary)",
                  marginBottom: 14,
                  fontWeight: 500,
                }}
              >
                {series.summary}
              </p>
            )}

            <div style={{ width: "100%", height: 320 }}>
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={points} margin={{ top: 10, right: 20, left: 0, bottom: 10 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
                  <XAxis dataKey="date" stroke={axisColor} fontSize={12} />
                  <YAxis stroke={axisColor} fontSize={12} domain={["auto", "auto"]} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: isDark ? "#2c2427" : "#ffffff",
                      borderColor: gridColor,
                      color: isDark ? "#fff5ee" : "#2b2226",
                      borderRadius: 10,
                    }}
                    formatter={(val, _name, props) => [
                      `${val} ${props?.payload?.unit || ""}`.trim(),
                      selectedLabel,
                    ]}
                  />
                  {refBounds && (
                    <ReferenceArea
                      y1={refBounds.ref_low}
                      y2={refBounds.ref_high}
                      fill={bandFill}
                      ifOverflow="extendDomain"
                    />
                  )}
                  <Line
                    type="monotone"
                    dataKey="value"
                    stroke="var(--emerald)"
                    strokeWidth={2.5}
                    dot={renderDot}
                    activeDot={{ r: 7 }}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </>
        )}
      </Tilt3DCard>
    </motion.div>
  );
}
