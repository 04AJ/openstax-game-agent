# Adding an engine

An **engine** is a kind of game: its rules, its screen, and the shape of its content packs. This guide is for teammates who want to add one (Bloodlines, Allele Arena, Gene Poker, a Civ-style game, or anything else). For how the framework fits together, see [developer-docs.md](developer-docs.md).

There are two ways to get an engine:

- **Have Claude write it.** On the instructor's Generate page, rank the engines for your section and research a new kind of game, or choose **A new kind of game** and describe the gameplay. Claude writes every file below, and the same automatic checks run before anything is saved. See the [user guide](developer-docs.md#creating-a-new-kind-of-game). This is the quickest way to try an idea.
- **Write it yourself**, as described here. Do this when you want full control of the rules or the screen. A hand-written engine runs exactly like a generated one, in the sandbox. There are no built-in engines: every engine, hand-written or generated, is a library entry and plays a scripted rival.

Either way, two rules hold:

- **The textbook is the ground truth.** Every answer comes from the section's textbook facts (`self.pack.facts`) or, for the few topics that have one, a calculator (`core.calculators`). Never write an answer, a name, or a number into the engine or its pack: a pack item names a fact (`"fact": "mitosis-order"`), and the engine reads the answer from it.
- **No hardcoded genetics.** An engine for §12.2 may use the genetics calculator. Anything meant for other sections works from facts.

## The files

An engine is one folder. Copy a reference engine and change it:

- `games/examples/cycle_sprint/` (§10.2): every answer comes from textbook facts. Start here unless your game computes outcomes.
- `games/examples/punnett_duel/` (§12.2): every answer comes from the genetics calculator.

The shipped games' engines (`games/shipped/<game id>/engine/`) are complete generated examples too: Heart Courier (facts, levels of questions along a route) and Hex Settlers (the genetics calculator on a hex board).

| File | What it holds |
|---|---|
| `manifest.json` | `engine_id`, `name`, `description`, `genre`, `content` (what packs are made of; see below), `entry: "engine.py"`, `pack_schema`, `example_pack`, `score_field` (the rival's move-score field), `ui: "ui"`, and the instructions: `how_to_play` (2 or 3 short `{title, body}` steps: the goal, then the controls), `tips` (one per student move type, plus optional `start`, `rival`, `wrong`, `end`), `move_names` (each student move type -> its button's name), `gameplay_loop` (two or three sentences for instructors: what the student does each round, what the rival does, how points are scored), and `win_condition` (one sentence: how the game ends and who wins, including any early end). |
| `engine.py` | `class Game(BaseGame)` and `validate_pack(pack)`. Only the standard library and `core.*` may be imported. |
| `pack.schema.json` | The JSON Schema for your part of a pack (for Cycle Sprint, `track`). The common envelope is checked separately. |
| `example-pack.json` | A complete pack for one section. The gates play it. |
| `ui/Game.tsx` | The screen: a React component. |

**Instructions are required, and short.** Write them the way the reference manifests do. `how_to_play` is the startup tutorial: 2 or 3 steps (titles up to 40 characters, bodies up to 140), the goal in one sentence and then the basic controls. `tips` explain the rest while the student plays, each up to 140 characters and shown once: one per move type, naming its button (which `move_names` records), and optionally `start`, `rival`, `wrong` (log graded student actions with `correct` in the event data), and `end`. Numbers that are rules are placeholders, such as `{rounds}` or `+{correct_points}`, so a settings preset that changes them changes the text. Describe the rules, never the content: no textbook answer, quote, or stage order. Don't write a claim-evidence-reasoning step; the play page adds one when the settings ask for it. Write `gameplay_loop` and `win_condition` under the same rules; instructors read them on the run page. The gates check all of this, and an engine without instructions can't be approved.

