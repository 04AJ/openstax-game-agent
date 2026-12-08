import { useEffect, useState } from "react";
import type { HowToPlayStep } from "../types";

/** A step-by-step "How to play" dialog: Back and Next, dots to jump, arrow keys, Escape to close. */
export function Walkthrough({ steps, onClose }: { steps: HowToPlayStep[]; onClose: () => void }) {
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
