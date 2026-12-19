// frontend/src/features/dashboard/layout/Navbar.jsx
//
// Sprint 4.5, Chunk 5: the mobile dropdown nav now maps FINANCE to its own
// financeNavigation (it used to share the manager menu). Everything else is
// unchanged.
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
import { useProperty } from "../../../context/PropertyContext";
import { FiMaximize, FiMinimize, FiMenu, FiX } from "react-icons/fi";
import { NavLink } from "react-router-dom";
import PropertySwitcher from "../../../components/PropertySwitcher/PropertySwitcher";
import TenantPropertySwitcher from "../../../components/PropertySwitcher/TenantPropertySwitcher";

export default function Navbar({ mobileOpen, onMobileMenuClick }) {
  const { user, logout } = useAuth();
  const { properties } = useProperty();
  const [open, setOpen] = useState(false);
  const [currentTime, setCurrentTime] = useState(new Date());
  const [isFullscreen, setIsFullscreen] = useState(
    !!document.fullscreenElement,
  );

  // ----------------------------
  // TIME HANDLING
  // ----------------------------
  useEffect(() => {
    const timer = setInterval(() => setCurrentTime(new Date()), 1000);
    return () => clearInterval(timer);
  }, []);

  // ----------------------------
  // FULLSCREEN HANDLING
  // ----------------------------
  useEffect(() => {
    const handler = () => setIsFullscreen(!!document.fullscreenElement);
    document.addEventListener("fullscreenchange", handler);
    return () => document.removeEventListener("fullscreenchange", handler);
  }, []);

  if (!user) return <header className="navbar" />;

  // ----------------------------
  // NORMALIZE ROLE
  // ----------------------------
  const role = user.role?.toLowerCase();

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
  const displayName = user.full_name || user.email || "User";
  const avatarLetter = (user.full_name || user.email || "U")
    .charAt(0)
    .toUpperCase();

  // Role-aware profile / settings destinations for the avatar menu
  const ROLE_PROFILE_PATHS = {
    landlord: "/owner/profile",
    property_manager: "/manager/profile",
    finance: "/finance/profile",
    tenant: "/tenant/profile",
    system: "/super-admin/profile",
  };
  const profilePath = ROLE_PROFILE_PATHS[role];
  const settingsPath = role === "landlord" ? "/owner/settings" : null;

  /* ===== Avatar menu: Esc + outside-click close ===== */
  const avatarRef = useRef(null);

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
    <header className="navbar flex justify-between items-center p-md">
      {/* LEFT */}
      <div className="flex items-center gap-md">
        <button
          type="button"
          className="mobile-sidebar-toggle"
          onClick={onMobileMenuClick}
          aria-expanded={mobileOpen}
          aria-label={mobileOpen ? "Close menu" : "Open menu"}
        >
          {mobileOpen ? <FiX size={20} /> : <FiMenu size={20} />}
        </button>
        <button
          type="button"
          onClick={toggleFullscreen}
          className="btn"
          title="Toggle Fullscreen"
        >
          {isFullscreen ? <FiMinimize size={20} /> : <FiMaximize size={20} />}
        </button>

        {/* Property Switcher — org properties (landlord / manager / finance) */}
        {showOrgSwitcher && <PropertySwitcher />}

        {/* Property Switcher — Sprint 4.5 (tenant: their own leased properties) */}
        {role === "tenant" && <TenantPropertySwitcher />}
      </div>

      {/* CENTER */}
      <div className="flex flex-col items-center text-sm hidden-mobile gap-md">
        <span className="text-muted mr-sm">{formattedDate}</span>
        <span className="text-bold">{formattedTime}</span>
      </div>

      {/* RIGHT */}
      <div className="relative flex items-center gap-xs" ref={avatarRef}>
        {/* Avatar */}
        <div
          className="avatar cursor-pointer"
          role="button"
          tabIndex={0}
          aria-haspopup="menu"
          aria-expanded={open}
          aria-label="Account menu"
          onClick={() => setOpen((o) => !o)}
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === " ") {
              e.preventDefault();
              setOpen((o) => !o);
            }
          }}
        >
          {avatarLetter}
        </div>

        {/* DROPDOWN */}
        {open && (
          <div className="dropdown dropdown-lg">
            {/* Header: avatar + name + email */}
            <div className="dropdown-header">
              <div className="avatar avatar-sm">{avatarLetter}</div>
              <div>
                <div className="dropdown-name">{displayName}</div>
                <div className="dropdown-email">{user.email || ""}</div>
              </div>
            </div>

            <div className="dropdown-divider" />

            {/* Menu items — role-aware */}
            {profilePath && (
              <NavLink
                to={profilePath}
                className="dropdown-item"
                role="menuitem"
                onClick={() => setOpen(false)}
              >
                Profile
              </NavLink>
            )}
            {settingsPath && (
              <NavLink
                to={settingsPath}
                className="dropdown-item"
                role="menuitem"
                onClick={() => setOpen(false)}
              >
                Settings
              </NavLink>
            )}

            <div className="dropdown-divider" />

            {/* Sign out — pinned at bottom */}
            <button
              type="button"
              className="dropdown-item dropdown-danger"
              role="menuitem"
              onClick={() => {
                setOpen(false);
                logout();
              }}
            >
              Sign out
            </button>
          </div>
        )}
      </div>
    </header>
  );
}
