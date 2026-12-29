// frontend/src/features/properties/Properties.jsx
// Dec 2026 (Item A): page title + breadcrumb via <PageHeader>.
// Dec 2026 (Batch B, Item 1): Export (Excel / PDF) of the current filtered rows.

import { useEffect, useMemo, useState } from "react";
import { getProperties } from "../../api/properties";
import { Link } from "react-router-dom";
import SearchBar from "../../components/ui/SearchBar";
import SEO from "../../components/SEO";
import PageHeader from "../../components/PageHeader";
import ExportMenu from "../../components/ExportMenu";
import Pagination from "../../components/Pagination";

const EXPORT_COLUMNS = [
  { label: "Name", value: (p) => p.name },
  { label: "Address", value: (p) => p.address },
  { label: "City", value: (p) => p.city },
  { label: "Country", value: (p) => p.country },
  { label: "Created", value: (p) => String(p.created_at || "").slice(0, 10) },
];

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
      <PageHeader
        crumbs={[{ label: "Properties" }]}
        title="Properties"
        actions={
          <div className="flex gap-sm">
            <ExportMenu columns={EXPORT_COLUMNS} rows={filtered} filename="properties" title="Properties" />
            <Link to="/owner/properties/new" className="btn btn-primary btn-sm">
              + Add Property
            </Link>
          </div>
        }
      />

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
            <SearchBar
              placeholder="Search name, address, city, country…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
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
