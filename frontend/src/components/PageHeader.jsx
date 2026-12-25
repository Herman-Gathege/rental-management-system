import { Link } from "react-router-dom";
import { FiChevronRight } from "react-icons/fi";

export default function PageHeader({ crumbs = [], title, subtitle, actions }) {
  return (
    <div className="page-header">
      <nav className="page-breadcrumb" aria-label="Breadcrumb">
        <Link to="/owner/dashboard" className="bc-item">Dashboard</Link>
        <FiChevronRight className="bc-sep" aria-hidden="true" />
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
