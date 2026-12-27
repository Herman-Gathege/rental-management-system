//frontend/src/features/dashboard/FinanceDashboard.jsx
//
// Finance dashboard.
//
// Dec 2026 UX pass: same flow as the landlord dashboard (DashboardContent.jsx)
// so every role reads the page the same way:
//   1. Header — title, greeting, which property is being viewed
//   2. KPI row — Outstanding (primary), Collected · This Month,
//      Rent Billed · This Month, Deposits Collected
//   3. Two panels — Outstanding Rent (primary) + Recent Payments (secondary)
//   4. Property Performance chart (same component as the landlord dashboard)
//   5. Notifications
// The "this month" figures and the chart come from monthly_rent_history in
// /dashboard/finance/summary, the same calculation the landlord dashboard
// uses, so both dashboards show identical numbers for the same property.
// Reuses the landlord dashboard classes in styles/dashboard.css.
//
// Unchanged from before: money is scoped to the finance user's assigned
// properties by the backend, narrowable to one property via the navbar
// switcher (All = every assigned property). Deposits are shown separately so
// they never inflate rent figures (Sprint 6.2).

import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { FiArrowRight, FiAlertCircle, FiTrendingUp, FiTarget, FiShield, FiCheckCircle } from "react-icons/fi";
import { useAuth } from "../../context/AuthContext";
import { displayName } from "../../utils/displayName";
import { useProperty } from "../../context/PropertyContext";
import { getFinanceSummary, getFinanceRecentPayments } from "../../api/dashboard";
import { getCharges } from "../../api/charges";
import NotificationsCard from "../../components/ui/NotificationsCard";
import PropertyPerformanceChart from "./PropertyPerformanceChart";
import SEO from "../../components/SEO";

const PREVIEW_LIMIT = 6;

const money = (n) =>
  "KES " + Number(n || 0).toLocaleString("en-US", { maximumFractionDigits: 0 });

const fmtDate = (d) =>
  d
    ? new Date(d).toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" })
    : "—";

const statusClass = (s) => {
  switch ((s || "").toLowerCase()) {
    case "paid": return "status-paid";
    case "overdue":
    case "partial": return "status-owed";
    default: return "status-ok";
  }
};

