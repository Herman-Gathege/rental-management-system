/*frontend/src/features/dashboard/layout/Sidebar.jsx*/
//
// Config-driven sidebar (Sprint 4.5, Chunk 5).
// Picks the menu array for the current user's role from navigation.js and
// renders it. No role-specific JSX blocks and no hardcoded menus — fixing a
// role's menu now means editing navigation.js only. Replaces the old version
// that hardcoded every role's tree (and gave FINANCE the manager menu).

import { NavLink, useLocation } from "react-router-dom";
import { useEffect, useState } from "react";
import { FiChevronDown, FiX } from "react-icons/fi";
import { useAuth } from "../../../context/AuthContext";
import {
  ownerNavigation,
  staffNavigation,
  financeNavigation,
  tenantNavigation,
  superAdminNavigation,
} from "../../../config/navigation";

const NAV_BY_ROLE = {
  LANDLORD: ownerNavigation,
  PROPERTY_MANAGER: staffNavigation,
  FINANCE: financeNavigation,
  TENANT: tenantNavigation,
  SYSTEM: superAdminNavigation,
};

export default function Sidebar({ mobileOpen = false, onMobileClose }) {
  const { user, organization } = useAuth();
  const location = useLocation();

  /* ===== Collapse state (persisted) ===== */
  const [collapsed, setCollapsed] = useState(
    () => localStorage.getItem("sidebarCollapsed") === "true",
  );
  useEffect(() => {
    localStorage.setItem("sidebarCollapsed", collapsed);
  }, [collapsed]);

  /* ===== Mobile drawer: auto-close on route change ===== */
  useEffect(() => {
    if (mobileOpen && onMobileClose) onMobileClose();
  }, [location.pathname]);

  /* ===== Mobile drawer: Escape to close ===== */
  useEffect(() => {
    if (!mobileOpen) return;
    const onEsc = (e) => {
      if (e.key === "Escape") onMobileClose?.();
    };
    document.addEventListener("keydown", onEsc);
    return () => document.removeEventListener("keydown", onEsc);
  }, [mobileOpen]);

  /* ===== ⌘/Ctrl+B: toggle sidebar collapse (desktop) ===== */
  useEffect(() => {
    const onKey = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key === "b") {
        e.preventDefault();
        setCollapsed((c) => !c);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  /* ===== Which groups are expanded (keyed by label) ===== */
  const [openMenus, setOpenMenus] = useState({});
  const toggleMenu = (label) =>
    setOpenMenus((prev) => ({ ...prev, [label]: !prev[label] }));

  const navigation = user ? NAV_BY_ROLE[user.role] || tenantNavigation : [];
  const isCollapsed = collapsed && !mobileOpen;

  /* ===== Auto-expand the group containing the active path ===== */
  useEffect(() => {
    const activePath = location.pathname;
    navigation.forEach((item) => {
      if (
        item.children?.some(
          (c) =>
            activePath === c.path || activePath.startsWith(c.path + "/"),
        )
      ) {
        setOpenMenus((prev) => ({ ...prev, [item.label]: true }));
      }
    });
  }, [location.pathname, user?.role]);

  if (!user) return null;

  const linkClass = ({ isActive }) =>
    `sidebar-link ${isActive ? "active" : ""}`;

  const renderItem = (item) => {
    const Icon = item.icon;

    // Collapsible group (has children)
    if (item.children) {
      const open = !!openMenus[item.label];
      return (
        <div key={item.label}>
          <button
            type="button"
            className="sidebar-link"
            onClick={() => toggleMenu(item.label)}
            aria-expanded={open}
          >
            {Icon && <Icon aria-hidden="true" />} {!isCollapsed && <span>{item.label}</span>}
            {!isCollapsed && (
              <FiChevronDown
                className={`chevron ${open ? "rotated" : ""}`}
                aria-hidden="true"
              />
            )}
          </button>

          {open && !isCollapsed && (
            <div className="sidebar-submenu">
              {item.children.map((child) => (
                <NavLink
                  key={child.path}
                  to={child.path}
                  className={linkClass}
                  end
                >
                  {child.label}
                </NavLink>
              ))}
            </div>
          )}
        </div>
      );
    }

    // Simple link
    return (
      <NavLink key={item.path} to={item.path} className={linkClass} end>
        {Icon && <Icon aria-hidden="true" />} {!isCollapsed && <span>{item.label}</span>}
      </NavLink>
    );
  };

  return (
    <>
      {mobileOpen && (
        <div
          className={`sidebar-backdrop ${mobileOpen ? "mobile-open" : ""}`}
          onClick={onMobileClose}
        />
      )}
      <aside
        className={`sidebar ${mobileOpen ? "mobile-open" : ""} ${isCollapsed ? "sidebar-collapsed" : ""}`}
      >
        {/* ===== HEADER ===== */}
        <div className="sidebar-header">
          {!isCollapsed && (
            <h2 className="sidebar-logo text-lg font-bold company-blue">
              {organization?.name || "Rental Manager"}
            </h2>
          )}
          <button
            type="button"
            className="sidebar-collapse-btn mr-sm"
            onClick={() => setCollapsed(!collapsed)}
            aria-label="Collapse sidebar"
          >
            <FiChevronDown className={isCollapsed ? "rotated" : ""} aria-hidden="true" />
          </button>
          <button
            type="button"
            className="sidebar-close-btn"
            onClick={onMobileClose}
            aria-label="Close menu"
          >
            <FiX aria-hidden="true" />
          </button>
        </div>

        {/* ===== NAV ===== */}
        <nav className="sidebar-nav flex flex-col gap-sm p-sm">
          {navigation.filter((item) => !item.pinned).map(renderItem)}
        </nav>

        {/* ===== PINNED SECTION ===== */}
        <div className="sidebar-pinned">
          {navigation.filter((item) => item.pinned).map(renderItem)}
        </div>
      </aside>
    </>
  );
}