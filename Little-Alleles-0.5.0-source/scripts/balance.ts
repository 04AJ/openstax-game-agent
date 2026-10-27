import fs from "node:fs";
import path from "node:path";
import {
  LEVELS,
  nextRound,
  preset,
  random,
  resolveRound,
  targetProbability,
  tutorialParents,
} from "../src/game/engine.ts";
import { createRun } from "../src/game/engine.ts";
import type { LevelId, Pair, Run } from "../src/game/engine.ts";

// A diagnostic, not a student score: compare a simple probability-aware policy
// with randomly paired available mice using the same seeds and weather sequences.
function choosePairs(run: Run, policy: "probability" | "random"): Pair[] {
  if (run.config.tutorialEnabled) {
    const [first, second] = tutorialParents(run);
    return [{ first, second }];
  }
  const available = run.population.filter((m) => m.available);
  const candidates = [];
  const rng = random(`${run.config.seed}:policy:${run.round}`);
  for (let i = 0; i < available.length; i++)
    for (let j = i + 1; j < available.length; j++) {
      candidates.push({
        first: available[i].id,
        second: available[j].id,
        score:
          policy === "random"
            ? rng()
            : targetProbability(
                available[i].genome,
                available[j].genome,
                run.config,
              ),
      });
    }
  candidates.sort(
    (a, b) =>
      b.score - a.score ||
      a.first.localeCompare(b.first) ||
      a.second.localeCompare(b.second),
  );
  const pairs: Pair[] = [];
  const used = new Set<string>();
  for (const pair of candidates) {
    if (pairs.length >= Math.floor(run.config.breederLimit / 2)) break;
    if (!used.has(pair.first) && !used.has(pair.second)) {
      pairs.push({ first: pair.first, second: pair.second });
      used.add(pair.first);
      used.add(pair.second);
    }
  }
  return pairs;
}
const sampleSize = 200;
const results = [];
for (const level of LEVELS.map((l) => l.id) as LevelId[]) {
  for (const policy of ["probability", "random"] as const) {
    let wins = 0,
      rounds = 0,
      winningRounds = 0;
    for (let seed = 0; seed < sampleSize; seed++) {
      let run = createRun(preset(level, `balance-${seed}`));
      while (run.phase === "planning") {
        run = resolveRound(run, choosePairs(run, policy));
        if (run.phase === "results") run = nextRound(run);
      }
      rounds += run.round;
      if (run.phase === "won") {
        wins++;
        winningRounds += run.round;
      }
    }
    results.push({
      level,
      policy,
      sampleSize,
      wins,
      winRate: wins / sampleSize,
      meanRoundsAllRuns: rounds / sampleSize,
      meanRoundsWins: wins ? winningRounds / wins : null,
    });
  }
}
fs.mkdirSync(path.resolve("artifacts"), { recursive: true });
fs.writeFileSync(
  path.resolve("artifacts/balance-results.json"),
  JSON.stringify(
    {
      note: "Automated policy diagnostics. Basics follows the fixed two-season tutorial, so its success rate is prescribed. Human play-session duration and educational outcomes are not measured.",
      sampleSize,
      seeds: "balance-0 through balance-199",
      results,
    },
    null,
    2,
  ),
);
console.log(JSON.stringify(results, null, 2));
