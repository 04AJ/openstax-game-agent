// Mirrors Game.view() in games/founders/engine.py.

export type Side = "student" | "opponent";
export type Sex = "female" | "male" | null;

export interface GeneInfo {
  name: string;
  pattern: string;
  alleles: string[];
  x_linked: boolean;
  phenotypes: string[];
  test_crossable: boolean;
}

export interface HabitatInfo {
  id: string;
  name: string;
  description: string;
  tier: number;
  concept: string;
  concept_name: string;
  gene: string;
  required_phenotype: string;
  resource: string;
  passages: string[];
  onset_turns: number | null;
  unlocked: boolean;
}

export interface Hex {
  id: string;
  q: number;
  r: number;
  terrain: string;
  colony: string | null;
}

export interface ColonyInfo {
  id: string;
  owner: Side;
  gene: string;
  phenotype: string;
  sex: Sex;
  hex: string | null;
  origin: string;
  age: number;
  onset_turns: number | null;
  producing: boolean;
  contested: boolean;
  genotype: string | null;
  candidates: string[] | null;
}

export interface PoolEntry {
  index: number;
  gene: string;
  genotype: string;
  phenotype: string;
  tier: number;
}

/** Who produced an opponent event: the scripted rival, Claude, or the template shown after Claude failed. */
export type EventSource = "scripted" | "llm" | "fallback";

export interface GameEvent {
  seq: number;
  round: number;
  actor: Side | "system";
  kind: string;
  data: any; // event payloads vary by kind; see engine.py _log calls
  source?: EventSource;
}

export type OpponentMode = "scripted" | "llm";

export interface OpponentOption {
  mode: OpponentMode;
  label: string;
  available: boolean;
  reason: string | null;
  model?: string;
}

export interface Explanation {
  habitat: string;
  text: string;
  citations: string[];
  claims: { field: string; value: unknown }[];
  /** Only from engines whose packs come from v0.1/v0.2 concept maps. */
  misconception?: string;
}

export interface SquareCell {
  genotype: string;
  phenotype: string;
  sex: Sex;
  viable: boolean;
}

export interface GameView {
  id: string;
  /** Founders' action tips from its manifest (games/builtins.py), rules filled in. */
  tips?: Record<string, string>;
  round: number;
  rounds: number;
  over: boolean;
  rules: Record<string, number | string>;
  section: { number: string; title: string };
  cer: { mode: "off" | "optional" | "mandatory"; min_chars: number; bonus: number };
  unlocked_tier: number;
  tiers: { tier: number; unlock_after_settlements: number }[];
  supplies: Record<Side, number>;
  scores: Record<Side, number>;
  settlements: Record<Side, number>;
  produced: Record<Side, Record<string, number>>;
  species: { name: string; description: string };
  license: { name: string; url: string; attribution: string };
  genes: Record<string, GeneInfo>;
  habitats: HabitatInfo[];
  map: { radius: number; harbors: Record<Side, string>; hexes: Hex[] };
  colonies: ColonyInfo[];
  pool: PoolEntry[];
  pending_trade: { gene: string; phenotype: string; sex: Sex; price: number } | null;
  opponent: { mode: OpponentMode; label: string; model?: string };
  opponent_modes: OpponentOption[];
  game_data: { id: string; version: number; title: string; status: LibraryStatus };
  engine_info: EngineInfo;
  events: GameEvent[];
}

/** Which engine a game runs on; `ui` is the URL of a generated engine's built UI, if any. */
export interface EngineInfo {
  id: string;
  version: number;
  name: string;
  ui: string | null;
}

/** A generated engine's game state for the student (core/engine_base.py BaseGame.view). */
/** One step of a game's instructions, with the game's own rules filled in (core/instructions.py fill). */
export interface HowToPlayStep {
  title: string;
  body: string;
}

