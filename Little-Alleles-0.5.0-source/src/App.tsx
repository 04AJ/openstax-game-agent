import { useEffect, useLayoutEffect, useRef, useState } from "react";
import {
  GENES,
  LEVELS,
  TRAITS,
  ageFactor,
  configErrors,
  createRun,
  crowdingProbability,
  crossDistribution,
  dominant,
  environmentalEventFor,
  frequencies,
  restoreRun,
  journal,
  matchesTarget,
  matchesGeneFilter,
  nextRound,
  offspringRange,
  preset,
  resolveRound,
  ruleLabel,
  survivalProbability,
  targetProbability,
  tutorialParents,
  validatePairs,
  weatherFor,
} from "./game/engine.ts";
import type {
  Config,
  Gene,
  GeneFilterRule,
  LevelId,
  Mouse,
  Pair,
  Run,
  TargetRule,
} from "./game/engine.ts";
import {
  GeneChips,
  GeneDot,
  Icon,
  Modal,
  MouseArt,
  Percent,
  TargetChips,
} from "./components.tsx";
import { ConditionCards, GenePoolPanel, GrowthLesson } from "./lab-panels.tsx";
import {
  CrowdingNote,
  SelectionLesson,
  VisualTraitKey,
} from "./field-tools.tsx";
import { InfoView } from "./info.tsx";
import {
  FirstLevelHelp,
  OffspringPreview,
  TutorialHint,
} from "./learning-tools.tsx";

type Page = "game" | "journal" | "guide" | "settings";
const SAVE_KEY = "little-alleles-save-v1";
const FEEDBACK_KEY = "little-alleles-feedback-v1";
function loadFeedback(): string {
  try {
    return (localStorage.getItem(FEEDBACK_KEY) ?? "").slice(0, 2000);
  } catch {
    return "";
  }
}
const COLORS = ["#487c5a", "#c48c43", "#7295b2", "#9e78a3", "#c77671"];
function loadSave(): {
  run: Run;
  reflections: Record<number, string>;
  pairs: Pair[];
  pending: string | null;
  geneFilter: { gene: Gene | "all"; rule: GeneFilterRule };
  trackedGenes: Gene[];
} | null {
  try {
    const value = JSON.parse(localStorage.getItem(SAVE_KEY) ?? "null");
    const run = value ? restoreRun(value.run) : null;
    if (run) {
      const plans =
        Array.isArray(value.pairs) &&
        value.pairs.every(
          (p: Pair) =>
            p && typeof p.first === "string" && typeof p.second === "string",
        )
          ? value.pairs
          : [];
      const pairs =
        run.phase === "planning" && plans.length && !validatePairs(run, plans)
          ? plans
          : [];
      const used = new Set(pairs.flatMap((p: Pair) => [p.first, p.second]));
      const pending =
        run.phase === "planning" &&
        run.population.some(
          (m) => m.id === value.pending && m.available && !used.has(m.id),
        )
          ? value.pending
          : null;
      const reflections = Object.fromEntries(
        Object.entries(value.reflections ?? {})
          .filter(
            ([key, text]) => /^\d+$/.test(key) && typeof text === "string",
          )
          .map(([key, text]) => [key, (text as string).slice(0, 2000)]),
      );
      const active = GENES.slice(0, run.config.loci);
      const geneFilter =
        value.geneFilter &&
        (value.geneFilter.gene === "all" ||
          active.includes(value.geneFilter.gene)) &&
        [
          "any",
          "dominant",
          "lowerCarrier",
          "homoDominant",
          "heterozygous",
          "recessive",
        ].includes(value.geneFilter.rule)
          ? value.geneFilter
          : { gene: "all", rule: "any" };
      const trackedGenes = Array.isArray(value.trackedGenes)
        ? active.filter((g) => value.trackedGenes.includes(g))
        : active;
      return { run, reflections, pairs, pending, geneFilter, trackedGenes };
    }
  } catch {
    /* A broken save is ignored; a fresh expedition remains available. */
  }
  return null;
}
const saved = loadSave();

