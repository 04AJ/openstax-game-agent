# User guide

This guide is for the people who use the games: **students**, who play them, and **instructors**, who build them from the textbook and decide which ones students see. For how the code works, see [docs.md](docs.md).

Every instructor task has a page in the app; the [appendix](#appendix-the-api) lists the API calls behind them for scripting. To write a new kind of game by hand instead of with Claude, see [add-an-engine.md](add-an-engine.md).

## Starting the server

Someone on the team runs the server once; everyone else uses it in a browser. The first time, set it up as the [README](../README.md#setup) describes. Then:

```bash
.venv/Scripts/python -m uvicorn server.main:app
```

Open http://127.0.0.1:8000.

With Docker, `docker compose up --build` does the setup and starts the server in one step. In that case everything the server stores is in a Docker volume instead of `data/`; see the [README](../README.md#or-run-it-in-docker).

To use Claude, give the server Anthropic credentials before starting it: set `ANTHROPIC_API_KEY`, or run `ant auth login`. Claude powers two things:

- the **AI rival** in games (without credentials, students play the scripted rival);
- the **pipeline** that builds new games from a textbook section (without credentials, instructors can still manage the library, open and approve runs, edit settings, pair games, and rank engines by score, but can't generate games).

Everything the server stores is in the `data/` folder: the event log (`data/game-agent.sqlite`), the library of games, and pipeline runs. The instructor dashboard reads the event log.

## For students

### Choosing a game

The start page lists every game your instructor has approved. Each one covers one textbook section. Click **Play** on a game to open it.

Your game is saved in the browser: if you close the tab and come back to the same game, you continue where you left off. Each game is saved separately. To start over, press **New game** in the top bar. **🏠 Home**, at the top of every game (and on its loading screen), takes you back to the list of games; your game stays saved, so you can come back to it.

### Playing Founders

Founders works the same way in every game built on it: breed colonies, predict the offspring with a Punnett square, and settle habitats. A three-card **❓ How to play** walkthrough (the goal and the controls) opens the first time (reopen it from the top bar), tips explain each move the first time you make it, and [each turn](#each-turn-in-founders) below explains every move. What changes from game to game is the content (the species, its traits, and the habitats) and the settings your instructor chose:

- **Game length and starting supplies** can differ. The top bar shows the current round out of the total.
- **Explaining your thinking** (claim, evidence, reasoning) can be:
  - **optional**: write at least the shown number of characters in each box to earn the bonus;
  - **required**: the **Breed** button stays disabled until all three boxes are long enough, and you still earn the bonus;
  - **off**: the boxes don't appear.
- **The rival's trade offers** may focus on particular concepts your instructor chose.

The rival explains every cross and cites the textbook. Click a citation to read the passage word for word. The header shows the section the game covers.

#### Each turn in Founders

You and an AI opponent settle an island hex by hex. To settle a new hex, you breed two of your colonies, and you have to predict the offspring first. You can play against Claude (the AI rival) or a scripted rival, and switch with the **Rival** toggle in the top bar; if Claude is unavailable or its explanation fails the textbook check, the scripted rival steps in automatically.

1. **Pick two colonies with the same trait** from **Your colonies**. The breeding lab opens. Animals that look the same can have different genotypes.
2. **Guess each parent's genotype.**
3. **Fill in the Punnett square:** tap each box and choose what that offspring looks like. The game counts your boxes into your predicted ratio; adjust it with − / + if you think differently. For eye color, which is X-linked, you predict daughters and sons separately.
4. **Choose where to settle:** click a glowing hex on the map, or pick one in the list. Each habitat accepts only one look.
5. **Optionally explain your thinking** as a claim, evidence and reasoning, for a bonus.
6. **Press 🧬 Breed and settle.** If the offspring has the look the habitat needs, it settles the hex and starts producing supplies. If not, it joins your harbor as a new breeding colony.
7. **Read the opponent's explanation.** Click a passage ID to read the textbook text it cites. A badge shows who wrote it: **✨ Claude · textbook-checked**, **📜 Scripted**, or **↩ Template** (Claude's version failed the check, so the template is shown instead).

Habitats come in three tiers. Settling more hexes unlocks the next tier's habitats and recruits; the top bar shows how many more you need.

Your other actions are a **test cross**, which reveals a hidden genotype; **recruiting** a certified breeder with a known genotype; and **passing**. Every few rounds the opponent offers a trade. Be careful, because the animals it offers may hide recessive alleles. The game lasts 16 rounds. Your score is your supplies plus 2 points for each colony that is producing.

### Other kinds of games

Your instructor can also create new kinds of games, each with its own rules and screen. They work the same way: the game's screen is in the middle, the top shows the round and the score, and the rival's explanations appear beside the screen with textbook citations you can click. If a game shows a list of moves instead of a screen, click a move to play it.

Every game explains itself in short pop-ups. The first time you play a kind of game, two or three **❓ How to play** cards open: the goal, then the controls (click **Skip** to start straight away; reopen them any time with **❓ How to play** at the top). Then, while you play, a 💡 tip in the corner explains each move the first time you make it, what the rival just did, and your first wrong answer, with this game's own numbers. Each tip shows once; click **Got it** to close one, or **Turn off tips** to stop them.

## For instructors

Open http://127.0.0.1:8000/instructor, or click **Instructor** on the start page. For a picture of what happens behind these pages, and of where Claude is used and how its work is checked against the textbook, see [Agents and data flow](agents.md). The tabs across the top are the six instructor pages:

| Tab | What you do there |
|---|---|
| **Library** | See everything the server has, every version of it, and approve drafts. |
| **Generate** | Build a new game from a textbook section with Claude. |
| **Runs** | Every run: how each library version was made, its results, a preview, and approval. |
| **Settings** | Create settings presets (game length, supplies, the claim-evidence-reasoning check, concept focus). |
| **Pair** | Combine an engine, a pack, and a settings preset into a game, without Claude. |
| **Dashboard** | See how the class does per chapter: which topics to reteach, what students get wrong, and whether practice is helping. |

**Student view** at the top right goes back to the start page.

### How the library works

A playable game (**game data**) combines three parts:

| Part | What it is |
|---|---|
| **Engine** | A kind of game: its rules and screen. Founders is built in; Claude can write new ones. |
| **Pack** | Game content built from one textbook section: for Founders, the species, its traits, habitats, map, and trades. |
| **Settings** | A preset for game length, supplies, the claim-evidence-reasoning check, and concept focus. |

Everything starts as a **draft**. Students see a game only once it and all three of its parts are **approved**.

Nothing in the library is ever overwritten. Changing something creates a new version, and a game always plays the exact versions it was created with. So publishing a new settings version never changes a game students are already playing.

The server always has a built-in, approved Founders game for §12.2 (Characteristics and Traits): the `founders` engine, the `founders-bio2e-12-2` pack, the `default` settings, and the `founders-bio2e-12-2` game data. It also starts with the approved generated games kept in the repository (`games/shipped/`): Heart Courier (§40.3), Helixle (§14.3) and Hex Settlers: Island Crosses (§12.2). Your own versions of them are never replaced. To share a game you made and approved with everyone who clones the repository, run `.venv/Scripts/python -m games.ship <game id>` and commit `games/shipped/`.

### Library

The **Library** tab has four lists: **Game data**, **Packs**, **Settings**, and **Engines**. Each row shows the newest version, whether it is a draft or approved, and a short summary (for a game, which engine, pack, and settings versions it pins).

- **The name** links to the run that made that version, the same page the Runs tab opens. Everything that needs approving can be approved there: a game's run lists its engine, pack, and settings too, and **Approve all** approves every draft among them.
- **Play** opens an approved game; **Preview** opens a draft one, so you can try it before students see it.
- **Approve** publishes the newest version if it is a draft.
- **Versions** lists every version, newest first, with its date and which version it was made from. Each version number links to its own run, and older drafts can be approved from there too.

A game can only be approved after its engine, pack, and settings versions are approved; if one isn't, the error names it.

An engine can only be approved if it has instructions on how to play. Engines made before instructions were required show a red **no instructions** tag and an **Add instructions** button instead of **Approve**. Engines whose instructions are the older, longer kind show an orange **long instructions** tag and a **Shorten instructions** button; students can still play them. Either way, Claude reads the engine's code and screen and writes the short tutorial and tips (a few cents, a few seconds), the same checks run, and the result is the engine's next draft version. Preview a game on it to read them, then approve the new version. This needs Claude credentials and a pack for the engine.

### Generating a game from a textbook section

This needs Claude credentials on the server. If the server has none, the **Generate** page says why and points you to **Pair** instead, or to Claude Code.

**Without credentials, in Claude Code:** open this repository in Claude Code and run `/game-pipeline` (and `/game-research` to find or research a kind of game first). It asks for the same choices as this page (section, concepts, kind of game, settings, title), stops after the concept map so you can choose concepts, after any generated adapters (see below), after the design of a new kind of game, and again after writing it. Each document passes the same checks as on this page. When it's done, the run appears on the **Runs** page with its drafts: preview and approve it there as below. The run page shows no cost, since nothing used the API.

The page has three parts:

**1. Textbook section.** Type a section number (for example `10.2`) and click **Preview concepts**. Any section of the book works. The first preview of a section takes a few minutes (3 to 7 for the sections of chapter 10) while Claude maps it; after that it is instant until the server restarts. The server maps it in the background, so you can leave the page: preview the same section again later to pick up the result, without paying to map it twice. The page then lists the section's concepts, each with badges:

- **N facts** (blue): how many textbook facts Claude found for the concept, each checked against a word-for-word quote. Every answer in a game is one of these facts.
- **calculator** (green): the concept's answers can also be computed, for example a Punnett-square cross. Only a few topics have one.
- **no facts** (grey): nothing a game can ask about. These can't be selected.

Every concept with facts or a calculator can be played, and all of them start selected. The line above the list counts them and the section's facts (for example, 7 of 7 concepts and 82 facts for §10.2; the counts differ a little each time Claude maps a section). Untick the concepts you don't want; **Select all playable** ticks them all again. Founders needs at least two concepts with a calculator. Any warnings from the concept map are listed under the concepts.

**2. Kind of game.** Choose **An existing engine** (Founders, or an engine Claude wrote earlier), or **A new kind of game** (see [below](#creating-a-new-kind-of-game)). Not sure which? See [Finding the best kind of game](#finding-the-best-kind-of-game).

**3. Settings and name.**

- **Settings preset:** the preset the game uses (`default` unless you made others on the **Settings** page).
- **Title:** what students see on the start page. The **Game id** fills itself in from the title; change it if you like (lowercase words joined by hyphens).
- **Organism** (optional): a fictional organism for games that have one, with a short description. Never a human.
- **Notes for the builder** (optional): anything else for Claude, such as "Keep card prompts to one sentence."

The page lists anything still missing above the **Start the run** button. Click it, and the run's page opens.

### Finding the best kind of game

On the Generate page, open **Find the best-fitting kind of game** (under "2. Kind of game"). Type part of the book and click **Rank engines**:

- a section: `12.2`;
- a chapter: `12` or `chapter 12`;
- a unit: `unit 3`;
- or a topic, matched against unit, chapter, and section titles and glossary terms: `genetics`, `blood types`.

The box starts with the section from part 1. The answer is instant and free. It shows:

- **What this part of the book offers a game.** Every answer in a game comes from the textbook: facts it states (definitions, stage orders, categories, functions, causes and effects, and so on), and, for a few topics such as inheritance, a calculator that computes outcomes. A section that already has a pack, or that you've previewed since the server started, is judged by its concept map; other sections are estimated from their glossary terms and learning objectives.
- **Every engine, best fit first**, with a fit score out of 100: how much of a pack each section here could supply for the engine (the kinds of facts or the calculator its games are made of), plus a bonus when the engine was built for similar topics and another when it already has a pack for a section here.

Each engine shows its genre, its fit score, what its games are made of (fact kinds in blue when this part of the book states them, grey when it doesn't; **calculator** for engines that compute answers), and, for a chapter or unit, which sections could supply a game.

When the server has Claude credentials, Claude also judges the ranking (the **Ask Claude** box is ticked by default): it reorders the engines by how well their gameplay suits the sections' learning objectives, marks each **Claude: fits** or **Claude: doesn't fit**, gives a reason, and, if nothing fits well, suggests a new kind of game. This takes about a minute and costs a few cents (the page shows the estimate). Untick the box for the instant, free score alone. Claude can't change the scores, and it can't call an engine a fit when the section can't supply its content.

**When no engine fits** (Claude says none does, or, without Claude, none scores 60 or more), the page says so and offers **Research a new kind of game**. Claude searches the web for game genres and gameplay that suit these sections (game-based learning studies, classroom games for the topic, well-known turn-based games) and proposes 2 or 3 designs, best first. It takes a minute or two and needs Claude credentials; the page shows what it cost. Each design is a brief for the new engine:

- its genre and a name;
- the gameplay: what the student does each turn, what the rival does, how points are scored, and how it ends;
- **Made of:** the kinds of textbook facts (and any calculator) its games are made of;
- **Answers:** how each correct answer and the wrong choices come from those facts;
- **Teaches:** the learning objectives it covers, in the book's words;
- **Screen:** what the student sees and clicks;
- why it fits these sections and the games it borrows from;
- its sources, as links (only pages Claude's searches actually found).

Pick the section to **Build it for** (a game covers one section; it starts on the best match), then:

- **Approve and generate** starts a run for a new kind of game built to that brief, using the settings, title, and species in the form (the title defaults to the design's name and the section). The run page opens, and the run goes through the usual checks for new engines, plus one more: the example game may use only the kinds of facts the brief names. Nothing is built until you approve.
- **Edit it in the form first** copies the design into "A new kind of game" so you can change it before starting the run yourself, and keeps the design's brief with it (see [Creating a new kind of game](#creating-a-new-kind-of-game)). It also switches part 1 to the **Build it for** section, so click **Preview concepts** for that section before you start.

If an engine does fit, you can still click **Research a new kind of game anyway**.

Then, for the ranked engines:

- **Use this engine** picks it in the form.
- For a chapter or unit, click a section (for example **§12.3**) to use it: a game covers one section. You'll need to preview its concepts again.
- **Describe a new kind of game instead** switches the form to a new kind of game.

If Claude suggested a new kind of game, **Describe a new kind of game instead** starts from that idea, which you can edit.

Any part of the book can become a game, since every section states facts. Only a part with no glossary terms, learning objectives, or concept map at all gets a note saying there's nothing to build from.

### Following a run

Every library version has a run, so every one has a page. The **Runs** tab lists them, newest first, with a filter by kind (generated runs are shown first):

| Kind | Made by | Its page shows |
|---|---|---|
| **Generated** | the Generate page | the stages, cost, drafts, **Preview the game**, and **Approve all** |
| **Paired** | the Pair page | the engine, pack, and settings it pins, **Preview the game**, and **Approve all** |
| **Settings** | the Settings page | the preset's rules and reasoning mode, and **Approve it** |
| **Imported** | anything saved another way (a script, for example), or before runs were kept | what was saved, **Preview the game** for a game, and **Approve all** |
| **Built in** | the server, from the repository | Founders' engine, pack, settings, and game, and the shipped games' engines, packs, and games, already approved |

Only generated runs need Claude; the others finish the moment their parts are saved, and every run page opens without credentials. A part that came from another run (for example the default settings in a paired game) says so, with a link to that run.

A generated run's page updates by itself while the run works. Each step takes a few minutes. It shows:

- **The stages:** extract the section, map its concepts, write and check the new engine (new kinds of game only), build the pack, and save drafts to the library. Each stage shows how many attempts Claude needed and the problems its checks found. If the concept map was made earlier for this section, the page says it was reused at no new cost.
- **Tokens and cost:** the tokens Claude used so far and an estimated cost in dollars.

When the run **succeeds**, a **Drafts** table lists what it saved (the pack and game, plus the engine for a new kind of game). Click **Preview the game** and play it through. When you're happy, click **Approve all**: it approves the engine, pack, settings, and game in that order, and the game appears on the students' start page.

Before approving, open the **Engine** and **Pack** rows to see what you're approving. Click a name or **Open ▸**; one panel is open at a time. This works on every run page, for drafts and approved versions alike, and needs no Claude.

- **The engine panel:**
  - the **gameplay loop** (what happens each round);
  - the **win condition**;
  - **where it came from:**
    - your own gameplay text and notes, word for word;
    - or, for a researched design, its genre, what inspired it, why it fits, what it's made of, and its sources (if you edited the design before starting the run, both texts are shown);
    - or "Written by hand" / "Built in";
  - the **How to play** cards students see first, and the **tips** they see while playing (each move's, and the moments: first turn, the rival's first turn, the first wrong answer, game over).

  Numbers come from the game's settings, so a short preset shows its own round count. An engine made before these fields existed says "Not written yet"; use **Add instructions** in the Library.
- **The pack panel** is the pack as a tree you can edit (the **pack editor**):
  - **The tree:** a diagram of the pack, growing to the right, that starts collapsed to the pack itself. The number on a node is how many branches it has; click it to open them (**−** closes them again). For Heart Courier, the pack opens to its levels and its route, a level to its questions, and the route to its legs. A level, and everything under it, takes the color of the concept it teaches, the same color the game uses for it. **Expand all** and **Collapse all** open or close the whole tree.
  - **Editing:** click a node to open its fields beside the tree: choices for anything with a fixed set of values (how a question asks, a level's concept or route, which field of the fact is the answer), a list of the concept map's facts for a question's fact and its wrong choices, numbers, switches, and text. You never type an answer: answers are facts you pick. For a question, the textbook's words for its fact are shown underneath, with the answer highlighted. **+ field…** adds a field the engine allows that the node doesn't have; **✕** beside a field removes it. At the top, **↑ ↓** reorder the node, **⧉** duplicates it (with a new id), and **✕** deletes it; **+ Add question** (or level, leg, ...) adds a copy of the last one to edit.
  - **The JSON tab** shows the pack's JSON as you edit, and you can edit it there too (the tree follows once it parses).
  - **Checks as you go:** half a second after each edit, the engine's own pack checks run on it. The bar says **✓ Passes the pack checks** or how many problems there are; problems are listed above the tree (**Show** opens the tree to the node and selects it), and a red **!** marks the node and every node above it. **Undo** steps back one edit; **Discard changes** goes back to the saved version.
  - **Saving:** **Save as v2 (draft)** (the next version number) is enabled once there are changes and no problems. It keeps the version you opened as it was and saves a new draft version of the pack, with the same concept map, extract, section, and license (only the content and title change). If the run page has a game that plays the pack, a new draft version of the game is saved too, playing the edited pack with the same engine and settings. You land on the new **Edited** run, where you can **Preview the game** and **Approve all**. Until you approve it, students keep playing the approved version.

When the run **fails**, the error at the top says what went wrong, and the failed stage lists every problem from Claude's last attempt (earlier attempts are under **Earlier attempts**). Common causes are a section with too few concepts a game can use, or content that kept failing the textbook checks.

**Duplicate and edit** opens the Generate page filled in with the run's choices and a new title and game id. Change what you need and start again.

The **Runs** tab lists every run with its game, section, engine, status, and start time. Click one to open its page.

Every pack the pipeline builds passes the same checks as the hand-built §12.2 pack: every citation is a real textbook passage, every answer is a textbook fact (or computed, where a calculator applies), the section's off-limits topics never appear, and, for Founders, every habitat can actually be reached in play. Generated games still deserve a playthrough before you approve them.

### Creating a new kind of game

Instead of building another Founders island, a run can ask Claude to write a new kind of game (a new **engine**) from your description of the gameplay. On the Generate page, choose **A new kind of game**, give it a **Name**, and describe the **Gameplay** in plain terms: what the student does each turn, what the rival does, and how points are scored. For example:

> Each round, three question cards are on the table: a stage's place in mitosis, what a term means, or where a structure is found. The student picks one and answers from the choices; the rival then claims one of the remaining cards.

**Not sure what kind of game to make?** Click **💡 Suggest a game** (above Gameplay). Claude searches the web for game genres and gameplay that suit the section in part 1, and proposes 2 or 3 designs, best first, as cards like the ones in [Finding the best kind of game](#finding-the-best-kind-of-game). It takes a minute or two and costs about $0.50 (the cards show what it cost), needs Claude credentials, and doesn't need the concept preview first, though a previewed section gets designs matched to its real facts. On a card:

- **Use this design** fills in the Name and Gameplay, and attaches the design's **brief**: what the game is made of, how answers are found, what it teaches, and its screen. A note under Gameplay shows it. You can still edit the name and gameplay; the brief goes with the run, and the example game must use only the kinds of facts it names. **Remove** detaches it. If you change the section afterwards, the note says the design was researched for another section.
- **Approve and generate** starts the run straight away with the form's settings and title.

**Suggest again** searches again (and costs again). Changing the section clears the designs. You can leave the page while Claude searches; click **Suggest a game** again later for the same section to pick up the search still running, without paying twice.

The run gets two extra stages before the pack. First Claude **designs** the game with the concept-game-mapper: it picks one learning objective, chooses a mechanic from a pool of well-reviewed simple games whose recurring decision needs the concept (searching the web for more when none fits), scores the fit, lists the shortcuts a student could use to win without the concept and how the rules close them, and plans a few short levels, each unlocked only by showing mastery on a fresh case. Every level's answers come from the section's facts or a calculator. If no mechanic fits, the run stops and says what is missing. If you described the game yourself (rather than starting from a researched design, which already has one), Claude then **designs the screen**: what the board shows, what the pieces are, what the student clicks, and what colors and symbols mean, drawing creatures only when the game is about organisms. The run page shows it in the screen-design step. Then Claude writes the game's rules to that design, its screen, and a pack for the section. Before anything is saved, the new engine must pass automatic checks:

- **It runs:** the code loads and follows the framework's game interface.
- **Its pack is sound:** every citation is a real textbook passage, it uses only the concepts you selected, and it avoids the section's off-limits topics.
- **It plays:** four simulated games, with a student picking random legal moves, all reach the end without crashing or getting stuck. Unknown moves are refused, and every explanation the rival gives passes the textbook check.
- **Its screen builds**, if the server has Node.js.
- **It explains itself:** 2 or 3 short **How to play** cards for students (the goal, then the controls), and a tip for each move, shown the first time a student makes it. Every move's tip names its button, numbers from the rules follow the game's settings, and no step gives away a textbook answer. Students see them on the play page; check them in the preview before you approve.

If a check fails, the problems go back to Claude for another try (up to two). The run page shows each attempt's problems, and the simulated games once they pass.

**What you get:** a draft engine, a draft pack, and a draft game. Preview the game from the run page and play it through before clicking **Approve all**. In a preview, **🏠 Back to instructor** at the top returns to the page you opened it from (the run, the Library, or Pair). When the game has levels (Heart Courier, for example), a **Start at** menu beside it starts a new game at any level, so you can show each kind of question without playing through the levels before it. Students never see this menu.

**How it plays:** the engine's own screen appears in the middle of the page, and the rival's explanations, with clickable textbook citations, appear beside it. If the screen couldn't be built, the page lists the legal moves as buttons instead, so the game is still playable. Generated games play the scripted rival; the AI rival is for Founders.

**Reusing an engine:** once an engine exists, it appears under **An existing engine** on the Generate page. Pick it to build a new pack for it (another section, or another title). The new pack goes through the same checks.

Every answer in a generated game still comes from the section's textbook facts (or a calculator, where one applies); Claude only writes the rules and the screen. A teammate can also write an engine by hand and add it to the library ([add-an-engine.md](add-an-engine.md)); it then appears under **An existing engine** like any other.

### Calculations with no calculator (generated adapters)

Some sections teach a calculation the framework has no calculator for, such as a dihybrid cross or an epistasis ratio in §12.3. The concept map then marks the concept as needing an **adapter** and records every result the book states for it (9:3:3:1, 9 agouti : 3 solid color : 4 albino, ...). Claude writes the adapter, a short Python calculation, and it is kept only if it reproduces every one of those results. Until then, and if it never does, the concept is taught through its facts alone.

A kept adapter is saved in `packs/adapters/bio2e/` in the repository, **unapproved**. You can preview a game that uses it, but neither its pack nor the game can be approved for students until a person approves the adapter: read its code (`packs/adapters/bio2e/<name>.py`) against the passages it cites, check that it computes the rule rather than looking answers up, then set `"approved": true` and `"approved_by": "<your name>"` for it in `packs/adapters/bio2e/registry.json`. **Approve all** names any adapter still waiting. If the adapter's code is ever rewritten, its approval is withdrawn. Approving adapters on a page of their own is planned.

### Settings presets

The **Settings** tab lists the presets on the left. Click **New preset** to make one, or click a preset's name to make a new version of it (the id stays the same).

- **Name and id:** the id fills itself in from the name for a new preset. A **Description** is optional.
- **Rules:** override any of the engine's numbers. Type a rule name (the box suggests the rules of the engines in the library, with each engine's default) and a value; leave a value empty to keep the engine's default. **Add a rule** adds a row, and ✕ removes one. Founders' rules are `rounds` (default 16), `starting_supplies` (4), `recruit_cost` (2), `test_cross_cost` (1), `test_cross_offspring` (4), `trade_price` (2), `trade_every` (3), `prediction_bonus` (2), `contest_rounds` (2), `contest_reward` (2), `settlement_points` (2), and `opponent_min_chance` ("1/4", how likely a cross must be before the scripted rival tries it). A generated engine has its own rules, checked when the preset is paired with it.
- **Claim, evidence, reasoning:** the **Mode** is **Off** (not asked), **Optional** (earns a bonus; the default), or **Mandatory** (required to predict). **Minimum characters per part** (default 15) and **Bonus** (default 1) set the check. It is a length check only; it does not grade what students write.
- **Concept focus** (optional): concept ids, separated by commas (for example `genotype-phenotype`). The rival's trades then test only those concepts. The ids are in the concept map and in the concept preview; they are checked when the preset is paired into a game. Presets made earlier may carry a misconception focus, which is now ignored.

**Save preset** (or **Save a new version**) always creates a new draft version and a **Settings** run for it; **Approve it** publishes it. Approve a preset before using it in a game you want to publish.

### Pairing a game by hand

The **Pair** tab makes a game from parts already in the library, with no Claude call. Use it to give an existing pack different settings, for example a short version of a game with mandatory reasoning.

1. Pick the **Engine**. The **Pack** list shows only packs built for that engine.
2. Pick the **Pack** and the **Settings** preset. The newest version of each is used.
3. Give it a **Title**; the **Game id** fills itself in.
4. Click **Create the game**. Then **Preview it**, and **Approve** it when it's ready, or **Open its run** to approve it together with any parts that are still drafts.

The game is refused if the settings focus on concepts the pack doesn't have, or if a rule isn't valid for the engine; the page lists each problem.

### The class dashboard

The **Dashboard** tab shows how students do in the games, one chapter at a time. Results are anonymous and for the whole class; the games don't record who played, so a *practice session* (one game a student started) stands in for a student. The page refreshes every few seconds while it's open, so a game played in another tab shows up without reloading.

- **Chapter:** pick one of the chapters students have answered questions in.
- **Options → Include instructor previews:** your own previews (draft games, or games started at a chosen level) are left out unless you tick this.

From top to bottom:

1. **What to reteach:** one line naming the topics that need reteaching first.
2. **Two numbers:** **Practice sessions** (every time a student started a game in the chapter, replays included; it is not the number of games assigned) and **Accuracy** (the share of answers that were correct). Hover over (or tab to) a title for its definition.
3. **Topics,** most in need first, grouped by section when the chapter has several. Each shows a status, its **mastery** (the share of sessions that ended the topic with their last 3 answers right), and how many sessions and answers it rests on.
   - **Needs reteaching:** under 40% of sessions mastered it.
   - **Developing:** 40% to 70%.
   - **Mastered:** 70% or more.
   - **Not enough data yet:** fewer than 3 sessions answered it.

   **Details** opens:
   - for a topic whose answers are calculated (a Punnett cross, a probability), **tries to first right answer**: how many answers sessions usually took to get it right once, and how many never did. Calculated answers differ with every problem, so a list of wrong answers wouldn't repeat;
   - for other topics, the **most common wrong answers**: the question students saw ("Q:"), what they answered and how often, and the right answer. Answers from before questions were recorded show what the question tests ("Tests:") instead;
   - the **learning curve**, the share right on the 1st, 2nd, 3rd… answer on the topic in a session (rising means practice is helping; flat and low means reteach rather than assign more practice);
   - the topic's **learning objectives**, and **The textbook says**, which opens the textbook passage the topic comes from.

A note at the bottom says how many answers could be matched to a topic, and how many preview games are hidden.

**Why these views.** Each comes from the learning analytics literature on teacher dashboards:

- **Mastery per topic:** Aleven, Xhakaj, Holstein & McLaren (2016), [Developing a Teacher Dashboard For Use with Intelligent Tutoring Systems](https://ceur-ws.org/Vol-1738/IWTA_2016_paper4.pdf). Their Luna dashboard opens with "How many students have mastered the skills?"
- **Most common wrong answers:** Gurung, Baral, Vanacore, McReynolds, Kreisberg, Botelho, Shaw & Heffernan (2023), [Identification, Exploration, and Remediation: Can Teachers Predict Common Wrong Answers?](https://par.nsf.gov/servlets/purl/10443561), LAK23, pp. 399–410.
- **Learning curve per topic:** Martin, Mitrovic, Koedinger & Mathan (2011), [Evaluating and improving adaptive educational systems with learning curves](https://ir.canterbury.ac.nz/server/api/core/bitstreams/e95039d3-ab5f-4ceb-979b-5e3306736f18/content), *User Modeling and User-Adapted Interaction* 21(3), 249–283.

**Showing it before students have played.** Fill a separate database with a simulated class, then start the demo server, which plays from your library but logs to that database:

```powershell
.venv/Scripts/demo-class --reset
```

```powershell
.venv/Scripts/python -m server.demo
```

Open http://127.0.0.1:8001/instructor/dashboard. To show it updating live, open http://127.0.0.1:8001 in a second tab and play an approved game there. Games that ask students to type their answers (where the simulated class can't find a right answer to choose) are skipped, and the seeder says which.

## Appendix: the API

Everything the instructor pages do goes through the server's API, which is useful for scripting. The server has a built-in page for trying it: open http://127.0.0.1:8000/docs, expand an endpoint, click **Try it out**, and **Execute**. When a request is refused, the response explains why, with one line per problem under `issues`. [docs.md](docs.md) describes every endpoint.

| Task | Endpoint |
|---|---|
| List the library, or one entry's versions | `GET /api/library/{kind}`, `GET /api/library/{kind}/{id}` (`kind` is `engines`, `packs`, `settings`, or `games`) |
| Approve a version | `POST /api/library/{kind}/{id}/v/{version}/approve` |
| Save a settings preset | `POST /api/library/settings` |
| Pair a game | `POST /api/library/games` |
| Check whether generating is available | `GET /api/instructor/status` |
| Preview a section's concepts | `POST /api/instructor/preview-concepts` `{"section": "12.2"}` starts a preview job; poll `GET /api/instructor/preview-concepts/{id}` until its `status` is `done` (the concepts are in `preview`) or `failed` |
| Start, list, and follow runs | `POST /api/instructor/runs`, `GET /api/instructor/runs`, `GET /api/instructor/runs/{id}` |
| Copy a run's request to edit | `POST /api/instructor/runs/{id}/duplicate` |
| The class dashboard | `GET /api/instructor/dashboard/chapters`, `GET /api/instructor/dashboard?chapter=12` (add `include_previews=true` to count previews) |
| Rank engines for part of the book | `POST /api/instructor/suggest-engines` `{"query": "chapter 10"}` (add `"claude": false` for the free score alone) |
| Research designs for a new kind of game | `POST /api/instructor/research-game` `{"query": "chapter 10"}` starts a research job; poll `GET /api/instructor/research-game/{id}` until its `status` is `done` (the designs are in `research`) or `failed` |

A settings preset:

```json
{
  "schema_version": "0.1",
  "settings_id": "short-cer-required",
  "name": "Short game, CER required",
  "rules": { "rounds": 8, "starting_supplies": 6 },
  "cer": { "mode": "mandatory", "min_chars": 20, "bonus": 1 },
  "concept_focus": ["genotype-phenotype"]
}
```

A pairing (leaving out a part's `version` uses the newest):

```json
{
  "game_id": "traits-short",
  "title": "Characteristics and Traits (short)",
  "engine": { "id": "founders" },
  "pack": { "id": "founders-bio2e-12-2" },
  "settings": { "id": "short-cer-required" }
}
```

A generation run (`engine` can instead be `{"new": {"name": "...", "description": "..."}}`; leaving out `concepts` uses every concept with facts or a calculator):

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

(On Windows, run `curl` in Git Bash, or adapt the quoting for PowerShell.)

## Troubleshooting

| What you see | What to do |
|---|---|
| The AI rival toggle is greyed out | The server has no Anthropic credentials, or `GAME_AGENT_RIVAL=0` is set. Hover over the toggle for the reason. |
| A preview says it was forgotten when the server restarted | The server restarted while Claude was mapping the section. Click **Preview concepts** again. |
| The Generate page says it can't call Claude | The server has no Anthropic credentials, or `GAME_AGENT_PIPELINE=0` is set. The banner gives the reason. Restart the server with credentials to generate; runs, the library, pairing, and settings still work. |
| A game isn't on the start page | It, or one of its parts, is still a draft. Click its name in the Library to open its run, then **Approve all**. |
| "approve these before game ..." | Approve the listed engine, pack, or settings version first. |
| A run shows "the process running it stopped before it finished" | The server (or script) running it was stopped. Click **Duplicate and edit** and start it again. |
| The Pack list on the Pair page is empty | No pack exists for that engine yet. Build one on the Generate page. |
| "no games entry ..." when opening a game | The link points at a game that doesn't exist on this server. Go back to the game list. |
| A new engine's run failed at the engine stage | Read the stage's problems. Common causes: the gameplay needs answers the section's facts don't give, or the game never ends. Rephrase the gameplay and start again with **Duplicate and edit**. |
| A generated game's screen is blank | Open the game in a regular browser (Chrome, Edge, Firefox, Safari); some embedded browsers block the sandboxed frame the screen runs in. |
| "engine … has no instructions on how to play" when approving | Click **Add instructions** on the engine's Library row, then approve the new version it makes. |
| A generated game shows a list of moves instead of a screen | The server had no Node.js when the engine was made, so its screen wasn't built. The game still plays. |
