import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { api, type GameRef } from "../api";
import FoundersGame from "../FoundersGame";
import HomeButton from "../components/HomeButton";
import EngineGame from "./EngineGame";

/** Built-in engines that ship their own screen in this bundle (the Founders prototype does). */
const BUILT_IN_SCREENS: Record<string, (props: { gameDataId: string; game: GameRef }) => JSX.Element> = { founders: FoundersGame };

/**
 * /play/:gameDataId (and /instructor/preview/:gameDataId). A built-in engine with its own screen
 * uses it; every other engine uses EngineGame, which hosts the engine's sandboxed UI.
 *
 * Which version plays: a student's page plays the latest approved version, never a draft; a preview
 * plays the latest version, draft or not. The server enforces the same rule.
 */
export default function PlayPage({ preview = false }: { preview?: boolean }) {
  const { gameDataId = "" } = useParams();
  const [found, setFound] = useState<{ engine: string; game: GameRef } | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setFound(null);
    setError(null);
    api.library
      .versions("games", gameDataId)
      .then((v) => {
        const entry = preview ? v.latest : [...v.versions].reverse().find((e) => e.status === "approved");
        if (!entry) throw new Error("This game isn't available yet.");
        return api.library.version("games", gameDataId, entry.version);
      })
      .then((detail) => setFound({ engine: detail.parts?.engine.id ?? "", game: { version: detail.entry.version, preview } }))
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
  if (found === null) {
    return (
      <main className="loading">
        <div className="spinner" />
        <HomeButton />
      </main>
    );
  }
  const { engine, game } = found;
  const key = `${gameDataId}@${game.version}`;
  return engine in BUILT_IN_SCREENS ? (
    <>
      {preview && <p className="preview-banner page-banner">Preview of a draft game. Students can't see it until it's approved.</p>}
      {(() => {
        const Screen = BUILT_IN_SCREENS[engine];
        return <Screen key={key} gameDataId={gameDataId} game={game} />;
      })()}
    </>
  ) : (
    <EngineGame key={key} gameDataId={gameDataId} game={game} preview={preview} />
  );
}
