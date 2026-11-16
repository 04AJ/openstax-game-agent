import type { GameView } from "../types";
import { PATTERN_LABEL, resourceIcon, terrainOf } from "../traits";
import Critter from "./Critter";
import { TerrainBadge } from "./TerrainIcon";

/** Every habitat as a card: what it needs, what it produces, who holds it. */
export default function HabitatGuide({ view, focusGene }: { view: GameView; focusGene: string | null }) {
  const held = (habitatId: string, side: "student" | "opponent") =>
    view.colonies.filter((c) => c.owner === side && c.hex && view.map.hexes.find((h) => h.id === c.hex)?.terrain === habitatId).length;

  return (
    <section className="panel">
      <div className="panel-head">
        <h2>Habitats</h2>
        <span className="muted">Each habitat only accepts one look</span>
      </div>
      <ul className="habitat-grid">
        {view.habitats.map((h) => {
          const t = terrainOf(view, h.id);
          const mine = held(h.id, "student");
          const theirs = held(h.id, "opponent");
          const classes = ["habitat-card", !h.unlocked && "locked", focusGene === h.gene && "focus"].filter(Boolean).join(" ");
          return (
            <li key={h.id} className={classes} style={{ "--terrain": t.fill, "--terrain-deep": t.deep } as React.CSSProperties}>
              <div className="habitat-top">
                <TerrainBadge icon={h.unlocked ? t.icon : "lock"} fill={t.fill} deep={t.deep} size={30} />
                <div>
                  <strong>{h.name}</strong>
                  <span className="muted">{PATTERN_LABEL[view.genes[h.gene].pattern] ?? h.concept_name}</span>
                </div>
                <span className="tier-pill">T{h.tier}</span>
              </div>
              <div className="habitat-needs">
                <Critter phenotype={h.required_phenotype} size={58} highlight={h.unlocked} />
                <div>
                  <span className="muted">needs</span>
                  <strong>{h.required_phenotype}</strong>
                </div>
              </div>
              <div className="habitat-foot">
                <span title={`produces ${h.resource}`}>
                  {resourceIcon(h.resource)} {h.resource}
                </span>
                <span className="holders">
                  {mine > 0 && <span className="dot student">{mine}</span>}
                  {theirs > 0 && <span className="dot opponent">{theirs}</span>}
                </span>
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
