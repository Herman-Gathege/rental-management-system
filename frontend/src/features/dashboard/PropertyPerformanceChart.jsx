// Dec 2026 fixes:
//   - Hovering or tabbing to a bar positions the tooltip at the bar (it was
//     given no position and landed in the top-left corner).
//   - Period buttons only offer windows the data can fill (the backend sends
//     six months, so "12 months" showed the same six with a developer note).
//   - The period buttons use role="radio", matching their radiogroup.
import { useEffect, useRef, useState } from "react";
import { FiTrendingUp } from "react-icons/fi";

const MONTH_NAMES = ["Jan","Feb","Mar","Apr","May","Jun",
                     "Jul","Aug","Sep","Oct","Nov","Dec"];

const DURATIONS = [
  { label: "This month", value: 1 },
  { label: "3 months", value: 3 },
  { label: "6 months", value: 6 },
  { label: "12 months", value: 12 },
];

function shortMonth(ym) {
  const [, m] = ym.split("-");
  const idx = parseInt(m, 10) - 1;
  return MONTH_NAMES[idx] || ym;
}

// Coerce a possibly missing/malformed numeric value to a safe number.
function toNumber(n) {
  const v = Number(n || 0);
  return Number.isFinite(v) ? v : 0;
}

function formatKes(n) {
  const v = toNumber(n);
  if (!v) return "0";
  if (v >= 1_000_000) return (v / 1_000_000).toFixed(1).replace(/\.0$/, "") + "M";
  if (v >= 1_000) return Math.round(v / 1_000) + "k";
  return String(Math.round(v));
}

function formatKesFull(n) {
  const v = toNumber(n);
  return "KES " + v.toLocaleString("en-US", { maximumFractionDigits: 0 });
}

function niceMax(raw) {
  if (raw <= 0) return 1;
  const mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const normalized = raw / mag;
  let nice;
  if (normalized <= 1) nice = 1;
  else if (normalized <= 2) nice = 2;
  else if (normalized <= 5) nice = 5;
  else nice = 10;
  return nice * mag;
}

