import type { ReactNode } from "react";
import type { GeneInfo, SquareCell } from "../types";
import { combine, sexOf } from "../traits";
import { Allele, Genotype } from "./Alleles";
import Critter from "./Critter";

export const DIES = "dies before birth";

interface Props {
  gene: GeneInfo;
  /** Parent 1's gametes, across the top. */
  top: string[];
  /** Parent 2's gametes, down the side. */
  side: string[];
  /** Result mode: the adapter's square. */
  cells?: SquareCell[][];
  /** Interactive mode: the phenotype the student chose for each cell, keyed "row-col". */
  picks?: Record<string, string>;
  active?: string | null;
  onActivate?: (key: string) => void;
  topLabel?: ReactNode;
  sideLabel?: ReactNode;
  compact?: boolean;
}

const SEX = { female: "♀", male: "♂" } as const;

/** A Punnett square: parent 1's gametes across the top, parent 2's down the side. */
export default function Punnett({ gene, top, side, cells, picks, active, onActivate, topLabel, sideLabel, compact }: Props) {
  const interactive = !!onActivate;
  return (
    <div className={`punnett-wrap${compact ? " compact" : ""}`}>
      {topLabel && <div className="punnett-top-label">{topLabel}</div>}
      <div className="punnett-body">
        {sideLabel && <div className="punnett-side-label">{sideLabel}</div>}
        <table className="punnett">
          <thead>
            <tr>
              <th className="corner">×</th>
              {top.map((g, i) => (
                <th key={i} className="gamete">
                  <Allele gene={gene} allele={g} size={compact ? "sm" : "lg"} />
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {side.map((g, r) => (
              <tr key={r}>
                <th className="gamete">
                  <Allele gene={gene} allele={g} size={compact ? "sm" : "lg"} />
                </th>
                {top.map((t, c) => {
                  const key = `${r}-${c}`;
                  const result = cells?.[r]?.[c];
                  const genotype = result?.genotype ?? combine(gene, t, g);
                  const sex = result ? result.sex : gene.x_linked ? (sexOf(genotype) ?? "female") : null;
                  const phenotype = result ? (result.viable ? result.phenotype : DIES) : picks?.[key];
                  const lethal = phenotype === DIES;
                  const content = (
                    <>
                      <span className="cell-genotype">
                        <Genotype gene={gene} genotype={genotype} size="sm" />
                        {sex && <span className={`cell-sex ${sex}`}>{SEX[sex]}</span>}
                      </span>
                      {phenotype ? (
                        <>
                          <Critter phenotype={phenotype} size={compact ? 40 : 56} highlight={!compact} />
                          <span className="cell-phenotype">{lethal ? "dies" : phenotype}</span>
                        </>
                      ) : (
                        <span className="cell-empty">{interactive ? "tap to choose" : "?"}</span>
                      )}
                    </>
                  );
                  return (
                    <td key={c} className={`${lethal ? "lethal" : ""}${active === key ? " active" : ""}${phenotype ? " filled" : ""}`}>
                      {interactive ? (
                        <button className="cell-inner cell-btn" onClick={() => onActivate!(key)} aria-label={`Cell ${genotype}`}>
                          {content}
                        </button>
                      ) : (
                        <div className="cell-inner">{content}</div>
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
