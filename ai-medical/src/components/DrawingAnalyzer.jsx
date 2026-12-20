import { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ImagePlus,
  LoaderCircle,
  RotateCcw,
  Upload,
  X,
} from "lucide-react";
import languages from "../languages";
import { analyzeMedicalDrawing } from "../services/api";
import { getVoicesForLanguage, isSpeechSynthesisSupported } from "../services/voiceEngine";
import VoiceAssistant from "./VoiceAssistant";
import EmergencyBanner from "./EmergencyBanner";

const ACCEPTED_TYPES = ["image/jpeg", "image/png", "image/webp"];
const MAX_FILE_SIZE = 10 * 1024 * 1024;
const DRAWING_VOICE_LANGUAGES = new Set(["en", "hi", "bn", "or"]);
const DRAWING_LANGUAGES = languages.filter((item) => DRAWING_VOICE_LANGUAGES.has(item.code));
const DISCLAIMER =
  "This AI-generated explanation is intended for educational purposes only. It does not replace a doctor's diagnosis, medical advice, or treatment.";

const REPORT_SECTIONS = [
  ["what_is_shown", "What is shown in this picture?"],
  ["possible_condition", "Which disease or medical condition may be represented?"],
  ["how_it_develops", "How does this condition happen?"],
  ["symptoms", "What symptoms can occur?"],
  ["patient_next_steps", "What can the patient do?"],
  ["treatment_options", "Available treatment options"],
  ["simple_summary", "Simple summary"],
];

