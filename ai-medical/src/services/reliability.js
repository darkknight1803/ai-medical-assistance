/**
 * Illustrative reliability percentage for display only.
 * These are fixed mappings from the backend's qualitative reliability
 * labels, NOT measured accuracy values.
 */
export function getReliabilityPercent(reliability, visualConfidence) {
  const rel = String(reliability || "").toLowerCase();
  if (rel === "high") return 95;
  if (rel === "medium") return 75;
  if (rel === "needs_verification") return 65;
  if (rel === "unreadable_flagged" || rel === "low") return 35;
  const vc = String(visualConfidence || "").toLowerCase();
  if (vc === "high") return 92;
  if (vc === "medium") return 72;
  if (vc === "low") return 40;
  return 60;
}
