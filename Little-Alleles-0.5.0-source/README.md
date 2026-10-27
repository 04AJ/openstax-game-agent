# Little Alleles — The Meadow Lab

A Windows desktop prototype for college biology students. Choose parents, compare exact inheritance probabilities, and breed an offspring with the target genotype that survives the season.

## Play the Windows app

1. Extract `release/Little-Alleles-0.5.0-Windows.zip` into an ordinary local folder, such as Downloads.
2. Open the extracted `Little-Alleles-Windows` folder.
3. Double-click `Little Alleles.exe`. Keep the accompanying files together.

The game runs offline and includes its runtime. Students do not need Node.js or npm. Textbook links open externally and require internet access. Progress is saved locally; the field journal can be exported as JSON.

The ZIP was tested after extraction into a temporary folder, running with that extracted folder as the working directory, independently of the source workspace and development server. Running binaries directly inside the managed Codex workspace can encounter its folder-access restrictions; extract the ZIP normally with Windows Explorer. No system permissions or Electron renderer security settings were changed for testing.

## Learning and game rules

- **First crosses:** a guided two-season worked example introducing genotype versus phenotype, complete dominance and allele segregation. AA × aa produces two Aa offspring; their Aa × Aa cross displays AA, Aa, Aa, aa and a guaranteed surviving target in season 2. Fixed litters are explicitly distinguished from random sampling. Step-by-step prompts follow selection, previews, results and reloaded progress. Founders remain visible for comparison. **Try level 1 freely** switches to normal chance-based play.
- **Better together:** independent assortment, joint probabilities, intermediate-generation planning, and an illustrated explanation of S-shaped population growth. Crowding is enabled; aging affects returning breeders.
- **Into the wild:** detailed explanations of inheritance versus environmental selection, genetic drift, and evaluating crosses under survival pressures. An interactive worked example compares 10 AA and 10 aa mice under heat, cold and food shortage, using the actual survival function and showing expected counts and allele proportions. It explicitly distinguishes these expectations from random outcomes and isolates environmental survival from aging/crowding.
- **New variations (level 4):** newborn-only mutation, identifying new variation, and preserving useful alleles. Default mutation is 1% per active allele copy.
- **A changing world (level 5):** one independent weather draw and one habitat-event draw per season, combined with mutation, aging and crowding. Students evaluate tradeoffs under multiple pressures.
- Each level introduces its new concepts; level 1 teaches through guided actions, while later levels include reasoning prompts and textbook context and explicitly extend beyond section 12.2. How to play lives in level 1; the sidebar promotion and session-length badge have been removed.
- Genes are labeled Fur, Ears, Tail, Coat, and Paws. The expandable visual trait atlas contrasts fur, ears, tails, coat patterns and paws with focused illustrations, short phenotype captions and AA/Aa/aa notation. Detailed explanations remain in Info → Biology & sources.
- All active genotypes and cross probabilities are always visible. Each planned pair has a graphical offspring preview with exact joint-genotype probabilities, including mutation. Up to three combinations are pictured (including a reachable target), with omitted probability grouped explicitly. An unselected planner shows a clearly labelled example cross.
- Students can filter the population by a trait, an allele carried, or an exact genotype. Separately, checkboxes choose genes to track with both allele frequencies, copy counts, carrier counts, breeding availability and genotype counts. Filter and tracking choices are saved.
- Allele warnings use the whole living population, including resting adults. They flag absent alleles, frequency at or below 15%, two or fewer carriers, or a drop of at least 15 percentage points to 30% or less. Warnings identify alleles needed for the target and link to carriers. Outside planning, carrier inspection opens a read-only list.
- The name pool now has 96 distinct creature names, with numbered variants when needed. New names avoid collisions with creatures retained in older saves.
- A mouse can join one pair per season. Any two living, available mice may pair in chance-based play. The guided example highlights its prescribed pair; filtering is introduced in free play and later levels.
- Current weather is visible before selection; future events are unknown when events are enabled.
- Parents may survive and return. Age independently changes survival and availability using `exp(-a * max(age - 1, 0))`. Age 1 is the first breeding season; aging does not change litter size.
- Inheritance is shown before survival. A target newborn must survive all applicable environment, aging, and crowding draws to count as a win.
- There is no hard population cap. Density-dependent survival is off in the first preset and on from level 2 onward; it can be changed independently in settings. Outdoor expeditions start with 84% baseline survival, before weather and other factors.
- `A_` accepts `AA` or `Aa`; `B_` accepts `BB` or `Bb`.
- Missing required alleles end an expedition only when mutation is off. With mutation enabled, a missing allele may reappear by chance; population collapse or the season limit still ends a run. Resting adults remain alive and can become available later.

