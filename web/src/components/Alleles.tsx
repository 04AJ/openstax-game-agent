import type { GeneInfo } from "../types";
import { alleleColor, splitGenotype } from "../traits";

/** One allele as a colored chip; X-linked alleles are written X with a superscript. */
export function Allele({ gene, allele, size = "md" }: { gene: GeneInfo; allele: string; size?: "sm" | "md" | "lg" }) {
  const color = alleleColor(gene, allele);
  return (
    <span className={`allele ${size}`} style={{ "--allele": color } as React.CSSProperties}>
      {gene.x_linked && allele !== "Y" ? (
        <>
          X<sup>{allele}</sup>
        </>
      ) : (
        allele
      )}
    </span>
  );
}

/** A genotype like "L/l" as a pair of allele chips. */
export function Genotype({ gene, genotype, size = "md" }: { gene: GeneInfo; genotype: string; size?: "sm" | "md" | "lg" }) {
  return (
    <span className="genotype" title={genotype}>
      {splitGenotype(genotype).map((a, i) => (
        <Allele key={i} gene={gene} allele={a} size={size} />
      ))}
    </span>
  );
}