export default function FinanceDashboard() {
  const { user } = useAuth();
  const { activeProperty } = useProperty();
  const activePropertyId = activeProperty?.id || null;

  const [summary, setSummary] = useState(null);
  const [payments, setPayments] = useState([]);
  const [arrears, setArrears] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;

    const load = async () => {
      try {
        setLoading(true);
        const [s, p] = await Promise.all([
          getFinanceSummary(activePropertyId),
          getFinanceRecentPayments(activePropertyId),
        ]);
        if (!active) return;
        setSummary(s);
        setPayments(p);
        setError("");
      } catch (err) {
        if (!active) return;
        setError(err?.response?.data?.detail || "Could not load the finance dashboard.");
      } finally {
        if (active) setLoading(false);
      }

      // Outstanding rent preview — separate so a failure here leaves the rest
      // intact. Server-side filter + limit: only the rows we show are fetched.
      try {
        const res = await getCharges("outstanding", null, activePropertyId, PREVIEW_LIMIT, 0);
        if (!active) return;
        setArrears(Array.isArray(res) ? res : res?.items || []);
      } catch {
        if (!active) return;
        setArrears([]);
      }
    };

    load();
    return () => {
      active = false;
    };
  }, [activePropertyId]);

  if (!user) return null;

  const greeting = displayName(user);

  // This month, exactly as on the landlord dashboard: billed = rent charges
  // for this month, collected = rent payments received this month.
  const history = summary?.monthly_rent_history || [];
  const thisMonth = history[history.length - 1];
  const billedThisMonth = Number(thisMonth?.expected || 0);
  const collectedThisMonth = Number(summary?.collected_this_month || 0);
  const collectedPct =
    billedThisMonth > 0 ? Math.round((collectedThisMonth / billedThisMonth) * 100) : null;
  const depositsExpected = Number(summary?.deposits_expected || 0);
  const depositsCollected = Number(summary?.deposits_collected || 0);
  const paymentsPreview = payments.slice(0, PREVIEW_LIMIT);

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

      {loading && <div className="dash-panel">Loading the finance dashboard…</div>}

      {!loading && error && (
        <div className="info-banner-warning">
          <p>{error}</p>
        </div>
      )}

      {!loading && !error && summary && (
        <>
          {/* ─── KPI ROW ─── */}
          <div className="kpi-grid mb-md">
            {/* Outstanding — primary KPI, action-first */}
            <div className="kpi-card kpi-card-outstanding">
              <div className="kpi-icon"><FiAlertCircle size={18} aria-hidden="true" /></div>
              <div className="kpi-label">Outstanding</div>
              <div className="kpi-value">{money(summary.outstanding_balance)}</div>
              <div className="kpi-sub">
                {summary.unpaid_charges ?? summary.overdue_charges} unpaid
                {summary.overdue_charges > 0
                  ? ` · ${summary.overdue_charges} overdue rent`
                  : ""}
              </div>
            </div>

            <div className="kpi-card kpi-card-green">
              <div className="kpi-icon"><FiTrendingUp size={18} aria-hidden="true" /></div>
              <div className="kpi-label">Collected · This Month</div>
              <div className="kpi-value">{money(collectedThisMonth)}</div>
              <div className="kpi-sub">
                {collectedPct !== null
                  ? `${collectedPct}% of ${money(billedThisMonth)} due`
                  : "No rent billed this month"}
              </div>
            </div>

            <div className="kpi-card kpi-card-quiet">
              <div className="kpi-icon"><FiTarget size={18} aria-hidden="true" /></div>
              <div className="kpi-label">Rent Billed · This Month</div>
              <div className="kpi-value">{money(billedThisMonth)}</div>
              <div className="kpi-sub">monthly rent on active leases: {money(summary.expected_rent)}</div>
            </div>

            <div className="kpi-card kpi-card-quiet">
              <div className="kpi-icon"><FiShield size={18} aria-hidden="true" /></div>
              <div className="kpi-label">Deposits Collected</div>
              <div className="kpi-value">{money(depositsCollected)}</div>
              <div className="kpi-sub">of {money(depositsExpected)} expected · kept separate from rent</div>
            </div>
          </div>

          {/* ─── PANELS: Outstanding Rent (primary) + Recent Payments (secondary) ─── */}
          <div className="dashboard-bottom-grid mb-md">
            <div className="dash-panel dash-panel--primary">
              <div className="dash-panel-header">
                <h2 className="dash-panel-title">
                  <FiAlertCircle size={16} className="panel-title-icon panel-title-amber" aria-hidden="true" />
                  Outstanding Rent
                </h2>
              </div>
              {arrears.length === 0 ? (
                <div className="text-muted text-sm">No outstanding rent.</div>
              ) : (
                <>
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
                          {arrears.map((c) => (
                            <tr key={c.id}>
                              <td>{c.tenant_name || "—"}</td>
                              <td>{c.property_name || "—"} / {c.unit_name || "—"}</td>
                              <td>{money(c.balance)}</td>
                              <td>
                                <span className={`status-pill ${statusClass(c.status)}`}>{c.status}</span>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                  <div className="hidden-desktop">
                    {arrears.map((c) => (
                      <div className="outstanding-card" key={c.id}>
                        <div>
                          <div className="outstanding-card-name">{c.tenant_name || "—"}</div>
                          <div className="outstanding-card-unit">
                            {c.property_name || "—"} / {c.unit_name || "—"}
                          </div>
                        </div>
                        <div style={{ textAlign: "right" }}>
                          <div className="outstanding-card-amount">{money(c.balance)}</div>
                          <span className={`status-pill ${statusClass(c.status)}`}>{c.status}</span>
                        </div>
                      </div>
                    ))}
                  </div>
                </>
              )}
            </div>

            <div className="dash-panel dash-panel--secondary">
              <div className="dash-panel-header">
                <h2 className="dash-panel-title">
                  <FiCheckCircle size={16} className="panel-title-icon panel-title-muted" aria-hidden="true" />
                  Recent Payments
                </h2>
                <Link to="/finance/payments" className="btn-link btn-link--quiet">
                  View all <FiArrowRight size={14} aria-hidden="true" />
                </Link>
              </div>
              {paymentsPreview.length === 0 ? (
                <div className="text-muted">No payments recorded yet.</div>
              ) : (
                paymentsPreview.map((p, i) => (
                  <div className="dash-row" key={p.id || i}>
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

          {/* ─── Property Performance CHART (same as landlord dashboard) ─── */}
          <div className="dash-panel dash-panel--report mb-md">
            <div className="dash-panel-header">
              <h2 className="dash-panel-title">Property Performance</h2>
              <p className="dash-panel-sub">Rent billed vs collected, month by month.</p>
            </div>
            <PropertyPerformanceChart history={history} />
          </div>

          <NotificationsCard />
        </>
      )}
    </div>
  );
}
