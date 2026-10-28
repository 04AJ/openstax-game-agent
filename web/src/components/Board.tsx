import type { ColonyInfo, GameView, Hex, Side } from "../types";
import { resourceIcon, terrainOf } from "../traits";
import Critter from "./Critter";
import TerrainIcon from "./TerrainIcon";

const SIZE = 40;
const SQRT3 = Math.sqrt(3);

function center(hex: Hex): [number, number] {
  return [SIZE * SQRT3 * (hex.q + hex.r / 2), SIZE * 1.5 * hex.r];
}

function corners([x, y]: [number, number], size: number): string {
  return Array.from({ length: 6 }, (_, i) => {
    const angle = (Math.PI / 180) * (60 * i - 30);
    return `${(x + size * Math.cos(angle)).toFixed(2)},${(y + size * Math.sin(angle)).toFixed(2)}`;
  }).join(" ");
}

export function harborOwner(view: GameView, hexId: string): Side | undefined {
  return (Object.keys(view.map.harbors) as Side[]).find((side) => view.map.harbors[side] === hexId);
}

interface Props {
  view: GameView;
  targets: Set<string>;
  selectedHex: string | null;
  inspected: string | null;
  onSelect: (hexId: string) => void;
  onInspect: (hexId: string | null) => void;
}

export default function Board({ view, targets, selectedHex, inspected, onSelect, onInspect }: Props) {
  const colonies = new Map<string, ColonyInfo>(view.colonies.map((c) => [c.id, c]));
  const habitats = new Map(view.habitats.map((h) => [h.id, h]));
  const R = view.map.radius;
  const width = SIZE * SQRT3 * (2 * R + 1) + 40;
  const height = SIZE * (3 * R + 2) + 40;
  const atHarbor = (side: Side) => view.colonies.filter((c) => c.owner === side && !c.hex).length;
  const terrains = [...new Set(view.map.hexes.map((h) => h.terrain))];

  return (
    <svg
      className={`board${targets.size ? " choosing" : ""}`}
      viewBox={`${-width / 2} ${-height / 2} ${width} ${height}`}
      role="img"
      aria-label="Island map"
      onMouseLeave={() => onInspect(null)}
    >
      <defs>
        <pattern id="waves" width="40" height="16" patternUnits="userSpaceOnUse">
          <path d="M0 8 q10 -6 20 0 t20 0" fill="none" stroke="var(--wave)" strokeWidth="1.5" />
        </pattern>
        <pattern id="locked-hatch" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
          <rect width="8" height="8" fill="rgba(30,30,40,0.35)" />
          <line x1="0" y1="0" x2="0" y2="8" stroke="rgba(255,255,255,0.25)" strokeWidth="3" />
        </pattern>
        {terrains.map((t) => {
          const { fill, deep } = terrainOf(view, t);
          return (
            <linearGradient key={t} id={`terrain-${t}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={fill} />
              <stop offset="100%" stopColor={deep} stopOpacity="0.85" />
            </linearGradient>
          );
        })}
        <filter id="token-shadow" x="-30%" y="-30%" width="160%" height="160%">
          <feDropShadow dx="0" dy="2" stdDeviation="2" floodOpacity="0.3" />
        </filter>
      </defs>

      <rect x={-width / 2} y={-height / 2} width={width} height={height} className="ocean" />
      <rect x={-width / 2} y={-height / 2} width={width} height={height} fill="url(#waves)" />

      {/* beach: a slightly larger hex under every tile makes one island outline */}
      {view.map.hexes.map((hex) => (
        <polygon key={`beach-${hex.id}`} points={corners(center(hex), SIZE + 9)} className="beach" />
      ))}

      {view.map.hexes.map((hex) => {
        const c = center(hex);
        const habitat = habitats.get(hex.terrain);
        const terrain = terrainOf(view, hex.terrain);
        const colony = hex.colony ? colonies.get(hex.colony) : undefined;
        const isTarget = targets.has(hex.id);
        const locked = habitat ? !habitat.unlocked : false;
        const owner = harborOwner(view, hex.id);
        const classes = [
          "hex",
          isTarget && "target",
          selectedHex === hex.id && "selected",
          inspected === hex.id && "inspected",
          targets.size > 0 && !isTarget && "dimmed",
        ]
          .filter(Boolean)
          .join(" ");

        return (
          <g
            key={hex.id}
            className={classes}
            onMouseEnter={() => onInspect(hex.id)}
            onFocus={() => onInspect(hex.id)}
            onClick={() => (isTarget ? onSelect(hex.id) : onInspect(hex.id))}
            tabIndex={isTarget ? 0 : -1}
            onKeyDown={(e) => isTarget && (e.key === "Enter" || e.key === " ") && onSelect(hex.id)}
          >
            <polygon points={corners(c, SIZE - 1.5)} fill={`url(#terrain-${hex.terrain})`} className="tile" />
            {locked && <polygon points={corners(c, SIZE - 1.5)} fill="url(#locked-hatch)" pointerEvents="none" />}

            {!colony && (
              <g transform={`translate(${c[0]} ${c[1] - (owner ? 6 : 0)})`} opacity={locked ? 0.55 : 0.8} pointerEvents="none">
                <TerrainIcon icon={locked ? "lock" : terrain.icon} color={locked ? "#fff" : terrain.deep} scale={owner ? 1.1 : 1} />
              </g>
            )}

            {owner && (
              <g pointerEvents="none">
                <rect x={c[0] - 20} y={c[1] + 12} width="40" height="15" rx="7.5" className={`harbor-tag ${owner}`} />
                <text x={c[0]} y={c[1] + 23} textAnchor="middle" className="harbor-text">
                  {owner === "student" ? "YOU" : "RIVAL"} · {atHarbor(owner)}
                </text>
              </g>
            )}

            {isTarget && !colony && (
              <circle cx={c[0]} cy={c[1]} r={SIZE * 0.55} className="target-ring" pointerEvents="none" />
            )}

            {colony && (
              <g pointerEvents="none" filter="url(#token-shadow)">
                <circle
                  cx={c[0]}
                  cy={c[1]}
                  r={SIZE * 0.66}
                  className={`token ${colony.owner}${colony.contested ? " contested" : ""}${colony.producing ? " producing" : ""}`}
                />
                <g transform={`translate(${c[0] - 22} ${c[1] - 16})`}>
                  <Critter phenotype={colony.phenotype} size={44} flip={colony.owner === "opponent"} />
                </g>
                {colony.producing && habitat && (
                  <g className="produce-badge">
                    <circle cx={c[0] + SIZE * 0.5} cy={c[1] - SIZE * 0.5} r="10" />
                    <text x={c[0] + SIZE * 0.5} y={c[1] - SIZE * 0.5 + 4.5} textAnchor="middle" fontSize="12">
                      {resourceIcon(habitat.resource)}
                    </text>
                  </g>
                )}
                {colony.contested && (
                  <g className="contest-badge">
                    <circle cx={c[0] - SIZE * 0.5} cy={c[1] - SIZE * 0.5} r="10" />
                    <text x={c[0] - SIZE * 0.5} y={c[1] - SIZE * 0.5 + 4.5} textAnchor="middle" fontSize="12">
                      ⚔
                    </text>
                  </g>
                )}
              </g>
            )}
          </g>
        );
      })}
    </svg>
  );
}
