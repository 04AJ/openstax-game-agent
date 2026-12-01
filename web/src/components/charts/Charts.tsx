import { useEffect, useRef, useState, type RefObject } from "react";

/** One point or column: a label on the x axis, a share from 0 to 1 (null: no answers), and how many answers it is from. */
export interface SharePoint {
  label: string;
  value: number | null;
  n: number;
}

const H = 232;
const PAD = { top: 14, right: 14, bottom: 58, left: 58 }; // room for the tick labels and the axis titles
const PLOT_H = H - PAD.top - PAD.bottom;
const TICKS = [0, 0.25, 0.5, 0.75, 1];

/** The chart's width in CSS pixels, so the drawing is never scaled and its text stays readable. */
function useWidth(): [RefObject<HTMLDivElement>, number] {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(360);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(220, Math.round(entry.contentRect.width))));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);
  return [ref, width];
}

export const percent = (v: number | null | undefined) => (v === null || v === undefined ? "–" : `${Math.round(v * 100)}%`);

const y = (v: number) => PAD.top + PLOT_H * (1 - v);

function Axes({ points, x, W, xTitle, yTitle }: { points: SharePoint[]; x: (i: number) => number; W: number; xTitle: string; yTitle: string }) {
  const middleY = PAD.top + PLOT_H / 2;
  return (
    <g className="chart-axes">
      <text className="chart-axis-title" x={14} y={middleY} textAnchor="middle" transform={`rotate(-90 14 ${middleY})`}>
        {yTitle}
      </text>
      <text className="chart-axis-title" x={PAD.left + (W - PAD.left - PAD.right) / 2} y={H - 6} textAnchor="middle">
        {xTitle}
      </text>
      {TICKS.map((t) => (
        <g key={t}>
          <line x1={PAD.left} x2={W - PAD.right} y1={y(t)} y2={y(t)} className={t === 0 ? "chart-baseline" : "chart-grid"} />
          <text x={PAD.left - 8} y={y(t)} dy="0.32em" textAnchor="end">
            {Math.round(t * 100)}%
          </text>
        </g>
      ))}
      {points.map((p, i) => (
        <g key={p.label}>
          <text x={x(i)} y={H - PAD.bottom + 16} textAnchor="middle">
            {p.label}
          </text>
          <text x={x(i)} y={H - PAD.bottom + 31} textAnchor="middle" className="chart-n">
            n={p.n}
          </text>
        </g>
      ))}
    </g>
  );
}

function Tooltip({ point, left, top, unit, valueWord }: { point: SharePoint; left: number; top: number; unit: string; valueWord: string }) {
  return (
    <div className="chart-tip" style={{ left, top }} role="status">
      <div>
        <strong>{percent(point.value)}</strong> {valueWord}
      </div>
      <span>
        {unit} {point.label} · {point.n} answer{point.n === 1 ? "" : "s"}
      </span>
    </div>
  );
}

function NumbersTable({ points, labelHead, valueWord }: { points: SharePoint[]; labelHead: string; valueWord: string }) {
  return (
    <details className="chart-table">
      <summary>Show the numbers</summary>
      <table className="table">
        <thead>
          <tr>
            <th>{labelHead}</th>
            <th>{valueWord.slice(0, 1).toUpperCase() + valueWord.slice(1)}</th>
            <th>Answers</th>
          </tr>
        </thead>
        <tbody>
          {points.map((p) => (
            <tr key={p.label}>
              <td>{p.label}</td>
              <td>{percent(p.value)}</td>
              <td>{p.n}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}

/** A single-series line of shares (0–100%), with a hover crosshair and tooltip. Points with no answers break the line.
 * `valueWord` says what the share counts ("right", "wrong"). */
export function ShareLine({
  points,
  label,
  unit,
  labelHead,
  xTitle,
  yTitle,
  valueWord = "right",
}: {
  points: SharePoint[];
  label: string;
  unit: string;
  labelHead: string;
  /** The axis titles, drawn under the x axis and up the y axis. */
  xTitle: string;
  yTitle: string;
  valueWord?: string;
}) {
  const [hover, setHover] = useState<number | null>(null);
  const [frame, W] = useWidth();
  const PLOT_W = W - PAD.left - PAD.right;
  const step = points.length > 1 ? PLOT_W / (points.length - 1) : 0;
  const x = (i: number) => PAD.left + (points.length > 1 ? i * step : PLOT_W / 2);
  const segments: string[] = [];
  let current = "";
  points.forEach((p, i) => {
    if (p.value === null) {
      if (current) segments.push(current);
      current = "";
      return;
    }
    current += `${current ? "L" : "M"}${x(i)},${y(p.value)}`;
  });
  if (current) segments.push(current);
  const shown = hover !== null ? points[hover] : null;
  return (
    <figure className="chart">
      <div className="chart-frame" ref={frame}>
        <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${label}: ${points.map((p) => `${unit} ${p.label} ${percent(p.value)}`).join(", ")}`}>
          <Axes points={points} x={x} W={W} xTitle={xTitle} yTitle={yTitle} />
          {hover !== null && shown?.value !== null && <line className="chart-cross" x1={x(hover)} x2={x(hover)} y1={PAD.top} y2={H - PAD.bottom} />}
          {segments.map((d) => (
            <path key={d} d={d} className="chart-line" />
          ))}
          {points.map((p, i) =>
            p.value === null ? null : <circle key={p.label} cx={x(i)} cy={y(p.value)} r={hover === i ? 6 : 4.5} className="chart-dot" />,
          )}
          {points.map((p, i) => (
            <rect
              key={p.label}
              x={x(i) - (step || PLOT_W) / 2}
              y={PAD.top}
              width={step || PLOT_W}
              height={PLOT_H}
              className="chart-hit"
              onMouseEnter={() => setHover(i)}
              onMouseLeave={() => setHover(null)}
            />
          ))}
        </svg>
        {shown && shown.value !== null && hover !== null && <Tooltip point={shown} left={x(hover)} top={y(shown.value)} unit={unit} valueWord={valueWord} />}
      </div>
      <NumbersTable points={points} labelHead={labelHead} valueWord={valueWord} />
    </figure>
  );
}
