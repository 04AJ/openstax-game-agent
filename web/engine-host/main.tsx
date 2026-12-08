import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { act, connect, passage, type EngineView } from "./bridge";
import Game from "./Game";
import "./kit.css"; // the app's look (web/src/styles.css) for every screen (web/engine-host/kit.tsx has the pieces)

function Host() {
  const [view, setView] = useState<EngineView | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    connect(setView, (b, e) => {
      setBusy(b);
      setError(e);
    });
  }, []);

  if (!view) return <p style={{ fontFamily: "system-ui, sans-serif", padding: 16 }}>Loading the game…</p>;
  return <Game view={view} act={act} passage={passage} busy={busy} error={error} />;
}

createRoot(document.getElementById("root")!).render(<Host />);
