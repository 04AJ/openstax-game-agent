# OpenStax Game Agent: Generating Textbook-Grounded Educational Games from OpenStax Biology 2e

**Final project report, ELEC 631, Rice University, Fall 2026**

Group ARKX: Alexander Lyon, Ramadharsh Vanchinathan, Alan Johnson, and Xinghe Chen

## Abstract

Educational games can make practice more engaging, but building one for each topic of a course is slow, and games built with large language models (LLMs) risk teaching students things that are not true. We present OpenStax Game Agent, a framework that turns any section of the open textbook *Biology 2e* [1] into a turn-based game that students play against a rival. An instructor selects a section; a pipeline of Claude-based agents maps it to concepts and facts, chooses or designs a kind of game, and writes the game's code, content, and screen; and the instructor reviews and approves the result before students play it. The framework's central principle is that the textbook is the ground truth: every answer in every game is either a fact the textbook states, stored with a word-for-word quote, or the output of a deterministic calculator verified against the results the textbook states. The LLM builds games but never writes an answer key, and no LLM runs while students play. Deterministic validation, a sandbox that plays simulated games, and a grounding check on every explanation enforce this. The project began as a single hand-built genetics game and was generalized, over the semester, into a section-independent pipeline that runs either through the Anthropic API or as agent skills in Claude Code. The framework currently ships three generated games covering Mendelian inheritance, DNA replication, and the circulatory system, along with an instructor dashboard. We describe the system's design and how it evolved, report what has been demonstrated so far, and outline a crossover study to evaluate its effect on learning.

## 1. Introduction

Introductory biology asks students to apply concepts, not only to recall them: to predict the offspring of a genetic cross, to trace a molecule through a pathway, or to explain why a cell divides when it does. Games are a natural setting for this kind of practice, since each move can require applying a concept and the outcome gives immediate feedback. In practice, though, each game must be designed and built by hand for a particular topic, which limits how much of a course can be covered.

Large language models could lower this cost by generating game content directly from course materials. They also introduce a serious risk. An LLM can state a wrong ratio, misquote a definition, or drift into material the course has not covered, and a student practicing against a confident but incorrect game may learn the error. For an educational game, correctness is not optional: a game can only show a student where their reasoning went wrong if it is right itself.

This project asks whether an LLM can build educational games for any section of a textbook while being kept entirely out of the answers. Our approach treats the textbook as the single source of truth. The LLM is used where it is strong, in reading a section, proposing a game design, and writing code and content, and every piece of its output is checked by deterministic code against the textbook before it is saved. Answers come only from facts quoted from the book or from calculators verified against the book.

The contributions of this project are:

1. a pipeline that turns any section of *Biology 2e* into a playable game, with a person reviewing the result at defined checkpoints;
2. a representation of answers as textbook facts with verbatim quotes, calculator results, and LLM-generated calculators ("generated adapters") that are accepted only if they reproduce every result the textbook states;
3. a set of deterministic checks (validation, sandboxed simulated play, and an explanation grounding check) that a generated game must pass before it can be saved;
4. a web application for students and instructors, including a versioned game library, approval workflow, and a class-level dashboard; and
5. an account of how the design evolved from a single game into a general framework, and what that taught us.

## 2. Background and related work

**Retrieval and verification for educational LLMs.** Retrieval-augmented generation grounds an LLM's output in source documents, and has been applied to tutoring in higher education [2]. Chain-of-verification adds a step in which the model checks its own claims against retrieved evidence, an approach applied to learning by RAG-CoVe [3]. Our initial proposal followed this line of work (Section 5.1); as Section 7.1 discusses, the final system goes further and removes the LLM from answer generation entirely, reserving verification for its other outputs, such as code and content selection.

**Adaptive feedback and learner models.** Adaptive systems estimate what a learner knows and select the next challenge accordingly. Graph-based frameworks such as Capture-Calibrate-Coach monitor knowledge estimates and provide adaptive feedback [4]. Diagnosing *why* a student is wrong is harder; work in physics education has relied on richer signals such as eye tracking to build diagnostic models of misconceptions [5]. This difficulty influenced our decision not to label wrong answers with misconceptions (Section 7.1).

**Critical thinking and scientific explanation.** Our proposal initially defined critical thinking following Pasquinelli et al. [6], as judging the reliability of information and calibrating one's confidence to it. We later adopted the claim, evidence, reasoning (CER) framework of McNeill and Krajcik [7], which is specific to scientific explanation and has published scoring rubrics.

**Teacher dashboards.** The instructor dashboard draws its measures from the learning analytics literature: mastery per skill, as in the Luna dashboard for intelligent tutoring systems [8]; the most common wrong answers, which teachers find useful for remediation [9]; and learning curves, a standard way to evaluate adaptive educational systems [10].

## 3. Learning design

**Learners and goals.** The intended learners are undergraduate students in a biology course using *Biology 2e*. The goal is to help them build conceptual understanding, recognize where their reasoning goes wrong, and apply concepts to new situations. The games are designed to support an existing course rather than replace the instructor: an instructor makes, reviews, and approves each game, and students play it for practice.

**Play.** Each game pits the student against a rival (Figure 1). Every turn requires applying a concept from the section, such as predicting the outcome of a cross or identifying the next stage of a process. After each answer, the rival explains the correct answer, quoting the relevant textbook passage and citing it by its identifier, so the student can check the evidence directly.

![Heart Courier: the board on the left, the question on the right, and the buttons at the top](images/user-guide/play-heart-courier.png)

