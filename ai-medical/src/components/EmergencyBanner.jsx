import { useState } from "react";
import { PhoneCall, Siren } from "lucide-react";

/**
 * Prominent emergency banner rendered when a backend analysis/chat response
 * carries `emergency_alert`. It can be acknowledged, but acknowledgement only
 * calms the styling — the message and action stay visible in the report and
 * can never be dismissed into invisibility.
 */
function EmergencyBanner({ alert }) {
  const [acknowledged, setAcknowledged] = useState(false);
  if (!alert || alert.detected === false) return null;

  const message =
    alert.message ||
    "Possible emergency signs were detected. Please seek urgent medical help now.";
  const action =
    alert.action ||
    "Call 112 (India emergency number) or your local emergency number immediately.";

  return (
    <div
      className={`emergency-banner ${acknowledged ? "is-acknowledged" : ""}`}
      role="alert"
    >
      <Siren size={22} aria-hidden="true" className="emergency-banner-icon" />
      <div className="emergency-banner-body">
        <strong className="emergency-banner-title">
          Emergency warning{alert.category ? ` — ${alert.category}` : ""}
        </strong>
        <p>{message}</p>
        <p className="emergency-banner-action">{action}</p>
        <div className="emergency-banner-actions">
          <a className="emergency-call-btn" href="tel:112">
            <PhoneCall size={15} aria-hidden="true" />
            <span>Call 112</span>
          </a>
          {!acknowledged && (
            <button
              type="button"
              className="emergency-ack-btn"
              onClick={() => setAcknowledged(true)}
            >
              I understand — keep this warning visible
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

export default EmergencyBanner;
