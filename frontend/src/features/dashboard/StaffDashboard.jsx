//frontend/src/features/dashboard/StaffDashboard.jsx
//
// Property Manager dashboard.
//
// Dec 2026 UX pass: same flow as the landlord dashboard (DashboardContent.jsx)
// so every role reads the page the same way:
//   1. Header — title, greeting, which property is being viewed
//   2. KPI row — Vacant Units (primary, the PM's action item), Occupancy,
//      Active Leases, Tenants
//   3. Two panels — Expenses YTD (primary) + Your Properties (secondary)
//   4. Tickets + Notifications side by side
// Reuses the landlord dashboard classes in styles/dashboard.css.
//
// Unchanged from before: stats scope to the property chosen in the navbar
// switcher (All = every assigned property) and refetch on change; "Your
// Properties" always lists every assigned property. Per the MVP guide the PM
// sees OPERATIONAL expense data only — never income, profit or NOI.

import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { FiArrowRight, FiHome, FiKey, FiFileText, FiUsers, FiTool, FiMapPin } from "react-icons/fi";
import { useAuth } from "../../context/AuthContext";
import { displayName } from "../../utils/displayName";
import { useProperty } from "../../context/PropertyContext";
import { getManagerSummary, getManagerProperties } from "../../api/dashboard";
import { getExpenseSummary, getExpensesByCategory } from "../../api/expenses";
import NotificationsCard from "../../components/ui/NotificationsCard";
import TicketsSummaryCard from "../../components/ui/TicketsSummaryCard";
import SEO from "../../components/SEO";

const money = (n) =>
  "KES " + Number(n || 0).toLocaleString("en-US", { maximumFractionDigits: 0 });

const ytd = () => {
  const year = new Date().getFullYear();
  return { start_date: `${year}-01-01`, end_date: new Date().toISOString().slice(0, 10) };
};

