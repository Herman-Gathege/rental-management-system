//frontend\src\features\payments\Payments.jsx
import { useEffect, useState } from "react";
import { getPayments } from "../../api/payments";
import { useProperty } from "../../context/PropertyContext";
import { useAuth } from "../../context/AuthContext";
import { Link } from "react-router-dom";
import Pagination from "../../components/Pagination";
import useServerPagination from "../../hooks/useServerPagination";
import EditPaymentModal from "./EditPaymentModal";
import SEO from "../../components/SEO";
import { FiX, FiEdit2 } from "react-icons/fi";

const PER_PAGE = 25;

export default function Payments() {
  const { activeProperty } = useProperty();
  const { user } = useAuth();
  const [payments, setPayments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [editingPayment, setEditingPayment] = useState(null);
  const [success, setSuccess] = useState("");

  const pg = useServerPagination(PER_PAGE);
  const { page, setPage, total, setTotal, totalPages, limit, offset, reset } = pg;

  // Only the landlord records payments. Finance has a read-only view of this
  // page (and no /finance/payments/record route exists), so the button is
  // hidden for them. The record link is owner-scoped, so gating on LANDLORD
  // also keeps it from showing anywhere it wouldn't work.
  const canRecord = user?.role === "LANDLORD";

  // Edit permission: Finance and Landlord only (matches backend role gate)
  const canEdit = user?.role === "FINANCE" || user?.role === "LANDLORD";

  // Reset to page 1 whenever the property filter changes.
  useEffect(() => {
    reset();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeProperty]);

  useEffect(() => {
    reset();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [search]);

  useEffect(() => {
    const fetch = async () => {
      try {
        setLoading(true);
        const res = await getPayments(
          null,
          null,
          activeProperty?.id || null,
          limit,
          offset,
          search || null
        );
        // Paginated envelope { items, total, ... }.
        setPayments(res.items || []);
        setTotal(res.total || 0);
      } catch (err) {
        setError(err.response?.data?.detail || "Failed to load payments");
      } finally {
        setLoading(false);
      }
    };
    fetch();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeProperty, page, search]);

  const filteredPayments = payments.filter((p) => {
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return [p.tenant_name, p.payment_method, p.reference, p.amount, p.payment_date]
      .some((v) => String(v || "").toLowerCase().includes(q));
  });
  const showingFrom = total === 0 ? 0 : offset + 1;
  const showingTo = Math.min(offset + limit, total);

  const handleEdit = (payment) => {
    setEditingPayment(payment);
  };

  const handleEditSuccess = () => {
    setSuccess("Payment updated successfully");
    setEditingPayment(null);
    setTimeout(() => setSuccess(""), 4000);
  };

  const handleEditClose = () => {
    setEditingPayment(null);
  };

  return (
    <section className="properties-page">
      <SEO title="Payment History · AlphaOne" />
      <div className="properties-header">
        <h2>Payment History</h2>
        {canRecord && (
          <Link to="/owner/payments/record" className="btn btn-primary btn-sm">
            + Record Payment
          </Link>
        )}
      </div>

      {error && <div className="error-text">{error}</div>}
      {success && <div className="success-banner">{success}</div>}

      <div className="search-field-with-clear" style={{ marginBottom: 8 }}>
        <input
          className="input"
          type="search"
          placeholder="Search tenant, method, reference…"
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

      {loading ? (
        <p>Loading payments...</p>
      ) : total === 0 ? (
        <div className="empty-state">
          <p>No payments recorded yet.</p>
          {canRecord && (
            <Link to="/owner/payments/record" className="btn btn-primary">
              Record First Payment
            </Link>
          )}
        </div>
      ) : (
        <>
          <div className="text-sm text-muted mb-sm">
            Showing {showingFrom}–{showingTo} of {total}
          </div>

          <div className="properties-table-wrapper hidden-mobile">
            <table className="properties-table">
              <thead>
                <tr>
                  <th>Tenant</th>
                  <th>Amount (KES)</th>
                  <th>Method</th>
                  <th>Reference</th>
                  <th>Date</th>
                  {canEdit && <th>Actions</th>}
                </tr>
              </thead>
              <tbody>
                {filteredPayments.map((p) => (
                  <tr key={p.id}>
                    <td className="prop-name">{p.tenant_name}</td>
                    <td>{Number(p.amount).toLocaleString()}</td>
                    <td>{p.payment_method.toUpperCase()}</td>
                    <td>{p.reference || "—"}</td>
                    <td>{new Date(p.payment_date).toLocaleDateString()}</td>
                    {canEdit && (
                      <td>
                        <button
                          type="button"
                          className="btn-ghost"
                          onClick={() => handleEdit(p)}
                          aria-label="Edit payment"
                          title="Edit payment"
                        >
                          <FiEdit2 size={16} />
                        </button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="hidden-desktop properties-cards">
            {payments.map((p) => (
              <div key={p.id} className="property-card card">
                <strong>{p.tenant_name}</strong>
                <div className="text-sm">KES {Number(p.amount).toLocaleString()}</div>
                <div className="text-sm">{p.payment_method.toUpperCase()} {p.reference ? `— ${p.reference}` : ""}</div>
                <div className="text-sm text-muted">{new Date(p.payment_date).toLocaleDateString()}</div>
                {canEdit && (
                  <button
                    type="button"
                    className="btn-ghost mt-sm"
                    onClick={() => handleEdit(p)}
                    style={{ width: "auto", alignSelf: "flex-end" }}
                    aria-label="Edit payment"
                    title="Edit payment"
                  >
                    <FiEdit2 size={16} />
                  </button>
                )}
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

      {editingPayment && (
        <EditPaymentModal
          payment={editingPayment}
          onClose={handleEditClose}
          onSuccess={handleEditSuccess}
        />
      )}
    </section>
  );
}
