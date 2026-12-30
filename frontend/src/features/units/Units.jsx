// frontend/src/features/units/Units.jsx
// Dec 2026 (Item A): page title + breadcrumb via <PageHeader>.
// Dec 2026 (Batch B, Item 1): Export (Excel / PDF) of the current filtered rows.
// Dec 2026 (Item 9): unit status (blocked / under repair) and frozen units —
// extra filter options, badges, and export columns.
// Dec 2026: the block reason (status_note) shows on the badge and in exports.
import { useEffect, useMemo, useState } from "react";
import { getUnits } from "../../api/units";
import { useProperty } from "../../context/PropertyContext";
import { Link, useLocation } from "react-router-dom";
import SearchBar from "../../components/ui/SearchBar";
import SEO from "../../components/SEO";
import PageHeader from "../../components/PageHeader";
import ExportMenu from "../../components/ExportMenu";
import Pagination from "../../components/Pagination";

const UNIT_STATUS_LABEL = { blocked: "Blocked", under_repair: "Under repair" };

// Badges for a unit's status / freeze (nothing for an available, unfrozen unit).
function UnitFlags({ u }) {
  return (
    <>
      {UNIT_STATUS_LABEL[u.status] && (
        <span
          className="status-pill status-partial"
          style={{ marginLeft: 6 }}
          title={u.status_note || undefined}
        >
          {UNIT_STATUS_LABEL[u.status]}
          {u.status_note ? ` · ${u.status_note}` : ""}
        </span>
      )}
      {u.is_frozen && (
        <span className="status-pill status-paid" style={{ marginLeft: 6 }}>
          Frozen
        </span>
      )}
    </>
  );
}

const EXPORT_COLUMNS = [
  { label: "Unit", value: (u) => u.name },
  { label: "Property", value: (u) => u.property_name },
  { label: "Rent (KES)", value: (u) => Number(u.rent_amount || 0) },
  { label: "Status", value: (u) => u.occupancy_status },
  { label: "Unit status", value: (u) => UNIT_STATUS_LABEL[u.status] || "Available" },
  { label: "Status reason", value: (u) => u.status_note || "" },
  { label: "Frozen", value: (u) => (u.is_frozen ? "Yes" : "No") },
  { label: "Tenant", value: (u) => u.tenant_name || "" },
];