The mice, trait mappings, and environmental advantages are fictional teaching examples. The engine models independent diploid loci and complete dominance. Optional mutation independently switches each active newborn allele copy between its two forms after inheritance and before survival. Adults do not mutate. This symmetric two-allele model and its 1% default rate are teaching choices, not real mouse mutation estimates. Real mutation can introduce many variants and effects outside this model. Migration, linkage, sex restrictions, and inbreeding effects are omitted. Choosing parents represents artificial selection; trait-dependent environmental survival represents a component of natural selection.

Mutation changes are recorded with the inherited and resulting genotype and number of changed copies, even when two flips preserve a heterozygous genotype. Purple genotype outlines and newborn reports mark these changes. Target probabilities and per-gene distributions include the configured mutation rate; Punnett squares remain explicitly labeled as inheritance before mutation. Very small nonzero probabilities use scientific notation. Journal exports include mutation and condition records.

The expanded single-condition pool has 18 possible seasons. It adds spring thaw, gusty winds, fog and dry spells, and makes the habitat events available in earlier outdoor levels too. In dual-event mode, weather has 8 possibilities; a separate habitat pool has 8 possibilities, including new shelter, tangled grasses, dark-soil clearings and damaged nests. Heat, cold and heavy rain each have draw weight 3; poor seed harvest has weight 2; other conditions have weight 1. These weights keep severe seasons present as the pool grows. Classic pools retain their original uniform draws (6 single conditions, or 4 weather × 4 habitat events). Current conditions are shown before breeding. Their survival shifts and active phenotype bonuses are added to baseline survival, then clamped once to 0–100%. Their offspring modifiers are added before litter variation and the minimum litter of one. These seeded draws do not depend on breeding choices or mutation rolls. Earlier outdoor levels retain a single mixed season-condition draw.

Crowding applies a phenotype-neutral survival factor `1 / (1 + r*N/K)` to every adult and newborn, using the living population N at the start of the season. Here r is half the configured litter size and K is the habitat resource reference (`config.capacity` internally). With full breeding, fixed litters, no aging and 100% environmental survival, expected population growth follows the Beverton–Holt discrete logistic model, approaching K in an S-shaped trend from small populations. Limited breeding, weather and other mortality can move the realized equilibrium below K; stochastic outcomes can overshoot it. K never truncates survivors. The journal plots actual population counts and a K reference line.

Existing version-1 through version-4 saves migrate to schema 5, preserving population, plans, custom settings, reflections, and past outcomes. Version-4 expeditions retain their tutorial setting and use classic condition draws; version-1/2/3 expeditions keep the guided tutorial off; version-1/2 saves retain mutation off and a single condition. Historical capacity losses remain labeled as old history. To load updated defaults for an existing level, use **Lab settings → Restore level defaults → Start with these settings**. Switching to a different level also loads its preset. New expedition replays the current settings. New level presets use the expanded condition pool; existing saves retain classic schedules. Lab settings → Condition variety selects either pool for a new run. Changing a tutorial model setting switches the draft to chance-based free play; changing the seed alone preserves the guide.

Crowding notes show the actual numerical calculation and expandable definitions of N, K and r, both before breeding and in results. For 8 mice, base litter 3 and K=40, the factor is 1/(1+1.5×8/40) ≈ 76.92%. Result calculations use the population at the start of that season. Seasonal litter bonuses do not alter r.

Info has Game basics and Biology & sources tabs with keyboard navigation. General genotype-chip and pre-survival probability explanations have moved there; redundant condition-status text has been removed from the playing area. Positive/negative events have distinct narratives and visual tone.

Breeding and advancing seasons keep focus in the playing area, instead of scrolling to the top. Closing a cross dialog restores focus without moving the page. The former footer is a feedback box: up to 2,000 characters saved on this device with **Save feedback**, retained across expeditions, and included in journal exports. No feedback is transmitted automatically and no server is required.

