/*frontend\src\features\properties\properties.jsx*/

import { useEffect, useMemo, useState } from "react";
import { getProperties } from "../../api/properties";
import { Link } from "react-router-dom";
import { FiX } from "react-icons/fi";
import SEO from "../../components/SEO";
import Pagination from "../../components/Pagination";

export default function Properties() {
  const [properties, setProperties] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const PER_PAGE = 25;

  useEffect(() => {
    const fetch = async () => {
      try {
        const data = await getProperties();
        setProperties(data);
      } catch (err) {
        setError(err.response?.data?.detail || "Failed to load properties");
      } finally {
        setLoading(false);
      }
    };
    fetch();
  }, []);

  useEffect(() => {
    setPage(1);
  }, [search]);

  const filtered = useMemo(() => {
    if (!search) return properties;
    const q = search.toLowerCase();
    return properties.filter((p) =>
      [p.name, p.address, p.city, p.country].some((v) =>
        v != null && String(v).toLowerCase().includes(q)
      )
    );
  }, [properties, search]);

  const totalPages = Math.ceil(filtered.length / PER_PAGE);
  const paginated = filtered.slice((page - 1) * PER_PAGE, page * PER_PAGE);

  if (loading) return <p>Loading properties...</p>;
  if (error) return <p className="error-text">{error}</p>;

  return (
    <section className="properties-page">
      <SEO title="Properties · AlphaOne" />
      <div className="properties-header">
        <h2>Properties</h2>
        <Link to="/owner/properties/new" className="btn btn-primary btn-sm">
          + Add Property
        </Link>
      </div>

      {properties.length === 0 ? (
        <div className="empty-state">
          <p>No properties yet.</p>
          <p className="text-muted">
            Add your first property to start managing units and tenants.
          </p>
          <Link to="/owner/properties/new" className="btn btn-primary">
            Create Your First Property
          </Link>
        </div>
      ) : (
        <>
          <div className="filter-search-row">
            <div className="search-field-with-clear" style={{ maxWidth: 360 }}>
              <input
                className="input"
                type="search"
                placeholder="Search name, address, city, country…"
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

          {filtered.length === 0 ? (
            <p className="text-muted">No properties match your search.</p>
          ) : (
            <>
              {/* Desktop Table */}
              <div className="properties-table-wrapper hidden-mobile">
                <table className="properties-table">
                  <thead>
                    <tr>
                      <th>Name</th>
                      <th>Address</th>
                      <th>City</th>
                      <th>Country</th>
                      <th>Created</th>
                      <th></th>
                    </tr>
                  </thead>
                  <tbody>
                    {paginated.map((prop) => (
                      <tr key={prop.id}>
                        <td className="prop-name">{prop.name}</td>
                        <td>{prop.address}</td>
                        <td>{prop.city}</td>
                        <td>{prop.country}</td>
                        <td>
                          {new Date(prop.created_at).toLocaleDateString()}
                        </td>
                        <td>
                          <Link
                            to={`/owner/properties/${prop.id}`}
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
                {paginated.map((prop) => (
                  <div key={prop.id} className="property-card card">
                    <div className="property-card-header">
                      <strong>{prop.name}</strong>
                    </div>
                    <div className="text-sm">{prop.address}</div>
                    <div className="text-sm text-muted">
                      {prop.city}, {prop.country}
                    </div>
                    <Link
                      to={`/owner/properties/${prop.id}`}
                      className="btn btn-secondary btn-sm mt-sm"
                    >
                      View Details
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
