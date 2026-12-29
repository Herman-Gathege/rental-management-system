// frontend/src/features/dashboard/DashboardContent.jsx
//
// Landlord (owner) dashboard body.
//
// Sprint D3 redesign: replaces the 11 stat cards + Ticket Overview +
// TicketsSummaryCard / NotificationsCard with:
//   - 4-KPI row (Outstanding, Occupancy, Rent Collected This Month,
//     Vacant Units) — Outstanding is the amber primary card
//   - Side-by-side Outstanding Rent + Recent Payments panels
//   - Property Performance combo chart (CSS bars = Expected,
//     inline SVG polyline = Collected) fed by
//     monthly_rent_history + collected_this_month from the owner summary
//
// Scopes to the property chosen in the navbar switcher (All = org-wide).
// Refetches when the selection changes.
//
// Dec 2026 fixes:
//   - Outstanding Rent asks the server for outstanding rent only
//     (status=outstanding, up to 200 rows) instead of downloading every
//     charge in the organization and filtering in the browser.
//   - One row per tenant: their charges are added up into a single total,
//     biggest debt first, with how many unpaid charges and since when.
//   - Item 12: the panel and the Outstanding KPI cover every charge type
//     (rent, water, garbage, electricity, service charge) except deposits.

import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import { displayName } from "../../utils/displayName";
import { useProperty } from "../../context/PropertyContext";
import { getCharges } from "../../api/charges";
import { getOwnerSummary, getFinanceRecentPayments } from "../../api/dashboard";
import PropertyPerformanceChart from "./PropertyPerformanceChart";
import { FiArrowRight, FiHome, FiTrendingUp, FiAlertCircle, FiKey, FiCheckCircle } from "react-icons/fi";
import SEO from "../../components/SEO";

// Cap on dashboard-preview rows for Recent Payments. Full history is still
// reachable via the "View all" link — this keeps the card compact.
const RECENT_PAYMENTS_LIMIT = 6;

// Outstanding Rent panel: rows shown, and how many outstanding charges to
// fetch to build them (the backend allows up to 200 per request). The full
// list is on the Outstanding Rent page.
const ARREARS_ROWS = 6;
const ARREARS_FETCH = 200;

// Group outstanding charges into one row per tenant. The charge list
// comes newest first, so the first charge seen gives the tenant's current
// unit (after a transfer, that's the new unit).
function groupArrearsByTenant(charges) {
  const groups = new Map();
  for (const c of charges) {
    const balance = Number(c.balance || 0);
    if (balance <= 0) continue;
    const key = `${c.tenant_name || ""}|${c.property_name || ""}`;
    let g = groups.get(key);
    if (!g) {
      g = {
        key,
        tenant_name: c.tenant_name,
        property_name: c.property_name,
        unit_name: c.unit_name,
        total: 0,
        count: 0,
        oldest_due: c.due_date,
        overdue: false,
      };
      groups.set(key, g);
    }
    g.total += balance;
    g.count += 1;
    if (c.due_date && (!g.oldest_due || c.due_date < g.oldest_due)) g.oldest_due = c.due_date;
    if (c.status === "overdue" || (c.due_date && new Date(c.due_date) < new Date(new Date().toDateString()))) {
      g.overdue = true;
    }
  }
  return [...groups.values()].sort((a, b) => b.total - a.total);
}

const money = (n) =>
  "KES " + Number(n || 0).toLocaleString("en-US", { maximumFractionDigits: 0 });

const fmtDate = (d) =>
  d
    ? new Date(d).toLocaleDateString("en-GB", {
        day: "2-digit",
        month: "short",
        year: "numeric",
      })
    : "—";


// Where to send "View all" from the Recent Payments preview. The full-history
// route is different per role even though this component is currently only
// used from the landlord dashboard.
function paymentsHistoryPath(role) {
  switch ((role || "").toLowerCase()) {
    case "property_manager": return "/manager/payments/history";
    case "finance":          return "/finance/payments";
    case "tenant":           return "/tenant/payments";
    default:                 return "/owner/payments/history";
  }
}

