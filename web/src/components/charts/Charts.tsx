import { useEffect, useRef, useState, type RefObject } from "react";

/** One point or column: a label on the x axis, a share from 0 to 1 (null: no answers), and how many answers it is from. */
export interface SharePoint {
  label: string;
  value: number | null;
  n: number;
}

const H = 210;
const PAD = { top: 14, right: 14, bottom: 40, left: 40 };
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

function Axes({ points, x, W }: { points: SharePoint[]; x: (i: number) => number; W: number }) {
  return (
    <g className="chart-axes">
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

function Tooltip({ point, left, top, unit }: { point: SharePoint; left: number; top: number; unit: string }) {
  return (
    <div className="chart-tip" style={{ left, top }} role="status">
      <div>
        <strong>{percent(point.value)}</strong> right
      </div>
      <span>
        {unit} {point.label} · {point.n} answer{point.n === 1 ? "" : "s"}
      </span>
    </div>
  );
}

function NumbersTable({ points, labelHead }: { points: SharePoint[]; labelHead: string }) {
  return (
    <details className="chart-table">
      <summary>Show the numbers</summary>
      <table className="table">
        <thead>
          <tr>
            <th>{labelHead}</th>
            <th>Right</th>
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

/** A single-series line of shares (0–100%), with a hover crosshair and tooltip. Points with no answers break the line. */
export function ShareLine({ points, label, unit, labelHead }: { points: SharePoint[]; label: string; unit: string; labelHead: string }) {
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
          <Axes points={points} x={x} W={W} />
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
        {shown && shown.value !== null && hover !== null && <Tooltip point={shown} left={x(hover)} top={y(shown.value)} unit={unit} />}
      </div>
      <NumbersTable points={points} labelHead={labelHead} />
    </figure>
  );
}

/** Single-series columns of shares (0–100%), with a hover tooltip per column. */
export function ShareColumns({ points, label, unit, labelHead }: { points: SharePoint[]; label: string; unit: string; labelHead: string }) {
  const [hover, setHover] = useState<number | null>(null);
  const [frame, W] = useWidth();
  const PLOT_W = W - PAD.left - PAD.right;
  const band = PLOT_W / Math.max(points.length, 1);
  const width = Math.min(56, band * 0.6);
  const x = (i: number) => PAD.left + band * (i + 0.5);
  const shown = hover !== null ? points[hover] : null;
  return (
    <figure className="chart">
      <div className="chart-frame" ref={frame}>
        <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${label}: ${points.map((p) => `${unit} ${p.label} ${percent(p.value)}`).join(", ")}`}>
          <Axes points={points} x={x} W={W} />
          {points.map((p, i) => {
            if (p.value === null || p.value <= 0) return null;
            const top = y(p.value);
            const h = y(0) - top;
            const r = Math.min(4, h);
            const left = x(i) - width / 2;
            // Rounded at the data end (the top), square on the baseline.
            const d = `M${left},${y(0)}V${top + r}Q${left},${top} ${left + r},${top}H${left + width - r}Q${left + width},${top} ${left + width},${top + r}V${y(0)}Z`;
            return <path key={p.label} d={d} className={`chart-col${hover === i ? " on" : ""}`} />;
          })}
          {points.map((p, i) => (
            <rect
              key={p.label}
              x={x(i) - band / 2}
              y={PAD.top}
              width={band}
              height={PLOT_H}
              className="chart-hit"
              onMouseEnter={() => setHover(i)}
              onMouseLeave={() => setHover(null)}
            />
          ))}
        </svg>
        {shown && hover !== null && <Tooltip point={shown} left={x(hover)} top={y(shown.value ?? 0)} unit={unit} />}
      </div>
      <NumbersTable points={points} labelHead={labelHead} />
    </figure>
  );
}
