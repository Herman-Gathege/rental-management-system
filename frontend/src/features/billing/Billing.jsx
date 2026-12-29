// frontend/src/features/billing/Billing.jsx
// Dec 2026 (Item A): page title + breadcrumb via <PageHeader>.
// Dec 2026 (Item E): From / To filter on the due date, applied on the server
// so it works with pagination.
// Dec 2026 (Batch B, Item 1): Export (Excel / PDF) of the current filtered rows.
// Bundle 3 (Dec 2026): deposit rows show which deposit they are
// ("Water deposit", "Garbage deposit", ...) from the server's deposit_label.
import { useEffect, useState } from "react";
import { generateMonthlyCharges, getCharges } from "../../api/charges";
import { useProperty } from "../../context/PropertyContext";
import { useAuth } from "../../context/AuthContext";
import Pagination from "../../components/Pagination";
import useServerPagination from "../../hooks/useServerPagination";
import EditChargeModal from "./EditChargeModal";
import SEO from "../../components/SEO";
import PageHeader from "../../components/PageHeader";
import ExportMenu from "../../components/ExportMenu";
import DateInput from "../../components/DateInput";
import SearchBar from "../../components/ui/SearchBar";

const money = (n) => Number(n || 0).toLocaleString();

const PER_PAGE = 25;

// A charge is "late" for display purposes if it still owes a balance and its
// due date is strictly before today (a charge due *today* is not yet late).
const startOfToday = () => {
  const d = new Date();
  d.setHours(0, 0, 0, 0);
  return d;
};
const isLate = (c) => Number(c.balance) > 0 && new Date(c.due_date) < startOfToday();

// A tenant is "in credit" when they've overpaid against their total charges.
// That overpayment is lease-level (it isn't on any single charge), so the
// backend sends it as account_credit. When it exists, every (settled) charge
// row for that lease shows the credit instead of a 0 balance.
const hasCredit = (c) => Number(c.account_credit) > 0;

// Balance colour: green when in credit, red when past-due, plain otherwise.
const balanceClass = (c) =>
  hasCredit(c) ? "balance-credit" : isLate(c) ? "balance-late" : "";

// What to print in the Balance column: the credit (as a negative, e.g.
// "-27,500") when overpaid, otherwise the charge's own balance.
const balanceText = (c) =>
  hasCredit(c) ? `-${money(c.account_credit)}` : money(c.balance);

const pillClass = (status) =>
  status === "paid"
    ? "status-ok"
    : status === "overdue"
    ? "status-owed"
    : status === "partial"
    ? "status-partial"
    : "status-paid"; // pending

// Sprint 7 cleanup: charge-type badge. Rent vs deposit look identical in the
// table otherwise (same tenant name, same unit, sometimes even the same
// amount), so the type is called out explicitly with a coloured pill.
// Inline styles keep it self-contained — no dependency on CSS classes that
// might not exist yet.
const typeStyle = (t) => ({
  display: "inline-block",
  padding: "2px 8px",
  borderRadius: 4,
  fontSize: 12,
  fontWeight: 600,
  color: "#fff",
  textTransform: "capitalize",
  background: t === "deposit" ? "#8b5cf6" : "#2563eb", // purple / blue
});
const typeLabel = (c) => c.charge_type || "rent";
// Text shown in the badge: the specific deposit label when there is one.
const typeText = (c) =>
  c.charge_type === "deposit" && c.deposit_label ? c.deposit_label : typeLabel(c);

const EXPORT_COLUMNS = [
  { label: "Tenant", value: (c) => c.tenant_name },
  { label: "Unit", value: (c) => c.unit_name },
  { label: "Property", value: (c) => c.property_name },
  { label: "Amount (KES)", value: (c) => Number(c.amount || 0) },
  { label: "Paid (KES)", value: (c) => Number(c.amount_paid || 0) },
  { label: "Balance (KES)", value: (c) => (hasCredit(c) ? -Number(c.account_credit) : Number(c.balance || 0)) },
  { label: "Due Date", value: (c) => String(c.due_date || "").slice(0, 10) },
  { label: "Status", value: (c) => c.status },
  { label: "Type", value: (c) => typeText(c) },
];

