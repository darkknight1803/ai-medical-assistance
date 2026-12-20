import { useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import {
  AlertTriangle,
  ArrowRight,
  Check,
  ChevronDown,
  FileSpreadsheet,
  FileText,
  Loader2,
  Pill,
  Search,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import uploadCloud3d from "../assets/3d/upload-cloud-3d.jpg";
import { getReportLabels, normalizeReportLangCode } from "../i18n/reportLabels";
import { VISION_PROVIDERS } from "../services/api";
import { ProviderErrorCard, StructuredFindingsView } from "./AnalysisFindings";
import VoiceAssistant from "./VoiceAssistant";
import EmergencyBanner from "./EmergencyBanner";
import Tilt3DCard from "./Tilt3DCard";

/**
 * Interactive 3D Claymorphism Upload Studio with dropzone corner brackets,
 * bouncy 3D cloud drag feedback, animated document pills, and result reveal.
 */
function UploadWorkspace({
  file,
  imagePreviewUrl,
  documentType,
  onSelectDocumentType,
  language,
  languageSearch,
  onLanguageSearchChange,
  onClearLanguageSearch,
  filteredLanguages,
  selectedLanguage,
  onLanguageChange,
  onFileInputChange,
  onFileDrop,
  onRemoveFile,
  message,
  isAnalyzing,
  uploadProgress = 0,
  analysisStarted,
  analysisResult = null,
  analysisError = null,
  backendHealth = null,
  visionProvider = "gemini",
  apiConfigured = true,
  apiError = null,
  requiresSignIn = false,
  onOpenAuth,
  onAnalyze,
  onOpenDetailedReport,
  onOpenSettings,
}) {
  const [isDragging, setIsDragging] = useState(false);
  const [activeBoxKey, setActiveBoxKey] = useState(null);
  const [selectedItemRequest, setSelectedItemRequest] = useState(null);
  const activeEngineMeta =
    VISION_PROVIDERS.find((p) => p.id === visionProvider) || VISION_PROVIDERS[0];
  const analysisBlockedReason = !apiConfigured
    ? apiError || "Backend is not configured for this deployment."
    : requiresSignIn
      ? "Sign in before analysing a document so it stays private to your account."
      : null;

  const handleDragOver = (event) => {
    event.preventDefault();
    if (!isDragging) setIsDragging(true);
  };

  const handleDragLeave = (event) => {
    event.preventDefault();
    setIsDragging(false);
  };

  const handleDrop = (event) => {
    event.preventDefault();
    setIsDragging(false);
    const dropped = event.dataTransfer?.files?.[0] || null;
    if (dropped) {
      onFileDrop(dropped);
    }
  };

  return (
    <Tilt3DCard className="clay-card upload-studio-card" intensity={2.5} lift={-2}>
      <div className="card-header-row">
        <div className="card-title-group">
          <motion.div
            whileHover={{ rotate: -8, scale: 1.08 }}
            style={{
              width: 34,
              height: 34,
              borderRadius: 11,
              background: "var(--surface-soft)",
              color: "var(--terracotta)",
              display: "grid",
              placeItems: "center",
            }}
          >
            <FileText size={18} />
          </motion.div>
          <div>
            <h3>Upload Medical Document</h3>
            <p style={{ fontSize: 12.5, color: "var(--text-muted)" }}>
              Upload your medical report or doctor&apos;s prescription as an
              image or PDF.
            </p>
          </div>
        </div>
      </div>

      <div className="upload-studio-grid">
        {/* Left: 3D Dropzone + Previews */}
        <div>
          <label
            className={`clay-dropzone ${isDragging ? "is-dragging" : ""} ${
              file ? "has-file" : ""
            }`}
            onDragOver={handleDragOver}
            onDragLeave={handleDragLeave}
            onDrop={handleDrop}
          >
            <span className="drop-corner corner-tl" aria-hidden="true" />
            <span className="drop-corner corner-tr" aria-hidden="true" />
            <span className="drop-corner corner-bl" aria-hidden="true" />
            <span className="drop-corner corner-br" aria-hidden="true" />

            <motion.div
              className="dropzone-3d-cloud-wrap"
              animate={
                isDragging
                  ? { y: -10, scale: 1.1, rotate: [0, -4, 4, 0] }
                  : { y: [0, -5, 0], scale: 1, rotate: 0 }
              }
              transition={
                isDragging
                  ? { duration: 0.45, repeat: Infinity, repeatType: "reverse" }
                  : { duration: 3.2, repeat: Infinity, ease: "easeInOut" }
              }
            >
              <img
                src={uploadCloud3d}
                alt="3D coral upload cloud"
                className="dropzone-3d-cloud-img"
              />
            </motion.div>

            <h4>{file ? file.name : "Drag & drop your medical document here"}</h4>
            <p>JPG, PNG, WEBP or PDF • Maximum 10 MB per file • Multiple documents supported</p>

            <motion.span
              className="dropzone-browse-pill"
              whileHover={{ scale: 1.05 }}
            >
              <FileText size={13} />
              {file ? "Change File" : "Browse Files"}
            </motion.span>

            <input
              type="file"
              accept=".jpg,.jpeg,.png,.webp,.pdf"
              multiple
              onChange={onFileInputChange}
            />
          </label>

          <AnimatePresence>
            {imagePreviewUrl && (
              <motion.div
                key="img-preview"
                className="preview-card"
                initial={{ opacity: 0, y: 12, scale: 0.96 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                exit={{ opacity: 0, y: -8, scale: 0.96 }}
                transition={{ duration: 0.35, ease: [0.22, 1, 0.36, 1] }}
              >
                <div className="preview-card-head">
                  <span>Document Preview</span>
                  <span className="mint-pill">Image Ready</span>
                </div>
                <motion.img
                  src={imagePreviewUrl}
                  alt="Medical document preview"
                  className="preview-img"
                  whileHover={{ scale: 1.02 }}
                  transition={{ duration: 0.25 }}
                />
              </motion.div>
            )}

            {file && file.type === "application/pdf" && (
              <motion.div
                key="pdf-preview"
                className="pdf-file-box"
                initial={{ opacity: 0, y: 12, scale: 0.96 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                exit={{ opacity: 0, y: -8, scale: 0.96 }}
                transition={{ duration: 0.35 }}
              >
                <motion.div
                  className="pdf-badge-3d"
                  animate={{ y: [0, -3, 0] }}
                  transition={{ duration: 2.2, repeat: Infinity }}
                >
                  <FileText size={20} />
                </motion.div>
                <div>
                  <strong>PDF document selected</strong>
                  <p>{file.name}</p>
                </div>
              </motion.div>
            )}
          </AnimatePresence>

          <AnimatePresence>
            {file && (
              <motion.button
                type="button"
                className="remove-file-btn"
                onClick={onRemoveFile}
                initial={{ opacity: 0, scale: 0.9 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0, scale: 0.9 }}
                whileHover={{ scale: 1.03, x: 2 }}
                whileTap={{ scale: 0.95 }}
              >
                <Trash2 size={13} />
                <span>Remove Document</span>
              </motion.button>
            )}
          </AnimatePresence>
        </div>

        {/* Right: Document Type + Language + Analyse */}
        <div className="studio-controls">
          <div>
            <div className="field-label">
              <span>Document Type</span>
              <span className="field-hint">Select format</span>
            </div>

            <div
              className="doc-pill-group"
              role="radiogroup"
              aria-label="Document Type"
            >
              {[
                { value: "Medical Report", icon: FileSpreadsheet },
                { value: "Prescription", icon: Pill },
              ].map(({ value, icon: DocIcon }) => {
                const isActive = documentType === value;
                return (
                  <motion.button
                    key={value}
                    type="button"
                    role="radio"
                    aria-checked={isActive}
                    className={`doc-pill-btn ${isActive ? "is-active" : ""}`}
                    onClick={() => onSelectDocumentType(value)}
                    whileHover={{ y: -1 }}
                    whileTap={{ scale: 0.96 }}
                  >
                    {isActive && (
                      <motion.span
                        layoutId="docTypePillBg"
                        className="doc-pill-active-bg"
                        transition={{
                          type: "spring",
                          stiffness: 380,
                          damping: 28,
                        }}
                      />
                    )}
                    <span className="doc-pill-label">
                      <motion.span
                        animate={{ rotate: isActive ? [0, -10, 0] : 0 }}
                        transition={{ duration: 0.35 }}
                        style={{ display: "inline-flex" }}
                      >
                        <DocIcon size={15} />
                      </motion.span>
                      <span>{value}</span>
                    </span>
                  </motion.button>
                );
              })}
            </div>
          </div>

          <div>
            <div className="field-label">
              <label htmlFor="language-select" style={{ margin: 0 }}>
                Explanation Language
              </label>
              <span className="field-hint">
                {filteredLanguages.length} available
              </span>
            </div>

            <div className="clay-input-row">
              <Search size={15} style={{ color: "var(--text-muted)", flexShrink: 0 }} />
              <input
                type="text"
                placeholder="Search language..."
                value={languageSearch}
                onChange={(e) => onLanguageSearchChange(e.target.value)}
                aria-label="Search language"
              />
              <AnimatePresence>
                {languageSearch && (
                  <motion.button
                    type="button"
                    className="clear-input-btn"
                    onClick={onClearLanguageSearch}
                    aria-label="Clear language search"
                    initial={{ scale: 0.6, opacity: 0, rotate: -90 }}
                    animate={{ scale: 1, opacity: 1, rotate: 0 }}
                    exit={{ scale: 0.6, opacity: 0, rotate: 90 }}
                  >
                    <X size={12} />
                  </motion.button>
                )}
              </AnimatePresence>
            </div>

            <div className="clay-select-wrap">
              <select
                id="language-select"
                value={language}
                onChange={onLanguageChange}
              >
                {filteredLanguages.length > 0 ? (
                  filteredLanguages.map((item) => (
                    <option key={item.code} value={item.code}>
                      {item.name} — {item.nativeName}
                    </option>
                  ))
                ) : (
                  <option disabled>No language found</option>
                )}
              </select>
              <span className="clay-select-chevron" aria-hidden="true">
                <ChevronDown size={16} />
              </span>
            </div>

            {selectedLanguage && (
              <motion.div
                key={selectedLanguage.code}
                className="selected-lang-chip"
                initial={{ opacity: 0, y: -5, scale: 0.97 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                transition={{ duration: 0.25 }}
              >
                <motion.span
                  initial={{ scale: 0 }}
                  animate={{ scale: 1 }}
                  transition={{ type: "spring", stiffness: 450, damping: 18 }}
                  style={{ display: "inline-flex" }}
                >
                  <Check size={14} strokeWidth={2.8} />
                </motion.span>
                <span>
                  Selected Language: <strong>{selectedLanguage.name}</strong> —{" "}
                  <strong>{selectedLanguage.nativeName}</strong>
                </span>
              </motion.div>
            )}
          </div>

          <AnimatePresence>
            {message && (
              <motion.div
                className="alert-clay-banner"
                role="alert"
                initial={{ opacity: 0, x: -8, scale: 0.98 }}
                animate={{ opacity: 1, x: [0, -4, 4, 0], scale: 1 }}
                exit={{ opacity: 0, y: -6, scale: 0.98 }}
                transition={{ duration: 0.35 }}
              >
                <AlertTriangle size={17} style={{ flexShrink: 0 }} />
                <span>{message}</span>
              </motion.div>
            )}
          </AnimatePresence>

          <p className="ai-processing-note" role="note">
            Your document is sent to {activeEngineMeta.name} (an external AI
            provider) for analysis. This is informational only and does not
            replace medical advice. In an emergency, do not wait for this app
            — call <strong>112</strong> or your local emergency number.
          </p>

          {analysisBlockedReason && !isAnalyzing && (
            <p className="analysis-blocked-note" role="status">
              {analysisBlockedReason}{" "}
              {requiresSignIn && (
                <button
                  type="button"
                  className="text-link-btn"
                  style={{ display: "inline", padding: 0, fontSize: 12.5 }}
                  onClick={onOpenAuth}
                >
                  Sign in
                </button>
              )}
            </p>
          )}

          <motion.button
            type="button"
            className="analyze-clay-btn sheen-btn"
            onClick={onAnalyze}
            disabled={isAnalyzing || Boolean(analysisBlockedReason)}
            whileHover={isAnalyzing ? {} : { y: -2, scale: 1.02 }}
            whileTap={isAnalyzing ? {} : { scale: 0.96 }}
          >
            {isAnalyzing ? (
              <>
                <Loader2 size={17} className="spin-icon" />
                <span>
                  {uploadProgress < 100
                    ? `Uploading Document (${uploadProgress}%)...`
                    : "Running Vision AI & Validation..."}
                </span>
                <span
                  className="analyze-progress-bar"
                  style={{ width: `${Math.max(12, uploadProgress)}%` }}
                />
              </>
            ) : (
              <>
                <motion.span
                  animate={{ rotate: [0, 15, -15, 0] }}
                  transition={{ duration: 3, repeat: Infinity, ease: "easeInOut" }}
                  style={{ display: "inline-flex" }}
                >
                  <Sparkles size={16} />
                </motion.span>
                <span>Analyse Document</span>
                <ArrowRight size={16} />
              </>
            )}
          </motion.button>

          {isAnalyzing && (
            <div className="upload-progress-wrap" aria-live="polite">
              <div className="upload-progress-track">
                <div
                  className="upload-progress-fill"
                  style={{ width: `${Math.max(8, uploadProgress)}%` }}
                />
              </div>
              <span style={{ fontSize: 11.5, color: "var(--text-muted)" }}>
                {uploadProgress < 100
                  ? `Transferring file securely (${uploadProgress}%)`
                  : "Preprocessing pages & calling multimodal Vision AI..."}
              </span>
            </div>
          )}

          <p className="preview-disclaimer">
            <span>
              Engine: <strong>{activeEngineMeta.shortLabel}</strong>
              {backendHealth
                ? ` • Backend ${
                    backendHealth.provider_configured ? "Ready" : "Check Settings"
                  }`
                : ""}
            </span>
            {onOpenSettings && (
              <>
                {" "}
                •{" "}
                <button
                  type="button"
                  className="text-link-btn"
                  style={{ display: "inline", padding: 0, fontSize: 11.5 }}
                  onClick={onOpenSettings}
                >
                  Switch in Settings
                </button>
              </>
            )}
          </p>
        </div>
      </div>

      {/* Honest Error / Provider Setup Card */}
      <AnimatePresence>
        {analysisError && !isAnalyzing && (
          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 8 }}
            transition={{ duration: 0.3 }}
          >
            <ProviderErrorCard error={analysisError} onRetry={onAnalyze} />
          </motion.div>
        )}
      </AnimatePresence>

      {/* Analysis Result Panel */}
      <AnimatePresence>
        {analysisStarted && analysisResult && (() => {
          const resultLang = normalizeReportLangCode(analysisResult?.language || language || "en");
          const labels = getReportLabels(resultLang);
          const docTypeDisplay =
            labels.documentTypes?.[analysisResult.document_type] || analysisResult.document_type;
          return (
            <motion.div
              className="result-clay-card"
              initial={{ opacity: 0, y: 18, scale: 0.97 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: 10, scale: 0.97 }}
              transition={{ duration: 0.4, ease: [0.22, 1, 0.36, 1] }}
            >
              <div
                className="result-head-row"
                style={{ justifyContent: "space-between", flexWrap: "wrap" }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                  <motion.div
                    className="result-check-3d"
                    initial={{ scale: 0.5, rotate: -20 }}
                    animate={{ scale: 1, rotate: 0 }}
                    transition={{ type: "spring", stiffness: 380, damping: 18 }}
                  >
                    <Check size={20} strokeWidth={3} />
                  </motion.div>
                  <div>
                    <h4>{labels.analysisComplete}</h4>
                    <p>
                      {labels.formatProcessedSummary(
                        analysisResult.page_count,
                        analysisResult.tests?.length || 0,
                        analysisResult.medicines?.length || 0,
                        analysisResult.diagrams?.length || 0
                      )}
                    </p>
                  </div>
                </div>

                {onOpenDetailedReport && (
                  <button
                    type="button"
                    className="btn-clay-primary"
                    onClick={onOpenDetailedReport}
                  >
                    <span>{labels.fullReportAndChat}</span>
                    <ArrowRight size={15} />
                  </button>
                )}
              </div>

              {analysisResult.emergency_alert && (
                <div style={{ marginTop: 14 }}>
                  <EmergencyBanner alert={analysisResult.emergency_alert} />
                </div>
              )}

              <div style={{ marginTop: 14 }}>
                <VoiceAssistant
                  key={`${analysisResult?.analysis_id || ""}-${language}`}
                  analysis={analysisResult}
                  languageCode={language}
                  visionProvider={visionProvider}
                  requiresSignIn={requiresSignIn}
                  onOpenAuth={onOpenAuth}
                  activeBoxKey={activeBoxKey}
                  selectedItemRequest={selectedItemRequest}
                />
              </div>

              <div className="result-tiles-grid">
                {[
                  { label: labels.detectedType, value: docTypeDisplay },
                  {
                    label: labels.languageTile,
                    value: `${selectedLanguage?.name} — ${selectedLanguage?.nativeName}`,
                  },
                  {
                    label: labels.pagesTile,
                    value: labels.formatPageCount(analysisResult.page_count),
                  },
                  {
                    label: labels.clarityScore,
                    value: `${Math.round((analysisResult.quality_summary?.quality_score || 0) * 100)}%`,
                  },
                ].map((tile, idx) => (
                  <motion.div
                    key={tile.label}
                    className="result-clay-tile"
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ duration: 0.3, delay: idx * 0.07 }}
                    whileHover={{ y: -2 }}
                  >
                    <span>{tile.label}</span>
                    <strong>{tile.value}</strong>
                  </motion.div>
                ))}
              </div>

              <div style={{ marginTop: 14 }}>
                <StructuredFindingsView
                  analysis={analysisResult}
                  targetLanguageCode={language}
                  compact
                  activeBoxKey={activeBoxKey}
                  onSelectBox={setActiveBoxKey}
                  onExplainItem={(payload) =>
                    setSelectedItemRequest({ ...payload, nonce: Date.now() })
                  }
                  visionProvider={visionProvider}
                />
              </div>

              <div className="next-step-box">
                <strong>{labels.importantLabel}</strong>{" "}
                {resultLang !== "en" &&
                /^Informational assistance only\./i.test(analysisResult.disclaimer || "")
                  ? labels.verifiedDisclaimer
                  : analysisResult.disclaimer}
              </div>
            </motion.div>
          );
        })()}
      </AnimatePresence>
    </Tilt3DCard>
  );
}

export default UploadWorkspace;
