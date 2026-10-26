/** Small line icons for habitat terrain, drawn around (0, 0) in a 24-unit box. */
export default function TerrainIcon({ icon, color = "currentColor", scale = 1 }: { icon: string; color?: string; scale?: number }) {
  const common = { fill: "none", stroke: color, strokeWidth: 2, strokeLinecap: "round" as const, strokeLinejoin: "round" as const };
  return (
    <g transform={`scale(${scale})`} {...common} className="terrain-icon">
      {icon === "grass" && (
        <>
          <path d="M-7 8 Q-6 -2 -9 -8" />
          <path d="M-2 8 Q-2 -4 1 -10" />
          <path d="M3 8 Q4 -1 8 -6" />
          <path d="M8 8 Q8 2 11 -1" />
        </>
      )}
      {icon === "dunes" && (
        <>
          <path d="M-11 4 Q-5 -4 1 4" />
          <path d="M-2 8 Q4 0 11 8" />
          <circle cx="6" cy="-6" r="2.5" />
        </>
      )}
      {icon === "moon" && (
        <>
          <path d="M3 -9 A9 9 0 1 0 9 4 A7 7 0 1 1 3 -9 Z" fill={color} fillOpacity="0.25" />
          <path d="M-10 9 Q-6 6 -2 9 T6 9" />
        </>
      )}
      {icon === "reeds" && (
        <>
          <path d="M-6 9 V-4" />
          <path d="M0 9 V-8" />
          <path d="M6 9 V-2" />
          <ellipse cx="-6" cy="-6" rx="1.8" ry="3.5" fill={color} />
          <ellipse cx="0" cy="-10" rx="1.8" ry="3.5" fill={color} />
          <ellipse cx="6" cy="-4" rx="1.8" ry="3.5" fill={color} />
        </>
      )}
      {icon === "cave" && (
        <>
          <path d="M-11 9 Q-10 -9 0 -9 Q10 -9 11 9" />
          <path d="M-5 9 Q-5 0 0 0 Q5 0 5 9" fill={color} fillOpacity="0.35" />
        </>
      )}
      {icon === "wind" && (
        <>
          <path d="M-10 -4 H4 A3.5 3.5 0 1 0 0.5 -7.5" />
          <path d="M-10 1 H8 A3.5 3.5 0 1 1 4.5 4.5" />
          <path d="M-10 6 H-1" />
        </>
      )}
      {icon === "tree" && (
        <>
          <circle cx="0" cy="-3" r="7" fill={color} fillOpacity="0.25" />
          <path d="M0 10 V1 M0 4 L-3 1 M0 3 L3 0" />
        </>
      )}
      {icon === "anchor" && (
        <>
          <circle cx="0" cy="-8" r="2.5" />
          <path d="M0 -5.5 V9 M-5 -2 H5 M-9 3 Q-8 9 0 9 Q8 9 9 3" />
        </>
      )}
      {icon === "sand" && (
        <>
          <circle cx="-4" cy="2" r="1" fill={color} />
          <circle cx="3" cy="-2" r="1" fill={color} />
          <circle cx="5" cy="5" r="1" fill={color} />
        </>
      )}
      {icon === "lock" && (
        <>
          <rect x="-6" y="-2" width="12" height="10" rx="2" fill={color} fillOpacity="0.2" />
          <path d="M-3.5 -2 V-5 A3.5 3.5 0 0 1 3.5 -5 V-2" />
        </>
      )}
    </g>
  );
}

/** A standalone icon tile for use outside the board. */
export function TerrainBadge({ icon, fill, deep, size = 36 }: { icon: string; fill: string; deep: string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="-16 -16 32 32" className="terrain-badge" aria-hidden>
      <polygon points="0,-15 13,-7.5 13,7.5 0,15 -13,7.5 -13,-7.5" fill={fill} stroke={deep} strokeWidth="1.5" />
      <TerrainIcon icon={icon} color={deep} scale={0.75} />
    </svg>
  );
}
