import { useEffect, useId, useRef } from "react";
import type { ReactNode } from "react";
import {
  GENES,
  TRAITS,
  dominant,
  genotypeMatches,
  ruleLabel,
} from "./game/engine.ts";
import type { Genome, Target, Gene, Mutation } from "./game/engine.ts";

export function Icon({ name, size = 20 }: { name: string; size?: number }) {
  const paths: Record<string, ReactNode> = {
    leaf: (
      <>
        <path d="M20 4C9 3 3 7 5 15c7 5 15-1 15-11Z" />
        <path d="m4 21 11-11" />
      </>
    ),
    flask: (
      <>
        <path d="M9 3h6M10 3v6L4 19q-1 2 2 2h12q3 0 2-2L14 9V3M7 15h10" />
        <path d="m10 17 1 .1m4 1 1 .1" />
      </>
    ),
    book: (
      <>
        <path d="M12 5C9 3 5 3 3 4v15c3-1 6-1 9 1 3-2 6-2 9-1V4c-3-1-6-1-9 1Zm0 0v15" />
      </>
    ),
    chart: (
      <>
        <path d="M4 3v17h17M7 15l4-5 4 3 5-7" />
      </>
    ),
    settings: (
      <>
        <path d="M4 6h16M4 12h16M4 18h16" />
        <circle cx="8" cy="6" r="2" />
        <circle cx="16" cy="12" r="2" />
        <circle cx="10" cy="18" r="2" />
      </>
    ),
    sun: (
      <>
        <circle cx="12" cy="12" r="4" />
        <path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5" />
      </>
    ),
    snow: (
      <>
        <path d="M12 2v20M3.5 7l17 10m-17 0 17-10M9 4l3 3 3-3M9 20l3-3 3 3" />
      </>
    ),
    rain: (
      <>
        <path d="M6 14a4 4 0 1 1 1-8 6 6 0 0 1 11 1 3.5 3.5 0 0 1 0 7M7 17l-1 3m6-3-1 3m6-3-1 3" />
      </>
    ),
    wind: (
      <>
        <path d="M3 8h12c5 0 5-6 1-6M3 12h16c4 0 4 6 0 6M3 16h8c4 0 4 6 0 6" />
      </>
    ),
    fog: (
      <>
        <path d="M4 8h16M2 12h17M5 16h17M3 20h14" />
      </>
    ),
    home: (
      <>
        <path d="m3 11 9-8 9 8M5 10v11h14V10M10 21v-7h4v7" />
      </>
    ),
    arrow: (
      <>
        <path d="M4 12h15m-6-6 6 6-6 6" />
      </>
    ),
    check: <path d="m5 12 4 4L19 6" />,
    plus: <path d="M12 5v14M5 12h14" />,
    close: <path d="m6 6 12 12M6 18 18 6" />,
    refresh: (
      <>
        <path d="M20 8a8 8 0 1 0 0 8M20 3v5h-5" />
      </>
    ),
    download: (
      <>
        <path d="M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5" />
      </>
    ),
    clock: (
      <>
        <circle cx="12" cy="12" r="9" />
        <path d="M12 7v5l3 2" />
      </>
    ),
    heart: <path d="M12 20 4 12C-2 5 6-1 12 6c6-7 14-1 8 6Z" />,
    info: (
      <>
        <circle cx="12" cy="12" r="9" />
        <path d="M12 11v6m0-10v.1" />
      </>
    ),
    mouse: (
      <>
        <circle cx="7" cy="6" r="4" />
        <circle cx="17" cy="6" r="4" />
        <path d="M5 10c0-5 14-5 14 0v5q-7 12-14 0Z" />
        <path d="M9 12v.1m6-.1v.1m-4 3h2" />
      </>
    ),
  };
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {paths[name] ?? paths.leaf}
    </svg>
  );
}