export default function App() {
  const [run, setRun] = useState<Run>(
    () => saved?.run ?? createRun(preset("basics")),
  );
  const [page, setPage] = useState<Page>("game");
  const [pairs, setPairs] = useState<Pair[]>(saved?.pairs ?? []);
  const [pending, setPending] = useState<string | null>(saved?.pending ?? null);
  const [reflections, setReflections] = useState<Record<number, string>>(
    saved?.reflections ?? {},
  );
  const [feedback, setFeedback] = useState(loadFeedback);
  const [savedFeedback, setSavedFeedback] = useState(loadFeedback);
  const [feedbackStatus, setFeedbackStatus] = useState("");
  const [newLevel, setNewLevel] = useState<LevelId | "same" | null>(null);
  const [cross, setCross] = useState<Pair | null>(null);
  const [notice, setNotice] = useState("");
  const [filter, setFilter] = useState<"all" | "available">("all");
  const [geneFilter, setGeneFilter] = useState<{
    gene: Gene | "all";
    rule: GeneFilterRule;
  }>(saved?.geneFilter ?? { gene: "all", rule: "any" });
  const [trackedGenes, setTrackedGenes] = useState<Gene[]>(
    saved?.trackedGenes ?? GENES.slice(0, run.config.loci),
  );
  const [carrierView, setCarrierView] = useState<{
    gene: Gene;
    rule: GeneFilterRule;
  } | null>(null);
  const [draft, setDraft] = useState<Config>(run.config);
  const [saveOkay, setSaveOkay] = useState(true);
  const populationRef = useRef<HTMLElement>(null);
  const resultsRef = useRef<HTMLElement>(null);
  const scrollTarget = useRef<"population" | "results" | null>(null);
  useLayoutEffect(() => {
    const target =
      scrollTarget.current === "results"
        ? resultsRef.current
        : scrollTarget.current === "population"
          ? populationRef.current
          : null;
    scrollTarget.current = null;
    if (!target) return;
    // Keep attention in the playing area when its contents change. Never send
    // a season transition back to the page heading above the lesson panels.
    const top = target.getBoundingClientRect().top;
    if (top < 20 || top > window.innerHeight / 2)
      window.scrollBy({ top: top - 24, behavior: "instant" });
    target.focus({ preventScroll: true });
  }, [run.phase, run.round]);
  useEffect(() => {
    // Fast refresh can retain an older in-memory save while source is updated.
    if (Number(run.version) !== 5) {
      const restored = restoreRun(run);
      if (restored) setRun(restored);
    }
  }, [run]);
  useEffect(() => {
    try {
      localStorage.setItem(
        SAVE_KEY,
        JSON.stringify({
          run,
          reflections,
          pairs,
          pending,
          geneFilter,
          trackedGenes,
        }),
      );
      setSaveOkay(true);
    } catch {
      setSaveOkay(false);
    }
  }, [run, reflections, pairs, pending, geneFilter, trackedGenes]);
  useEffect(() => {
    setDraft(structuredClone(run.config));
  }, [run.config]);
  useEffect(() => {
    if (!notice) return;
    const timer = setTimeout(() => setNotice(""), 5000);
    return () => clearTimeout(timer);
  }, [notice]);
  useEffect(() => {
    const escape = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setCross(null);
        setNewLevel(null);
        setCarrierView(null);
      }
    };
    window.addEventListener("keydown", escape);
    return () => window.removeEventListener("keydown", escape);
  }, []);
  const weather = weatherFor(run.config, run.round);
  const environmentalEvent = environmentalEventFor(run.config, run.round);
  const level = LEVELS.find((l) => l.id === run.config.level)!;
  const report = run.reports.at(-1);
  const used = new Set(pairs.flatMap((p) => [p.first, p.second]));
  const currentMice = run.population.filter(
    (m) =>
      run.config.tutorialEnabled ||
      ((filter === "all" || m.available) &&
        matchesGeneFilter(m, geneFilter.gene, geneFilter.rule)),
  );
  const lookup = (id: string) => run.population.find((m) => m.id === id)!;
  const available = run.population.filter((m) => m.available).length;
  const [minChildren, maxChildren] = offspringRange(
    run.config,
    weather,
    environmentalEvent,
    run.round,
  );
  const tutorialIds = tutorialParents(run);
  const crowdingChance = crowdingProbability(run.config, run.population.length);

  function selectMouse(mouse: Mouse) {
    if (!mouse.available || used.has(mouse.id) || run.phase !== "planning")
      return;
    if (run.config.tutorialEnabled && !tutorialIds.includes(mouse.id)) return;
    if (pending === mouse.id) {
      setPending(null);
      return;
    }
    if (pairs.length >= Math.floor(run.config.breederLimit / 2)) {
      setNotice(
        "Your breeding group is full. Remove a pair to try another combination.",
      );
      return;
    }
    if (!pending) setPending(mouse.id);
    else {
      setPairs([...pairs, { first: pending, second: mouse.id }]);
      setPending(null);
    }
  }
  function start(config: Config) {
    try {
      setRun(createRun(config));
      setPairs([]);
      setPending(null);
      setReflections({});
      setNewLevel(null);
      setPage("game");
      setFilter("all");
      setGeneFilter({ gene: "all", rule: "any" });
      setTrackedGenes(GENES.slice(0, config.loci));
      setCarrierView(null);
      window.scrollTo({ top: 0 });
    } catch (error) {
      setNotice((error as Error).message);
    }
  }
  function breedSeason() {
    try {
      const result = resolveRound(run, pairs);
      scrollTarget.current = "results";
      setRun(result);
      setPairs([]);
      setPending(null);
    } catch (error) {
      setNotice((error as Error).message);
    }
  }
  async function exportJournal() {
    const content = journal(run, reflections, savedFeedback);
    try {
      if (window.desktop) {
        if (await window.desktop.exportJournal(content))
          setNotice("Field journal saved.");
      } else {
        const url = URL.createObjectURL(
          new Blob([content], { type: "application/json" }),
        );
        const link = document.createElement("a");
        link.href = url;
        link.download = "little-alleles-journal.json";
        link.click();
        URL.revokeObjectURL(url);
        setNotice("Field journal exported.");
      }
    } catch {
      setNotice("The journal could not be saved. Please try another location.");
    }
  }
  const navigation: { page: Page; icon: string; label: string }[] = [
    { page: "game", icon: "flask", label: "Meadow lab" },
    { page: "journal", icon: "chart", label: "Field journal" },
    { page: "guide", icon: "book", label: "Info" },
    { page: "settings", icon: "settings", label: "Lab settings" },
  ];

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <button
          className="brand"
          onClick={() => setPage("game")}
          aria-label="Little Alleles home"
        >
          <span className="brand-icon">
            <Icon name="mouse" size={28} />
          </span>
          <span>
            little alleles<small>THE MEADOW LAB</small>
          </span>
        </button>
        <div className="sidebar-label">YOUR FIELD STATION</div>
        <nav>
          {navigation.map((item) => (
            <button
              key={item.page}
              className={`nav-item ${page === item.page ? "active" : ""}`}
              onClick={() => {
                setPage(item.page);
                window.scrollTo({ top: 0 });
              }}
            >
              <Icon name={item.icon} />
              {item.label}
              {page === item.page && <span className="nav-dot" />}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <span className={`status-dot ${saveOkay ? "" : "warning"}`} />
          {saveOkay
            ? "Progress saved on this device"
            : "Save unavailable · export journal"}
          <small>College biology · Prototype 0.5</small>
        </div>
      </aside>
      <main className="main-content">
        <header className="topbar">
          <div className="breadcrumb">
            FIELD STATION <span>/</span>{" "}
            {page === "game"
              ? "YOUR EXPEDITION"
              : navigation.find((n) => n.page === page)?.label.toUpperCase()}
          </div>
          <button className="quiet-button" onClick={() => setNewLevel("same")}>
            <Icon name="refresh" size={16} />
            New expedition
          </button>
        </header>
        {page === "game" && (
          <>
            <div className="page-heading">
              <div>
                <div className="eyebrow">LEARN BY MAKING CHOICES</div>
                <h1>The meadow is yours to explore.</h1>
                <p>
                  Small mice, inherited traits, and a plan for the next season.
                </p>
              </div>
            </div>
            <div className="level-tabs" aria-label="Level selection">
              {LEVELS.map((l) => (
                <button
                  key={l.id}
                  className={`level-tab ${run.config.level === l.id ? "active" : ""}`}
                  onClick={() => {
                    if (l.id !== run.config.level) setNewLevel(l.id);
                  }}
                >
                  <span>{l.number}</span>
                  <div>
                    <strong>{l.title}</strong>
                    <small>{l.subtitle}</small>
                  </div>
                  {run.config.level === l.id && <Icon name="check" size={18} />}
                </button>
              ))}
            </div>
            <section
              className={`mission-card ${run.phase === "won" ? "mission-won" : ""}`}
            >
              <div className="mission-copy">
                <div className="eyebrow">
                  {run.phase === "won"
                    ? "DISCOVERY MADE"
                    : run.phase === "lost"
                      ? "EXPEDITION COMPLETE"
                      : `YOUR MISSION · ${level.title.toUpperCase()}`}
                </div>
                <h2>
                  {run.phase === "won"
                    ? "A little mouse. A big discovery."
                    : run.phase === "lost"
                      ? "Every expedition teaches something."
                      : "Meet your next generation."}
                </h2>
                <p>
                  {run.phase === "won"
                    ? `${report?.winningMouse?.name} inherited the target combination and survived this season.`
                    : run.phase === "lost"
                      ? run.lostReason
                      : `Breed one offspring that matches the target and survives the season.`}
                </p>
                <div className="mission-meta">
                  <span>
                    <Icon name="leaf" size={15} />
                    {run.config.loci} active{" "}
                    {run.config.loci === 1 ? "gene" : "genes"}
                  </span>
                  <span>
                    <Icon name="clock" size={15} />
                    Season {run.round} of {run.config.maxRounds}
                  </span>
                </div>
              </div>
              <div className="mission-target">
                <span className="eyebrow">TARGET GENOTYPE</span>
                <TargetChips
                  target={run.config.target}
                  loci={run.config.loci}
                />
                <small>
                  An underscore accepts either allele: A_ means AA or Aa.
                </small>
              </div>
              <div className="mission-decoration" aria-hidden="true">
                <Icon name="leaf" size={120} />
              </div>
            </section>
            {run.config.level === "basics" && (
              <FirstLevelHelp
                run={run}
                pairs={pairs}
                pending={pending}
                onFreePlay={() =>
                  start({
                    ...preset("basics", run.config.seed),
                    tutorialEnabled: false,
                    startingPopulation: 8,
                    offspringPerPair: 3,
                    maxRounds: 8,
                    breederLimit: 8,
                  })
                }
                onTutorial={() => start(preset("basics", run.config.seed))}
              />
            )}
            {!run.config.tutorialEnabled && (
              <LearningPanel level={level} config={run.config} />
            )}
            <VisualTraitKey loci={run.config.loci} />
            {!run.config.tutorialEnabled && (
              <GenePoolPanel
                run={run}
                tracked={trackedGenes}
                onTrack={(gene) =>
                  setTrackedGenes(
                    trackedGenes.includes(gene)
                      ? trackedGenes.filter((g) => g !== gene)
                      : [...trackedGenes, gene],
                  )
                }
                onInspect={(gene, rule) => {
                  if (run.phase !== "planning") setCarrierView({ gene, rule });
                  else {
                    setFilter("all");
                    setGeneFilter({ gene, rule });
                    populationRef.current?.scrollIntoView({
                      behavior: "smooth",
                      block: "start",
                    });
                  }
                }}
              />
            )}
            {run.phase === "planning" ? (
              <div className="game-grid">
                <section
                  className="population-panel"
                  ref={populationRef}
                  tabIndex={-1}
                >
                  <div className="section-heading">
                    <div>
                      <h2>
                        Your population{" "}
                        <span className="count-badge">
                          {run.population.length}
                        </span>
                      </h2>
                      <p>
                        Choose two available mice to create a breeding pair.
                      </p>
                    </div>
                    {!run.config.tutorialEnabled && (
                      <div className="segmented">
                        <button
                          className={filter === "all" ? "active" : ""}
                          onClick={() => setFilter("all")}
                        >
                          All
                        </button>
                        <button
                          className={filter === "available" ? "active" : ""}
                          onClick={() => setFilter("available")}
                        >
                          Available
                        </button>
                      </div>
                    )}
                  </div>
                  {run.config.tutorialEnabled && (
                    <TutorialHint run={run} pairs={pairs} pending={pending} />
                  )}
                  {!run.config.tutorialEnabled && (
                    <div className="gene-filter-controls">
                      <label>
                        Filter by trait
                        <select
                          aria-label="Population trait filter"
                          value={geneFilter.gene}
                          onChange={(e) =>
                            setGeneFilter({
                              gene: e.target.value as Gene | "all",
                              rule: "any",
                            })
                          }
                        >
                          <option value="all">All traits</option>
                          {GENES.slice(0, run.config.loci).map((g) => (
                            <option key={g} value={g}>
                              {TRAITS[g].name} ({g}/{g.toLowerCase()})
                            </option>
                          ))}
                        </select>
                      </label>
                      {geneFilter.gene !== "all" && (
                        <label>
                          Allele or genotype
                          <select
                            aria-label="Population allele or genotype filter"
                            value={geneFilter.rule}
                            onChange={(e) =>
                              setGeneFilter({
                                ...geneFilter,
                                rule: e.target.value as GeneFilterRule,
                              })
                            }
                          >
                            <option value="any">Any genotype</option>
                            <option value="dominant">
                              Carries {geneFilter.gene}
                            </option>
                            <option value="lowerCarrier">
                              Carries {geneFilter.gene.toLowerCase()}
                            </option>
                            <option value="homoDominant">
                              Exactly {geneFilter.gene.repeat(2)}
                            </option>
                            <option value="heterozygous">
                              Exactly{" "}
                              {geneFilter.gene + geneFilter.gene.toLowerCase()}
                            </option>
                            <option value="recessive">
                              Exactly {geneFilter.gene.toLowerCase().repeat(2)}
                            </option>
                          </select>
                        </label>
                      )}
                      <span>
                        {currentMice.length} of {run.population.length} mice
                        shown
                      </span>
                      {geneFilter.gene !== "all" && (
                        <button
                          className="clear-gene-filter"
                          onClick={() =>
                            setGeneFilter({ gene: "all", rule: "any" })
                          }
                        >
                          Clear trait filter
                        </button>
                      )}
                    </div>
                  )}
                  <div className="population-summary">
                    <span>
                      <i className="status-dot" />
                      {run.config.tutorialEnabled
                        ? `${tutorialIds.length} tutorial parents`
                        : `${available} available`}
                    </span>
                    <span>
                      {run.config.tutorialEnabled
                        ? `${run.population.length - tutorialIds.length} founders to observe`
                        : `${run.population.length - available} resting this season`}
                    </span>
                    <span>
                      {run.config.densityEnabled
                        ? `Habitat support K = ${run.config.capacity}`
                        : "Crowding off"}
                    </span>
                  </div>
                  {run.config.densityEnabled && (
                    <CrowdingNote
                      config={run.config}
                      populationSize={run.population.length}
                      chance={crowdingChance}
                    />
                  )}
                  <div className="mouse-grid">
                    {currentMice.map((mouse) => (
                      <button
                        key={mouse.id}
                        className={`mouse-card ${pending === mouse.id ? "selected" : ""} ${used.has(mouse.id) ? "paired" : ""} ${!mouse.available ? "unavailable" : ""} ${run.config.tutorialEnabled && tutorialIds.includes(mouse.id) ? "tutorial-parent" : ""}`}
                        onClick={() => selectMouse(mouse)}
                        disabled={
                          !mouse.available ||
                          used.has(mouse.id) ||
                          (run.config.tutorialEnabled &&
                            !tutorialIds.includes(mouse.id))
                        }
                        aria-label={`Select ${mouse.name}, ${GENES.slice(
                          0,
                          run.config.loci,
                        )
                          .map((g) => mouse.genome[g])
                          .join(" ")}`}
                        aria-pressed={
                          pending === mouse.id || used.has(mouse.id)
                        }
                      >
                        <div className="mouse-card-top">
                          <span
                            className={`availability ${!mouse.available ? "resting" : used.has(mouse.id) ? "in-pair" : ""}`}
                          >
                            {used.has(mouse.id)
                              ? "Paired"
                              : mouse.available
                                ? run.config.tutorialEnabled
                                  ? tutorialIds.includes(mouse.id)
                                    ? "Tutorial parent"
                                    : "Observe founder"
                                  : "Available"
                                : "Resting"}
                          </span>
                          <span
                            className={`select-circle ${pending === mouse.id || used.has(mouse.id) ? "checked" : ""}`}
                          >
                            <Icon
                              name={
                                pending === mouse.id || used.has(mouse.id)
                                  ? "check"
                                  : "plus"
                              }
                              size={13}
                            />
                          </span>
                        </div>
                        <div className="mouse-card-body">
                          <div className="portrait">
                            <MouseArt
                              genome={mouse.genome}
                              loci={run.config.loci}
                            />
                          </div>
                          <div>
                            <strong>{mouse.name}</strong>
                            <span>
                              Age {mouse.age} ·{" "}
                              {mouse.birthRound === 0
                                ? "Founder"
                                : `Born S${mouse.birthRound}`}
                            </span>
                            <small>
                              {
                                TRAITS.A[
                                  dominant(mouse.genome, "A")
                                    ? "dominant"
                                    : "recessive"
                                ]
                              }
                            </small>
                            {mouse.mutations?.length > 0 && (
                              <span className="mutation-badge">
                                Mutation at birth · S{mouse.birthRound}
                              </span>
                            )}
                          </div>
                        </div>
                        <GeneChips
                          genome={mouse.genome}
                          loci={run.config.loci}
                          target={run.config.target}
                          mutations={mouse.mutations}
                        />
                        <div
                          className="mouse-card-footer"
                          title="Environmental survival × age survival × crowding survival. Crowding uses the beginning-of-season population."
                        >
                          <span>Season survival chance</span>
                          <strong>
                            <Percent
                              value={
                                survivalProbability(
                                  mouse.genome,
                                  run.config,
                                  weather,
                                  environmentalEvent,
                                ) *
                                ageFactor(
                                  run.config.ageSurvivalDecay,
                                  mouse.age,
                                ) *
                                crowdingChance
                              }
                            />
                          </strong>
                        </div>
                      </button>
                    ))}
                  </div>
                  {!currentMice.length && (
                    <div className="empty-state">
                      {run.population.length === 0
                        ? "No living mice remain."
                        : geneFilter.gene !== "all" || filter === "available"
                          ? "No mice match these filters. Clear the trait filter or choose All to include resting mice."
                          : "No mice are available this season. You can wait a season for another availability draw."}
                    </div>
                  )}
                </section>
                <aside className="planner-column">
                  {run.config.tutorialEnabled ? (
                    <div className="tutorial-conditions">
                      <strong>Guided example · season {run.round}</strong>
                      <p>{minChildren} fixed newborns · everyone survives</p>
                    </div>
                  ) : (
                    <ConditionCards
                      weather={weather}
                      event={environmentalEvent}
                      range={[minChildren, maxChildren]}
                      config={run.config}
                    />
                  )}
                  <section className="pair-planner">
                    <div className="section-heading">
                      <h2>Breeding plan</h2>
                      <span className="count-badge">
                        {pairs.length}/{Math.floor(run.config.breederLimit / 2)}
                      </span>
                    </div>
                    <p className="muted small">
                      Each mouse can join one pair this season.
                    </p>
                    {pairs.map((pair, i) => {
                      const probability = targetProbability(
                        lookup(pair.first).genome,
                        lookup(pair.second).genome,
                        run.config,
                      );
                      return (
                        <div className="planned-pair" key={pair.first}>
                          <div className="pair-names">
                            <span className="pair-number">{i + 1}</span>
                            <strong>
                              {lookup(pair.first).name} <span>×</span>{" "}
                              {lookup(pair.second).name}
                            </strong>
                            <button
                              className="icon-button"
                              onClick={() =>
                                setPairs(pairs.filter((p) => p !== pair))
                              }
                              aria-label={`Remove pair ${i + 1}`}
                            >
                              <Icon name="close" size={15} />
                            </button>
                          </div>
                          <div className="pair-probability">
                            <span>Target at birth</span>
                            <strong>
                              <Percent value={probability} />
                            </strong>
                          </div>
                          {probability === 0 && (
                            <p className="intermediate-note">
                              No immediate target. This cross may combine useful
                              alleles for a later season.
                            </p>
                          )}
                          <OffspringPreview
                            first={lookup(pair.first).genome}
                            second={lookup(pair.second).genome}
                            config={run.config}
                          />
                          <button
                            className="text-button"
                            onClick={() => setCross(pair)}
                          >
                            Explore this cross <Icon name="arrow" size={14} />
                          </button>
                        </div>
                      );
                    })}
                    {pairs.length < Math.floor(run.config.breederLimit / 2) && (
                      <div
                        className={`pair-placeholder ${pending ? "has-parent" : ""}`}
                      >
                        {pending ? (
                          <>
                            <MouseArt
                              genome={lookup(pending).genome}
                              loci={run.config.loci}
                            />
                            <strong>{lookup(pending).name} + a partner</strong>
                            <p>Choose a second mouse from your population.</p>
                            <button
                              className="text-button"
                              onClick={() => setPending(null)}
                            >
                              Clear selection
                            </button>
                          </>
                        ) : (
                          <>
                            <span className="placeholder-icon">
                              <Icon name="plus" size={22} />
                            </span>
                            <strong>
                              {pairs.length
                                ? "Add another pair"
                                : "Your first pair starts here"}
                            </strong>
                            <p>
                              Select two mice to see their offspring
                              probabilities.
                            </p>
                            {!pairs.length && (
                              <OffspringPreview
                                first={{
                                  A: "Aa",
                                  B: "Bb",
                                  C: "Cc",
                                  D: "Dd",
                                  E: "Ee",
                                }}
                                second={{
                                  A: "Aa",
                                  B: "Bb",
                                  C: "Cc",
                                  D: "Dd",
                                  E: "Ee",
                                }}
                                config={{
                                  ...run.config,
                                  loci: 1,
                                  mutationRate: 0,
                                }}
                                example
                              />
                            )}
                          </>
                        )}
                      </div>
                    )}
                    <div className="plan-totals">
                      <span>
                        Breeding mice
                        <strong>
                          {pairs.length * 2}/{run.config.breederLimit}
                        </strong>
                      </span>
                      <span>
                        Expected newborns
                        <strong>
                          {minChildren === maxChildren
                            ? pairs.length * minChildren
                            : `${pairs.length * minChildren}–${pairs.length * maxChildren}`}
                        </strong>
                      </span>
                    </div>
                    <button
                      type="button"
                      className="primary-button full-width"
                      onClick={breedSeason}
                      disabled={!!pending || (!pairs.length && available >= 2)}
                    >
                      {pairs.length
                        ? "Breed & discover"
                        : available < 2
                          ? "Wait a season"
                          : "Choose your pairs"}
                      <Icon name="arrow" size={18} />
                    </button>
                  </section>
                </aside>
              </div>
            ) : (
              report && (
                <section
                  className="results-panel"
                  ref={resultsRef}
                  tabIndex={-1}
                >
                  <div className="section-heading">
                    <div>
                      <div className="eyebrow">
                        SEASON {report.round} ·{" "}
                        {report.weather.title.toUpperCase()}
                        {report.environmentalEvent &&
                          ` + ${report.environmentalEvent.title.toUpperCase()}`}
                      </div>
                      <h2>First inheritance. Then survival.</h2>
                      <p>
                        Compare all newborns with the mice that made it through
                        the season.
                      </p>
                    </div>
                    {run.phase === "results" ? (
                      <button
                        className="primary-button"
                        onClick={() => {
                          scrollTarget.current = "population";
                          setRun(nextRound(run));
                        }}
                      >
                        Plan season {run.round + 1}
                        <Icon name="arrow" size={18} />
                      </button>
                    ) : (
                      <button
                        className="primary-button"
                        onClick={() => setPage("journal")}
                      >
                        Review field journal
                        <Icon name="arrow" size={18} />
                      </button>
                    )}
                  </div>
                  {run.config.tutorialEnabled && (
                    <TutorialHint run={run} pairs={pairs} pending={pending} />
                  )}
                  <div className="result-stats">
                    <div>
                      <span className="stat-icon">
                        <Icon name="mouse" />
                      </span>
                      <strong>{report.offspring.length}</strong>
                      <span>Newborns</span>
                    </div>
                    <div>
                      <span className="stat-icon">
                        <Icon name="heart" />
                      </span>
                      <strong>
                        {report.offspring.filter((o) => o.survived).length}
                      </strong>
                      <span>Surviving offspring</span>
                    </div>
                    <div>
                      <span className="stat-icon">
                        <Icon name="refresh" />
                      </span>
                      <strong>
                        {report.adults.filter((o) => o.survived).length}
                      </strong>
                      <span>Returning adults</span>
                    </div>
                    <div>
                      <span className="stat-icon">
                        <Icon name="leaf" />
                      </span>
                      <strong>{report.survivorCount}</strong>
                      <span>Total living mice</span>
                    </div>
                  </div>
                  {run.config.densityEnabled &&
                    report.survivalModel !== "legacy-capacity" && (
                      <CrowdingNote
                        config={run.config}
                        populationSize={report.startingSize}
                        chance={report.crowdingChance}
                        past
                      />
                    )}
                  <div className="results-grid">
                    {report.offspring.map((outcome) => (
                      <div
                        className={`offspring-card ${outcome.survived ? "" : "did-not-survive"} ${outcome.survived && matchesTarget(outcome.mouse.genome, run.config) ? "winner" : ""}`}
                        key={outcome.mouse.id}
                      >
                        <MouseArt
                          genome={outcome.mouse.genome}
                          loci={run.config.loci}
                        />
                        <div className="offspring-content">
                          <strong>
                            {outcome.mouse.name}
                            {outcome.survived &&
                              matchesTarget(
                                outcome.mouse.genome,
                                run.config,
                              ) && (
                                <span className="winner-tag">
                                  Target reached
                                </span>
                              )}
                          </strong>
                          <GeneChips
                            genome={outcome.mouse.genome}
                            loci={run.config.loci}
                            target={run.config.target}
                            mutations={outcome.mouse.mutations}
                          />
                          {outcome.mouse.mutations?.length > 0 && (
                            <div className="mutation-record">
                              <strong>Newborn mutation</strong>
                              {outcome.mouse.mutations.map((change) => (
                                <span key={change.gene}>
                                  {TRAITS[change.gene].shortName}: {change.from}{" "}
                                  → {change.to} ({change.changedCopies} allele{" "}
                                  {change.changedCopies === 1
                                    ? "copy"
                                    : "copies"}{" "}
                                  changed)
                                </span>
                              ))}
                            </div>
                          )}
                          <span className="offspring-status">
                            <Icon
                              name={outcome.survived ? "check" : "close"}
                              size={14}
                            />
                            {outcome.survived
                              ? "Survived the season"
                              : outcome.reason === "crowding"
                                ? "Did not survive resource competition"
                                : outcome.reason === "capacity"
                                  ? "Lost in the former capacity draw (saved history)"
                                  : outcome.reason === "aging"
                                    ? "Did not survive the aging draw"
                                    : "Did not survive the environmental draw"}
                          </span>
                          <small>
                            {report.survivalModel === "legacy-capacity"
                              ? "Survival before former capacity draw: "
                              : "Season survival chance: "}
                            <Percent
                              value={
                                outcome.environmentalChance *
                                outcome.agingChance *
                                outcome.crowdingChance
                              }
                            />
                            {!outcome.survived &&
                            matchesTarget(outcome.mouse.genome, run.config)
                              ? " · Matched at birth; survival was required."
                              : ""}
                          </small>
                        </div>
                      </div>
                    ))}
                  </div>
                  {report.environmentalEvent && (
                    <p className="conditions-report small muted">
                      Weather: {report.weather.title}. Environment:{" "}
                      {report.environmentalEvent.title}. Reported condition
                      survival and offspring counts include both events.
                    </p>
                  )}
                  {!report.offspring.length && (
                    <div className="empty-state">
                      No breeding pairs this season. Surviving adults may become
                      available next season.
                    </div>
                  )}
                  <details className="adult-details">
                    <summary>
                      What happened to the {report.adults.length} adult mice?
                    </summary>
                    <div className="table-scroll">
                      <table>
                        <thead>
                          <tr>
                            <th>Mouse</th>
                            <th>Age</th>
                            <th>Environment</th>
                            <th>Age survival</th>
                            <th>Crowding</th>
                            <th>Result</th>
                          </tr>
                        </thead>
                        <tbody>
                          {report.adults.map((o) => (
                            <tr key={o.mouse.id}>
                              <td>{o.mouse.name}</td>
                              <td>{o.mouse.age}</td>
                              <td>
                                <Percent value={o.environmentalChance} />
                              </td>
                              <td>
                                <Percent value={o.agingChance} />
                              </td>
                              <td>
                                <Percent value={o.crowdingChance} />
                              </td>
                              <td>
                                {o.survived
                                  ? run.population.find(
                                      (m) => m.id === o.mouse.id,
                                    )?.available
                                    ? "Survived · available next season"
                                    : "Survived · resting next season"
                                  : `Did not survive · ${o.reason}`}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </details>
                  <div className="reflection-box">
                    <span className="tiny-icon">
                      <Icon name="book" />
                    </span>
                    <div>
                      <h3>Pause, compare, plan.</h3>
                      <p>
                        Which pairing would you keep or change next season? Use
                        inheritance probabilities and survival results to
                        explain.
                      </p>
                      <textarea
                        aria-label="Season reflection"
                        placeholder="Write a short note for your field journal (optional)…"
                        value={reflections[run.round] ?? ""}
                        onChange={(e) =>
                          setReflections({
                            ...reflections,
                            [run.round]: e.target.value.slice(0, 2000),
                          })
                        }
                      />
                    </div>
                  </div>
                  {(run.phase === "won" || run.phase === "lost") && (
                    <div className="end-actions">
                      <button
                        className="secondary-button"
                        onClick={exportJournal}
                      >
                        <Icon name="download" size={17} />
                        Export journal
                      </button>
                      <button
                        className="secondary-button"
                        onClick={() => setNewLevel("same")}
                      >
                        Try this seed again
                      </button>
                      {run.phase === "won" && run.config.level !== "wild" && (
                        <button
                          className="primary-button"
                          onClick={() =>
                            setNewLevel(
                              run.config.level === "basics"
                                ? "combinations"
                                : "wild",
                            )
                          }
                        >
                          Explore the next level
                          <Icon name="arrow" size={17} />
                        </button>
                      )}
                    </div>
                  )}
                </section>
              )
            )}
          </>
        )}
        {page === "journal" && (
          <>
            <div className="page-heading">
              <div>
                <div className="eyebrow">YOUR EVIDENCE, OVER TIME</div>
                <h1>The field journal.</h1>
                <p>
                  Follow the population, compare your choices, and explain what
                  changed.
                </p>
              </div>
              <button className="secondary-button" onClick={exportJournal}>
                <Icon name="download" size={17} />
                Export journal
              </button>
            </div>
            <div className="journal-overview">
              <div>
                <span>SEASONS COMPLETED</span>
                <strong>{run.reports.length}</strong>
              </div>
              <div>
                <span>LIVING POPULATION</span>
                <strong>{run.population.length}</strong>
              </div>
              <div>
                <span>NEWBORNS PRODUCED</span>
                <strong>
                  {run.reports.reduce((sum, r) => sum + r.offspring.length, 0)}
                </strong>
              </div>
              <div>
                <span>EXPEDITION SEED</span>
                <strong className="seed-value">{run.config.seed}</strong>
              </div>
            </div>
            <section className="surface chart-panel">
              <div className="section-heading">
                <div>
                  <h2>Population & habitat support</h2>
                  <p>
                    Living mice after each season, including returning parents.
                  </p>
                </div>
              </div>
              <PopulationChart run={run} />
              <p className="small muted">
                {run.config.densityEnabled
                  ? "Crowding slows growth as the population increases. Stable conditions and unrestricted breeding can give an S-shaped trend; weather, aging, chance, and your breeding choices cause fluctuations. The dotted K line is a resource reference, not a population cap."
                  : "Crowding is off in this expedition so you can focus on inheritance. Enable density-dependent survival in Experiment settings to explore population regulation."}
              </p>
            </section>
            <section className="surface chart-panel">
              <div className="section-heading">
                <div>
                  <h2>Allele frequencies in the living population</h2>
                  <p>
                    The proportion of all allele copies that are uppercase,
                    including every living age group.
                  </p>
                </div>
              </div>
              <FrequencyChart run={run} />
              <div className="chart-legend">
                {GENES.slice(0, run.config.loci).map((g, i) => (
                  <span key={g}>
                    <i style={{ background: COLORS[i] }} />
                    {TRAITS[g].shortName} · {g} allele
                  </span>
                ))}
              </div>
              <p className="small muted">
                Change can reflect chosen parents, environmental selection,
                chance survival, crowding, and aging. A single outcome does not
                establish which mechanism dominates.
              </p>
            </section>
            {!run.reports.length && (
              <div className="empty-state journal-empty">
                <Icon name="book" size={34} />
                <h3>Your first discovery is still ahead.</h3>
                <p>
                  Complete a breeding season to add crosses and survival results
                  to this journal.
                </p>
                <button
                  className="primary-button"
                  onClick={() => setPage("game")}
                >
                  Return to the meadow
                  <Icon name="arrow" size={17} />
                </button>
              </div>
            )}
            {[...run.reports].reverse().map((r) => (
              <section className="surface journal-entry" key={r.round}>
                <div className="section-heading">
                  <h2>
                    <span className="season-number">
                      {String(r.round).padStart(2, "0")}
                    </span>
                    Season {r.round}
                  </h2>
                  <span className="soft-badge">
                    <Icon name={r.weather.icon} size={15} />
                    {r.weather.title}
                  </span>
                </div>
                <p>
                  {r.pairs.length} pairs · {r.offspring.length} newborns ·{" "}
                  {r.offspring.filter((o) => o.survived).length} surviving
                  offspring · {r.survivorCount} total living mice
                  {r.environmentalEvent &&
                    ` · Environment: ${r.environmentalEvent.title}`}
                </p>
                {r.offspring.some((o) => o.mouse.mutations?.length) && (
                  <details className="journal-mutations">
                    <summary>Newborn mutations this season</summary>
                    {r.offspring
                      .filter((o) => o.mouse.mutations?.length)
                      .map((o) => (
                        <p key={o.mouse.id}>
                          <strong>{o.mouse.name}</strong>:{" "}
                          {o.mouse.mutations
                            .map(
                              (m) =>
                                `${TRAITS[m.gene].shortName} ${m.from} → ${m.to} (${m.changedCopies} copies changed)`,
                            )
                            .join("; ")}{" "}
                          · {o.survived ? "survived" : "did not survive"}
                        </p>
                      ))}
                  </details>
                )}
                {r.survivalModel === "legacy-capacity" && (
                  <p className="small muted">
                    Saved history: this season used the earlier capacity draw.
                    Future seasons use density-dependent survival when enabled.
                  </p>
                )}
                <div className="journal-crosses">
                  {r.pairs.map((pair) => {
                    const first = r.adults.find(
                      (o) => o.mouse.id === pair.first,
                    )!.mouse;
                    const second = r.adults.find(
                      (o) => o.mouse.id === pair.second,
                    )!.mouse;
                    return (
                      <div key={pair.first}>
                        <strong>
                          {first.name} × {second.name}
                        </strong>
                        <span>
                          <Percent
                            value={targetProbability(
                              first.genome,
                              second.genome,
                              run.config,
                            )}
                          />{" "}
                          target probability per newborn
                        </span>
                      </div>
                    );
                  })}
                </div>
                {r.offspring.length > 0 && (
                  <details className="selection-details">
                    <summary>
                      Compare newborn allele frequencies before and after
                      survival
                    </summary>
                    <table>
                      <thead>
                        <tr>
                          <th>Allele</th>
                          <th>At birth</th>
                          <th>Among surviving newborns</th>
                        </tr>
                      </thead>
                      <tbody>
                        {GENES.slice(0, run.config.loci).map((g) => (
                          <tr key={g}>
                            <td>
                              <GeneDot gene={g} />
                            </td>
                            <td>
                              <Percent
                                value={
                                  frequencies(r.offspring.map((o) => o.mouse))[
                                    g
                                  ]
                                }
                              />
                            </td>
                            <td>
                              {r.offspring.some((o) => o.survived) ? (
                                <Percent
                                  value={
                                    frequencies(
                                      r.offspring
                                        .filter((o) => o.survived)
                                        .map((o) => o.mouse),
                                    )[g]
                                  }
                                />
                              ) : (
                                "No survivors"
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </details>
                )}
                <label className="reflection-label">
                  Your reasoning
                  <textarea
                    aria-label={`Reflection for season ${r.round}`}
                    placeholder="What did this season teach you?"
                    value={reflections[r.round] ?? ""}
                    onChange={(e) =>
                      setReflections({
                        ...reflections,
                        [r.round]: e.target.value.slice(0, 2000),
                      })
                    }
                  />
                </label>
              </section>
            ))}
          </>
        )}
        {page === "guide" && <InfoView biology={<FieldGuide />} />}
        {page === "settings" && (
          <>
            <div className="page-heading">
              <div>
                <div className="eyebrow">ADJUST THE CHALLENGE</div>
                <h1>Your lab, your rules.</h1>
                <p>Change the model settings, then start a fresh expedition.</p>
              </div>
              <button
                className="secondary-button"
                onClick={() => {
                  setDraft(preset(run.config.level, run.config.seed));
                  setNotice(
                    "Suggested level settings loaded. Start an expedition to apply them.",
                  );
                }}
              >
                Restore level defaults
              </button>
            </div>
            <div className="settings-grid">
              <section className="surface settings-panel">
                <h2>Population & inheritance</h2>
                <p>
                  All active genotypes and cross probabilities are always
                  visible.
                </p>
                {draft.level === "basics" && (
                  <p className="settings-tutorial-note">
                    {draft.tutorialEnabled
                      ? "Guided example: two fixed seasons. Changing model settings switches to chance-based free play."
                      : "Chance-based free play. Restore level defaults to load the guided two-season example."}
                  </p>
                )}
                <label className="form-field">
                  Expedition seed
                  <input
                    value={draft.seed}
                    maxLength={80}
                    onChange={(e) =>
                      setDraft({ ...draft, seed: e.target.value })
                    }
                  />
                  <small>
                    The same seed and decisions reproduce the same results.
                  </small>
                </label>
                <Slider
                  label="Active genes"
                  value={draft.loci}
                  min={1}
                  max={5}
                  onChange={(v) =>
                    setDraft({ ...draft, tutorialEnabled: false, loci: v })
                  }
                />
                <div className="target-editor">
                  {GENES.slice(0, draft.loci).map((g) => (
                    <label key={g}>
                      <span className="target-trait-name">
                        <GeneDot gene={g} />
                        {TRAITS[g].name}
                      </span>
                      <select
                        aria-label={`Target for ${TRAITS[g].name}`}
                        value={draft.target[g]}
                        onChange={(e) =>
                          setDraft({
                            ...draft,
                            tutorialEnabled: false,
                            target: {
                              ...draft.target,
                              [g]: e.target.value as TargetRule,
                            },
                          })
                        }
                      >
                        {(
                          [
                            "dominant",
                            "homoDominant",
                            "heterozygous",
                            "recessive",
                            "any",
                          ] as TargetRule[]
                        ).map((rule) => (
                          <option key={rule} value={rule}>
                            {ruleLabel(g, rule)}
                          </option>
                        ))}
                      </select>
                    </label>
                  ))}
                </div>
                <Slider
                  label="Starting population"
                  value={draft.startingPopulation}
                  min={2}
                  max={20}
                  onChange={(v) =>
                    setDraft({
                      ...draft,
                      tutorialEnabled: false,
                      startingPopulation: v,
                    })
                  }
                />
                <Slider
                  label="Offspring per pair"
                  value={draft.offspringPerPair}
                  min={1}
                  max={8}
                  onChange={(v) =>
                    setDraft({
                      ...draft,
                      tutorialEnabled: false,
                      offspringPerPair: v,
                    })
                  }
                />
                <Slider
                  label="Offspring count variation (±)"
                  value={draft.birthVariation}
                  min={0}
                  max={2}
                  onChange={(v) =>
                    setDraft({
                      ...draft,
                      tutorialEnabled: false,
                      birthVariation: v,
                    })
                  }
                />
                <Slider
                  label="Breeding slots per season"
                  value={draft.breederLimit}
                  min={2}
                  max={20}
                  step={2}
                  onChange={(v) =>
                    setDraft({
                      ...draft,
                      tutorialEnabled: false,
                      breederLimit: v,
                    })
                  }
                />
                <Slider
                  label="Season limit"
                  value={draft.maxRounds}
                  min={2}
                  max={12}
                  onChange={(v) =>
                    setDraft({ ...draft, tutorialEnabled: false, maxRounds: v })
                  }
                />
              </section>
              <div>
                <section className="surface settings-panel">
                  <h2>Environment & survival</h2>
                  <label className="form-field">
                    Condition variety
                    <select
                      value={draft.conditionPool}
                      onChange={(event) =>
                        setDraft({
                          ...draft,
                          conditionPool: event.target
                            .value as Config["conditionPool"],
                        })
                      }
                    >
                      <option value="expanded">Expanded meadow</option>
                      <option value="classic">Classic meadow</option>
                    </select>
                    <small>
                      New expeditions use the expanded pool. Existing saves
                      retain their original condition draws.
                    </small>
                  </label>
                  <label className="toggle-row">
                    <span>
                      <strong>Environmental events</strong>
                      <small>
                        Weather, food availability, and trait advantages
                      </small>
                    </span>
                    <input
                      type="checkbox"
                      checked={draft.environmentEnabled}
                      onChange={(e) =>
                        setDraft({
                          ...draft,
                          tutorialEnabled: false,
                          environmentEnabled: e.target.checked,
                        })
                      }
                    />
                  </label>
                  <Slider
                    label="Baseline survival"
                    value={draft.baseSurvival}
                    min={0.1}
                    max={1}
                    step={0.01}
                    display={`${Math.round(draft.baseSurvival * 100)}%`}
                    onChange={(v) =>
                      setDraft({
                        ...draft,
                        tutorialEnabled: false,
                        baseSurvival: v,
                      })
                    }
                  />
                  <label className="toggle-row">
                    <span>
                      <strong>Separate habitat event</strong>
                      <small>
                        With environmental events on, draw one weather and one
                        habitat event independently (level 5 preset)
                      </small>
                    </span>
                    <input
                      type="checkbox"
                      checked={draft.dualEventsEnabled}
                      onChange={(e) =>
                        setDraft({
                          ...draft,
                          tutorialEnabled: false,
                          dualEventsEnabled: e.target.checked,
                        })
                      }
                    />
                  </label>
                  <Slider
                    label="Trait advantage multiplier"
                    value={draft.selectionStrength}
                    min={0}
                    max={2}
                    step={0.1}
                    display={`${draft.selectionStrength.toFixed(1)}×`}
                    onChange={(v) =>
                      setDraft({
                        ...draft,
                        tutorialEnabled: false,
                        selectionStrength: v,
                      })
                    }
                  />
                  <Slider
                    label="Habitat support (K)"
                    value={draft.capacity}
                    min={8}
                    max={80}
                    onChange={(v) =>
                      setDraft({
                        ...draft,
                        tutorialEnabled: false,
                        capacity: v,
                      })
                    }
                  />
                  <label className="toggle-row">
                    <span>
                      <strong>Density-dependent survival</strong>
                      <small>More mice means more resource competition</small>
                    </span>
                    <input
                      type="checkbox"
                      checked={draft.densityEnabled}
                      onChange={(e) =>
                        setDraft({
                          ...draft,
                          tutorialEnabled: false,
                          densityEnabled: e.target.checked,
                        })
                      }
                    />
                  </label>
                  <p className="small muted">
                    K sets the resource reference, with no hard population cap.
                    Higher K reduces crowding; lower K raises mortality.
                    Crowding is off in First crosses and on from level 2 onward.
                  </p>
                  {draft.densityEnabled && (
                    <div className="density-preview">
                      <strong>Crowding survival factor</strong>
                      {[0.25, 0.5, 1, 2].map((multiple) => (
                        <span key={multiple}>
                          {multiple} × K{" "}
                          <b>
                            <Percent
                              value={crowdingProbability(
                                draft,
                                multiple * draft.capacity,
                              )}
                            />
                          </b>
                        </span>
                      ))}
                    </div>
                  )}
                </section>
                <section className="surface settings-panel aging-panel">
                  <h2>Newborn mutation</h2>
                  <p>
                    Each active allele copy can switch between its two forms
                    after inheritance. Changes are recorded on newborns before
                    survival; returning adults do not mutate.
                  </p>
                  <Slider
                    label="Mutation chance per allele copy"
                    value={draft.mutationRate * 100}
                    min={0}
                    max={5}
                    step={0.1}
                    display={`${(draft.mutationRate * 100).toFixed(1)}%`}
                    onChange={(v) =>
                      setDraft({
                        ...draft,
                        tutorialEnabled: false,
                        mutationRate: v / 100,
                      })
                    }
                  />
                  <p className="small muted">
                    Zero switches mutation off. Levels 4 and 5 default to 1% per
                    active allele copy, a teaching rate chosen to make rare
                    events observable in a short game. It is not a real mouse
                    mutation rate. Probabilities include these changes.
                  </p>
                  <div className="mutation-rate-note">
                    Chance of at least one mutation in a newborn:{" "}
                    <strong>
                      <Percent
                        value={1 - (1 - draft.mutationRate) ** (2 * draft.loci)}
                      />
                    </strong>{" "}
                    across {draft.loci} active genes. A mutation may leave the
                    genotype or expressed trait unchanged.
                  </div>
                </section>
                <section className="surface settings-panel aging-panel">
                  <h2>Returning parents & aging</h2>
                  <p>
                    Survival and breeding availability decay separately as{" "}
                    <strong>
                      e<sup>−at</sup>
                    </strong>
                    . Here, t = age − 1, starting at 0 in the first breeding
                    season. Aging does not change offspring counts.
                  </p>
                  <Slider
                    label="Survival decay rate (a)"
                    value={draft.ageSurvivalDecay}
                    min={0}
                    max={1}
                    step={0.01}
                    display={draft.ageSurvivalDecay.toFixed(2)}
                    onChange={(v) =>
                      setDraft({
                        ...draft,
                        tutorialEnabled: false,
                        ageSurvivalDecay: v,
                      })
                    }
                  />
                  <Slider
                    label="Breeding availability decay rate (a)"
                    value={draft.ageAvailabilityDecay}
                    min={0}
                    max={1}
                    step={0.01}
                    display={draft.ageAvailabilityDecay.toFixed(2)}
                    onChange={(v) =>
                      setDraft({
                        ...draft,
                        tutorialEnabled: false,
                        ageAvailabilityDecay: v,
                      })
                    }
                  />
                  <div className="age-preview">
                    <span>AGE</span>
                    <span>AGE SURVIVAL</span>
                    <span>AVAILABILITY*</span>
                    {[1, 2, 3, 4].map((age) => (
                      <div key={age}>
                        <strong>{age}</strong>
                        <span>
                          <Percent
                            value={ageFactor(draft.ageSurvivalDecay, age)}
                          />
                        </span>
                        <span>
                          <Percent
                            value={ageFactor(draft.ageAvailabilityDecay, age)}
                          />
                        </span>
                      </div>
                    ))}
                  </div>
                  <small className="muted">
                    *Availability is drawn each season for living mice. Resting
                    mice can return later. A rate of 0 switches that decay off.
                  </small>
                </section>
              </div>
            </div>
            <div className="settings-action">
              <div>
                <strong>Ready to try these conditions?</strong>
                <span>
                  Starts a new expedition and replaces the current saved run.
                </span>
                {configErrors(draft).map((error) => (
                  <p className="form-error" key={error}>
                    {error}
                  </p>
                ))}
              </div>
              <button
                className="primary-button"
                disabled={configErrors(draft).length > 0}
                onClick={() => start(draft)}
              >
                Start with these settings
                <Icon name="arrow" size={18} />
              </button>
            </div>
          </>
        )}
        <footer className="feedback-panel">
          <label htmlFor="playtest-feedback">
            <strong>Help shape the meadow</strong>
            <span>What felt clear, confusing, or worth adding?</span>
          </label>
          <textarea
            id="playtest-feedback"
            rows={3}
            maxLength={2000}
            value={feedback}
            placeholder="Share a thought about your playthrough…"
            onChange={(event) => {
              setFeedback(event.target.value);
              setFeedbackStatus("");
            }}
          />
          <div className="feedback-actions">
            <p>
              Saved on this device and included in journal exports. Nothing is
              sent automatically.
            </p>
            <span>{feedback.length}/2000</span>
            <button
              className="secondary-button"
              type="button"
              disabled={feedback === savedFeedback}
              onClick={() => {
                try {
                  localStorage.setItem(FEEDBACK_KEY, feedback);
                  setSavedFeedback(feedback);
                  setFeedbackStatus("Feedback saved on this device.");
                } catch {
                  setFeedbackStatus(
                    "Could not save feedback. Please copy your text before leaving.",
                  );
                }
              }}
            >
              Save feedback
            </button>
          </div>
          <p className="feedback-status" role="status">
            {feedbackStatus ||
              (feedback !== savedFeedback
                ? "Unsaved changes"
                : savedFeedback
                  ? "Your saved feedback is ready for journal export."
                  : "")}
          </p>
        </footer>
      </main>
      {notice && (
        <div className="toast" role="status">
          <Icon name="info" size={18} />
          {notice}
        </div>
      )}
      {newLevel && (
        <Modal title="Start a new expedition?" close={() => setNewLevel(null)}>
          <p>
            {newLevel === "same"
              ? "Replay the current settings and seed. The same decisions will reproduce the same outcomes."
              : `Explore ${LEVELS.find((l) => l.id === newLevel)?.title} with its suggested settings.`}
          </p>
          <p className="muted">
            This replaces your saved expedition. You can export your current
            journal first.
          </p>
          <div className="modal-actions">
            <button className="secondary-button" onClick={exportJournal}>
              <Icon name="download" size={16} />
              Export journal
            </button>
            <button
              className="primary-button"
              onClick={() =>
                start(
                  newLevel === "same"
                    ? run.config
                    : preset(newLevel, run.config.seed),
                )
              }
            >
              Start expedition
              <Icon name="arrow" size={17} />
            </button>
          </div>
        </Modal>
      )}
      {cross && (
        <CrossModal
          first={lookup(cross.first)}
          second={lookup(cross.second)}
          config={run.config}
          close={() => setCross(null)}
        />
      )}
      {carrierView && (
        <Modal
          title={`${TRAITS[carrierView.gene].name} · living carriers`}
          close={() => setCarrierView(null)}
        >
          <p>
            Living mice that match this allele filter, including resting adults.
          </p>
          <div className="carrier-list">
            {run.population
              .filter((m) =>
                matchesGeneFilter(m, carrierView.gene, carrierView.rule),
              )
              .map((m) => (
                <div key={m.id}>
                  <strong>{m.name}</strong>
                  <span>
                    Age {m.age} · {m.available ? "Available" : "Resting"}
                  </span>
                  <GeneChips
                    genome={m.genome}
                    loci={run.config.loci}
                    mutations={m.mutations}
                  />
                </div>
              ))}
          </div>
          {!run.population.some((m) =>
            matchesGeneFilter(m, carrierView.gene, carrierView.rule),
          ) && <p className="empty-state">No living carriers remain.</p>}
        </Modal>
      )}
    </div>
  );
}

function Slider({
  label,
  value,
  min,
  max,
  step = 1,
  display,
  onChange,
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  step?: number;
  display?: string;
  onChange: (value: number) => void;
}) {
  return (
    <label className="slider-field">
      <span>
        {label}
        <strong>{display ?? value}</strong>
      </span>
      <input
        aria-label={label}
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
      />
      <small>
        <span>{min}</span>
        <span>{max}</span>
      </small>
    </label>
  );
}

function openTextbook(url: string) {
  if (window.desktop) void window.desktop.openTextbook(url);
  else window.open(url, "_blank", "noopener");
}

function LearningPanel({
  level,
  config,
}: {
  level: (typeof LEVELS)[number];
  config: Config;
}) {
  return (
    <section className="surface concept-panel" aria-labelledby="level-concept">
      <div className="concept-heading">
        <span className="tiny-icon">
          <Icon name="book" />
        </span>
        <div>
          <div className="eyebrow">NEW CONCEPTS · LEVEL {level.number}</div>
          <h2 id="level-concept">{level.conceptTitle}</h2>
        </div>
      </div>
      <div className="concept-grid">
        {level.concepts.map((concept) => (
          <div key={concept.title}>
            <h3>{concept.title}</h3>
            <p>{concept.text}</p>
          </div>
        ))}
      </div>
      {level.id === "wild" && <SelectionLesson config={config} />}
      {level.id === "combinations" && (
        <GrowthLesson config={config} openSource={openTextbook} />
      )}
      <div className="concept-prompt">
        <strong>Use the idea</strong>
        <p>{level.thinkingPrompt}</p>
      </div>
      <button
        className="concept-source"
        onClick={() => openTextbook(level.sourceUrl)}
      >
        {level.source}
        <Icon name="arrow" size={14} />
      </button>
    </section>
  );
}

function PopulationChart({ run }: { run: Run }) {
  const left = 48,
    right = 820,
    top = 20,
    bottom = 190;
  const maximum = Math.max(
    10,
    ...run.history.map((p) => p.size),
    run.config.densityEnabled ? run.config.capacity : 0,
  );
  const ceiling = Math.ceil(maximum / 10) * 10;
  const x = (round: number) =>
    left + (round / Math.max(1, run.history.at(-1)!.round)) * (right - left);
  const y = (size: number) => bottom - (size / ceiling) * (bottom - top);
  return (
    <>
      <svg
        className="frequency-chart population-chart"
        viewBox="0 0 860 230"
        role="img"
        aria-label="Living population size across seasons, with habitat support K when crowding is enabled"
      >
        {[0, 0.5, 1].map((fraction) => (
          <g key={fraction}>
            <line
              x1={left}
              x2={right}
              y1={y(ceiling * fraction)}
              y2={y(ceiling * fraction)}
              stroke="#e4e8df"
            />
            <text x={left - 10} y={y(ceiling * fraction) + 4} textAnchor="end">
              {ceiling * fraction}
            </text>
          </g>
        ))}
        {run.config.densityEnabled && (
          <g>
            <line
              x1={left}
              x2={right}
              y1={y(run.config.capacity)}
              y2={y(run.config.capacity)}
              stroke="#b68745"
              strokeDasharray="6 5"
            />
            <text x={right} y={y(run.config.capacity) - 6} textAnchor="end">
              K = {run.config.capacity}
            </text>
          </g>
        )}
        <polyline
          points={run.history
            .map((p) => `${x(p.round)},${y(p.size)}`)
            .join(" ")}
          fill="none"
          stroke="#487c5a"
          strokeWidth="3"
        />
        {run.history.map((p) => (
          <g key={p.round}>
            <circle cx={x(p.round)} cy={y(p.size)} r="4" fill="#487c5a">
              <title>
                Season {p.round}: {p.size} living mice
              </title>
            </circle>
            <text x={x(p.round)} y={bottom + 24} textAnchor="middle">
              {p.round === 0 ? "Start" : `S${p.round}`}
            </text>
          </g>
        ))}
      </svg>
      <details className="chart-data">
        <summary>Read population counts</summary>
        <div>
          {run.history.map((p) => (
            <span key={p.round}>
              {p.round === 0 ? "Start" : `Season ${p.round}`}:{" "}
              <strong>{p.size}</strong>
            </span>
          ))}
        </div>
      </details>
    </>
  );
}

function FrequencyChart({ run }: { run: Run }) {
  const width = 860,
    height = 250,
    left = 45,
    top = 20,
    bottom = 210,
    right = 835;
  const x = (round: number) =>
    left + (round / Math.max(1, run.history.at(-1)!.round)) * (right - left);
  const y = (value: number) => bottom - value * (bottom - top);
  const populated = run.history.filter(
    (p) => p.size > 0 && p.frequencies !== null,
  );
  return (
    <>
      <svg
        className="frequency-chart"
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label="Uppercase allele frequency over completed seasons"
      >
        {[0, 0.25, 0.5, 0.75, 1].map((v) => (
          <g key={v}>
            <line
              x1={left}
              x2={right}
              y1={y(v)}
              y2={y(v)}
              stroke="#e4e8df"
              strokeDasharray={v === 0 ? undefined : "4 4"}
            />
            <text x={left - 10} y={y(v) + 4} textAnchor="end">
              {v * 100}%
            </text>
          </g>
        ))}
        {run.history.map((point) => (
          <text
            key={point.round}
            x={x(point.round)}
            y={bottom + 25}
            textAnchor="middle"
          >
            {point.round === 0 ? "Start" : `S${point.round}`}
          </text>
        ))}
        {GENES.slice(0, run.config.loci).map((g, i) => (
          <g key={g}>
            <polyline
              points={populated
                .map((p) => `${x(p.round)},${y(p.frequencies![g])}`)
                .join(" ")}
              stroke={COLORS[i]}
              strokeWidth="2.5"
              fill="none"
            />
            {populated.map((p) => (
              <circle
                key={p.round}
                cx={x(p.round)}
                cy={y(p.frequencies![g])}
                r="4"
                fill={COLORS[i]}
                stroke="white"
                strokeWidth="1.5"
              >
                <title>
                  {TRAITS[g].name}, {g} allele, season {p.round}:{" "}
                  {(p.frequencies![g] * 100).toFixed(1)}%
                </title>
              </circle>
            ))}
          </g>
        ))}
      </svg>
      {run.population.length === 0 && (
        <p className="small muted">
          No frequency is plotted for the extinct population: there are no
          allele copies to count.
        </p>
      )}
    </>
  );
}
function CrossModal({
  first,
  second,
  config,
  close,
}: {
  first: Mouse;
  second: Mouse;
  config: Config;
  close: () => void;
}) {
  return (
    <Modal
      title={`${first.name} × ${second.name}`}
      close={close}
      wide={config.loci > 1}
    >
      <div className="cross-parents">
        <div>
          <MouseArt genome={first.genome} loci={config.loci} />
          <strong>{first.name}</strong>
          <GeneChips
            genome={first.genome}
            loci={config.loci}
            mutations={first.mutations}
          />
        </div>
        <span>×</span>
        <div>
          <MouseArt genome={second.genome} loci={config.loci} />
          <strong>{second.name}</strong>
          <GeneChips
            genome={second.genome}
            loci={config.loci}
            mutations={second.mutations}
          />
        </div>
        <div className="cross-total">
          <span>TARGET AT BIRTH</span>
          <strong>
            <Percent
              value={targetProbability(first.genome, second.genome, config)}
            />
          </strong>
          <small>per newborn, before survival</small>
        </div>
      </div>
      <p>
        Each parent contributes one allele at each gene. These loci assort
        independently in this model, so multiply the probabilities of meeting
        each target requirement.
      </p>
      <div className="punnett-grid">
        {config.mutationRate > 0 && (
          <div className="mutation-cross-note">
            <strong>Mutation is included in the target chance above.</strong>
            <p>
              The Punnett squares show inheritance before mutation. The
              distributions below each square include{" "}
              <Percent value={config.mutationRate} /> mutation per allele copy,
              before survival.
            </p>
            <p>
              Inheritance alone:{" "}
              <Percent
                value={targetProbability(first.genome, second.genome, {
                  ...config,
                  mutationRate: 0,
                })}
              />{" "}
              target chance per offspring.
            </p>
          </div>
        )}
        {GENES.slice(0, config.loci).map((g) => (
          <section className="punnett-panel" key={g}>
            <h3>
              <GeneDot gene={g} />
              {TRAITS[g].name}
            </h3>
            <div className="punnett-square">
              <span />
              <strong>{second.genome[g][0]}</strong>
              <strong>{second.genome[g][1]}</strong>
              {[...first.genome[g]].map((allele, row) => (
                <div className="punnett-row" key={row}>
                  <strong>{allele}</strong>
                  {[...second.genome[g]].map((other, col) => (
                    <span key={col}>{[allele, other].sort().join("")}</span>
                  ))}
                </div>
              ))}
            </div>
            <div className="cross-distribution">
              {config.mutationRate > 0 && (
                <p className="distribution-caption">
                  After inheritance + mutation
                </p>
              )}
              {Object.entries(
                crossDistribution(
                  first.genome[g],
                  second.genome[g],
                  config.mutationRate,
                ),
              ).map(([genotype, probability]) => (
                <span key={genotype}>
                  <strong>{genotype}</strong>
                  <Percent value={probability} />
                </span>
              ))}
            </div>
            <p>
              Target: <strong>{ruleLabel(g, config.target[g])}</strong>
            </p>
          </section>
        ))}
      </div>
      <div className="learning-note">
        <Icon name="info" />
        <p>
          A 25% chance does not mean exactly one in every four offspring. Small
          litters can differ from expected proportions.
          {config.tutorialEnabled &&
            " This guided example deliberately shows each Punnett-square cell once in season 2; later levels sample births independently."}
        </p>
      </div>
    </Modal>
  );
}
function FieldGuide() {
  return (
    <>
      <div className="guide-grid">
        <section className="surface guide-card">
          <span className="tiny-icon">
            <Icon name="mouse" />
          </span>
          <h2>Genes, alleles & traits</h2>
          <p>
            Each gene has a trait name, such as fur color. Its two allele forms
            are represented by uppercase and lowercase symbols (A and a). Each
            mouse carries two copies at each gene.
          </p>
          <div className="example-genotype">
            <strong>Aa</strong>
            <span>One A allele + one a allele</span>
          </div>
          <p>
            <strong>Genotype</strong> is the allele combination.{" "}
            <strong>Phenotype</strong> is the expressed trait. Under complete
            dominance, AA and Aa express the same dominant phenotype.
          </p>
        </section>
        <section className="surface guide-card">
          <span className="tiny-icon">
            <Icon name="chart" />
          </span>
          <h2>Population growth & crowding</h2>
          <p>
            With abundant resources, births can increase a population quickly.
            As more mice compete for food and space, survival falls and growth
            slows. Stable populations can approach a support level, producing an
            S-shaped growth curve.
          </p>
          <p>
            Our discrete logistic model uses <strong>1 / (1 + rN/K)</strong> as
            a separate survival factor. N is the living population at the
            season's start, K is habitat support, and r is half the configured
            litter size. This pressure affects parents and newborns equally,
            regardless of their traits.
          </p>
          <p>
            The ideal S-shaped trend assumes all adults breed, fixed litters,
            and no other mortality. Real game runs include limited breeding,
            weather, aging, and chance, so they can settle below K or fluctuate
            above it.
          </p>
        </section>
        <section className="surface guide-card">
          <span className="tiny-icon">
            <Icon name="flask" />
          </span>
          <h2>Inheritance is probabilistic</h2>
          <p>
            At each gene, an offspring receives one allele from each parent. For
            Aa × Aa:
          </p>
          <div className="ratio-example">
            <span>
              <strong>AA</strong>25%
            </span>
            <span>
              <strong>Aa</strong>50%
            </span>
            <span>
              <strong>aa</strong>25%
            </span>
          </div>
          <p>
            These are probabilities per offspring. An individual litter need not
            match the ratio. Alleles are inherited as discrete copies, not
            blended.
          </p>
        </section>
        <section className="surface guide-card">
          <span className="tiny-icon">
            <Icon name="leaf" />
          </span>
          <h2>Selection & chance</h2>
          <p>
            Your parent choices are <strong>artificial selection</strong>.
            Heritable traits that affect environmental survival and reproduction
            can lead to <strong>natural selection</strong>.
          </p>
          <p>
            Chance can also change allele frequencies, especially in small
            populations. This is <strong>genetic drift</strong>. A dominant
            allele is not automatically advantageous.
          </p>
        </section>
        <section className="surface guide-card">
          <span className="tiny-icon">
            <Icon name="flask" />
          </span>
          <h2>Mutation & lost alleles</h2>
          <p>
            Mutation can introduce genetic variation. In this game, a newborn
            allele copy may switch A↔a (or the equivalent at another gene) after
            inheritance. Mutation is random with respect to the target; it can
            also remove a useful allele. Adults do not mutate.
          </p>
          <p>
            A missing allele cannot reappear through breeding alone. With
            mutation enabled it can reappear by chance, so the expedition
            continues until another ending condition. Rare-allele reminders
            count all living carriers, including resting adults.
          </p>
          <p>
            The default 1% per-copy rate in levels 4 and 5 is illustrative. Real
            mutations can create many alleles and have rates and effects beyond
            this two-allele model.
          </p>
        </section>
        <section className="surface guide-card">
          <span className="tiny-icon">
            <Icon name="chart" />
          </span>
          <h2>Plan beyond one season</h2>
          <p>
            A mouse that misses the target may still carry alleles you need
            later. Compare target probability with current survival prospects
            and future pairing options.
          </p>
          <p>
            Older parents can survive and return. Their age-related survival and
            breeding availability use separate exponential decay rates. Resting
            mice remain in the living population.
          </p>
        </section>
      </div>
      <section className="surface guide-traits">
        <h2>The meadow mouse model</h2>
        <p>
          These cute creatures and gene-to-trait relationships are fictional
          teaching examples, not claims about real mouse genetics. Active loci
          assort independently; complete dominance is assumed. Migration, sex
          restrictions, linkage, and inbreeding penalties are outside this
          prototype. Mutation is optional and uses a simplified newborn-only
          two-allele switch.
        </p>
        <table>
          <thead>
            <tr>
              <th>Gene</th>
              <th>Dominant phenotype</th>
              <th>Recessive phenotype</th>
            </tr>
          </thead>
          <tbody>
            {GENES.map((g) => (
              <tr key={g}>
                <td>
                  <GeneDot gene={g} /> {TRAITS[g].name}
                </td>
                <td>
                  {TRAITS[g].dominant} ({g}
                  {g} or {g}
                  {g.toLowerCase()})
                </td>
                <td>
                  {TRAITS[g].recessive} ({g.toLowerCase()}
                  {g.toLowerCase()})
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <section className="surface source-panel">
        <h2>Explore the textbook</h2>
        <p>
          Original game explanations are aligned with these OpenStax Biology 2e
          topics.
        </p>
        {[
          [
            "12.2 · Characteristics and Traits",
            "12-2-characteristics-and-traits",
          ],
          ["12.3 · Laws of Inheritance", "12-3-laws-of-inheritance"],
          ["19.1 · Population Evolution", "19-1-population-evolution"],
          [
            "19.2 · Population Genetics and Mutation",
            "19-2-population-genetics",
          ],
          ["19.3 · Adaptive Evolution", "19-3-adaptive-evolution"],
          [
            "45.3 · Environmental Limits to Population Growth",
            "45-3-environmental-limits-to-population-growth",
          ],
        ].map(([title, path]) => (
          <button
            key={path}
            className="source-link"
            onClick={() =>
              openTextbook(
                `https://openstax.org/books/biology-2e/pages/${path}`,
              )
            }
          >
            {title}
            <Icon name="arrow" size={17} />
          </button>
        ))}
      </section>
    </>
  );
}