export default function Units() {
  const { activeProperty } = useProperty();
  const location = useLocation();

  // The "Vacant Units" menu points at /owner/units/vacant; that just preselects
  // the Vacant filter on this same page. "All Units" (/owner/units) defaults to
  // All. Either way the user can switch between All / Occupied / Vacant.
  const isVacantRoute = location.pathname.endsWith("/vacant");

  const [units, setUnits] = useState([]);
  const [statusFilter, setStatusFilter] = useState(isVacantRoute ? "vacant" : "");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const PER_PAGE = 25;
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  // Keep the filter in sync if the user navigates between the two menu items
  // without a full remount.
  useEffect(() => {
    setStatusFilter(isVacantRoute ? "vacant" : "");
  }, [isVacantRoute]);

  useEffect(() => {
    const fetch = async () => {
      try {
        setLoading(true);
        const data = await getUnits(activeProperty?.id || null);
        setUnits(data);
      } catch (err) {
        setError(err.response?.data?.detail || "Failed to load units");
      } finally {
        setLoading(false);
      }
    };
    fetch();
  }, [activeProperty]);

  useEffect(() => {
    setPage(1);
  }, [search, statusFilter]);

  const filtered = useMemo(() => {
    // Occupied / Vacant use occupancy; Blocked / Under repair use the unit's
    // status; Frozen uses the freeze flag (Item 9).
    const matches = (u) => {
      if (!statusFilter) return true;
      if (statusFilter === "occupied" || statusFilter === "vacant") {
        return u.occupancy_status === statusFilter;
      }
      if (statusFilter === "frozen") return !!u.is_frozen;
      return u.status === statusFilter;
    };
    const byStatus = units.filter(matches);
    if (!search) return byStatus;
    const q = search.toLowerCase();
    return byStatus.filter((u) =>
      [
        u.name,
        u.description,
        u.property_name,
        u.tenant_name,
        u.occupancy_status,
      ].some((v) => v != null && String(v).toLowerCase().includes(q))
    );
  }, [units, statusFilter, search]);

  const totalPages = Math.ceil(filtered.length / PER_PAGE);
  const paginated = filtered.slice((page - 1) * PER_PAGE, page * PER_PAGE);

  if (loading) return <p>Loading units...</p>;
  if (error) return <p className="error-text">{error}</p>;

  return (
    <section className="properties-page">
      <SEO title="Units · AlphaOne" />
      <PageHeader
        crumbs={[{ label: "Units" }]}
        title="Units"
        subtitle={activeProperty ? activeProperty.name : undefined}
        actions={
          <div className="flex gap-sm">
            <ExportMenu columns={EXPORT_COLUMNS} rows={filtered} filename="units" title="Units" />
            <Link to="/owner/units/add" className="btn btn-primary btn-sm">
              + Add Unit
            </Link>
          </div>
        }
      />

      {units.length === 0 ? (
        <div className="empty-state">
          <p>No units yet.</p>
          <p className="text-muted">Add units to start tracking occupancy and leases.</p>
          <Link to="/owner/units/add" className="btn btn-primary">Add First Unit</Link>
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
              <option value="blocked">Blocked</option>
              <option value="under_repair">Under repair</option>
              <option value="frozen">Frozen</option>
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
              {/* Desktop Table */}
              <div className="properties-table-wrapper hidden-mobile">
                <table className="properties-table">
                  <thead>
                    <tr>
                      <th>Unit</th>
                      <th>Property</th>
                      <th>Rent (KES)</th>
                      <th>Status</th>
                      <th>Tenant</th>
                      <th></th>
                    </tr>
                  </thead>
                  <tbody>
                    {paginated.map((u) => (
                      <tr key={u.id}>
                        <td className="prop-name">{u.name}</td>
                        <td>{u.property_name}</td>
                        <td>{Number(u.rent_amount).toLocaleString()}</td>
                        <td>
                          <span className={`status-pill ${u.occupancy_status === "occupied" ? "status-ok" : "status-owed"}`}>
                            {u.occupancy_status}
                          </span>
                          <UnitFlags u={u} />
                        </td>
                        <td>{u.tenant_name || "—"}</td>
                        <td>
                          <Link
                            to={`/owner/units/${u.id}`}
                            state={{ unit: u }}
                            className="btn btn-secondary btn-sm"
                          >
                            View
                          </Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {/* Mobile Cards */}
              <div className="hidden-desktop properties-cards">
                {paginated.map((u) => (
                  <div key={u.id} className="property-card card">
                    <div className="property-card-header">
                      <strong>{u.name}</strong>
                      <span className={`status-pill ${u.occupancy_status === "occupied" ? "status-ok" : "status-owed"}`}>
                        {u.occupancy_status}
                      </span>
                    </div>
                    <div className="text-sm">{u.property_name}</div>
                    {(UNIT_STATUS_LABEL[u.status] || u.is_frozen) && (
                      <div className="text-sm"><UnitFlags u={u} /></div>
                    )}
                    <div className="text-sm">KES {Number(u.rent_amount).toLocaleString()}</div>
                    {u.tenant_name && <div className="text-sm text-muted">Tenant: {u.tenant_name}</div>}
                    <Link
                      to={`/owner/units/${u.id}`}
                      state={{ unit: u }}
                      className="btn btn-secondary btn-sm mt-sm"
                    >
                      View
                    </Link>
                  </div>
                ))}
              </div>

              {totalPages > 1 && (
                <Pagination
                  currentPage={page}
                  totalPages={totalPages}
                  onPageChange={setPage}
                />
              )}
            </>
          )}
        </>
      )}
    </section>
  );
}

