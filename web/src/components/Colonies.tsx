import type { ColonyInfo, GameView } from "../types";
import { PATTERN_LABEL, resourceIcon } from "../traits";
import { Genotype } from "./Alleles";
import Critter from "./Critter";

interface Props {
  view: GameView;
  selected: string[];
  onToggle: (id: string) => void;
  onTestCross: (id: string) => void;
  busy: boolean;
}

const SEX = { female: "♀", male: "♂" } as const;

export default function Colonies({ view, selected, onToggle, onTestCross, busy }: Props) {
  const mine = view.colonies.filter((c) => c.owner === "student");
  const habitatAt = new Map(view.map.hexes.map((h) => [h.id, view.habitats.find((x) => x.id === h.terrain)]));
  const byGene = new Map<string, ColonyInfo[]>();
  for (const c of mine) byGene.set(c.gene, [...(byGene.get(c.gene) ?? []), c]);
  const pickedGene = view.colonies.find((c) => c.id === selected[0])?.gene ?? null;

  return (
    <section className="panel">
      <div className="panel-head">
        <h2>Your colonies</h2>
        <span className="muted">Tap two with the same trait to breed them</span>
      </div>
      {[...byGene.entries()].map(([geneId, colonies]) => {
        const gene = view.genes[geneId];
        const off = pickedGene !== null && pickedGene !== geneId;
        return (
          <div key={geneId} className={`gene-group${off ? " off" : ""}`}>
            <h3>
              {gene.name}
              <span className="pattern-chip">{PATTERN_LABEL[gene.pattern] ?? gene.pattern}</span>
            </h3>
            <ul className="colony-grid">
              {colonies.map((c) => {
                const habitat = c.hex ? habitatAt.get(c.hex) : undefined;
                const pick = selected.indexOf(c.id);
                const canTest =
                  gene.test_crossable && !c.genotype && c.sex !== "male" && view.supplies.student >= Number(view.rules.test_cross_cost);
                return (
                  <li key={c.id} className={`colony-card${pick >= 0 ? " picked" : ""}${c.producing ? " producing" : ""}`}>
                    <button className="colony-pick" disabled={view.over} onClick={() => onToggle(c.id)} aria-pressed={pick >= 0}>
                      {pick >= 0 && <span className="pick-badge">Parent {pick + 1}</span>}
                      {c.sex && <span className={`sex-badge ${c.sex}`}>{SEX[c.sex]}</span>}
                      <span className="critter-stage">
                        <Critter phenotype={c.phenotype} size={84} highlight />
                      </span>
                      <span className="colony-phenotype">{c.phenotype}</span>
                      <span className="colony-genotype">
                        {c.genotype ? (
                          <Genotype gene={gene} genotype={c.genotype} size="sm" />
                        ) : (
                          <span className="unknown" title="Genotype hidden: these are the possibilities">
                            ?{" "}
                            {c.candidates?.map((g, i) => (
                              <span key={g}>
                                {i > 0 && <span className="or">or</span>}
                                <Genotype gene={gene} genotype={g} size="sm" />
                              </span>
                            ))}
                          </span>
                        )}
                      </span>
                      <span className="colony-tags">
                        <span className="tag">{habitat ? `📍 ${habitat.name}` : "⚓ harbor"}</span>
                        {c.producing && habitat && <span className="tag good">{resourceIcon(habitat.resource)} producing</span>}
                        {c.contested && <span className="tag bad">⚔ contested</span>}
                        {c.origin === "trade" && <span className="tag">🤝 traded</span>}
                        {c.origin === "pool" && <span className="tag">✔ certified</span>}
                        {c.onset_turns !== null && (
                          <span className="tag">
                            ⏳ age {c.age}/{c.onset_turns}
                          </span>
                        )}
                      </span>
                    </button>
                    {canTest && (
                      <button className="small ghost test-btn" disabled={busy} onClick={() => onTestCross(c.id)} title="Cross with a homozygous recessive tester to reveal the genotype">
                        🔬 Test cross · {view.rules.test_cross_cost}
                      </button>
                    )}
                  </li>
                );
              })}
            </ul>
          </div>
        );
      })}
    </section>
  );
}