export interface EngineGameView {
  id: string;
  engine: string;
  round: number;
  rounds: number;
  over: boolean;
  rules: Record<string, number | string>;
  cer: { mode: "off" | "optional" | "mandatory"; min_chars: number; bonus: number };
  section: { number: string; title: string };
  license: { name: string; url: string; attribution: string };
  scores: { student: number; opponent: number };
  student_moves: Record<string, unknown>[];
  state: unknown;
  opponent: { mode: OpponentMode; label: string };
  events: GameEvent[];
  game_data: { id: string; version: number; title: string; status: LibraryStatus };
  engine_info: EngineInfo;
  /** The engine's startup steps with this game's rules filled in, plus a reasoning step when the settings ask for one. */
  how_to_play: HowToPlayStep[];
  /** The pack's levels, when it has a `levels` list (the instructor preview's level jump offers them). */
  pack_levels?: { id: string; title: string }[];
  /** The level an instructor's preview started this game at, or null. */
  start_level?: string | null;
  /** Action tips (one per move type, and moments: start, rival, wrong, end), rules filled in. */
  tips?: Record<string, string>;
}

/** One library version with its content (GET /api/library/{kind}/{id}/v/{n}). */
export interface LibraryVersion {
  entry: LibraryEntry;
  content: Record<string, unknown>;
  parts?: Record<"engine" | "pack" | "settings", LibraryEntry>;
}

export interface Passage {
  id: string;
  kind: string;
  heading_path: string[];
  text: string;
  attribution: string;
  section: { number: string; title: string };
}

export type LibraryKind = "engines" | "packs" | "settings" | "games";
export type LibraryStatus = "draft" | "approved";

/** One version of a library entry (core/library Entry.to_dict). */
export interface LibraryEntry {
  kind: LibraryKind;
  id: string;
  version: number;
  name: string;
  status: LibraryStatus;
  created: string;
  parent_version: number | null;
  /** The run that made this version: its page is where it is reviewed and approved. */
  run?: string | null;
  /** Lists only: engines {builtin, description}; packs {game, section, species}; settings {description, rules, cer, concept_focus}; games {engine, pack, settings}. */
  summary?: Record<string, unknown>;
}

export interface Ref {
  id: string;
  version?: number;
}

export interface SettingsPreset {
  schema_version: "0.1";
  settings_id: string;
  name: string;
  description?: string;
  rules?: Record<string, number | string>;
  cer?: { mode: "off" | "optional" | "mandatory"; min_chars?: number; bonus?: number };
  concept_focus?: string[];
}

/** core/schema/generation-request.schema.json */
export interface GenerationRequest {
  schema_version: "0.1";
  section: string;
  ref?: string;
  concepts?: string[];
  engine: { existing: string } | { new: { name: string; description: string; brief?: EngineBrief } };
  settings?: Ref;
  game_id: string;
  title: string;
  theme?: { species_name?: string; species_description?: string; setting?: string };
  notes?: string;
}

export interface ConceptPreview {
  section: { number: string; title: string };
  commit: string | null;
  learning_objectives: string[];
  concepts: {
    id: string;
    name: string;
    adapter: string | null;
    /** The calculator's label, for a concept whose answers are computed. */
    calculator: string | null;
    computed: boolean;
    /** How many textbook facts the concept map holds for this concept. */
    facts: number;
    objectives: number[];
    summary: string;
  }[];
  /** teachable: concepts with facts or a calculator, the ones a game can use. */
  counts: { concepts: number; computed: number; facts: number; teachable: number };
  warnings: string[];
}

/** A concept preview runs in the background on the server; the page polls it until it's done or failed. */
export interface PreviewJob {
  id: string;
  section: string;
  status: "working" | "done" | "failed";
  started: number;
  finished: number | null;
  preview: ConceptPreview | null;
  error: { message: string; issues: string[] } | null;
}

/** Claude writing how-to-play instructions for an engine that has none: the result is its next draft version. */
export interface InstructionsJob {
  id: string;
  engine_id: string;
  version: number;
  name: string;
  status: "working" | "done" | "failed";
  engine: (LibraryEntry & { how_to_play: HowToPlayStep[] }) | null;
  error: { message: string; issues: string[] } | null;
}

/** Game research runs in the background on the server, like a concept preview; the page polls it. */
export interface ResearchJob {
  id: string;
  query: string;
  label: string;
  status: "working" | "done" | "failed";
  started: number;
  finished: number | null;
  research: GameResearch | null;
  error: { message: string; issues: string[] } | null;
}

export interface EnginePattern {
  adapter: string;
  label: string;
  weight: number;
}

