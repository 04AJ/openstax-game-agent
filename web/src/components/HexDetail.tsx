import type { GameView } from "../types";
import { PATTERN_LABEL, resourceIcon, terrainOf } from "../traits";
import { harborOwner } from "./Board";
import Critter from "./Critter";
import { TerrainBadge } from "./TerrainIcon";

/** The card in the board's corner describing the hovered or clicked hex. */
export default function HexDetail({ view, hexId, isTarget }: { view: GameView; hexId: string; isTarget: boolean }) {
  const hex = view.map.hexes.find((h) => h.id === hexId);
  if (!hex) return null;
  const habitat = view.habitats.find((h) => h.id === hex.terrain);
  const colony = hex.colony ? view.colonies.find((c) => c.id === hex.colony) : undefined;
  const owner = harborOwner(view, hex.id);
  const t = terrainOf(view, hex.terrain);

  if (!habitat) {
    const here = owner ? view.colonies.filter((c) => c.owner === owner && !c.hex).length : 0;
    return (
      <div className="hex-detail">
        <div className="hex-detail-head">
          <TerrainBadge icon={t.icon} fill={t.fill} deep={t.deep} />
          <div>
            <strong>{owner ? (owner === "student" ? "Your harbor" : "Opponent's harbor") : "Landing"}</strong>
            <span className="muted">
              {owner ? `${here} colon${here === 1 ? "y" : "ies"} waiting to breed` : "Open shore. Nothing grows here."}
            </span>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className={`hex-detail${habitat.unlocked ? "" : " locked"}`}>
      <div className="hex-detail-head">
        <TerrainBadge icon={t.icon} fill={t.fill} deep={t.deep} />
        <div>
          <strong>{habitat.name}</strong>
          <span className="muted">
            Tier {habitat.tier} · {PATTERN_LABEL[view.genes[habitat.gene].pattern] ?? habitat.concept_name}
          </span>
        </div>
      </div>
      <p className="hex-desc">{habitat.description}</p>
      <div className="needs">
        <Critter phenotype={habitat.required_phenotype} size={64} highlight />
        <div>
          <span className="muted">Needs</span>
          <strong>{habitat.required_phenotype}</strong>
          <span className="muted">
            produces {resourceIcon(habitat.resource)} {habitat.resource}
          </span>
        </div>
      </div>
      {colony ? (
        <p className={`occupant ${colony.owner}`}>
          {colony.owner === "student" ? "Your" : "Opponent's"} colony
          {colony.producing ? " · producing" : ""}
          {colony.contested ? " · contested ⚔" : ""}
        </p>
      ) : !habitat.unlocked ? (
        <p className="occupant locked">🔒 Unlocks at tier {habitat.tier}</p>
      ) : isTarget ? (
        <p className="occupant open">Click to settle here</p>
      ) : (
        <p className="occupant open">Open for settlement</p>
      )}
    </div>
  );
}
