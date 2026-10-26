import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import type { Run } from "../types";
import { ProblemBanner, StatusBadge, formatDate, useAction } from "./common";

/** /instructor/runs: every pipeline run, newest first. */
export default function RunsPage() {
  const [runs, setRuns] = useState<Run[] | null>(null);
  const [, problem, load] = useAction();

  useEffect(() => {
    let stop = false;
    async function refresh() {
      await load(async () => {
        const all = await api.instructor.runs();
        if (!stop) setRuns(all);
      });
    }
    refresh();
    const timer = window.setInterval(refresh, 4000); // runs in progress update here too
    return () => {
      stop = true;
      window.clearInterval(timer);
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <section className="panel">
      <div className="panel-head">
        <h2>Runs</h2>
        <Link to="/instructor/generate">New run</Link>
      </div>
      <ProblemBanner problem={problem} />
      {!runs ? (
        <div className="spinner" />
      ) : runs.length === 0 ? (
        <p className="muted">
          No runs yet. <Link to="/instructor/generate">Generate a game</Link> to start one.
        </p>
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Game</th>
                <th>Section</th>
                <th>Engine</th>
                <th>Status</th>
                <th>Started</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((r) => (
                <tr key={r.id}>
                  <td>
                    <Link to={`/instructor/runs/${r.id}`}>{r.request.title}</Link>
                  </td>
                  <td>§{r.request.section}</td>
                  <td>{"existing" in r.request.engine ? r.request.engine.existing : `new: ${r.request.engine.new.name}`}</td>
                  <td>
                    <StatusBadge status={r.status} />
                    {(r.status === "running" || r.status === "queued") && r.stage && <span className="muted small-text"> {r.stage}</span>}
                  </td>
                  <td className="muted">{formatDate(r.created)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
