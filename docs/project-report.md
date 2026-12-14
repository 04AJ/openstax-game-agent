# OpenStax Game Agent: Generating Textbook-Grounded Educational Games from OpenStax Biology 2e

**Final project report, ELEC 631, Rice University, Fall 2026**

Group ARKX: Alexander Lyon, Ramadharsh Vanchinathan, Alan Johnson, and Xinghe Chen

## Abstract

Educational games can make practice more engaging, but building one for each topic of a course is slow, and games built with large language models (LLMs) risk teaching students things that are not true. We present OpenStax Game Agent, a framework that turns any section of the open textbook *Biology 2e* [1] into a turn-based game that students play against a rival. An instructor selects a section; a pipeline of Claude-based agents maps it to concepts and facts, chooses or designs a kind of game, and writes the game's code, content, and screen; and the instructor reviews and approves the result before students play it. The framework's central principle is that the textbook is the ground truth: every answer in every game is either a fact the textbook states, stored with a word-for-word quote, or the output of a deterministic calculator verified against the results the textbook states. The LLM builds games but never writes an answer key, and no LLM runs while students play. Deterministic validation, a sandbox that plays simulated games, and a grounding check on every explanation enforce this. The project began as a single hand-built genetics game and was generalized, over the semester, into a section-independent pipeline that runs either through the Anthropic API or as agent skills in Claude Code. The framework currently ships three generated games covering cell division, DNA replication, Mendelian inheritance, and the circulatory system, along with an instructor dashboard. We describe the system's design and how it evolved, report what has been demonstrated so far, and outline a crossover study to evaluate its effect on learning.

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

**Retrieval and verification for educational LLMs.** Retrieval-augmented generation grounds an LLM's output in source documents, and has been applied to tutoring in higher education [2]. Chain-of-verification adds a step in which the model checks its own claims against retrieved evidence, an approach applied to learning by RAG-CoVe [3]. Our initial proposal followed this line of work, with an AI opponent that would verify its claims against the textbook. As the project developed we moved further: rather than verifying LLM-generated answers, we removed the LLM from answer generation entirely and reserved verification for the LLM's other outputs, such as code, content selection, and explanations built from templates.

**Adaptive feedback and learner models.** Adaptive systems estimate what a learner knows and select the next challenge accordingly. Graph-based frameworks such as Capture-Calibrate-Coach monitor knowledge estimates and provide adaptive feedback [4]. Diagnosing *why* a student is wrong is harder; work in physics education has relied on richer signals such as eye tracking to build diagnostic models of misconceptions [5]. This difficulty influenced our decision not to label wrong answers with misconceptions (Section 7.1).

**Critical thinking and scientific explanation.** Our proposal initially defined critical thinking following Pasquinelli et al. [6], as judging the reliability of information and calibrating one's confidence to it. We later adopted the claim, evidence, reasoning (CER) framework of McNeill and Krajcik [7], which is specific to scientific explanation and has published scoring rubrics.

**Teacher dashboards.** The instructor dashboard draws its measures from the learning analytics literature: mastery per skill, as in the Luna dashboard for intelligent tutoring systems [8]; the most common wrong answers, which teachers find useful for remediation [9]; and learning curves, a standard way to evaluate adaptive educational systems [10].

## 3. Learning design

**Learners and goals.** The intended learners are undergraduate students in a biology course using *Biology 2e*. The goal is to help them build conceptual understanding, recognize where their reasoning goes wrong, and apply concepts to new situations. The games are designed to support an existing course rather than replace the instructor: an instructor makes, reviews, and approves each game, and students play it for practice.

**Play.** Each game pits the student against a rival. Every turn requires applying a concept from the section, such as predicting the outcome of a cross or identifying the next stage of a process. After the rival moves, it explains its reasoning in an explanation that quotes the relevant textbook passage and cites it by its identifier, so the student can check the evidence directly.

**Claim, evidence, reasoning.** CER is built into play as a loop of three stages:

1. *Practice.* When students answer (on every question, or only on harder ones, depending on the game), they can explain their answer in CER form, using the rival's cited passages as evidence.
2. *Analyze.* A learner model scores each claim, evidence, and reasoning against the CER rubric and tracks performance on each concept.
3. *Adapt.* The rival's next challenges target the student's weakest concepts and CER components.