*Figure 1. Heart Courier (§40.3), one of the generated games. The board shows the circulation with the student's and the rival's blood cells, and the question for the next stop is beside it. Every game shares this layout: the score against the rival at the top, the board in the middle, and the task beside it.*

**Claim, evidence, reasoning.** CER is built into play as a loop of three stages:

1. *Practice.* When students answer (on every question, or only on harder ones, depending on the game), they can explain their answer in CER form, using the rival's cited passages as evidence.
2. *Analyze.* A learner model scores each claim, evidence, and reasoning against the CER rubric and tracks performance on each concept.
3. *Adapt.* The rival's next challenges target the student's weakest concepts and CER components.

Instructors can set CER to off, optional, or mandatory for each game (Figure 2; Section 4.6.3). At present only the first stage is implemented, with a length check in place of rubric scoring; the second and third stages are future work (Section 8).

![Hex Settlers asking the student to explain their cross](images/user-guide/explain-your-thinking.png)

*Figure 2. Hex Settlers asking the student to explain a cross as a claim, evidence, and reasoning. In the optional mode shown here, a complete explanation earns a bonus point.*

**Scope.** Each game covers only the section it was built from. A game for §12.2 (Characteristics and Traits), for instance, covers dominant and recessive alleles, monohybrid crosses, test crosses, incomplete dominance, codominance, multiple alleles, X-linked traits, and lethal alleles, and excludes closely related material taught elsewhere, such as dihybrid crosses and epistasis (§12.3) or linkage (Chapter 13). Each section's concept map lists its own out-of-scope terms, and the checks enforce them.

## 4. System design

### 4.1 Overview

The framework consists of a content pipeline that builds games, a library that stores and versions them, a game server that plays them, and a web application for students and instructors (Figure 3).

```mermaid
flowchart LR
  S["Textbook section"] --> E["Extract"] --> C["Concept map<br/>(concepts, facts, calculators)"]
  C -. "calculation no calculator offers" .-> A["Generated adapter"]
  C -- "new kind of game" --> D["Game design"] --> G["Engine generation"]
  C -- "existing kind of game" --> P["Pack (game content)"]
  A --> C
  G --> L[("Library drafts")]
  P --> L
  L --> R(["Instructor review and approval"]) --> PL(["Students play"])
```

*Figure 3. The content pipeline. Each document an agent writes passes deterministic checks before the next stage begins; games reach students only after an instructor approves them.*

The system is implemented in Python (FastAPI, Pydantic, jsonschema, and SQLite) on the server, and React with TypeScript in the browser. Because every game is turn-based, no game engine is required. Claude (`claude-opus-5-5`) is used only in the pipeline, through structured output with validation feedback.

### 4.2 Textbook extraction

The pipeline begins by extracting a section from the OpenStax source files (CNXML), pinned to a fixed version of the book so that extracts are reproducible. Each passage keeps its native element identifier, which every later artifact cites. A typical section is about 77 KB, or 15,000 to 20,000 tokens, small enough to fit in a model's context. For this reason we store content as validated JSON files rather than in a vector or graph database: retrieval adds nothing when the whole section fits, and the concept map already records the relationships between concepts, facts, and passages.

### 4.3 Where answers come from

Every answer in a game has one of three sources.

- **Textbook facts.** The concept map records each fact the section states, with a word-for-word quote from a passage belonging to that concept and typed fields whose values must appear in the quote. Most sections' answers are facts of this kind.
- **Calculators.** Where a concept involves calculation, a deterministic calculator computes the answer. Genetics is implemented as one calculator plugin, using exact fractions, with a test for every ratio §12.2 states.
- **Generated adapters.** When a concept requires a calculation that no calculator provides, the pipeline marks it as needing an adapter, and an agent writes one: a small, self-contained Python function. The adapter's code is scanned to allow only mathematical imports, it runs in an isolated process with a time limit, and it is accepted only if it reproduces every result the textbook states for that concept, twice. Even then, it is served to students only after a person approves it.

Game content (a "pack") never contains an answer itself. It names the facts or calculator inputs each question uses, and the game engine reads the answer from them.

### 4.4 The generation pipeline

Each stage of the pipeline is an agent with its own instructions and its own deterministic check.

1. **Ranking and research** (optional). For a section, chapter, or unit, an agent ranks the existing kinds of game by fit, and a research agent searches the web for new kinds of game and writes briefs that cite only pages its own searches returned. This helps the instructor choose between an existing engine and a new kind of game before the run begins.
2. **Concept mapping.** An agent maps the section to concepts, each with learning objectives, facts, passages, and, where appropriate, a calculator. Validation checks schema, provenance (every cited passage exists in the extract), facts (every quote appears verbatim), recomputed calculator answers, coverage (every learning objective has a concept with a fact or calculator), and scope.
3. **Adapters,** for any concept that needs one (Section 4.3).
4. **Design.** For a new kind of game, a design agent matches the section's concepts to a pool of simple game mechanics and designs a progression of levels, each with the evidence of mastery that unlocks the next, together with a transfer task and an audit of shortcuts that would let a student win without applying the concept. If no mechanic in the pool fits, a scouting agent researches new ones.
5. **Engine generation.** An agent writes the engine: the game rules in Python, a schema for its content, an example pack, a React screen built with a shared screen kit, and how-to-play instructions.
6. **Pack building.** For an existing kind of game, an agent writes the content for the new section, which is checked by the pipeline and by the engine's own validation.

