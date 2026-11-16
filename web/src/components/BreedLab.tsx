import { useEffect, useMemo, useState } from "react";
import type { ColonyInfo, GameView } from "../types";
import { combine, reduceRatio, sexOf } from "../traits";
import { Genotype } from "./Alleles";
import Critter from "./Critter";
import Punnett, { DIES } from "./Punnett";
import RatioBar from "./RatioBar";

interface Props {
  view: GameView;
  parents: ColonyInfo[];
  hex: string | null;
  targets: string[];
  onHex: (hex: string) => void;
  onBreed: (action: Record<string, unknown>) => void;
  onCancel: () => void;
  busy: boolean;
}

type Counts = Record<string, number>;
const SEX = { female: "♀", male: "♂" } as const;
const CER = [
  { key: "claim", label: "Claim", prompt: "What will the offspring look like, and how often?" },
  { key: "evidence", label: "Evidence", prompt: "What do you know about the parents' genotypes?" },
  { key: "reasoning", label: "Reasoning", prompt: "Which inheritance rule connects the evidence to your claim?" },
] as const;

export default function BreedLab({ view, parents, hex, targets, onHex, onBreed, onCancel, busy }: Props) {
  const [a, b] = parents;
  const gene = view.genes[a.gene];
  const habitat = view.habitats.find((h) => h.gene === a.gene);
  const [assumed, setAssumed] = useState<[string, string]>([a.candidates![0], b.candidates![0]]);
  const [picks, setPicks] = useState<Record<string, string>>({});
  const [active, setActive] = useState<string | null>("0-0");
  const [counts, setCounts] = useState<Record<string, Counts>>({});
  const [cer, setCer] = useState({ claim: "", evidence: "", reasoning: "" });

  const groups = gene.x_linked ? ["female", "male"] : ["all"];
  const [top, side] = useMemo(() => assumed.map((g) => g.split("/")), [assumed]);
  const cellKeys = side.flatMap((_, r) => top.map((__, c) => `${r}-${c}`));
  const genotypeAt = (key: string) => {
    const [r, c] = key.split("-").map(Number);
    return combine(gene, top[c], side[r]);
  };
  const choices = gene.pattern === "recessive_lethal" ? [...gene.phenotypes, DIES] : gene.phenotypes;
  const minChars = view.cer.min_chars;
  const cerDone = CER.every(({ key }) => cer[key].trim().length >= minChars);

  const sameSex = gene.x_linked && a.sex === b.sex;
  const ratioReady = groups.every((g) => Object.values(counts[g] ?? {}).some((n) => n > 0));
  const missing = [
    sameSex && "X-linked crosses need one female and one male",
    !ratioReady && (gene.x_linked ? "predict a ratio for both daughters and sons" : "predict the offspring ratio"),
    !hex && "choose a hex to settle",
    view.cer.mode === "mandatory" && !cerDone && `explain your thinking (${minChars}+ characters in each box)`,
  ].filter(Boolean) as string[];

  useEffect(() => {
    if (!hex && targets.length) onHex(targets[0]);
  }, [hex, targets, onHex]);

  function tally(next: Record<string, string>): Record<string, Counts> {
    const out: Record<string, Counts> = {};
    for (const [key, phenotype] of Object.entries(next)) {
      if (phenotype === DIES) continue;
      const group = gene.x_linked ? (sexOf(genotypeAt(key)) ?? "female") : "all";
      out[group] = { ...out[group], [phenotype]: (out[group]?.[phenotype] ?? 0) + 1 };
    }
    return out;
  }

  function choose(phenotype: string) {
    if (!active) return;
    const next = { ...picks, [active]: phenotype };
    setPicks(next);
    setCounts(tally(next));
    setActive(cellKeys.find((k) => !next[k]) ?? null);
  }

  function assume(i: 0 | 1, genotype: string) {
    setAssumed((prev) => (i === 0 ? [genotype, prev[1]] : [prev[0], genotype]));
    setPicks({});
    setCounts({});
    setActive("0-0");
  }

  function step(group: string, phenotype: string, delta: number) {
    setCounts((prev) => ({ ...prev, [group]: { ...prev[group], [phenotype]: Math.max(0, (prev[group]?.[phenotype] ?? 0) + delta) } }));
  }

  function submit() {
    const clean = (c: Counts = {}) => Object.fromEntries(Object.entries(c).filter(([, n]) => n > 0));
    const prediction: Record<string, unknown> = { assumed };
    if (gene.x_linked) prediction.by_sex = { female: clean(counts.female), male: clean(counts.male) };
    else prediction.phenotype_ratio = clean(counts.all);
    onBreed({ type: "breed", parent1: a.id, parent2: b.id, hex, prediction, ...(view.cer.mode !== "off" && { reasoning: cer }) });
  }

  const habitatName = (hexId: string) => view.habitats.find((h) => h.id === view.map.hexes.find((x) => x.id === hexId)?.terrain)?.name ?? hexId;

  return (
    <section className="panel lab">
      <div className="panel-head">
        <h2>🧬 Breeding lab · {gene.name}</h2>
        <button className="small ghost" onClick={onCancel}>
          Cancel
        </button>
      </div>

      {habitat && (
        <div className="lab-goal">
          <Critter phenotype={habitat.required_phenotype} size={52} highlight />
          <p>
            <strong>Goal:</strong> {habitat.name} only accepts <strong>{habitat.required_phenotype}</strong>. If the offspring looks different, it waits at your harbor instead.
          </p>
        </div>
      )}

      <div className="cross-row">
        {[a, b].map((p, i) => (
          <div key={p.id} className="cross-parent">
            <span className="cross-label">
              Parent {i + 1} {p.sex && <span className={`sex-badge inline ${p.sex}`}>{SEX[p.sex]}</span>}
            </span>
            <Critter phenotype={p.phenotype} size={96} highlight flip={i === 1} />
            <span className="colony-phenotype">{p.phenotype}</span>
          </div>
        ))}
        <span className="cross-x" aria-hidden>
          ×
        </span>
      </div>
      {sameSex && <p className="error">X-linked crosses need one female and one male. Pick a different pair.</p>}

      <ol className="lab-steps">
        <li>
          <h3>What genotypes do the parents have?</h3>
          <p className="muted">Same look can hide different alleles. Pick your best guess for each.</p>
          <div className="assume-row">
            {[a, b].map((p, i) => (
              <div key={p.id} className="assume">
                <span className="assume-label">Parent {i + 1}</span>
                <div className="chip-row">
                  {p.candidates!.map((g) => (
                    <button key={g} className={`geno-choice${assumed[i] === g ? " on" : ""}`} onClick={() => assume(i as 0 | 1, g)} aria-pressed={assumed[i] === g}>
                      <Genotype gene={gene} genotype={g} />
                    </button>
                  ))}
                  {p.candidates!.length === 1 && <span className="known">known</span>}
                </div>
              </div>
            ))}
          </div>
        </li>

        <li>
          <h3>Fill in the Punnett square</h3>
          <p className="muted">Each parent passes on one allele. Tap a box and choose what that offspring looks like.</p>
          <Punnett
            gene={gene}
            top={top}
            side={side}
            picks={picks}
            active={active}
            onActivate={setActive}
            topLabel={<span>Parent 1 gametes</span>}
            sideLabel={<span>Parent 2 gametes</span>}
          />
          {active && (
            <div className="cell-picker">
              <span>
                <Genotype gene={gene} genotype={genotypeAt(active)} size="sm" /> looks like:
              </span>
              <div className="chip-row">
                {choices.map((ph) => (
                  <button key={ph} className={`pheno-choice${picks[active] === ph ? " on" : ""}`} onClick={() => choose(ph)}>
                    <Critter phenotype={ph} size={44} />
                    <span>{ph === DIES ? "doesn't survive" : ph}</span>
                  </button>
                ))}
              </div>
            </div>
          )}
        </li>

        <li>
          <h3>Your predicted ratio{gene.x_linked ? " for daughters and sons" : ""}</h3>
          <p className="muted">Counted from your square. Adjust with − / + if you think differently.</p>
          {groups.map((group) => {
            const c = counts[group] ?? {};
            const nums = gene.phenotypes.map((ph) => c[ph] ?? 0);
            const reduced = reduceRatio(nums);
            return (
              <div key={group} className="ratio-group">
                <RatioBar
                  phenotypes={gene.phenotypes}
                  values={c}
                  label={group === "all" ? undefined : group === "female" ? "♀ daughters" : "♂ sons"}
                />
                <div className="steppers">
                  {gene.phenotypes.map((ph, i) => (
                    <div key={ph} className="stepper">
                      <span className="stepper-name">{ph}</span>
                      <button className="small ghost" onClick={() => step(group, ph, -1)} aria-label={`fewer ${ph}`}>
                        −
                      </button>
                      <strong>{nums[i]}</strong>
                      <button className="small ghost" onClick={() => step(group, ph, 1)} aria-label={`more ${ph}`}>
                        +
                      </button>
                    </div>
                  ))}
                </div>
                {nums.some((n) => n > 0) && (
                  <p className="ratio-text">
                    Ratio{" "}
                    {gene.phenotypes
                      .map((ph, i) => [ph, reduced[i]] as const)
                      .filter(([, n]) => n > 0)
                      .map(([ph, n]) => `${n} ${ph}`)
                      .join(" : ")}
                  </p>
                )}
              </div>
            );
          })}
        </li>

        <li>
          <h3>Where will the offspring settle?</h3>
          <p className="muted">Click a glowing hex on the map, or pick one here.</p>
          <div className="chip-row">
            {targets.length === 0 && <span className="error">No free {habitat?.name ?? ""} hex left for this trait.</span>}
            {targets.map((t) => (
              <button key={t} className={`hex-choice${hex === t ? " on" : ""}`} onClick={() => onHex(t)}>
                ⬢ {habitatName(t)} <span className="muted">{t}</span>
              </button>
            ))}
          </div>
        </li>

        {view.cer.mode !== "off" && (
        <li>
          <h3>
            Explain your thinking <span className={`bonus-chip${cerDone ? " on" : ""}`}>+{view.cer.bonus} supply</span>
          </h3>
          <p className="muted">
            {view.cer.mode === "mandatory" ? "Required." : "Optional."} Write at least {minChars} characters in each box
            {view.cer.mode === "mandatory" ? " to breed. You also earn the bonus." : " to earn the bonus."}
          </p>
          <div className="cer">
            {CER.map(({ key, label, prompt }) => {
              const n = cer[key].trim().length;
              return (
                <label key={key} className="cer-field">
                  <span className="cer-label">
                    {label}
                    <span className={`cer-meter${n >= minChars ? " done" : ""}`}>
                      <span style={{ width: `${Math.min(100, (n / minChars) * 100)}%` }} />
                    </span>
                  </span>
                  <textarea placeholder={prompt} value={cer[key]} onChange={(e) => setCer({ ...cer, [key]: e.target.value })} />
                </label>
              );
            })}
          </div>
        </li>
        )}
      </ol>

      <div className="lab-submit">
        {missing.length > 0 && <p className="muted">To breed: {missing.join(", ")}.</p>}
        <button className="big" disabled={missing.length > 0 || busy} onClick={submit}>
          {busy ? "Breeding…" : "🧬 Breed and settle"}
        </button>
      </div>
    </section>
  );
}