Instructors can set CER to off, optional, or mandatory for each game. At present only the first stage is implemented, with a length check in place of rubric scoring; the second and third stages are future work (Section 8).

**Scope.** Each game covers only the section it was built from. A game for §12.2 (Characteristics and Traits), for instance, covers dominant and recessive alleles, monohybrid crosses, test crosses, incomplete dominance, codominance, multiple alleles, X-linked traits, and lethal alleles, and excludes closely related material taught elsewhere, such as dihybrid crosses and epistasis (§12.3) or linkage (Chapter 13). Each section's concept map lists its own out-of-scope terms, and the checks enforce them.

## 4. System design

### 4.1 Overview

The framework consists of a content pipeline that builds games, a library that stores and versions them, a game server that plays them, and a web application for students and instructors (Figure 1).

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

*Figure 1. The content pipeline. Each document an agent writes passes deterministic checks before the next stage begins; games reach students only after an instructor approves them.*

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

1. **Concept mapping.** An agent maps the section to concepts, each with learning objectives, facts, passages, and, where appropriate, a calculator. Validation checks schema, provenance (every cited passage exists in the extract), facts (every quote appears verbatim), recomputed calculator answers, coverage (every learning objective has a concept with a fact or calculator), and scope.
2. **Adapters,** for any concept that needs one (Section 4.3).
3. **Ranking and research.** For a section, chapter, or unit, an agent ranks the existing kinds of game by fit, and a research agent searches the web for new kinds of game and writes briefs that cite only pages its own searches returned.
4. **Design.** For a new kind of game, a design agent matches the section's concepts to a pool of simple game mechanics and designs a progression of levels, each with the evidence of mastery that unlocks the next, together with a transfer task and an audit of shortcuts that would let a student win without applying the concept. If no mechanic in the pool fits, a scouting agent researches new ones.
5. **Engine generation.** An agent writes the engine: the game rules in Python, a schema for its content, an example pack, a React screen built with a shared screen kit, and how-to-play instructions.
6. **Pack building.** For an existing kind of game, an agent writes the content for the new section, which is checked by the pipeline and by the engine's own validation.

When a check fails, its errors are returned to the agent for up to two further attempts. The same agents and checks run in two ways: on the server, through the Anthropic API, from an instructor's Generate page; or in Claude Code, where orchestrator skills run each agent in its own subagent without an API key and pause for the user to review the concept map, any adapters, the design, and the new game's screen.

### 4.5 Verification of generated games

A generated engine is untrusted code, so it is run in a subprocess sandbox and must pass a series of gates before it is saved: conformance to the engine interface, validation of its example pack, a set of complete simulated games, a grounding check on every explanation produced in those games, a check of its instructions, and a successful build of its screen.

The **grounding check** is deterministic and runs before a student sees any explanation. Explanations have a fixed structure (text, citations, and typed claims). The check confirms that every cited passage exists and belongs to the concept being played, that every factual claim matches the stored fact and every calculated claim matches the calculator's result, that every fraction, ratio, or percentage in the text comes from the calculator or a cited passage, and that no out-of-scope term appears. Because the sandbox runs this check on every simulated game, an engine that can produce an ungrounded explanation is never saved. The result of each check is also logged during real play.

The rival is **scripted**: it plays the highest-scoring move the engine offers. No LLM is called while a game is played.

### 4.6 Library, review, and approval

Engines, packs, settings presets, and game data are stored in a versioned library in which a version never changes once saved. Instructors preview drafts, and students play only approved versions. Settings presets allow an instructor to override game rules, set the CER mode, and focus a game on chosen concepts. Approved games can be shipped with the software, so a new installation starts with a set of ready-to-play games.

### 4.7 Instructor dashboard

The dashboard summarizes play for each chapter: a short note on what to reteach, the number of practice sessions and overall accuracy, and each topic sorted by need. For each topic it shows a mastery status, the most common wrong answers with the questions that prompted them (or, for calculated topics, the number of tries to the first correct answer), a learning curve, and the topic's objectives and textbook passage. The dashboard is anonymous and reports only at the class level. A simulated class can be generated so the dashboard can be demonstrated before real students have played.

