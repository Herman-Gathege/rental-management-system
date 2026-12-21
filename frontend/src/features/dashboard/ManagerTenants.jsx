//frontend/src/features/dashboard/ManagerTenants.jsx
//
// Property Manager — Tenants (read-only).
// Active tenancies in the manager's assigned properties via
// /dashboard/manager/tenants (server-scoped to assigned properties). Filters to
// the navbar switcher's property (All = every assigned property).
//
// Dec 2026 UX pass: same look and controls as the landlord list pages —
// search, pagination, table on desktop, cards on mobile. Still read-only (no
// add/edit: managers have no tenant create/edit routes).

import { useEffect, useMemo, useState } from "react";
import { getManagerTenants } from "../../api/dashboard";
import { useProperty } from "../../context/PropertyContext";
import SearchBar from "../../components/ui/SearchBar";
import SEO from "../../components/SEO";
import Pagination from "../../components/Pagination";

const PER_PAGE = 25;

export default function ManagerTenants() {
  const { activeProperty } = useProperty();
  const activePropertyId = activeProperty?.id || null;

  const [tenants, setTenants] = useState([]);
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const data = await getManagerTenants();
        if (!active) return;
        setTenants(data || []);
      } catch (err) {
        if (!active) return;
        setError(err?.response?.data?.detail || "Could not load your tenants.");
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
  }, [search, activePropertyId]);

  const inProperty = useMemo(
    () => tenants.filter((t) => !activePropertyId || t.property_id === activePropertyId),
    [tenants, activePropertyId]
  );

  const filtered = useMemo(() => {
    if (!search) return inProperty;
    const q = search.toLowerCase();
    return inProperty.filter((t) =>
      [t.full_name, t.phone, t.email, t.property_name, t.unit_name].some(
        (v) => v != null && String(v).toLowerCase().includes(q)
      )
    );
  }, [inProperty, search]);

  const totalPages = Math.ceil(filtered.length / PER_PAGE);
  const paginated = filtered.slice((page - 1) * PER_PAGE, page * PER_PAGE);
  // A tenant renting two units appears once per tenancy.
  const rowKey = (t) => `${t.id}-${t.property_id}-${t.unit_name}`;

  if (loading) return <p>Loading your tenants...</p>;
  if (error) return <p className="error-text">{error}</p>;

  return (
    <section className="properties-page">
      <SEO title="Tenants · AlphaOne" />
      <div className="properties-header">
        <h2>Tenants {activeProperty ? `— ${activeProperty.name}` : ""}</h2>
      </div>

      {inProperty.length === 0 ? (
        <div className="empty-state">
          <p>No active tenants in this view yet.</p>
        </div>
      ) : (
        <>
          <div className="filter-search-row">
            <SearchBar
              placeholder="Search name, phone, email, unit…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>

          {filtered.length === 0 ? (
            <p className="text-muted">No tenants match your search.</p>
          ) : (
            <>
              <div className="properties-table-wrapper hidden-mobile">
                <table className="properties-table">
                  <thead>
                    <tr>
                      <th>Name</th>
                      <th>Phone</th>
                      <th>Email</th>
                      <th>Property</th>
                      <th>Unit</th>
                    </tr>
                  </thead>
                  <tbody>
                    {paginated.map((t) => (
                      <tr key={rowKey(t)}>
                        <td className="prop-name">{t.full_name}</td>
                        <td>{t.phone || "—"}</td>
                        <td>{t.email || "—"}</td>
                        <td>{t.property_name}</td>
                        <td>{t.unit_name}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="hidden-desktop properties-cards">
                {paginated.map((t) => (
                  <div key={rowKey(t)} className="property-card card">
                    <div className="property-card-header">
                      <strong>{t.full_name}</strong>
                    </div>
                    <div className="text-sm">{t.property_name} · {t.unit_name}</div>
                    {t.phone && <div className="text-sm">{t.phone}</div>}
                    {t.email && <div className="text-sm text-muted">{t.email}</div>}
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