export default function PropertyPerformanceChart({ history = [] }) {
  const svgRef = useRef(null);
  const tooltipRef = useRef(null);
  const [months, setMonths] = useState(1);
  const [tip, setTip] = useState(null);

  // Reposition the viewport-fixed tooltip whenever its content changes so it
  // can never be clipped by the chart container.
  useEffect(() => {
    if (!tip) return;
    const el = tooltipRef.current;
    if (!el) return;
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const { width, height } = el.getBoundingClientRect();
    let left = tip.clientX - width / 2;
    left = Math.min(Math.max(left, 8), vw - width - 8);
    let top = tip.clientY - height - 12;
    top = Math.min(Math.max(top, 8), vh - height - 8);
    el.style.left = `${left}px`;
    el.style.top = `${top}px`;
  }, [tip]);

  if (!history || history.length === 0) {
    return <div className="perf-empty">No rent history yet</div>;
  }

  const allZero = history.every(
    (h) =>
      toNumber(h.expected) === 0 &&
      toNumber(h.collected) === 0 &&
      toNumber(h.deposits_collected) === 0 &&
      toNumber(h.total_receipts) === 0
  );
  if (allZero) {
    return <div className="perf-empty">No rent history yet</div>;
  }

  // The backend returns six rolling months, newest last. Honor the requested
  // window by taking the most recent `months` entries. A 12-month request can
  // only show what exists — never invent history.
  // Only offer periods the history can fill; always keep the shortest.
  const availableDurations = DURATIONS.filter(
    (d, i) => i === 0 || d.value <= history.length
  );
  const windowSize = Math.min(months, history.length);
  const displayHistory = history.slice(-windowSize);
  const limited = months > history.length;

  // Period-level totals over the displayed window. Deposits stay in their own
  // bucket: they never add to rent collected and never reduce the gap.
  let totalExpected = 0;
  let totalCollected = 0;
  let totalDeposits = 0;
  let totalReceipts = 0;
  displayHistory.forEach((h) => {
    totalExpected += toNumber(h.expected);
    totalCollected += toNumber(h.collected);
    totalDeposits += toNumber(h.deposits_collected);
    totalReceipts += toNumber(h.total_receipts);
  });
  const collectionRate = totalExpected > 0
    ? (totalCollected / totalExpected) * 100
    : null;
  const collectionGap = totalExpected - totalCollected;

  const maxVal = Math.max(
    ...displayHistory.flatMap((h) => [toNumber(h.expected), toNumber(h.collected)])
  );
  const yMax = niceMax(maxVal);
  const tickCount = 4;
  const ticks = Array.from({ length: tickCount + 1 }, (_, i) =>
    (yMax / tickCount) * i
  );

  const W = 600;
  const H = 200;
  const PAD_L = 44;
  const PAD_R = 12;
  const PAD_T = 8;
  const PAD_B = 24;
  const plotW = W - PAD_L - PAD_R;
  const plotH = H - PAD_T - PAD_B;
  const colW = plotW / displayHistory.length;

  const points = displayHistory.map((h, i) => {
    const cx = PAD_L + colW * i + colW / 2;
    const y = PAD_T + plotH - (toNumber(h.collected) / yMax) * plotH;
    return { cx, y, value: toNumber(h.collected) };
  });
  const polylinePoints = points.map((p) => `${p.cx},${p.y}`).join(" ");

  const showTip = (index, clientX, clientY) => {
    const h = displayHistory[index];
    const expected = toNumber(h.expected);
    const collected = toNumber(h.collected);
    setTip({
      index,
      clientX,
      clientY,
      month: h.month,
      expected,
      collected,
      deposits: toNumber(h.deposits_collected),
      totalReceipts: toNumber(h.total_receipts),
      variance: expected - collected,
    });
  };

  const hideTip = () => setTip(null);

  return (
    <div className="perf-chart">
      {/* ─── Receipts summary (period window) ─── */}
      <div className="perf-summary">
        <div className="perf-summary-grid">
          <div className="perf-metric-row">
            <span className="perf-metric-value">{formatKesFull(totalExpected)}</span>
            <span className="perf-metric-label">Expected Rent</span>
            <span className="perf-metric-sub">rent billed for the selected window</span>
          </div>
          <div className="perf-metric-row">
            <span className="perf-metric-value">{formatKesFull(totalCollected)}</span>
            <span className="perf-metric-label">Rent Collected</span>
            <span className="perf-metric-sub">rent payments only — excludes deposits</span>
          </div>
          <div className="perf-metric-row">
            <span className="perf-metric-value">{formatKesFull(totalDeposits)}</span>
            <span className="perf-metric-label">Deposits Collected</span>
            <span className="perf-metric-sub">deposit payments only — not rental income</span>
          </div>
          <div className="perf-metric-row">
            <span className="perf-metric-value">{formatKesFull(totalReceipts)}</span>
            <span className="perf-metric-label">Total Receipts</span>
            <span className="perf-metric-sub">all cash receipts in the selected window</span>
          </div>
          <div className={`perf-metric-row${collectionGap > 0 ? " perf-gap-positive" : collectionGap < 0 ? " perf-gap-negative" : ""}`}>
            <span className="perf-metric-value">{formatKesFull(collectionGap)}</span>
            <span className="perf-metric-label">Collection Gap</span>
            <span className="perf-metric-sub">expected rent − rent collected</span>
          </div>
          <div className="perf-metric-row">
            <span className="perf-metric-value">
              {collectionRate === null ? "—" : collectionRate.toFixed(1)}%
            </span>
            <span className="perf-metric-label">Collection Rate</span>
            <span className="perf-metric-sub">rent collected ÷ expected rent</span>
          </div>
        </div>
      </div>

      {/* ─── Duration selector ─── */}
      <div className="perf-duration">
        <span className="perf-duration-label">Period</span>
        <div className="duration-group" role="radiogroup" aria-label="History window">
          {availableDurations.map((d) => (
            <button
              key={d.value}
              type="button"
              role="radio"
              aria-checked={months === d.value}
              className={`duration-btn${months === d.value ? " duration-btn-active" : ""}`}
              onClick={() => setMonths(d.value)}
            >
              {d.label}
            </button>
          ))}
        </div>
        {limited && (
          <p className="perf-note">
            Showing all {history.length} months available.
          </p>
        )}
      </div>

      <div className="perf-legend">
        <span className="perf-legend-item">
          <span className="perf-legend-swatch perf-legend-bar" /> Expected
        </span>
        <span className="perf-legend-item">
          <span className="perf-legend-swatch perf-legend-collected" /> Collected
        </span>
      </div>

      <svg
        ref={svgRef}
        viewBox={`0 0 ${W} ${H}`}
        preserveAspectRatio="xMidYMid meet"
        className="perf-svg"
        role="img"
        aria-label={`Property performance — expected vs collected rent (${displayHistory.length} months)`}
      >
        <defs>
          <linearGradient id="barBlue" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#3b82f6" stopOpacity="0.55" />
            <stop offset="100%" stopColor="#93c5fd" stopOpacity="0.30" />
          </linearGradient>
        </defs>

        {ticks.map((t, i) => {
          const y = PAD_T + plotH - (t / yMax) * plotH;
          return (
            <g key={`tick-${i}`}>
              <line
                x1={PAD_L} y1={y} x2={W - PAD_R} y2={y}
                stroke="#e5e7eb" strokeWidth="1"
              />
              <text
                x={PAD_L - 6} y={y + 3}
                textAnchor="end" fontSize="10" fill="#6b7280"
              >
                {formatKes(t)}
              </text>
            </g>
          );
        })}

        {displayHistory.map((h, i) => {
          const expected = toNumber(h.expected);
          const collected = toNumber(h.collected);
          const deposits = toNumber(h.deposits_collected);
          const receipts = toNumber(h.total_receipts);
          const barW = colW * 0.32;
          const groupX = PAD_L + colW * i + (colW - barW * 2 - 4) / 2;
          const expH = Math.max((expected / yMax) * plotH, expected > 0 ? 0 : 2);
          const colH = Math.max((collected / yMax) * plotH, collected > 0 ? 0 : 2);
          const expX = groupX;
          const colX = groupX + barW + 4;
          const expY = PAD_T + plotH - (expected > 0 ? (expected / yMax) * plotH : 2);
          const colY = PAD_T + plotH - (collected > 0 ? (collected / yMax) * plotH : 2);
          return (
            <g key={`grp-${i}`}>
              <rect
                x={expX} y={expY} width={barW} height={expH > 0 ? expH : 2}
                fill="url(#barBlue)" rx="2"
                tabIndex={0} role="button"
                aria-label={`${shortMonth(h.month)} — expected ${formatKes(expected)}, collected ${formatKes(collected)}, deposits ${formatKes(deposits)}, total receipts ${formatKes(receipts)}`}
                onMouseEnter={(e) => showTip(i, e.clientX, e.clientY)}
                onMouseMove={(e) => showTip(i, e.clientX, e.clientY)}
                onFocus={(e) => { const r=e.currentTarget.getBoundingClientRect(); showTip(i, r.left+r.width/2, r.top); }}
                onMouseLeave={hideTip} onBlur={hideTip}
              />
              <text x={expX + barW/2} y={expY - 4} textAnchor="middle" fontSize="9" fill="#3b82f6">{formatKes(expected)}</text>
              <rect
                x={colX} y={colY} width={barW} height={colH > 0 ? colH : 2}
                fill="#16a34a" rx="2" opacity="0.85"
                tabIndex={0} role="button"
                aria-label={`${shortMonth(h.month)} — expected ${formatKes(expected)}, collected ${formatKes(collected)}, deposits ${formatKes(deposits)}, total receipts ${formatKes(receipts)}`}
                onMouseEnter={(e) => showTip(i, e.clientX, e.clientY)}
                onMouseMove={(e) => showTip(i, e.clientX, e.clientY)}
                onFocus={(e) => { const r=e.currentTarget.getBoundingClientRect(); showTip(i, r.left+r.width/2, r.top); }}
                onMouseLeave={hideTip} onBlur={hideTip}
              />
              <text x={colX + barW/2} y={colY - 4} textAnchor="middle" fontSize="9" fill="#16a34a">{formatKes(collected)}</text>
            </g>
          );
        })}

        {displayHistory.map((h, i) => {
          const cx = PAD_L + colW * i + colW / 2;
          return (
            <text
              key={`x-${i}`}
              x={cx} y={H - 6}
              textAnchor="middle" fontSize="11" fill="#6b7280"
            >
              {shortMonth(h.month)}
            </text>
          );
        })}
      </svg>

      {/* ─── Custom tooltip ─── */}
      {tip && (
        <div ref={tooltipRef} className="perf-tooltip" role="tooltip" aria-live="polite">
          <div className="perf-tooltip-month">{shortMonth(tip.month)}</div>
          <div className="perf-tooltip-divider" />
          <div className="perf-tooltip-row">
            <span className="perf-tooltip-label">Expected rent</span>
            <span className="perf-tooltip-value">{formatKesFull(tip.expected)}</span>
          </div>
          <div className="perf-tooltip-row">
            <span className="perf-tooltip-label">Rent collected</span>
            <span className="perf-tooltip-value">{formatKesFull(tip.collected)}</span>
          </div>
          <div className="perf-tooltip-row">
            <span className="perf-tooltip-label">Deposits collected</span>
            <span className="perf-tooltip-value">{formatKesFull(tip.deposits)}</span>
          </div>
          <div className="perf-tooltip-row">
            <span className="perf-tooltip-label">Total receipts</span>
            <span className="perf-tooltip-value">{formatKesFull(tip.totalReceipts)}</span>
          </div>
          <div className="perf-tooltip-row perf-tooltip-row--variance">
            <span className="perf-tooltip-label">Collection gap</span>
            <span className={`perf-tooltip-value${
              tip.variance > 0 ? " perf-tooltip-value--gap" :
              tip.variance < 0 ? " perf-tooltip-value--over" : ""
            }`}>
              {formatKesFull(tip.variance)}
            </span>
          </div>
        </div>
      )}

      {/* ─── Month-by-month variance table ─── */}
      <div className="perf-table-section">
        <div className="perf-table-wrapper">
          <table className="perf-table" aria-label="Monthly rent expected vs collected">
            <thead>
              <tr>
                <th scope="col">Month</th>
                <th scope="col">Expected</th>
                <th scope="col">Collected</th>
                <th scope="col">Deposits</th>
                <th scope="col">Total receipts</th>
              </tr>
            </thead>
            <tbody>
              {displayHistory.map((h) => {
                const expected = toNumber(h.expected);
                const collected = toNumber(h.collected);
                const deposits = toNumber(h.deposits_collected);
                const receipts = toNumber(h.total_receipts);
                return (
                  <tr key={h.month}>
                    <td className="perf-table-month">{shortMonth(h.month)}</td>
                    <td className="perf-table-value">{formatKesFull(expected)}</td>
                    <td className="perf-table-value">{formatKesFull(collected)}</td>
                    <td className="perf-table-value">{formatKesFull(deposits)}</td>
                    <td className="perf-table-value">{formatKesFull(receipts)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