export default function DashboardContent({ roleLabel }) {
  const { user } = useAuth();
  const { activeProperty } = useProperty();
  const activePropertyId = activeProperty?.id || null;

  const [summary, setSummary] = useState(null);
  const [payments, setPayments] = useState([]);
  const [outstandingCharges, setOutstandingCharges] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        setLoading(true);
        const [s, p, c] = await Promise.all([
          getOwnerSummary(activePropertyId),
          getFinanceRecentPayments(activePropertyId),
          getCharges("outstanding", null, activePropertyId, ARREARS_FETCH, 0),
        ]);
        if (!active) return;
        setSummary(s);
        setPayments(p);
        setOutstandingCharges(Array.isArray(c) ? c : c?.items || []);
        setError("");
      } catch (err) {
        if (!active) return;
        setError(err?.response?.data?.detail || "Could not load your dashboard.");
      } finally {
        if (active) setLoading(false);
      }
    };
    load();
    return () => {
      active = false;
    };
  }, [activePropertyId]);

  if (!user) return null;

  // Greet by name; fall back to the email only when no name is set.
  const greeting = displayName(user);

  const occRate = summary
    ? (summary.units > 0
        ? Math.round((summary.occupied_units / summary.units) * 100)
        : 0)
    : 0;
  const currentMonthEntry = summary
    ? summary.monthly_rent_history?.[summary.monthly_rent_history.length - 1]
    : null;
  const expectedThisMonth = currentMonthEntry?.expected || 0;
  const collectedPct =
    expectedThisMonth > 0
      ? Math.round((summary.collected_this_month / expectedThisMonth) * 100)
      : null;

  const paymentsPreview = payments.slice(0, RECENT_PAYMENTS_LIMIT);
  const paymentsPath = paymentsHistoryPath(user?.role);

  // One row per tenant, biggest debt first.
  const arrearsByTenant = groupArrearsByTenant(outstandingCharges);
  const arrearsPreview = arrearsByTenant.slice(0, ARREARS_ROWS);
  const arrearsSub = (g) =>
    `${g.count} unpaid charge${g.count === 1 ? "" : "s"}` +
    (g.oldest_due ? ` · since ${fmtDate(g.oldest_due)}` : "");

  return (
    <div className="p-6">
      <SEO title="Dashboard · AlphaOne" />
      <header className="dash-header">
        <div className="dash-branding">
          <h1 className="dash-title">Dashboard</h1>
          <p className="dash-greeting">Welcome, <span className="dash-greeting-name">{greeting}</span></p>
        </div>
        <div className="dash-selector">
          <span className="dash-selector-label">Viewing:</span>{" "}
          <span className="dash-selector-value">
            {activeProperty ? activeProperty.name : "All Properties"}
          </span>
        </div>
      </header>

      {loading && <div className="dash-panel">Loading your dashboard…</div>}

      {!loading && error && (
        <div className="info-banner-warning">
          <p>{error}</p>
        </div>
      )}

      {!loading && !error && summary && (
        <>
          {/* ─── KPI ROW ─── */}
          <div className="kpi-grid mb-md">
            {/* Outstanding Rent — primary KPI, action-first */}
            <div className="kpi-card kpi-card-outstanding">
              <div className="kpi-icon"><FiAlertCircle size={18} aria-hidden="true" /></div>
              <div className="kpi-label">Outstanding</div>
              <div className="kpi-value">{money(summary.outstanding_balance)}</div>
              <div className="kpi-sub">
                {summary.unpaid_charges ?? summary.overdue_charges} unpaid
                {summary.overdue_charges > 0
                  ? ` · ${summary.overdue_charges} overdue`
                  : ""}
              </div>
            </div>

            {/* Occupancy — quiet, informational */}
            <div className="kpi-card kpi-card-quiet">
              <div className="kpi-icon"><FiHome size={18} aria-hidden="true" /></div>
              <div className="kpi-label">Occupancy Rate</div>
              <div className="kpi-value">{occRate}%</div>
              <div className="kpi-sub">
                {summary.occupied_units} of {summary.units} units
              </div>
            </div>

            {/* Paid — green, semantic (total cash received this month) */}
            <div className="kpi-card kpi-card-green">
              <div className="kpi-icon"><FiTrendingUp size={18} aria-hidden="true" /></div>
              <div className="kpi-label">Paid · This Month</div>
              <div className="kpi-value">{money(summary.total_receipts_this_month)}</div>
              <div className="kpi-sub">
                {summary.total_receipts_this_month > 0
                  ? `deposits ${money(summary.deposits_collected_this_month)} · rent ${money(summary.collected_this_month)}`
                  : "No receipts this month"}
              </div>
            </div>

            {/* Vacant Units — quiet, informational */}
            <div className="kpi-card kpi-card-quiet">
              <div className="kpi-icon"><FiKey size={18} aria-hidden="true" /></div>
              <div className="kpi-label">Vacant Units</div>
              <div className="kpi-value">{summary.vacant_units}</div>
              <div className="kpi-sub">of {summary.units} units</div>
            </div>
          </div>

          {/* ─── PANELS: Outstanding Rent (primary) + Recent Payments (secondary) ─── */}
          <div className="dashboard-bottom-grid mb-md">
            {/* LEFT: Outstanding Rent — primary actionable panel */}
            <div className="dash-panel dash-panel--primary">
              <div className="dash-panel-header">
                <h2 className="dash-panel-title">
                  <FiAlertCircle size={16} className="panel-title-icon panel-title-amber" aria-hidden="true" />
                  Outstanding Rent and Charges
                </h2>
                <Link to="/owner/billing" className="btn-link">
                  View all <FiArrowRight size={14} aria-hidden="true" />
                </Link>
              </div>
              {arrearsPreview.length === 0 ? (
                <div className="text-muted text-sm">Nothing outstanding.</div>
              ) : (
                <>
                  {/* Desktop table */}
                  <div className="hidden-mobile">
                    <div className="table-responsive">
                      <table className="properties-table" style={{ width: "100%" }}>
                        <thead>
                            <tr>
                              <th>Tenant</th>
                              <th>Property / Unit</th>
                              <th>Owes</th>
                              <th>Status</th>
                            </tr>
                        </thead>
                        <tbody>
                          {arrearsPreview.map((g) => (
                            <tr key={g.key}>
                              <td>
                                <div>{g.tenant_name || "—"}</div>
                                <div className="text-sm text-muted">{arrearsSub(g)}</div>
                              </td>
                              <td>
                                {g.property_name || "—"} / {g.unit_name || "—"}
                              </td>
                              <td className="text-bold">{money(g.total)}</td>
                              <td>
                                <span className={`status-pill ${g.overdue ? "status-owed" : "status-ok"}`}>
                                  {g.overdue ? "overdue" : "due"}
                                </span>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                  {/* Mobile cards */}
                  <div className="hidden-desktop">
                    {arrearsPreview.map((g) => (
                      <div className="outstanding-card" key={g.key}>
                        <div>
                          <div className="outstanding-card-name">{g.tenant_name || "—"}</div>
                          <div className="outstanding-card-unit">
                            {g.property_name || "—"} / {g.unit_name || "—"}
                          </div>
                          <div className="outstanding-card-unit">{arrearsSub(g)}</div>
                        </div>
                        <div style={{ textAlign: "right" }}>
                          <div className="outstanding-card-amount">{money(g.total)}</div>
                          <span className={`status-pill ${g.overdue ? "status-owed" : "status-ok"}`}>
                            {g.overdue ? "overdue" : "due"}
                          </span>
                        </div>
                      </div>
                    ))}
                  </div>
                </>
              )}
            </div>

            {/* RIGHT: Recent Payments — secondary */}
            <div className="dash-panel dash-panel--secondary">
              <div className="dash-panel-header">
                <h2 className="dash-panel-title">
                  <FiCheckCircle size={16} className="panel-title-icon panel-title-muted" aria-hidden="true" />
                  Recent Payments
                </h2>
                <Link to={paymentsPath} className="btn-link btn-link--quiet">
                  View all <FiArrowRight size={14} aria-hidden="true" />
                </Link>
              </div>
              {paymentsPreview.length === 0 ? (
                <div className="text-muted">No payments recorded yet.</div>
              ) : (
                paymentsPreview.map((p, i) => (
                  <div className="dash-row" key={i}>
                    <div>
                      <div className="text-bold">{p.tenant_name}</div>
                      <div className="text-muted">
                        {fmtDate(p.payment_date)}
                        {p.method ? ` · ${p.method}` : ""}
                        {p.payment_type === "deposit" ? " · deposit" : ""}
                      </div>
                    </div>
                    <span className="text-bold">{money(p.amount)}</span>
                  </div>
                ))
              )}
            </div>
          </div>

          {/* ─── Property Performance CHART (supporting mini-report) ─── */}
          <div className="dash-panel dash-panel--report mb-md">
            <div className="dash-panel-header">
              <h2 className="dash-panel-title">Property Performance</h2>
              <p className="dash-panel-sub">Expected vs collected over the selected window.</p>
            </div>
            <PropertyPerformanceChart history={summary.monthly_rent_history} />
          </div>
        </>
      )}
    </div>
  );
}
