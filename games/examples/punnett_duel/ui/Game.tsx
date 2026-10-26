import { useState } from "react";
import type { GameProps } from "./bridge";

// Punnett Duel's UI: the crosses on the table, a probability picker, and the score.
// The play page around it shows the rival's explanations and their textbook citations.

interface Card {
  id: string;
  gene: string;
  parent1: string;
  parent2: string;
  phenotype: string;
}

export default function Game({ view, act, busy, error }: GameProps) {
  const [picked, setPicked] = useState<string | null>(null);
  const [answer, setAnswer] = useState<string | null>(null);
  const [cer, setCer] = useState({ claim: "", evidence: "", reasoning: "" });
  const state = view.state as { table: Card[]; left: number; candidates: string[]; species: { name: string } };
  const card = state.table.find((c) => c.id === picked) ?? null;
  const needCer = view.cer.mode === "mandatory";
  const cerDone = (["claim", "evidence", "reasoning"] as const).every((k) => cer[k].trim().length >= view.cer.min_chars);

  function submit() {
    if (!card || !answer) return;
    act({ type: "predict", challenge: card.id, answer, ...(view.cer.mode !== "off" && { reasoning: cer }) });
    setPicked(null);
    setAnswer(null);
    setCer({ claim: "", evidence: "", reasoning: "" });
  }

  return (
    <div style={{ padding: 16, display: "grid", gap: 14 }}>
      <header style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 8 }}>
        <strong>
          Round {Math.min(view.round, view.rounds)} of {view.rounds}
        </strong>
        <span>
          You {view.scores.student} · Rival {view.scores.opponent} · {state.left} crosses left
        </span>
      </header>
      {error && <p style={{ color: "#d64545", margin: 0 }}>{error}</p>}
      {view.over ? (
        <p>The game is over.</p>
      ) : (
        <>
          <section>
            <h3 style={{ margin: "0 0 8px" }}>Pick a {state.species.name} cross</h3>
            <div style={{ display: "grid", gap: 8, gridTemplateColumns: "repeat(auto-fill, minmax(200px, 1fr))" }}>
              {state.table.map((c) => (
                <button
                  key={c.id}
                  onClick={() => setPicked(c.id)}
                  style={{
                    textAlign: "left",
                    padding: 10,
                    borderRadius: 10,
                    border: `2px solid ${picked === c.id ? "#2f6fed" : "#ccc"}`,
                    background: "transparent",
                    color: "inherit",
                    cursor: "pointer",
                  }}
                >
                  <div style={{ fontWeight: 700 }}>{c.gene}</div>
                  <div>
                    {c.parent1} × {c.parent2}
                  </div>
                  <div style={{ opacity: 0.75 }}>How likely is {c.phenotype}?</div>
                </button>
              ))}
            </div>
          </section>
          {card && (
            <section style={{ display: "grid", gap: 8 }}>
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                {state.candidates.map((p) => (
                  <button key={p} onClick={() => setAnswer(p)} style={{ padding: "6px 14px", borderRadius: 999, border: "1.5px solid #2f6fed", background: answer === p ? "#2f6fed" : "transparent", color: answer === p ? "#fff" : "inherit", cursor: "pointer" }}>
                    {p}
                  </button>
                ))}
              </div>
              {view.cer.mode !== "off" && (
                <div style={{ display: "grid", gap: 6 }}>
                  <span style={{ opacity: 0.75 }}>
                    {needCer ? "Required" : "Optional"}: explain your thinking ({view.cer.min_chars}+ characters each, +{view.cer.bonus})
                  </span>
                  {(["claim", "evidence", "reasoning"] as const).map((k) => (
                    <textarea key={k} placeholder={k} value={cer[k]} onChange={(e) => setCer({ ...cer, [k]: e.target.value })} rows={2} />
                  ))}
                </div>
              )}
              <button onClick={submit} disabled={!answer || busy || (needCer && !cerDone)} style={{ justifySelf: "start", padding: "8px 18px", borderRadius: 999, border: "none", background: "#2f6fed", color: "#fff", fontWeight: 700, cursor: "pointer" }}>
                {busy ? "…" : "Predict"}
              </button>
            </section>
          )}
          <button onClick={() => act({ type: "pass" })} disabled={busy} style={{ justifySelf: "start", background: "transparent", border: "none", color: "#2f6fed", cursor: "pointer" }}>
            Pass this round
          </button>
        </>
      )}
    </div>
  );
}
