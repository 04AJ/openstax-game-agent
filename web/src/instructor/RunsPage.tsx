import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import type { RecordedRequest, Run, RunKind } from "../types";
import { ProblemBanner, RUN_KINDS, StatusBadge, formatDate, generation, runKindLabel, useAction } from "./common";

/**
 * /instructor/runs: every run, newest first. Generated runs (the pipeline) are shown by default;
 * the filter shows the runs of the Pair and Settings pages, imports, and the built-ins too.
 */
export default function RunsPage() {
  const [runs, setRuns] = useState<Run[] | null>(null);
  const [kind, setKind] = useState<RunKind | "all">("generate");
  const [, problem, load] = useAction();

  useEffect(() => {
    let stop = false;
    setRuns(null);
    async function refresh() {
      await load(async () => {
        const all = await api.instructor.runs(kind === "all" ? undefined : kind);
        if (!stop) setRuns(all);
      });
    }
    refresh();
    const timer = window.setInterval(refresh, 4000); // runs in progress update here too
    return () => {
      stop = true;
      window.clearInterval(timer);
    };
  }, [kind]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <section className="panel">
      <div className="panel-head">
        <h2>Runs</h2>
        <Link to="/instructor/generate">New run</Link>
      </div>
      <div className="segmented">
        {[{ kind: "all" as const, label: "All" }, ...RUN_KINDS].map((k) => (
          <button key={k.kind} className={`small${kind === k.kind ? "" : " ghost"}`} onClick={() => setKind(k.kind)}>
            {k.label}
          </button>
        ))}
      </div>
      <ProblemBanner problem={problem} />
      {!runs ? (
        <div className="spinner" />
      ) : runs.length === 0 ? (
        <p className="muted">
          {kind === "generate" ? (
            <>
              No runs yet. <Link to="/instructor/generate">Generate a game</Link> to start one.
            </>
          ) : (
            "No runs of this kind yet."
          )}
        </p>
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Name</th>
                <th>Kind</th>
                <th>Section</th>
                <th>Engine</th>
                <th>Status</th>
                <th>Started</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((r) => {
                const request = generation(r);
                const recorded = r.request as RecordedRequest;
                return (
                  <tr key={r.id}>
                    <td>
                      <Link to={`/instructor/runs/${r.id}`}>{r.request.title}</Link>
                    </td>
                    <td className="muted small-text">{runKindLabel(r.kind)}</td>
                    <td>{request ? `§${request.section}` : "—"}</td>
                    <td>
                      {request
                        ? "existing" in request.engine
                          ? request.engine.existing
                          : `new: ${request.engine.new.name}`
                        : recorded.engine
                          ? recorded.engine.id
                          : "—"}
                    </td>
                    <td>
                      <StatusBadge status={r.status} />
                      {(r.status === "running" || r.status === "queued") && r.stage && <span className="muted small-text"> {r.stage}</span>}
                    </td>
                    <td className="muted">{formatDate(r.created)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
