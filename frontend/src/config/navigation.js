/* frontend/src/config/navigation.js */
//
// Single source of truth for sidebar + navbar menus (Sprint 4.5, Chunk 5).
// Sidebar.jsx and Navbar.jsx both render from these arrays — no menu is
// hardcoded in JSX anymore. Each role's menu follows the role-dashboard guide
// (Phase 8). Items with `children` render as collapsible groups; items with a
// `path` render as a single link.

import {
  FiHome,
  FiUsers,
  FiFileText,
  FiSettings,
  FiBriefcase,
  FiDollarSign,
  FiKey,
  FiLayers,
  FiCheckSquare,
  FiUser,
  FiUploadCloud,
  FiBarChart2,
  FiBell,
  FiCreditCard,
  FiAlertCircle,
  FiActivity,
} from "react-icons/fi";

/* ================= LANDLORD / PORTFOLIO OWNER =================
 * Reconciled to match the existing landlord sidebar exactly so this
 * refactor doesn't change the owner experience.
 *
 * Sprint 7 polish: added "Finance Overview" at /owner/finance so the
 * landlord can see the same income / expenses / NOI dashboard the
 * finance user has. The route was already declared in AppRoutes —
 * this just surfaces it in the sidebar. Placed between Expenses and
 * Reports so all financial menu items sit together.
 *
 * Sprint 7 cleanup Batch 2: "Bulk Upload" at /owner/bulk-upload for
 * CSV imports of properties + units.
 *
 * Sprint 7 cleanup Batch 3: "Payment Review" as a child of "Rent &
 * Payments" — the persistent reconciliation queue for candidate
 * payments that couldn't be auto-matched (unmatched tenant, multiple
 * leases, no active lease, etc.).
 */
export const ownerNavigation = [
  { label: "Dashboard", icon: FiHome, path: "/owner/dashboard" },

  {
    label: "Financials",
    icon: FiDollarSign,
    children: [
      { label: "Billing & Charges", path: "/owner/billing" },
      { label: "Payment History", path: "/owner/payments/history" },
      { label: "Batch payment uploads", path: "/owner/payments/batch" },
      { label: "Payment Review", path: "/owner/payments/reconciliation" },
      { label: "Expenses", path: "/owner/expenses" },
      { label: "Finance Overview", path: "/owner/finance" },
      { label: "Reports", path: "/owner/reports" },
    ],
  },

  {
    label: "Portfolio",
    icon: FiBriefcase,
    children: [
      { label: "Properties", path: "/owner/properties" },
      { label: "Units", path: "/owner/units" },
      { label: "Tenants", path: "/owner/tenants" },
      // TODO: Notices & Evictions — the /owner/tenants/notices route
      // does not exist in AppRoutes.jsx yet. Kept in nav as a placeholder
      // for the future page. When the route lands, this item will start
      // working. Do NOT remove — deliberate placeholder.
      { label: "Notices & Evictions", path: "/owner/tenants/notices" },
      { label: "Leases", path: "/owner/leases" },
      { label: "Expired Leases", path: "/owner/leases/expired" },
      { label: "Bulk Upload", path: "/owner/bulk-upload" },
    ],
  },

  {
    label: "Operations",
    icon: FiActivity,
    children: [
      { label: "Tickets", path: "/owner/tickets" },
      { label: "Team", path: "/owner/team" },
      { label: "Notifications", path: "/owner/notifications" },
    ],
  },

  { label: "Settings", icon: FiSettings, path: "/owner/settings", pinned: true },
];

/* ================= PROPERTY MANAGER =================
 * Organized into collapsible groups matching the admin sidebar rhythm.
 * Paths use /manager/* (matches the StaffLayout mount in AppRoutes).
 */
export const staffNavigation = [
  { label: "Dashboard", icon: FiHome, path: "/manager/dashboard" },

  {
    label: "Portfolio",
    icon: FiBriefcase,
    children: [
      { label: "Properties", path: "/manager/properties" },
      { label: "Units", path: "/manager/units" },
      { label: "Tenants", path: "/manager/tenants" },
      { label: "Leases", path: "/manager/leases" },
    ],
  },

  {
    label: "Operations",
    icon: FiActivity,
    children: [
      { label: "Expenses", path: "/manager/expenses" },
      { label: "Tickets", path: "/manager/tickets" },
      { label: "Notifications", path: "/manager/notifications" },
    ],
  },

  { label: "Profile", icon: FiUser, path: "/manager/profile", pinned: true },
];

/* ================= FINANCE =================
 * Organized into collapsible groups matching the admin sidebar rhythm.
 * Kept distinct from the owner "Money" label (see navigation.test.js).
 * Paths use /finance/* (matches the finance mount in AppRoutes).
 */