export function MouseArt({
  genome,
  loci = 5,
  className = "",
  focusTrait,
}: {
  genome: Genome;
  loci?: number;
  className?: string;
  focusTrait?: Gene;
}) {
  const id = useId().replaceAll(":", "");
  const amber = dominant(genome, "A");
  const round = loci < 2 || dominant(genome, "B");
  const curled = loci < 3 || dominant(genome, "C");
  const spots = loci >= 4 && dominant(genome, "D");
  const darkPaws = loci >= 5 && dominant(genome, "E");
  const fur = amber ? "#b9916f" : "#b0b8bd";
  const light = amber ? "#e4c5a5" : "#d9dfe0";
  const traitViews: Record<Gene, string> = {
    A: "24 22 83 79",
    B: "19 7 95 47",
    C: "99 55 43 42",
    D: "31 30 82 66",
    E: "35 91 75 18",
  };
  const crop = focusTrait
    ? traitViews[focusTrait].split(" ").map(Number)
    : null;
  return (
    <svg
      className={`mouse-art ${className}`}
      viewBox={focusTrait ? traitViews[focusTrait] : "0 0 144 116"}
      role="img"
      aria-label={
        focusTrait
          ? `${TRAITS[focusTrait].name}: ${dominant(genome, focusTrait) ? TRAITS[focusTrait].dominant : TRAITS[focusTrait].recessive}`
          : `${amber ? "Amber" : "Silver"} meadow mouse`
      }
    >
      <defs>
        {crop && (
          <clipPath id={`${id}-trait`}>
            <rect x={crop[0]} y={crop[1]} width={crop[2]} height={crop[3]} />
          </clipPath>
        )}
        <linearGradient id={id} x1="0" y1="0" x2="0.9" y2="1">
          <stop stopColor={light} />
          <stop offset="1" stopColor={fur} />
        </linearGradient>
      </defs>
      <g clipPath={crop ? `url(#${id}-trait)` : undefined}>
        <ellipse cx="72" cy="102" rx="43" ry="5" fill="#315a43" opacity=".09" />
        <path
          d={
            curled
              ? "M105 83c26 4 34-12 23-19-12-8-21 10-9 14"
              : "M105 84c16 6 23 8 31 5"
          }
          stroke="#d4a8a1"
          strokeWidth="5"
          fill="none"
          strokeLinecap="round"
        />
        <ellipse cx="77" cy="79" rx="34" ry="24" fill={`url(#${id})`} />
        <ellipse cx="67" cy="89" rx="20" ry="14" fill={light} />
        {round ? (
          <>
            <ellipse
              cx="42"
              cy="34"
              rx="18"
              ry="21"
              fill={fur}
              transform="rotate(-22 42 34)"
            />
            <ellipse
              cx="88"
              cy="32"
              rx="18"
              ry="21"
              fill={fur}
              transform="rotate(20 88 32)"
            />
            <ellipse
              cx="42"
              cy="34"
              rx="12"
              ry="15"
              fill="#e6b4b0"
              transform="rotate(-22 42 34)"
            />
            <ellipse
              cx="88"
              cy="32"
              rx="12"
              ry="15"
              fill="#e6b4b0"
              transform="rotate(20 88 32)"
            />
          </>
        ) : (
          <>
            <path d="M27 16 61 40 37 52Z" fill={fur} />
            <path d="M106 13 72 40 97 50Z" fill={fur} />
            <path d="M33 23 52 39 38 43Z" fill="#e6b4b0" />
            <path d="M98 21 81 38 94 42Z" fill="#e6b4b0" />
          </>
        )}
        <ellipse cx="65" cy="60" rx="34" ry="31" fill={`url(#${id})`} />
        <ellipse cx="62" cy="73" rx="24" ry="16" fill={light} />
        {spots && (
          <g fill={amber ? "#987352" : "#899397"} opacity=".55">
            <ellipse cx="76" cy="39" rx="8" ry="5" />
            <ellipse cx="100" cy="76" rx="6" ry="9" />
            <ellipse cx="41" cy="47" rx="5" ry="7" />
          </g>
        )}
        <ellipse cx="49" cy="58" rx="4" ry="5.5" fill="#293b35" />
        <ellipse cx="79" cy="57" rx="4" ry="5.5" fill="#293b35" />
        <circle cx="50" cy="56" r="1.4" fill="white" />
        <circle cx="80" cy="55" r="1.4" fill="white" />
        <ellipse cx="41" cy="71" rx="6" ry="3" fill="#d98e8c" opacity=".4" />
        <ellipse cx="85" cy="70" rx="6" ry="3" fill="#d98e8c" opacity=".4" />
        <path d="M58 69q5-5 10 0l-5 4Z" fill="#b8797e" />
        <path
          d="M63 73v4m-5-1q5 5 10 0"
          fill="none"
          stroke="#70594f"
          strokeWidth="1.3"
          strokeLinecap="round"
        />
        <g
          stroke="#70594f"
          opacity=".65"
          strokeWidth="1.1"
          strokeLinecap="round"
        >
          <path d="m42 75-19-4m19 8-20 1m62-7 21-5m-20 9 20 1" />
        </g>
        <ellipse
          cx="52"
          cy="100"
          rx="10"
          ry="4"
          fill={darkPaws ? "#705a4b" : "#d4a8a1"}
        />
        <ellipse
          cx="91"
          cy="99"
          rx="10"
          ry="4"
          fill={darkPaws ? "#705a4b" : "#d4a8a1"}
        />
        <ellipse
          cx="52"
          cy="84"
          rx="5"
          ry="8"
          fill={light}
          transform="rotate(-18 52 84)"
        />
      </g>
    </svg>
  );
}

