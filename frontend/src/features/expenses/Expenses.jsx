// frontend/src/features/expenses/Expenses.jsx
// Dec 2026 (Item A): page title + breadcrumb via <PageHeader>.
// Dec 2026 (Item E): From / To date filter on expense_date.
// Dec 2026 (Batch B, Item 1): Export (Excel / PDF) of the current filtered rows.
//
// Expense list (Sprint 5). Shared by owner/finance/manager — the backend scopes
// what each role sees (Landlord/Finance org-wide, PM their assigned properties).
// Mirrors the Leases list: status filter + active-property filter, desktop table
// + mobile cards. Links/create are role-aware via the user's dashboard prefix.

import { useEffect, useState, useMemo } from "react";
import { Link } from "react-router-dom";
import { getExpenses } from "../../api/expenses";
import { useAuth } from "../../context/AuthContext";
import { useProperty } from "../../context/PropertyContext";
import Pagination from "../../components/Pagination";
import SEO from "../../components/SEO";
import PageHeader from "../../components/PageHeader";
import ExportMenu from "../../components/ExportMenu";
import DateInput from "../../components/DateInput";
import SearchBar from "../../components/ui/SearchBar";

const STATUS_FILTERS = ["", "draft", "submitted", "approved", "paid"];

const money = (n) => "KES " + Number(n || 0).toLocaleString();

const fmtDate = (d) => (d ? new Date(d).toLocaleDateString() : "—");

// Item E: inclusive date-range check on a YYYY-MM-DD (or ISO datetime)
// value. Compares the date part as text, so there's no timezone shift.
const inDateRange = (value, from, to) => {
  if (!from && !to) return true;
  const d = String(value || "").slice(0, 10);
  if (!d) return false;
  if (from && d < from) return false;
  if (to && d > to) return false;
  return true;
};

// Map an expense status to one of the existing status-pill modifier classes.
const statusClass = (status) => {
  switch (status) {
    case "paid":
      return "status-paid";
    case "approved":
      return "status-ok";
    case "draft":
    case "submitted":
    default:
      return "status-owed";
  }
};

function dashboardBase(role) {
  switch (role) {
    case "property_manager":
      return "/manager";
    case "finance":
      return "/finance";
    default:
      return "/owner";
  }
}

const EXPORT_COLUMNS = [
  { label: "Date", value: (e) => String(e.expense_date || "").slice(0, 10) },
  { label: "Title", value: (e) => e.title },
  { label: "Property", value: (e) => e.property_name || "" },
  { label: "Category", value: (e) => e.category_name || "" },
  { label: "Vendor", value: (e) => e.vendor_name || "" },
  { label: "Amount (KES)", value: (e) => Number(e.amount || 0) },
  { label: "Status", value: (e) => e.status },
];

export default function Expenses() {
  const { user } = useAuth();
  const { activeProperty } = useProperty();

  const role = user?.role?.toLowerCase();
  const base = dashboardBase(role);

  const [expenses, setExpenses] = useState([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [search, setSearch] = useState("");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");
  const [page, setPage] = useState(1);
  const PER_PAGE = 25;
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const fetchExpenses = async () => {
    try {
      setLoading(true);
      setError("");
      const filters = {};
      if (statusFilter) filters.status = statusFilter;
      if (activeProperty?.id) filters.property_id = activeProperty.id;
      const data = await getExpenses(filters);
      setExpenses(data);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to load expenses");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchExpenses();
  }, [statusFilter, activeProperty]);

  // Reset to page 1 when filters or search change.
  useEffect(() => {
    setPage(1);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [statusFilter, search, fromDate, toDate]);

  // Client-side search filter over the fetched items.
  const filteredExpenses = useMemo(() => {
    const q = search.toLowerCase();
    return expenses.filter((e) => {
      if (!inDateRange(e.expense_date, fromDate, toDate)) return false;
      if (!q) return true;
      return [e.title, e.description, e.category_name, e.vendor_name,
       e.reference, e.status, String(e.amount)].some((v) =>
        v != null && String(v).toLowerCase().includes(q));
    });
  }, [expenses, search, fromDate, toDate]);

  const totalPages = Math.max(1, Math.ceil(filteredExpenses.length / PER_PAGE));
  const paginated = filteredExpenses.slice(
    (page - 1) * PER_PAGE,
    page * PER_PAGE
  );

  return (
    <section className="properties-page">
      <SEO title="Expenses · AlphaOne" />
      <PageHeader
        crumbs={[{ label: "Expenses" }]}
        title="Expenses"
        actions={
          <div className="flex gap-sm">
            <ExportMenu columns={EXPORT_COLUMNS} rows={filteredExpenses} filename="expenses" title="Expenses" />
            <Link to={`${base}/expenses/create`} className="btn btn-primary btn-sm">
              + Add Expense
            </Link>
          </div>
        }
      />

      {/* Status filter + search */}
      <div className="filter-search-row mb-md">
        <select
          className="input filter-dropdown"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          aria-label="Filter expenses by status"
        >
          <option value="">All</option>
          <option value="draft">Draft</option>
          <option value="submitted">Submitted</option>
          <option value="approved">Approved</option>
          <option value="paid">Paid</option>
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
          placeholder="Search title, category, vendor…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
      </div>

      {loading ? (
        <p>Loading expenses...</p>
      ) : error ? (
        <p className="error-text">{error}</p>
      ) : expenses.length === 0 && !fromDate && !toDate ? (
        <div className="empty-state">
          <p>No expenses found.</p>
          <p className="text-muted">
            Record an expense to start tracking money going out.
          </p>
          <Link to={`${base}/expenses/create`} className="btn btn-primary">
            Add First Expense
          </Link>
        </div>
      ) : filteredExpenses.length === 0 ? (
        <p className="text-muted">No expenses match your filters.</p>
      ) : (
        <>
          {/* Desktop table */}
          <div className="properties-table-wrapper hidden-mobile">
            <table className="properties-table">
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Title</th>
                  <th>Property</th>
                  <th>Category</th>
                  <th>Vendor</th>
                  <th>Amount (KES)</th>
                  <th>Status</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {paginated.map((e) => (
                  <tr key={e.id}>
                    <td>{fmtDate(e.expense_date)}</td>
                    <td className="prop-name">{e.title}</td>
                    <td>{e.property_name}</td>
                    <td>{e.category_name || "—"}</td>
                    <td>{e.vendor_name || "—"}</td>
                    <td>{Number(e.amount).toLocaleString()}</td>
                    <td>
                      <span className={`status-pill ${statusClass(e.status)}`}>
                        {e.status}
                      </span>
                    </td>
                    <td>
                      <Link
                        to={`${base}/expenses/${e.id}`}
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

          {/* Mobile cards */}
          <div className="hidden-desktop properties-cards">
            {paginated.map((e) => (
              <div key={e.id} className="property-card card">
                <div className="property-card-header">
                  <strong>{e.title}</strong>
                  <span className={`status-pill ${statusClass(e.status)}`}>
                    {e.status}
                  </span>
                </div>
                <div className="text-sm">{e.property_name}</div>
                <div className="text-sm text-muted">
                  {e.category_name || "—"}
                  {e.vendor_name ? ` · ${e.vendor_name}` : ""}
                </div>
                <div className="text-sm">{money(e.amount)}</div>
                <div className="text-sm text-muted">{fmtDate(e.expense_date)}</div>
                <Link
                  to={`${base}/expenses/${e.id}`}
                  className="btn btn-secondary btn-sm mt-sm"
                  style={{ alignSelf: "flex-end" }}
                >
                  View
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
    </section>
  );
}
