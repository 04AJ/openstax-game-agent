# 7 Billion Humans

[Game catalog](../catalog.md)

**Original focus**  
Computer science · parallel programming and coordination.

**Original purpose**  
Programming puzzle.

## Game visual

![Gameplay screenshot for 7 Billion Humans](https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/792100/ss_84773301712e356120ef6ea03132db15b28e289d.1920x1080.jpg?t=1667105092)

Gameplay screenshot from the developer’s Steam gallery. [Open image](https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/792100/ss_84773301712e356120ef6ea03132db15b28e289d.1920x1080.jpg?t=1667105092) · [Source gallery](https://store.steampowered.com/app/792100/)

## How the original plays

Write one program that multiple office workers execute at once. Workers move and act on local data cubes, so the same conditional can produce different actions depending on each worker’s surroundings. Later puzzles add coordination challenges and optional optimization.

**Representative example.** In a representative exercise, three workers execute a rule that picks up the cube underfoot only if one is present. Change which squares contain cubes and trace what each worker does without giving each worker separate instructions.

## Design notes for teaching

Put one line of code beside a small row of workers. Show each worker’s local state at a step. Compare it with a single-worker baseline before adding shared-resource conflicts.

**Rule to teach.** One shared procedure must produce correct results across local states and multiple initial arrangements.

**What to check.** Trace every worker for a changed start and explain why two workers executing the same branch test can take different actions.

**Likely shortcut.** A program tuned to one layout can pass by coincidence. Use a second layout and compare step-by-step traces.

**Progression.** Same instruction, different local state → Local conditions → A small shared-resource conflict.

**Classroom setup.** Selected challenges. Allow an estimated 10–15 minutes for the proposed activity. Choose one early board or a small extract. Scheduling and optimization quickly exceed a short introduction.

**Model limits.** The game’s simulated execution rules are a model. Real concurrency has multiple scheduling and memory models.

## Sources and reception

Steam displayed 93% positive (Very Positive) from 1,876 reviews. Scope covers all-time reviews across languages. Checked 2026-11-12. [Rating source](https://store.steampowered.com/app/792100/7_Billion_Humans/)

- Steam developer description and reception. Checked 2026-11-12. [Source](https://store.steampowered.com/app/792100/7_Billion_Humans/)
- Tomorrow Corporation developer page. Checked 2026-11-12. [Source](https://tomorrowcorporation.com/7billionhumans)