## 5. Development history

The system described above was not the original plan. It emerged over the semester through four stages, each of which changed the project's scope.

### 5.1 Proposal: an adaptive AI opponent

The project was first proposed as a single online game in which an AI opponent would adapt to each student, targeting the concepts they found hardest and diagnosing their misconceptions. The opponent would check its claims against the textbook using RAG-CoVe [3], and critical thinking would be measured through students' confidence ratings [6].

### 5.2 Prototype: Founders

The first implementation was *Founders*, a hex-board game on §12.2. Each player settled an island with a fictional species; a colony produced resources only if its animals showed the phenotype its habitat required, and expanding meant breeding two colonies after first predicting their offspring, so every new settlement was a Punnett-square problem. Each habitat used one of the inheritance patterns §12.2 teaches.

The prototype was built in a deliberate order: extract the section, write the genetics calculator with tests for every ratio the book states, hand-build a concept map and game pack, build the game with a scripted opponent, and only then add an LLM opponent. That opponent used tools to query legal moves, simulate crosses, and read the student's learner profile, and its explanations passed a grounding check before display, with the scripted opponent as a fallback. The guiding principle was to build by hand first and automate later. The hand-built files became the reference examples against which every later check and agent was tested.

At this stage the system was one game on one section, and genetics knowledge was spread through it.

### 5.3 Generalization: a framework for any section

The team had several game ideas that were meant to share a common core, and the course goal was to support any section of the book. The next stage built that core. Scope became a property of each section's concept map instead of a fixed list; a versioned library separated engines, packs, settings, and game data; a common game interface made Founders one engine among others; and the content pipeline and its server interface were built.

The most consequential step was engine generation: having the LLM write entirely new kinds of game, made safe by running them in a sandbox behind gates. The second was recognizing that most sections of a biology textbook involve no calculation at all. Their answers are facts the book states. Textbook facts with verbatim quotes became a first-class source of answers, genetics was moved behind a calculator interface as one plugin, and a facts-only reference engine was written for §10.2 (the cell cycle). The first live end-to-end run on a new chapter, from ranking through research, concept mapping, and a generated engine for §10.2, passed every stage on its first attempt at a cost of about US$2.22.

In parallel, a separate prototype explored a more radical direction: removing the hand-built game and the AI opponent altogether, and running the pipeline as agent skills in Claude Code, with LLM-written calculators for concepts no existing calculator covered. The same prototype introduced the concept-to-mechanic design and game-scouting skills.

### 5.4 Agent skills

The two lines of work were then merged, keeping the library and engine model of the first and adding the ideas of the second. Every agent's instructions were moved into a skill folder that both the API path and Claude Code read, so the two paths share one set of instructions and checks. Generated adapters were added as a pipeline stage, gated on the book's own results and approved by a person. The design step was placed before engine generation. Screens were given a shared kit and a review step in which the user steps through an example game and can send changes back to the engine generator. Misconceptions were removed from concept maps (Section 7.1). The first games generated through this process followed, covering DNA replication (§14.3) and the circulatory system (§40.3).

### 5.5 Toward a tool for instructors

In the final stage the emphasis shifted from generating games to supporting their use in a course. A generated game for §12.2, *Hex Settlers: Island Crosses*, covered all of the material Founders had been built by hand to cover. The instructor dashboard was added; play was restricted to approved versions after we found that a saved draft could reach students; approved games were shipped with the software; and the hand-built Founders game, together with its LLM opponent, was retired, so that every game now goes through the same pipeline, gates, and approval. Documentation for teachers and developers completed the stage.

*Table 1. How the project's main design choices changed.*

