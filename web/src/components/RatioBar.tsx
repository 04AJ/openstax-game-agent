import Critter from "./Critter";

const COLORS = ["#6366f1", "#f59e0b", "#10b981", "#ec4899", "#06b6d4", "#84cc16"];

export function phenotypeColor(phenotypes: string[], phenotype: string): string {
  const i = phenotypes.indexOf(phenotype);
  return COLORS[(i < 0 ? phenotypes.length : i) % COLORS.length];
}

interface Props {
  /** Every phenotype of the gene, for stable colors. */
  phenotypes: string[];
  /** Phenotype -> weight (counts or probabilities). */
  values: Record<string, number>;
  label?: string;
  /** Text shown in each segment; defaults to the weight. */
  format?: (value: number, total: number) => string;
}

/** A stacked bar of offspring phenotypes. */
export default function RatioBar({ phenotypes, values, label, format }: Props) {
  const entries = Object.entries(values).filter(([, v]) => v > 0);
  const total = entries.reduce((s, [, v]) => s + v, 0);
  return (
    <div className="ratio-bar-wrap">
      {label && <span className="ratio-bar-label">{label}</span>}
      <div className="ratio-bar" role="img" aria-label={entries.map(([p, v]) => `${p} ${v}`).join(", ") || "empty"}>
        {total === 0 ? (
          <div className="ratio-empty">no offspring predicted yet</div>
        ) : (
          entries.map(([p, v]) => (
            <div
              key={p}
              className="ratio-seg"
              style={{ flexGrow: v, background: phenotypeColor(phenotypes, p) }}
              title={`${p}: ${format ? format(v, total) : v}`}
            >
              <Critter phenotype={p} size={30} />
              <span>{format ? format(v, total) : v}</span>
            </div>
          ))
        )}
      </div>
    </div>
  );
}

export function percent(value: number, total: number): string {
  return `${Math.round((value / total) * 100)}%`;
}
