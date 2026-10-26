import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ApiError, api } from "../api";
import type { LibraryEntry, LibraryKind } from "../types";

const KINDS: { kind: LibraryKind; label: string }[] = [
  { kind: "games", label: "Game data" },
  { kind: "packs", label: "Packs" },
  { kind: "settings", label: "Settings" },
  { kind: "engines", label: "Engines" },
];

/** /instructor: the latest version of every library entry, with approve buttons for drafts. */
export default function LibraryPage() {
  const [kind, setKind] = useState<LibraryKind>("games");
  const [entries, setEntries] = useState<LibraryEntry[] | null>(null);
  const [error, setError] = useState<{ message: string; issues: string[] } | null>(null);

  const load = useCallback(() => {
    setEntries(null);
    api.library.list(kind).then(setEntries, (e) => setError({ message: String(e.message ?? e), issues: [] }));
  }, [kind]);

  useEffect(load, [load]);

  async function approve(entry: LibraryEntry) {
    setError(null);
    try {
      await api.library.approve(entry.kind, entry.id, entry.version);
      load();
    } catch (e) {
      setError(e instanceof ApiError ? { message: e.message, issues: e.issues } : { message: String(e), issues: [] });
    }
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

      {error && (
        <div className="error banner" role="alert">
          <p>{error.message}</p>
          {error.issues.length > 0 && (
            <ul>
              {error.issues.map((i) => (
                <li key={i}>{i}</li>
              ))}
            </ul>
          )}
          <button className="small ghost" onClick={() => setError(null)}>
            Dismiss
          </button>
        </div>
      )}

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
                <th>Created</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {entries.map((e) => (
                <tr key={e.id}>
                  <td>{e.name}</td>
                  <td>
                    <code>{e.id}</code>
                  </td>
                  <td>v{e.version}</td>
                  <td>
                    <span className={`status ${e.status}`}>{e.status}</span>
                  </td>
                  <td className="muted">{new Date(e.created).toLocaleString()}</td>
                  <td className="row-actions">
                    {e.kind === "games" && <Link to={`/play/${e.id}`}>Play</Link>}
                    {e.status === "draft" && (
                      <button className="small" onClick={() => approve(e)}>
                        Approve
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
