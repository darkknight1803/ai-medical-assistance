import { useMemo, useState } from "react";
import { ChevronLeft, ChevronRight, Eye, EyeOff } from "lucide-react";

function normalizeBox(rawBbox) {
  if (!Array.isArray(rawBbox) || rawBbox.length !== 4) return null;
  const nums = rawBbox.map(Number);
  if (nums.some((n) => Number.isNaN(n))) return null;

  let x;
  let y;
  let w;
  let h;

  if (Math.max(...nums) > 1) {
    // Legacy [ymin, xmin, ymax, xmax] 0..1000
    const [ymin, xmin, ymax, xmax] = nums.map((n) => Math.max(0, Math.min(1000, n)));
    x = xmin / 1000;
    y = ymin / 1000;
    w = Math.max(0.02, (xmax - xmin) / 1000);
    h = Math.max(0.02, (ymax - ymin) / 1000);
  } else {
    // Normalized [x, y, w, h] 0..1
    [x, y, w, h] = nums.map((n) => Math.max(0, Math.min(1, n)));
    w = Math.max(0.02, Math.min(1 - x, w));
    h = Math.max(0.02, Math.min(1 - y, h));
  }

  return {
    left: `${(x * 100).toFixed(2)}%`,
    top: `${(y * 100).toFixed(2)}%`,
    width: `${(w * 100).toFixed(2)}%`,
    height: `${(h * 100).toFixed(2)}%`,
  };
}

function getReliabilityTier(reliability) {
  const rel = String(reliability || "").toLowerCase();
  if (rel === "high") return "high";
  if (rel === "medium" || rel === "needs_verification") return "medium";
  return "low";
}

function getTierColors(tier, isActive) {
  if (tier === "high") {
    return {
      border: "#16a34a",
      background: isActive ? "rgba(22, 163, 74, 0.24)" : "rgba(22, 163, 74, 0.12)",
      badgeBg: "#16a34a",
    };
  }
  if (tier === "medium") {
    return {
      border: "#d97706",
      background: isActive ? "rgba(217, 119, 6, 0.26)" : "rgba(217, 119, 6, 0.14)",
      badgeBg: "#d97706",
    };
  }
  return {
    border: "#dc2626",
    background: isActive ? "rgba(220, 38, 38, 0.26)" : "rgba(220, 38, 38, 0.14)",
    badgeBg: "#dc2626",
  };
}

