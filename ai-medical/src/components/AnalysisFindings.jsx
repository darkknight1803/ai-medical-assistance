import { useEffect, useState } from "react";
import {
  AlertTriangle,
  Calendar,
  CheckCircle2,
  ClipboardList,
  Clock,
  Download,
  FlaskConical,
  Image as ImageIcon,
  Languages,
  Loader2,
  MessageCircle,
  Mic,
  Pill,
  RefreshCw,
  Send,
  ShieldAlert,
  Stethoscope,
  User,
  Volume2,
} from "lucide-react";
import {
  formatTimingLocalized,
  getMedicineFormLocalized,
  getReportLabels,
  normalizeReportLangCode,
} from "../i18n/reportLabels";
import { askDocumentChat, translateUiStrings } from "../services/api";
import EmergencyBanner from "./EmergencyBanner";

const RANGE_CLASSES = {
  within_report_range: "is-good",
  below_report_range: "is-flag",
  above_report_range: "is-flag",
  range_not_provided: "is-neutral",
  invalid_range: "is-warn",
  unknown: "is-warn",
};

/**
 * Displays honest, actionable feedback when FastAPI returns an error or
 * when the backend Vision AI key/server is not configured yet.
 */
export function ProviderErrorCard({ error, onRetry }) {
  if (!error) return null;

  const isProviderMissing = error.code === "vision_provider_not_configured";
  const validated = error.validatedDocument;

  return (
    <div className="provider-notice-card" role="alert">
      <div className="provider-notice-header">
        <div>
          <h4>
            {isProviderMissing
              ? "Document Validated — Configure Vision AI to Run Extraction"
              : "Backend Request Notice"}
          </h4>
          <p>{error.message}</p>
        </div>
        {onRetry && (
          <button
            type="button"
            className="btn-clay-secondary"
            onClick={onRetry}
            style={{ flexShrink: 0 }}
          >
            <RefreshCw size={14} />
            <span>Retry</span>
          </button>
        )}
      </div>

      {validated && (
        <div className="tag-cloud">
          <span className="skill-tag-emerald">
            <CheckCircle2 size={13} />
            <span>Validated: {validated.filename}</span>
          </span>
          <span className="mint-pill">
            {validated.detected_mime} • {validated.page_count} page(s)
          </span>
        </div>
      )}

      {isProviderMissing && (
        <div className="next-step-box" style={{ marginTop: 4 }}>
          <strong>How to enable live Vision AI:</strong> Set{" "}
          <code>GEMINI_API_KEY</code> or <code>OPENAI_API_KEY</code> in{" "}
          <code>backend/.env</code>, then restart FastAPI and click{" "}
          <strong>Retry</strong>.
        </div>
      )}
    </div>
  );
}

/**
 * Displays extracted lab tests, prescription medicines, diagram blocks,
 * quality warnings, and translated summaries cleanly without fabricating data.
 */
