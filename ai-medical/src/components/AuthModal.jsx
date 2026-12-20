import { useEffect, useRef, useState } from "react";
import { Eye, EyeOff, Loader2, LogIn, ShieldAlert, UserPlus, X } from "lucide-react";
import {
  isSupabaseConfigured,
  signInWithPassword,
  signUpWithPassword,
} from "../services/auth";

/**
 * Email/password sign-in + sign-up modal backed by Supabase Auth REST.
 * When Supabase env vars are absent it explains demo mode instead of
 * pretending a login exists.
 */
function AuthModal({ open, onClose, onSignedIn }) {
  const [mode, setMode] = useState("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [isBusy, setIsBusy] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const emailRef = useRef(null);

  // Reset transient form state each time the dialog opens (render-time
  // adjustment, so no stale error/password from a previous attempt shows).
  const [prevOpen, setPrevOpen] = useState(open);
  if (prevOpen !== open) {
    setPrevOpen(open);
    if (open) {
      setError("");
      setNotice("");
      setPassword("");
      setShowPassword(false);
    }
  }

  useEffect(() => {
    if (!open) return undefined;
    const timer = window.setTimeout(() => emailRef.current?.focus(), 50);
    const onKeyDown = (event) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [open, onClose]);

  if (!open) return null;

  const configured = isSupabaseConfigured();

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (isBusy) return;
    setError("");
    setNotice("");
    setIsBusy(true);
    try {
      if (mode === "signin") {
        const session = await signInWithPassword(email, password);
        onSignedIn?.(session);
        onClose();
      } else {
        const { session, needsEmailConfirmation } = await signUpWithPassword(
          email,
          password
        );
        if (session) {
          onSignedIn?.(session);
          onClose();
        } else if (needsEmailConfirmation) {
          setNotice(
            "Account created. Please check your email and click the confirmation link, then sign in."
          );
          setMode("signin");
        }
      }
    } catch (err) {
      setError(err.message || "Authentication failed. Please try again.");
    } finally {
      setIsBusy(false);
    }
  };

  return (
    <div className="auth-modal-backdrop" onClick={onClose}>
      <div
        className="auth-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="auth-modal-title"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="auth-modal-head">
          <h2 id="auth-modal-title">
            {mode === "signin" ? "Sign in" : "Create account"}
          </h2>
          <button
            type="button"
            className="auth-modal-close"
            onClick={onClose}
            aria-label="Close sign-in dialog"
          >
            <X size={17} />
          </button>
        </div>

        {!configured ? (
          <div className="alert-clay-banner" role="status">
            <ShieldAlert size={17} style={{ flexShrink: 0 }} />
            <span>
              Demo mode — not signed in. Sign-in is not configured in this build
              (VITE_SUPABASE_URL / VITE_SUPABASE_ANON_KEY are not set). Do not
              upload real medical reports.
            </span>
          </div>
        ) : (
          <>
            <div className="auth-mode-tabs" role="tablist" aria-label="Authentication mode">
              <button
                type="button"
                role="tab"
                aria-selected={mode === "signin"}
                className={`auth-mode-tab ${mode === "signin" ? "is-active" : ""}`}
                onClick={() => {
                  setMode("signin");
                  setError("");
                }}
              >
                <LogIn size={14} aria-hidden="true" /> Sign in
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={mode === "signup"}
                className={`auth-mode-tab ${mode === "signup" ? "is-active" : ""}`}
                onClick={() => {
                  setMode("signup");
                  setError("");
                }}
              >
                <UserPlus size={14} aria-hidden="true" /> Sign up
              </button>
            </div>

            <p className="auth-modal-sub">
              Your documents and history are tied to your account, so only you
              can see them on this device.
            </p>

            {error && (
              <div className="alert-clay-banner" role="alert">
                <ShieldAlert size={16} style={{ flexShrink: 0 }} />
                <span>{error}</span>
              </div>
            )}
            {notice && (
              <div className="auth-notice" role="status">
                {notice}
              </div>
            )}

            <form className="auth-form" onSubmit={handleSubmit}>
              <label htmlFor="auth-email">Email</label>
              <input
                id="auth-email"
                ref={emailRef}
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                placeholder="you@example.com"
              />
              <label htmlFor="auth-password">Password</label>
              <div className="auth-password-field">
                <input
                  id="auth-password"
                  type={showPassword ? "text" : "password"}
                  autoComplete={mode === "signin" ? "current-password" : "new-password"}
                  required
                  minLength={6}
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  placeholder="At least 6 characters"
                />
                <button
                  type="button"
                  className="auth-password-toggle"
                  onClick={() => setShowPassword((value) => !value)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  aria-pressed={showPassword}
                  title={showPassword ? "Hide password" : "Show password"}
                >
                  {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </div>
              <button type="submit" className="btn-clay-primary auth-submit" disabled={isBusy}>
                {isBusy ? (
                  <>
                    <Loader2 size={15} className="spin-icon" />
                    <span>{mode === "signin" ? "Signing in…" : "Creating account…"}</span>
                  </>
                ) : (
                  <span>{mode === "signin" ? "Sign in" : "Create account"}</span>
                )}
              </button>
            </form>
          </>
        )}
      </div>
    </div>
  );
}

export default AuthModal;