export default function Billing() {
  const { activeProperty } = useProperty();
  const { user } = useAuth();
  const [charges, setCharges] = useState([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [chargeType, setChargeType] = useState("");
  const [search, setSearch] = useState("");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [generating, setGenerating] = useState(false);
  const [editingCharge, setEditingCharge] = useState(null);

  const pg = useServerPagination(PER_PAGE);
  const { page, setPage, total, setTotal, totalPages, limit, offset, reset } = pg;

  // Edit permission: Finance and Landlord only (matches backend role gate)
  const canEdit = user?.role === "FINANCE" || user?.role === "LANDLORD";

  const fetchCharges = async () => {
    try {
      setLoading(true);
      const res = await getCharges(
        statusFilter || null,
        null,
        activeProperty?.id || null,
        limit,
        offset,
        search || null,
        { from_date: fromDate || null, to_date: toDate || null, charge_type: chargeType || null }
      );
      setCharges(res.items || []);
      setTotal(res.total || 0);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to load charges");
    } finally {
      setLoading(false);
    }
  };

  // Reset to page 1 when the filter or property changes.
  useEffect(() => {
    reset();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [statusFilter, chargeType, activeProperty, fromDate, toDate]);

  useEffect(() => {
    reset();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [search]);

  useEffect(() => {
    fetchCharges();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [statusFilter, chargeType, activeProperty, page, search, fromDate, toDate]);

  const handleGenerate = async () => {
    setGenerating(true);
    setError("");
    try {
      const result = await generateMonthlyCharges();
      setSuccess(result.message);
      reset();
      await fetchCharges();
      setTimeout(() => setSuccess(""), 4000);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to generate charges");
    } finally {
      setGenerating(false);
    }
  };

  const filteredCharges = charges.filter((c) => {
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return [c.tenant_name, c.property_name, c.unit_name, c.status, c.charge_type, c.deposit_label]
      .some((v) => String(v || "").toLowerCase().includes(q));
  });
  const showingFrom = total === 0 ? 0 : offset + 1;
  const showingTo = Math.min(offset + limit, total);

  const handleEdit = (charge) => {
    setEditingCharge(charge);
  };

  const handleEditSuccess = () => {
    setSuccess("Charge updated successfully");
    setEditingCharge(null);
    setTimeout(() => setSuccess(""), 4000);
  };

  const handleEditClose = () => {
    setEditingCharge(null);
  };

  return (
    <section className="properties-page">
      <SEO title="Billing & Charges · AlphaOne" />
      <PageHeader
        crumbs={[{ label: "Billing & Charges" }]}
        title="Billing & Charges"
        actions={
          <div className="flex gap-sm">
            {/* Paginated list: the export fetches every row matching the
                current filters, not just the page on screen. */}
            <ExportMenu
              columns={EXPORT_COLUMNS}
              getRows={() =>
                getCharges(statusFilter || null, null, activeProperty?.id || null, null, null, search || null, {
                  from_date: fromDate || null,
                  to_date: toDate || null,
                  charge_type: chargeType || null,
                })
              }
              disabled={total === 0}
              filename="charges"
              title="Billing & Charges"
            />
            <button
              className="btn btn-primary btn-sm"
              onClick={handleGenerate}
              disabled={generating}
            >
              {generating ? "Generating..." : "Generate Monthly Charges"}
            </button>
          </div>
        }
      />

      {success && <div className="success-banner">{success}</div>}
      {error && <div className="error-text">{error}</div>}

      <div className="filter-search-row">
        <select
          className="input filter-dropdown"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          aria-label="Filter charges by status"
        >
          <option value="">All</option>
          <option value="pending">Pending</option>
          <option value="partial">Partial</option>
          <option value="paid">Paid</option>
          <option value="overdue">Overdue</option>
        </select>

        <select
          className="input filter-dropdown"
          value={chargeType}
          onChange={(e) => setChargeType(e.target.value)}
          aria-label="Filter charges by type"
        >
          <option value="">All types</option>
          <option value="rent">Rent</option>
          <option value="water">Water</option>
          <option value="garbage">Garbage</option>
          <option value="electricity">Electricity</option>
          <option value="service_charge">Service Charge</option>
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
          placeholder="Search tenant, property, unit, status…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
      </div>

      {loading ? (
        <p>Loading charges...</p>
      ) : total === 0 ? (
        <div className="empty-state">
          {statusFilter || search || fromDate || toDate ? (
            <p>No charges match your filters.</p>
          ) : (
            <>
              <p>No charges yet.</p>
              <p className="text-muted">Click "Generate Monthly Charges" to bill all active leases.</p>
            </>
          )}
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
                  <th>Unit</th>
                  <th>Property</th>
                  <th>Amount (KES)</th>
                  <th>Paid (KES)</th>
                  <th>Balance (KES)</th>
                  <th>Due Date</th>
                  <th>Status</th>
                  <th>Type</th>
                  {canEdit && <th>Actions</th>}
                </tr>
              </thead>
              <tbody>
                {filteredCharges.map((c) => (
                  <tr key={c.id}>
                    <td className="prop-name">{c.tenant_name}</td>
                    <td>{c.unit_name}</td>
                    <td>{c.property_name}</td>
                    <td>{money(c.amount)}</td>
                    <td>{money(c.amount_paid)}</td>
                    <td className={balanceClass(c)}>{balanceText(c)}</td>
                    <td>{new Date(c.due_date).toLocaleDateString()}</td>
                    <td>
                      <span className={`status-pill ${pillClass(c.status)}`}>{c.status}</span>
                    </td>
                    <td>
                      <span style={typeStyle(typeLabel(c))}>{typeText(c)}</span>
                    </td>
                    {canEdit && (
                      <td>
                        <button
                          className="btn btn-secondary btn-sm"
                          onClick={() => handleEdit(c)}
                          style={{ padding: "4px 12px", height: "auto", minWidth: "auto" }}
                        >
                          Edit
                        </button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="hidden-desktop properties-cards">
            {charges.map((c) => (
              <div key={c.id} className="property-card card">
                <div className="property-card-header">
                  <strong>{c.tenant_name}</strong>
                  <span className={`status-pill ${pillClass(c.status)}`}>{c.status}</span>
                </div>
                <div className="text-sm">{c.unit_name} — {c.property_name}</div>
                <div className="text-sm">Amount: KES {money(c.amount)}</div>
                <div className="text-sm">Paid: KES {money(c.amount_paid)}</div>
                <div className={`text-sm ${balanceClass(c)}`}>
                  Balance: KES {balanceText(c)}
                </div>
                <div className="text-sm text-muted">Due: {new Date(c.due_date).toLocaleDateString()}</div>
                <div className="mt-sm">
                  <span style={typeStyle(typeLabel(c))}>{typeText(c)}</span>
                </div>
                {canEdit && (
                  <button
                    className="btn btn-secondary btn-sm mt-sm"
                    onClick={() => handleEdit(c)}
                    style={{ width: "auto", alignSelf: "flex-end" }}
                  >
                    Edit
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

      {editingCharge && (
        <EditChargeModal
          charge={editingCharge}
          onClose={handleEditClose}
          onSuccess={handleEditSuccess}
        />
      )}
    </section>
  );
}
