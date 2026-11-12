import { useState } from "react";
import { ApiError } from "../api";
import type { GenerationRequest, Run, RunKind } from "../types";

/** An error as the instructor pages show it: the message, plus each validation or pairing problem. */
export interface Problem {
  message: string;
  issues: string[];
}

export function toProblem(e: unknown): Problem {
  if (e instanceof ApiError) return { message: e.message, issues: e.issues };
  return { message: e instanceof Error ? e.message : String(e), issues: [] };
}

export function ProblemBanner({ problem, onDismiss }: { problem: Problem | null; onDismiss?: () => void }) {
  if (!problem) return null;
  return (
    <div className="error banner problem" role="alert">
      <div>
        <p>{problem.message}</p>
        {problem.issues.length > 0 && (
          <ul>
            {problem.issues.map((issue, i) => (
              <li key={i}>{issue}</li>
            ))}
          </ul>
        )}
      </div>
      {onDismiss && (
        <button className="small ghost" onClick={onDismiss}>
          Dismiss
        </button>
      )}
    </div>
  );
}

/** Wraps an async action with a busy flag and a problem banner. */
export function useAction(): [boolean, Problem | null, (work: () => Promise<void>) => Promise<boolean>, () => void] {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);
  async function run(work: () => Promise<void>): Promise<boolean> {
    setBusy(true);
    setProblem(null);
    try {
      await work();
      return true;
    } catch (e) {
      setProblem(toProblem(e));
      return false;
    } finally {
      setBusy(false);
    }
  }
  return [busy, problem, run, () => setProblem(null)];
}

export function StatusBadge({ status }: { status: string }) {
  return <span className={`status ${status}`}>{status}</span>;
}

/** Lowercase words joined by hyphens, as library ids must be. */
export function slugify(text: string): string {
  return text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
}

// claude-opus-5-5 list prices per million tokens (5-minute cache writes at 1.25x input),
// and web searches at $10 per 1,000 (per million: 10,000).
const PRICE: Record<string, number> = { input_tokens: 4, output_tokens: 20, cache_read_input_tokens: 0.2, cache_creation_input_tokens: 5, web_search_requests: 10_000 };

/**
 * Poll a background job (a concept preview, game research) every 2 seconds until it's done.
 * Returns null if `current()` turns false first (the page moved on); throws the job's error if it failed.
 */
export async function finishJob<J extends { id: string; status: string; error: { message: string; issues: string[] } | null }>(
  job: J,
  poll: (id: string) => Promise<J>,
  current: () => boolean,
): Promise<J | null> {
  while (job.status === "working") {
    await new Promise((resolve) => window.setTimeout(resolve, 2000));
    if (!current()) return null;
    job = await poll(job.id);
  }
  if (!current()) return null;
  if (job.status === "failed") throw new ApiError(job.error?.message ?? "It failed.", 502, job.error?.issues ?? []);
  return job;
}

/** How the instructor pages name each kind of run. */
export const RUN_KINDS: { kind: RunKind; label: string }[] = [
  { kind: "generate", label: "Generated" },
  { kind: "pair", label: "Paired" },
  { kind: "settings", label: "Settings" },
  { kind: "edit", label: "Edited" },
  { kind: "import", label: "Imported" },
  { kind: "built-in", label: "Built in" },
];

export function runKindLabel(kind: RunKind): string {
  return RUN_KINDS.find((k) => k.kind === kind)?.label ?? kind;
}

/** A generated run's request, or null for the other kinds. */
export function generation(run: Run): GenerationRequest | null {
  return run.kind === "generate" ? (run.request as GenerationRequest) : null;
}

export function estimatedCost(usage: Record<string, number>): number {
  return Object.entries(usage).reduce((sum, [k, n]) => sum + ((PRICE[k] ?? 0) * n) / 1e6, 0);
}

export function formatDate(iso: string): string {
  return new Date(iso).toLocaleString();
}

/** How an instructor reads a textbook fact kind (core/facts.py KINDS). */
export function kindLabel(kind: string): string {
  return kind === "cause_effect" ? "cause and effect" : kind.replace(/_/g, " ");
}
