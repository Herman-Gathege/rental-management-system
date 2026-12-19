import { FiTrendingUp } from "react-icons/fi";

const MONTH_NAMES = ["Jan","Feb","Mar","Apr","May","Jun",
                     "Jul","Aug","Sep","Oct","Nov","Dec"];

function shortMonth(ym) {
  const [, m] = ym.split("-");
  const idx = parseInt(m, 10) - 1;
  return MONTH_NAMES[idx] || ym;
}

function formatKes(n) {
  if (!n || n <= 0) return "0";
  if (n >= 1_000_000) return (n / 1_000_000).toFixed(1).replace(/\.0$/, "") + "M";
  if (n >= 1_000) return Math.round(n / 1_000) + "k";
  return String(Math.round(n));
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
  if (!history || history.length === 0) {
    return <div className="perf-empty">No rent history yet</div>;
  }

  const allZero = history.every(
    (h) => (h.expected || 0) === 0 && (h.collected || 0) === 0
  );
  if (allZero) {
    return <div className="perf-empty">No rent history yet</div>;
  }

  const maxVal = Math.max(
    ...history.flatMap((h) => [h.expected || 0, h.collected || 0])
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
  const colW = plotW / history.length;

  const points = history.map((h, i) => {
    const cx = PAD_L + colW * i + colW / 2;
    const y = PAD_T + plotH - ((h.collected || 0) / yMax) * plotH;
    return { cx, y, value: h.collected || 0 };
  });
  const polylinePoints = points.map((p) => `${p.cx},${p.y}`).join(" ");

  return (
    <div className="perf-chart">
      <div className="perf-legend">
        <span className="perf-legend-item">
          <span className="perf-legend-swatch perf-legend-bar" /> Expected
        </span>
        <span className="perf-legend-item">
          <span className="perf-legend-swatch perf-legend-line" /> Collected
        </span>
      </div>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        preserveAspectRatio="xMidYMid meet"
        className="perf-svg"
        role="img"
        aria-label="Property performance — 6-month rent expected vs collected"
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

        {history.map((h, i) => {
          const barW = colW * 0.55;
          const x = PAD_L + colW * i + (colW - barW) / 2;
          const barH = ((h.expected || 0) / yMax) * plotH;
          const y = PAD_T + plotH - barH;
          return (
            <rect
              key={`bar-${i}`}
              x={x} y={y} width={barW} height={Math.max(barH, 0)}
              fill="url(#barBlue)" rx="3"
            >
              <title>{`${shortMonth(h.month)}: KES ${Math.round(h.expected || 0).toLocaleString()}`}</title>
            </rect>
          );
        })}

        <polygon
          points={`${points[0].cx},${PAD_T + plotH} ${polylinePoints} ${points[points.length - 1].cx},${PAD_T + plotH}`}
          fill="#16a34a"
          fillOpacity="0.10"
        />
        <polyline
          points={polylinePoints}
          fill="none" stroke="#16a34a" strokeWidth="2"
          strokeLinejoin="round" strokeLinecap="round"
        />

        {points.map((p, i) => (
          <circle
            key={`pt-${i}`} cx={p.cx} cy={p.y} r="3"
            fill="#16a34a"
          >
            <title>{`${shortMonth(history[i].month)}: KES ${Math.round(p.value).toLocaleString()}`}</title>
          </circle>
        ))}

        {history.map((h, i) => {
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
    </div>
  );
}