| Initial choice | Final choice | Reason |
|---|---|---|
| One game on one section | A framework for any section, with engines generated and checked in a sandbox | The team's several game ideas and the goal of covering any section |
| Genetics throughout the core | Genetics as one calculator plugin; textbook facts and generated adapters for everything else | Most sections have no calculation; their answers are stated facts |
| An LLM opponent adapting to each student | A scripted rival | Cost per move, the risk of error during play, and the need for every explanation to be checkable |
| Misconception labels in each concept map | No misconception labels | They vary between institutions, the textbook rarely states them, and invented ones can mislead |
| Critical thinking as confidence calibration | Claim, evidence, reasoning | Specific to science, with published rubrics |
| Verifying LLM-generated answers | Removing the LLM from answers entirely | Verification can let an error through; exclusion cannot |
| Pipeline through the API only | The same agents and checks through the API or in Claude Code | Use without an API key, with a person reviewing at checkpoints |
| A hand-built default game | Generated games shipped with the software | A single path for every game, with the same checks and approval |

## 6. Results

The project has not yet been evaluated with students; that study is described in Section 8. The results to date concern whether the framework works as designed.

**Coverage of the textbook.** The pipeline has been run on sections from four chapters with different kinds of content: calculation-based genetics (§12.2), fact-based cell biology (§10.2), DNA replication requiring generated adapters (§14.3), and physiology (§40.3). An index of every section of the book supports ranking at the section, chapter, or unit level.

**Generated games.** Three generated games have been approved and ship with the framework (Table 2), alongside two hand-written reference engines, one answering from facts and one from the genetics calculator. Two generated adapters have passed the gate and been approved.

*Table 2. Games shipped with the framework.*

| Game | Section | Kind of game | Source of answers |
|---|---|---|---|
| Heart Courier | §40.3, the circulatory system | A blood cell is steered through the heart and circulation, answering a question at each stop | Textbook facts |
| Helixle | §14.3, DNA replication | Hidden-rule inference | Generated adapters and facts |
| Hex Settlers: Island Crosses | §12.2, Characteristics and Traits | A hex-island race in which every settlement is a Punnett square, over nine levels | The genetics calculator |

**Cost and reliability of generation.** The live run on Chapter 10, from ranking to a generated engine, completed every stage on its first attempt for about US$2.22. The cost of several other stages has not yet been measured.

**Correctness checks.** The checks are covered by about 1,100 automated tests, including tests that deliberately corrupt reference files to confirm that each kind of error is caught, and tests of every LLM call using a simulated client. By construction, a game cannot be saved if any explanation in its simulated games fails the grounding check, and cannot be approved if it depends on an unapproved adapter.

**Instructor tools.** The dashboard has been exercised on a simulated class of about sixty games played through the same interface students use.

## 7. Discussion

### 7.1 Design decisions

**Keeping the LLM out of the answers.** Each step toward reliability in this project moved the LLM further from the content students are told is correct: from an opponent that verified its own claims, to explanations built from templates and checked deterministically, to answers drawn only from quoted facts and verified calculators. This is a stricter position than retrieval-augmented or self-verifying generation [2, 3], and it limits what the LLM can contribute. It also means a single deterministic check can guarantee a property, rather than reduce its probability of failure.

**Removing misconceptions.** The proposal centered on diagnosing misconceptions. We removed them because the misconceptions students hold vary from one school to another, the textbook rarely states them, and a misconception invented by an LLM could itself mislead a student. Diagnosing the reason for an error is also hard to do reliably from play data alone [5]. The dashboard instead reports the actual wrong answers students give, which an instructor can interpret [9].

**A scripted rival.** Replacing the LLM opponent with a scripted rival gave up per-student adaptation in exchange for zero cost during play, consistent behavior, and explanations that can always be checked. Adaptation remains a goal, but through a learner model driving a deterministic rival rather than an LLM choosing moves.

### 7.2 Lessons learned

- **Build by hand before automating.** The hand-built prototype supplied the reference files that made automated checks possible.
- **Deterministic checks make generation usable.** Generated output is accepted because the checks reject what is wrong and return the errors for correction, not because a prompt is perfect.
- **People belong at specific points.** Review of the concept map, adapters, design, and screen catches problems no automated check detects, such as a confusing screen.
- **Topic-specific code spreads.** Assumptions from the first game reached the server, settings, and storage, and removing them took several passes. Keeping topic knowledge in a single plugin from the start would have saved effort.
- **Parallel prototypes need an explicit merge plan.** Two lines of development went in different directions; deciding in writing which ideas to keep from each made the merge tractable.

### 7.3 Limitations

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