When a check fails, its errors are returned to the agent for up to two further attempts. The same agents and checks run in two ways: on the server, through the Anthropic API, from an instructor's Generate page; or in Claude Code, where orchestrator skills run each agent in its own subagent without an API key and pause for the user to review the concept map, any adapters, the design, and the new game's screen.

Figure 4 shows the Generate page; Figures 5 and 6 show two of the review checkpoints in Claude Code, from the run that produced Hex Settlers.

![The Generate page: the section, the kind of game, and the settings and title](images/user-guide/generate-page.png)

*Figure 4. The Generate page, from which an instructor runs the pipeline on the server: the section, the kind of game (an existing engine, or a new kind with ranking and suggestions available), and the settings preset and title.*

![Claude Code asks which topics to include](images/user-guide/claude-code-concepts.png)

*Figure 5. The concept checkpoint in Claude Code. The §12.2 concept map has passed its checks (12 concepts and 117 facts), and the run pauses to ask which concepts the game should include before the design stage begins.*

![Reviewing a new game's screen before it is saved](images/user-guide/screen-review.png)

*Figure 6. The screen checkpoint. Before a new engine is saved, the reviewer steps through an example game move by move, at several frame widths, and can send changes back to the engine generator.*

### 4.5 Verification of generated games

A generated engine is untrusted code, so it is run in a subprocess sandbox and must pass a series of gates before it is saved: conformance to the engine interface, validation of its example pack, a set of complete simulated games, a grounding check on every explanation produced in those games, a check of its instructions, and a successful build of its screen.

The **grounding check** is deterministic and runs before a student sees any explanation (Figure 7 shows one that passed). Explanations have a fixed structure (text, citations, and typed claims). The check confirms that every cited passage exists and belongs to the concept being played, that every factual claim matches the stored fact and every calculated claim matches the calculator's result, that every fraction, ratio, or percentage in the text comes from the calculator or a cited passage, and that no out-of-scope term appears. Because the sandbox runs this check on every simulated game, an engine that can produce an ungrounded explanation is never saved. The result of each check is also logged during real play.

![The rival's explanations open beside the board, with a textbook citation](images/user-guide/rival-explanations.png)

*Figure 7. A grounded explanation as the student sees it. The rival's explanation (right) states the cross and the chance and cites §12.2; beneath it, the cited passage is shown word for word with its identifier.*

### 4.6 Library, review, and approval

The pipeline never publishes a game directly. Everything it produces is saved to a library as a draft, and an instructor decides what students see. This section describes how the library is organized and the workflow an instructor follows to review, adjust, and approve a game.

#### 4.6.1 The versioned library

A playable game, called *game data*, combines three independent parts, each stored as its own library entry (Table 1).

*Table 1. The parts of a game in the library.*

| Part | Contents | Example |
|---|---|---|
| Engine | A kind of game: its rules (Python), the schema its content must follow, its screen (React), and its how-to-play instructions | Heart Courier: steer a blood cell through the circulation, answering a question at each stop, in a race against the rival |
| Pack | Game content for one textbook section, together with the section's extract and concept map | Heart Courier's levels, questions, and route for §40.3, each question naming the textbook facts it asks about |
| Settings preset | Rule overrides, the CER mode, and an optional concept focus | A shorter game in which students must explain every answer |

Game data pins an exact version of each part. Every entry is versioned, and a version never changes once saved: editing anything creates a new version alongside the old one, and only an entry's status changes, from *draft* to *approved*. This has two consequences that matter in a classroom. First, a game students are playing cannot change underneath them, because it keeps the versions it was created with until an instructor approves a newer one. Second, every version keeps a record of how it was made (its *run*), so any game can be traced back to the pipeline stages, checks, and edits that produced it.

The library enforces the checks of Section 4.5 when content is stored. A pack is refused unless it passes its engine's own validation in the sandbox; game data is refused if its settings override a rule the engine does not have or focus on concepts the pack does not define; and nothing can be approved until all of its parts are approved, including any generated adapter the pack's concept map depends on.

![The Library tab: each game, its newest version, and whether it is approved](images/user-guide/library.png)

*Figure 8. The Library page. Each game lists its newest version, its status, and the engine, pack, and settings versions it pins. Tabs switch between game data, packs, settings presets, and engines.*

Approved games can also be shipped with the software. A fresh installation is seeded with the approved engines, packs, and game data of the three games in Table 4, so a class can begin playing without generating anything; an installation that already holds those versions, or newer ones of its own, is left unchanged.

#### 4.6.2 Reviewing a generated game

Each pipeline run has its own page, which updates while the run is in progress. It lists every stage with the number of attempts Claude needed and any problems the checks found, together with the tokens used and an estimated cost (Figure 9). When a run succeeds, a table lists the drafts it saved: the pack and game data, and the engine for a new kind of game.

![A run page: every step checked](images/user-guide/run-stages.png)

*Figure 9. A run page. Each stage of the pipeline is marked once its checks pass.*

Before approving, the instructor can inspect each draft. The engine panel shows the game's turn structure, its win condition, the design it was built from, and the instructions and tips students will see. The instructor can then play the draft in a preview that students cannot reach; a level menu available only in preview lets them jump to any level, so every kind of question can be checked without playing the whole game (Figure 10).

![Previewing a draft: the Start at menu jumps to any level](images/user-guide/preview-start-at.png)

*Figure 10. Previewing a draft game. The "Start at" menu, shown only to instructors, jumps to any level.*

If the instructor wants to change the content, the pack panel presents the pack as an editable tree (Figure 11). Levels, questions, and other items can be reordered, duplicated, added, or removed, and each item's fields are edited beside the tree. The editor never lets an instructor type an answer: a question's answer is chosen from the concept map's textbook facts, and the quote containing it is shown underneath. Half a second after every change, the engine's own pack validation runs, and any problem is marked on the item that caused it. Saving creates a new draft version of the pack, and of the game that plays it, while the version being edited stays as it was.

![Editing a game's content](images/user-guide/pack-editor.png)

*Figure 11. The pack editor. The pack is shown as a tree whose items take the color of the concept they teach; the selected level's fields are edited on the right, and the bar at the top reports whether the pack passes its checks.*

When the instructor is satisfied, a single action approves the engine, pack, settings, and game data in order, and the game appears on the students' start page (Figure 12). Students can only start approved versions; a request for a draft is refused, so a saved but unreviewed game cannot reach a student through a shared link.

![The Drafts table with Preview the game and Approve all](images/user-guide/approve-all.png)

*Figure 12. The drafts a run saved, with links to preview the game and approve all of its parts.*

#### 4.6.3 Settings presets and pairing

Settings presets let an instructor adapt a game to a course without regenerating it (Figure 13). A preset can override any of an engine's rules, such as the number of rounds or the points awarded for a correct answer; set CER to off, optional (a complete explanation earns a bonus), or mandatory (an answer is refused without one); and focus the game on chosen concepts, for example by starting at the first level that teaches them. Rules a preset leaves out keep the engine's defaults.

![The Settings tab: a new preset with its rules and the explain-your-thinking choice](images/user-guide/settings.png)

*Figure 13. Creating a settings preset: rule overrides and the claim, evidence, reasoning mode.*

A preset is applied by *pairing*: choosing an engine, one of its packs, and a preset to create new game data, with no call to Claude (Figure 14). This makes it cheap to offer variants of one game, such as a short practice version and a longer one with mandatory explanations. Pairing runs the same checks as the pipeline, and the new game is a draft until approved.

![The Pair tab: pick an engine, its pack, and a settings preset](images/user-guide/pair.png)

*Figure 14. Pairing an engine, a pack, and a settings preset into a new game.*

### 4.7 Instructor dashboard

The dashboard turns the record of play into a summary an instructor can act on: which topics the class has learned, which need reteaching, and what students get wrong (Figure 15). It is organized by chapter, so that games on different sections of the same chapter are combined.

![The class dashboard for chapter 12](images/user-guide/dashboard.png)

*Figure 15. The class dashboard for Chapter 12. A line at the top names the topics to reteach first; below it are the number of practice sessions, overall accuracy, and each topic with its mastery and status.*

**Data source.** The dashboard reads only the event log the game server already keeps, and stores nothing new. Every graded answer a student gives is logged with the question that was shown and, for a wrong answer, the correct one. Because engines are generated, the dashboard cannot rely on any engine's field names to know which topic an answer belongs to. Instead it finds the topic in the pack the game was played with: from a concept the answer names, from a pack item or textbook fact that belongs to a concept, or from the level being played. Instructor previews are excluded by default, and the page reports how many answers it could attribute to a topic.

**Privacy.** No game records who played. The dashboard reports only class-level results, and a *practice session*, meaning one game a student started, stands in for a student.

**Measures.** For each topic the dashboard reports three measures, each drawn from the learning analytics literature on teacher dashboards:

- *Mastery,* the share of sessions whose last three answers on the topic were all correct. This follows the mastery-per-skill view of the Luna dashboard for intelligent tutoring systems [8]. Because games keep asking about a topic after it is learned, a session's most recent answers indicate where the student ended up.
- *Most common wrong answers,* the three most frequent pairs of question and wrong answer, each with the correct answer, which teachers can use to plan remediation [9]. For calculated topics, such as a Punnett cross, every problem has different numbers and wrong answers rarely repeat, so the dashboard instead reports the median number of tries students needed to reach their first correct answer, and how many never did.
- *A learning curve,* the share of correct answers on the first, second, third, fourth, and later attempts at the topic within a session [10]. A rising curve suggests practice is helping; a flat, low curve suggests the topic should be retaught rather than practiced more.

**Status and ordering.** From its mastery, each topic receives a status: *needs reteaching* (under 40% of sessions), *developing* (40% to 70%), *mastered* (70% or more), or *not enough data* (fewer than three sessions). These thresholds are our own choices rather than values from the literature, and the page explains them. Topics are sorted with those most in need first, and each can be expanded to show its measures, its learning objectives, and the textbook passage it comes from, so the instructor can see what the book says about a topic the class is struggling with. The page refreshes every few seconds while it is open, so a game played in another tab appears without reloading.

**Demonstration without students.** To show and test the dashboard before any students have played, a simulated class can be generated into a separate database. Simulated students play the approved games through the same interface real students use, answering correctly with a probability that rises with their ability, the topic's difficulty, and their practice, so the resulting curves resemble learning.

## 5. Development history

The system described above was not the original plan. It emerged over the semester through four stages, each of which changed the project's scope.

### 5.1 Proposal: an adaptive AI opponent

The project was first proposed as a single online game in which an AI opponent would adapt to each student, targeting the concepts they found hardest and diagnosing their misconceptions. The opponent would check its claims against the textbook using RAG-CoVe [3], and critical thinking would be measured through students' confidence ratings [6].

### 5.2 Prototype: Founders

The first implementation was *Founders*, a hex-board game on §12.2 (Figure 16). The student and a computer rival each settle an island with colonies of a fictional species, the "shorehopper", chosen so that the game never asks students to breed humans. The island is divided into habitats, and each habitat accepts only one phenotype: Tall Grass, for example, accepts only short-tailed animals. Each of the seven habitats is built around one inheritance pattern from §12.2 (Section 3 sets out the section's scope), and the habitats are grouped into three tiers that unlock as the student settles more of the island. A colony that fits its habitat produces supplies every round; to expand, the student breeds two colonies, and every new settlement is therefore a Punnett-square problem.

![The Founders prototype: the hex island, the student's colonies, the habitats and their inheritance patterns, and the rival's log](images/project-report/founders-board.png)

*Figure 16. The Founders prototype at the start of a game. The island board is on the left, with locked hexes belonging to higher tiers; the student's colonies, other moves, and the rival's log are on the right; and below the board, each habitat names the phenotype it needs and the inheritance pattern it teaches.*

#### 5.2.1 A turn as a structured prediction

A breeding turn takes place in a "breeding lab" that divides the prediction into the steps of the underlying reasoning (Figure 17). The student first infers the parents' genotypes, which may be hidden behind the same phenotype; then fills in the Punnett square, cell by cell; then states the predicted ratio of offspring; chooses where the offspring will settle; and, optionally, explains the prediction as a claim, evidence, and reasoning, earning a bonus supply for a complete explanation. Only after the prediction is submitted does the game draw the actual offspring from the calculator.

![The Founders breeding lab: parent genotypes, the Punnett square, the predicted ratio, where to settle, and a claim-evidence-reasoning explanation](images/project-report/founders-breeding-lab.png)

*Figure 17. The breeding lab. A prediction is built in five steps: the parents' genotypes, the Punnett square, the predicted ratio, the habitat to settle, and an optional claim, evidence, and reasoning.*

The result screen then grades the prediction (Figure 18). Inference and Punnett-square arithmetic are scored separately, so a student who reasons correctly from a wrong assumption about the parents is told which step failed. The screen shows the real Punnett square, the predicted odds against the actual odds, and the rival's explanation. That explanation is assembled from the calculator's result and a word-for-word quote of the relevant §12.2 passage, cites the passage by its identifier, and passed the deterministic grounding check before it was displayed. A wrong prediction lets the rival contest the settlement.

![The Founders result screen: the real Punnett square, the prediction against the real odds, and the rival's explanation quoting the textbook](images/project-report/founders-result.png)

*Figure 18. The result of a cross. The student assumed both parents were heterozygous, but one was homozygous, so the parent-genotype step is marked wrong while the Punnett-square step is marked right. The rival's explanation quotes §12.2 and cites its source passages.*

After the scripted version worked, an LLM opponent was added. It chose among legal moves using tools to simulate crosses and read the student's learner profile, and it contested habitats the student had mispredicted and offered trades for animals hiding recessive alleles. Its explanations were subjected to the same grounding check, with the scripted opponent's templated explanation as the fallback when they failed.

#### 5.2.2 The prototype as a hand-run pipeline

Founders was deliberately built in the order in which a pipeline would later run, following the rule we set at the start: *build the skills last, since they automate what we first do by hand*. Each hand-built step produced an artifact in a defined, validated format, and the plan from the outset was to replace each step with an agent ("skill") that had to reproduce the hand-built artifact as its reference example. Table 2 traces each step of the prototype to the stage of the final pipeline that took its place.

*Table 2. How the steps of the Founders prototype became stages of the pipeline.*

| Prototype step, done by hand | What it produced | What it became in the pipeline |
|---|---|---|
| Extract §12.2 from the OpenStax source | 81 passages, each with its native identifier | The extraction stage, generalized to every section of the book |
| Write the genetics calculator, with a test for every ratio §12.2 states | Exact Punnett-square results, checked against the book | The calculator registry, with genetics as one plugin; textbook checks became the gate for generated adapters |
| Build the concept map | Concepts, each with its passages, the calculator that computes it, and the ratios the book states | The concept-mapping agent, whose output must pass the same validation; textbook facts with quotes were added for sections without calculations |
| Design the game: habitats, tiers, and what each one tests | One habitat per inheritance pattern, unlocked in tiers | The design stage: levels tied to concepts, each unlocked by evidence of mastery |
| Build the Founders pack | Habitats, species, map, and the parent animals available | The pack-building agent, checked by validation and by the engine's own pack check |
| Validate the pack: schema, provenance, recomputed answers, solvability, scope | A pack that cannot cite a missing passage or state a wrong answer | The validation step, run after every pipeline stage and whenever a pack is loaded |
| Write the game's rules and screen | The engine and its React interface | The engine-generation agent and the sandbox gates; the prototype's interface became the shared screen kit |
| Write templated explanations and the grounding check | Explanations that quote and cite the textbook, checked before display | The grounding check, now run on every simulated game before an engine can be saved |

Two of Founders' design choices also carried into every later game: grading a prediction before showing any outcome (Section 5.2.1) became a rule the engine-generation agent must follow, and tying each part of the island to one concept became the design stage's levels (Table 2).

The prototype also revealed what would not generalize, which the next stage addressed (Table 3).

### 5.3 Generalization: a framework for any section

Founders showed that a textbook-grounded game could work, but almost every part of it was tied to one section, one topic, and one game. The team had several game ideas meant to share a common core, and the course goal was to support any section of the book. The second stage therefore set out to remove each of the prototype's limits in turn.

The central change was to split Founders into the three independent parts of a game listed in Table 1. In the prototype, the rules and screen (what became the *engine*), the §12.2 content (the *pack*), and the fixed table of rules (the *settings*) were written together as a single program, so none could change without the others. Separating them is what allows one engine to serve many sections, since only a new pack is needed, and allows an instructor to change how a game plays without regenerating it, since only a new settings preset is needed. Table 3 compares the prototype with the generalized framework, first for each of Table 1's parts and then for the changes that support them; the resulting design is the one described in Section 4.

*Table 3. Improvements over the Founders prototype, organized by the parts of a game in Table 1.*

| Area | Founders prototype | After generalization |
|---|---|---|
| ***The parts of a game (Table 1)*** | | |
| Engine | Rules and a hex-board screen written for §12.2, usable only with Founders' own content; a new kind of game had to be written by hand | A reusable kind of game behind a common interface, playable with a pack for any suitable section; new engines written by an LLM and accepted only after passing the sandbox gates |
| Pack | The §12.2 habitats, species, and map, written by hand together with the concept map | Content for any section, written by pipeline agents and checked by the same validation the hand-built pack had to pass |
| Settings preset | A fixed table of rules in the code; CER always an optional bonus | Presets that override rules, set CER to off, optional, or mandatory, and focus on chosen concepts, applied without regenerating the game |
| Game data | Founders was the only game: one pack loaded at startup, with games held in memory | Any combination of engine, pack, and preset versions, stored in a versioned library from which the server plays any approved game |
| ***What makes the parts general*** | | |
| Sections | §12.2 only: the extractor was built for it, and out-of-scope topics were a fixed list of §12.2 terms | Any section: the extractor handles the whole book, and each concept map declares its own out-of-scope terms |
| Sources of answers | Only what a calculator computes; three §12.2 concepts with no calculator (pedigrees, ZW sex linkage, haploid inheritance) could not be used at all | Textbook facts with verbatim quotes as well as calculators, so a section with no calculation at all can become a pack |
| Topic knowledge | Genetics assumed throughout the pack format, validation, and grounding | Genetics isolated as one calculator plugin; engines, packs, and settings otherwise assume no topic |
| Choosing an engine | Fixed | Existing engines ranked for a section, chapter, or unit, with web research for new kinds of game when none fits |
| The instructor's role | None: the game was the whole application | Instructor pages to generate packs and engines, pair them with settings presets, preview the result, and approve it |

Two of these changes mattered most. The first was **separating answers from calculation.** Writing the §10.2 concept map made it clear that most sections of a biology textbook involve no calculation: their answers are facts the book states. Making textbook facts, each stored with a word-for-word quote, a first-class source of answers is what made the framework section-independent rather than genetics-specific. A facts-only reference engine for §10.2 (the cell cycle) was written to prove it. The second was **engine generation.** In Founders, adding a kind of game meant writing one. Now the LLM writes new kinds of game, and the sandbox gates (Section 4.5) give the same assurance of correctness the hand-written prototype had.

The improvements were tested end to end on a chapter the prototype could not have handled. Starting from Chapter 10, the pipeline ranked the existing engines, researched a new kind of game, mapped §10.2 to concepts and facts, and generated and checked a new engine. Every stage passed its checks on the first attempt (Section 6 reports the cost). The first live runs also exposed problems the tests had not, such as schemas the API's structured-output feature would not accept and API errors that crashed a run instead of ending it with a report, which were fixed before the next stage.

Two limits remained. The pipeline could run only through the paid Anthropic API, and a concept whose answers needed a calculation that no calculator offered still had to be treated as facts-only. In parallel, a separate prototype explored a more radical direction that addressed both: it removed the hand-built game and the AI opponent altogether, ran the pipeline as agent skills in Claude Code, and let the LLM write the missing calculators. The same prototype introduced the concept-to-mechanic design and game-scouting skills. Merging the two lines of work is the subject of the next stage.

### 5.4 Agent skills

The two lines of work were then merged, keeping the library and engine model of the first and adding the ideas of the second. Every agent's instructions were moved into a skill folder that both the API path and Claude Code read, so the two paths share one set of instructions and checks. Generated adapters (Section 4.3) were added as a pipeline stage. The design step was placed before engine generation. Screens were given a shared kit and a review step in which the user steps through an example game and can send changes back to the engine generator. Misconceptions were removed from concept maps (Section 7.1). The first games generated through this process followed, covering DNA replication (§14.3) and the circulatory system (§40.3).

### 5.5 Toward a tool for instructors

In the final stage the emphasis shifted from generating games to supporting their use in a course. A generated game for §12.2, *Hex Settlers: Island Crosses*, covered all of the material Founders had been built by hand to cover (Figure 19). The instructor dashboard was added; play was restricted to approved versions after we found that a saved draft could reach students; approved games were shipped with the software; and the hand-built Founders game, together with its LLM opponent, was retired (Section 7.1), so that every game now goes through the same pipeline, gates, and approval. Documentation for teachers and developers completed the stage.

![Hex Settlers: the Punnett square to fill in, beside the island board](images/user-guide/play-hex-settlers.png)

*Figure 19. Hex Settlers: Island Crosses, generated by the pipeline for §12.2. As in Founders (Figures 16–18), every settlement is a Punnett-square problem: the student places each parent's gametes on the edges of the square, fills in the offspring, and gives the chance that one offspring has the coat the hex needs. Unlike Founders, it was designed and written by the pipeline's agents, passed the sandbox gates, and was approved by a person.*

## 6. Results

The project has not yet been evaluated with students; that study is described in Section 8. The results to date concern whether the framework works as designed.

**Coverage of the textbook.** The pipeline has been run on sections from four chapters with different kinds of content: calculation-based genetics (§12.2), fact-based cell biology (§10.2), DNA replication requiring generated adapters (§14.3), and physiology (§40.3). An index of every section of the book supports ranking at the section, chapter, or unit level.

**Generated games.** Three generated games have been approved and ship with the framework (Table 4), alongside two hand-written reference engines, one answering from facts and one from the genetics calculator. Two generated adapters have passed the gate and been approved.

*Table 4. Games shipped with the framework.*

| Game | Section | Kind of game | Source of answers |
|---|---|---|---|
| Heart Courier | §40.3, the circulatory system | A blood cell is steered through the heart and circulation, answering a question at each stop | Textbook facts |
| Helixle | §14.3, DNA replication | Hidden-rule inference | Generated adapters and facts |
| Hex Settlers: Island Crosses | §12.2, Characteristics and Traits | A hex-island race in which every settlement is a Punnett square, over nine levels | The genetics calculator |

**Cost and reliability of generation.** The Chapter 10 run described in Section 5.3, from ranking to a generated engine, cost about US$2.22. The cost of several other stages has not yet been measured.

**Correctness checks.** The checks are covered by about 1,100 automated tests, including tests that deliberately corrupt reference files to confirm that each kind of error is caught, and tests of every LLM call using a simulated client. By construction, a game cannot be saved if any explanation in its simulated games fails the grounding check, and cannot be approved if it depends on an unapproved adapter.

**Instructor tools.** The dashboard has been exercised on a simulated class of about sixty games played through the same interface students use.

## 7. Discussion

Section 5 described *what* changed at each stage of the project. This section discusses *why*. Table 3 already set out the architectural changes made when the prototype was generalized; Table 5 lists the other design decisions that changed over the project, with the stage at which each changed.

*Table 5. Design decisions that changed over the project, beyond the architectural changes in Table 3.*

| Initial choice | Final choice | Stage |
|---|---|---|
| Critical thinking as confidence calibration | Claim, evidence, reasoning | Proposal to prototype (5.1–5.2) |
| An opponent that verifies its own claims against the textbook | Answers only from quoted facts and verified calculators | Proposal to generalization (5.1–5.3) |
| Hand-written calculators only | Generated adapters, gated on the book's results and approved by a person | Agent skills (5.4) |
| Misconception labels in each concept map | No misconception labels | Agent skills (5.4) |
| A pipeline run only through the API | The same agents and checks through the API or in Claude Code, with review checkpoints | Agent skills (5.4) |
| An LLM opponent adapting to each student | A scripted rival | Tool for instructors (5.5) |
| A hand-built game alongside generated ones | Only generated games, all through the same gates and approval | Tool for instructors (5.5) |

### 7.1 Design decisions

**Keeping the LLM out of the answers.** Read in order, the stages of Section 5 show the LLM moving steadily further from what students are told is correct. The proposal relied on an opponent verifying its own claims against the textbook [3]; the prototype's LLM opponent obtained every result from the calculator and had each explanation checked deterministically, falling back to a template when the check failed; generalization replaced calculations with quoted facts wherever the book states the answer; and the final stage removed the LLM from play altogether. This is a stricter position than retrieval-augmented or self-verifying generation [2, 3], and it limits what the LLM can contribute to a game. In exchange, a deterministic check can *guarantee* a property, such as that every number in an explanation comes from a calculator or a cited passage, rather than only make a violation less likely. Generated adapters apply the same principle to the one place the LLM still writes something that produces answers: the code, not the model, computes the answer, and it is trusted only after the gate and a person's approval (Section 4.3).

**Removing misconceptions.** The proposal centered on diagnosing misconceptions, and the prototype's concept map listed fifteen. We removed them because the misconceptions students hold vary from one school to another, the textbook rarely states them, and a misconception invented by an LLM could itself mislead a student. Diagnosing the *reason* for an error is also hard to do reliably from play data alone [5]. The dashboard instead reports the actual wrong answers students give and leaves their interpretation to the instructor, who knows the class [9].

**A scripted rival.** The prototype's LLM opponent was the project's most direct link to the original idea of adaptation, and retiring it was the largest departure from the proposal. It cost money on every move, could be wrong during play, and could only be checked after the fact. A scripted rival costs nothing, behaves the same for every student, and produces explanations the sandbox can check in advance. Adaptation remains a goal (Section 8), but through a learner model that steers a deterministic rival, not an LLM choosing moves.

**People at checkpoints.** Running the agents in Claude Code (Section 5.4) was first a way to work without an API key, but it also introduced the review checkpoints described in Section 4.4. Combined with approval in the library (Section 4.6), this places human judgment where automated checks are weakest: whether a design teaches the concept, and whether a screen is clear.

### 7.2 Lessons learned

Each stage of the project left a lesson that we would apply to a similar system from the start.

- **Build by hand before automating (Section 5.2).** Founders' hand-built files gave every later agent and check a reference example to reproduce, which made automation testable.
- **Isolate topic knowledge early (Section 5.3).** Genetics assumptions from the first game spread into the pack format, validation, and grounding, and Founders' name into settings and storage; removing them took several passes. A plugin boundary from the beginning would have avoided this.
- **Make the checks, not the prompts, the guarantee (Sections 5.3–5.4).** Generated output is accepted because the checks reject what is wrong and return the errors for correction, not because a prompt is perfect. Every new kind of agent was added together with its check.
- **Plan the merge of parallel prototypes (Section 5.4).** Two lines of development went in different directions; deciding in writing which ideas to keep from each made the merge tractable.
- **Test the path students actually take (Section 5.5).** The discovery that a saved draft could reach students came from using the system as a class would, not from the automated tests.

### 7.3 Limitations

Each of the following limitations corresponds to an item of future work in Section 8.

- No study with students has yet been conducted, so we cannot yet claim that the games improve learning.
- CER responses are checked only for length, and the rival does not adapt to individual students.
- The dashboard's mastery rule and status thresholds are our own choices rather than values validated in the literature.
- Generation relies on a large, costly model, and the cost of several stages has not been measured.
- The framework has been demonstrated on four chapters of one textbook.

## 8. Future work

- **CER scoring and adaptation.** Score CER responses with the McNeill and Krajcik rubric [7], and use a learner model to steer the rival toward each student's weakest concepts and CER components. This would restore the adaptivity of the original proposal without placing an LLM in the answers.
- **A crossover study.** To test whether a game teaches better than ordinary practice, we plan a crossover study across two sections, such as §12.2 and §10.2. Half the class plays the game for one section and completes a time-matched worksheet of the same textbook questions for the other; the other half does the reverse, so every student is compared with themselves. Students take a short test before the activity, immediately after, and one week later, combining automatically scored recall items with a transfer problem on an unfamiliar example, and ending with a CER prompt scored blind by two raters. We will compare learning gain, retention, transfer, and CER quality between conditions, with time on task and voluntary replays as measures of engagement. With a single class, this will be a pilot, and collecting student data for publication requires approval from Rice's Institutional Review Board.
- **Smaller models.** Make the pipeline efficient enough to run on smaller models, reducing cost and improving accessibility.
- **More diverse learners.** Test the games with more diverse groups of students.
- **Integration with the course.** Connect the framework to the class orchestrator, so that other teams' activities can reuse the games and the learner data they produce.
- **Tooling.** Add an instructor page for approving generated adapters, measure the cost of every pipeline stage, and extend the framework to more sections of the book.

## 9. Conclusion

OpenStax Game Agent shows that an LLM can build educational games for a range of textbook sections, including new kinds of game, while being kept entirely out of the answers students see. The textbook serves as the ground truth: answers are quoted facts or verified calculations, and every generated game must pass deterministic checks and an instructor's approval before students play it. Over the semester, the project moved from a single hand-built game to a general framework, and much of what it learned came from that transition. The next step is to find out whether students learn from it, through CER scoring, an adaptive rival, and a controlled study in a real class.

## References

1. Clark, M. A., Douglas, M., & Choi, J. (2018). *Biology 2e.* OpenStax. https://openstax.org/details/books/biology-2e. Licensed under CC BY-NC-SA 4.0.
2. A retrieval-augmented generative AI tutor for sustainable pathology education in resource-constrained higher education. *IEEE.* https://ieeexplore.ieee.org/document/11682109
3. RAG-CoVe for learning. *ACM.* https://dl.acm.org/doi/full/10.1145/3816713.3818221
4. Capture-Calibrate-Coach: A graph-based framework for knowledge monitoring estimation and adaptive feedback. *Springer.* https://dl.acm.org/doi/abs/10.1007/978-3-032-29755-6_2
5. Building a diagnostic model for misconceptions in physics education using eye tracking technology. *Physical Review Physics Education Research.* https://journals.aps.org/prper/abstract/10.1103/ttrq-px6t
6. Pasquinelli, E., Farina, M., Bedel, A., & Casati, R. (2021). Naturalizing critical thinking: Consequences for education, blueprint for future research in cognitive science. *Mind, Brain, and Education, 15*(2), 168–176.
7. McNeill, K. L., & Krajcik, J. (2012). *Supporting grade 5–8 students in constructing explanations in science: The claim, evidence, and reasoning framework for talk and writing.* Pearson.
8. Aleven, V., Xhakaj, F., Holstein, K., & McLaren, B. M. (2016). Developing a teacher dashboard for use with intelligent tutoring systems. In *Proceedings of the 4th International Workshop on Teaching Analytics (IWTA 2016)*, CEUR Workshop Proceedings, Vol. 1738. https://ceur-ws.org/Vol-1738/IWTA_2016_paper4.pdf
9. Gurung, A., Baral, S., Vanacore, K. P., McReynolds, A. A., Kreisberg, H., Botelho, A. F., Shaw, S. T., & Heffernan, N. T. (2023). Identification, exploration, and remediation: Can teachers predict common wrong answers? In *LAK23: 13th International Learning Analytics and Knowledge Conference* (pp. 399–410). https://par.nsf.gov/servlets/purl/10443561
10. Martin, B., Mitrovic, A., Koedinger, K. R., & Mathan, S. (2011). Evaluating and improving adaptive educational systems with learning curves. *User Modeling and User-Adapted Interaction, 21*(3), 249–283.

## Appendix: project documentation

- [README](../README.md): overview, setup, and running the system
- [User guide for teachers](user-guide.md)
- [Developer documentation](developer-docs.md)
- [Agents and data flow](agents.md): every LLM call and the check applied to it
- [Adding an engine](add-an-engine.md)
- [Learning design](learning-design.md) and [Evaluation](evaluation.md)
