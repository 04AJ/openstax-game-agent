"""The screen review: a generated engine's screen, shown at every move of an example game.

No check can tell whether a screen looks good, so the game-pipeline skill shows it to a person
before the engine is saved (`run-pipeline screen <job>`, server/pipeline_cli.py):

1. `record_game` plays one game of the engine in the sandbox with its example pack, as the
   gates do (a seeded student who prefers real moves to passing, and the scripted rival), and
   keeps the view the screen would get at the start and after every student move.
2. `write_review` writes a review folder: the built screen (ui/dist) in game/, the recorded
   views and the section's passages in review.js, and index.html, which hosts the screen in the
   same sandboxed iframe as the play page (1100 x 780) and plays the page's part of the bridge.
   Its controls step through the snapshots (?step=<n>, ?width=<px>; ?sandbox=off for browsers
   that block sandboxed frames, such as Claude Code's built-in browser). The screen's own buttons
   work as far as the screen goes (selecting, typing); an action it sends is logged, and marked
   if it isn't one of that snapshot's legal student moves, but nothing is played.
3. `serve` serves the folder on 127.0.0.1 (the built screen's scripts are modules, which browsers
   won't run from file:// in a sandboxed frame).

Nothing is saved to the library; the review folder is replaced each time.
"""

from __future__ import annotations

import functools
import json
import random
import shutil
import tempfile
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from core.calculators import allow_unapproved

from .gates import write_pack_dir
from .process import SandboxGame

DEFAULT_PORT = 8765
FRAME = {"width": 1100, "height": 780}  # the play page's frame for an engine's screen (web/src/styles.css .engine-frame)


def record_game(engine_dir: str | Path, pack: dict[str, Any], concepts: dict[str, Any], extract: dict[str, Any], seed: int = 0, max_moves: int = 60) -> list[dict[str, Any]]:
    """Snapshots of one example game: [{"label", "action", "view"}], from the start to the end."""
    engine_dir = Path(engine_dir)
    manifest = json.loads((engine_dir / "manifest.json").read_text(encoding="utf-8"))
    names = manifest.get("move_names") or {}
    rng = random.Random(seed)
    with tempfile.TemporaryDirectory() as tmp, allow_unapproved():  # a preview: unapproved adapters may run
        pack_dir = write_pack_dir(pack, concepts, extract, Path(tmp) / "pack")
        game = SandboxGame(engine_dir, pack_dir, seed=seed, score_field=manifest.get("score_field", "score"))
        try:
            shots = [{"label": "Start", "action": None, "view": game.view()}]
            while len(shots) <= max_moves:
                view = shots[-1]["view"]
                moves = view.get("student_moves") or []
                if view.get("over") or not moves:
                    break
                action = rng.choice([m for m in moves if m.get("type") != "pass"] or moves)
                game.act(action)
                name = names.get(str(action.get("type")), str(action.get("type")))
                shots.append({"label": f"After move {len(shots)}: {name}", "action": action, "view": game.view()})
        finally:
            game.close()
    if shots[-1]["view"].get("over"):
        shots[-1]["label"] += " (game over)"
    return shots


def write_review(folder: str | Path, engine_dir: str | Path, shots: list[dict[str, Any]], extract: dict[str, Any]) -> Path:
    """The review folder for these snapshots (replacing any earlier one); returns it."""
    folder, engine_dir = Path(folder), Path(engine_dir)
    dist = engine_dir / "ui/dist"
    if not (dist / "index.html").is_file():
        raise FileNotFoundError(f"the engine's screen isn't built ({dist / 'index.html'} is missing)")
    manifest = json.loads((engine_dir / "manifest.json").read_text(encoding="utf-8"))
    shutil.rmtree(folder, ignore_errors=True)
    shutil.copytree(dist, folder / "game")
    review = {
        "engine": manifest.get("name", manifest["engine_id"]),
        "frame": FRAME,
        "move_names": manifest.get("move_names") or {},
        "shots": shots,
        "passages": {p["id"]: {"id": p["id"], "kind": p.get("kind", ""), "heading_path": p.get("heading_path", []), "text": p["text"], "attribution": extract.get("attribution", "")} for p in extract["passages"]},
    }
    data = json.dumps(review, ensure_ascii=False).replace("</", "<\\/")  # safe inside a <script>
    (folder / "review.js").write_text(f"window.REVIEW = {data};\n", encoding="utf-8", newline="\n")
    (folder / "index.html").write_text(PAGE, encoding="utf-8", newline="\n")
    return folder


