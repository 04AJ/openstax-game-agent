import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../api";
import type { ConceptPreview, EngineSuggestions as Suggestions, EngineBrief, GameProposal, GenerationRequest, LibraryEntry, PipelineStatus } from "../types";
import { ProblemBanner, finishJob, kindLabel, slugify, useAction } from "./common";
import EngineSuggestions from "./EngineSuggestions";
import GameResearch, { useResearch } from "./GameResearch";

type EngineChoice = "existing" | "new";

/**
 * /instructor/generate: preview a section's concepts, choose what to build, and start a pipeline run.
 * /instructor/generate?from=<run id> starts from a copy of that run's request.
 */
export default function GeneratePage() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [status, setStatus] = useState<PipelineStatus | null>(null);
  const [engines, setEngines] = useState<LibraryEntry[]>([]);
  const [presets, setPresets] = useState<LibraryEntry[]>([]);

  const [section, setSection] = useState("12.2");
  const [preview, setPreview] = useState<ConceptPreview | null>(null);
  const [selected, setSelected] = useState<string[]>([]);
  const [engineChoice, setEngineChoice] = useState<EngineChoice>("existing");
  const [engineId, setEngineId] = useState("founders");
  const [newName, setNewName] = useState("");
  const [newDescription, setNewDescription] = useState("");
  // A researched design's brief, kept with a new engine's request so generation builds to it (and checks its fact kinds).
  const [brief, setBrief] = useState<{ name: string; brief: EngineBrief; section: string } | null>(null);
  const [settingsId, setSettingsId] = useState("default");
  const [title, setTitle] = useState("");
  const [gameId, setGameId] = useState("");
  const [gameIdEdited, setGameIdEdited] = useState(false);
  const [species, setSpecies] = useState("");
  const [speciesDescription, setSpeciesDescription] = useState("");
  const [notes, setNotes] = useState("");
  const [fromRun, setFromRun] = useState<string | null>(null);

  const [previewing, previewProblem, runPreview, clearPreviewProblem] = useAction();
  const [submitting, submitProblem, runSubmit, clearSubmitProblem] = useAction();
  const [, loadProblem, runLoad] = useAction();
  const [approvingDesign, designProblem, runDesign, clearDesignProblem] = useAction();
  const suggestion = useResearch();
  const [suggestedFor, setSuggestedFor] = useState<string | null>(null);
  // Each preview gets a token; polling stops when a newer preview, a section change, or leaving the page replaces it.
  const previewToken = useRef(0);
  useEffect(
    () => () => {
      previewToken.current++;
    },
    [],
  );

  useEffect(() => {
    runLoad(async () => {
      const [s, e, p] = await Promise.all([api.instructor.status(), api.library.list("engines"), api.library.list("settings")]);
      setStatus(s);
      setEngines(e);
      setPresets(p);
    });
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // Start from a copy of an earlier run's request.
  useEffect(() => {
    const from = params.get("from");
    if (!from) return;
    runLoad(async () => {
      const { request } = await api.instructor.duplicate(from);
      setFromRun(from);
      setSection(request.section);
      setSelected(request.concepts ?? []);
      if ("existing" in request.engine) {
        setEngineChoice("existing");
        setEngineId(request.engine.existing);
      } else {
        setEngineChoice("new");
        setNewName(request.engine.new.name);
        setNewDescription(request.engine.new.description);
        setBrief(request.engine.new.brief ? { name: request.engine.new.name, brief: request.engine.new.brief, section: request.section } : null);
      }
      setSettingsId(request.settings?.id ?? "default");
      setTitle(request.title);
      setGameId(request.game_id);
      setGameIdEdited(true);
      setSpecies(request.theme?.species_name ?? "");
      setSpeciesDescription(request.theme?.species_description ?? "");
      setNotes(request.notes ?? "");
    });
  }, [params]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!gameIdEdited) setGameId(slugify(title));
  }, [title, gameIdEdited]);

  const playable = useMemo(() => preview?.concepts.filter(isPlayable) ?? [], [preview]);

  function loadPreview() {
    const token = ++previewToken.current;
    runPreview(async () => {
      // Mapping a new section takes minutes, so the server maps it in the background and the page polls.
      const job = await finishJob(await api.instructor.preview(section.trim()), api.instructor.previewJob, () => token === previewToken.current);
      if (!job?.preview) return;
      const result = job.preview;
      setPreview(result);
      const ids = result.concepts.filter(isPlayable).map((c) => c.id);
      setSelected((prev) => (prev.length ? prev.filter((id) => ids.includes(id)) : ids));
    });
  }

  function pickSection(number: string) {
    if (number === section.trim()) return;
    previewToken.current++;
    setSection(number);
    setPreview(null);
    setSelected([]);
  }

  /** The instructor approved a researched design: start a new-engine run with it, using this form's settings. */
  async function approveDesign(proposal: GameProposal, target: Suggestions["scope"]["sections"][number]) {
    const gameTitle = title.trim() || `${proposal.name}: ${target.title}`;
    const sameSection = preview?.section.number === target.number && selected.length > 0;
    const design = [
      `Design approved by the instructor from web research. Genre: ${proposal.genre}.`,
      `Why it fits: ${proposal.why}`,
      proposal.inspirations.length ? `Inspired by: ${proposal.inspirations.join(", ")}.` : "",
    ]
      .filter(Boolean)
      .join(" ");
    const body: GenerationRequest = {
      schema_version: "0.1",
      section: target.number,
      ...(sameSection && { concepts: selected }),
      engine: { new: { name: proposal.name, description: proposal.description, brief: briefOf(proposal) } },
      settings: { id: settingsId },
      game_id: gameIdEdited && gameId ? gameId : slugify(gameTitle),
      title: gameTitle,
      ...(species.trim() && { theme: { species_name: species.trim(), species_description: speciesDescription.trim() } }),
      notes: [design, notes.trim()].filter(Boolean).join("\n\n"),
    };
    const started = await api.instructor.startRun(body);
    navigate(`/instructor/runs/${started.id}`);
  }

  /** Fill "A new kind of game" from a researched design, keeping its brief with the request. */
  function editDesign(proposal: GameProposal, target: Suggestions["scope"]["sections"][number]) {
    pickSection(target.number);
    setEngineChoice("new");
    setNewName(proposal.name);
    setNewDescription(proposal.description);
    setBrief({ name: proposal.name, brief: briefOf(proposal), section: target.number });
    setNotes((prev) => prev || `Genre: ${proposal.genre}. Why it fits: ${proposal.why}`);
  }

  // Suggestions are for one section: a different section clears them.
  useEffect(() => {
    if (suggestedFor !== null && suggestedFor !== section.trim()) {
      suggestion.clear();
      setSuggestedFor(null);
    }
  }, [section]); // eslint-disable-line react-hooks/exhaustive-deps

  function suggestGame() {
    setSuggestedFor(section.trim());
    clearDesignProblem();
    suggestion.start(section.trim());
  }

  function toggle(id: string) {
    setSelected((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  }

  const engineReady = engineChoice === "existing" ? Boolean(engineId) : newName.trim() && newDescription.trim().length >= 20;
  const missing = [
    !preview && "preview the section's concepts",
    preview && selected.length === 0 && "select at least one concept a game can use",
    !engineReady && (engineChoice === "new" ? "name the new engine and describe its gameplay (20+ characters)" : "choose an engine"),
    !title.trim() && "give the game a title",
    !/^[a-z0-9]+(-[a-z0-9]+)*$/.test(gameId) && "give the game an id (lowercase words joined by hyphens)",
  ].filter(Boolean) as string[];

  function submit() {
    const body: GenerationRequest = {
      schema_version: "0.1",
      section: section.trim(),
      concepts: selected,
      engine:
        engineChoice === "existing"
          ? { existing: engineId }
          : { new: { name: newName.trim(), description: newDescription.trim(), ...(brief && { brief: brief.brief }) } },
      settings: { id: settingsId },
      game_id: gameId,
      title: title.trim(),
      ...(species.trim() && { theme: { species_name: species.trim(), species_description: speciesDescription.trim() } }),
      ...(notes.trim() && { notes: notes.trim() }),
    };
    runSubmit(async () => {
      const run = await api.instructor.startRun(body);
      navigate(`/instructor/runs/${run.id}`);
    });
  }

  const mapped = status?.mapped ?? [];
  const canPreview = status?.pipeline !== false || mapped.includes(section.trim());

  return (
    <div className="instructor-form">
      <ProblemBanner problem={loadProblem} />
      {status && !status.pipeline && (
        <p className="banner warn-banner">
          Generating needs Claude, and this server can't call it: {status.reason} You can still pair existing packs and settings on the{" "}
          <Link to="/instructor/pair">Pair</Link> page
          {mapped.length > 0 ? <>, and preview the concepts of the sections already mapped: {mapped.map((s) => `§${s}`).join(", ")}</> : null}.
        </p>
      )}
      {fromRun && (
        <p className="muted">
          Starting from a copy of run <Link to={`/instructor/runs/${fromRun}`}>{fromRun}</Link>. Change anything, then start the run.
        </p>
      )}

      <section className="panel">
        <h2>1. Textbook section</h2>
        <div className="row">
          <label className="field narrow">
            <span>Section</span>
            <input value={section} onChange={(e) => setSection(e.target.value)} placeholder="12.2" />
          </label>
          <button onClick={loadPreview} disabled={previewing || !/^\d+\.\d+$/.test(section.trim()) || !canPreview}
            title={canPreview ? undefined : "Mapping a new section needs Claude on the server"}
          >
            {previewing ? "Mapping the section…" : preview ? "Preview again" : "Preview concepts"}
          </button>
        </div>
        {previewing && (
          <p className="muted">The first preview of a section takes a few minutes while Claude maps it. The map is saved, so after that it is instant.</p>
        )}
        <ProblemBanner problem={previewProblem} onDismiss={clearPreviewProblem} />
        {preview && (
          <>
            <p>
              <strong>
                §{preview.section.number} {preview.section.title}
              </strong>{" "}
              · {preview.counts.teachable} of {preview.counts.concepts} concepts can be played · {preview.counts.facts} textbook facts
            </p>
            <ul className="concept-list">
              {preview.concepts.map((c) => (
                <li key={c.id} className={isPlayable(c) ? "" : "cited"}>
                  <label>
                    <input type="checkbox" disabled={!isPlayable(c)} checked={selected.includes(c.id)} onChange={() => toggle(c.id)} />
                    <span>
                      <strong>{c.name}</strong> <code>{c.id}</code> <ConceptBadges concept={c} />
                      {c.summary && <span className="muted block">{c.summary}</span>}
                    </span>
                  </label>
                </li>
              ))}
            </ul>
            <p className="muted small-text">
              A game can use any concept with textbook facts or a calculator: every answer is a fact the textbook states, quoted word for word, or
              is computed. {selected.length} selected.
              {playable.length > 0 && (
                <>
                  {" "}
                  <button className="link" onClick={() => setSelected(playable.map((c) => c.id))}>
                    Select all playable
                  </button>
                </>
              )}
            </p>
            {preview.warnings.length > 0 && (
              <details>
                <summary>{preview.warnings.length} warning(s) from the concept map</summary>
                <ul>
                  {preview.warnings.map((w, i) => (
                    <li key={i} className="small-text">
                      {w}
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </>
        )}
      </section>

      <section className="panel">
        <h2>2. Kind of game</h2>
        <details className="suggest-box">
          <summary>Find the best-fitting kind of game</summary>
          <EngineSuggestions
            section={section.trim()}
            claudeAvailable={status?.pipeline === true}
            onSection={pickSection}
            onUse={(id) => {
              setEngineChoice("existing");
              setEngineId(id);
            }}
            onApprove={approveDesign}
            onEdit={editDesign}
            onNew={(idea) => {
              setEngineChoice("new");
              if (idea) {
                setNewName(idea.name);
                setNewDescription(idea.description);
              }
            }}
          />
        </details>
        <div className="choice-row">
          <label>
            <input type="radio" checked={engineChoice === "existing"} onChange={() => setEngineChoice("existing")} /> An existing engine
          </label>
          <label>
            <input type="radio" checked={engineChoice === "new"} onChange={() => setEngineChoice("new")} /> A new kind of game
          </label>
        </div>
        {engineChoice === "existing" ? (
          <label className="field">
            <span>Engine</span>
            <select value={engineId} onChange={(e) => setEngineId(e.target.value)}>
              {engines.map((e) => (
                <option key={e.id} value={e.id}>
                  {e.name} ({e.id}, v{e.version}, {e.status})
                </option>
              ))}
            </select>
            <span className="muted small-text">{String(engines.find((e) => e.id === engineId)?.summary?.description ?? "")}</span>
          </label>
        ) : (
          <>
            <label className="field">
              <span>Name</span>
              <input value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="Stage Race" />
            </label>
            <div className="suggest-game">
              <div className="row">
                <button
                  className="ghost"
                  onClick={suggestGame}
                  disabled={suggestion.researching || !/^\d+\.\d+$/.test(section.trim()) || status?.pipeline !== true}
                  title={status?.pipeline === false ? "Needs Claude on the server" : undefined}
                >
                  {suggestion.researching ? "Searching the web…" : suggestion.research ? "Suggest again" : "💡 Suggest a game"}
                </button>
                <span className="muted small-text">
                  {status?.pipeline === false
                    ? "Needs Claude on the server."
                    : `Claude searches the web for game genres and gameplay that fit §${section.trim() || "…"} and proposes 2 or 3 designs. About $0.50 and a minute or two.`}
                </span>
              </div>
              {suggestion.researching && <p className="muted small-text">Claude is searching for game genres and designs that fit §{section.trim()}…</p>}
              <ProblemBanner problem={suggestion.problem} onDismiss={suggestion.clear} />
              <ProblemBanner problem={designProblem} onDismiss={clearDesignProblem} />
              {suggestion.research && (
                <GameResearch
                  research={suggestion.research}
                  busy={approvingDesign}
                  onApprove={(proposal, target) => runDesign(() => approveDesign(proposal, target))}
                  onEdit={editDesign}
                  editLabel="Use this design"
                />
              )}
            </div>
            <label className="field">
              <span>Gameplay</span>
              <textarea
                rows={5}
                value={newDescription}
                onChange={(e) => setNewDescription(e.target.value)}
                placeholder="What the student does each turn, what the rival does, and how points are scored."
              />
            </label>
            {brief && (
              <p className="small-text attached-brief">
                <span className="tag cited">brief</span> Built to the researched design <strong>{brief.name}</strong> ({brief.brief.genre}): the example game may use only{" "}
                {[...brief.brief.content.fact_kinds.map((k) => `${kindLabel(k)} facts`), ...brief.brief.content.calculators].join(", ")}. Your edits to the name and gameplay
                still apply.{brief.section !== section.trim() && ` It was researched for §${brief.section}, so it may not fit this section.`}{" "}
                <button className="link small-text" onClick={() => setBrief(null)}>
                  Remove
                </button>
              </p>
            )}
            <p className="muted small-text">
              Claude writes the rules and the screen; every answer still comes from the section's textbook facts (or a calculator, where one applies). The new engine must pass automatic
              checks (it runs, its pack is sound, and simulated games play to the end) before it is saved as a draft.
            </p>
          </>
        )}
      </section>

      <section className="panel">
        <h2>3. Settings and name</h2>
        <div className="grid-2">
          <label className="field">
            <span>Settings preset</span>
            <select value={settingsId} onChange={(e) => setSettingsId(e.target.value)}>
              {presets.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.id}, v{p.version}, {p.status})
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>Title</span>
            <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Cell Cycle Sprint" />
          </label>
          <label className="field">
            <span>Game id</span>
            <input
              value={gameId}
              onChange={(e) => {
                setGameId(e.target.value);
                setGameIdEdited(true);
              }}
              placeholder="cell-cycle-sprint"
            />
          </label>
          <label className="field">
            <span>Organism (optional, fictional)</span>
            <input value={species} onChange={(e) => setSpecies(e.target.value)} placeholder="reefling" />
          </label>
        </div>
        {species.trim() && (
          <label className="field">
            <span>Organism description</span>
            <input value={speciesDescription} onChange={(e) => setSpeciesDescription(e.target.value)} placeholder="A fictional reef fish." />
          </label>
        )}
        <label className="field">
          <span>Notes for the builder (optional)</span>
          <textarea rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} />
        </label>
      </section>

      <div className="form-submit">
        <ProblemBanner problem={submitProblem} onDismiss={clearSubmitProblem} />
        {missing.length > 0 && <p className="muted">Before starting: {missing.join(", ")}.</p>}
        <button className="big" disabled={missing.length > 0 || submitting || status?.pipeline === false} onClick={submit}>
          {submitting ? "Starting…" : "Start the run"}
        </button>
      </div>
    </div>
  );
}

/** The brief part of a research proposal. Its name and gameplay ride along as `design`, so the run page
 * can show them next to the instructor's edits; the request's own name and description are what's built. */
function briefOf({ name, description, ...brief }: GameProposal): EngineBrief {
  return { ...brief, design: { name, description } };
}

type PreviewConcept = ConceptPreview["concepts"][number];

/** A game can use a concept with textbook facts or a calculator. */
function isPlayable(c: PreviewConcept): boolean {
  return c.facts > 0 || c.computed;
}

function ConceptBadges({ concept: c }: { concept: PreviewConcept }) {
  if (!isPlayable(c)) return <span className="tag cited">no facts</span>;
  return (
    <>
      {c.facts > 0 && <span className="tag facts">{c.facts} fact{c.facts === 1 ? "" : "s"}</span>}
      {c.computed && <span className="tag computed">calculator · {c.calculator ?? c.adapter}</span>}
    </>
  );
}
