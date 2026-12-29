// frontend/src/features/history/History.jsx
// Dec 2026 (Item A): page title + breadcrumb via <PageHeader>.
// Dec 2026 (Item E): From / To date filter, applied on the server so it
// works with pagination.
// Dec 2026 (Batch B, Item 1): Export (Excel / PDF) of the current filtered rows.
import { useEffect, useState } from "react";
import { getAuditLogs } from "../../api/audit";
import Pagination from "../../components/Pagination";
import useServerPagination from "../../hooks/useServerPagination";
import SEO from "../../components/SEO";
import PageHeader from "../../components/PageHeader";
import ExportMenu from "../../components/ExportMenu";
import DateInput from "../../components/DateInput";

const ENTITY_TYPES = [
  "",
  "property",
  "unit",
  "tenant",
  "lease",
  "charge",
  "payment",
  "property_manager",
];

const PER_PAGE = 50;

// Backend stores created_at as naive UTC (datetime.utcnow()), so the string
// arrives without a timezone (e.g. "2026-06-24T19:58:54"). JS would treat that
// as LOCAL time and display it shifted by the UTC offset. Append "Z" when no
// timezone is present so it's parsed as UTC, then format to the browser's
// local time — matching the navbar clock.
const parseUTC = (s) => {
  if (!s) return null;
  const hasTz = /[zZ]$/.test(s) || /[+-]\d{2}:?\d{2}$/.test(s);
  const iso = hasTz ? s : `${s}Z`;
  const d = new Date(iso);
  return isNaN(d.getTime()) ? null : d;
};

const fmtDateTime = (s) => {
  const d = parseUTC(s);
  return d ? d.toLocaleString() : "—";
};

const EXPORT_COLUMNS = [
  { label: "Date", value: (l) => fmtDateTime(l.created_at) },
  { label: "Action", value: (l) => l.action },
  { label: "Entity", value: (l) => l.entity_type },
  { label: "Description", value: (l) => l.description || "" },
  { label: "By", value: (l) => l.user_email || "" },
];

// Paginated list: fetch every entry matching the filters, 200 at a time
// (the server's page-size limit).
async function fetchAllLogs(entityType, filters) {
  const all = [];
  for (let offset = 0; ; offset += 200) {
    const res = await getAuditLogs(entityType, null, 200, offset, filters);
    all.push(...(res.items || []));
    if (all.length >= (res.total || 0) || (res.items || []).length === 0) break;
  }
  return all;
}

export default function History() {
  const [logs, setLogs] = useState([]);
  const [filter, setFilter] = useState("");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");
  const [loading, setLoading] = useState(true);

  const pg = useServerPagination(PER_PAGE);
  const { page, setPage, total, setTotal, totalPages, limit, offset, reset } = pg;

  const fetchLogs = async () => {
    try {
      setLoading(true);
      const res = await getAuditLogs(filter || null, null, limit, offset, {
        from_date: fromDate || null,
        to_date: toDate || null,
      });
      setLogs(res.items || []);
      setTotal(res.total || 0);
    } catch (err) {
      console.error("Failed to fetch audit logs:", err);
    } finally {
      setLoading(false);
    }
  };

  // Reset to page 1 when the entity filter or dates change.
  useEffect(() => {
    reset();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filter, fromDate, toDate]);

  useEffect(() => {
    fetchLogs();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filter, page, fromDate, toDate]);

  const showingFrom = total === 0 ? 0 : offset + 1;
  const showingTo = Math.min(offset + limit, total);

  return (
    <section className="properties-page">
      <SEO title="Activity History · AlphaOne" />
      <PageHeader
        crumbs={[{ label: "Settings", to: "/owner/settings" }, { label: "Activity History" }]}
        title="Activity History"
        actions={
          <ExportMenu
            columns={EXPORT_COLUMNS}
            getRows={() =>
              fetchAllLogs(filter || null, { from_date: fromDate || null, to_date: toDate || null })
            }
            disabled={total === 0}
            filename="activity-history"
            title="Activity History"
          />
        }
      />

      {/* Filter buttons */}
      <div className="flex gap-sm flex-wrap mb-md">
        {ENTITY_TYPES.map((t) => (
          <button
            key={t}
            className={`btn btn-sm ${filter === t ? "btn-primary" : "btn-secondary"}`}
            onClick={() => setFilter(t)}
          >
            {t || "All"}
          </button>
        ))}
      </div>

      {/* Date range */}
      <div className="filter-search-row mb-md">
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
      </div>

      {/* Log entries */}
      {loading ? (
        <p>Loading history...</p>
      ) : logs.length === 0 ? (
        <div className="empty-state">
          <p>{fromDate || toDate ? "No activity in this date range." : "No activity recorded yet."}</p>
        </div>
      ) : (
        <>
          <div className="text-sm text-muted mb-sm">
            Showing {showingFrom}–{showingTo} of {total}
          </div>

          <div className="flex flex-col gap-sm">
            {logs.map((log) => (
              <div
                key={log.id}
                className={`card audit-entry action-${log.action}`}
              >
                {/* Header row — stacks on mobile, spreads on desktop */}
                <div className="audit-entry-header">
                  <div className="flex items-center gap-sm flex-wrap">
                    <span className={`audit-action-badge action-${log.action}`}>
                      {log.action}
                    </span>
                    <span className="text-sm text-bold">{log.entity_type}</span>
                  </div>
                  <span className="text-sm text-muted audit-entry-time">
                    {fmtDateTime(log.created_at)}
                  </span>
                </div>

                {/* Description */}
                <div className="text-sm audit-entry-description">{log.description}</div>

                {/* User */}
                {log.user_email && (
                  <div className="text-sm text-muted">By: {log.user_email}</div>
                )}

                {/* Old / New values — wrap long JSON instead of overflowing */}
                {log.old_values && (
                  <div className="audit-entry-values">
                    <strong>Old:</strong> {JSON.stringify(log.old_values)}
                  </div>
                )}
                {log.new_values && (
                  <div className="audit-entry-values">
                    <strong>New:</strong> {JSON.stringify(log.new_values)}
                  </div>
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
    </section>
  );
}
