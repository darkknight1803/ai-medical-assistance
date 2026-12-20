import { AnimatePresence, motion } from "framer-motion";
import {
  ArrowRight,
  BarChart3,
  BellRing,
  ChevronsLeft,
  ChevronsRight,
  FileSearch,
  FolderKanban,
  ImagePlus,
  Layers,
  LayoutDashboard,
  LogIn,
  LogOut,
  Settings,
  ShieldCheck,
  TrendingUp,
} from "lucide-react";
import crownPro3d from "../assets/3d/crown-pro-3d.jpg";
import avatar3d from "../assets/3d/avatar-3d.jpg";
import BrandLogo3D from "./BrandLogo3D";
import { getUserDisplayName } from "../services/auth";

const NAV_SECTIONS = [
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { id: "analyze", label: "Analyse Document", icon: FileSearch },
  { id: "drawing", label: "Drawing Analyzer", icon: ImagePlus },
  { id: "report", label: "Detailed Report", icon: BarChart3 },
  { id: "trends", label: "Lab Trends", icon: TrendingUp },
  { id: "reminders", label: "Reminders & Alerts", icon: BellRing },
  { id: "guides", label: "Document Guides", icon: Layers },
  { id: "library", label: "My Library", icon: FolderKanban },
];

const NAV_UTILITY = [
  { id: "safety", label: "Safety & Help", icon: ShieldCheck },
  { id: "settings", label: "Settings & Profile", icon: Settings },
];

/**
 * Fixed Dark Chocolate Sidebar with Fold/Unfold rail animation,
 * icon micro-animations, Coral-Terracotta active pill, and 3D Crown card.
 */
