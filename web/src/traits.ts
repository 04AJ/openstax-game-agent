// Display helpers: how a phenotype looks on a shorehopper, and how alleles are drawn.
// Nothing here decides an answer; the server's adapters do that.

import type { GameView, GeneInfo } from "./types";

export type Part = "tail" | "body" | "ears" | "back" | "eye" | "whiskers";

export interface Look {
  coat: string;
  ears: "default" | "black" | "silver" | "speckled";
  eye: "default" | "red" | "white";
  tail: "medium" | "long" | "short";
  stripes: boolean;
  dots: boolean;
  whiskers: "straight" | "curly";
  health: "normal" | "healthy" | "sick";
  unborn: boolean;
}

export const DEFAULT_LOOK: Look = {
  coat: "#c99a6b",
  ears: "default",
  eye: "default",
  tail: "medium",
  stripes: false,
  dots: false,
  whiskers: "straight",
  health: "normal",
  unborn: false,
};

/** The look for one tracked phenotype, plus the body part that shows it. */
export function lookFor(phenotype: string): { look: Partial<Look>; focus: Part | null } {
  const p = phenotype.toLowerCase();
  if (p.includes("dies")) return { look: { unborn: true }, focus: null };
  if (p.includes("tail")) return { look: { tail: p.includes("short") ? "short" : "long" }, focus: "tail" };
  if (p.includes("coat")) {
    const coat = p.includes("black") ? "#2f2a28" : p.includes("white") ? "#f7f3ec" : p.includes("gray") ? "#8f8a86" : DEFAULT_LOOK.coat;
    return { look: { coat }, focus: "body" };
  }
  if (p.includes("ears")) {
    const ears = p.includes("speckled") ? "speckled" : p.includes("silver") ? "silver" : "black";
    return { look: { ears }, focus: "ears" };
  }
  if (p.includes("eyes")) return { look: { eye: p.includes("white") ? "white" : "red" }, focus: "eye" };
  if (p.includes("whiskers")) return { look: { whiskers: p.includes("curly") ? "curly" : "straight" }, focus: "whiskers" };
  if (p.includes("stripes") || p.includes("dots") || p.includes("plain")) {
    return { look: { stripes: p.includes("stripes"), dots: p.includes("dots") }, focus: "back" };
  }
  if (p.includes("wasting")) return { look: { health: "sick" }, focus: "body" };
  if (p.includes("unaffected")) return { look: { health: "healthy" }, focus: "body" };
  return { look: {}, focus: null };
}

// Allele colors: most dominant first, matching the "A/a" notation order.
const ALLELE_COLORS = ["#6d28d9", "#0d9488", "#c2410c", "#be185d"];

export function alleleColor(gene: GeneInfo, allele: string): string {
  if (allele === "Y") return "#64748b";
  const i = gene.alleles.indexOf(allele);
  return ALLELE_COLORS[i < 0 ? 3 : i % ALLELE_COLORS.length];
}

export function splitGenotype(genotype: string): string[] {
  return genotype.split("/");
}

/** Combine two gametes into the pack's genotype notation (most dominant first; Y last). */
export function combine(gene: GeneInfo, a: string, b: string): string {
  if (a === "Y") return `${b}/Y`;
  if (b === "Y") return `${a}/Y`;
  const ia = gene.alleles.indexOf(a);
  const ib = gene.alleles.indexOf(b);
  return ia <= ib ? `${a}/${b}` : `${b}/${a}`;
}

export function sexOf(genotype: string): "female" | "male" | null {
  return genotype.endsWith("/Y") ? "male" : null;
}

export const PATTERN_LABEL: Record<string, string> = {
  complete_dominance: "Dominant & recessive",
  incomplete_dominance: "Incomplete dominance",
  codominance: "Codominance",
  multiple_alleles: "Multiple alleles",
  x_linked: "X-linked",
  recessive_lethal: "Recessive lethal",
  dominant_lethal: "Dominant lethal",
};

// Terrain styling, keyed by habitat id with a generic fallback for other packs.
export const TERRAIN: Record<string, { fill: string; deep: string; icon: string }> = {
  "tall-grass": { fill: "#a3d977", deep: "#5f9e3a", icon: "grass" },
  "ash-dunes": { fill: "#cdbca8", deep: "#8c7a66", icon: "dunes" },
  "moon-marsh": { fill: "#9cc3e6", deep: "#4f7fb0", icon: "moon" },
  "reed-thicket": { fill: "#9fd3b4", deep: "#3f8f66", icon: "reeds" },
  "night-caves": { fill: "#8f86c9", deep: "#4c4390", icon: "cave" },
  "wind-cliffs": { fill: "#b7d4d8", deep: "#5d8a91", icon: "wind" },
  "old-grove": { fill: "#e3c27c", deep: "#9a7431", icon: "tree" },
  harbor: { fill: "#7c8ea3", deep: "#3e4f63", icon: "anchor" },
  landing: { fill: "#f4e7bf", deep: "#c8b27a", icon: "sand" },
};

export function terrainOf(view: GameView, terrain: string) {
  if (TERRAIN[terrain]) return TERRAIN[terrain];
  const i = view.habitats.findIndex((h) => h.id === terrain);
  const fallback = Object.values(TERRAIN);
  return fallback[(i < 0 ? 0 : i) % 7];
}

export const RESOURCE_ICON: Record<string, string> = {
  seeds: "🌾",
  salt: "🧂",
  reeds: "🎋",
  fiber: "🧵",
  crystal: "💎",
  feathers: "🪶",
  timber: "🪵",
};

export function resourceIcon(resource: string): string {
  return RESOURCE_ICON[resource] ?? "📦";
}

/** Greatest common divisor, for showing 2:2 as 1:1. */
export function reduceRatio(values: number[]): number[] {
  const gcd = (a: number, b: number): number => (b ? gcd(b, a % b) : a);
  const g = values.filter((v) => v > 0).reduce(gcd, 0) || 1;
  return values.map((v) => v / g);
}

/** Parse "3/4" or "1" into a number. */
export function fraction(value: string): number {
  const [n, d] = value.split("/").map(Number);
  return d ? n / d : n;
}