/** POST /api/instructor/suggest-engines (core/pipeline/engine_fit.py) */
export interface EngineSuggestions {
  scope: {
    kind: "section" | "chapter" | "unit" | "search";
    label: string;
    sections: {
      number: string;
      title: string;
      learning_objectives: string[];
      patterns: string[];
      kinds: Record<string, number>;
      facts: number;
      source: "concept map" | "text";
    }[];
    patterns: EnginePattern[];
    kinds: { kind: string; label: string; count: number }[];
  };
  engines: {
    id: string;
    version: number;
    name: string;
    status: "draft" | "approved";
    builtin: boolean;
    description: string;
    genre: string | null;
    /** The engine's content manifest: what its packs are made of. */
    content: { fact_kinds: string[]; min_facts: number; calculators: string[] };
    adapters: string[];
    sections: string[];
    score: number;
    content_fit: number;
    /** Sections in scope that could supply at least half a pack. */
    playable_sections: string[];
    covers: string[];
    missing: string[];
    /** The scope's fact kinds this engine plays. */
    kinds: string[];
    built_for: string[];
    reason: string;
    claude_reason?: string;
    claude_fits?: boolean;
    fits: boolean;
  }[];
  note: string | null;
  /** Whether any engine fits: Claude's judgment when Claude ranked, else a score of at least fit_score. When none does, offer research. */
  fits: boolean;
  fit_score: number;
  claude: { new_game: { name: string; description: string } | null; usage: Record<string, number> } | null;
}

/** One researched design for a new kind of game (core/pipeline/game_research.py). */
/** An engine brief from game research; an approved one rides along in engine.new.brief. */
export interface EngineBrief {
  genre: string;
  /** The researched name and gameplay as research wrote them (kept to show edits on the run page). */
  design?: { name: string; description: string };
  content: { fact_kinds: string[]; calculators: string[] };
  answers: string;
  objectives: string[];
  ui: string;
  /** The researched screen design; engine generation builds the screen to it. Older briefs have none. */
  screen?: ScreenDesign;
  why: string;
  inspirations: string[];
  sources: { title: string; url: string }[];
}

/** GET /api/library/engine-rules: one engine's rule names and default values. */
export interface EngineRules {
  id: string;
  version: number;
  name: string;
  rules: Record<string, unknown>;
}

export interface ScreenDesign {
  layout: string;
  board: string;
  pieces: string;
  interaction: string;
  focus: string;
  encoding: string;
}

export interface GameProposal extends EngineBrief {
  name: string;
  description: string;
}

/** POST /api/instructor/research-game */
export interface GameResearch {
  scope: EngineSuggestions["scope"];
  proposals: GameProposal[];
  usage: Record<string, number>;
  attempts: number;
  searches: number;
}

export interface RunAttempt {
  number: number;
  issues: string[];
  stop_reason: string | null;
  usage: Record<string, number>;
}

export interface RunStage {
  name: string;
  status: "ok" | "failed";
  issues: string[];
  warnings: string[];
  attempts: RunAttempt[];
  usage: Record<string, number>;
  detail?: Record<string, unknown>;
}

/** What made a run (core/runs.py): only generated runs call Claude; the others finish when their entries are saved. */
export type RunKind = "generate" | "pair" | "settings" | "edit" | "import" | "built-in";

/** The request of a run that isn't generated: pair (title, game_id, engine, pack, settings), settings (the preset), import and built-in (title, note). */
export interface RecordedRequest {
  title: string;
  note?: string;
  game_id?: string;
  engine?: Ref;
  pack?: Ref;
  settings?: Ref;
  settings_id?: string;
  rules?: Record<string, unknown>;
  cer?: { mode?: string };
}

export interface Run {
  id: string;
  kind: RunKind;
  status: "queued" | "running" | "succeeded" | "failed";
  stage: string | null;
  request: GenerationRequest | RecordedRequest;
  report: { stages: RunStage[]; outputs: { engine?: Ref; pack?: Ref; settings?: Ref; game?: Ref } };
  error: string | null;
  created: string;
  updated: string;
}

export interface PipelineStatus {
  pipeline: boolean;
  reason: string | null;
  model: string | null;
}

export interface LibraryVersions {
  id: string;
  kind: LibraryKind;
  latest: LibraryEntry;
  versions: LibraryEntry[];
}

