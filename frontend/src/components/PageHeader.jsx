// frontend/src/components/PageHeader.jsx
//
// Breadcrumb + page title + actions (Item A).
//
// Dec 2026 adjustments (props unchanged):
//   - The "Dashboard" crumb links to the dashboard of the area the user is in
//     (/owner, /finance, /manager, /tenant) instead of always /owner, since
//     several pages are shared between roles.
//   - The separator after "Dashboard" only shows when more crumbs follow, so
//     a page with no crumbs doesn't end in a stray ">".
import { Link, useLocation } from "react-router-dom";
import { FiChevronRight } from "react-icons/fi";

const AREAS = ["owner", "finance", "manager", "tenant"];

export default function PageHeader({ crumbs = [], title, subtitle, actions }) {
  const { pathname } = useLocation();
  const area = pathname.split("/")[1];
  const dashboardPath = `/${AREAS.includes(area) ? area : "owner"}/dashboard`;

  return (
    <div className="page-header">
      <nav className="page-breadcrumb" aria-label="Breadcrumb">
        <Link to={dashboardPath} className="bc-item">Dashboard</Link>
        {crumbs.length > 0 && <FiChevronRight className="bc-sep" aria-hidden="true" />}
        {crumbs.map((c, i) => (
          <span key={i} style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
            {c.to ? <Link to={c.to} className="bc-item">{c.label}</Link> : <span className="bc-current">{c.label}</span>}
            {i < crumbs.length - 1 && <FiChevronRight className="bc-sep" aria-hidden="true" />}
          </span>
        ))}
      </nav>
      {title && <h1 className="page-title">{title}</h1>}
      {subtitle && <p className="text-muted">{subtitle}</p>}
      {actions && <div className="page-actions">{actions}</div>}
    </div>
  );
}
