//frontend\src\features\finance\FinancialDashboard.jsx
//
// Finance Overview — income, expenses and profit (landlord + finance).
//
// Dec 2026 UX pass: same flow and styles as the role dashboards
// (styles/dashboard.css):
//   1. Header — title, which property is being viewed
//   2. KPI row — Net Operating Income (primary), Rent Collected · This
//      Month, Expenses Paid, Owed to Vendors
//   3. Two panels — Expenses by Category + Monthly Expenses
//   4. Profit by Property (table on desktop, cards on mobile)
//
// Now follows the navbar property switcher (All = every property the user can
// see). Rent figures come from /dashboard/finance/summary — the same "this
// month" calculation as the landlord and finance dashboards — instead of the
// old /finance/dashboard-summary, which mixed all-time collected with one
// month's expected rent and ignored the switcher. Expense and profit figures
// are year to date. The backend scopes everything to the user's role.

import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { FiTrendingUp, FiTrendingDown, FiCreditCard, FiClock, FiPieChart, FiCalendar, FiArrowRight } from "react-icons/fi";
import SEO from "../../components/SEO";
import { useAuth } from "../../context/AuthContext";
import { useProperty } from "../../context/PropertyContext";
import { getFinanceSummary } from "../../api/dashboard";
import {
  getExpenseSummary,
  getNOI,
  getExpensesByCategory,
  getMonthlyExpenses,
} from "../../api/expenses";

const money = (n) =>
  "KES " + Number(n || 0).toLocaleString("en-US", { maximumFractionDigits: 0 });

// "2026-03" -> "Mar 2026"
const monthLabel = (m) => {
  if (!m) return "";
  const [y, mm] = m.split("-");
  const names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  return `${names[parseInt(mm, 10) - 1] || mm} ${y}`;
};

// Year-to-date window, using the local date (toISOString would give the UTC
// date, which is yesterday for Kenyan users before 3am).
const ytd = () => {
  const d = new Date();
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  return { start_date: `${d.getFullYear()}-01-01`, end_date: `${d.getFullYear()}-${mm}-${dd}` };
};

// Label and amount on one line, bar full width underneath (readable on phones).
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

