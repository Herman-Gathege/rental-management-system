//frontend/src/features/dashboard/ManagerUnits.jsx
//
// Property Manager — Units (read-only).
// Units across the manager's assigned properties, with occupancy + current
// tenant, via /dashboard/manager/units (server-scoped to assigned properties).
// Filters to the property chosen in the navbar switcher (All = every assigned
// property).
//
// Dec 2026 UX pass: same look and controls as the landlord Units page —
// status filter (All / Occupied / Vacant), search, pagination, status pills,
// table on desktop, cards on mobile. No "Add Unit" and no unit detail link:
// managers have no unit create/detail routes.

import { useEffect, useMemo, useState } from "react";
import { getManagerUnits } from "../../api/dashboard";
import { useProperty } from "../../context/PropertyContext";
import SearchBar from "../../components/ui/SearchBar";
import SEO from "../../components/SEO";
import Pagination from "../../components/Pagination";

const PER_PAGE = 25;

export default function ManagerUnits() {
  const { activeProperty } = useProperty();
  const activePropertyId = activeProperty?.id || null;

  const [units, setUnits] = useState([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const data = await getManagerUnits();
        if (!active) return;
        setUnits(data || []);
      } catch (err) {
        if (!active) return;
        setError(err?.response?.data?.detail || "Could not load your units.");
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
    () => units.filter((u) => !activePropertyId || u.property_id === activePropertyId),
    [units, activePropertyId]
  );

  const filtered = useMemo(() => {
    const byStatus = statusFilter ? inProperty.filter((u) => u.status === statusFilter) : inProperty;
    if (!search) return byStatus;
    const q = search.toLowerCase();
    return byStatus.filter((u) =>
      [u.name, u.property_name, u.tenant_name, u.status].some(
        (v) => v != null && String(v).toLowerCase().includes(q)
      )
    );
  }, [inProperty, statusFilter, search]);

  const totalPages = Math.ceil(filtered.length / PER_PAGE);
  const paginated = filtered.slice((page - 1) * PER_PAGE, page * PER_PAGE);
  const occupied = inProperty.filter((u) => u.status === "occupied").length;
  const pill = (s) => `status-pill ${s === "occupied" ? "status-ok" : "status-owed"}`;

  if (loading) return <p>Loading your units...</p>;
  if (error) return <p className="error-text">{error}</p>;

  return (
    <section className="properties-page">
      <SEO title="Units · AlphaOne" />
      <div className="properties-header">
        <h2>Units {activeProperty ? `— ${activeProperty.name}` : ""}</h2>
        {inProperty.length > 0 && (
          <span className="text-sm text-muted">
            {inProperty.length} units · {occupied} occupied
          </span>
        )}
      </div>

      {inProperty.length === 0 ? (
        <div className="empty-state">
          <p>No units in this view yet.</p>
        </div>
      ) : (
        <>
          <div className="filter-search-row">
            <select
              className="input filter-dropdown"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              aria-label="Filter units by status"
            >
              <option value="">All</option>
              <option value="occupied">Occupied</option>
              <option value="vacant">Vacant</option>
            </select>

            <SearchBar
              placeholder="Search unit, property, tenant…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>

          {filtered.length === 0 ? (
            <p className="text-muted">No units match your filters.</p>
          ) : (
            <>
              <div className="properties-table-wrapper hidden-mobile">
                <table className="properties-table">
                  <thead>
                    <tr>
                      <th>Unit</th>
                      <th>Property</th>
                      <th>Rent (KES)</th>
                      <th>Status</th>
                      <th>Tenant</th>
                    </tr>
                  </thead>
                  <tbody>
                    {paginated.map((u) => (
                      <tr key={u.id}>
                        <td className="prop-name">{u.name}</td>
                        <td>{u.property_name}</td>
                        <td>{Number(u.rent_amount || 0).toLocaleString()}</td>
                        <td><span className={pill(u.status)}>{u.status}</span></td>
                        <td>{u.tenant_name || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="hidden-desktop properties-cards">
                {paginated.map((u) => (
                  <div key={u.id} className="property-card card">
                    <div className="property-card-header">
                      <strong>{u.name}</strong>
                      <span className={pill(u.status)}>{u.status}</span>
                    </div>
                    <div className="text-sm">{u.property_name}</div>
                    <div className="text-sm">KES {Number(u.rent_amount || 0).toLocaleString()}</div>
                    {u.tenant_name && <div className="text-sm text-muted">Tenant: {u.tenant_name}</div>}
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
