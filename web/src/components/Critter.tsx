import { useId } from "react";
import { DEFAULT_LOOK, lookFor, type Look, type Part } from "../traits";

interface Props {
  /** The phenotype to draw; the tracked trait is drawn, every other trait stays default. */
  phenotype?: string;
  size?: number;
  /** Glow the body part that shows the tracked trait. */
  highlight?: boolean;
  /** Mirror so two parents can face each other. */
  flip?: boolean;
  className?: string;
  title?: string;
}

const OUTLINE = "#3b2a1e";
const SKIN = "#e0a096";

const FOCUS: Record<Part, [number, number, number]> = {
  tail: [12, 44, 16],
  body: [54, 52, 30],
  ears: [84, 24, 13],
  back: [54, 40, 22],
  eye: [92, 39, 8],
  whiskers: [111, 49, 11],
};

const EAR_FILL = { black: "#1f1b1a", silver: "#c6cfd8", speckled: "#26201f" } as const;

/** A shorehopper drawn with one phenotype showing. */
export default function Critter({ phenotype = "", size = 72, highlight = false, flip = false, className, title }: Props) {
  const uid = useId().replace(/:/g, "");
  const { look: partial, focus } = lookFor(phenotype);
  const look: Look = { ...DEFAULT_LOOK, ...partial };
  const sick = look.health === "sick";
  const coat = sick && look.coat === DEFAULT_LOOK.coat ? "#b3ab8f" : look.coat;
  const earFill = look.ears === "default" ? coat : EAR_FILL[look.ears];
  const markColor = coat === "#2f2a28" ? "#f2e8dc" : "#4a3426";

  return (
    <svg
      className={`critter${look.unborn ? " unborn" : ""}${className ? ` ${className}` : ""}`}
      viewBox="0 0 120 84"
      width={size}
      height={(size * 84) / 120}
      role="img"
      aria-label={title ?? (phenotype ? `shorehopper with ${phenotype}` : "shorehopper")}
    >
      <title>{title ?? phenotype}</title>
      <defs>
        <clipPath id={`body-${uid}`}>
          <ellipse cx="54" cy="52" rx="31" ry="21" />
        </clipPath>
        <pattern id={`speckle-${uid}`} width="5" height="5" patternUnits="userSpaceOnUse">
          <rect width="5" height="5" fill={EAR_FILL.speckled} />
          <circle cx="1.5" cy="1.5" r="1.1" fill="#dfe6ee" />
          <circle cx="4" cy="3.8" r="0.9" fill="#dfe6ee" />
        </pattern>
      </defs>

      <g transform={flip ? "translate(120 0) scale(-1 1)" : undefined}>
        <ellipse cx="56" cy="77" rx="32" ry="4" fill="rgba(0,0,0,0.13)" />
        {highlight && focus && (
          <circle className="focus-glow" cx={FOCUS[focus][0]} cy={FOCUS[focus][1]} r={FOCUS[focus][2]} />
        )}

        <g
          stroke={OUTLINE}
          strokeWidth="1.6"
          strokeLinejoin="round"
          strokeLinecap="round"
          strokeDasharray={look.unborn ? "3 3" : undefined}
          transform={sick ? "translate(0 2)" : undefined}
        >
          {/* tail */}
          {look.tail === "long" && <path d="M25 56 C 9 59, 2 48, 5 37 C 7 29, 15 28, 16 35" fill="none" stroke={SKIN} strokeWidth="4" />}
          {look.tail === "medium" && <path d="M25 56 C 14 60, 8 55, 9 47" fill="none" stroke={SKIN} strokeWidth="3.6" />}
          {look.tail === "short" && <path d="M25 57 Q 19 59 17 55" fill="none" stroke={SKIN} strokeWidth="5" />}

          {/* back ear */}
          <ellipse cx="77" cy="27" rx="6" ry="9" transform="rotate(-20 77 27)" fill={look.ears === "speckled" ? `url(#speckle-${uid})` : earFill} />

          {/* body */}
          <ellipse cx="54" cy="52" rx="31" ry="21" fill={coat} />
          <g clipPath={`url(#body-${uid})`} stroke="none" fill={markColor} opacity="0.8">
            {look.stripes &&
              [37, 49, 61, 73].map((x) => <path key={x} d={`M${x} 29 q 5 9 0 19`} fill="none" stroke={markColor} strokeWidth="4.5" />)}
            {look.dots &&
              [
                [34, 44],
                [45, 37],
                [56, 41],
                [67, 36],
                [50, 50],
                [63, 48],
                [76, 43],
              ].map(([x, y]) => <circle key={`${x}-${y}`} cx={x} cy={y} r="2.9" />)}
          </g>

          {/* feet */}
          <ellipse cx="40" cy="72" rx="7" ry="3.5" fill={SKIN} />
          <ellipse cx="68" cy="72" rx="7" ry="3.5" fill={SKIN} />

          {/* head */}
          <circle cx="86" cy="42" r="15" fill={coat} />
          <ellipse cx="99" cy="47" rx="8" ry="6" fill={coat} />

          {/* front ear */}
          <ellipse cx="87" cy="24" rx="7" ry="10.5" transform="rotate(12 87 24)" fill={look.ears === "speckled" ? `url(#speckle-${uid})` : earFill} />
          {look.ears === "default" && <ellipse cx="87" cy="25" rx="3.8" ry="6.8" transform="rotate(12 87 25)" fill="#f2a8a8" stroke="none" />}
          {look.ears === "silver" && <ellipse cx="85" cy="21" rx="2" ry="4.5" transform="rotate(12 85 21)" fill="#ffffff" stroke="none" opacity="0.8" />}
        </g>

        {/* face (no dashed outline) */}
        <g transform={sick ? "translate(0 2)" : undefined} opacity={look.unborn ? 0.6 : 1}>
          <circle cx="95" cy="51" r="3" fill="#f4a6a6" opacity="0.55" />
          {sick ? (
            <path d="M88.5 39.5 q3.5 2.6 7 0" fill="none" stroke={OUTLINE} strokeWidth="1.6" strokeLinecap="round" />
          ) : look.eye === "white" ? (
            <>
              <circle cx="92" cy="39" r="3.8" fill="#ffffff" stroke="#6b7280" strokeWidth="1.2" />
              <circle cx="92.6" cy="39" r="1.2" fill="#d1a3a3" />
            </>
          ) : (
            <>
              <circle cx="92" cy="39" r="3.8" fill={look.eye === "red" ? "#e03131" : "#2b1d14"} />
              <circle cx="93.3" cy="37.6" r="1.2" fill="#ffffff" />
            </>
          )}
          <circle cx="106.2" cy="45.6" r="2.6" fill="#e8868a" stroke={OUTLINE} strokeWidth="1" />
          <g fill="none" stroke={OUTLINE} strokeWidth="1" strokeLinecap="round" opacity="0.85">
            {look.whiskers === "straight" ? (
              <>
                <path d="M103 47 L118 43" />
                <path d="M103 49 L119 49" />
                <path d="M103 51 L117 55" />
              </>
            ) : (
              <>
                <path d="M103 47 q3 -6 6 -2 q3 4 5 -1 q2 -4 4 -1" />
                <path d="M103 49 q3 -4 5 0 q3 4 5 0 q2 -3 5 0" />
                <path d="M103 51 q2 3 5 1 q3 -2 4 2 q1 3 5 2" />
              </>
            )}
          </g>
        </g>

        {sick && <path d="M78 10 q3 -3 6 0 t6 0 t6 0" fill="none" stroke="#6b9e45" strokeWidth="2" strokeLinecap="round" />}
        {look.health === "healthy" && (
          <g fill="#f5b700">
            <path d="M104 14 l1.6 4 4 1.6 -4 1.6 -1.6 4 -1.6 -4 -4 -1.6 4 -1.6z" />
            <path d="M70 12 l1.1 2.8 2.8 1.1 -2.8 1.1 -1.1 2.8 -1.1 -2.8 -2.8 -1.1 2.8 -1.1z" />
          </g>
        )}
        {look.unborn && (
          <g>
            <circle cx="56" cy="46" r="14" fill="#fff1f1" stroke="#d63d3d" strokeWidth="2.5" />
            <path d="M50 40 l12 12 M62 40 l-12 12" stroke="#d63d3d" strokeWidth="3" strokeLinecap="round" />
          </g>
        )}
      </g>
    </svg>
  );
}