Original explanations link to OpenStax Biology 2e [12.2](https://openstax.org/books/biology-2e/pages/12-2-characteristics-and-traits), [12.3](https://openstax.org/books/biology-2e/pages/12-3-laws-of-inheritance), [19.1](https://openstax.org/books/biology-2e/pages/19-1-population-evolution), [19.2](https://openstax.org/books/biology-2e/pages/19-2-population-genetics), [19.3](https://openstax.org/books/biology-2e/pages/19-3-adaptive-evolution), and [45.3](https://openstax.org/books/biology-2e/pages/45-3-environmental-limits-to-population-growth). The interface and mouse illustrations are original.

## Development

Use Node.js 24 or later and run these commands from the project folder in PowerShell:

```powershell
npm.cmd ci
npm.cmd run dev
```

`dev` opens the Electron app. `dev:web` provides the same interface at `http://127.0.0.1:5173/` for browser testing. npm and Electron download caches stay in `.cache` within the project.

```powershell
npm.cmd test                 # Biology and simulation checks
npm.cmd run build            # TypeScript checks and production interface
npm.cmd run balance          # 200-seed strategy comparison per level
npm.cmd run package          # Windows app folder and ZIP
npm.cmd run test:desktop     # Extract ZIP, verify actual desktop startup, clean temporary copy
```

The package script follows Electron's documented [prebuilt-runtime packaging approach](https://www.electronjs.org/docs/latest/tutorial/application-distribution). It bundles the production interface and narrow preload bridge, retaining context isolation and the renderer sandbox. No installer or custom executable signing is added in this prototype.

`test:desktop` creates an isolated test profile and reads renderer readiness; it does not use or reset the student's saved run. In a restricted execution environment, it may need to run outside that execution sandbox. It does not change Windows ACLs or disable Electron's sandbox.

## Validation and limits

The 35 simulation checks cover Mendelian crosses, allele provenance and sampling, mutation-aware probabilities and 50,000 mutation samples, active-locus mutation records, newborn-only mutation and allele rescue, genotype filters, rare/lost allele counting, dual conditions and combined effects, legacy save migration, name uniqueness, required survival, aging, reproducibility, crowding, expected sigmoid growth, and invalid settings. Added checks verify the two-season tutorial across 25 seeds, version-3 save preservation, journal feedback, complete graphical-preview probability accounting, expanded-pool reachability and category separation, active-locus effects and combined bonuses, selection-example arithmetic including extinction, and version-4 save preservation.

The strategy diagnostic uses seeds `balance-0` through `balance-199` and compares a simple immediate-probability strategy with random pairings. It is not a student grade or proof that one strategy is optimal:

| Level            | Probability-aware wins | Random-pairing wins | Mean rounds for probability-aware runs |
| ---------------- | ---------------------: | ------------------: | -------------------------------------: |
| First crosses*   |                200/200 |             200/200 |                                   2.00 |
| Better together  |                197/200 |             109/200 |                                   2.90 |
| Into the wild    |                128/200 |              50/200 |                                   4.77 |
| New variations   |                129/200 |              47/200 |                                   5.05 |
| A changing world |                105/200 |              34/200 |                                   5.10 |

These results use the expanded pool. The earlier classic wild preset had 104/200 probability-policy wins and 44/200 random-policy wins; it remains available for the previously chosen challenge. The automated strategy considers only immediate target probability, not weather survival or preserving future options.

*First crosses follows the prescribed tutorial crosses, so its success and duration are fixed; it does not compare strategies. Expanded outdoor pools change the sampled conditions and balance; basics and combinations remain unchanged.

Diagnostics and an example journal are in `artifacts`. Browser checks verified pairing, saved plans, a complete expedition, victory, returning adults, reflections, export, settings, and modal keyboard focus. The packaged ZIP passed the native Windows startup check. The native export dialog was not driven by UI automation; its bridge was checked and browser export was tested end to end.

Version 0.3 browser checks also verified genotype/carrier filters and persistence, selected-gene tracking, a two-carrier c warning and its link, newborn mutation display, probability differences before/after mutation, dual-event survival/litter effects in planning and reports, post-season carrier inspection, percentage controls and restoring defaults. The level-2 growth illustration starts with a small illustrative population and clearly states ideal assumptions; it is separate from the actual expedition chart.

Version 0.4 browser checks verified both tutorial seasons, reversed parent selection, reload of a planned tutorial cross, AA/Aa/aa visual probabilities, the season-2 surviving aa target, feedback saving and reloading, and normal three-gene breeding. Result headings remained about 24 pixels from the viewport top after breeding, with the page still scrolled to the playing area. No browser warnings/errors were captured in this session.

The full session is designed for under 20 minutes, with at most eight seasons by default. Actual completion time and educational outcomes still require student playtesting. This is a prototype for review, not a completed classroom study.
