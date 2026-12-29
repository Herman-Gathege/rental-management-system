// frontend/src/features/tickets/Tickets.jsx
// Dec 2026 (Item A): page title + breadcrumb via <PageHeader>.
// Dec 2026 (Item E): From / To date filter on the date opened.
// Dec 2026 (Batch B, Item 1): Export (Excel / PDF) of the current filtered rows.
//
// Ticket list (Sprint 6). Shared by owner/finance/manager/tenant — the backend
// scopes what each role sees. Mirrors the Expenses/Leases list pattern:
// filter bar, desktop table, mobile cards, role-aware "+ Create" button.

import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { getTickets } from "../../api/tickets";
import SearchBar from "../../components/ui/SearchBar";
import { useAuth } from "../../context/AuthContext";
import { useProperty } from "../../context/PropertyContext";
import Pagination from "../../components/Pagination";
import SEO from "../../components/SEO";
import PageHeader from "../../components/PageHeader";
import ExportMenu from "../../components/ExportMenu";
import DateInput from "../../components/DateInput";

const STATUSES = ["", "open", "assigned", "in_progress", "waiting", "resolved", "closed"];
const PRIORITIES = ["", "low", "medium", "high", "critical"];

const PER_PAGE = 25;

const statusClass = (s) => {
  switch (s) {
    case "closed":      return "status-paid";
    case "resolved":    return "status-ok";
    case "in_progress": return "status-ok";
    case "open":        return "status-owed";
    default:            return "status-owed";
  }
};

const priorityColor = (p) => {
  switch (p) {
    case "critical": return "#ef4444";
    case "high":     return "#f59e0b";
    case "medium":   return "#2563eb";
    default:         return "#6b7280";
  }
};

function dashboardBase(role) {
  switch (role) {
    case "property_manager": return "/manager";
    case "finance":          return "/finance";
    case "tenant":           return "/tenant";
    default:                 return "/owner";
  }
}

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

const fmtDate = (d) =>
  d ? new Date(d).toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" }) : "—";

const EXPORT_COLUMNS = [
  { label: "Title", value: (t) => t.title },
  { label: "Category", value: (t) => (t.category || "").replace(/_/g, " ") },
  { label: "Priority", value: (t) => t.priority || "" },
  { label: "Property", value: (t) => t.property_name || "" },
  { label: "Status", value: (t) => (t.status || "").replace(/_/g, " ") },
  { label: "Opened", value: (t) => String(t.opened_at || t.created_at || "").slice(0, 10) },
];

