//frontend/src/features/dashboard/ManagerLeases.jsx
//
// Property Manager — Leases.
// All leases (any status) in the manager's assigned properties via
// /dashboard/manager/leases (server-scoped to assigned properties). Filters to
// the navbar switcher's property (All = every assigned property). Each lease
// links to /manager/leases/:id, where the PM can view the lease, conduct
// inspections and transfer the tenant.
//
// Dec 2026 UX pass: same look and controls as the landlord list pages —
// status filter, search, pagination, status pills, table on desktop, cards on
// mobile. Defaults to Active, like the landlord Leases page.

import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { getManagerLeases } from "../../api/dashboard";
import { useProperty } from "../../context/PropertyContext";
import SearchBar from "../../components/ui/SearchBar";
import SEO from "../../components/SEO";
import Pagination from "../../components/Pagination";

const PER_PAGE = 25;

const fmtDate = (d) =>
  d
    ? new Date(d).toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" })
    : "—";

const STATUS_LABELS = {
  active: "Active",
  pending_inspection: "Pending inspection",
  transferred: "Transferred",
  ended: "Ended",
  terminated: "Terminated",
};

const pill = (s) =>
  `status-pill ${s === "active" ? "status-ok" : s === "pending_inspection" ? "status-partial" : "status-paid"}`;

export default function ManagerLeases() {
  const { activeProperty } = useProperty();
  const activePropertyId = activeProperty?.id || null;

  const [leases, setLeases] = useState([]);
  const [statusFilter, setStatusFilter] = useState("active");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const data = await getManagerLeases();
        if (!active) return;
        setLeases(data || []);
      } catch (err) {
        if (!active) return;
        setError(err?.response?.data?.detail || "Could not load your leases.");
      } finally {
        if (active) setLoading(false);
      }
    };
    load();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    setPage(1);
  }, [search, statusFilter, activePropertyId]);

  const inProperty = useMemo(
    () => leases.filter((l) => !activePropertyId || l.property_id === activePropertyId),
    [leases, activePropertyId]
  );

  const filtered = useMemo(() => {
    const byStatus = statusFilter ? inProperty.filter((l) => l.status === statusFilter) : inProperty;
    if (!search) return byStatus;
    const q = search.toLowerCase();
    return byStatus.filter((l) =>
      [l.tenant_name, l.property_name, l.unit_name, l.status].some(
        (v) => v != null && String(v).toLowerCase().includes(q)
      )
    );
  }, [inProperty, statusFilter, search]);

  const totalPages = Math.ceil(filtered.length / PER_PAGE);
  const paginated = filtered.slice((page - 1) * PER_PAGE, page * PER_PAGE);
  const label = (s) => STATUS_LABELS[s] || s;

  if (loading) return <p>Loading your leases...</p>;
  if (error) return <p className="error-text">{error}</p>;

  return (
    <section className="properties-page">
      <SEO title="Leases · AlphaOne" />
      <div className="properties-header">
        <h2>Leases {activeProperty ? `— ${activeProperty.name}` : ""}</h2>
      </div>

      {inProperty.length === 0 ? (
        <div className="empty-state">
          <p>No leases in this view yet.</p>
        </div>
      ) : (
        <>
          <div className="filter-search-row">
            <select
              className="input filter-dropdown"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              aria-label="Filter leases by status"
            >
              <option value="">All</option>
              {Object.entries(STATUS_LABELS).map(([value, text]) => (
                <option key={value} value={value}>{text}</option>
              ))}
            </select>

            <SearchBar
              placeholder="Search tenant, property, unit…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>

          {filtered.length === 0 ? (
            <p className="text-muted">No leases match your filters.</p>
          ) : (
            <>
              <div className="properties-table-wrapper hidden-mobile">
                <table className="properties-table">
                  <thead>
                    <tr>
                      <th>Tenant</th>
                      <th>Property</th>
                      <th>Unit</th>
                      <th>Status</th>
                      <th>Start</th>
                      <th>End</th>
                      <th>Rent (KES)</th>
                      <th></th>
                    </tr>
                  </thead>
                  <tbody>
                    {paginated.map((l) => (
                      <tr key={l.id}>
                        <td className="prop-name">{l.tenant_name || "—"}</td>
                        <td>{l.property_name}</td>
                        <td>{l.unit_name}</td>
                        <td><span className={pill(l.status)}>{label(l.status)}</span></td>
                        <td>{fmtDate(l.start_date)}</td>
                        <td>{fmtDate(l.end_date)}</td>
                        <td>{Number(l.rent_amount || 0).toLocaleString()}</td>
                        <td>
                          <Link to={`/manager/leases/${l.id}`} className="btn btn-secondary btn-sm">
                            View
                          </Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="hidden-desktop properties-cards">
                {paginated.map((l) => (
                  <div key={l.id} className="property-card card">
                    <div className="property-card-header">
                      <strong>{l.tenant_name || "—"}</strong>
                      <span className={pill(l.status)}>{label(l.status)}</span>
                    </div>
                    <div className="text-sm">{l.property_name} · {l.unit_name}</div>
                    <div className="text-sm">KES {Number(l.rent_amount || 0).toLocaleString()} / month</div>
                    <div className="text-sm text-muted">
                      {fmtDate(l.start_date)} – {fmtDate(l.end_date)}
                    </div>
                    <Link to={`/manager/leases/${l.id}`} className="btn btn-secondary btn-sm mt-sm">
                      View
                    </Link>
                  </div>
                ))}
              </div>

              {totalPages > 1 && (
                <Pagination currentPage={page} totalPages={totalPages} onPageChange={setPage} />
              )}
            </>
          )}
        </>
      )}
    </section>
  );
}
