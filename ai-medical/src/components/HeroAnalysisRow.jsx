import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import {
  ArrowRight,
  CheckCircle2,
  Play,
  Sparkles,
} from "lucide-react";
import heroMedical3d from "../assets/3d/hero-medical-3d.jpg";
import {
  ClayBulb3D,
  ClayChart3D,
  ClayDoc3D,
  ClayShield3D,
  ClayTarget3D,
} from "./Clay3DIcons";
import Tilt3DCard from "./Tilt3DCard";

/**
 * Top Hero 3D Claymorphism Card + Live Document Analysis Gauge Card
 * featuring orbiting clay particles, rotating calibration ring, and bar shimmer.
 */
function HeroAnalysisRow({
  file,
  documentType,
  selectedLanguage,
  isAnalyzing,
  analysisStarted,
  onJumpToUpload,
  onJumpToHowItWorks,
  onViewFullReport,
}) {
  const targetScore = analysisStarted
    ? 100
    : isAnalyzing
    ? 96
    : file
    ? 94
    : 92;

  const [displayScore, setDisplayScore] = useState(targetScore);

  useEffect(() => {
    let frameId;
    const start = displayScore;
    const diff = targetScore - start;
    if (diff === 0) return;

    const duration = 560;
    const startTime = performance.now();

    const step = (now) => {
      const elapsed = Math.min(1, (now - startTime) / duration);
      const eased = 1 - Math.pow(1 - elapsed, 3);
      setDisplayScore(Math.round(start + diff * eased));
      if (elapsed < 1) {
        frameId = requestAnimationFrame(step);
      }
    };

    frameId = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frameId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [targetScore]);

  const radius = 58;
  const circumference = 2 * Math.PI * radius;
  const strokeOffset = circumference * (1 - targetScore / 100);

  const metrics = [
    {
      label: "Document Clarity",
      value: file ? 96 : 88,
      gradient: "var(--emerald-gradient)",
      icon: <ClayTarget3D size={20} />,
    },
    {
      label: `${documentType} Structure`,
      value: 90,
      gradient: "var(--amber-gradient)",
      icon: <ClayDoc3D size={20} />,
    },
    {
      label: `Language (${selectedLanguage?.code?.toUpperCase() || "EN"})`,
      value: 96,
      gradient: "var(--emerald-gradient)",
      icon: <ClayShield3D size={20} />,
    },
    {
      label: "Safety Guardrails",
      value: analysisStarted ? 100 : 89,
      gradient: "var(--primary-gradient)",
      icon: <ClayBulb3D size={20} />,
    },
  ];

  return (
    <div className="dashboard-top-grid">
      {/* Left 3D Warm Clay Hero Banner */}
      <motion.section
        className="hero-clay-card"
        initial={{ opacity: 0, y: 18 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.55, ease: [0.22, 1, 0.36, 1] }}
      >
        <div className="hero-copy-col">
          <motion.span
            className="hero-clay-badge"
            initial={{ opacity: 0, scale: 0.9 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ duration: 0.4, delay: 0.08 }}
            whileHover={{ scale: 1.04 }}
          >
            <motion.span
              animate={{ rotate: [0, 20, -20, 0] }}
              transition={{ duration: 4, repeat: Infinity, ease: "easeInOut" }}
              style={{ display: "inline-flex" }}
            >
              <Sparkles size={13} style={{ color: "var(--terracotta)" }} />
            </motion.span>
            <span>Vision AI Medical Assistant</span>
          </motion.span>

          <motion.h1
            className="hero-clay-title"
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5, delay: 0.14 }}
          >
            Analyse Your{" "}
            <span className="hero-clay-accent">Medical Reports</span> with AI
          </motion.h1>

          <motion.p
            className="hero-clay-sub"
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5, delay: 0.2 }}
          >
            Upload a medical report or prescription, understand clinical terms
            in simple language, and review structured insights safely.
          </motion.p>

          <motion.div
            className="hero-clay-actions"
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5, delay: 0.26 }}
          >
            <motion.button
              type="button"
              className="btn-clay-primary sheen-btn"
              onClick={onJumpToUpload}
              whileHover={{ y: -3, scale: 1.03 }}
              whileTap={{ scale: 0.95 }}
            >
              <span>Upload Document</span>
              <ArrowRight size={15} />
            </motion.button>

            <motion.button
              type="button"
              className="btn-clay-secondary"
              onClick={onJumpToHowItWorks}
              whileHover={{ y: -2, scale: 1.02 }}
              whileTap={{ scale: 0.95 }}
            >
              <Play size={14} fill="currentColor" />
              <span>See How It Works</span>
            </motion.button>
          </motion.div>
        </div>

        {/* Floating 3D Illustration Stage + Orbiting Clay Spheres */}
        <div className="hero-3d-stage">
          <motion.span
            className="clay-orb-particle orb-coral"
            animate={{ y: [0, -14, 0], x: [0, 6, 0], scale: [1, 1.15, 1] }}
            transition={{ duration: 4.4, repeat: Infinity, ease: "easeInOut" }}
            aria-hidden="true"
          />
          <motion.span
            className="clay-orb-particle orb-amber"
            animate={{ y: [0, 12, 0], x: [0, -8, 0], scale: [1, 0.9, 1] }}
            transition={{ duration: 5.2, repeat: Infinity, ease: "easeInOut", delay: 0.6 }}
            aria-hidden="true"
          />
          <motion.span
            className="clay-orb-particle orb-emerald"
            animate={{ y: [0, -10, 0], scale: [0.95, 1.12, 0.95] }}
            transition={{ duration: 3.8, repeat: Infinity, ease: "easeInOut", delay: 1.2 }}
            aria-hidden="true"
          />

          <Tilt3DCard className="hero-3d-image-wrap" intensity={11} lift={-6}>
            <motion.img
              src={heroMedical3d}
              alt="3D medical laptop, report sheet, magnifying glass and analytics illustration"
              className="hero-3d-image"
              animate={{ y: [0, -6, 0], rotate: [0, 0.8, -0.8, 0] }}
              transition={{ duration: 5, repeat: Infinity, ease: "easeInOut" }}
            />
            <motion.div
              className="hero-3d-scan-sheen"
              animate={{ x: ["-120%", "180%"] }}
              transition={{
                duration: 4.2,
                repeat: Infinity,
                repeatDelay: 2.5,
                ease: "easeInOut",
              }}
              aria-hidden="true"
            />
            <motion.div
              className="hero-3d-float-tag"
              animate={{ y: [0, -5, 0], scale: [1, 1.04, 1] }}
              transition={{ duration: 3, repeat: Infinity, ease: "easeInOut", delay: 0.4 }}
            >
              <CheckCircle2 size={13} />
              <span>{displayScore}% Ready</span>
            </motion.div>
          </Tilt3DCard>
        </div>
      </motion.section>

      {/* Right Analysis Summary Clay Card */}
      <Tilt3DCard
        className="clay-card analysis-summary-card"
        intensity={4}
        lift={-4}
        initial={{ opacity: 0, y: 18 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.55, delay: 0.1, ease: [0.22, 1, 0.36, 1] }}
      >
        <div className="card-header-row" style={{ marginBottom: 0 }}>
          <div className="card-title-group">
            <motion.span
              whileHover={{ rotate: [0, -10, 10, 0], scale: 1.1 }}
              style={{ display: "inline-flex" }}
            >
              <ClayChart3D size={28} />
            </motion.span>
            <h3>Your Document Analysis</h3>
          </div>

          <motion.button
            type="button"
            className="text-link-btn"
            onClick={onViewFullReport}
            whileHover={{ x: 3 }}
            whileTap={{ scale: 0.96 }}
          >
            <span>View Full Report</span>
            <ArrowRight size={14} />
          </motion.button>
        </div>

        <div className="analysis-split-body">
          <div className="clay-gauge-box">
            <svg className="clay-gauge-svg" viewBox="0 0 148 148" aria-hidden="true">
              <defs>
                <linearGradient id="terracottaRing" x1="14" y1="14" x2="134" y2="134" gradientUnits="userSpaceOnUse">
                  <stop stopColor="var(--terracotta)" />
                  <stop offset="1" stopColor="var(--coral)" />
                </linearGradient>
              </defs>

              {/* Rotating dashed inner calibration ring */}
              <motion.circle
                cx="74"
                cy="74"
                r="45"
                fill="none"
                stroke="var(--border)"
                strokeWidth="1.5"
                strokeDasharray="4 6"
                animate={{ rotate: 360 }}
                transition={{ duration: 24, repeat: Infinity, ease: "linear" }}
                style={{ transformOrigin: "74px 74px" }}
              />

              <circle
                cx="74"
                cy="74"
                r={radius}
                fill="none"
                stroke="var(--gauge-track)"
                strokeWidth="12"
              />
              <motion.circle
                cx="74"
                cy="74"
                r={radius}
                fill="none"
                stroke="url(#terracottaRing)"
                strokeWidth="12"
                strokeLinecap="round"
                strokeDasharray={circumference}
                initial={{ strokeDashoffset: circumference }}
                animate={{ strokeDashoffset: strokeOffset }}
                transition={{ duration: 0.9, ease: [0.22, 1, 0.36, 1] }}
                transform="rotate(-90 74 74)"
              />
            </svg>

            <motion.div
              className="clay-gauge-center"
              animate={{ scale: [1, 1.03, 1] }}
              transition={{ duration: 3, repeat: Infinity, ease: "easeInOut" }}
            >
              <span className="clay-gauge-number">{displayScore}%</span>
              <span className="clay-gauge-caption">
                {analysisStarted ? "Prepared" : "AI Readiness"}
              </span>
            </motion.div>
          </div>

          <div className="clay-metrics-stack">
            {metrics.map((m, idx) => (
              <motion.div
                key={m.label}
                className="clay-metric-item"
                whileHover={{ x: 3 }}
                transition={{ duration: 0.2 }}
              >
                <div className="clay-metric-top">
                  <span className="clay-metric-label">
                    <motion.span
                      whileHover={{ rotate: 12, scale: 1.15 }}
                      style={{ display: "inline-flex" }}
                    >
                      {m.icon}
                    </motion.span>
                    <span>{m.label}</span>
                  </span>
                  <span>{m.value}%</span>
                </div>
                <div className="clay-metric-track">
                  <motion.div
                    className="clay-metric-fill shimmer-fill"
                    style={{ background: m.gradient }}
                    initial={{ width: 0 }}
                    animate={{ width: `${m.value}%` }}
                    transition={{
                      duration: 0.85,
                      delay: 0.18 + idx * 0.09,
                      ease: [0.22, 1, 0.36, 1],
                    }}
                  />
                </div>
              </motion.div>
            ))}
          </div>
        </div>

        <p className="finding-row-meta" style={{ marginTop: 8 }}>
          Readiness percentages are illustrative UI indicators, not measured
          accuracy or clinical quality scores.
        </p>
        <div className="analysis-summary-footer">
          <span className="analysis-footer-chip">
            Format: <strong>{documentType}</strong>
          </span>
          <span className="analysis-footer-chip">
            Language: <strong>{selectedLanguage?.name || "English"}</strong>
          </span>
          <span className="mint-pill">
            {analysisStarted
              ? "Prepared"
              : file
              ? "Document Loaded"
              : "Zero-Diagnosis Mode"}
          </span>
        </div>
      </Tilt3DCard>
    </div>
  );
}

export default HeroAnalysisRow;
