import type { GameView, Passage } from "./types";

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
  newGame: (seed?: number) =>
    request<GameView>("/api/games", { method: "POST", body: JSON.stringify(seed === undefined ? {} : { seed }) }),
  getGame: (id: string) => request<GameView>(`/api/games/${id}`),
  act: (id: string, action: Record<string, unknown>) =>
    request<GameView>(`/api/games/${id}/actions`, { method: "POST", body: JSON.stringify(action) }),
  passage: (id: string) => request<Passage>(`/api/passages/${encodeURIComponent(id)}`),
};