export default function Tickets() {
  const { user } = useAuth();
  const { activeProperty } = useProperty();
  const role = user?.role?.toLowerCase();
  const base = dashboardBase(role);
  const canCreate = role !== "finance"; // Finance responds but doesn't create

  const [tickets, setTickets] = useState([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [priorityFilter, setPriorityFilter] = useState("");
  const [search, setSearch] = useState("");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const fetchTickets = async () => {
    try {
      setLoading(true);
      setError("");
      const res = await getTickets();
      setTickets(Array.isArray(res) ? res : res.items || []);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to load tickets");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchTickets();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeProperty]);

  useEffect(() => {
    setPage(1);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [search, statusFilter, priorityFilter, fromDate, toDate]);

  const filteredByFilters = useMemo(() => {
    return tickets.filter((t) => {
      if (statusFilter && t.status !== statusFilter) return false;
      if (priorityFilter && t.priority !== priorityFilter) return false;
      if (!inDateRange(t.opened_at || t.created_at, fromDate, toDate)) return false;
      return true;
    });
  }, [tickets, statusFilter, priorityFilter, fromDate, toDate]);

  const filtered = useMemo(() => {
    if (!search) return filteredByFilters;
    const q = search.toLowerCase();
    return filteredByFilters.filter((t) =>
      [t.title, t.description, t.category, t.status, t.priority,
       t.source_phone, t.tenant_name, t.property_name]
        .some(v => v != null && String(v).toLowerCase().includes(q))
    );
  }, [filteredByFilters, search]);

  const totalPages = Math.ceil(filtered.length / PER_PAGE);
  const paginated = filtered.slice((page - 1) * PER_PAGE, page * PER_PAGE);

  const showingFrom = filtered.length === 0 ? 0 : (page - 1) * PER_PAGE + 1;
  const showingTo = Math.min(page * PER_PAGE, filtered.length);

  return (
    <section className="properties-page">
      <SEO title="Tickets · AlphaOne" />
      <PageHeader
        crumbs={[{ label: "Tickets" }]}
        title="Tickets"
        actions={
          <div className="flex gap-sm">
            <ExportMenu columns={EXPORT_COLUMNS} rows={filtered} filename="tickets" title="Tickets" />
            {canCreate && (
              <Link to={`${base}/tickets/create`} className="btn btn-primary btn-sm">
                + New Ticket
              </Link>
            )}
          </div>
        }
      />

      {/* Filters + Search */}
      <div className="filter-search-row">
        <select
          className="input filter-dropdown"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          aria-label="Filter tickets by status"
        >
          <option value="">All statuses</option>
          {STATUSES.filter((s) => s).map((s) => (
            <option key={s} value={s}>{s.replace("_", " ")}</option>
          ))}
        </select>

        <select
          className="input filter-dropdown"
          value={priorityFilter}
          onChange={(e) => setPriorityFilter(e.target.value)}
          aria-label="Filter tickets by priority"
        >
          <option value="">All priorities</option>
          {PRIORITIES.filter((p) => p).map((p) => (
            <option key={p} value={p}>{p}</option>
          ))}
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
          placeholder="Search title, description, category, tenant…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
      </div>

      {loading ? (
        <p>Loading tickets...</p>
      ) : error ? (
        <p className="error-text">{error}</p>
      ) : filtered.length === 0 ? (
        <div className="empty-state">
          <p>No tickets found.</p>
          {canCreate && (
            <>
              <p className="text-muted">Report an issue to get started.</p>
              <Link to={`${base}/tickets/create`} className="btn btn-primary">
                Report an Issue
              </Link>
            </>
          )}
        </div>
      ) : (
        <>
          <div className="text-sm text-muted mb-sm">
            Showing {showingFrom}–{showingTo} of {filtered.length}
          </div>

          {/* Desktop table */}
          <div className="properties-table-wrapper hidden-mobile">
            <table className="properties-table">
              <thead>
                <tr>
                  <th>Title</th>
                  <th>Category</th>
                  <th>Priority</th>
                  <th>Property</th>
                  <th>Status</th>
                  <th>Opened</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {paginated.map((t) => (
                  <tr key={t.id}>
                    <td className="prop-name">{t.title}</td>
                    <td>{t.category?.replace(/_/g, " ") || "—"}</td>
                    <td>
                      <span style={{ color: priorityColor(t.priority), fontWeight: 600 }}>
                        {t.priority || "—"}
                      </span>
                    </td>
                    <td>{t.property_name || "—"}</td>
                    <td>
                      <span className={`status-pill ${statusClass(t.status)}`}>
                        {t.status?.replace(/_/g, " ")}
                      </span>
                    </td>
                    <td>{fmtDate(t.opened_at || t.created_at)}</td>
                    <td>
                      <Link
                        to={`${base}/tickets/${t.id}`}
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
            {paginated.map((t) => (
              <div key={t.id} className="property-card card">
                <div className="property-card-header">
                  <strong>{t.title}</strong>
                  <span className={`status-pill ${statusClass(t.status)}`}>
                    {t.status?.replace(/_/g, " ")}
                  </span>
                </div>
                <div className="text-sm">
                  {t.category?.replace(/_/g, " ") || "—"}
                  {t.property_name ? ` · ${t.property_name}` : ""}
                </div>
                <div className="text-sm" style={{ color: priorityColor(t.priority) }}>
                  {t.priority} priority
                </div>
                <div className="text-sm text-muted">{fmtDate(t.opened_at || t.created_at)}</div>
                <Link
                  to={`${base}/tickets/${t.id}`}
                  className="btn btn-secondary btn-sm mt-sm"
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