export function GeneChips({
  genome,
  loci,
  target,
  mutations = [],
}: {
  genome: Genome;
  loci: number;
  target?: Target;
  mutations?: Mutation[];
}) {
  return (
    <div className="gene-chips">
      {GENES.slice(0, loci).map((g) => (
        <span
          key={g}
          className={`gene-chip ${target && target[g] !== "any" && genotypeMatches(g, genome[g], target[g]) ? "matches" : ""} ${mutations.some((m) => m.gene === g) ? "mutated" : ""}`}
          title={`${TRAITS[g].name}: ${genome[g]} · ${TRAITS[g][dominant(genome, g) ? "dominant" : "recessive"]}. ${TRAITS[g].description}${mutations.find((m) => m.gene === g) ? ` Mutation at birth: ${mutations.find((m) => m.gene === g)!.from} → ${mutations.find((m) => m.gene === g)!.to}.` : ""}`}
        >
          <small>{TRAITS[g].shortName}</small>
          <strong>{genome[g]}</strong>
        </span>
      ))}
    </div>
  );
}
export function TargetChips({
  target,
  loci,
}: {
  target: Target;
  loci: number;
}) {
  return (
    <div className="target-chips">
      {GENES.slice(0, loci).map((g) => (
        <span
          key={g}
          className="target-chip"
          title={
            target[g] === "dominant"
              ? `${TRAITS[g].name}: ${g}${g} or ${g}${g.toLowerCase()}`
              : `${TRAITS[g].name}: ${ruleLabel(g, target[g])}`
          }
        >
          <small>{TRAITS[g].shortName}</small>
          <strong>{ruleLabel(g, target[g])}</strong>
        </span>
      ))}
    </div>
  );
}
export function Percent({ value }: { value: number }) {
  return (
    <>
      {value > 0 && value < 0.0001
        ? (value * 100).toExponential(2)
        : (value * 100).toLocaleString(undefined, {
            maximumFractionDigits: 2,
          })}
      %
    </>
  );
}
export function Modal({
  title,
  children,
  close,
  wide = false,
}: {
  title: string;
  children: ReactNode;
  close: () => void;
  wide?: boolean;
}) {
  const dialog = useRef<HTMLElement>(null);
  const closeRef = useRef(close);
  closeRef.current = close;
  useEffect(() => {
    const previousFocus =
      document.activeElement instanceof HTMLElement
        ? document.activeElement
        : null;
    const focusable = () =>
      [
        ...(dialog.current?.querySelectorAll<HTMLElement>(
          'button:not(:disabled), a[href], input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex="-1"])',
        ) ?? []),
      ].filter((el) => el.getClientRects().length > 0);
    focusable()[0]?.focus();
    const handleKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        event.stopImmediatePropagation();
        closeRef.current();
      }
      if (event.key !== "Tab") return;
      const items = focusable();
      if (!items.length) {
        event.preventDefault();
        dialog.current?.focus();
        return;
      }
      const first = items[0],
        last = items.at(-1)!;
      if (
        event.shiftKey &&
        (document.activeElement === first ||
          !dialog.current?.contains(document.activeElement))
      ) {
        event.preventDefault();
        last.focus();
      } else if (
        !event.shiftKey &&
        (document.activeElement === last ||
          !dialog.current?.contains(document.activeElement))
      ) {
        event.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", handleKey, true);
    return () => {
      document.removeEventListener("keydown", handleKey, true);
      previousFocus?.focus({ preventScroll: true });
    };
  }, []);
  return (
    <div className="modal-backdrop" onClick={close}>
      <section
        ref={dialog}
        tabIndex={-1}
        className={`modal ${wide ? "wide" : ""}`}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="modal-header">
          <h2>{title}</h2>
          <button
            className="icon-button"
            onClick={close}
            aria-label="Close dialog"
          >
            <Icon name="close" />
          </button>
        </div>
        {children}
      </section>
    </div>
  );
}
export function GeneDot({ gene }: { gene: Gene }) {
  return <span className={`gene-dot gene-${gene}`}>{gene}</span>;
}
