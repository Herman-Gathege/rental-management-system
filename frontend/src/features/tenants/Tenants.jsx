//frontend\src\features\tenants\Tenants.jsx
import { useEffect, useMemo, useState } from "react";
import { getTenants } from "../../api/tenants";
import { Link } from "react-router-dom";
import { FiX } from "react-icons/fi";
import SEO from "../../components/SEO";
import Pagination from "../../components/Pagination";

export default function Tenants() {
  const [tenants, setTenants] = useState([]);
  const [search, setSearch] = useState("");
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
  }, [search]);

  const filtered = useMemo(() => {
    if (!search) return tenants;
    const q = search.toLowerCase();
    return tenants.filter((t) =>
      [t.full_name, t.phone, t.email, t.id_number, t.alternative_phone].some(
        (v) => v != null && String(v).toLowerCase().includes(q)
      )
    );
  }, [tenants, search]);

  const totalPages = Math.ceil(filtered.length / PER_PAGE);
  const paginated = filtered.slice((page - 1) * PER_PAGE, page * PER_PAGE);

  return (
    <section className="properties-page">
      <SEO title="Tenants · AlphaOne" />
      <div className="properties-header">
        <h2>Tenants</h2>
        <Link to="/owner/tenants/add" className="btn btn-primary btn-sm">+ Add Tenant</Link>
      </div>

      {/* Search */}
      <div className="filter-search-row">
        <div className="search-field-with-clear" style={{ maxWidth: 360 }}>
          <input
            className="input"
            type="search"
            placeholder="Search name, phone, email, ID…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          {search && (
            <button
              type="button"
              className="search-clear-btn"
              onClick={() => setSearch("")}
              aria-label="Clear search"
            >
              <FiX size={16} />
            </button>
          )}
        </div>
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
        <p className="text-muted">No tenants match your search.</p>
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