function Sidebar({
  activePage,
  onSelectPage,
  isOpen,
  onCloseMobile,
  isFolded,
  onToggleFold,
  authUser = null,
  supabaseConfigured = false,
  onOpenAuth,
  onSignOut,
}) {
  const displayName = getUserDisplayName(authUser);
  const userLabel = displayName || "Demo — not signed in";
  const userSubLabel = authUser
    ? "Signed in"
    : supabaseConfigured
      ? "Tap to sign in"
      : "Demo mode";
  const handlePick = (id) => {
    onSelectPage(id);
    onCloseMobile();
  };

  const renderNavList = (items, offset = 0) =>
    items.map(({ id, label, icon: Icon }, idx) => {
      const isActive = activePage === id;
      return (
        <motion.button
          key={id}
          type="button"
          className={`sidebar-nav-btn ${isActive ? "is-active" : ""} ${
            isFolded ? "is-folded" : ""
          }`}
          onClick={() => handlePick(id)}
          title={isFolded ? label : undefined}
          initial={{ opacity: 0, x: -12 }}
          animate={{ opacity: 1, x: 0 }}
          transition={{ duration: 0.35, delay: (offset + idx) * 0.04 }}
          whileHover={{ x: isFolded ? 0 : 3 }}
          whileTap={{ scale: 0.97 }}
        >
          {isActive && (
            <motion.span
              layoutId="sidebarActivePill"
              className="sidebar-active-bg"
              transition={{ type: "spring", stiffness: 380, damping: 28 }}
            />
          )}
          <span className="sidebar-nav-content">
            <motion.span
              className="sidebar-icon-wrap"
              whileHover={{ rotate: -8, scale: 1.15 }}
              transition={{ type: "spring", stiffness: 400, damping: 18 }}
            >
              <Icon size={18} strokeWidth={2.1} />
            </motion.span>
            <AnimatePresence initial={false}>
              {!isFolded && (
                <motion.span
                  className="sidebar-label-text"
                  initial={{ opacity: 0, width: 0 }}
                  animate={{ opacity: 1, width: "auto" }}
                  exit={{ opacity: 0, width: 0 }}
                  transition={{ duration: 0.2 }}
                >
                  {label}
                </motion.span>
              )}
            </AnimatePresence>
          </span>
        </motion.button>
      );
    });

  return (
    <aside
      className={`sidebar ${isOpen ? "is-open" : ""} ${
        isFolded ? "is-folded" : ""
      }`}
      aria-label="Sidebar Navigation"
    >
      {/* Desktop Sidebar Fold / Unfold Handle */}
      <motion.button
        type="button"
        className="sidebar-fold-handle"
        onClick={onToggleFold}
        whileHover={{ scale: 1.12 }}
        whileTap={{ scale: 0.9 }}
        aria-label={isFolded ? "Unfold sidebar" : "Fold sidebar"}
        title={isFolded ? "Unfold sidebar" : "Fold sidebar"}
      >
        {isFolded ? <ChevronsRight size={15} /> : <ChevronsLeft size={15} />}
      </motion.button>

      <div className="sidebar-top">
        <div className="sidebar-brand">
          <BrandLogo3D size={46} />

          <AnimatePresence initial={false}>
            {!isFolded && (
              <motion.div
                initial={{ opacity: 0, x: -6 }}
                animate={{ opacity: 1, x: 0 }}
                exit={{ opacity: 0, x: -6 }}
                transition={{ duration: 0.22 }}
              >
                <div className="sidebar-brand-title">AI Medical</div>
                <div className="sidebar-brand-sub">Vision Document AI</div>
              </motion.div>
            )}
          </AnimatePresence>
        </div>

        <nav className="sidebar-nav">
          {renderNavList(NAV_SECTIONS, 0)}
          <div className="sidebar-divider" />
          {renderNavList(NAV_UTILITY, NAV_SECTIONS.length)}
        </nav>
      </div>

      <div className="sidebar-bottom">
        <AnimatePresence initial={false}>
          {!isFolded ? (
            <motion.div
              key="pro-full"
              className="sidebar-pro-card"
              initial={{ opacity: 0, scale: 0.94 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.9 }}
              whileHover={{ y: -3 }}
              transition={{ type: "spring", stiffness: 280, damping: 22 }}
            >
              <motion.div
                className="sidebar-crown-frame"
                animate={{ y: [0, -4, 0], rotate: [0, 1.5, -1.5, 0] }}
                transition={{ duration: 3.8, repeat: Infinity, ease: "easeInOut" }}
              >
                <img
                  src={crownPro3d}
                  alt="3D golden crown icon"
                  className="sidebar-crown-img"
                />
              </motion.div>

              <h4>Safety Verified</h4>
              <p>Explore clinical guides &amp; 50+ multilingual insights.</p>

              <motion.button
                type="button"
                className="sidebar-pro-btn sheen-btn"
                onClick={() => handlePick("guides")}
                whileHover={{ scale: 1.03 }}
                whileTap={{ scale: 0.96 }}
              >
                <span>Explore Guides</span>
                <ArrowRight size={13} />
              </motion.button>
            </motion.div>
          ) : (
            <motion.button
              key="pro-mini"
              type="button"
              className="sidebar-mini-crown-btn"
              onClick={() => handlePick("guides")}
              title="Explore Guides"
              initial={{ opacity: 0, scale: 0.8 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.8 }}
              whileHover={{ scale: 1.08, y: -2 }}
              whileTap={{ scale: 0.94 }}
            >
              <img
                src={crownPro3d}
                alt="Guides"
                className="sidebar-crown-img"
              />
            </motion.button>
          )}
        </AnimatePresence>

        <motion.button
          type="button"
          className={`sidebar-user-pill ${isFolded ? "is-folded" : ""}`}
          onClick={() => (authUser ? handlePick("settings") : onOpenAuth?.())}
          whileHover={{ scale: 1.02 }}
          whileTap={{ scale: 0.97 }}
          title={isFolded ? userLabel : undefined}
          aria-label={authUser ? `${userLabel} — open settings` : "Sign in"}
        >
          <div className="avatar-online-wrap">
            <img
              src={avatar3d}
              alt=""
              aria-hidden="true"
              className="sidebar-user-avatar"
            />
            <span className="avatar-pulse-dot" aria-hidden="true" />
          </div>
          {!isFolded && (
            <div className="sidebar-user-meta">
              <div className="sidebar-user-name">{userLabel}</div>
              <div className="sidebar-user-plan">{userSubLabel}</div>
            </div>
          )}
        </motion.button>
        {!isFolded &&
          (authUser ? (
            <button
              type="button"
              className="sidebar-auth-btn"
              onClick={() => onSignOut?.()}
            >
              <LogOut size={13} aria-hidden="true" />
              <span>Sign out</span>
            </button>
          ) : (
            <button
              type="button"
              className="sidebar-auth-btn"
              onClick={() => onOpenAuth?.()}
            >
              <LogIn size={13} aria-hidden="true" />
              <span>Sign in</span>
            </button>
          ))}
      </div>
    </aside>
  );
}

export default Sidebar;