export function StructuredFindingsView({
  analysis,
  translatedResult = null,
  compact = false,
  activeBoxKey = null,
  onSelectBox,
  onExplainItem,
  onTranslateLanguage,
  isTranslating = false,
  translateError = "",
  targetLanguageCode = "en",
  availableLanguages = [],
  onChangeTargetLanguage,
  visionProvider = "gemini",
}) {
  const [dynamicLabelState, setDynamicLabelState] = useState({
    language: "",
    strings: {},
  });
  const [docScopeFilter, setDocScopeFilter] = useState("all");
  const [editedTests, setEditedTests] = useState({});
  const [editingTestKey, setEditingTestKey] = useState(null);
  const [draftTestValue, setDraftTestValue] = useState("");
  const [editedMeds, setEditedMeds] = useState({});
  const [editingMedKey, setEditingMedKey] = useState(null);
  const [draftMedValue, setDraftMedValue] = useState("");

  const recomputeRangeStatus = (rawVal, refRange, fallbackStatus) => {
    const num = Number(rawVal);
    if (Number.isNaN(num) || rawVal === "" || rawVal == null) return fallbackStatus;
    const low = refRange?.lower;
    const high = refRange?.upper;
    if (low == null && high == null) return "range_not_provided";
    if (low != null && num < low) return "below_report_range";
    if (high != null && num > high) return "above_report_range";
    return "within_report_range";
  };

  const isLowReliability = (rel) => {
    const r = String(rel || "").toLowerCase();
    return r === "low" || r === "needs_verification" || r === "unreadable_flagged";
  };

  const activeLang = normalizeReportLangCode(
    translatedResult?.target_language_code ||
      translatedResult?.target_language ||
      analysis?.language ||
      targetLanguageCode ||
      "en"
  );
  const baseLabels = getReportLabels(activeLang);
  const labels =
    activeLang === "en"
      ? baseLabels
      : {
          ...baseLabels,
          ...(dynamicLabelState.language === activeLang
            ? dynamicLabelState.strings
            : {}),
        };

  const dynamicText = (key, fallback) =>
    dynamicLabelState.language === activeLang &&
    typeof dynamicLabelState.strings[key] === "string"
      ? dynamicLabelState.strings[key]
      : fallback;

  useEffect(() => {
    let active = true;
    if (activeLang === "en") {
      return () => {
        active = false;
      };
    }

    const catalog = {
      analysisComplete: baseLabels.analysisComplete,
      fullReportAndChat: baseLabels.fullReportAndChat,
      detectedType: baseLabels.detectedType,
      languageTile: baseLabels.languageTile,
      pagesTile: baseLabels.pagesTile,
      clarityScore: baseLabels.clarityScore,
      importantLabel: baseLabels.importantLabel,
      safetyVerificationLabel: baseLabels.safetyVerificationLabel,
      verifiedDisclaimer: baseLabels.verifiedDisclaimer,
      noSummaryReturned: baseLabels.noSummaryReturned,
      explanationLanguage: baseLabels.explanationLanguage,
      translating: baseLabels.translating,
      translateSafely: baseLabels.translateSafely,
      visitOverviewTitle: baseLabels.visitOverviewTitle,
      patientName: baseLabels.patientName,
      doctorClinic: baseLabels.doctorClinic,
      visitDate: baseLabels.visitDate,
      healthReasonSymptoms: baseLabels.healthReasonSymptoms,
      advisedTestsTitle: baseLabels.advisedTestsTitle(0).replace(" (0)", ""),
      measuredVitalsTitle: baseLabels.measuredVitalsTitle(0).replace(" (0)", ""),
      medicinesScheduleTitle: baseLabels.medicinesScheduleTitle(0).replace(" (0)", ""),
      unclearAskDoctor: baseLabels.unclearAskDoctor,
      refLabel: baseLabels.refLabel,
      usedForContains: baseLabels.usedForContains,
      medicineNameUnclear: baseLabels.medicineNameUnclear,
      howMuchDose: baseLabels.howMuchDose,
      whenToTake: baseLabels.whenToTake,
      howManyDays: baseLabels.howManyDays,
      confirmWithDoctor: baseLabels.confirmWithDoctor,
      askDoctorOrPharmacist: baseLabels.askDoctorOrPharmacist,
      asAdvisedByDoctor: baseLabels.asAdvisedByDoctor,
      specialNote: baseLabels.specialNote,
      unclearHandwritingPrefix: baseLabels.unclearHandwritingPrefix,
      vsPass2Read: baseLabels.vsPass2Read,
      diagramsTitle: baseLabels.diagramsTitle(0).replace(" (0)", ""),
      aiRedrawnCaption: baseLabels.aiRedrawnCaption,
      connectionsLabel: baseLabels.connectionsLabel,
      askQuestionsTitle: baseLabels.askQuestionsTitle,
      groundedOnlyBadge: baseLabels.groundedOnlyBadge,
      chatSafetySubtext: baseLabels.chatSafetySubtext,
      groundedIn: baseLabels.groundedIn,
      chatPlaceholder: baseLabels.chatPlaceholder,
      checking: baseLabels.checking,
      askButton: baseLabels.askButton,
    };

    translateUiStrings(catalog, activeLang, visionProvider)
      .then((result) => {
        if (active) {
          setDynamicLabelState({
            language: activeLang,
            strings: result.strings || {},
          });
        }
      })
      .catch(() => {
        if (active) setDynamicLabelState({ language: activeLang, strings: {} });
      });
    return () => {
      active = false;
    };
  }, [activeLang, visionProvider]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!analysis) return null;

  const summaryText =
    translatedResult?.translated_summary || analysis.summary || labels.noSummaryReturned;
  const meta = analysis.metadata || {};
  const tests = analysis.tests || [];
  const medicines = analysis.medicines || [];
  const diagrams = analysis.diagrams || [];
  const advisedTests =
    (translatedResult?.translated_advised_tests?.length
      ? translatedResult.translated_advised_tests
      : meta.advised_tests) || [];
  const complaints =
    (translatedResult?.translated_complaints?.length
      ? translatedResult.translated_complaints
      : meta.chief_complaints) || [];
  const rawDisclaimer =
    translatedResult?.translated_disclaimer || analysis.disclaimer || "";
  const disclaimerText =
    activeLang !== "en" && /^Informational assistance only\./i.test(rawDisclaimer)
      ? labels.verifiedDisclaimer
      : rawDisclaimer;
  const docTypeLabel =
    labels.documentTypes?.[analysis.document_type] ||
    analysis.document_type.replace("_", " ");
  const qualityWarnings = analysis.quality_summary?.warnings || [];
  const allWarnings = [
    ...new Set(
      translatedResult?.translated_warnings?.length
        ? translatedResult.translated_warnings
        : [...(analysis.warnings || []), ...qualityWarnings]
    ),
  ];

  const doctorDisplay =
    [meta.doctor_name, meta.clinic_name].filter(Boolean).join(" • ") || null;
  const patientDisplay = meta.patient_name
    ? `${meta.patient_name}${meta.patient_age_sex ? ` (${meta.patient_age_sex})` : ""}`
    : meta.patient_age_sex || null;

  const hasCriticalTest = tests.some((t) => Boolean(t.critical));

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      {hasCriticalTest && (
        <div
          role="alert"
          style={{
            display: "flex",
            alignItems: "center",
            gap: 10,
            padding: "12px 16px",
            borderRadius: 12,
            background: "rgba(220, 38, 38, 0.14)",
            border: "1px solid rgba(220, 38, 38, 0.45)",
            color: "#dc2626",
            fontWeight: 600,
            fontSize: "0.92rem",
          }}
        >
          <AlertTriangle size={18} />
          <span>This value is far outside the usual range. Please contact a doctor soon.</span>
        </div>
      )}
      {/* Re-translation Controls (Full view) */}
      {!compact && onTranslateLanguage && (
        <div
          className="clay-sub-strip"
          style={{
            display: "flex",
            flexWrap: "wrap",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 10,
            padding: "10px 14px",
            borderRadius: 14,
            background: "var(--surface-elevated)",
            border: "1px solid var(--border)",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <Languages size={16} color="var(--terracotta)" />
            <span style={{ fontSize: 13, fontWeight: 700 }}>
              {labels.explanationLanguage}
            </span>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
            <select
              value={targetLanguageCode}
              onChange={(e) => onChangeTargetLanguage?.(e.target.value)}
              aria-label={labels.explanationLanguage}
              style={{
                padding: "6px 10px",
                borderRadius: 10,
                border: "1px solid var(--border)",
                background: "var(--bg-card)",
                color: "var(--text-primary)",
                fontSize: 13,
              }}
            >
              {availableLanguages.map((lang) => (
                <option key={lang.code} value={lang.code}>
                  {lang.name} ({lang.nativeName})
                </option>
              ))}
            </select>

            <button
              type="button"
              className="btn-clay-secondary"
              disabled={isTranslating}
              onClick={() => onTranslateLanguage(targetLanguageCode)}
            >
              {isTranslating ? (
                <>
                  <Loader2 size={14} className="spin-icon" />
                  <span>{labels.translating}</span>
                </>
              ) : (
                <span>{labels.translateSafely}</span>
              )}
            </button>
          </div>
        </div>
      )}

      {translateError && (
        <div className="alert-clay-banner" role="alert">
          <AlertTriangle size={15} />
          <span>{translateError}</span>
        </div>
      )}

      {translatedResult?.preserved_notice && (
        <div className="selected-lang-chip">
          <CheckCircle2 size={14} />
          <span>{translatedResult.preserved_notice}</span>
        </div>
      )}

      {(analysis.source_documents?.length || 0) > 1 && (
        <div className="voice-segment-tabs" aria-label="Filter by uploaded document">
          <button
            type="button"
            className={`filter-pill-btn ${docScopeFilter === "all" ? "is-active" : ""}`}
            onClick={() => setDocScopeFilter("all")}
          >
            All Documents ({analysis.source_documents.length})
          </button>
          {analysis.source_documents.map((doc) => (
            <button
              key={doc.document_id}
              type="button"
              className={`filter-pill-btn ${docScopeFilter === doc.filename ? "is-active" : ""}`}
              onClick={() => setDocScopeFilter(doc.filename)}
            >
              {doc.filename}
            </button>
          ))}
        </div>
      )}

      {/* Senior-Friendly Visit Overview Banner */}
      <div className="visit-overview-card">
        <div className="finding-row-head" style={{ marginBottom: 10 }}>
          <strong style={{ fontSize: 16 }}>{labels.visitOverviewTitle}</strong>
          <span className="mint-pill">
            Gemini Vision • {docTypeLabel}
          </span>
        </div>

        {(patientDisplay || doctorDisplay || meta.document_date || complaints.length > 0) && (
          <div className="visit-meta-grid">
            {patientDisplay && (
              <div className="visit-meta-tile">
                <span className="visit-meta-label">
                  <User size={13} /> {labels.patientName}
                </span>
                <strong>{patientDisplay}</strong>
              </div>
            )}
            {doctorDisplay && (
              <div className="visit-meta-tile">
                <span className="visit-meta-label">
                  <Stethoscope size={13} /> {labels.doctorClinic}
                </span>
                <strong>{doctorDisplay}</strong>
              </div>
            )}
            {meta.document_date && (
              <div className="visit-meta-tile">
                <span className="visit-meta-label">
                  <Calendar size={13} /> {labels.visitDate}
                </span>
                <strong>{meta.document_date}</strong>
              </div>
            )}
            {complaints.length > 0 && (
              <div className="visit-meta-tile">
                <span className="visit-meta-label">
                  <ClipboardList size={13} /> {labels.healthReasonSymptoms}
                </span>
                <strong>{complaints.join(", ")}</strong>
              </div>
            )}
          </div>
        )}

        <p className="summary-easy-text">{summaryText}</p>
      </div>

      {allWarnings.length > 0 && (
        <div className="alert-clay-banner" role="status">
          <AlertTriangle size={16} style={{ flexShrink: 0 }} />
          <span>{allWarnings.join(" • ")}</span>
        </div>
      )}

      {/* Tests Recommended by Doctor (Advised Orders) */}
      {advisedTests.length > 0 && (
        <div className="advised-tests-card">
          <div className="field-label" style={{ marginBottom: 8 }}>
            <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
              <ClipboardList size={15} color="var(--emerald)" />
              <strong>
                {dynamicText("advisedTestsTitle", baseLabels.advisedTestsTitle(advisedTests.length))}
                {dynamicLabelState.language === activeLang ? ` (${advisedTests.length})` : ""}
              </strong>
            </span>
          </div>
          <div className="tag-cloud">
            {advisedTests.map((tName, idx) => (
              <button
                key={tName}
                type="button"
                className="skill-tag-emerald explain-chip-btn"
                onClick={() =>
                  onExplainItem?.({
                    itemType: "advised_test",
                    itemIndex: idx,
                    customText: tName,
                  })
                }
                title={`Explain ${tName}`}
              >
                <CheckCircle2 size={13} />
                <span>{tName}</span>
                {onExplainItem && <Volume2 size={12} />}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Measured Vitals & Lab Tests Grid */}
      {tests.length > 0 && (
        <div className="structured-findings-stack">
          <div className="field-label" style={{ marginBottom: 0 }}>
            <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
              <FlaskConical size={16} color="var(--emerald)" />
              <strong>
                {dynamicText("measuredVitalsTitle", baseLabels.measuredVitalsTitle(tests.length))}
                {dynamicLabelState.language === activeLang ? ` (${tests.length})` : ""}
              </strong>
            </span>
          </div>

          <div className="vitals-readout-grid">
            {(compact ? tests.slice(0, 4) : tests)
              .map((item, idx) => ({ item, idx }))
              .filter(
                ({ item }) =>
                  docScopeFilter === "all" ||
                  !item.source_filename ||
                  item.source_filename === docScopeFilter
              )
              .map(({ item, idx }) => {
              const key = `test-${idx}`;
              const override = editedTests[key];
              const effectiveValue = override ? override.value : item.value;
              const effectiveStatus = override ? override.range_status : item.range_status;
              const rangeCls = RANGE_CLASSES[effectiveStatus] || RANGE_CLASSES.unknown;
              const rangeText =
                labels.rangeLabels?.[effectiveStatus] || labels.rangeLabels.unknown;
              const valueStr =
                effectiveValue !== null && effectiveValue !== undefined
                  ? `${effectiveValue} ${item.unit || ""}`.trim()
                  : labels.unclearAskDoctor;
              const testExplanation =
                translatedResult?.test_explanations?.[idx] ||
                (activeLang !== "en" ? item.explanation : null);
              const lowRel = isLowReliability(item.reliability) && !override;

              return (
                <div
                  id={`finding-${key}`}
                  key={key}
                  className={`vital-easy-tile finding-row-card ${
                    activeBoxKey === key ? "is-highlighted" : ""
                  }`}
                  onMouseEnter={() => onSelectBox?.(key)}
                  onClick={() => onSelectBox?.(key)}
                >
                  <div className="finding-row-head" style={{ marginBottom: 4 }}>
                    <div className="vital-easy-name">{item.name}</div>
                    {lowRel && (
                      <button
                        type="button"
                        className="badge-reliability is-warn"
                        style={{ cursor: "pointer", border: "none" }}
                        onClick={(e) => {
                          e.stopPropagation();
                          setEditingTestKey(key);
                          setDraftTestValue(effectiveValue ?? "");
                        }}
                      >
                        Please confirm
                      </button>
                    )}
                    {item.source_filename && (analysis.source_documents?.length || 0) > 1 && (
                      <span className="mint-pill" style={{ fontSize: 10 }}>
                        {item.source_filename}
                      </span>
                    )}
                  </div>
                  {editingTestKey === key ? (
                    <div
                      style={{ display: "flex", gap: 6, alignItems: "center", margin: "6px 0" }}
                      onClick={(e) => e.stopPropagation()}
                    >
                      <input
                        type="text"
                        value={draftTestValue}
                        onChange={(e) => setDraftTestValue(e.target.value)}
                        style={{ width: 96, padding: "4px 8px", borderRadius: 6 }}
                        aria-label={`Confirm value for ${item.name}`}
                      />
                      <button
                        type="button"
                        className="filter-pill-btn is-active"
                        onClick={() => {
                          const nextStatus = recomputeRangeStatus(
                            draftTestValue,
                            item.reference_range,
                            item.range_status
                          );
                          setEditedTests((prev) => ({
                            ...prev,
                            [key]: { value: draftTestValue, range_status: nextStatus },
                          }));
                          setEditingTestKey(null);
                        }}
                      >
                        Save
                      </button>
                      <button
                        type="button"
                        className="filter-pill-btn"
                        onClick={() => setEditingTestKey(null)}
                      >
                        Cancel
                      </button>
                    </div>
                  ) : (
                    <div className="vital-easy-value">{valueStr}</div>
                  )}
                  <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginTop: 6 }}>
                    <span className={`badge-reliability ${rangeCls}`}>
                      {rangeText}
                    </span>
                    {item.critical && (
                      <span
                        className="badge-reliability"
                        style={{ backgroundColor: "rgba(220, 38, 38, 0.14)", color: "#dc2626" }}
                      >
                        Critical
                      </span>
                    )}
                    {item.reference_range?.raw_text && (
                      <span className="mint-pill">
                        {labels.refLabel} {item.reference_range.raw_text}
                      </span>
                    )}
                  </div>
                  {testExplanation && (
                    <p className="finding-row-meta" style={{ marginTop: 8 }}>
                      {testExplanation}
                    </p>
                  )}
                  {onExplainItem && (
                    <div className="explain-item-actions">
                      <button
                        type="button"
                        className="explain-this-btn"
                        onClick={(e) => {
                          e.stopPropagation();
                          onSelectBox?.(key);
                          onExplainItem({
                            itemType: "test",
                            itemIndex: idx,
                            sourceFilename: item.source_filename,
                          });
                        }}
                      >
                        <Volume2 size={13} />
                        <span>🔊 Explain This</span>
                      </button>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Senior-Friendly Medicine Schedule Cards */}
      {medicines.length > 0 && (
        <div className="structured-findings-stack">
          <div className="field-label" style={{ marginBottom: 0 }}>
            <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
              <Pill size={16} color="var(--terracotta)" />
              <strong>
                {dynamicText("medicinesScheduleTitle", baseLabels.medicinesScheduleTitle(medicines.length))}
                {dynamicLabelState.language === activeLang ? ` (${medicines.length})` : ""}
              </strong>
            </span>
          </div>

          {(compact ? medicines.slice(0, 3) : medicines)
            .map((med, idx) => ({ med, idx }))
            .filter(
              ({ med }) =>
                docScopeFilter === "all" ||
                !med.source_filename ||
                med.source_filename === docScopeFilter
            )
            .map(({ med, idx }) => {
            const key = `med-${idx}`;
            const formLabel = getMedicineFormLocalized(med.name || "", activeLang);
            const medInstructions =
              translatedResult?.translated_medicine_instructions?.[idx] ?? med.instructions;
            const timingFriendly = formatTimingLocalized(
              med.frequency,
              medInstructions,
              activeLang
            );
            const medCategory =
              translatedResult?.translated_medicine_categories?.[idx] ?? med.category;
            const medNotes =
              (translatedResult?.translated_abbreviation_notes?.[idx]?.length
                ? translatedResult.translated_abbreviation_notes[idx]
                : med.abbreviation_notes) || [];
            const medTranslation =
              translatedResult?.medicine_explanations?.[idx] ||
              (activeLang !== "en" ? med.explanation : null);

            return (
              <div
                id={`finding-${key}`}
                key={key}
                className={`med-senior-card finding-row-card ${
                  activeBoxKey === key ? "is-highlighted" : ""
                }`}
                onMouseEnter={() => onSelectBox?.(key)}
                onClick={() => onSelectBox?.(key)}
              >
                <div className="med-senior-top">
                  <div className="med-number-badge">{idx + 1}</div>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div className="med-title-row">
                      {editingMedKey === key ? (
                        <div
                          style={{ display: "flex", gap: 6, alignItems: "center" }}
                          onClick={(e) => e.stopPropagation()}
                        >
                          <input
                            type="text"
                            value={draftMedValue}
                            onChange={(e) => setDraftMedValue(e.target.value)}
                            style={{ padding: "4px 8px", borderRadius: 6 }}
                            aria-label="Confirm medicine name"
                          />
                          <button
                            type="button"
                            className="filter-pill-btn is-active"
                            onClick={() => {
                              setEditedMeds((prev) => ({ ...prev, [key]: draftMedValue }));
                              setEditingMedKey(null);
                            }}
                          >
                            Save
                          </button>
                          <button
                            type="button"
                            className="filter-pill-btn"
                            onClick={() => setEditingMedKey(null)}
                          >
                            Cancel
                          </button>
                        </div>
                      ) : (
                        <strong className="med-large-name">
                          {editedMeds[key] || med.name || labels.medicineNameUnclear}
                        </strong>
                      )}
                      {isLowReliability(med.reliability) && !editedMeds[key] && (
                        <button
                          type="button"
                          className="badge-reliability is-warn"
                          style={{ cursor: "pointer", border: "none" }}
                          onClick={(e) => {
                            e.stopPropagation();
                            setEditingMedKey(key);
                            setDraftMedValue(med.name || "");
                          }}
                        >
                          Please confirm
                        </button>
                      )}
                      <span className="mint-pill">{formLabel}</span>
                      {med.source_filename && (analysis.source_documents?.length || 0) > 1 && (
                        <span className="mint-pill">{med.source_filename}</span>
                      )}
                    </div>
                    {med.generic_composition && (
                      <div className="med-purpose-line">
                        {labels.usedForContains} <strong>{med.generic_composition}</strong>
                        {medCategory ? ` (${medCategory})` : ""}
                      </div>
                    )}
                    {med.generic_info && (
                      <div className="med-purpose-line" style={{ fontSize: "0.82rem", opacity: 0.9, marginTop: 2 }}>
                        <strong>Generic option:</strong>{" "}
                        {(med.generic_info.generic_names || [med.generic_info.generic_name]).filter(Boolean).join(", ")}
                        {med.generic_info.approx_price_note ? ` · ${med.generic_info.approx_price_note}` : ""}
                        {med.generic_info.note ? ` · ${med.generic_info.note}` : ""}
                      </div>
                    )}
                  </div>
                  <span
                    className={`badge-reliability ${
                      med.agreement === "mismatch"
                        ? "is-flag"
                        : med.agreement === "matched"
                          ? "is-good"
                          : "is-warn"
                    }`}
                  >
                    {med.agreement === "mismatch"
                      ? labels.agreementBadges.mismatch
                      : med.agreement === "matched"
                        ? labels.agreementBadges.matched
                        : labels.agreementBadges.verify}
                  </span>
                </div>

                {/* Clear 3-Column Visual Dose Schedule */}
                <div className="med-schedule-grid">
                  <div className="med-schedule-cell">
                    <span className="med-cell-label">{labels.howMuchDose}</span>
                    <strong className="med-cell-val">
                      {med.dosage || labels.confirmWithDoctor}
                    </strong>
                  </div>
                  <div className="med-schedule-cell">
                    <span className="med-cell-label">
                      <Clock size={12} /> {labels.whenToTake}
                    </span>
                    <strong className="med-cell-val">{timingFriendly}</strong>
                  </div>
                  <div className="med-schedule-cell">
                    <span className="med-cell-label">{labels.howManyDays}</span>
                    <strong className="med-cell-val">
                      {med.duration || labels.asAdvisedByDoctor}
                    </strong>
                  </div>
                </div>

                {med.source_text && (
                  <p className="finding-row-meta" style={{ marginTop: 8 }}>
                    Extracted text: <code>{med.source_text}</code>
                  </p>
                )}

                {(medInstructions || medNotes.length > 0 || medTranslation) && (
                  <div className="med-notes-strip">
                    {medInstructions && (
                      <div>
                        <strong>{labels.specialNote}</strong> {medInstructions}
                      </div>
                    )}
                    {medTranslation && (
                      <div style={{ marginTop: 3 }}>{medTranslation}</div>
                    )}
                    {medNotes.length > 0 && (
                      <div className="tag-cloud" style={{ marginTop: 6 }}>
                        {medNotes.map((note) => (
                          <span key={note} className="mint-pill">
                            {note}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                {med.agreement === "mismatch" && (med.pass1_reading || med.pass2_reading) && (
                  <p className="finding-row-meta" style={{ marginTop: 8 }}>
                    {labels.unclearHandwritingPrefix}{" "}
                    <code>{med.pass1_reading || "—"}</code> {labels.vsPass2Read}{" "}
                    <code>{med.pass2_reading || "—"}</code>
                  </p>
                )}

                {onExplainItem && (
                  <div className="explain-item-actions">
                    <button
                      type="button"
                      className="explain-this-btn"
                      onClick={(e) => {
                        e.stopPropagation();
                        onSelectBox?.(key);
                        onExplainItem({
                          itemType: "medicine",
                          itemIndex: idx,
                          sourceFilename: med.source_filename,
                        });
                      }}
                    >
                      <Volume2 size={13} />
                      <span>🔊 Explain This</span>
                    </button>
                    {med.dosage && (
                      <button
                        type="button"
                        className="explain-this-btn is-subtle"
                        onClick={(e) => {
                          e.stopPropagation();
                          onExplainItem({
                            itemType: "dosage",
                            itemIndex: idx,
                            subValue: med.dosage,
                          });
                        }}
                      >
                        <Volume2 size={12} />
                        <span>Explain Dosage</span>
                      </button>
                    )}
                    {(med.frequency || medNotes.length > 0) && (
                      <button
                        type="button"
                        className="explain-this-btn is-subtle"
                        onClick={(e) => {
                          e.stopPropagation();
                          onExplainItem({
                            itemType: "abbreviation",
                            itemIndex: idx,
                            subValue: med.frequency || medNotes[0],
                          });
                        }}
                      >
                        <Volume2 size={12} />
                        <span>Explain Abbreviation</span>
                      </button>
                    )}
                    {(med.agreement === "mismatch" || med.readability !== "clear") && (
                      <button
                        type="button"
                        className="explain-this-btn is-subtle"
                        onClick={(e) => {
                          e.stopPropagation();
                          onExplainItem({
                            itemType: "handwriting",
                            itemIndex: idx,
                          });
                        }}
                      >
                        <Volume2 size={12} />
                        <span>Handwriting Check</span>
                      </button>
                    )}
                  </div>
                )}
              </div>
            );
          })}

          {compact && medicines.length > 3 && (
            <div className="selected-lang-chip">
              <CheckCircle2 size={14} />
              <span>
                {labels.showingFirstPart1(3, medicines.length)}
                <strong>{labels.fullReportAndChat}</strong>
                {labels.showingFirstPart2(medicines.length)}
              </span>
            </div>
          )}
        </div>
      )}

      {/* Medicine Safety Check */}
      {analysis.safety_check && (
        <div className="structured-findings-stack">
          <div className="field-label" style={{ marginBottom: 0 }}>
            <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
              <ShieldAlert size={16} color="var(--terracotta)" />
              <strong>Medicine Safety Check</strong>
            </span>
          </div>

          <div className="finding-row-card" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            {(analysis.safety_check.duplicates || []).map((dup, idx) => (
              <div key={`dup-${idx}`} style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                <div className="finding-row-head">
                  <strong>Duplicate Ingredient: {dup.ingredient}</strong>
                  <span
                    className="badge-reliability"
                    style={{ backgroundColor: "rgba(245, 158, 11, 0.18)", color: "#b45309" }}
                  >
                    Duplicate
                  </span>
                </div>
                <p className="finding-row-meta" style={{ margin: 0 }}>{dup.description}</p>
              </div>
            ))}

            {(analysis.safety_check.interactions || []).map((item, idx) => {
              const sev = (item.severity || "low").toLowerCase();
              const badgeStyle =
                sev === "high"
                  ? { backgroundColor: "rgba(220, 38, 38, 0.14)", color: "#dc2626" }
                  : sev === "moderate"
                  ? { backgroundColor: "rgba(245, 158, 11, 0.18)", color: "#b45309" }
                  : { backgroundColor: "rgba(107, 114, 128, 0.16)", color: "#4b5563" };
              return (
                <div key={`int-${idx}`} style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                  <div className="finding-row-head">
                    <strong>{item.drug_a} + {item.drug_b}</strong>
                    <span className="badge-reliability" style={badgeStyle}>
                      {sev.toUpperCase()} · {item.source}
                    </span>
                  </div>
                  <p className="finding-row-meta" style={{ margin: 0 }}>{item.description}</p>
                </div>
              );
            })}

            {(analysis.safety_check.profile_warnings || []).map((pw, idx) => (
              <div key={`pw-${idx}`} style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                <div className="finding-row-head">
                  <strong>Profile Caution: {pw.medicine}</strong>
                  <span
                    className="badge-reliability"
                    style={{
                      backgroundColor:
                        pw.severity === "high" ? "rgba(220, 38, 38, 0.14)" : "rgba(245, 158, 11, 0.18)",
                      color: pw.severity === "high" ? "#dc2626" : "#b45309",
                    }}
                  >
                    {pw.condition}
                  </span>
                </div>
                <p className="finding-row-meta" style={{ margin: 0 }}>{pw.description}</p>
              </div>
            ))}

            {!(analysis.safety_check.duplicates?.length) &&
              !(analysis.safety_check.interactions?.length) &&
              !(analysis.safety_check.profile_warnings?.length) && (
              <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                <CheckCircle2 size={15} color="var(--emerald)" />
                <span className="finding-row-meta">
                  No duplicate active ingredients or known major interactions detected.
                </span>
              </div>
            )}

            {analysis.safety_check.disclaimer && (
              <p className="finding-row-meta" style={{ margin: 0, fontSize: "0.82rem", opacity: 0.85 }}>
                {analysis.safety_check.disclaimer}
              </p>
            )}
          </div>
        </div>
      )}

      {/* Diagrams */}
      {diagrams.length > 0 && (
        <div className="structured-findings-stack">
          <div className="field-label" style={{ marginBottom: 0 }}>
            <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
              <ImageIcon size={15} color="var(--coral)" />
              <strong>
                {dynamicText("diagramsTitle", baseLabels.diagramsTitle(diagrams.length))}
                {dynamicLabelState.language === activeLang ? ` (${diagrams.length})` : ""}
              </strong>
            </span>
          </div>

          {diagrams.map((diag, idx) => {
            const key = `diag-${idx}`;
            const diagDesc =
              translatedResult?.diagram_descriptions?.[idx] || diag.educational_description;

            const handleDownloadSvg = (e) => {
              e.stopPropagation();
              if (!diag.redrawn_svg) return;
              const blob = new Blob([diag.redrawn_svg], { type: "image/svg+xml;charset=utf-8" });
              const url = URL.createObjectURL(blob);
              const link = document.createElement("a");
              link.href = url;
              link.download = `${(diag.title || diag.diagram_type || "diagram").toLowerCase().replace(/[^a-z0-9]+/g, "-")}.svg`;
              document.body.appendChild(link);
              link.click();
              link.remove();
              URL.revokeObjectURL(url);
            };

            return (
              <div
                key={key}
                className={`finding-row-card ${activeBoxKey === key ? "is-highlighted" : ""}`}
                onMouseEnter={() => onSelectBox?.(key)}
                onClick={() => onSelectBox?.(key)}
              >
                <div className="finding-row-head">
                  <strong>{diag.title || diag.diagram_type}</strong>
                  <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                    <span className="mint-pill">{labels.pageBadge(diag.page_number)}</span>
                    {!compact && diag.redrawn_svg && (
                      <button
                        type="button"
                        className="btn-clay-secondary"
                        style={{ padding: "4px 10px", fontSize: 11.5 }}
                        onClick={handleDownloadSvg}
                      >
                        <Download size={12} />
                        <span>SVG</span>
                      </button>
                    )}
                  </div>
                </div>
                {diagDesc && <p className="finding-row-meta">{diagDesc}</p>}

                {!compact && diag.redrawn_svg && (
                  <div className="diagram-redraw-card">
                    <div className="diagram-redraw-caption">
                      {labels.aiRedrawnCaption}
                    </div>
                    {/* Render AI SVG as an image, never as raw HTML: scripts
                        cannot run in image context (defence in depth on top
                        of the backend SVG sanitizer). */}
                    <img
                      className="diagram-redraw-stage"
                      src={`data:image/svg+xml;charset=utf-8,${encodeURIComponent(diag.redrawn_svg)}`}
                      alt={diag.title || diag.diagram_type || "Redrawn medical diagram"}
                      loading="lazy"
                    />
                  </div>
                )}

                {diag.relationships?.length > 0 && (
                  <p className="finding-row-meta" style={{ marginTop: 6 }}>
                    {labels.connectionsLabel} {diag.relationships.join(" • ")}
                  </p>
                )}

                {diag.labels?.length > 0 && (
                  <div className="tag-cloud" style={{ marginTop: 8 }}>
                    {diag.labels.map((label) => (
                      <span key={label} className="skill-tag-emerald">
                        {label}
                      </span>
                    ))}
                  </div>
                )}

                {onExplainItem && (
                  <div className="explain-item-actions">
                    <button
                      type="button"
                      className="explain-this-btn"
                      onClick={(e) => {
                        e.stopPropagation();
                        onSelectBox?.(key);
                        onExplainItem({
                          itemType: "diagram",
                          itemIndex: idx,
                          sourceFilename: diag.source_filename,
                        });
                      }}
                    >
                      <Volume2 size={13} />
                      <span>🔊 Explain This Diagram</span>
                    </button>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {!compact &&
        analysis?.nlp_insights &&
        analysis.nlp_insights.execution_mode !== "disabled" &&
        (analysis.nlp_insights.biobert_entities?.length > 0 ||
          analysis.nlp_insights.bart_classification ||
          analysis.nlp_insights.biogpt_notes?.length > 0) && (
          <div className="structured-findings-stack">
            <div className="field-label" style={{ marginBottom: 0 }}>
              <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                <Stethoscope size={15} color="var(--emerald)" />
                <strong>Biomedical NLP Enrichment (BioBERT • BART-MNLI • BioGPT)</strong>
              </span>
              <span className="mint-pill">{analysis.nlp_insights.execution_mode}</span>
            </div>

            <div className="finding-row-card">
              {analysis.nlp_insights.bart_classification && (
                <p className="finding-row-meta" style={{ marginBottom: 8 }}>
                  <strong>BART-MNLI Classification:</strong>{" "}
                  {analysis.nlp_insights.bart_classification.predicted_label}{" "}
                  <span>
                    (
                    {Math.round(
                      (analysis.nlp_insights.bart_classification.scores?.[
                        analysis.nlp_insights.bart_classification.predicted_label
                      ] || 0) * 100
                    )}
                    %)
                  </span>
                </p>
              )}

              {analysis.nlp_insights.biobert_entities?.length > 0 && (
                <div style={{ marginBottom: analysis.nlp_insights.biogpt_notes?.length ? 10 : 0 }}>
                  <p className="finding-row-meta" style={{ marginBottom: 6 }}>
                    <strong>BioBERT Medical Entities:</strong>
                  </p>
                  <div className="tag-cloud">
                    {analysis.nlp_insights.biobert_entities.map((ent, entIdx) => (
                      <span key={`${ent.text}-${entIdx}`} className="skill-tag-emerald">
                        {ent.text} • {ent.label} ({Math.round((ent.score || 0) * 100)}%)
                      </span>
                    ))}
                  </div>
                </div>
              )}

              {analysis.nlp_insights.biogpt_notes?.length > 0 && (
                <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                  <p className="finding-row-meta" style={{ marginBottom: 2 }}>
                    <strong>BioGPT Clinical Glossary Context:</strong>
                  </p>
                  {analysis.nlp_insights.biogpt_notes.map((item, noteIdx) => (
                    <p key={`${item.term}-${noteIdx}`} className="finding-row-meta">
                      <strong>{item.term}:</strong> {item.note}
                    </p>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

      {!compact && (
        <div className="next-step-box">
          <strong>{labels.safetyVerificationLabel}</strong> {disclaimerText}
        </div>
      )}
    </div>
  );
}

/**
 * Interactive grounded Q&A panel backed by POST /api/chat.
 */
export function DocumentChatPanel({
  analysis,
  languageCode = "en",
  visionProvider = "gemini",
  requiresSignIn = false,
  onOpenAuth,
}) {
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState([]);
  const [isSending, setIsSending] = useState(false);
  const [chatError, setChatError] = useState("");
  const [isListening, setIsListening] = useState(false);
  const chatBlocked = requiresSignIn;

  if (!analysis) return null;

  const activeChatLang = normalizeReportLangCode(languageCode || analysis.language || "en");
  const labels = getReportLabels(activeChatLang);
  const quickPrompts = labels.quickPrompts;

  const handleSend = async (promptText) => {
    const clean = (promptText ?? question).trim();
    if (clean.length < 2 || isSending) return;
    if (requiresSignIn) {
      setChatError("Please sign in before using document chat.");
      onOpenAuth?.();
      return;
    }

    setChatError("");
    setMessages((prev) => [...prev, { id: `u-${Date.now()}`, role: "user", text: clean }]);
    if (!promptText) setQuestion("");
    setIsSending(true);

    try {
      const res = await askDocumentChat({
        analysisId: analysis.analysis_id,
        analysisContext: analysis,
        question: clean,
        language: languageCode,
        visionProvider,
      });
      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: "assistant",
          text: res.answer,
          blocked: Boolean(res.blocked_reason),
          groundedFields: res.grounded_fields || [],
          safetyNotice: res.safety_notice,
          emergencyAlert: res.emergency_alert || null,
        },
      ]);
    } catch (err) {
      setChatError(err.message || "Could not answer question right now.");
    } finally {
      setIsSending(false);
    }
  };

  const handleVoiceInput = () => {
    const SpeechRecognition =
      window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      setChatError("Voice input is not supported by this browser. Please type your question.");
      return;
    }
    const recognition = new SpeechRecognition();
    recognition.lang =
      activeChatLang === "hi" ? "hi-IN" :
      activeChatLang === "bn" ? "bn-IN" : `${activeChatLang}-IN`;
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;
    recognition.onstart = () => setIsListening(true);
    recognition.onend = () => setIsListening(false);
    recognition.onerror = () => {
      setIsListening(false);
      setChatError("Could not recognize your voice. Please try again or type your question.");
    };
    recognition.onresult = (event) => {
      const transcript = event.results?.[0]?.[0]?.transcript || "";
      if (transcript) {
        setQuestion(transcript);
        handleSend(transcript);
      }
    };
    recognition.start();
  };

  return (
    <div className="clay-card doc-chat-card">
      <div className="card-header-row" style={{ marginBottom: 6 }}>
        <div className="card-title-group">
          <MessageCircle size={20} color="var(--terracotta)" />
          <h3>{labels.askQuestionsTitle}</h3>
        </div>
        <span className="mint-pill">{labels.groundedOnlyBadge}</span>
      </div>
      <p style={{ fontSize: 13, color: "var(--text-muted)" }}>
        {labels.chatSafetySubtext}
      </p>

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

      <div className="doc-chat-chips">
        {quickPrompts.map((q) => (
          <button
            key={q}
            type="button"
            className="filter-pill-btn"
            disabled={isSending || chatBlocked}
            onClick={() => handleSend(q)}
          >
            {q}
          </button>
        ))}
      </div>

      {messages.length > 0 && (
        <div className="doc-chat-messages">
          {messages.map((m) => (
            <div
              key={m.id}
              className={`doc-chat-bubble ${m.role} ${m.blocked ? "blocked" : ""}`}
            >
              {m.emergencyAlert && (
                <EmergencyBanner alert={m.emergencyAlert} />
              )}
              <div>{m.text}</div>
              {m.groundedFields?.length > 0 && (
                <div style={{ fontSize: 11, opacity: 0.78, marginTop: 6 }}>
                  {labels.groundedIn} {m.groundedFields.join(", ")}
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {chatError && (
        <div className="alert-clay-banner" style={{ marginTop: 12 }} role="alert">
          <AlertTriangle size={15} />
          <span>{chatError}</span>
        </div>
      )}

      <form
        className="doc-chat-form"
        onSubmit={(e) => {
          e.preventDefault();
          handleSend();
        }}
      >
        <div className="clay-input-row">
          <input
            type="text"
            placeholder={labels.chatPlaceholder}
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            aria-label={labels.askQuestionsTitle}
          />
        </div>
        <button
          type="button"
          className={`btn-clay-secondary ${isListening ? "is-active" : ""}`}
          onClick={handleVoiceInput}
          disabled={isSending || chatBlocked}
          title="Speak a question"
        >
          <Mic size={15} />
          <span>{isListening ? "Listening…" : "Speak"}</span>
        </button>
        <button
          type="submit"
          className="btn-clay-primary"
          disabled={isSending || chatBlocked || question.trim().length < 2}
        >
          {isSending ? (
            <>
              <Loader2 size={15} className="spin-icon" />
              <span>{labels.checking}</span>
            </>
          ) : (
            <>
              <Send size={15} />
              <span>{labels.askButton}</span>
            </>
          )}
        </button>
      </form>
    </div>
  );
}
