import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import type { LibraryEntry, LibraryKind } from "../types";
import { ProblemBanner, StatusBadge, finishJob, formatDate, useAction } from "./common";

const KINDS: { kind: LibraryKind; label: string }[] = [
  { kind: "games", label: "Game data" },
  { kind: "packs", label: "Packs" },
  { kind: "settings", label: "Settings" },
  { kind: "engines", label: "Engines" },
];

/**
 * /instructor: the latest version of every library entry; each opens its full version history.
 * Every name links to the run that made that version (the same link as on the Runs tab), where
 * it is reviewed and approved.
 */
export default function LibraryPage() {
  const [kind, setKind] = useState<LibraryKind>("games");
  const [entries, setEntries] = useState<LibraryEntry[] | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const [history, setHistory] = useState<LibraryEntry[]>([]);
  const [busy, problem, run, clear] = useAction();
  const [instructing, setInstructing] = useState<string | null>(null);
  const mounted = useRef(true);
  useEffect(
    () => () => {
      mounted.current = false;
    },
    [],
  );

  const load = useCallback(() => {
    setEntries(null);
    run(async () => setEntries(await api.library.list(kind)));
  }, [kind]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    setOpen(null);
    load();
  }, [load]);

  function toggle(entry: LibraryEntry) {
    if (open === entry.id) {
      setOpen(null);
      return;
    }
    setOpen(entry.id);
    setHistory([]);
    run(async () => setHistory((await api.library.versions(entry.kind, entry.id)).versions.slice().reverse()));
  }

  function approve(entry: LibraryEntry) {
    run(async () => {
      await api.library.approve(entry.kind, entry.id, entry.version);
      setEntries(await api.library.list(kind));
      if (open === entry.id) setHistory((await api.library.versions(entry.kind, entry.id)).versions.slice().reverse());
    });
  }

  /** Claude writes the engine's instructions on how to play (a few cents); they become its next draft version. */
  function addInstructions(entry: LibraryEntry) {
    setInstructing(entry.id);
    run(async () => {
      try {
        await finishJob(await api.instructor.addInstructions(entry.id, entry.version), api.instructor.instructionsJob, () => mounted.current);
        if (mounted.current) setEntries(await api.library.list(kind));
      } finally {
        if (mounted.current) setInstructing(null);
      }
    });
  }

  return (
    <section className="panel">
      <div className="panel-head">
        <h2>Library</h2>
        <div className="segmented">
          {KINDS.map((k) => (
            <button key={k.kind} className={`small${kind === k.kind ? "" : " ghost"}`} onClick={() => setKind(k.kind)}>
              {k.label}
            </button>
          ))}
        </div>
      </div>
      <ProblemBanner problem={problem} onDismiss={clear} />

      {!entries ? (
        <div className="spinner" />
      ) : entries.length === 0 ? (
        <p className="muted">Nothing here yet.</p>
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Name</th>
                <th>Id</th>
                <th>Latest</th>
                <th>Status</th>
                <th>Details</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {entries.map((e) => (
                <Fragment key={e.id}>
                  <tr>
                    <td>{e.run ? <Link to={`/instructor/runs/${e.run}`}>{e.name}</Link> : e.name}</td>
                    <td>
                      <code>{e.id}</code>
                    </td>
                    <td>v{e.version}</td>
                    <td>
                      <StatusBadge status={e.status} />
                    </td>
                    <td className="muted small-text">
                      {summaryText(e)}
                      {e.kind === "engines" && e.summary?.instructions === false && (
                        <>
                          {" "}
                          {e.summary?.outdated_instructions ? (
                            <span className="tag warn" title="Its instructions are the older, longer kind. Students can still play it; a new version needs the short tutorial and tips">
                              long instructions
                            </span>
                          ) : (
                            <span className="tag bad" title="Students need instructions on how to play; this engine can't be approved without them">
                              no instructions
                            </span>
                          )}
                        </>
                      )}
                    </td>
                    <td>
                      <div className="row-actions">
                        {e.kind === "games" && (
                          <Link to={e.status === "approved" ? `/play/${e.id}` : `/instructor/preview/${e.id}`} state={{ from: "/instructor" }}>{e.status === "approved" ? "Play" : "Preview"}</Link>
                        )}
                        {e.kind === "engines" && e.summary?.instructions === false && (
                          <button className="small" onClick={() => addInstructions(e)} disabled={busy} title="Claude writes them from the engine's code (a few cents) as a new draft version">
                            {instructing === e.id ? "Writing instructions…" : e.summary?.outdated_instructions ? "Shorten instructions" : "Add instructions"}
                          </button>
                        )}
                        {e.status === "draft" && (e.kind !== "engines" || e.summary?.instructions !== false) && (
                          <button className="small" onClick={() => approve(e)} disabled={busy}>
                            Approve
                          </button>
                        )}
                        <button className="small ghost" onClick={() => toggle(e)} aria-expanded={open === e.id}>
                          {open === e.id ? "Hide versions" : "Versions"}
                        </button>
                      </div>
                    </td>
                  </tr>
                  {open === e.id && (
                    <tr className="history-row">
                      <td colSpan={6}>
                        {history.length === 0 ? (
                          <div className="spinner" />
                        ) : (
                          <ol className="version-list">
                            {history.map((v) => (
                              <li key={v.version}>
                                <strong>{v.run ? <Link to={`/instructor/runs/${v.run}`}>v{v.version}</Link> : `v${v.version}`}</strong> <StatusBadge status={v.status} /> <span className="muted">{formatDate(v.created)}</span>
                                {v.parent_version && <span className="muted small-text"> · after v{v.parent_version}</span>}
                                <span className="muted small-text"> · {summaryText(v)}</span>
                                {v.status === "draft" && (
                                  <button className="small ghost" onClick={() => approve(v)} disabled={busy}>
                                    Approve v{v.version}
                                  </button>
                                )}
                              </li>
                            ))}
                          </ol>
                        )}
                      </td>
                    </tr>
                  )}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function summaryText(e: LibraryEntry): string {
  const s = e.summary ?? {};
  const ref = (r: unknown) => {
    const x = r as { id?: string; version?: number } | undefined;
    return x?.id ? `${x.id} v${x.version}` : "";
  };
  switch (e.kind) {
    case "engines":
      return s.builtin ? "built in" : String(s.description ?? "generated");
    case "packs":
      return `for ${String(s.game)} · §${String(s.section)}${s.species ? ` · ${String(s.species)}` : ""}`;
    case "settings": {
      const rules = Object.entries((s.rules as Record<string, unknown>) ?? {}).map(([k, v]) => `${k} ${v}`);
      return `${rules.length ? rules.join(", ") : "default rules"} · CER ${String((s.cer as { mode?: string })?.mode ?? "optional")}`;
    }
    case "games":
      return `engine ${ref(s.engine)} · pack ${ref(s.pack)} · settings ${ref(s.settings)}`;
  }
}
