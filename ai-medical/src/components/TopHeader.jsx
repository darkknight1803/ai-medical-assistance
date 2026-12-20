import { useMemo, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import {
  ArrowRight,
  Bell,
  ChevronDown,
  LogIn,
  LogOut,
  Menu,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  Sparkles,
  Sun,
} from "lucide-react";
import avatar3d from "../assets/3d/avatar-3d.jpg";
import { getUserDisplayName, getUserFirstName } from "../services/auth";

/**
 * Sticky Warm Cream / Dark Chocolate Top Header with animated waving greeting,
 * sidebar fold trigger, quick search, animated bell, Light/Dark switch, and 3D CTA.
 */
function TopHeader({
  theme,
  onToggleTheme,
  globalSearch,
  onGlobalSearchChange,
  onOpenMobileMenu,
  onJumpToAnalyze,
  onSelectPage,
  selectedLanguage,
  isSidebarFolded,
  onToggleSidebarFold,
  unreadNotificationCount = 0,
  authUser = null,
  supabaseConfigured = false,
  onOpenAuth,
  onSignOut,
}) {
  const displayName = getUserDisplayName(authUser);
  const firstName = getUserFirstName(authUser);
  const userLabel = displayName || "Demo — not signed in";
  const [showProfileMenu, setShowProfileMenu] = useState(false);

  const greeting = useMemo(() => {
    const hour = new Date().getHours();
    if (hour < 12) return "Good morning";
    if (hour < 17) return "Good afternoon";
    return "Good evening";
  }, []);

  return (
    <motion.header
      className="top-header"
      initial={{ y: -16, opacity: 0 }}
      animate={{ y: 0, opacity: 1 }}
      transition={{ duration: 0.45, ease: [0.22, 1, 0.36, 1] }}
    >
      <div className="top-header-left">
        <motion.button
          type="button"
          className="mobile-menu-btn"
          onClick={onOpenMobileMenu}
          whileTap={{ scale: 0.92 }}
          aria-label="Open navigation menu"
        >
          <Menu size={20} />
        </motion.button>

        <motion.button
          type="button"
          className="desktop-sidebar-fold-btn"
          onClick={onToggleSidebarFold}
          whileHover={{ scale: 1.08 }}
          whileTap={{ scale: 0.92 }}
          title={isSidebarFolded ? "Unfold sidebar" : "Fold sidebar"}
          aria-label={isSidebarFolded ? "Unfold sidebar" : "Fold sidebar"}
        >
          {isSidebarFolded ? (
            <PanelLeftOpen size={17} />
          ) : (
            <PanelLeftClose size={17} />
          )}
        </motion.button>

        <div className="header-greeting">
          <h2>
            {greeting}
            {firstName ? `, ${firstName}` : ""}{" "}
            <motion.span
              style={{ display: "inline-block", transformOrigin: "70% 70%" }}
              animate={{ rotate: [0, 16, -8, 16, 0] }}
              transition={{
                duration: 1.8,
                repeat: Infinity,
                repeatDelay: 4.5,
                ease: "easeInOut",
              }}
              aria-hidden="true"
            >
              👋
            </motion.span>
          </h2>
          <p>
            Understand medical reports &amp; prescriptions in{" "}
            {selectedLanguage?.name || "English"}
          </p>
        </div>
      </div>

      <motion.div
        className="header-search-box"
        whileFocus={{ scale: 1.01 }}
        transition={{ duration: 0.2 }}
      >
        <Search size={15} style={{ color: "var(--text-muted)", flexShrink: 0 }} />
        <input
          type="text"
          value={globalSearch}
          onChange={(e) => onGlobalSearchChange(e.target.value)}
          placeholder="Search languages, reports, guides..."
          aria-label="Search languages or guides"
        />
      </motion.div>

      <div className="top-header-actions">
        <motion.button
          type="button"
          className="clay-icon-btn reminder-bell-button"
          onClick={() => {
            setShowProfileMenu(false);
            onSelectPage?.("reminders");
          }}
          whileHover={{ y: -2, rotate: [0, -12, 12, -8, 0] }}
          whileTap={{ scale: 0.92 }}
          transition={{ duration: 0.4 }}
          aria-label={`Notifications${unreadNotificationCount ? `, ${unreadNotificationCount} unread` : ""}`}
          title="Open reminders and notifications"
        >
          <Bell size={17} />
          {unreadNotificationCount > 0 && (
            <span className="reminder-bell-count">
              {unreadNotificationCount > 99 ? "99+" : unreadNotificationCount}
            </span>
          )}
        </motion.button>

        {/* Light / Dark Mode Switch */}
        <motion.button
          type="button"
          className="theme-toggle-clay"
          onClick={onToggleTheme}
          whileHover={{ y: -2 }}
          whileTap={{ scale: 0.94 }}
          aria-label={`Switch to ${theme === "light" ? "Dark Chocolate" : "Warm Cream"} mode`}
        >
          <span className="theme-toggle-orb">
            <AnimatePresence mode="wait" initial={false}>
              <motion.span
                key={theme}
                initial={{ rotate: -90, opacity: 0, scale: 0.5 }}
                animate={{ rotate: 0, opacity: 1, scale: 1 }}
                exit={{ rotate: 90, opacity: 0, scale: 0.5 }}
                transition={{ duration: 0.24 }}
                style={{ display: "inline-flex" }}
              >
                {theme === "light" ? <Moon size={14} /> : <Sun size={14} />}
              </motion.span>
            </AnimatePresence>
          </span>
          <span className="theme-toggle-text">
            {theme === "light" ? "Dark" : "Light"}
          </span>
        </motion.button>

        {/* 3D Profile Dropdown */}
        <div className="popover-anchor">
          <motion.button
            type="button"
            className="profile-pill-btn"
            aria-haspopup="menu"
            aria-expanded={showProfileMenu}
            aria-label={authUser ? `Account: ${userLabel}` : "Account: not signed in"}
            onClick={() => {
              setShowProfileMenu((prev) => !prev);
            }}
            whileHover={{ y: -2 }}
            whileTap={{ scale: 0.95 }}
          >
            <img
              src={avatar3d}
              alt=""
              aria-hidden="true"
              className="profile-pill-avatar"
            />
            <span className="profile-pill-name">
              {authUser ? userLabel : "Sign in"}
            </span>
            <motion.span
              animate={{ rotate: showProfileMenu ? 180 : 0 }}
              transition={{ duration: 0.2 }}
              style={{ display: "inline-flex", color: "var(--text-muted)" }}
            >
              <ChevronDown size={14} />
            </motion.span>
          </motion.button>

          <AnimatePresence>
            {showProfileMenu && (
              <motion.div
                className="clay-popover"
                initial={{ opacity: 0, y: 10, scale: 0.95 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                exit={{ opacity: 0, y: 6, scale: 0.95 }}
                transition={{ type: "spring", stiffness: 360, damping: 26 }}
              >
                <div className="clay-popover-title">{userLabel}</div>
                {!authUser && (
                  <p className="popover-note">
                    {supabaseConfigured
                      ? "Sign in to keep your documents and history private to your account."
                      : "Demo mode — not signed in. Do not upload real medical reports."}
                  </p>
                )}
                <button
                  type="button"
                  className="popover-item"
                  style={{ width: "100%", border: "none", textAlign: "left" }}
                  onClick={() => {
                    onSelectPage("library");
                    setShowProfileMenu(false);
                  }}
                >
                  <span>My Document Library</span>
                </button>
                <button
                  type="button"
                  className="popover-item"
                  style={{ width: "100%", border: "none", textAlign: "left" }}
                  onClick={() => {
                    onSelectPage("settings");
                    setShowProfileMenu(false);
                  }}
                >
                  <span>Settings &amp; Language Defaults</span>
                </button>
                {authUser ? (
                  <button
                    type="button"
                    className="popover-item"
                    style={{ width: "100%", border: "none", textAlign: "left" }}
                    onClick={() => {
                      setShowProfileMenu(false);
                      onSignOut?.();
                    }}
                  >
                    <LogOut size={14} aria-hidden="true" />
                    <span>Sign out</span>
                  </button>
                ) : (
                  <button
                    type="button"
                    className="popover-item"
                    style={{ width: "100%", border: "none", textAlign: "left" }}
                    onClick={() => {
                      setShowProfileMenu(false);
                      onOpenAuth?.();
                    }}
                  >
                    <LogIn size={14} aria-hidden="true" />
                    <span>Sign in</span>
                  </button>
                )}
              </motion.div>
            )}
          </AnimatePresence>
        </div>

        {/* Prominent 3D Analyse Button with Gloss Sheen */}
        <motion.button
          type="button"
          className="header-primary-cta sheen-btn"
          onClick={onJumpToAnalyze}
          whileHover={{ y: -2, scale: 1.03 }}
          whileTap={{ scale: 0.96 }}
        >
          <motion.span
            animate={{ rotate: [0, 15, -15, 0], scale: [1, 1.15, 1] }}
            transition={{ duration: 3, repeat: Infinity, ease: "easeInOut" }}
            style={{ display: "inline-flex" }}
          >
            <Sparkles size={14} />
          </motion.span>
          <span>Analyse Document</span>
          <ArrowRight size={14} />
        </motion.button>
      </div>
    </motion.header>
  );
}

export default TopHeader;
