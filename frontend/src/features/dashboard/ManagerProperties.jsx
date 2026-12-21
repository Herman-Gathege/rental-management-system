//frontend/src/features/dashboard/ManagerProperties.jsx
//
// Property Manager — Properties (read-only).
// Lists the properties assigned to this manager via /dashboard/manager/properties
// (server-scoped: only assigned properties in their own organization).
//
// Dec 2026 UX pass: same look as the landlord Properties/Units pages — page
// header, search, paginated table on desktop, cards on mobile. Still read-only
// and still on the manager endpoint; nothing here calls a landlord endpoint.

import { useEffect, useMemo, useState } from "react";
import { getManagerProperties } from "../../api/dashboard";
import SearchBar from "../../components/ui/SearchBar";
import SEO from "../../components/SEO";
import Pagination from "../../components/Pagination";

const PER_PAGE = 25;

export default function ManagerProperties() {
  const [properties, setProperties] = useState([]);
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const data = await getManagerProperties();
        if (!active) return;
        setProperties(data || []);
      } catch (err) {
        if (!active) return;
        setError(err?.response?.data?.detail || "Could not load your properties.");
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
  }, [search]);

  const filtered = useMemo(() => {
    if (!search) return properties;
    const q = search.toLowerCase();
    return properties.filter((p) =>
      [p.name, p.city, p.address].some((v) => v != null && String(v).toLowerCase().includes(q))
    );
  }, [properties, search]);

  const totalPages = Math.ceil(filtered.length / PER_PAGE);
  const paginated = filtered.slice((page - 1) * PER_PAGE, page * PER_PAGE);

  if (loading) return <p>Loading your properties...</p>;
  if (error) return <p className="error-text">{error}</p>;

  return (
    <section className="properties-page">
      <SEO title="Properties · AlphaOne" />
      <div className="properties-header">
        <h2>Properties</h2>
      </div>

      {properties.length === 0 ? (
        <div className="empty-state">
          <p>No properties assigned to you yet.</p>
          <p className="text-muted">Once a landlord assigns you to a property, it will appear here.</p>
        </div>
      ) : (
        <>
          <div className="filter-search-row">
            <SearchBar
              placeholder="Search property, city, address…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>

          {filtered.length === 0 ? (
            <p className="text-muted">No properties match your search.</p>
          ) : (
            <>
              <div className="properties-table-wrapper hidden-mobile">
                <table className="properties-table">
                  <thead>
                    <tr>
                      <th>Property</th>
                      <th>City</th>
                      <th>Address</th>
                    </tr>
                  </thead>
                  <tbody>
                    {paginated.map((p) => (
                      <tr key={p.id}>
                        <td className="prop-name">{p.name}</td>
                        <td>{p.city || "—"}</td>
                        <td>{p.address || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="hidden-desktop properties-cards">
                {paginated.map((p) => (
                  <div key={p.id} className="property-card card">
                    <div className="property-card-header">
                      <strong>{p.name}</strong>
                    </div>
                    <div className="text-sm">{p.city || "—"}</div>
                    {p.address && <div className="text-sm text-muted">{p.address}</div>}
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
