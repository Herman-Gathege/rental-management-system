// frontend/src/features/tenants/Tenants.jsx
//
// Dec 2026 (Item B): status filter — All / Current / Previous. "Current" =
// the tenant has an active lease (has_active_lease from the API).
// Dec 2026 (Item A): page title + breadcrumb via <PageHeader>.
// Dec 2026 (Batch B, Item 1): Export (Excel / PDF) of the current filtered rows.
import { useEffect, useMemo, useState } from "react";
import { getTenants } from "../../api/tenants";
import { Link } from "react-router-dom";
import SearchBar from "../../components/ui/SearchBar";
import SEO from "../../components/SEO";
import PageHeader from "../../components/PageHeader";
import ExportMenu from "../../components/ExportMenu";
import Pagination from "../../components/Pagination";

const EXPORT_COLUMNS = [
  { label: "Name", value: (t) => t.full_name },
  { label: "Phone", value: (t) => t.phone },
  { label: "Email", value: (t) => t.email || "" },
  { label: "ID Number", value: (t) => t.id_number || "" },
  { label: "Status", value: (t) => (t.has_active_lease ? "Current" : "Previous") },
];

export default function Tenants() {
  const [tenants, setTenants] = useState([]);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [page, setPage] = useState(1);
  const PER_PAGE = 25;
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const fetchTenants = async () => {
    try {
      setLoading(true);
      const data = await getTenants(null);
      setTenants(data);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to load tenants");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchTenants();
  }, []);

  useEffect(() => {
    setPage(1);
  }, [search, statusFilter]);

  const filtered = useMemo(() => {
    const q = search.toLowerCase();
    return tenants.filter((t) => {
      if (statusFilter === "current" && !t.has_active_lease) return false;
      if (statusFilter === "previous" && t.has_active_lease) return false;
      if (!q) return true;
      return [t.full_name, t.phone, t.email, t.id_number, t.alternative_phone].some(
        (v) => v != null && String(v).toLowerCase().includes(q)
      );
    });
  }, [tenants, search, statusFilter]);

  const totalPages = Math.ceil(filtered.length / PER_PAGE);
  const paginated = filtered.slice((page - 1) * PER_PAGE, page * PER_PAGE);

  return (
    <section className="properties-page">
      <SEO title="Tenants · AlphaOne" />
      <PageHeader
        crumbs={[{ label: "Tenants" }]}
        title="Tenants"
        actions={
          <div className="flex gap-sm">
            <ExportMenu columns={EXPORT_COLUMNS} rows={filtered} filename="tenants" title="Tenants" />
            <Link to="/owner/tenants/add" className="btn btn-primary btn-sm">+ Add Tenant</Link>
          </div>
        }
      />

      {/* Status filter + search */}
      <div className="filter-search-row">
        <select
          className="input filter-dropdown"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          aria-label="Filter tenants by status"
        >
          <option value="">All tenants</option>
          <option value="current">Current</option>
          <option value="previous">Previous</option>
        </select>
        <SearchBar
          placeholder="Search name, phone, email, ID…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
      </div>

      {loading ? (
        <p>Loading tenants...</p>
      ) : error ? (
        <p className="error-text">{error}</p>
      ) : tenants.length === 0 ? (
        <div className="empty-state">
          <p>No tenants yet.</p>
          <p className="text-muted">Add tenants to assign them to units with leases.</p>
          <Link to="/owner/tenants/add" className="btn btn-primary">Add First Tenant</Link>
        </div>
      ) : filtered.length === 0 ? (
        <p className="text-muted">No tenants match your filters.</p>
      ) : (
        <>
          {/* Desktop Table */}
          <div className="properties-table-wrapper hidden-mobile">
            <table className="properties-table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Phone</th>
                  <th>Email</th>
                  <th>ID Number</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {paginated.map((t) => (
                  <tr key={t.id}>
                    <td className="prop-name">{t.full_name}</td>
                    <td>{t.phone}</td>
                    <td>{t.email || "—"}</td>
                    <td>{t.id_number || "—"}</td>
                    <td>
                      <Link to={`/owner/tenants/${t.id}`} className="btn btn-secondary btn-sm">View</Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Mobile Cards */}
          <div className="hidden-desktop properties-cards">
            {paginated.map((t) => (
              <div key={t.id} className="property-card card">
                <div className="property-card-header">
                  <strong>{t.full_name}</strong>
                </div>
                <div className="text-sm">{t.phone}</div>
                {t.email && <div className="text-sm text-muted">{t.email}</div>}
                <Link to={`/owner/tenants/${t.id}`} className="btn btn-secondary btn-sm mt-sm">View</Link>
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

