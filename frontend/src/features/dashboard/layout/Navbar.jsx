// frontend/src/features/dashboard/layout/Navbar.jsx
//
// Sprint 4.5, Chunk 5: the mobile dropdown nav now maps FINANCE to its own
// financeNavigation (it used to share the manager menu). Everything else is
// unchanged.
//
// Dec 2026: the clock pauses while a dropdown (<select>) has focus — its
// per-second repaint made long open dropdown lists flicker.
//
// Sprint 4.5 tenant portal: tenants now get their own property switcher
// (TenantPropertySwitcher), sourced from their leases rather than the org.
//
// Portal updates: FINANCE now also gets the org PropertySwitcher (scoped to
// their assigned properties via list_properties), shown only when they have
// at least one assignment so an unassigned finance user doesn't see an empty
// switcher.

import { useState, useEffect, useRef } from "react";
import { useAuth } from "../../../context/AuthContext";
import { displayName as getDisplayName, displayInitial } from "../../../utils/displayName";
import { useProperty } from "../../../context/PropertyContext";
import {
  FiMaximize,
  FiMinimize,
  FiMenu,
  FiX,
  FiChevronDown,
  FiUser,
  FiSettings,
  FiLogOut,
} from "react-icons/fi";
import { NavLink } from "react-router-dom";
import PropertySwitcher from "../../../components/PropertySwitcher/PropertySwitcher";
import TenantPropertySwitcher from "../../../components/PropertySwitcher/TenantPropertySwitcher";

const ROLE_LABELS = {
  landlord: "Landlord",
  property_manager: "Property Manager",
  finance: "Finance",
  tenant: "Tenant",
  system: "Super Admin",
};

const ROLE_PROFILE_PATHS = {
  landlord: "/owner/profile",
  property_manager: "/manager/profile",
  finance: "/finance/profile",
  tenant: "/tenant/profile",
  system: "/super-admin/profile",
};

function getInitials(name, email) {
  const source = (name || "").trim();
  if (source) {
    const parts = source.split(/\s+/).filter(Boolean);
    if (parts.length >= 2) {
      return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
    }
    return source.slice(0, 2).toUpperCase();
  }
  const fallback = (email || "U").trim();
  return fallback.charAt(0).toUpperCase();
}

