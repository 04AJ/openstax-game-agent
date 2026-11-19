import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { api } from "../api";
import FoundersGame from "../FoundersGame";
import HomeButton from "../components/HomeButton";
import EngineGame from "./EngineGame";

/** Built-in engines that ship their own screen in this bundle (the Founders prototype does). */
const BUILT_IN_SCREENS: Record<string, (props: { gameDataId: string }) => JSX.Element> = { founders: FoundersGame };

/**
 * /play/:gameDataId (and /instructor/preview/:gameDataId). A built-in engine with its own screen
 * uses it; every other engine uses EngineGame, which hosts the engine's sandboxed UI.
 */
export default function PlayPage({ preview = false }: { preview?: boolean }) {
  const { gameDataId = "" } = useParams();
  const [engine, setEngine] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setEngine(null);
    setError(null);
    api.library
      .versions("games", gameDataId)
      .then((v) => api.library.version("games", gameDataId, v.latest.version))
      .then((detail) => setEngine(detail.parts?.engine.id ?? ""))
      .catch((e) => setError(e instanceof Error ? e.message : String(e)));
  }, [gameDataId]);

  if (error) {
    return (
      <main className="loading">
        <p>{error}</p>
        <HomeButton />
      </main>
    );
  }
  if (engine === null) {
    return (
      <main className="loading">
        <div className="spinner" />
        <HomeButton />
      </main>
    );
  }
  return engine in BUILT_IN_SCREENS ? (
    <>
      {preview && <p className="preview-banner page-banner">Preview of a draft game. Students can't see it until it's approved.</p>}
      {(() => {
        const Screen = BUILT_IN_SCREENS[engine];
        return <Screen key={gameDataId} gameDataId={gameDataId} />;
      })()}
    </>
  ) : (
    <EngineGame key={gameDataId} gameDataId={gameDataId} preview={preview} />
  );
}
