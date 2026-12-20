// frontend/src/features/billing/OutstandingRent.jsx
//
// Dedicated unpaid/outstanding-rent view (Sprint 7.5 Group E).
//
// The landlord dashboard's "Outstanding Rent" widget links here instead of the
// general Billing page. It lists RENT charges that still owe a balance
// (deposits and unrelated charge types are excluded by the backend
// `status=outstanding` filter), with full-dataset search (Group A) and
// server-side pagination (Group A). Organization scoping is enforced by the
// backend — this page only renders what the API returns.
import { useEffect, useState } from "react";
import { getCharges } from "../../api/charges";
import { useProperty } from "../../context/PropertyContext";
import Pagination from "../../components/Pagination";
import useServerPagination from "../../hooks/useServerPagination";
import SearchBar from "../../components/ui/SearchBar";

const money = (n) => Number(n || 0).toLocaleString();

const PER_PAGE = 25;

const startOfToday = () => {
  const d = new Date();
  d.setHours(0, 0, 0, 0);
  return d;
};
const isLate = (c) => Number(c.balance) > 0 && c.due_date && new Date(c.due_date) < startOfToday();

const pillClass = (c) => (isLate(c) ? "status-owed" : "status-partial");

export default function OutstandingRent() {
  const { activeProperty } = useProperty();
  const [charges, setCharges] = useState([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const pg = useServerPagination(PER_PAGE);
  const { page, setPage, total, setTotal, totalPages, limit, offset, reset } = pg;

  useEffect(() => {
    reset();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [search, activeProperty]);

  useEffect(() => {
    const fetch = async () => {
      try {
        setLoading(true);
        const res = await getCharges(
          "outstanding",
          null,
          activeProperty?.id || null,
          limit,
          offset,
          search || null
        );
        setCharges(res.items || []);
        setTotal(res.total || 0);
        setError("");
      } catch (err) {
        setError(err.response?.data?.detail || "Failed to load outstanding rent");
      } finally {
        setLoading(false);
      }
    };
    fetch();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeProperty, page, search]);

  const showingFrom = total === 0 ? 0 : offset + 1;
  const showingTo = Math.min(offset + limit, total);

  return (
    <section className="properties-page">
      <div className="properties-header">
        <h2>Outstanding Rent</h2>
      </div>

      {error && <div className="error-text">{error}</div>}

      <SearchBar
        placeholder="Search tenant, property, unit, status…"
        value={search}
        onChange={(e) => setSearch(e.target.value)}
        style={{ marginBottom: 12 }}
      />

      {loading ? (
        <p>Loading outstanding rent...</p>
      ) : total === 0 ? (
        <div className="empty-state">
          <p>No outstanding rent.</p>
          <p className="text-muted">Every rent charge is settled for this view.</p>
        </div>
      ) : (
        <>
          <div className="text-sm text-muted mb-sm mt-sm">
            Showing {showingFrom}–{showingTo} of {total}
          </div>

          <div className="properties-table-wrapper hidden-mobile">
            <table className="properties-table">
              <thead>
                <tr>
                  <th>Tenant</th>
                  <th>Property / Unit</th>
                  <th>Amount (KES)</th>
                  <th>Paid (KES)</th>
                  <th>Balance (KES)</th>
                  <th>Due Date</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {charges.map((c) => (
                  <tr key={c.id}>
                    <td className="prop-name">{c.tenant_name || "—"}</td>
                    <td>
                      {c.property_name || "—"} / {c.unit_name || "—"}
                    </td>
                    <td>{money(c.amount)}</td>
                    <td>{money(c.amount_paid)}</td>
                    <td className={isLate(c) ? "balance-late" : ""}>{money(c.balance)}</td>
                    <td>{c.due_date ? new Date(c.due_date).toLocaleDateString() : "—"}</td>
                    <td>
                      <span className={`status-pill ${pillClass(c)}`}>
                        {isLate(c) ? "overdue" : "partial"}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="hidden-desktop properties-cards">
            {charges.map((c) => (
              <div key={c.id} className="property-card card">
                <div className="property-card-header">
                  <strong>{c.tenant_name || "—"}</strong>
                  <span className={`status-pill ${pillClass(c)}`}>
                    {isLate(c) ? "overdue" : "partial"}
                  </span>
                </div>
                <div className="text-sm">
                  {c.property_name || "—"} / {c.unit_name || "—"}
                </div>
                <div className="text-sm">Amount: KES {money(c.amount)}</div>
                <div className="text-sm">Paid: KES {money(c.amount_paid)}</div>
                <div className={`text-sm ${isLate(c) ? "balance-late" : ""}`}>
                  Balance: KES {money(c.balance)}
                </div>
                <div className="text-sm text-muted">
                  Due: {c.due_date ? new Date(c.due_date).toLocaleDateString() : "—"}
                </div>
              </div>
            ))}
          </div>

          <Pagination
            currentPage={page}
            totalPages={totalPages}
            onPageChange={setPage}
          />
        </>
      )}
    </section>
  );
}