**Log what each answer was.** Every graded student event carries `correct` (true or false), `prompt` (the question as the student saw it, never containing the answer), and `expected` (the right answer, in the same form as the student's). The instructor dashboard shows each common wrong answer beside its question and the right answer. Cycle Sprint and Punnett Duel show how.

`content` in the manifest tells ranking what a pack needs, for example `{"fact_kinds": ["ordering", "definition"], "min_facts": 6, "calculators": []}`. The fact kinds and their fields are listed in `core/facts.py` (`KINDS`): definition, sequence, ordering, classification, property, function, location, cause and effect, comparison, quantity, and example.

## The pack

A pack is the envelope plus your own items:

```json
{
  "schema_version": "0.1",
  "game": "cycle-sprint",
  "pack_id": "cycle-sprint/bio2e-10-2",
  "title": "Cycle Sprint: The Cell Cycle",
  "section": "10.2",
  "concepts": "concepts.json",
  "source": {"extract": "extract.json", "commit": "89c14e6d065606fdbe1e696ce2e8d9612a080147"},
  "license": {"name": "CC BY-NC-SA 4.0", "url": "...", "attribution": "..."},
  "track": [
    {"id": "interphase-fill", "ask": "fill", "fact": "interphase-grows-and-replicates", "field": "subject"},
    {"id": "prophase-choose", "ask": "choose", "fact": "prophase-definition"},
    {"id": "mitosis-order", "ask": "order", "fact": "mitosis-order"}
  ]
}
```

Facts come from the section's concept map (`packs/concepts/bio2e-10-2.concepts.json` for §10.2, or any map the pipeline made). Every pack is checked for the envelope, your schema, provenance (each `fact`, `facts`, `concept`, `passage`, and `citations` value must exist), and the section's off-limits terms, and then by your `validate_pack`.

## The engine

`core/engine_base.py` `BaseGame` does the shared work: ids and seeds, rounds and game over, settings (rule overrides, the claim-evidence-reasoning check, concept focus), the event log, the grounding check on every explanation, and the student's view. You write the rules:

| Member | What it does |
|---|---|
| `ENGINE_ID`, `RULES` | Your id, and every number in the rules. `RULES` must include `"rounds"`. Settings presets can override any key; read them as `self.rules[...]`. |
| `setup()` | Build the starting state from `self.pack`. Use `self.rng` for randomness, so games replay from their seed. |
| `student_moves()` | Every legal student action right now, each a complete action dict. The fallback screen and the gates pick from these. |
| `apply_student(action)` | Apply one action. Raise `ValueError` for anything illegal, before changing anything. Call `self.reasoning_bonus(action)` first if the action can carry reasoning. Return the explanation the student is owed, or `None`. |
| `opponent_moves()` | The rival's legal moves, each `{"id": ..., <score_field>: n}`, plus `{"id": "pass"}`. The scripted rival (`games/scripted.py`) plays the highest score, or passes when nothing scores above 0, so the scores you give are how your rival plays. |
| `apply_opponent_move(move_id, source)` | Apply the rival's move. Pass `source` to `log_event`. |
| `end_round()` | Optional: anything after both turns. |
| `finished()`, `winner()` | Optional: end the game before the rounds run out ("first to empty their hand wins"), and decide the winner by your rules instead of by score. |
| `scores()` | `{"student": n, "opponent": n}`. |
| `reasoning_asked(action)`, `reasoning_prompt()` | Optional: tier claim-evidence-reasoning by level or difficulty. `reasoning_asked(action)` says whether a question asks for CER (`action` is the answer being applied, or `None` for the turn as a whole; default: every question); `reasoning_prompt()` says what the boxes ask when it isn't the question itself. Punnett Duel asks once at the end of its probability rounds, then on every Punnett square; Cycle Sprint asks only on its harder match and order spaces, and marks them in its view so the screen knows. |
| `view_state()` | Your part of what the screen gets, as JSON. Never include an answer the student hasn't earned. |

Read answers from the textbook with `self.pack.facts`: `get(id)`, `value(id, field)`, `order(name)` (a sequence's items in order), `for_concept`, and `of_kind`. Explain each answer with `core.grounding.fact_request`:

```python
lead = f"{'Right!' if correct else 'Not quite.'} The answer is {right}."
return fact_request(self.pack, card["id"], [card["fact"]], kind="answer", lead=lead)
```

`fact_request` builds an explanation that quotes the textbook word for word and cites its passage. It passes the grounding check by construction, and the scripted rival shows it after the student's turn. Don't write your own explanation text with facts in it: the grounding check refuses claims that don't match the textbook.

`validate_pack(pack)` returns the problems only your engine can see, for example "a position card's position is past the end of its ordering" or "too few cards for the rounds".

## The screen

`ui/Game.tsx` default-exports `Game({ view, act, passage, busy, error })`:

- `view` is the game's state: `view.state` is your `view_state()`, plus `round`, `rounds`, `scores`, `over`, `winner`, `student_moves`, `cer`, and `events`.
- `act(action)` sends one student action.
- `passage(id)` fetches a textbook passage.
- `busy` and `error` report the last action.

The play page around it shows the round, the score, **Home** and **New game**, and the rival's explanations with clickable citations, so your screen doesn't need them. The screen runs in a sandboxed iframe and can't make network requests. Import only React, `./bridge` (types), and `./kit`, the **screen kit** (`web/engine-host/kit.tsx`): the app's look (`web/src/styles.css`) as pieces to build with, with its colors in light and dark mode (`kit.css`, which every screen gets). It has the layout (`Screen`, `Panel`, `Hud`, `Coach`, `GameOver`), the board (`Board`, `Target`, `Piece`, `Tag`, `TextLines`, `CreatureShape`, and `useBoardSpace` with `fitGrid` or `boardWidth`, which size the board for the room it has, so it fills the screen at any width), and the controls (`Choices`, `Card`, `AnswerGrid`, `Legend`). Use its colors (`C.student`, `topicColor(view, concept)` for the section's topics, `category(i)` for other kinds of content), never hex values. Every view has `topics`, a dictionary from each concept to its own color of the kit's twelve (`core/topic_colors.py`), so a topic looks the same in every game. If `view.cer.mode` isn't `"off"`, add `<Reasoning>` and send the action with `withReasoning`. Both reference engines' `Game.tsx` are reference screens for how to use the kit, not for what to draw: Cycle Sprint's race along a path with four kinds of question, and Punnett Duel's card table with a Punnett square. Draw your section's own things (structures, stages, cards, tokens), and use `CreatureShape` only when the game's pieces are organisms whose traits the student reasons about. A brief's `screen` design (researched, or from the screen builder: layout, board, pieces, clicks, focus, colors and symbols) says what the generator should build. Without a built screen, the play page lists the legal moves as buttons, so the game still plays.

## Checking and adding it

Save this as a script, set the four paths at the top, and run it from the repository root with `.venv/Scripts/python <script>`:

```python
import json
from pathlib import Path

from core.sandbox.gates import run_gates
from core.sandbox.ui_build import build_ui
from games.builtins import open_library

ENGINE = Path("games/examples/cycle_sprint")          # your engine folder
CONCEPTS = json.loads(Path("packs/concepts/bio2e-10-2.concepts.json").read_text(encoding="utf-8"))
EXTRACT = json.loads(Path("content/extracted/bio2e-10-2.json").read_text(encoding="utf-8"))
PACK = json.loads((ENGINE / "example-pack.json").read_text(encoding="utf-8"))

report = run_gates(ENGINE, PACK, CONCEPTS, EXTRACT)
print("gates:", report.issues or "passed", report.games)
print("ui:", build_ui(ENGINE) or "built")             # needs Node.js; skip it to use the fallback screen

from core import config
library = open_library(config.library_root(config.db_path()), config.db_path())
manifest = json.loads((ENGINE / "manifest.json").read_text(encoding="utf-8"))
files = {p.relative_to(ENGINE).as_posix(): p.read_bytes() for p in ENGINE.rglob("*")
         if p.is_file() and p.name != "manifest.json" and "__pycache__" not in p.parts}
engine = library.put_engine(manifest, "draft", files=files)
pack = library.put_pack("cycle-sprint-10-2", PACK, CONCEPTS, EXTRACT)
game = library.pair("cycle-sprint-10-2", "Cycle Sprint: The Cell Cycle",
                    (engine.id, engine.version), (pack.id, pack.version), ("default", None))
print("saved:", engine.id, engine.version, pack.id, pack.version, game.id, game.version)
```

The gates are the same checks generated engines pass:

1. **Conformance:** `engine.py` loads in the sandbox, `Game` is a `BaseGame` with its hooks and `RULES`, and `validate_pack` exists.
2. **Example pack:** it passes the common checks and your `validate_pack`.
3. **Simulated games:** 4 seeded games, a student picking random moves from `student_moves()` against the scripted rival. Each must end within 200 actions with no crash, hang, or refused legal move, unknown action types must be refused, and every explanation must pass the grounding check.
4. **Instructions:** every move the games offered has a tip that names it by its `move_names` name, rule numbers are placeholders (in the steps, the tips, `gameplay_loop`, and `win_condition`), and no instruction text gives away a textbook answer.

Fix whatever the report lists and run it again. Saving refuses a pack that fails its checks, and each save creates a new version, so running the script twice is safe.

The script saves drafts to the same library the server uses (it can stay running). Open **Instructor → Library**: the game's name links to an **Imported** run made for what the script saved, where you can preview the game and approve the engine, pack, settings, and game with **Approve all**. After that, the engine appears under **An existing engine** on the Generate page, and the pipeline can build packs for other sections with it. To have every clone of the repository start with the game, run `.venv/Scripts/python -m games.ship <game id>` and commit `games/shipped/` (see Shipped games in [developer-docs.md](developer-docs.md)).

## Tests

Add a test like `tests/sandbox/test_fact_engine.py`: run the gates on your example pack, play a game in the sandbox and check that explanations quote the textbook, and break your pack on purpose to check that `validate_pack` catches it. Run `.venv/Scripts/python -m pytest`.

## Quick checklist

- Every answer is read from `self.pack.facts` or a calculator; no answers in the code or the pack.
- Every number is in `RULES`.
- Illegal actions raise `ValueError` before changing anything.
- Each answered turn returns a `fact_request` (or a calculator `ExplanationRequest`).
- `view_state()` hides what the student hasn't earned.
- `how_to_play` is 2 or 3 short steps (the goal, the controls), and `tips` has one per move, named as on the screen, with rule numbers as placeholders.
- `gameplay_loop` and `win_condition` describe a round and the end of the game for instructors, with the same placeholders.
- The gates pass, the screen builds, and a playthrough in the preview (with **❓ How to play**) feels right.
