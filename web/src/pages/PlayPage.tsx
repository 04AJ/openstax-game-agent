import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { api, type GameRef } from "../api";
import HomeButton from "../components/HomeButton";
import EngineGame from "./EngineGame";

/**
 * /play/:gameDataId (and /instructor/preview/:gameDataId). Every game plays through EngineGame,
 * which hosts the engine's sandboxed UI.
 *
 * Which version plays: a student's page plays the latest approved version, never a draft; a preview
 * plays the latest version, draft or not. The server enforces the same rule.
 */
export default function PlayPage({ preview = false }: { preview?: boolean }) {
  const { gameDataId = "" } = useParams();
  const [game, setGame] = useState<GameRef | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setGame(null);
    setError(null);
    api.library
      .versions("games", gameDataId)
      .then((v) => {
        const entry = preview ? v.latest : [...v.versions].reverse().find((e) => e.status === "approved");
        if (!entry) throw new Error("This game isn't available yet.");
        setGame({ version: entry.version, preview });
      })
      .catch((e) => setError(e instanceof Error ? e.message : String(e)));
  }, [gameDataId, preview]);

  if (error) {
    return (
      <main className="loading">
        <p>{error}</p>
        <HomeButton />
      </main>
    );
  }
  if (game === null) {
    return (
      <main className="loading">
        <div className="spinner" />
        <HomeButton />
      </main>
    );
  }
  return <EngineGame key={`${gameDataId}@${game.version}`} gameDataId={gameDataId} game={game} preview={preview} />;
}