export default function FinancialDashboard() {
  const { user } = useAuth();
  const { activeProperty } = useProperty();
  const activePropertyId = activeProperty?.id || null;
  const base = (user?.role || "").toUpperCase() === "FINANCE" ? "/finance" : "/owner";

  const [summary, setSummary] = useState(null);
  const [expenseSummary, setExpenseSummary] = useState(null);
  const [noi, setNoi] = useState(null);
  const [byCategory, setByCategory] = useState([]);
  const [byMonth, setByMonth] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        setLoading(true);
        const params = ytd();
        if (activePropertyId) params.property_id = activePropertyId;
        const [sum, exp, noiData, cats, months] = await Promise.all([
          getFinanceSummary(activePropertyId),
          getExpenseSummary(params),
          getNOI(params),
          getExpensesByCategory(params),
          getMonthlyExpenses(params),
        ]);
        if (!active) return;
        setSummary(sum);
        setExpenseSummary(exp);
        setNoi(noiData);
        setByCategory(cats || []);
        setByMonth(months || []);
        setError("");
      } catch (err) {
        if (!active) return;
        setError(err.response?.data?.detail || "Failed to load the finance overview");
      } finally {
        if (active) setLoading(false);
      }
    };
    load();
    return () => {
      active = false;
    };
  }, [activePropertyId]);

  const history = summary?.monthly_rent_history || [];
  const thisMonth = history[history.length - 1];
  const billedThisMonth = Number(thisMonth?.expected || 0);
  const collectedThisMonth = Number(summary?.total_receipts_this_month ?? summary?.collected_this_month ?? 0);
  const collectedPct =
    billedThisMonth > 0 ? Math.round((collectedThisMonth / billedThisMonth) * 100) : null;

  const byProperty = noi?.by_property || [];
  const noiValue = Number(noi?.noi ?? 0);
  const incomeYtd = noi?.income ?? byProperty.reduce((s, p) => s + Number(p.income || 0), 0);
  const maxCategory = Math.max(0, ...byCategory.map((c) => c.total));
  const maxMonth = Math.max(0, ...byMonth.map((m) => m.total));

  return (
    <div className="p-6">
      <SEO title="Finance Overview · AlphaOne" />
      <header className="dash-header">
        <div className="dash-branding">
          <h1 className="dash-title">Finance Overview</h1>
          <p className="dash-greeting">Income, expenses and profit · year to date</p>
        </div>
        <div className="dash-selector">
          <span className="dash-selector-label">Viewing:</span>{" "}
          <span className="dash-selector-value">
            {activeProperty ? activeProperty.name : "All Properties"}
          </span>
        </div>
      </header>

      {loading && <div className="dash-panel">Loading the finance overview…</div>}

      {!loading && error && (
        <div className="info-banner-warning">
          <p>{error}</p>
        </div>
      )}

      {!loading && !error && (
        <>
          {/* ─── KPI ROW ─── */}
          <div className="kpi-grid mb-md">
            <div className={`kpi-card ${noiValue >= 0 ? "kpi-card-green" : "kpi-card-outstanding"}`}>
              <div className="kpi-icon">
                {noiValue >= 0 ? <FiTrendingUp size={18} aria-hidden="true" /> : <FiTrendingDown size={18} aria-hidden="true" />}
              </div>
              <div className="kpi-label">Net Operating Income · YTD</div>
              <div className="kpi-value">{money(noiValue)}</div>
              <div className="kpi-sub">income {money(incomeYtd)} − paid expenses</div>
            </div>

            <div className="kpi-card kpi-card-quiet">
              <div className="kpi-icon"><FiCreditCard size={18} aria-hidden="true" /></div>
              <div className="kpi-label">Total Collected · This Month</div>
              <div className="kpi-value">{money(collectedThisMonth)}</div>
              <div className="kpi-sub">
                rent + deposit receipts
                {collectedPct !== null
                  ? ` · ${collectedPct}% of ${money(billedThisMonth)} rent due`
                  : ""}
              </div>
            </div>

            <div className="kpi-card kpi-card-quiet">
              <div className="kpi-icon"><FiPieChart size={18} aria-hidden="true" /></div>
              <div className="kpi-label">Expenses Paid · YTD</div>
              <div className="kpi-value">{money(expenseSummary?.total_paid)}</div>
              <div className="kpi-sub">marked paid this year</div>
            </div>

            <div className="kpi-card kpi-card-quiet">
              <div className="kpi-icon"><FiClock size={18} aria-hidden="true" /></div>
              <div className="kpi-label">Owed to Vendors</div>
              <div className="kpi-value">{money(expenseSummary?.total_approved)}</div>
              <div className="kpi-sub">approved, not yet paid</div>
            </div>
          </div>

          {/* ─── PANELS: by category + monthly ─── */}
          <div className="dashboard-bottom-grid mb-md">
            <div className="dash-panel dash-panel--primary">
              <div className="dash-panel-header">
                <h2 className="dash-panel-title">
                  <FiPieChart size={16} className="panel-title-icon panel-title-amber" aria-hidden="true" />
                  Expenses by Category
                </h2>
                <Link to={`${base}/expenses`} className="btn-link">
                  View all <FiArrowRight size={14} aria-hidden="true" />
                </Link>
              </div>
              <p className="dash-panel-sub">Paid, year to date</p>
              {byCategory.length === 0 ? (
                <div className="text-muted text-sm">No paid expenses yet this year.</div>
              ) : (
                byCategory.map((c) => (
                  <Bar key={c.category_id} label={c.category_name} amount={c.total} max={maxCategory} />
                ))
              )}
            </div>

            <div className="dash-panel dash-panel--secondary">
              <div className="dash-panel-header">
                <h2 className="dash-panel-title">
                  <FiCalendar size={16} className="panel-title-icon panel-title-muted" aria-hidden="true" />
                  Monthly Expenses
                </h2>
              </div>
              <p className="dash-panel-sub">Paid, by month</p>
              {byMonth.length === 0 ? (
                <div className="text-muted text-sm">No paid expenses yet this year.</div>
              ) : (
                byMonth.map((m) => (
                  <Bar key={m.month} label={monthLabel(m.month)} amount={m.total} max={maxMonth} />
                ))
              )}
            </div>
          </div>

          {/* ─── Profit by property ─── */}
          <div className="dash-panel dash-panel--report mb-md">
            <div className="dash-panel-header">
              <h2 className="dash-panel-title">Profit by Property</h2>
              <p className="dash-panel-sub">Income is rent collected; expenses are those marked paid. Year to date.</p>
            </div>
            {byProperty.length === 0 ? (
              <div className="text-muted text-sm">No property data yet.</div>
            ) : (
              <>
                <div className="hidden-mobile">
                  <div className="table-responsive">
                    <table className="properties-table" style={{ width: "100%" }}>
                      <thead>
                        <tr>
                          <th>Property</th>
                          <th>Income</th>
                          <th>Expenses</th>
                          <th>Profit (NOI)</th>
                        </tr>
                      </thead>
                      <tbody>
                        {byProperty.map((p) => (
                          <tr key={p.property_id}>
                            <td className="prop-name">{p.property_name}</td>
                            <td>{money(p.income)}</td>
                            <td>{money(p.expenses)}</td>
                            <td className={`text-bold ${Number(p.noi) >= 0 ? "balance-credit" : "balance-late"}`}>
                              {money(p.noi)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
                <div className="hidden-desktop">
                  {byProperty.map((p) => (
                    <div className="outstanding-card" key={p.property_id}>
                      <div>
                        <div className="outstanding-card-name">{p.property_name}</div>
                        <div className="outstanding-card-unit">
                          Income {money(p.income)} · Expenses {money(p.expenses)}
                        </div>
                      </div>
                      <div
                        className={`outstanding-card-amount ${Number(p.noi) >= 0 ? "balance-credit" : "balance-late"}`}
                        style={{ textAlign: "right" }}
                      >
                        {money(p.noi)}
                      </div>
                    </div>
                  ))}
                </div>
              </>
            )}
          </div>
        </>
      )}
    </div>
  );
}