// Label and amount on one line, the bar full width underneath, so it stays
// readable on a narrow phone (fixed side columns used to squeeze the bar).
function Bar({ label, amount, max }) {
  const pct = max > 0 ? Math.max(2, Math.round((amount / max) * 100)) : 0;
  return (
    <div className="mb-sm">
      <div className="flex justify-between items-center gap-sm text-sm" style={{ marginBottom: 4 }}>
        <span style={{ minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
          {label}
        </span>
        <span className="text-bold" style={{ whiteSpace: "nowrap" }}>{money(amount)}</span>
      </div>
      <div style={{ background: "#eef2f7", borderRadius: 4, height: 8, overflow: "hidden" }}>
        <div style={{ width: `${pct}%`, background: "var(--primary)", height: "100%" }} />
      </div>
    </div>
  );
}

export default function StaffDashboard() {
  const { user } = useAuth();
  const { activeProperty } = useProperty();
  const activePropertyId = activeProperty?.id || null;

  const [summary, setSummary] = useState(null);
  const [properties, setProperties] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  // Expense widget (best-effort, doesn't block the core dashboard).
  const [expenseSummary, setExpenseSummary] = useState(null);
  const [byCategory, setByCategory] = useState([]);

  useEffect(() => {
    let active = true;

    const load = async () => {
      try {
        setLoading(true);
        const [s, p] = await Promise.all([
          getManagerSummary(activePropertyId),
          getManagerProperties(),
        ]);
        if (!active) return;
        setSummary(s);
        setProperties(p);
        setError("");
      } catch (err) {
        if (!active) return;
        setError(err?.response?.data?.detail || "Could not load your dashboard.");
      } finally {
        if (active) setLoading(false);
      }

      // Expenses — separate so a failure here leaves the rest intact.
      try {
        const params = ytd();
        if (activePropertyId) params.property_id = activePropertyId;
        const [exp, cats] = await Promise.all([
          getExpenseSummary(params),
          getExpensesByCategory(params),
        ]);
        if (!active) return;
        setExpenseSummary(exp);
        setByCategory(cats);
      } catch {
        if (!active) return;
        setExpenseSummary(null);
        setByCategory([]);
      }
    };

    load();
    return () => {
      active = false;
    };
  }, [activePropertyId]);

  if (!user) return null;

  const greeting = displayName(user);

  const occRate = summary && summary.units > 0
    ? Math.round((summary.occupied_units / summary.units) * 100)
    : 0;
  const maxCategory = Math.max(0, ...byCategory.map((c) => c.total));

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
          {summary.properties === 0 && (
            <div className="info-banner-warning mb-md">
              <p>
                No properties are assigned to you yet. Once a landlord assigns you
                to properties, your stats will appear here.
              </p>
            </div>
          )}

          {/* ─── KPI ROW ─── */}
          <div className="kpi-grid mb-md">
            {/* Vacant Units — primary KPI: filling units is the PM's main job */}
            <div className="kpi-card kpi-card-outstanding">
              <div className="kpi-icon"><FiKey size={18} aria-hidden="true" /></div>
              <div className="kpi-label">Vacant Units</div>
              <div className="kpi-value">{summary.vacant_units}</div>
              <div className="kpi-sub">of {summary.units} units</div>
            </div>

            <div className="kpi-card kpi-card-quiet">
              <div className="kpi-icon"><FiHome size={18} aria-hidden="true" /></div>
              <div className="kpi-label">Occupancy Rate</div>
              <div className="kpi-value">{occRate}%</div>
              <div className="kpi-sub">
                {summary.occupied_units} of {summary.units} units
              </div>
            </div>

            <div className="kpi-card kpi-card-quiet">
              <div className="kpi-icon"><FiFileText size={18} aria-hidden="true" /></div>
              <div className="kpi-label">Active Leases</div>
              <div className="kpi-value">{summary.active_leases}</div>
              <div className="kpi-sub">
                across {summary.properties} propert{summary.properties === 1 ? "y" : "ies"}
              </div>
            </div>

            <div className="kpi-card kpi-card-quiet">
              <div className="kpi-icon"><FiUsers size={18} aria-hidden="true" /></div>
              <div className="kpi-label">Tenants</div>
              <div className="kpi-value">{summary.tenants}</div>
              <div className="kpi-sub">on your properties</div>
            </div>
          </div>

          {/* ─── PANELS: Expenses (primary) + Your Properties (secondary) ─── */}
          <div className="dashboard-bottom-grid mb-md">
            <div className="dash-panel dash-panel--primary">
              <div className="dash-panel-header">
                <h2 className="dash-panel-title">
                  <FiTool size={16} className="panel-title-icon panel-title-amber" aria-hidden="true" />
                  Expenses · This Year
                </h2>
                <Link to="/manager/expenses" className="btn-link">
                  View all <FiArrowRight size={14} aria-hidden="true" />
                </Link>
              </div>

              {!expenseSummary ? (
                <div className="text-muted text-sm">Expense figures are not available right now.</div>
              ) : (
                <>
                  <div className="dash-row" style={{ gap: 12 }}>
                    <span className="text-muted">Submitted · awaiting approval</span>
                    <span className="text-bold">{money(expenseSummary.total_submitted)}</span>
                  </div>
                  <div className="dash-row">
                    <span className="text-muted">Approved · awaiting payment</span>
                    <span className="text-bold">{money(expenseSummary.total_approved)}</span>
                  </div>
                  <div className="dash-row mb-md">
                    <span className="text-muted">Paid</span>
                    <span className="text-bold">{money(expenseSummary.total_paid)}</span>
                  </div>

                  <p className="dash-panel-sub">Paid by category</p>
                  {byCategory.length === 0 ? (
                    <div className="text-muted text-sm">No paid expenses yet this year.</div>
                  ) : (
                    byCategory.map((c) => (
                      <Bar key={c.category_id} label={c.category_name} amount={c.total} max={maxCategory} />
                    ))
                  )}
                </>
              )}
            </div>

            <div className="dash-panel dash-panel--secondary">
              <div className="dash-panel-header">
                <h2 className="dash-panel-title">
                  <FiMapPin size={16} className="panel-title-icon panel-title-muted" aria-hidden="true" />
                  Your Properties
                </h2>
                <Link to="/manager/properties" className="btn-link btn-link--quiet">
                  View all <FiArrowRight size={14} aria-hidden="true" />
                </Link>
              </div>
              {properties.length === 0 ? (
                <div className="text-muted">No properties assigned.</div>
              ) : (
                properties.map((p) => (
                  <div className="dash-row" key={p.id}>
                    <span className="text-bold">{p.name}</span>
                    <span className="text-muted">{p.city}</span>
                  </div>
                ))
              )}
            </div>
          </div>

          {/* ─── Tickets + Notifications ─── */}
          <div className="dashboard-bottom-grid mb-md">
            <TicketsSummaryCard />
            <NotificationsCard />
          </div>
        </>
      )}
    </div>
  );
}