export const financeNavigation = [
  { label: "Dashboard", icon: FiHome, path: "/finance" },

  {
    label: "Collections",
    icon: FiDollarSign,
    children: [
      { label: "Billing & Charges", path: "/finance/billing" },
      { label: "Payment History", path: "/finance/payments" },
      { label: "Batch Upload", path: "/finance/payments/batch" },
      { label: "Payment Review", path: "/finance/payments/reconciliation" },
    ],
  },

  {
    label: "Accounting",
    icon: FiBarChart2,
    children: [
      { label: "Expenses", path: "/finance/expenses" },
      { label: "Finance Overview", path: "/finance/finance" },
      { label: "Reports", path: "/finance/reports" },
    ],
  },

  {
    label: "Operations",
    icon: FiActivity,
    children: [
      { label: "Tickets", path: "/finance/tickets" },
      { label: "Notifications", path: "/finance/notifications" },
    ],
  },

  { label: "Profile", icon: FiUser, path: "/finance/profile", pinned: true },
];

/* ================= TENANT =================
 * Organized into collapsible groups matching the admin sidebar rhythm.
 */
export const tenantNavigation = [
  { label: "Dashboard", icon: FiHome, path: "/tenant" },

  {
    label: "My Home",
    icon: FiKey,
    children: [
      { label: "My Lease", path: "/tenant/lease" },
      { label: "Lease Checklist", path: "/tenant/inspections" },
    ],
  },

  {
    label: "Billing",
    icon: FiCreditCard,
    children: [
      { label: "My Payments", path: "/tenant/payments" },
      { label: "My Charges", path: "/tenant/charges" },
    ],
  },

  {
    label: "Support",
    icon: FiActivity,
    children: [
      { label: "My Tickets", path: "/tenant/tickets" },
      { label: "Notifications", path: "/tenant/notifications" },
    ],
  },

  { label: "Profile", icon: FiUser, path: "/tenant/profile", pinned: true },
];

/* ================= SYSTEM / SUPER ADMIN ================= */
export const superAdminNavigation = [
  { label: "Dashboard", icon: FiHome, path: "/super-admin/dashboard" },
  { label: "Organizations", icon: FiUsers, path: "/super-admin/organizations" },
  { label: "Notifications", icon: FiBell, path: "/super-admin/notifications" },
  { label: "Profile", icon: FiUser, path: "/super-admin/profile", pinned: true },
];

/* ================= MOBILE BOTTOM NAV =================
 * Per-role quick links for the mobile bottom bar (rendered by
 * components/BottomNav.jsx). Keep to 3–4 high-traffic destinations; the full
 * menu stays reachable via the navbar. Paths must match the role's mount in
 * AppRoutes. `end: true` is for index paths that are a prefix of their siblings
 * (e.g. "/tenant" is a prefix of "/tenant/lease"), so they only highlight on an
 * exact match.
 */
export const ownerBottomNav = [
  { label: "Home", icon: FiHome, path: "/owner/dashboard" },
  { label: "Properties", icon: FiBriefcase, path: "/owner/properties" },
  { label: "Tenants", icon: FiUsers, path: "/owner/tenants" },
  { label: "Payments", icon: FiDollarSign, path: "/owner/payments/history" },
];

export const staffBottomNav = [
  { label: "Home", icon: FiHome, path: "/manager/dashboard" },
  { label: "Properties", icon: FiBriefcase, path: "/manager/properties" },
  { label: "Tenants", icon: FiUsers, path: "/manager/tenants" },
  { label: "Tickets", icon: FiAlertCircle, path: "/manager/tickets" },
];

export const tenantBottomNav = [
  { label: "Home", icon: FiHome, path: "/tenant", end: true },
  { label: "Lease", icon: FiFileText, path: "/tenant/lease" },
  { label: "Tickets", icon: FiAlertCircle, path: "/tenant/tickets" },
  { label: "Payments", icon: FiDollarSign, path: "/tenant/payments" },
];

export const financeBottomNav = [
  { label: "Home", icon: FiHome, path: "/finance", end: true },
  { label: "Billing", icon: FiFileText, path: "/finance/billing" },
  { label: "Payments", icon: FiDollarSign, path: "/finance/payments" },
  { label: "Finance", icon: FiBarChart2, path: "/finance/finance" },
];

export const superAdminBottomNav = [
  { label: "Home", icon: FiHome, path: "/super-admin/dashboard" },
  { label: "Orgs", icon: FiUsers, path: "/super-admin/organizations" },
];