export default function Navbar({ mobileOpen = false, onMobileMenuClick }) {
  const { user, logout } = useAuth();
  const { properties } = useProperty();
  const [open, setOpen] = useState(false);
  const [currentTime, setCurrentTime] = useState(new Date());
  const [isFullscreen, setIsFullscreen] = useState(
    !!document.fullscreenElement,
  );
  const avatarRef = useRef(null);

  // ----------------------------
  // TIME HANDLING
  // ----------------------------
  // Dec 2026: the clock repaints the sticky navbar every second. A long
  // native dropdown list (e.g. Expense category) can open upward over the
  // navbar, and that repaint makes the open list flicker. So the clock holds
  // still while a <select> has focus, and catches up as soon as it loses it.
  useEffect(() => {
    const tick = () => {
      if (document.activeElement?.tagName === "SELECT") return;
      setCurrentTime(new Date());
    };
    const timer = setInterval(tick, 1000);
    const onFocusOut = (e) => {
      if (e.target?.tagName === "SELECT") setCurrentTime(new Date());
    };
    document.addEventListener("focusout", onFocusOut);
    return () => {
      clearInterval(timer);
      document.removeEventListener("focusout", onFocusOut);
    };
  }, []);

  // ----------------------------
  // FULLSCREEN HANDLING
  // ----------------------------
  useEffect(() => {
    const handler = () => setIsFullscreen(!!document.fullscreenElement);
    document.addEventListener("fullscreenchange", handler);
    return () => document.removeEventListener("fullscreenchange", handler);
  }, []);

  /* ===== Avatar menu: Esc + outside-click close ===== */
  useEffect(() => {
    if (!open) return;
    const onEsc = (e) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("keydown", onEsc);
    return () => document.removeEventListener("keydown", onEsc);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const onDocClick = (e) => {
      if (avatarRef.current && !avatarRef.current.contains(e.target)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, [open]);

  if (!user) return <header className="navbar" />;

  // ----------------------------
  // NORMALIZE ROLE
  // ----------------------------
  const role = user.role?.toLowerCase();
  const roleLabel = ROLE_LABELS[role] || (user.role ? user.role.replace(/_/g, " ") : "User");

  // Who sees the org property switcher. Landlord + property manager always;
  // finance only when they actually have assigned properties (strict scoping
  // means an unassigned finance user has none -> hide rather than show empty).
  const showOrgSwitcher =
    role === "landlord" ||
    role === "property_manager" ||
    (role === "finance" && (properties?.length || 0) > 0);

  // ----------------------------
  // USER DISPLAY HELPERS
  // ----------------------------
  const displayName = getDisplayName(user);
  const avatarInitials = displayInitial(user);
  const profilePath = ROLE_PROFILE_PATHS[role];
  const settingsPath = role === "landlord" ? "/owner/settings" : null;

  // ----------------------------
  // FORMATTED TIME
  // ----------------------------
  const formattedTime = currentTime.toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });

  const formattedDate = currentTime.toLocaleDateString([], {
    weekday: "short",
    day: "numeric",
    month: "short",
    year: "numeric",
  });

  // ----------------------------
  // FULLSCREEN TOGGLE
  // ----------------------------
  const toggleFullscreen = () => {
    if (!document.fullscreenElement) {
      document.documentElement.requestFullscreen().catch(console.error);
    } else {
      document.exitFullscreen();
    }
  };

  return (
    <header className="navbar flex justify-between items-center">
      {/* LEFT */}
      <div className="flex items-center gap-md">
        <button
          type="button"
          className="mobile-sidebar-toggle"
          onClick={onMobileMenuClick}
          aria-expanded={mobileOpen}
          aria-label={mobileOpen ? "Close menu" : "Open menu"}
        >
          {mobileOpen ? <FiX size={20} aria-hidden="true" /> : <FiMenu size={20} aria-hidden="true" />}
        </button>
        <button
          type="button"
          onClick={toggleFullscreen}
          className="btn-ghost"
          title="Toggle Fullscreen"
          aria-label={isFullscreen ? "Exit fullscreen" : "Enter fullscreen"}
        >
          {isFullscreen ? <FiMinimize size={18} aria-hidden="true" /> : <FiMaximize size={18} aria-hidden="true" />}
        </button>

        {/* Property Switcher — org properties (landlord / manager / finance) */}
        {showOrgSwitcher && <PropertySwitcher />}

        {/* Property Switcher — Sprint 4.5 (tenant: their own leased properties) */}
        {role === "tenant" && <TenantPropertySwitcher />}
      </div>

      {/* CENTER */}
      <div
        className="flex flex-col items-center text-sm hidden-mobile"
        style={{ gap: '4px' }}
      >
        <span
          className="text-muted"
          style={{ display: 'block', marginBottom: '6px' }}
        >
          {formattedDate}
        </span>
        <span
          className="text-bold"
          style={{ display: 'block' }}
        >
          {formattedTime}
        </span>
      </div>

      {/* RIGHT */}
      <div className="relative flex items-center" ref={avatarRef}>
        <button
          type="button"
          className={`avatar-trigger ${open ? "is-open" : ""}`}
          aria-haspopup="menu"
          aria-expanded={open}
          aria-label="Account menu"
          onClick={() => setOpen((o) => !o)}
        >
          <span className="avatar" aria-hidden="true">
            {avatarInitials}
          </span>
          <span className="avatar-trigger-meta hidden-mobile">
            <span className="avatar-trigger-name">{displayName}</span>
            <span className="avatar-trigger-role">{roleLabel}</span>
          </span>
          <FiChevronDown
            size={15}
            className={`avatar-trigger-chevron hidden-mobile ${open ? "is-open" : ""}`}
            aria-hidden="true"
          />
        </button>

        {/* DROPDOWN */}
        {open && (
          <div className="dropdown avatar-dropdown" role="menu">
            {/* Header: avatar + name + email + role */}
            <div className="dropdown-header">
              <div className="avatar avatar-md" aria-hidden="true">
                {avatarInitials}
              </div>
              <div className="dropdown-user-info">
                <div className="dropdown-name">{displayName}</div>
                {user.email && <div className="dropdown-email">{user.email}</div>}
                <span className="dropdown-role-badge">{roleLabel}</span>
              </div>
            </div>

            <div className="dropdown-divider" />

            {/* Menu items — role-aware */}
            <div className="dropdown-group">
              {profilePath && (
                <NavLink
                  to={profilePath}
                  className="dropdown-item"
                  role="menuitem"
                  onClick={() => setOpen(false)}
                >
                  <FiUser size={16} aria-hidden="true" />
                  <span>Profile</span>
                </NavLink>
              )}
              {settingsPath && (
                <NavLink
                  to={settingsPath}
                  className="dropdown-item"
                  role="menuitem"
                  onClick={() => setOpen(false)}
                >
                  <FiSettings size={16} aria-hidden="true" />
                  <span>Settings</span>
                </NavLink>
              )}
            </div>

            <div className="dropdown-divider" />

            {/* Sign out */}
            <div className="dropdown-group">
              <button
                type="button"
                className="dropdown-item dropdown-item--danger"
                role="menuitem"
                onClick={() => {
                  setOpen(false);
                  logout();
                }}
              >
                <FiLogOut size={16} aria-hidden="true" />
                <span>Sign out</span>
              </button>
            </div>
          </div>
        )}
      </div>
    </header>
  );
}