/** GET /api/library/engines/{id}/v/{n}/overview (core/overview.py) */
export interface EngineOverview {
  name: string;
  description: string;
  genre: string | null;
  gameplay_loop: string | null;
  win_condition: string | null;
  how_to_play: { title: string; body: string }[];
  /** Action tips, rules filled in (core/instructions.py). */
  tips: Record<string, string>;
  content: { fact_kinds: string[]; calculators: string[] } | null;
  origin: GeneratedOrigin | WrittenOrigin;
}

/** An engine Claude generated: the instructor's gameplay text, or a researched brief (with any edit). */
export interface GeneratedOrigin {
  kind: "described" | "research";
  run?: string;
  name: string;
  gameplay: string;
  notes: string;
  brief?: EngineBrief;
  edited?: boolean;
}

export interface WrittenOrigin {
  kind: "hand-written" | "built-in";
  description: string;
}

/** A JSON Schema, as much of it as the pack editor reads (an engine's pack.schema.json). */
export interface JsonSchema {
  $ref?: string;
  type?: string | string[];
  enum?: unknown[];
  title?: string;
  description?: string;
  properties?: Record<string, JsonSchema>;
  additionalProperties?: JsonSchema | boolean;
  items?: JsonSchema;
  required?: string[];
  minimum?: number;
  maximum?: number;
  minItems?: number;
  maxItems?: number;
  [key: string]: unknown;
}

/** A textbook fact from a concept map (core/facts.py). */
export interface TextbookFact {
  id: string;
  concept: string;
  kind: string;
  statement: string;
  passage: string;
  quote: string;
  fields: Record<string, unknown>;
}

/** GET /api/library/packs/{id}/v/{n}/editor: what the pack editor draws the pack tree from. */
export interface PackEditorData {
  entry: LibraryEntry;
  pack: Record<string, unknown>;
  envelope: string[];
  schema: JsonSchema | null;
  concepts: { id: string; name: string; summary: string; passages: string[]; primary_passage?: string; adapter?: string | null; color: string }[];
  facts: TextbookFact[];
  passages: Record<string, { text: string; heading_path: string[]; kind?: string | null }>;
}

/** POST /api/library/packs/{id}/v/{n}/edit */
export interface PackEditResult {
  run: string;
  pack: LibraryEntry;
  game: LibraryEntry | null;
  warnings: string[];
}

// ------------------------------------------------------------------ instructor dashboard

export interface DashboardChapter {
  number: number;
  title: string | null;
  games: number;
  answers: number;
  accuracy: number | null;
  sections: string[];
}

export interface DashboardChapters {
  chapters: DashboardChapter[];
  previews_hidden: number;
  unlinked: number;
  latest: number;
}

export type TopicStatus = "reteach" | "developing" | "mastered" | "not_enough";

export interface DashboardTopic {
  section: string;
  concept: string;
  name: string;
  /** A calculator computes this topic's answers: the page shows tries to the first right answer instead of wrong answers. */
  calculated: boolean;
  color: string | null;
  objectives: string[];
  passage: { id: string; text: string; heading_path: string[] } | null;
  answers: number;
  accuracy: number | null;
  /** Sessions that answered the topic, those that mastered it, and the share that did. */
  sessions: number;
  mastered: number;
  mastery: number | null;
  status: TopicStatus;
  /** The share right on the 1st, 2nd, 3rd... answer on the topic within a session. */
  curve: { attempt: string; answers: number; accuracy: number | null }[];
  /** Median answers sessions took to get the topic right the first time, over those that did; and how many never did. */
  tries: { median: number | null; sessions: number; never_right: number };
  /** `asked`: `question` is the prompt students saw; otherwise it names what the question tests (older logs). */
  wrong_answers: { question: string | null; asked: boolean; answer: string; expected: string | null; count: number; share: number }[];
}

export interface DashboardSummary {
  chapter: { number: number; title: string | null };
  overview: { sessions: number; answers: number; accuracy: number | null; mapped: number | null };
  topics: DashboardTopic[];
  sections: { section: string; title: string | null }[];
  mastery_rule: { last: number; min_sessions: number; mastered_at: number; developing_at: number };
  previews_hidden: number;
  unlinked: number;
  latest: number;
}
