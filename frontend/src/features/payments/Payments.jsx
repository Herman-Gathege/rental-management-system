// frontend/src/features/payments/Payments.jsx
//
// Dec 2026: Finance can record payments too (same as landlords). The
// "Record Payment" button now points at the right page for each role.
// Dec 2026 (Item A): page title + breadcrumb via <PageHeader>.
// Dec 2026 (Item D/E): method, type and From / To date filters, applied on the
// server so they work with pagination.
// Dec 2026 (Batch B, Item 1): Export (Excel / PDF) of the current filtered rows.
import { useEffect, useState } from "react";
import { getPayments } from "../../api/payments";
import { useProperty } from "../../context/PropertyContext";
import { useAuth } from "../../context/AuthContext";
import { Link } from "react-router-dom";
import Pagination from "../../components/Pagination";
import useServerPagination from "../../hooks/useServerPagination";
import EditPaymentModal from "./EditPaymentModal";
import SEO from "../../components/SEO";
import PageHeader from "../../components/PageHeader";
import ExportMenu from "../../components/ExportMenu";
import DateInput from "../../components/DateInput";
import { FiEdit2 } from "react-icons/fi";
import SearchBar from "../../components/ui/SearchBar";

const PER_PAGE = 25;

const EXPORT_COLUMNS = [
  { label: "Tenant", value: (p) => p.tenant_name },
  { label: "Amount (KES)", value: (p) => Number(p.amount || 0) },
  { label: "Method", value: (p) => (p.payment_method || "").toUpperCase() },
  { label: "Type", value: (p) => p.payment_type || "rent" },
  { label: "Reference", value: (p) => p.reference || "" },
  { label: "Date", value: (p) => String(p.payment_date || "").slice(0, 10) },
];

export default function Payments() {
  const { activeProperty } = useProperty();
  const { user } = useAuth();
  const [payments, setPayments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [methodFilter, setMethodFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");
  const [editingPayment, setEditingPayment] = useState(null);
  const [success, setSuccess] = useState("");

  const pg = useServerPagination(PER_PAGE);
  const { page, setPage, total, setTotal, totalPages, limit, offset, reset } = pg;

  // Landlord and Finance record payments (the backend accepts both). Each
  // role goes to the record page under its own section.
  const canRecord = user?.role === "LANDLORD" || user?.role === "FINANCE";
  const recordPath =
    user?.role === "FINANCE" ? "/finance/payments/record" : "/owner/payments/record";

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
  }, [search, methodFilter, typeFilter, fromDate, toDate]);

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
          search || null,
          {
            payment_method: methodFilter || null,
            payment_type: typeFilter || null,
            from_date: fromDate || null,
            to_date: toDate || null,
          }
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
  }, [activeProperty, page, search, methodFilter, typeFilter, fromDate, toDate]);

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
      <PageHeader
        crumbs={[{ label: "Payment History" }]}
        title="Payment History"
        actions={
          <div className="flex gap-sm">
            {/* Paginated list: the export fetches every row matching the
                current filters, not just the page on screen. */}
            <ExportMenu
              columns={EXPORT_COLUMNS}
              getRows={() =>
                getPayments(null, null, activeProperty?.id || null, null, null, search || null, {
                  payment_method: methodFilter || null,
                  payment_type: typeFilter || null,
                  from_date: fromDate || null,
                  to_date: toDate || null,
                })
              }
              disabled={total === 0}
              filename="payments"
              title="Payment History"
            />
            {canRecord && (
              <Link to={recordPath} className="btn btn-primary btn-sm">
                + Record Payment
              </Link>
            )}
          </div>
        }
      />

      {error && <div className="error-text">{error}</div>}
      {success && <div className="success-banner">{success}</div>}

      <div className="filter-search-row">
        <select
          className="input filter-dropdown"
          value={methodFilter}
          onChange={(e) => setMethodFilter(e.target.value)}
          aria-label="Filter payments by method"
        >
          <option value="">All methods</option>
          <option value="mpesa">M-Pesa</option>
          <option value="cash">Cash</option>
          <option value="bank">Bank</option>
        </select>
        <select
          className="input filter-dropdown"
          value={typeFilter}
          onChange={(e) => setTypeFilter(e.target.value)}
          aria-label="Filter payments by type"
        >
          <option value="">All types</option>
          <option value="rent">Rent</option>
          <option value="deposit">Deposit</option>
        </select>
        <DateInput
          ariaLabel="From date"
          label="From"
          value={fromDate}
          max={toDate || undefined}
          onChange={(e) => setFromDate(e.target.value)}
        />
        <DateInput
          ariaLabel="To date"
          label="To"
          value={toDate}
          min={fromDate || undefined}
          onChange={(e) => setToDate(e.target.value)}
        />
        <SearchBar
          placeholder="Search tenant, method, reference…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
      </div>

      {loading ? (
        <p>Loading payments...</p>
      ) : total === 0 ? (
        <div className="empty-state">
          <p>
            {search || methodFilter || typeFilter || fromDate || toDate
              ? "No payments match your filters."
              : "No payments recorded yet."}
          </p>
          {canRecord && (
            <Link to={recordPath} className="btn btn-primary">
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
            {filteredPayments.map((p) => (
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
