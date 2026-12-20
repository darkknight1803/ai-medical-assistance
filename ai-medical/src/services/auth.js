/**
 * Supabase Auth via direct REST calls (no extra dependency).
 *
 * Configuration comes only from build-time env vars:
 *   VITE_SUPABASE_URL, VITE_SUPABASE_ANON_KEY
 * No keys are hard-coded. When either is absent the app runs in an explicit
 * demo mode (guest session only) and the UI must say so honestly.
 *
 * Session is stored in localStorage under `ai-medical-supabase-session`.
 * Auth changes are broadcast on window as `ai-medical-auth-change` so the UI
 * can clear per-user state (history, analysis) whenever identity changes.
 */

export const SUPABASE_SESSION_STORAGE_KEY = "ai-medical-supabase-session";
export const AUTH_CHANGE_EVENT = "ai-medical-auth-change";

const supabaseUrl = (import.meta.env?.VITE_SUPABASE_URL || "").replace(/\/+$/, "");
const supabaseAnonKey = import.meta.env?.VITE_SUPABASE_ANON_KEY || "";

export function isSupabaseConfigured() {
  return Boolean(supabaseUrl && supabaseAnonKey);
}

/** Demo mode = no Supabase configured, so only a guest session exists. */
export function isDemoMode() {
  return !isSupabaseConfigured();
}

function emitAuthChange(session) {
  if (typeof window !== "undefined") {
    window.dispatchEvent(
      new CustomEvent(AUTH_CHANGE_EVENT, {
        detail: { userId: session?.user?.id || null },
      })
    );
  }
}

export function getStoredSession() {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(SUPABASE_SESSION_STORAGE_KEY);
    if (!raw) return null;
    const session = JSON.parse(raw);
    if (!session?.access_token || !session?.user) return null;
    return session;
  } catch {
    return null;
  }
}

function storeSession(session) {
  try {
    if (session) {
      window.localStorage.setItem(
        SUPABASE_SESSION_STORAGE_KEY,
        JSON.stringify(session)
      );
    } else {
      window.localStorage.removeItem(SUPABASE_SESSION_STORAGE_KEY);
    }
  } catch {
    // Storage unavailable (private mode etc.) — session lasts for this page only
    // via the caller's React state; API calls simply won't find a token.
  }
  emitAuthChange(session);
  return session;
}

function normalizeSession(payload) {
  if (!payload?.access_token) return null;
  const expiresAt =
    payload.expires_at ||
    (payload.expires_in
      ? Math.floor(Date.now() / 1000) + Number(payload.expires_in)
      : null);
  return {
    access_token: payload.access_token,
    refresh_token: payload.refresh_token || null,
    expires_at: expiresAt,
    token_type: payload.token_type || "bearer",
    user: payload.user || null,
  };
}

export class AuthError extends Error {
  constructor(message, status = 0) {
    super(message);
    this.name = "AuthError";
    this.status = status;
  }
}

async function authRequest(path, { method = "POST", body, accessToken } = {}) {
  if (!isSupabaseConfigured()) {
    throw new AuthError(
      "Sign-in is not configured in this build (VITE_SUPABASE_URL / VITE_SUPABASE_ANON_KEY are not set). The app is in demo mode."
    );
  }
  let res;
  try {
    res = await fetch(`${supabaseUrl}/auth/v1${path}`, {
      method,
      headers: {
        apikey: supabaseAnonKey,
        "Content-Type": "application/json",
        ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
      },
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new AuthError("Cannot reach the sign-in service. Check your connection and try again.");
  }
  const text = await res.text();
  let data = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { msg: text };
    }
  }
  if (!res.ok) {
    const message =
      data?.msg ||
      data?.error_description ||
      data?.message ||
      data?.error ||
      `Sign-in service responded with HTTP ${res.status}.`;
    throw new AuthError(message, res.status);
  }
  return data;
}

export async function signInWithPassword(email, password) {
  const data = await authRequest("/token?grant_type=password", {
    body: { email: email.trim(), password },
  });
  const session = normalizeSession(data);
  if (!session) throw new AuthError("Sign-in did not return a session. Please try again.");
  return storeSession(session);
}

/**
 * Returns { session } when the project auto-confirms, or
 * { session: null, needsEmailConfirmation: true } when the user must first
 * click the confirmation link Supabase emails them.
 */
export async function signUpWithPassword(email, password) {
  const data = await authRequest("/signup", {
    body: { email: email.trim(), password },
  });
  const session = normalizeSession(data);
  if (session) {
    storeSession(session);
    return { session, needsEmailConfirmation: false };
  }
  return { session: null, needsEmailConfirmation: true };
}

export async function signOut() {
  const session = getStoredSession();
  // Clear locally first so the UI never keeps showing the previous user,
  // even if the network call fails.
  storeSession(null);
  if (session?.access_token && isSupabaseConfigured()) {
    try {
      await authRequest("/logout", { accessToken: session.access_token });
    } catch {
      // Local sign-out already done; server token expires on its own.
    }
  }
}

let refreshInFlight = null;

async function refreshSession(session) {
  if (!session?.refresh_token) return null;
  if (!refreshInFlight) {
    refreshInFlight = authRequest("/token?grant_type=refresh_token", {
      body: { refresh_token: session.refresh_token },
    })
      .then((data) => {
        const next = normalizeSession(data);
        // Refresh responses may omit `user`; keep the known identity.
        if (next && !next.user) next.user = session.user;
        return next ? storeSession(next) : storeSession(null);
      })
      .catch(() => storeSession(null))
      .finally(() => {
        refreshInFlight = null;
      });
  }
  return refreshInFlight;
}

/**
 * Returns a usable access token for API calls, refreshing first when the
 * stored token is expired or about to expire. Returns null when signed out
 * or when refresh fails (session is cleared in that case).
 */
export async function getValidAccessToken() {
  if (!isSupabaseConfigured()) return null;
  const session = getStoredSession();
  if (!session) return null;
  const nowSeconds = Math.floor(Date.now() / 1000);
  if (session.expires_at && session.expires_at - nowSeconds < 60) {
    const refreshed = await refreshSession(session);
    return refreshed?.access_token || null;
  }
  return session.access_token;
}

/** Display helpers — real identity only, never a placeholder person. */
export function getUserDisplayName(user) {
  if (!user) return null;
  const meta = user.user_metadata || {};
  return meta.full_name || meta.name || user.email || null;
}

export function getUserFirstName(user) {
  const name = getUserDisplayName(user);
  if (!name) return null;
  return name.includes("@") ? name.split("@")[0] : name.split(" ")[0];
}
