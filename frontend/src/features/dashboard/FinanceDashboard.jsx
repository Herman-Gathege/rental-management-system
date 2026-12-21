//frontend/src/features/dashboard/FinanceDashboard.jsx
//
// Finance dashboard.
//
// Dec 2026 UX pass: same flow as the landlord dashboard (DashboardContent.jsx)
// so every role reads the page the same way:
//   1. Header — title, greeting, which property is being viewed
//   2. KPI row — Outstanding (primary), Collected, Expected Rent, Deposits Held
//   3. Two panels — Outstanding Rent (primary) + Recent Payments (secondary)
//   4. Notifications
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
import { useProperty } from "../../context/PropertyContext";
import { getFinanceSummary, getFinanceRecentPayments } from "../../api/dashboard";
import { getCharges } from "../../api/charges";
import NotificationsCard from "../../components/ui/NotificationsCard";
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

  const greeting = user.full_name || user.email || "there";

  const expected = Number(summary?.expected_rent || 0);
  const collected = Number(summary?.total_collected || 0);
  const collectedPct = expected > 0 ? Math.round((collected / expected) * 100) : null;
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
                {summary.overdue_charges} overdue charge{summary.overdue_charges === 1 ? "" : "s"}
              </div>
            </div>

            <div className="kpi-card kpi-card-green">
              <div className="kpi-icon"><FiTrendingUp size={18} aria-hidden="true" /></div>
              <div className="kpi-label">Rent Collected</div>
              <div className="kpi-value">{money(collected)}</div>
              <div className="kpi-sub">
                {collectedPct !== null ? `${collectedPct}% of ${money(expected)} expected` : "No rent billed yet"}
              </div>
            </div>

            <div className="kpi-card kpi-card-quiet">
              <div className="kpi-icon"><FiTarget size={18} aria-hidden="true" /></div>
              <div className="kpi-label">Expected Rent</div>
              <div className="kpi-value">{money(expected)}</div>
              <div className="kpi-sub">billed to active leases</div>
            </div>

            <div className="kpi-card kpi-card-quiet">
              <div className="kpi-icon"><FiShield size={18} aria-hidden="true" /></div>
              <div className="kpi-label">Deposits Held</div>
              <div className="kpi-value">{money(summary.deposits_held)}</div>
              <div className="kpi-sub">kept separate from rent</div>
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

          <NotificationsCard />
        </>
      )}
    </div>
  );
}
