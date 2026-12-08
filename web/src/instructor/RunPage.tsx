import { Fragment, useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api";
import type { LibraryEntry, LibraryKind, RecordedRequest, Ref, Run, RunStage } from "../types";
import { EnginePanel, PackPanel } from "./DraftPanels";
import { ProblemBanner, StatusBadge, estimatedCost, formatDate, generation, runKindLabel, useAction } from "./common";

const STAGE_LABELS: Record<string, string> = {
  extract: "Extract the section",
  concepts: "Map its concepts",
  adapters: "Write and check adapters for its calculations",
  design: "Design the game",
  "screen-design": "Design its screen",
  engine: "Write and check the new engine",
  pack: "Build the pack",
  save: "Save drafts to the library",
};

const OUTPUT_KINDS: [keyof Run["report"]["outputs"], LibraryKind][] = [
  ["engine", "engines"],
  ["pack", "packs"],
  ["settings", "settings"],
  ["game", "games"],
];

/**
 * /instructor/runs/:runId: one run, followed live, with its report, drafts, preview, and approval.
 * Every library version has a run (core/runs.py), so the Library links each name here. A run that
 * made a game lists the engine, pack, and settings it pins too, wherever they came from, so
 * Approve all makes the game playable.
 */
export default function RunPage() {
  const { runId = "" } = useParams();
  const navigate = useNavigate();
  const [run, setRun] = useState<Run | null>(null);
  const [parts, setParts] = useState<{ kind: LibraryKind; entry: LibraryEntry }[]>([]);
  const [opened, setOpened] = useState<LibraryKind | null>(null); // the Engine or Pack row whose panel is open
  const [, loadProblem, load] = useAction();
  const [approving, approveProblem, runApprove, clearApprove] = useAction();

  const refresh = useCallback(async () => {
    const next = await api.instructor.run(runId);
    setRun(next);
    const game = next.report.outputs.game;
    if (next.status === "succeeded" && game) {
      const detail = await api.library.version("games", game.id, game.version!);
      const p = detail.parts!;
      setParts([
        { kind: "engines", entry: p.engine },
        { kind: "packs", entry: p.pack },
        { kind: "settings", entry: p.settings },
        { kind: "games", entry: detail.entry },
      ]);
    } else if (next.status === "succeeded") {
      const made = OUTPUT_KINDS.filter(([key]) => next.report.outputs[key]).map(([key, kind]) => [kind, next.report.outputs[key] as Ref] as const);
      setParts(await Promise.all(made.map(async ([kind, ref]) => ({ kind, entry: (await api.library.version(kind, ref.id, ref.version!)).entry }))));
    }
    return next;
  }, [runId]);

  useEffect(() => {
    let timer = 0;
    let stop = false;
    async function poll() {
      let next: Run | null = null;
      await load(async () => {
        next = await refresh();
      });
      if (!stop && next && ((next as Run).status === "queued" || (next as Run).status === "running")) timer = window.setTimeout(poll, 2000);
    }
    poll();
    return () => {
      stop = true;
      window.clearTimeout(timer);
    };
  }, [refresh]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!run) {
    return <section className="panel">{loadProblem ? <ProblemBanner problem={loadProblem} /> : <div className="spinner" />}</section>;
  }

  const request = generation(run);
  const recorded = run.request as RecordedRequest;
  const done = run.status === "succeeded" || run.status === "failed";
  const usage = run.report.stages.reduce<Record<string, number>>((sum, s) => {
    for (const [k, v] of Object.entries(s.usage)) sum[k] = (sum[k] ?? 0) + v;
    return sum;
  }, {});
  const drafts = parts.filter((p) => p.entry.status === "draft");
  const settingsPart = parts.find((p) => p.kind === "settings")?.entry;
  const gamePart = parts.find((p) => p.kind === "games")?.entry;
  const opens = (kind: LibraryKind) => kind === "engines" || kind === "packs";
  const adapters = run.report.stages.some((s) => s.name === "adapters") || run.stage === "adapters" ? ["adapters"] : [];
  const planned = request ? ["extract", "concepts", ...adapters, ...("new" in request.engine ? ["design", ...(request.engine.new.brief?.screen ? [] : ["screen-design"]), "engine"] : []), "pack", "save"] : [];

  function approveAll() {
    runApprove(async () => {
      for (const p of drafts) await api.library.approve(p.kind, p.entry.id, p.entry.version); // engine, pack, settings, then game
      await refresh();
    });
  }

  return (
    <div className="run-page">
      <section className="panel">
        <div className="panel-head">
          <h2>{run.request.title}</h2>
          <span className="tag cited">{runKindLabel(run.kind)}</span>
          <StatusBadge status={run.status} />
        </div>
        {request ? (
          <p className="muted">
            §{request.section} · {"existing" in request.engine ? `engine ${request.engine.existing}` : `new engine "${request.engine.new.name}"`} · settings{" "}
            {request.settings?.id ?? "default"} · game id <code>{request.game_id}</code> · started {formatDate(run.created)} · run <code>{run.id}</code>
          </p>
        ) : (
          <p className="muted">
            {describeRecorded(run.kind, recorded)} · saved {formatDate(run.created)} · run <code>{run.id}</code>
          </p>
        )}
        {run.error && <p className="error">{run.error}</p>}
        {!done && <p className="muted">This page updates by itself. Claude's steps take a few minutes each.</p>}
        <div className="row">
          {request && <Link to={`/instructor/generate?from=${run.id}`}>Duplicate and edit</Link>}
          {Object.keys(usage).length > 0 && (
            <span className="muted small-text">
              Tokens: {Object.entries(usage)
                .map(([k, v]) => `${k.replace(/_/g, " ")} ${v.toLocaleString()}`)
                .join(" · ")}{" "}
              · about ${estimatedCost(usage).toFixed(2)}
            </span>
          )}
        </div>
      </section>

      {request && (
        <section className="panel">
          <h2>Stages</h2>
          <ol className="stage-list">
            {planned.map((name) => {
              const stage = run.report.stages.find((s) => s.name === name);
              const active = !done && run.stage === name && !stage;
              return <StageRow key={name} name={name} stage={stage} active={active} />;
            })}
          </ol>
        </section>
      )}

      {run.status === "succeeded" && (
        <section className="panel">
          <div className="panel-head">
            <h2>Drafts</h2>
            {parts.find((p) => p.kind === "games") && (
              <Link to={`/instructor/preview/${parts.find((p) => p.kind === "games")!.entry.id}`} state={{ from: `/instructor/runs/${run.id}` }}>
                Preview the game
              </Link>
            )}
          </div>
          <ProblemBanner problem={approveProblem} onDismiss={clearApprove} />
          <div className="table-wrap">
            <table className="table">
              <tbody>
                {parts.map((p) => (
                  <Fragment key={p.kind}>
                  <tr className={opened === p.kind ? "opened" : undefined}>
                    <td>{p.kind === "games" ? "Game" : p.kind === "packs" ? "Pack" : p.kind === "engines" ? "Engine" : "Settings"}</td>
                    <td>
                      {opens(p.kind) ? (
                        <button className="link-button" aria-expanded={opened === p.kind} onClick={() => setOpened(opened === p.kind ? null : p.kind)}>
                          {p.entry.name}
                        </button>
                      ) : (
                        p.entry.name
                      )}
                      {p.entry.run && p.entry.run !== run.id && (
                        <>
                          {" "}
                          <Link className="small-text" to={`/instructor/runs/${p.entry.run}`}>
                            (from another run)
                          </Link>
                        </>
                      )}
                    </td>
                    <td>
                      <code>
                        {p.entry.id} v{p.entry.version}
                      </code>
                    </td>
                    <td>
                      <StatusBadge status={p.entry.status} />
                    </td>
                    <td>
                      {opens(p.kind) && (
                        <button className="small ghost" aria-expanded={opened === p.kind} onClick={() => setOpened(opened === p.kind ? null : p.kind)}>
                          {opened === p.kind ? "Close ▾" : "Open ▸"}
                        </button>
                      )}
                    </td>
                  </tr>
                  {opened === p.kind && (
                    <tr className="draft-panel-row">
                      <td colSpan={5}>
                        {p.kind === "engines" ? (
                          <EnginePanel entry={p.entry} settings={settingsPart && { id: settingsPart.id, version: settingsPart.version }} />
                        ) : (
                          <PackPanel
                            entry={p.entry}
                            game={gamePart && { id: gamePart.id, version: gamePart.version }}
                            onSaved={(saved) => {
                              setOpened("packs");
                              navigate(`/instructor/runs/${saved.run}`);
                            }}
                          />
                        )}
                      </td>
                    </tr>
                  )}
                  </Fragment>
                ))}
              </tbody>
            </table>
          </div>
          {drafts.length > 0 ? (
            <div className="row">
              <button onClick={approveAll} disabled={approving}>
                {approving ? "Approving…" : `Approve ${drafts.length === 1 ? "it" : `all ${drafts.length}`}`}
              </button>
              <span className="muted small-text">
                {parts.some((p) => p.kind === "games") ? "Play the preview first. Approved games appear on the students' start page." : "Approved versions can be used in games students play."}
              </span>
            </div>
          ) : (
            <p className="muted">{parts.some((p) => p.kind === "games") ? "Everything is approved. Students can find the game on the start page." : "Everything here is approved."}</p>
          )}
        </section>
      )}
    </div>
  );
}

function StageRow({ name, stage, active }: { name: string; stage?: RunStage; active: boolean }) {
  const state = stage ? stage.status : active ? "running" : "waiting";
  const icon = state === "ok" ? "✓" : state === "failed" ? "✗" : state === "running" ? "…" : "·";
  return (
    <li className={`stage ${state}`}>
      <div className="stage-head">
        <span className="stage-icon" aria-hidden>
          {icon}
        </span>
        <strong>{STAGE_LABELS[name] ?? name}</strong>
        {stage && stage.attempts.length > 0 && (
          <span className="muted small-text">
            {stage.attempts.length} attempt{stage.attempts.length === 1 ? "" : "s"}
          </span>
        )}
        {active && <span className="muted small-text">running</span>}
      </div>
      {stage?.detail && <StageDetail detail={stage.detail} />}
      {stage && stage.issues.length > 0 && (
        <div className="stage-issues">
          <p>Problems{stage.attempts.length > 1 ? " in the last attempt" : ""}:</p>
          <ul>
            {stage.issues.map((issue, i) => (
              <li key={i}>{issue}</li>
            ))}
          </ul>
        </div>
      )}
      {stage && stage.attempts.length > 1 && (
        <details>
          <summary>Earlier attempts</summary>
          {stage.attempts.slice(0, -1).map((a) => (
            <div key={a.number} className="small-text">
              <p>Attempt {a.number}:</p>
              <ul>
                {a.issues.map((issue, i) => (
                  <li key={i}>{issue}</li>
                ))}
              </ul>
            </div>
          ))}
        </details>
      )}
      {stage && stage.warnings.length > 0 && (
        <details>
          <summary>{stage.warnings.length} warning(s)</summary>
          <ul>
            {stage.warnings.map((w, i) => (
              <li key={i} className="small-text">
                {w}
              </li>
            ))}
          </ul>
        </details>
      )}
    </li>
  );
}

function StageDetail({ detail }: { detail: Record<string, unknown> }) {
  const games = detail.simulated_games as { seed: number; actions: number; winner: string; explanations: number }[] | undefined;
  const computed = detail.computed as string[] | undefined;
  const teachable = detail.teachable as string[] | undefined;
  const adapters = detail.adapters as { name: string; status: string; approved: boolean; concepts: string[] }[] | undefined;
  const levels = detail.levels as string[] | undefined;
  const scouted = detail.scouted as string[] | undefined;
  return (
    <p className="muted small-text">
      {typeof detail.passages === "number" && `${detail.passages} passages. `}
      {detail.reused === true && "Reused the concept map made earlier for this section (no new cost). "}
      {typeof detail.concepts === "number" &&
        `${detail.concepts} concepts, ${teachable?.length ?? computed?.length ?? 0} a game can use` +
          (typeof detail.facts === "number" ? `, ${detail.facts} textbook facts` : "") +
          (computed?.length ? `, ${computed.length} with a calculator` : "") +
          ". "}
      {typeof detail.from === "string" && `From ${detail.from}. `}
      {adapters?.map((a) => `Adapter ${a.name} ${a.status}${a.status === "accepted" || a.status === "reused" ? (a.approved ? ", approved" : ", awaiting a person's approval in packs/adapters/bio2e/registry.json") : ""} (${a.concepts.join(", ")}). `)}
      {typeof detail.mechanic === "string" &&
        `${String(detail.title)}: mechanic ${detail.mechanic}${scouted?.length ? " (found by the scout)" : ""}, ${levels?.length ?? 0} levels (${(levels ?? []).join(", ")}). `}
      {games &&
        `${games.length} simulated games played to the end (${games.map((g) => `${g.actions} moves, ${g.explanations} explanations`).join("; ")}).`}
    </p>
  );
}

/** One line about a run that wasn't generated. */
function describeRecorded(kind: Run["kind"], request: RecordedRequest): string {
  const ref = (r?: Ref) => (r ? `${r.id} v${r.version}` : "?");
  switch (kind) {
    case "pair":
      return `Paired on the Pair page: engine ${ref(request.engine)}, pack ${ref(request.pack)}, settings ${ref(request.settings)}`;
    case "edit":
      return `${request.note ?? "Edited in the pack editor"}`;
    case "settings": {
      const rules = Object.entries(request.rules ?? {}).map(([k, v]) => `${k} ${String(v)}`);
      return `Saved on the Settings page: ${rules.length ? rules.join(", ") : "default rules"} · claim, evidence, reasoning ${request.cer?.mode ?? "optional"}`;
    }
    default:
      return request.note ?? runKindLabel(kind);
  }
}