class _Quiet(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:  # one line per request is noise here
        pass

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")  # a revised screen shows on reload
        super().end_headers()


def serve(folder: str | Path, port: int = DEFAULT_PORT) -> None:
    """Serve the review folder on http://127.0.0.1:<port>/ until interrupted."""
    server = ThreadingHTTPServer(("127.0.0.1", port), functools.partial(_Quiet, directory=str(Path(folder).resolve())))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Screen review</title>
<style>
  :root { --bg: #f4efe4; --panel: #fffdf8; --ink: #1f2430; --muted: #6b6f7a; --line: #e4dccb; --accent: #2f6fed; --bad: #d64545; --good: #1f9d55;
    font-family: "Nunito", ui-rounded, "Segoe UI", system-ui, sans-serif; color: var(--ink); }
  @media (prefers-color-scheme: dark) { :root { --bg: #14181f; --panel: #1d232c; --ink: #e8ebf0; --muted: #9aa3b0; --line: #313a46; } }
  body { margin: 0; background: var(--bg); }
  header { display: flex; flex-wrap: wrap; gap: 8px 14px; align-items: center; padding: 10px 16px; background: var(--panel); border-bottom: 1px solid var(--line); }
  header strong { font-size: 1.05rem; }
  button, select { font: inherit; font-weight: 700; padding: 4px 12px; border-radius: 999px; border: 1.5px solid var(--accent); background: transparent; color: var(--accent); cursor: pointer; }
  button[aria-pressed="true"] { background: var(--accent); color: #fff; }
  select { max-width: 340px; }
  main { display: flex; flex-wrap: wrap; gap: 16px; padding: 16px; align-items: flex-start; }
  .frame { background: var(--bg); border: 1px dashed var(--line); }
  iframe { display: block; border: 0; }
  aside { flex: 1; min-width: 240px; max-width: 420px; background: var(--panel); border: 1px solid var(--line); border-radius: 14px; padding: 10px 14px; font-size: 0.85rem; }
  aside h2 { font-size: 0.95rem; margin: 10px 0 4px; }
  code { white-space: pre-wrap; word-break: break-word; font-size: 0.78rem; }
  .muted { color: var(--muted); }
  .bad { color: var(--bad); font-weight: 700; }
  .good { color: var(--good); font-weight: 700; }
  ol { padding-left: 18px; margin: 4px 0; }
</style>
<script src="review.js"></script>
</head>
<body>
<header>
  <strong id="title"></strong>
  <button id="prev" aria-label="Previous snapshot">&lsaquo;</button>
  <select id="step" aria-label="Snapshot"></select>
  <button id="next" aria-label="Next snapshot">&rsaquo;</button>
  <span class="muted">Frame width:</span>
  <span id="widths"></span>
</header>
<main>
  <div class="frame"><iframe id="frame" title="The engine's screen"></iframe></div>
  <aside>
    <h2>This snapshot</h2>
    <p id="move" class="muted"></p>
    <p id="state" class="muted"></p>
    <p id="blocked" class="bad" hidden>The screen hasn't loaded. Some embedded browsers block sandboxed frames: <a href="?sandbox=off">open it unsandboxed</a> (fine for a review on this computer).</p>
    <h2>What the screen sent</h2>
    <p class="muted">Use the screen as a student would. Actions are checked against this snapshot's legal moves, not played.</p>
    <ol id="log"></ol>
  </aside>
</main>
<script>
  const R = window.REVIEW;
  const params = new URLSearchParams(location.search);
  let index = Math.max(0, Math.min(R.shots.length - 1, Number(params.get("step") || 0)));
  let width = Number(params.get("width") || R.frame.width);
  const frame = document.getElementById("frame");
  // Sandboxed like the play page; ?sandbox=off for browsers that block sandboxed frames.
  if (params.get("sandbox") !== "off") frame.setAttribute("sandbox", "allow-scripts");
  frame.src = "game/index.html";
  let ready = false;
  setTimeout(() => { if (!ready) document.getElementById("blocked").hidden = false; }, 4000);
  const select = document.getElementById("step");
  const log = document.getElementById("log");
  document.getElementById("title").textContent = "Screen review: " + R.engine;
  R.shots.forEach((s, i) => select.add(new Option(i + ". " + s.label, String(i))));
  for (const w of [R.frame.width, 900, 640]) {
    const b = document.createElement("button");
    b.textContent = w + " px";
    b.dataset.width = String(w);
    b.onclick = () => { width = w; render(); };
    document.getElementById("widths").append(b);
  }
  const post = (message) => frame.contentWindow && frame.contentWindow.postMessage(message, "*");
  const canonical = (value) => JSON.stringify(value, (k, v) => (v && typeof v === "object" && !Array.isArray(v) ? Object.fromEntries(Object.entries(v).sort()) : v));
  const strip = (action) => { const { reasoning, ...rest } = action || {}; return rest; };

  function render() {
    const shot = R.shots[index];
    select.value = String(index);
    frame.width = String(width);
    frame.height = String(R.frame.height);
    document.querySelectorAll("#widths button").forEach((b) => b.setAttribute("aria-pressed", String(Number(b.dataset.width) === width)));
    document.getElementById("move").textContent = shot.action ? "The student's move before this: " + canonical(shot.action) : "The game has just started.";
    const v = shot.view;
    document.getElementById("state").textContent = "Round " + Math.min(v.round, v.rounds) + " of " + v.rounds + " · you " + v.scores.student + ", rival " + v.scores.opponent + (v.over ? " · game over" : " · " + (v.student_moves || []).length + " legal moves");
    log.replaceChildren();
    post({ type: "view", view: shot.view });
    post({ type: "status", busy: false, error: null });
    const url = new URL(location.href);
    url.searchParams.set("step", String(index));
    url.searchParams.set("width", String(width));
    history.replaceState(null, "", url);
  }

  window.addEventListener("message", (event) => {
    if (event.source !== frame.contentWindow) return;
    const msg = event.data || {};
    if (msg.type === "ready") { ready = true; document.getElementById("blocked").hidden = true; render(); }
    else if (msg.type === "passage") {
      const passage = R.passages[msg.id];
      post(passage ? { type: "passage", request: msg.request, passage } : { type: "passage", request: msg.request, error: "no passage " + msg.id });
    } else if (msg.type === "act") {
      const legal = (R.shots[index].view.student_moves || []).some((m) => canonical(strip(m)) === canonical(strip(msg.action)));
      const li = document.createElement("li");
      li.innerHTML = '<span class="' + (legal ? "good" : "bad") + '">' + (legal ? "legal" : "NOT a legal move") + "</span> ";
      const code = document.createElement("code");
      code.textContent = canonical(msg.action);
      li.append(code);
      log.prepend(li);
    }
  });
  document.getElementById("prev").onclick = () => { if (index > 0) { index--; render(); } };
  document.getElementById("next").onclick = () => { if (index < R.shots.length - 1) { index++; render(); } };
  select.onchange = () => { index = Number(select.value); render(); };
  render();
</script>
</body>
</html>
"""
