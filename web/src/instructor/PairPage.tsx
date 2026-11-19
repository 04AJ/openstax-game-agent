import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import type { LibraryEntry } from "../types";
import { ProblemBanner, StatusBadge, slugify, useAction } from "./common";

/** /instructor/pair: combine an engine, a pack for it, and a settings preset into a playable game. */
export default function PairPage() {
  const [engines, setEngines] = useState<LibraryEntry[]>([]);
  const [packs, setPacks] = useState<LibraryEntry[]>([]);
  const [presets, setPresets] = useState<LibraryEntry[]>([]);
  const [engineId, setEngineId] = useState(""); // no engine is the default: the instructor picks one
  const [packId, setPackId] = useState("");
  const [settingsId, setSettingsId] = useState("default");
  const [title, setTitle] = useState("");
  const [gameId, setGameId] = useState("");
  const [gameIdEdited, setGameIdEdited] = useState(false);
  const [created, setCreated] = useState<LibraryEntry | null>(null);
  const [busy, problem, run, clear] = useAction();

  useEffect(() => {
    run(async () => {
      const [e, p, s] = await Promise.all([api.library.list("engines"), api.library.list("packs"), api.library.list("settings")]);
      setEngines(e);
      setPacks(p);
      setPresets(s);
    });
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const forEngine = useMemo(() => packs.filter((p) => p.summary?.game === engineId), [packs, engineId]);
  useEffect(() => {
    if (!forEngine.some((p) => p.id === packId)) setPackId(forEngine[0]?.id ?? "");
  }, [forEngine, packId]);
  useEffect(() => {
    if (!gameIdEdited) setGameId(slugify(title));
  }, [title, gameIdEdited]);

  const engine = engines.find((e) => e.id === engineId);
  const pack = packs.find((p) => p.id === packId);
  const preset = presets.find((p) => p.id === settingsId);
  const ready = engine && pack && preset && title.trim() && /^[a-z0-9]+(-[a-z0-9]+)*$/.test(gameId);

  function pair() {
    run(async () => {
      setCreated(
        await api.library.pair({
          game_id: gameId,
          title: title.trim(),
          engine: { id: engine!.id, version: engine!.version },
          pack: { id: pack!.id, version: pack!.version },
          settings: { id: preset!.id, version: preset!.version },
        }),
      );
    });
  }

  function approve(entry: LibraryEntry) {
    run(async () => setCreated(await api.library.approve("games", entry.id, entry.version)));
  }

  return (
    <section className="panel instructor-form">
      <h2>Pair an engine, a pack, and settings</h2>
      <p className="muted small-text">The newest version of each is used. A game always plays the exact versions it was made with.</p>
      <div className="grid-3">
        <label className="field">
          <span>Engine</span>
          <select value={engineId} onChange={(e) => setEngineId(e.target.value)}>
            <option value="" disabled>
              Choose an engine
            </option>
            {engines.map((e) => (
              <option key={e.id} value={e.id}>
                {e.name} (v{e.version}, {e.status})
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          <span>Pack</span>
          <select value={packId} onChange={(e) => setPackId(e.target.value)} disabled={forEngine.length === 0}>
            {forEngine.length === 0 && <option value="">No packs for this engine yet</option>}
            {forEngine.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name} (§{String(p.summary?.section)}, v{p.version}, {p.status})
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          <span>Settings</span>
          <select value={settingsId} onChange={(e) => setSettingsId(e.target.value)}>
            {presets.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name} (v{p.version}, {p.status})
              </option>
            ))}
          </select>
        </label>
      </div>
      {forEngine.length === 0 && (
        <p className="muted small-text">
          Build one on the <Link to="/instructor/generate">Generate</Link> page.
        </p>
      )}
      <div className="grid-2">
        <label className="field">
          <span>Title</span>
          <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Characteristics and Traits (short)" />
        </label>
        <label className="field">
          <span>Game id</span>
          <input
            value={gameId}
            onChange={(e) => {
              setGameId(e.target.value);
              setGameIdEdited(true);
            }}
          />
        </label>
      </div>
      <ProblemBanner problem={problem} onDismiss={clear} />
      {created && (
        <p className="good-text">
          Created {created.id} v{created.version} <StatusBadge status={created.status} />. <Link to={`/instructor/preview/${created.id}`} state={{ from: "/instructor/pair" }}>
            Preview it
          </Link>
          {created.run && (
            <>
              {" · "}
              <Link to={`/instructor/runs/${created.run}`}>Open its run</Link> (approve it there with its engine, pack, and settings)
            </>
          )}
          {created.status === "draft" && (
            <>
              {" "}
              <button className="small" onClick={() => approve(created)} disabled={busy}>
                Approve
              </button>
            </>
          )}
        </p>
      )}
      <button className="big" onClick={pair} disabled={!ready || busy}>
        {busy ? "Working…" : "Create the game"}
      </button>
      <p className="muted small-text">
        A game can only be approved once its engine, pack, and settings are approved. Its run page approves them all at once.
      </p>
    </section>
  );
}
