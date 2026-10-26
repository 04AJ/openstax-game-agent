# User guide

This guide is for the people who use the games: **students**, who play them, and **instructors**, who build them from the textbook and decide which ones students see. For how the code works, see [docs.md](docs.md).

It covers what is built so far (development plan steps 1–9). Some instructor tasks have a page in the app; the rest are done through the server's API for now, and this guide shows how. The instructor pages for generating games, editing settings, and pairing arrive in step 10.

## Starting the server

Someone on the team runs the server once; everyone else uses it in a browser. The first time, set it up as the [README](../README.md#setup) describes. Then:

```bash
.venv/Scripts/python -m uvicorn server.main:app
```

Open http://127.0.0.1:8000.

To use Claude, give the server Anthropic credentials before starting it: set `ANTHROPIC_API_KEY`, or run `ant auth login`. Claude powers two things:

- the **AI rival** in games (without credentials, students play the scripted rival);
- the **pipeline** that builds new games from a textbook section (without credentials, instructors can still manage the library, but not generate).

Everything the server stores is in the `data/` folder: the event log, the library of games, and pipeline runs.

## For students

### Choosing a game

The start page lists every game your instructor has approved. Each one covers one textbook section. Click **Play** on a game to open it.

Your game is saved in the browser: if you close the tab and come back to the same game, you continue where you left off. Each game is saved separately. To start over, press **New game** in the top bar. **All games** in the top bar takes you back to the list.

### Playing Founders

Founders works the same way in every game built on it: breed colonies, predict the offspring, and settle habitats. The [README](../README.md#how-to-play) explains the moves. What changes from game to game is the content (the species, its traits, and the habitats) and the settings your instructor chose:

- **Game length and starting supplies** can differ. The top bar shows the current round out of the total.
- **Explaining your thinking** (claim, evidence, reasoning) can be:
  - **optional**: write at least the shown number of characters in each box to earn the bonus;
  - **required**: the **Breed** button stays disabled until all three boxes are long enough, and you still earn the bonus;
  - **off**: the boxes don't appear.
- **The rival's trade offers** may focus on particular misconceptions your instructor chose.

The rival explains every cross and cites the textbook. Click a citation to read the passage word for word. The header shows the section the game covers.

### Other kinds of games

Your instructor can also create new kinds of games, each with its own rules and screen. They work the same way: the game's screen is in the middle, the top shows the round and the score, and the rival's explanations appear beside the screen with textbook citations you can click. If a game shows a list of moves instead of a screen, click a move to play it.

## For instructors

### The instructor pages

Open http://127.0.0.1:8000/instructor, or click **Instructor** on the start page. The **Library** tab shows everything the server has, in four lists:

| List | What it is |
|---|---|
| **Game data** | Playable games. Each one combines an engine, a pack, and a settings preset. Students see the approved ones. |
| **Packs** | Game content built from one textbook section: for Founders, the species, its traits, habitats, map, and trades. |
| **Settings** | Presets for game length, supplies, the claim-evidence-reasoning check, and misconception focus. |
| **Engines** | The kinds of game the server can play. Founders is built in. |

Each row shows the latest version and whether it is a **draft** or **approved**. **Play** opens a game (drafts too, so you can try a game before students see it). **Approve** publishes a draft.

Nothing in the library is ever overwritten. Changing something creates a new version, and a game always plays the exact versions it was created with. So publishing a new settings version never changes a game students are already playing.

**Generate**, **Settings**, and **Pair** are placeholders for now. Until those pages exist, use the API as described below.

### Using the API

The server has a built-in page for calling its API: open http://127.0.0.1:8000/docs. Expand an endpoint, click **Try it out**, edit the example, and click **Execute**. The steps below name the endpoint to use. Each also shows a `curl` command (on Windows, run it in Git Bash, or adapt the quoting for PowerShell).

When a request is refused, the response explains why, with one line per problem under `issues`.

### What comes with the server

The server always has a built-in, approved Founders game for §12.2 (Characteristics and Traits): the `founders` engine, the `founders-bio2e-12-2` pack, the `default` settings, and the `founders-bio2e-12-2` game data.

### Creating a settings preset

`POST /api/library/settings` with a preset like this:

```json
{
  "schema_version": "0.1",
  "settings_id": "short-cer-required",
  "name": "Short game, CER required",
  "rules": { "rounds": 8, "starting_supplies": 6 },
  "cer": { "mode": "mandatory", "min_chars": 20, "bonus": 1 },
  "misconception_focus": ["same-phenotype-same-genotype"]
}
```

```bash
curl -X POST http://127.0.0.1:8000/api/library/settings -H "Content-Type: application/json" -d '{"schema_version":"0.1","settings_id":"short-cer-required","name":"Short game, CER required","rules":{"rounds":8,"starting_supplies":6},"cer":{"mode":"mandatory","min_chars":20,"bonus":1}}'
```

- **`settings_id`**: lowercase words joined by hyphens. Posting the same ID again creates its next version.
- **`rules`**: any of `rounds` (default 16), `starting_supplies` (4), `recruit_cost` (2), `test_cross_cost` (1), `test_cross_offspring` (4), `trade_price` (2), `trade_every` (3), `prediction_bonus` (2), `contest_rounds` (2), `contest_reward` (2), `settlement_points` (2), and `opponent_min_chance` ("1/4", how likely a cross must be before the scripted rival tries it).
- **`cer`**: `mode` is `off`, `optional` (the default), or `mandatory`. `min_chars` is the length each part needs (default 15), and `bonus` is the reward (default 1). It is a length check only; it does not grade what students write.
- **`misconception_focus`** (optional): misconception IDs from the pack's concept map. The rival's trades then target only those. You can find the IDs in a pack's concept map (`GET /api/library/packs/{id}/v/{n}`) or in a concept preview.

New presets are drafts. Approve one before pairing it into a game you want to publish.

### Combining a pack and settings into a game

`POST /api/library/games`:

```json
{
  "game_id": "traits-short",
  "title": "Characteristics and Traits (short)",
  "engine": { "id": "founders" },
  "pack": { "id": "founders-bio2e-12-2" },
  "settings": { "id": "short-cer-required" }
}
```

```bash
curl -X POST http://127.0.0.1:8000/api/library/games -H "Content-Type: application/json" -d '{"game_id":"traits-short","title":"Characteristics and Traits (short)","engine":{"id":"founders"},"pack":{"id":"founders-bio2e-12-2"},"settings":{"id":"short-cer-required"}}'
```

Leaving out a `version` uses the latest one. The game is refused if the pack is for another engine, if the settings focus on misconceptions the pack doesn't have, or if a rule isn't valid.

### Approving

Click **Approve** on the Library page, or call `POST /api/library/{kind}/{id}/v/{version}/approve`. A game can only be approved after its engine, pack, and settings versions are approved; if one isn't, the error names it. Approved games appear on the students' start page.

### Generating a game from a textbook section

This needs Claude credentials on the server. `GET /api/instructor/status` tells you whether the pipeline is available, and why not if it isn't.

**1. Preview the section's concepts.** `POST /api/instructor/preview-concepts` with `{"section": "12.2"}`.

```bash
curl -X POST http://127.0.0.1:8000/api/instructor/preview-concepts -H "Content-Type: application/json" -d '{"section":"12.2"}'
```

The first preview of a section takes a few minutes while Claude maps it; after that it is instant. The response lists the section's concepts. Concepts marked `computed` have a genetics adapter, so the game can compute their answers; only those can become Founders habitats. The others are kept for reference. `counts` summarizes this (for §12.2, 9 of 12 are computed), and `warnings` flags anything a reviewer should look at.

**2. Start a run.** `POST /api/instructor/runs`:

```json
{
  "schema_version": "0.1",
  "section": "12.2",
  "concepts": ["monohybrid-cross", "incomplete-dominance", "codominance", "x-linked"],
  "engine": { "existing": "founders" },
  "settings": { "id": "short-cer-required" },
  "game_id": "snapdragon-island",
  "title": "Snapdragon Island",
  "theme": { "species_name": "reefling", "species_description": "A fictional reef fish." },
  "notes": "Keep habitat descriptions to one sentence."
}
```

```bash
curl -X POST http://127.0.0.1:8000/api/instructor/runs -H "Content-Type: application/json" -d '{"schema_version":"0.1","section":"12.2","engine":{"existing":"founders"},"game_id":"snapdragon-island","title":"Snapdragon Island"}'
```

- **`concepts`**: which concepts to build habitats from. Leave it out to use every computed concept. Founders needs at least two computed concepts.
- **`settings`**: the preset to pair with (default `default`).
- **`theme`** (optional): the species must be fictional, never human.
- **`notes`** (optional): anything else for the builder.

The response gives the run's `id`. The run continues in the background.

**3. Follow the run.** `GET /api/instructor/runs/{id}` shows its `status` (`queued`, `running`, `succeeded`, or `failed`), the current `stage` (extract, concepts, pack, save), and a `report` for each stage.

- **Succeeded:** the new pack and game are in the library as drafts (`report.outputs` names them). Play the game from the Library page to check it, then approve the pack, the settings if needed, and the game.
- **Failed:** `error` says what went wrong, and the failed stage in `report` lists every problem Claude's last attempt had. Common causes are a section with too few computed concepts, or content that kept failing the textbook checks.

**4. Try again with changes.** `POST /api/instructor/runs/{id}/duplicate` returns the run's request with a new game ID and title. Edit it and send it to `POST /api/instructor/runs`.

Every pack the pipeline builds passes the same checks as the hand-built §12.2 pack: every citation is a real textbook passage, every answer is computed by the adapters, the section's off-limits topics never appear, and every habitat can actually be reached in play. Generated games still deserve a playthrough before you approve them.

### Creating a new kind of game

Instead of building another Founders island, a run can ask Claude to write a new kind of game (a new **engine**) from your description of the gameplay. Start a run as above, with `engine` describing the game:

```json
{
  "schema_version": "0.1",
  "section": "12.2",
  "concepts": ["monohybrid-cross", "incomplete-dominance", "codominance"],
  "engine": {
    "new": {
      "name": "Cross Duel",
      "description": "Each round, three crosses are on the table. The student picks one and predicts how likely a phenotype is; the rival then claims one of the remaining crosses."
    }
  },
  "game_id": "cross-duel-traits",
  "title": "Cross Duel: Characteristics and Traits"
}
```

The run gets an extra **engine** stage before the pack. Claude writes the game's rules, its screen, and a pack for the section. Before anything is saved, the new engine must pass automatic checks:

- **It runs:** the code loads and follows the framework's game interface.
- **Its pack is sound:** every citation is a real textbook passage, it uses only the concepts you selected, and it avoids the section's off-limits topics.
- **It plays:** four simulated games, with a student picking random legal moves, all reach the end without crashing or getting stuck. Unknown moves are refused, and every explanation the rival gives passes the textbook check.
- **Its screen builds**, if the server has Node.js.

If a check fails, the problems go back to Claude for another try (up to two). A run that still fails reports every problem from the last try.

**What you get:** a draft engine, a draft pack, and a draft game, all named in the run's `report.outputs`. Open the game from the Library page (or `/instructor/preview/<game id>`) and play it through before approving. Approve the engine, the pack, and the game; students then see it on the start page.

**How it plays:** the engine's own screen appears in the middle of the page, and the rival's explanations, with clickable textbook citations, appear beside it. If the screen couldn't be built, the page lists the legal moves as buttons instead, so the game is still playable. Generated games play the scripted rival; the AI rival is for Founders.

**Reusing an engine:** once an engine exists, start another run with `"engine": {"existing": "cross-duel"}` to build a new pack for it (another section, or another title). The new pack goes through the same checks.

Write the description in plain terms: what the student does each turn, what the rival does, and how points are scored. Every answer in a generated game is still computed by the genetics adapters; Claude only writes the rules and the screen.

## Troubleshooting

| What you see | What to do |
|---|---|
| The AI rival toggle is greyed out | The server has no Anthropic credentials, or `FOUNDERS_LLM=0` is set. Hover over the toggle for the reason. |
| Instructor API calls return 503 | The pipeline has no Anthropic credentials, or `FOUNDERS_PIPELINE=0` is set. `GET /api/instructor/status` gives the reason. |
| A game isn't on the start page | It is still a draft. Approve it and its parts on the Library page. |
| "approve these before game ..." | Approve the listed engine, pack, or settings version first. |
| A run shows "the process running it stopped before it finished" | The server (or script) running it was stopped. Start it again with **duplicate**. |
| "no games entry ..." when opening a game | The link points at a game that doesn't exist on this server. Go back to the game list. |
| A new engine's run failed at the **engine** stage | Read the failed stage's issues. Common causes: the description asks for something the genetics adapters can't compute, or the game never ends. Rephrase the description and start again with **duplicate**. |
| A generated game's screen is blank | Open the game in a regular browser (Chrome, Edge, Firefox, Safari); some embedded browsers block the sandboxed frame the screen runs in. |
| A generated game shows a list of moves instead of a screen | The server had no Node.js when the engine was made, so its screen wasn't built. The game still plays. |
