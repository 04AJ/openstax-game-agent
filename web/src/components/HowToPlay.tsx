import { type ReactNode, useEffect, useState } from "react";
import Critter from "./Critter";

export interface WalkthroughStep {
  title: string;
  body: string;
  art?: ReactNode;
}

/**
 * Founders' own illustrated startup steps: the goal, then the controls (the same short format as
 * every engine's how_to_play; core/instructions.py). The rest comes as tips while playing
 * (components/Tips.tsx, from Founders' manifest in games/builtins.py).
 */
const STEPS: WalkthroughStep[] = [
  {
    title: "Your goal",
    body: "Settle the island with colonies that fit their habitats, and outscore your rival.",
    art: (
      <div className="howto-art">
        <Critter phenotype="short tail" size={110} highlight />
        <span className="howto-caption">Tall Grass needs a short tail</span>
      </div>
    ),
  },
  {
    title: "Pick two parents",
    body: "Click two of your colonies with the same trait to open the breeding lab.",
    art: (
      <div className="howto-art row">
        <Critter phenotype="long tail" size={90} highlight />
        <span className="cross-x">×</span>
        <Critter phenotype="long tail" size={90} highlight flip />
      </div>
    ),
  },
  {
    title: "Fill in the Punnett square",
    body: "Guess each parent's genotype, tap each box to choose its look, then click Breed and settle.",
    art: (
      <div className="howto-art grid">
        <Critter phenotype="long tail" size={56} />
        <Critter phenotype="long tail" size={56} />
        <Critter phenotype="long tail" size={56} />
        <Critter phenotype="short tail" size={56} highlight />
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
          {i > 0 ? (
            <button className="ghost" onClick={() => setI(i - 1)}>
              ← Back
            </button>
          ) : (
            !last && (
              <button className="ghost" onClick={onClose}>
                Skip
              </button>
            )
          )}
          <button className="big" onClick={() => (last ? onClose() : setI(i + 1))} autoFocus>
            {last ? "Start playing" : "Next →"}
          </button>
        </div>
      </div>
    </div>
  );
}
