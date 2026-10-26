import type { GameView, OpponentMode, Passage } from "./types";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(typeof body.detail === "string" ? body.detail : `request failed (${response.status})`);
  }
  return body as T;
}

export const api = {
  newGame: (opponent: OpponentMode, seed?: number) =>
    request<GameView>("/api/games", { method: "POST", body: JSON.stringify(seed === undefined ? { opponent } : { opponent, seed }) }),
  getGame: (id: string) => request<GameView>(`/api/games/${id}`),
  act: (id: string, action: Record<string, unknown>) =>
    request<GameView>(`/api/games/${id}/actions`, { method: "POST", body: JSON.stringify(action) }),
  setOpponent: (id: string, mode: OpponentMode) =>
    request<GameView>(`/api/games/${id}/opponent`, { method: "POST", body: JSON.stringify({ mode }) }),
  passage: (id: string) => request<Passage>(`/api/passages/${encodeURIComponent(id)}`),
};
