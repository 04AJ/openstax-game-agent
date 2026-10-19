import type { GeneInfo } from "../types";
import { fraction } from "../traits";
import RatioBar, { percent } from "./RatioBar";

type Dist = Record<string, Record<string, string>>;

const GROUP_LABEL: Record<string, string | undefined> = { all: undefined, female: "♀ daughters", male: "♂ sons" };

function numbers(d: Record<string, string> = {}): Record<string, number> {
  return Object.fromEntries(Object.entries(d).map(([k, v]) => [k, fraction(v)]));
}

/** Predicted vs actual offspring, one pair of bars per group (all, or each sex). */
export function PredictionCompare({ gene, predicted, actual }: { gene: GeneInfo; predicted: Dist; actual: Dist }) {
  const groups = Object.keys(actual);
  return (
    <div className="compare">
      {groups.map((g) => (
        <div key={g} className="compare-group">
          {GROUP_LABEL[g] && <span className="compare-group-label">{GROUP_LABEL[g]}</span>}
          <RatioBar phenotypes={gene.phenotypes} values={numbers(predicted[g])} label="You predicted" format={percent} />
          <RatioBar phenotypes={gene.phenotypes} values={numbers(actual[g])} label="Actual odds" format={percent} />
        </div>
      ))}
    </div>
  );
}

/** The two skills a prediction is scored on. */
export function SkillChecks({ evaluation }: { evaluation: { inference_correct: boolean; punnett_correct: boolean } }) {
  return (
    <div className="skill-checks">
      <span className={`skill ${evaluation.inference_correct ? "good" : "bad"}`}>
        {evaluation.inference_correct ? "✓" : "✗"} Parent genotypes
      </span>
      <span className={`skill ${evaluation.punnett_correct ? "good" : "bad"}`}>
        {evaluation.punnett_correct ? "✓" : "✗"} Punnett square math
      </span>
    </div>
  );
}
