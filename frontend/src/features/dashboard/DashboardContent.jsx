// frontend/src/features/dashboard/DashboardContent.jsx
//
// Landlord (owner) dashboard body.
//
// Sprint D3 redesign: replaces the 11 stat cards + Ticket Overview +
// TicketsSummaryCard / NotificationsCard with:
//   - 4-KPI row (Occupancy, Rent Collected This Month, Outstanding,
//     Vacant Units) — Occupancy accent-tinted primary card
//   - Side-by-side Outstanding Rent + Recent Payments panels
//   - Property Performance combo chart (CSS bars = Expected,
//     inline SVG polyline = Collected) fed by
//     monthly_rent_history + collected_this_month from the owner summary
//
// Scopes to the property chosen in the navbar switcher (All = org-wide).
// Refetches when the selection changes.

import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import { useProperty } from "../../context/PropertyContext";
import { getCharges } from "../../api/charges";
import { getOwnerSummary, getFinanceRecentPayments } from "../../api/dashboard";
import PropertyPerformanceChart from "./PropertyPerformanceChart";
import { FiArrowRight, FiHome, FiTrendingUp, FiAlertCircle, FiKey, FiCheckCircle } from "react-icons/fi";
import SEO from "../../components/SEO";

// Cap on dashboard-preview rows for Recent Payments. Full history is still
// reachable via the "View all" link — this keeps the card compact.
const RECENT_PAYMENTS_LIMIT = 6;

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

// Map a charge/payment status to a status-pill modifier class.
const statusClass = (s) => {
  switch ((s || "").toLowerCase()) {
    case "paid": return "status-paid";
    case "overdue": return "status-owed";
    case "partial": return "status-owed";
    default: return "status-ok";
  }
};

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
          getCharges(null, null, activePropertyId),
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

  const greeting = user.email || user.full_name || "there";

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

  // Rent arrears = rent charges with a positive balance.
  const rentArrears = outstandingCharges.filter(
    (c) => (c.charge_type || "rent") === "rent" && (c.balance || 0) > 0
  );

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
                {summary.overdue_charges} overdue charge
                {summary.overdue_charges === 1 ? "" : "s"}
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

            {/* Rent Collected — green, semantic */}
            <div className="kpi-card kpi-card-green">
              <div className="kpi-icon"><FiTrendingUp size={18} aria-hidden="true" /></div>
              <div className="kpi-label">Rent Collected · This Month</div>
              <div className="kpi-value">{money(summary.collected_this_month)}</div>
              <div className="kpi-sub">
                {collectedPct !== null
                  ? `${collectedPct}% of ${money(expectedThisMonth)} due`
                  : "No rent billed this month"}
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
                  Outstanding Rent
                </h2>
                <Link to="/owner/outstanding-rent" className="btn-link">
                  View all <FiArrowRight size={14} aria-hidden="true" />
                </Link>
              </div>
              {rentArrears.length === 0 ? (
                <div className="text-muted text-sm">No outstanding rent.</div>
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
                              <th>Balance</th>
                              <th>Status</th>
                            </tr>
                        </thead>
                        <tbody>
                          {rentArrears.slice(0, 6).map((c) => (
                            <tr key={c.id}>
                              <td>{c.tenant_name || "—"}</td>
                              <td>
                                {c.property_name || "—"} / {c.unit_name || "—"}
                              </td>
                              <td>{money(c.balance)}</td>
                              <td>{c.status}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                  {/* Mobile cards */}
                  <div className="hidden-desktop">
                    {rentArrears.slice(0, 6).map((c) => (
                      <div className="outstanding-card" key={c.id}>
                        <div>
                          <div className="outstanding-card-name">{c.tenant_name || "—"}</div>
                          <div className="outstanding-card-unit">
                            {c.property_name || "—"} / {c.unit_name || "—"}
                          </div>
                        </div>
                        <div style={{ textAlign: "right" }}>
                          <div className="outstanding-card-amount">{money(c.balance)}</div>
                          <span className={`status-pill ${statusClass(c.status)}`}>
                            {c.status}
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
              <p className="dash-panel-sub">Expected vs collected rent over the selected window.</p>
            </div>
            <PropertyPerformanceChart history={summary.monthly_rent_history} />
          </div>
        </>
      )}
    </div>
  );
}
