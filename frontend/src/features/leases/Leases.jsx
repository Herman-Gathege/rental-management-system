// frontend/src/features/leases/Leases.jsx
// Dec 2026 (Item A): page title + breadcrumb via <PageHeader>.
// Dec 2026 (Batch B, Item 1): Export (Excel / PDF) of the current filtered rows.
import { useEffect, useMemo, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { getLeases } from "../../api/leases";
import { useProperty } from "../../context/PropertyContext";
import SearchBar from "../../components/ui/SearchBar";
import SEO from "../../components/SEO";
import PageHeader from "../../components/PageHeader";
import ExportMenu from "../../components/ExportMenu";
import Pagination from "../../components/Pagination";

const EXPORT_COLUMNS = [
  { label: "Tenant", value: (l) => l.tenant_name },
  { label: "Unit", value: (l) => l.unit_name },
  { label: "Property", value: (l) => l.property_name },
  { label: "Rent (KES)", value: (l) => Number(l.rent_amount || 0) },
  { label: "Start", value: (l) => String(l.start_date || "").slice(0, 10) },
  { label: "End", value: (l) => String(l.end_date || "").slice(0, 10) },
  { label: "Status", value: (l) => l.status },
];

export default function Leases() {
  const { activeProperty } = useProperty();
  const location = useLocation();

  // Detect if the user came in via /owner/leases/expired
  const isExpiredView = location.pathname.endsWith("/expired");

  const [leases, setLeases] = useState([]);
  const [statusFilter, setStatusFilter] = useState(isExpiredView ? "ended" : "active");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const PER_PAGE = 25;
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  // Reset statusFilter when crossing between /leases and /leases/expired
  useEffect(() => {
    setStatusFilter(isExpiredView ? "ended" : "active");
  }, [isExpiredView]);

  const fetchLeases = async () => {
    try {
      setLoading(true);
      setError("");

      // Build the filters object for getLeases({...})
      const filters = {};
      if (statusFilter) filters.status = statusFilter;
      if (activeProperty?.id) filters.property_id = activeProperty.id;

      const data = await getLeases(filters);
      setLeases(data);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to load leases");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchLeases();
  }, [statusFilter, activeProperty]);

  useEffect(() => {
    setPage(1);
  }, [search, statusFilter]);

  // Status is applied server-side by the fetch; search narrows the
  // returned subset client-side.
  const filtered = useMemo(() => {
    if (!search) return leases;
    const q = search.toLowerCase();
    return leases.filter((l) =>
      [l.tenant_name, l.unit_name, l.property_name, l.status].some((v) =>
        v != null && String(v).toLowerCase().includes(q)
      )
    );
  }, [leases, search]);

  const totalPages = Math.ceil(filtered.length / PER_PAGE);
  const paginated = filtered.slice((page - 1) * PER_PAGE, page * PER_PAGE);

  // The filter options differ depending on the view
  const filterOptions = isExpiredView
    ? ["ended", "terminated"]
    : ["active", "ended", "terminated", ""];

  return (
    <section className="properties-page">
      <SEO title={isExpiredView ? "Expired Leases · AlphaOne" : "Leases · AlphaOne"} />
      <PageHeader
        crumbs={
          isExpiredView
            ? [{ label: "Leases", to: "/owner/leases" }, { label: "Expired Leases" }]
            : [{ label: "Leases" }]
        }
        title={isExpiredView ? "Expired Leases" : "Leases"}
        actions={
          <div className="flex gap-sm">
            <ExportMenu
              columns={EXPORT_COLUMNS}
              rows={filtered}
              filename={isExpiredView ? "expired-leases" : "leases"}
              title={isExpiredView ? "Expired Leases" : "Leases"}
            />
            {!isExpiredView && (
              <Link to="/owner/leases/create" className="btn btn-primary btn-sm">
                + Create Lease
              </Link>
            )}
          </div>
        }
      />

      {/* Status Filter */}
      <div className="filter-search-row">
        <select
          className="input filter-dropdown"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          aria-label="Filter leases by status"
        >
          {filterOptions.map((s) => (
            <option key={s || "all"} value={s}>
              {s ? s.charAt(0).toUpperCase() + s.slice(1) : "All"}
            </option>
          ))}
        </select>

        <SearchBar
          placeholder="Search tenant, unit, property, status…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
      </div>

      {loading ? (
        <p>Loading leases...</p>
      ) : error ? (
        <p className="error-text">{error}</p>
      ) : leases.length === 0 ? (
        <div className="empty-state">
          <p>No leases found.</p>
          {!isExpiredView && (
            <>
              <p className="text-muted">Create a lease to assign a tenant to a unit.</p>
              <Link to="/owner/leases/create" className="btn btn-primary">
                Create First Lease
              </Link>
            </>
          )}
        </div>
      ) : filtered.length === 0 ? (
        <p className="text-muted">No leases match your search.</p>
      ) : (
        <>
          {/* Desktop Table */}
          <div className="properties-table-wrapper hidden-mobile">
            <table className="properties-table">
              <thead>
                <tr>
                  <th>Tenant</th>
                  <th>Unit</th>
                  <th>Property</th>
                  <th>Rent (KES)</th>
                  <th>Start</th>
                  <th>Status</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {paginated.map((l) => (
                  <tr key={l.id}>
                    <td className="prop-name">{l.tenant_name}</td>
                    <td>{l.unit_name}</td>
                    <td>{l.property_name}</td>
                    <td>{Number(l.rent_amount).toLocaleString()}</td>
                    <td>{new Date(l.start_date).toLocaleDateString()}</td>
                    <td>
                      <span
                        className={`status-pill ${
                          l.status === "active"
                            ? "status-ok"
                            : l.status === "terminated"
                            ? "status-owed"
                            : "status-paid"
                        }`}
                      >
                        {l.status}
                      </span>
                    </td>
                    <td>
                      <Link to={`/owner/leases/${l.id}`} className="btn btn-secondary btn-sm">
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
            {paginated.map((l) => (
              <div key={l.id} className="property-card card">
                <div className="property-card-header">
                  <strong>{l.tenant_name}</strong>
                  <span
                    className={`status-pill ${
                      l.status === "active" ? "status-ok" : "status-owed"
                    }`}
                  >
                    {l.status}
                  </span>
                </div>
                <div className="text-sm">
                  {l.unit_name} — {l.property_name}
                </div>
                <div className="text-sm">
                  KES {Number(l.rent_amount).toLocaleString()}/mo
                </div>
                <Link
                  to={`/owner/leases/${l.id}`}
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
    </section>
  );
}
