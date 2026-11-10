import { useEffect, useState } from "react";
import { api } from "../api";
import type { EngineRules, LibraryEntry, SettingsPreset } from "../types";
import { ProblemBanner, StatusBadge, slugify, useAction } from "./common";

/** Every rule name the library's engines have, with the engines that use it and their defaults. */
function ruleSuggestions(engines: EngineRules[]): { key: string; hint: string }[] {
  const by = new Map<string, string[]>();
  for (const e of engines) {
    for (const [key, value] of Object.entries(e.rules)) {
      by.set(key, [...(by.get(key) ?? []), `${e.name}: ${JSON.stringify(value)}`]);
    }
  }
  return [...by.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([key, uses]) => ({ key, hint: uses.join(", ") }));
}

interface RuleRow {
  key: string;
  value: string;
}

/** /instructor/settings: create a settings preset, or a new version of one. */
export default function SettingsPage() {
  const [presets, setPresets] = useState<LibraryEntry[]>([]);
  const [engineRules, setEngineRules] = useState<EngineRules[]>([]);
  const [editing, setEditing] = useState<string>(""); // "" = a new preset
  const [settingsId, setSettingsId] = useState("");
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [rules, setRules] = useState<RuleRow[]>([{ key: "rounds", value: "" }]);
  const [cerMode, setCerMode] = useState<"off" | "optional" | "mandatory">("optional");
  const [minChars, setMinChars] = useState("15");
  const [bonus, setBonus] = useState("1");
  const [focus, setFocus] = useState("");
  const [saved, setSaved] = useState<LibraryEntry | null>(null);
  const [busy, problem, run, clear] = useAction();

  async function reload() {
    const [p, r] = await Promise.all([api.library.list("settings"), api.library.engineRules()]);
    setPresets(p);
    setEngineRules(r);
  }

  useEffect(() => {
    run(reload);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  function startNew() {
    setEditing("");
    setSettingsId("");
    setName("");
    setDescription("");
    setRules([{ key: "rounds", value: "" }]);
    setCerMode("optional");
    setMinChars("15");
    setBonus("1");
    setFocus("");
    setSaved(null);
  }

  function edit(entry: LibraryEntry) {
    run(async () => {
      const detail = await api.library.version("settings", entry.id, entry.version);
      const preset = detail.content as unknown as SettingsPreset;
      setEditing(entry.id);
      setSettingsId(preset.settings_id);
      setName(preset.name);
      setDescription(preset.description ?? "");
      const rows = Object.entries(preset.rules ?? {}).map(([key, value]) => ({ key, value: String(value) }));
      setRules(rows.length ? rows : [{ key: "rounds", value: "" }]);
      setCerMode(preset.cer?.mode ?? "optional");
      setMinChars(String(preset.cer?.min_chars ?? 15));
      setBonus(String(preset.cer?.bonus ?? 1));
      setFocus((preset.concept_focus ?? []).join(", "));
      setSaved(null);
    });
  }

  function setRule(i: number, change: Partial<RuleRow>) {
    setRules((prev) => prev.map((r, j) => (j === i ? { ...r, ...change } : r)));
  }

  function save() {
    const ruleValues: Record<string, number | string> = {};
    for (const r of rules) {
      if (!r.key.trim() || !r.value.trim()) continue;
      ruleValues[r.key.trim()] = /^\d+$/.test(r.value.trim()) ? Number(r.value.trim()) : r.value.trim();
    }
    const preset: SettingsPreset = {
      schema_version: "0.1",
      settings_id: settingsId,
      name: name.trim(),
      ...(description.trim() && { description: description.trim() }),
      ...(Object.keys(ruleValues).length > 0 && { rules: ruleValues }),
      cer: { mode: cerMode, min_chars: Number(minChars) || 15, bonus: Number(bonus) || 0 },
      ...(focus.trim() && {
        concept_focus: focus
          .split(/[,\s]+/)
          .map((s) => s.trim())
          .filter(Boolean),
      }),
    };
    run(async () => {
      const entry = await api.library.addSettings(preset);
      setSaved(entry);
      setEditing(entry.id);
      await reload();
    });
  }

  function approve(entry: LibraryEntry) {
    run(async () => {
      const approved = await api.library.approve("settings", entry.id, entry.version);
      if (saved?.id === approved.id && saved.version === approved.version) setSaved(approved);
      await reload();
    });
  }

  const idValid = /^[a-z0-9]+(-[a-z0-9]+)*$/.test(settingsId);

  return (
    <div className="settings-layout">
      <section className="panel">
        <div className="panel-head">
          <h2>Presets</h2>
          <button className="small" onClick={startNew}>
            New preset
          </button>
        </div>
        <ul className="preset-list">
          {presets.map((p) => (
            <li key={p.id} className={editing === p.id ? "on" : ""}>
              <button className="link" onClick={() => edit(p)}>
                {p.name}
              </button>{" "}
              <span className="muted small-text">
                {p.id} v{p.version}
              </span>{" "}
              <StatusBadge status={p.status} />
              {p.status === "draft" && (
                <button className="small ghost" onClick={() => approve(p)} disabled={busy}>
                  Approve
                </button>
              )}
              <span className="muted small-text block">{describe(p.summary)}</span>
            </li>
          ))}
        </ul>
      </section>

      <section className="panel instructor-form">
        <h2>{editing ? `New version of ${editing}` : "New preset"}</h2>
        <p className="muted small-text">Saving always creates a new version. Games keep the version they were made with.</p>
        <div className="grid-2">
          <label className="field">
            <span>Name</span>
            <input
              value={name}
              onChange={(e) => {
                setName(e.target.value);
                if (!editing) setSettingsId(slugify(e.target.value));
              }}
              placeholder="Short game, CER required"
            />
          </label>
          <label className="field">
            <span>Id</span>
            <input value={settingsId} onChange={(e) => setSettingsId(e.target.value)} disabled={Boolean(editing)} placeholder="short-cer-required" />
          </label>
        </div>
        <label className="field">
          <span>Description (optional)</span>
          <input value={description} onChange={(e) => setDescription(e.target.value)} />
        </label>

        <h3>Rules</h3>
        <p className="muted small-text">
          Override any of the engine's numbers; leave a value empty to keep the engine's default. The suggestions are the rules of the engines in
          the library, with each engine's default; an engine checks its own when the preset is paired with it.
        </p>
        <datalist id="rule-names">
          {ruleSuggestions(engineRules).map((r) => (
            <option key={r.key} value={r.key} label={r.hint} />
          ))}
        </datalist>
        {rules.map((r, i) => (
          <div key={i} className="row rule-row">
            <input list="rule-names" value={r.key} onChange={(e) => setRule(i, { key: e.target.value })} placeholder="rule" />
            <input value={r.value} onChange={(e) => setRule(i, { value: e.target.value })} placeholder="value (e.g. 8, or 1/3)" />
            <button className="small ghost" onClick={() => setRules((prev) => prev.filter((_, j) => j !== i))} aria-label="Remove rule">
              ✕
            </button>
          </div>
        ))}
        <button className="small ghost" onClick={() => setRules((prev) => [...prev, { key: "", value: "" }])}>
          Add a rule
        </button>

        <h3>Claim, evidence, reasoning</h3>
        <div className="grid-3">
          <label className="field">
            <span>Mode</span>
            <select value={cerMode} onChange={(e) => setCerMode(e.target.value as typeof cerMode)}>
              <option value="off">Off: not asked</option>
              <option value="optional">Optional: earns a bonus</option>
              <option value="mandatory">Mandatory: required to predict</option>
            </select>
          </label>
          <label className="field">
            <span>Minimum characters per part</span>
            <input value={minChars} onChange={(e) => setMinChars(e.target.value)} inputMode="numeric" />
          </label>
          <label className="field">
            <span>Bonus</span>
            <input value={bonus} onChange={(e) => setBonus(e.target.value)} inputMode="numeric" />
          </label>
        </div>

        <label className="field">
          <span>Concept focus (optional): concept ids the rival's trades should test, separated by commas</span>
          <input value={focus} onChange={(e) => setFocus(e.target.value)} placeholder="a concept id from the concept map" />
          <span className="muted small-text">Checked against the pack when the preset is paired into a game.</span>
        </label>

        <ProblemBanner problem={problem} onDismiss={clear} />
        {saved && (
          <p className="good-text">
            Saved {saved.id} v{saved.version} as a {saved.status}.{" "}
            {saved.status === "draft" && (
              <button className="small" onClick={() => approve(saved)} disabled={busy}>
                Approve it
              </button>
            )}
          </p>
        )}
        <button className="big" onClick={save} disabled={busy || !name.trim() || !idValid}>
          {busy ? "Saving…" : editing ? "Save a new version" : "Save preset"}
        </button>
      </section>
    </div>
  );
}

function describe(summary: Record<string, unknown> | undefined): string {
  if (!summary) return "";
  const rules = Object.entries((summary.rules as Record<string, unknown>) ?? {}).map(([k, v]) => `${k} ${v}`);
  const cer = (summary.cer as { mode?: string }) ?? {};
  return [rules.length ? rules.join(", ") : "default rules", `CER ${cer.mode ?? "optional"}`].join(" · ");
}
