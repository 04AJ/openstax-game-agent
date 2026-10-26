import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import Critter from "../components/Critter";
import type { LibraryEntry } from "../types";

/** The student's start page: every approved game data entry in the library. */
export default function GamePicker() {
  const [games, setGames] = useState<LibraryEntry[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.library
      .list("games", "approved")
      .then(setGames)
      .catch((e) => setError(e instanceof Error ? e.message : String(e)));
  }, []);

  return (
    <main className="page">
      <header className="page-head">
        <span className="brand-mark">
          <Critter phenotype="long tail" size={46} />
        </span>
        <div>
          <h1>Choose a game</h1>
          <p className="muted">Games built from OpenStax Biology 2e. Each one covers a single textbook section.</p>
        </div>
        <Link className="page-head-link" to="/instructor">
          Instructor
        </Link>
      </header>

      {error && (
        <p className="error banner" role="alert">
          {error}
        </p>
      )}
      {!games && !error && <div className="spinner" />}
      {games && games.length === 0 && <p className="muted">No games are approved yet. An instructor can add one.</p>}

      <ul className="card-grid">
        {games?.map((g) => (
          <li key={g.id}>
            <Link className="game-card panel" to={`/play/${g.id}`}>
              <h2>{g.name}</h2>
              <span className="muted small-text">
                {g.id} · v{g.version}
              </span>
              <span className="game-card-cta">Play →</span>
            </Link>
          </li>
        ))}
      </ul>
    </main>
  );
}
