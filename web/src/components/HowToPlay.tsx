import { type ReactNode, useEffect, useState } from "react";
import Critter from "./Critter";

export interface WalkthroughStep {
  title: string;
  body: string;
  art?: ReactNode;
}

/** Founders' own illustrated steps. Every other engine's come from its manifest (core/instructions.py). */
const STEPS: WalkthroughStep[] = [
  {
    title: "Settle the island",
    body: "You and an AI rival each start with a few shorehopper colonies. Each habitat only accepts one look. Tall Grass, for example, only takes short tails. A settled colony that fits its habitat produces supplies every round.",
    art: (
      <div className="howto-art">
        <Critter phenotype="short tail" size={110} highlight />
        <span className="howto-caption">Tall Grass needs a short tail</span>
      </div>
    ),
  },
  {
    title: "Pick two parents",
    body: "To expand, breed two of your colonies with the same trait. Animals that look alike can still carry different alleles, so first guess each parent's genotype. A test cross can reveal hidden alleles.",
    art: (
      <div className="howto-art row">
        <Critter phenotype="long tail" size={90} highlight />
        <span className="cross-x">×</span>
        <Critter phenotype="long tail" size={90} highlight flip />
      </div>
    ),
  },
  {
    title: "Predict with a Punnett square",
    body: "Each parent passes on one allele. Fill in every box of the Punnett square with the look that offspring would have. The game counts your boxes into a predicted ratio, such as 3 long : 1 short.",
    art: (
      <div className="howto-art grid">
        <Critter phenotype="long tail" size={56} />
        <Critter phenotype="long tail" size={56} />
        <Critter phenotype="long tail" size={56} />
        <Critter phenotype="short tail" size={56} highlight />
      </div>
    ),
  },
  {
    title: "Breed, then learn from the rival",
    body: "If your prediction is right, you earn bonus supplies. If it's wrong, your rival gets paid and contests the settlement. Either way, the rival explains the real cross and cites the textbook. Write a claim, evidence, and reasoning to earn +1 more. Highest score after 16 rounds wins.",
    art: (
      <div className="howto-art">
        <div className="baby-pop">
          <Critter phenotype="short tail" size={110} highlight />
        </div>
        <span className="howto-caption">🎉 Correct prediction! +2</span>
      </div>
    ),
  },
];

export default function HowToPlay({ onClose }: { onClose: () => void }) {
  return <Walkthrough steps={STEPS} onClose={onClose} />;
}

/** A step-by-step "How to play" dialog: Back and Next, dots to jump, arrow keys, Escape to close. */
export function Walkthrough({ steps, onClose }: { steps: WalkthroughStep[]; onClose: () => void }) {
  const [i, setI] = useState(0);
  const step = steps[Math.min(i, steps.length - 1)];
  const last = i >= steps.length - 1;

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      if (e.key === "ArrowRight") setI((n) => Math.min(steps.length - 1, n + 1));
      if (e.key === "ArrowLeft") setI((n) => Math.max(0, n - 1));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose, steps.length]);

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal howto" role="dialog" aria-modal="true" aria-label="How to play" onClick={(e) => e.stopPropagation()}>
        <span className="muted small-text">
          How to play · {i + 1} of {steps.length}
        </span>
        <div key={i} className="howto-step">
          {step.art}
          <h2>{step.title}</h2>
          <p>{step.body}</p>
        </div>
        <div className="dots">
          {steps.map((_, n) => (
            <button key={n} className={`dot-btn${n === i ? " on" : ""}`} onClick={() => setI(n)} aria-label={`Step ${n + 1}`} />
          ))}
        </div>
        <div className="modal-actions">
          {i > 0 && (
            <button className="ghost" onClick={() => setI(i - 1)}>
              ← Back
            </button>
          )}
          <button className="big" onClick={() => (last ? onClose() : setI(i + 1))} autoFocus>
            {last ? "Start playing" : "Next →"}
          </button>
        </div>
      </div>
    </div>
  );
}
