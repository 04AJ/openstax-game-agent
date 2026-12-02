import type {
  DashboardChapters,
  DashboardSummary,
  EngineGameView,
  EngineSuggestions,
  GameView,
  InstructionsJob,
  GenerationRequest,
  EngineOverview,
  EngineRules,
  LibraryEntry,
  PackEditResult,
  PackEditorData,
  LibraryKind,
  LibraryVersion,
  LibraryVersions,
  OpponentMode,
  Passage,
  PipelineStatus,
  PreviewJob,
  ResearchJob,
  Ref,
  Run,
  RunKind,
  SettingsPreset,
} from "./types";

/** An API error. Library errors also carry each validation or pairing problem in `issues`. */
export class ApiError extends Error {
  constructor(message: string, readonly status: number, readonly issues: string[] = []) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = body.detail;
    if (typeof detail === "string") throw new ApiError(detail, response.status);
    if (detail && typeof detail.message === "string") throw new ApiError(detail.message, response.status, detail.issues ?? []);
    throw new ApiError(`request failed (${response.status})`, response.status);
  }
  return body as T;
}

/** Which version of a game data entry a play page plays, and whether it is an instructor's preview (which may play a draft). */
export interface GameRef {
  version: number;
  preview: boolean;
}

const gameRef = (game?: GameRef) => (game ? { game_data_version: game.version, preview: game.preview } : {});

export const api = {
  newGame: (gameDataId: string, opponent: OpponentMode, seed?: number, game?: GameRef) =>
    request<GameView>("/api/games", {
      method: "POST",
      body: JSON.stringify({ game_data_id: gameDataId, opponent, ...(seed !== undefined && { seed }), ...gameRef(game) }),
    }),
  getGame: (id: string) => request<GameView>(`/api/games/${id}`),
  act: (id: string, action: Record<string, unknown>) =>
    request<GameView>(`/api/games/${id}/actions`, { method: "POST", body: JSON.stringify(action) }),
  newEngineGame: (gameDataId: string, seed?: number, startLevel?: string, game?: GameRef) =>
    request<EngineGameView>("/api/games", {
      method: "POST",
      body: JSON.stringify({
        game_data_id: gameDataId,
        opponent: "scripted",
        ...(seed !== undefined && { seed }),
        ...(startLevel && { start_level: startLevel }),
        ...gameRef(game),
      }),
    }),
  getEngineGame: (id: string) => request<EngineGameView>(`/api/games/${id}`),
  actEngine: (id: string, action: Record<string, unknown>) =>
    request<EngineGameView>(`/api/games/${id}/actions`, { method: "POST", body: JSON.stringify(action) }),
  setOpponent: (id: string, mode: OpponentMode) =>
    request<GameView>(`/api/games/${id}/opponent`, { method: "POST", body: JSON.stringify({ mode }) }),
  passage: (gameId: string, id: string) => request<Passage>(`/api/games/${gameId}/passages/${encodeURIComponent(id)}`),

  library: {
    list: (kind: LibraryKind, status?: "draft" | "approved") =>
      request<LibraryEntry[]>(`/api/library/${kind}${status ? `?status=${status}` : ""}`),
    /** Each engine's rule names and defaults (latest versions), for the Settings page. */
    engineRules: () => request<EngineRules[]>("/api/library/engine-rules"),
    versions: (kind: LibraryKind, id: string) => request<LibraryVersions>(`/api/library/${kind}/${encodeURIComponent(id)}`),
    version: (kind: LibraryKind, id: string, version: number) =>
      request<LibraryVersion>(`/api/library/${kind}/${encodeURIComponent(id)}/v/${version}`),
    approve: (kind: LibraryKind, id: string, version: number) =>
      request<LibraryEntry>(`/api/library/${kind}/${encodeURIComponent(id)}/v/${version}/approve`, { method: "POST" }),
    engineOverview: (id: string, version: number, settings?: Ref) =>
      request<EngineOverview>(
        `/api/library/engines/${encodeURIComponent(id)}/v/${version}/overview` +
          (settings ? `?settings=${encodeURIComponent(settings.id)}${settings.version ? `&settings_version=${settings.version}` : ""}` : ""),
      ),
    packEditor: (id: string, version: number) => request<PackEditorData>(`/api/library/packs/${encodeURIComponent(id)}/v/${version}/editor`),
    checkPack: (id: string, version: number, pack: unknown) =>
      request<{ problems: string[] }>(`/api/library/packs/${encodeURIComponent(id)}/v/${version}/check`, { method: "POST", body: JSON.stringify({ pack }) }),
    editPack: (id: string, version: number, pack: unknown, game?: Ref) =>
      request<PackEditResult>(`/api/library/packs/${encodeURIComponent(id)}/v/${version}/edit`, { method: "POST", body: JSON.stringify({ pack, game }) }),
    addSettings: (settings: SettingsPreset) =>
      request<LibraryEntry>("/api/library/settings", { method: "POST", body: JSON.stringify(settings) }),
    pair: (body: { game_id: string; title: string; engine: Ref; pack: Ref; settings: Ref }) =>
      request<LibraryEntry>("/api/library/games", { method: "POST", body: JSON.stringify(body) }),
  },

  instructor: {
    status: () => request<PipelineStatus>("/api/instructor/status"),
    preview: (section: string) =>
      request<PreviewJob>("/api/instructor/preview-concepts", { method: "POST", body: JSON.stringify({ section }) }),
    previewJob: (id: string) => request<PreviewJob>(`/api/instructor/preview-concepts/${encodeURIComponent(id)}`),
    startRun: (body: GenerationRequest) => request<Run>("/api/instructor/runs", { method: "POST", body: JSON.stringify(body) }),
    runs: (kind?: RunKind) => request<Run[]>(`/api/instructor/runs${kind ? `?kind=${kind}` : ""}`),
    run: (id: string) => request<Run>(`/api/instructor/runs/${encodeURIComponent(id)}`),
    suggestEngines: (query: string, claude: boolean) =>
      request<EngineSuggestions>("/api/instructor/suggest-engines", { method: "POST", body: JSON.stringify({ query, claude }) }),
    researchGame: (query: string) =>
      request<ResearchJob>("/api/instructor/research-game", { method: "POST", body: JSON.stringify({ query }) }),
    researchJob: (id: string) => request<ResearchJob>(`/api/instructor/research-game/${encodeURIComponent(id)}`),
    addInstructions: (engineId: string, version: number) =>
      request<InstructionsJob>(`/api/instructor/engines/${encodeURIComponent(engineId)}/v/${version}/instructions`, { method: "POST" }),
    instructionsJob: (id: string) => request<InstructionsJob>(`/api/instructor/instructions/${encodeURIComponent(id)}`),
    dashboardChapters: (includePreviews: boolean) =>
      request<DashboardChapters>(`/api/instructor/dashboard/chapters?include_previews=${includePreviews}`),
    dashboard: (chapter: number, includePreviews: boolean) =>
      request<DashboardSummary>(`/api/instructor/dashboard?chapter=${chapter}&include_previews=${includePreviews}`),
    duplicate: (id: string) =>
      request<{ request: GenerationRequest; from_run: string }>(`/api/instructor/runs/${encodeURIComponent(id)}/duplicate`, { method: "POST" }),
  },
};