export default function ReliabilityOverlay({
  imagePreviewUrl,
  pages = [],
  items = [],
  activeBoxKey = null,
  onSelectBox,
  theme = "light",
}) {
  const [showOverlay, setShowOverlay] = useState(true);
  const [currentPage, setCurrentPage] = useState(1);
  const [hoveredKey, setHoveredKey] = useState(null);

  const totalPages = Math.max(
    1,
    pages?.length || 0,
    ...items.map((it) => Number(it.pageNumber || 1))
  );
  const safePage = Math.min(currentPage, totalPages);

  const pageBoxes = useMemo(() => {
    return items
      .filter((it) => Number(it.pageNumber || 1) === safePage)
      .map((it) => {
        const coords = normalizeBox(it.bbox);
        if (!coords) return null;
        return { ...it, coords, tier: getReliabilityTier(it.reliability) };
      })
      .filter(Boolean);
  }, [items, safePage]);

  const hasAnyBbox = useMemo(
    () => items.some((it) => normalizeBox(it.bbox) !== null),
    [items]
  );

  if (!imagePreviewUrl) return null;

  const isDark = theme === "dark";
  const tooltipBg = isDark ? "#231c1e" : "#ffffff";
  const tooltipText = isDark ? "#fff5ee" : "#2b2226";
  const tooltipBorder = isDark ? "rgba(255,255,255,0.16)" : "rgba(0,0,0,0.12)";

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      {hasAnyBbox && (
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 8,
          }}
        >
          <button
            type="button"
            className={`filter-pill-btn ${showOverlay ? "is-active" : ""}`}
            onClick={() => setShowOverlay((prev) => !prev)}
          >
            {showOverlay ? <Eye size={13} /> : <EyeOff size={13} />}
            <span>{showOverlay ? "Hide Reliability Overlay" : "Show Reliability Overlay"}</span>
          </button>

          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: 10,
              fontSize: 12,
              color: "var(--text-secondary)",
              flexWrap: "wrap",
            }}
          >
            <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
              <span style={{ width: 10, height: 10, borderRadius: 3, background: "#16a34a", display: "inline-block" }} />
              High
            </span>
            <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
              <span style={{ width: 10, height: 10, borderRadius: 3, background: "#d97706", display: "inline-block" }} />
              Medium
            </span>
            <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
              <span style={{ width: 10, height: 10, borderRadius: 3, background: "#dc2626", display: "inline-block" }} />
              Low
            </span>
          </div>
        </div>
      )}

      {totalPages > 1 && (
        <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13 }}>
          <button
            type="button"
            className="filter-pill-btn"
            disabled={safePage <= 1}
            onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
            aria-label="Previous page"
          >
            <ChevronLeft size={14} />
          </button>
          <span style={{ color: "var(--text-secondary)" }}>
            Page {safePage} of {totalPages}
          </span>
          <button
            type="button"
            className="filter-pill-btn"
            disabled={safePage >= totalPages}
            onClick={() => setCurrentPage((p) => Math.min(totalPages, p + 1))}
            aria-label="Next page"
          >
            <ChevronRight size={14} />
          </button>
        </div>
      )}

      <div
        className="preview-bbox-stage"
        style={{ position: "relative", width: "100%", overflow: "visible" }}
      >
        <img
          src={imagePreviewUrl}
          alt={`Uploaded medical document page ${safePage}`}
          className="preview-img"
          style={{ maxHeight: 480, width: "100%", objectFit: "contain", display: "block" }}
        />

        {hasAnyBbox &&
          showOverlay &&
          pageBoxes.map((box) => {
            const isActive = activeBoxKey === box.key;
            const isHovered = hoveredKey === box.key;
            const colors = getTierColors(box.tier, isActive);
            return (
              <div
                key={box.key}
                role="button"
                tabIndex={0}
                aria-label={`${box.label} (${box.reliabilityPct}% reliability)`}
                onClick={() => {
                  setHoveredKey(box.key);
                  if (onSelectBox) onSelectBox(box.key);
                }}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    setHoveredKey(box.key);
                    if (onSelectBox) onSelectBox(box.key);
                  }
                }}
                onMouseEnter={() => setHoveredKey(box.key)}
                onMouseLeave={() => setHoveredKey((prev) => (prev === box.key ? null : prev))}
                style={{
                  position: "absolute",
                  top: box.coords.top,
                  left: box.coords.left,
                  width: box.coords.width,
                  height: box.coords.height,
                  border: `2px solid ${colors.border}`,
                  backgroundColor: colors.background,
                  borderRadius: 4,
                  cursor: "pointer",
                  boxShadow: isActive ? `0 0 0 2px ${colors.border}` : "none",
                  zIndex: isHovered || isActive ? 20 : 10,
                  transition: "background-color 0.15s ease, box-shadow 0.15s ease",
                }}
              >
                {(isHovered || isActive) && (
                  <div
                    style={{
                      position: "absolute",
                      bottom: "100%",
                      left: 0,
                      marginBottom: 6,
                      minWidth: 200,
                      maxWidth: 280,
                      padding: "8px 10px",
                      borderRadius: 8,
                      backgroundColor: tooltipBg,
                      color: tooltipText,
                      border: `1px solid ${tooltipBorder}`,
                      boxShadow: "0 8px 20px rgba(0,0,0,0.18)",
                      fontSize: 12,
                      lineHeight: 1.4,
                      zIndex: 30,
                      pointerEvents: "none",
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", gap: 8, fontWeight: 600 }}>
                      <span>{box.label}</span>
                      <span
                        style={{
                          padding: "1px 6px",
                          borderRadius: 999,
                          backgroundColor: colors.badgeBg,
                          color: "#ffffff",
                          fontSize: 11,
                        }}
                      >
                        {box.reliabilityPct}%
                      </span>
                    </div>
                    {box.valueText && (
                      <div style={{ marginTop: 2 }}>
                        <strong>Value:</strong> {box.valueText}
                      </div>
                    )}
                    {box.sourceText && (
                      <div style={{ marginTop: 2, opacity: 0.8, wordBreak: "break-word" }}>
                        <strong>Source:</strong> {box.sourceText}
                      </div>
                    )}
                  </div>
                )}
              </div>
            );
          })}
      </div>
    </div>
  );
}