export default function DrawingAnalyzer({
  visionProvider,
  initialAnalysis = null,
  onAnalysisComplete,
  apiConfigured = true,
  requiresSignIn = false,
  onOpenAuth,
}) {
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [language, setLanguage] = useState("en");
  const [analysis, setAnalysis] = useState(
    initialAnalysis?.requested_document_type === "Medical Drawing" ? initialAnalysis : null
  );
  const [error, setError] = useState("");
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [progress, setProgress] = useState(0);
  const [voiceListVersion, setVoiceListVersion] = useState(0);
  const [languageNotice, setLanguageNotice] = useState("");
  const inputRef = useRef(null);

  const previewUrl = preview?.file === file ? preview.url : "";
  const selectedAnalysisLanguage = analysis?.language || language;
  const selectedLanguageName =
    languages.find((item) => item.code === selectedAnalysisLanguage)?.name || selectedAnalysisLanguage;
  const hasSelectedLanguageVoice = useMemo(() => {
    void voiceListVersion;
    return getVoicesForLanguage(selectedAnalysisLanguage).length > 0;
  }, [selectedAnalysisLanguage, voiceListVersion]);

  useEffect(() => {
    if (!isSpeechSynthesisSupported()) return undefined;
    const handleVoicesChanged = () => setVoiceListVersion((version) => version + 1);
    window.speechSynthesis.addEventListener("voiceschanged", handleVoicesChanged);
    handleVoicesChanged();
    return () => {
      window.speechSynthesis.removeEventListener("voiceschanged", handleVoicesChanged);
    };
  }, []);

  useEffect(() => {
    if (!file) return undefined;
    const url = URL.createObjectURL(file);
    const frameId = window.requestAnimationFrame(() => setPreview({ file, url }));
    return () => {
      window.cancelAnimationFrame(frameId);
      URL.revokeObjectURL(url);
    };
  }, [file]);

  const selectFile = (nextFile) => {
    setError("");
    setLanguageNotice("");
    if (analysis) setLanguage(analysis.language || language);
    setAnalysis(null);
    if (!nextFile) {
      setFile(null);
      return;
    }
    if (!ACCEPTED_TYPES.includes(nextFile.type)) {
      setFile(null);
      setError("Choose a JPG, JPEG, PNG, or WEBP image.");
      return;
    }
    if (nextFile.size > MAX_FILE_SIZE) {
      setFile(null);
      setError("The image must be 10 MB or smaller.");
      return;
    }
    setFile(nextFile);
  };

  const analysisBlockedReason = !apiConfigured
    ? "Backend is not configured for this deployment (VITE_API_URL is not set), so analysis is disabled."
    : requiresSignIn
      ? "Sign in before analysing a drawing so it stays private to your account."
      : null;

  const handleAnalyze = async () => {
    if (!file || isAnalyzing) return;
    if (analysisBlockedReason) {
      setError(analysisBlockedReason);
      if (requiresSignIn) onOpenAuth?.();
      return;
    }
    setIsAnalyzing(true);
    setProgress(0);
    setError("");
    setLanguageNotice("");
    setAnalysis(null);
    try {
      const result = await analyzeMedicalDrawing({
        file,
        language,
        visionProvider,
        onProgress: setProgress,
      });
      if (!result?.drawing_explanation) {
        throw new Error("The AI did not return a complete drawing explanation. Please retry with a clearer image.");
      }
      setAnalysis(result);
      onAnalysisComplete?.(result, file);
    } catch (requestError) {
      setError(requestError?.message || "The drawing could not be analyzed. Please try again.");
    } finally {
      setIsAnalyzing(false);
    }
  };

  const report = analysis?.drawing_explanation;

  return (
    <div className="drawing-analyzer-page">
      <header className="drawing-page-header">
        <div className="drawing-eyebrow">AI-assisted visual learning</div>
        <h1>Medical Drawing Analyzer</h1>
        <p>Understand your doctor's medical drawings with a careful, patient-friendly explanation.</p>
      </header>

      <section className="drawing-upload-card clay-card" aria-label="Upload a medical drawing">
        <div className="drawing-card-heading">
          <div className="drawing-heading-icon"><ImagePlus size={21} /></div>
          <div>
            <h2>Upload a medical drawing</h2>
            <p>Use a clear, well-lit photo or scan. Your original image is not modified.</p>
          </div>
        </div>

        <input
          ref={inputRef}
          className="drawing-file-input"
          type="file"
          accept="image/jpeg,image/png,image/webp,.jpg,.jpeg,.png,.webp"
          capture="environment"
          onChange={(event) => {
            selectFile(event.target.files?.[0] || null);
            event.target.value = "";
          }}
          aria-label="Choose a JPG, PNG, or WEBP medical drawing"
        />

        {!file ? (
          <button
            type="button"
            className="drawing-dropzone"
            onClick={() => inputRef.current?.click()}
            onDragOver={(event) => event.preventDefault()}
            onDrop={(event) => {
              event.preventDefault();
              selectFile(event.dataTransfer.files?.[0] || null);
            }}
          >
            <span className="drawing-drop-icon"><Upload size={23} /></span>
            <strong>Drop your image here or browse files</strong>
            <span>JPG, JPEG, PNG, WEBP · Maximum 10 MB</span>
            <span className="drawing-mobile-hint">On mobile, you can take a photo with your camera.</span>
          </button>
        ) : (
          <div className="drawing-preview-shell">
            {previewUrl ? (
              <img src={previewUrl} alt="Preview of the uploaded medical drawing" className="drawing-preview-image" />
            ) : (
              <div className="drawing-saved-preview">
                <ImagePlus size={25} />
                <span>The original image is not retained with saved analysis history.</span>
              </div>
            )}
            <div className="drawing-preview-meta">
              <span className="drawing-file-name">{file.name}</span>
              <button
                type="button"
                className="drawing-icon-button"
                onClick={() => selectFile(null)}
                aria-label="Remove selected image"
                title="Remove image"
              >
                <X size={17} />
              </button>
              <button
                type="button"
                className="drawing-replace-button"
                onClick={() => inputRef.current?.click()}
                disabled={isAnalyzing}
              >
                <RotateCcw size={14} /> Replace
              </button>
            </div>
          </div>
        )}

        <p className="ai-processing-note" role="note">
          Your drawing is sent to an external AI provider for analysis. This
          is informational only and does not replace medical advice. In an
          emergency, do not wait for this app — call <strong>112</strong> or
          your local emergency number.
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

        <div className="drawing-upload-actions">
          <label className="drawing-language-control">
            <span>Explanation language</span>
            <select
              value={selectedAnalysisLanguage}
              onChange={(event) => {
                const nextLanguage = event.target.value;
                setLanguage(nextLanguage);
                if (analysis) {
                  setAnalysis(null);
                  setLanguageNotice(
                    `Language changed to ${
                      languages.find((item) => item.code === nextLanguage)?.name || nextLanguage
                    }. Analyze the drawing again to generate the report and narration in that language.`
                  );
                }
              }}
              disabled={isAnalyzing || (Boolean(analysis) && !file)}
              aria-label="Select explanation language"
            >
              {DRAWING_LANGUAGES.map((item) => (
                <option key={item.code} value={item.code}>
                  {item.name} ({item.nativeName})
                </option>
              ))}
            </select>
            <small className="drawing-language-hint" role="status">
              {!isSpeechSynthesisSupported()
                ? `This browser does not support speech narration. The secure multilingual voice service will be used for ${selectedLanguageName}.`
                : hasSelectedLanguageVoice
                  ? `A ${selectedLanguageName} browser voice is available for narration.`
                  : `No local ${selectedLanguageName} voice is installed. Narration will automatically use the secure multilingual voice service when available.`}
            </small>
          </label>
          <button
            type="button"
            className="btn-clay-primary drawing-analyze-button"
            onClick={handleAnalyze}
            disabled={!file || isAnalyzing || Boolean(analysisBlockedReason)}
          >
            {isAnalyzing ? <LoaderCircle className="drawing-spin" size={17} /> : <ImagePlus size={17} />}
            {isAnalyzing ? "Analyzing drawing..." : "Analyze Medical Drawing"}
          </button>
        </div>

        {languageNotice && (
          <div className="drawing-language-notice" role="status">
            {languageNotice}
          </div>
        )}

        {isAnalyzing && (
          <div className="drawing-progress-wrap" role="status" aria-live="polite">
            <div className="drawing-progress-copy">
              <span>Checking visible structures, arrows, and handwriting carefully...</span>
              <span>{progress}%</span>
            </div>
            <div className="drawing-progress-track">
              <span style={{ width: `${progress}%` }} />
            </div>
          </div>
        )}
        {error && (
          <div className="drawing-error" role="alert">
            <AlertTriangle size={17} /> <span>{error}</span>
          </div>
        )}
      </section>

      {analysis?.emergency_alert && (
        <EmergencyBanner alert={analysis.emergency_alert} />
      )}

      {report && (
        <section className="drawing-results" aria-label="Medical drawing explanation">
          <div className="drawing-results-heading">
            <span className="drawing-success-badge"><CheckCircle2 size={15} /> Analysis ready</span>
            <h2>{report.localized_section_titles?.[12] || "Medical drawing interpretation"}</h2>
            <p>
              {report.localized_section_titles?.[13] ||
                "Visible observations are separated from possible medical interpretations."}
            </p>
          </div>

          <div className="drawing-report-grid">
            {REPORT_SECTIONS.map(([key, title], index) => {
              const localizedTitle = report.localized_section_titles?.[index]?.trim() || title;
              return (
                <article className={`drawing-report-card ${key === "simple_summary" ? "is-summary" : ""}`} key={key}>
                  <div className="drawing-section-number">{String(index + 1).padStart(2, "0")}</div>
                  <div>
                    <h3>{localizedTitle}</h3>
                    <p>{report[key]}</p>
                  </div>
                </article>
              );
            })}
          </div>

          {report.visible_regions?.length > 0 && (
            <section className="drawing-regions-card clay-card">
              <div className="drawing-card-heading">
                <div className="drawing-heading-icon"><ImagePlus size={19} /></div>
                <div>
                  <h2>{report.localized_section_titles?.[7] || "Visible regions"}</h2>
                  <p>
                    {report.localized_section_titles?.[8] ||
                      "Numbered notes refer to clearly visible parts; they are not overlays on your original image."}
                  </p>
                </div>
              </div>
              <ol className="drawing-region-list">
                {report.visible_regions.map((region, index) => (
                  <li key={`${region.label}-${index}`}>
                    <span className="drawing-region-number">{index + 1}</span>
                    <div>
                      <strong>{region.label}</strong>
                      <p>{region.explanation}</p>
                      {(region.confidence === "low" || region.confidence === "unknown" || region.uncertainty_note) && (
                        <small><AlertTriangle size={13} /> {region.uncertainty_note || "This visual interpretation is uncertain."}</small>
                      )}
                    </div>
                  </li>
                ))}
              </ol>
            </section>
          )}

          {report.uncertainty_notes?.length > 0 && (
            <div className="drawing-uncertainty" role="note">
              <AlertTriangle size={18} />
              <div>
                <strong>{report.localized_section_titles?.[9] || "Details that need confirmation"}</strong>
                <ul>{report.uncertainty_notes.map((note, index) => <li key={`${index}-${note}`}>{note}</li>)}</ul>
              </div>
            </div>
          )}

          {report.educational_illustration_description && (
            <article className="drawing-education-card">
              <div className="drawing-education-mark" aria-hidden="true">i</div>
              <div>
                <h3>{report.localized_section_titles?.[10] || "General educational illustration concept"}</h3>
                <p>{report.educational_illustration_description}</p>
                <small>
                  {report.localized_section_titles?.[11] ||
                    "This is general educational information, not an illustration of your actual anatomy."}
                </small>
              </div>
            </article>
          )}

          <div className="drawing-disclaimer" role="note">
            <AlertTriangle size={17} />
            <div>
              <span>{analysis.disclaimer || DISCLAIMER}</span>
              {report.localized_disclaimer && analysis.language !== "en" && (
                <p lang={analysis.language}>{report.localized_disclaimer}</p>
              )}
            </div>
          </div>

          <VoiceAssistant
            key={`drawing-voice-${analysis.analysis_id}`}
            analysis={analysis}
            languageCode={analysis.language || language}
            visionProvider={visionProvider}
            useDrawingTtsFallback
            requiresSignIn={requiresSignIn}
            onOpenAuth={onOpenAuth}
          />
        </section>
      )}
    </div>
  );
}
