import { createContext, useContext, useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api";
import type { JsonSchema, LibraryEntry, PackEditResult, PackEditorData, Ref, TextbookFact } from "../types";
import { ProblemBanner, kindLabel, toProblem, type Problem } from "./common";

/*
 * The pack editor: a pack drawn as a tree an instructor can edit (GET .../editor, POST .../check, .../edit).
 *
 * The tree is a node-link diagram, collapsed to the pack at first; a node's number opens its branches.
 * It works for any engine's pack, from the pack's JSON and the engine's pack schema, never from one game:
 *   - a list of objects is a branch (levels, questions, routes, legs, ...) and each object a node;
 *     a card with one list of cards (a level and its questions) has those cards as its children;
 *   - a node with a `concept` takes that concept's topic color, and so do the nodes below it.
 * Clicking a node opens its fields beside the tree, with inputs from the schema: a `fact` is picked from
 * the concept map (never typed) and shown with the textbook's words. Every edit changes the pack's JSON
 * at once (the JSON tab shows it, and can be edited too), the server checks it as you go, and Save writes
 * a new draft version: answers still come only from facts.
 */

type Json = null | boolean | number | string | Json[] | { [key: string]: Json };
type Obj = { [key: string]: Json };
type Path = (string | number)[];

const NAME_KEYS = ["title", "name", "id"];

function isObj(v: unknown): v is Obj {
  return typeof v === "object" && v !== null && !Array.isArray(v);
}

function pathKey(path: Path): string {
  return path.map((p, i) => (typeof p === "number" ? `[${p}]` : i ? `.${p}` : p)).join("");
}

function setIn(root: Json, path: Path, value: Json | undefined): Json {
  if (!path.length) return value as Json;
  const [key, ...rest] = path;
  if (Array.isArray(root)) {
    const copy = root.slice();
    if (value === undefined && !rest.length) copy.splice(key as number, 1);
    else copy[key as number] = setIn(copy[key as number], rest, value);
    return copy;
  }
  const copy: Obj = { ...(root as Obj) };
  if (value === undefined && !rest.length) delete copy[key as string];
  else copy[key as string] = setIn(copy[key as string] ?? (typeof rest[0] === "number" ? [] : {}), rest, value);
  return copy;
}

function resolve(schema: JsonSchema | undefined, root: JsonSchema | null): JsonSchema | undefined {
  let s = schema;
  for (let guard = 0; s?.$ref && guard < 10; guard++) {
    s = s.$ref
      .replace(/^#\//, "")
      .split("/")
      .reduce<unknown>((at, k) => (isObj(at) ? (at as Record<string, unknown>)[k] : undefined), root) as JsonSchema | undefined;
  }
  return s;
}

function propSchema(schema: JsonSchema | undefined, key: string): JsonSchema | undefined {
  if (!schema) return undefined;
  return schema.properties?.[key] ?? (isObj(schema.additionalProperties) ? (schema.additionalProperties as JsonSchema) : undefined);
}

function types(schema: JsonSchema | undefined): string[] {
  return schema?.type === undefined ? [] : Array.isArray(schema.type) ? schema.type : [schema.type];
}

function isObjectList(value: Json | undefined, schema: JsonSchema | undefined, root: JsonSchema | null): boolean {
  if (!Array.isArray(value)) return false;
  if (value.length) return value.every(isObj);
  return types(resolve(schema?.items, root)).includes("object");
}

function labelOf(item: Obj, index: number): string {
  for (const k of NAME_KEYS) if (typeof item[k] === "string" && item[k]) return item[k] as string;
  return `#${index + 1}`;
}

function singular(word: string): string {
  if (word.endsWith("ies")) return word.slice(0, -3) + "y";
  if (word.endsWith("ses") || word === "species") return word;
  return word.endsWith("s") ? word.slice(0, -1) : word;
}

function humanize(key: string): string {
  return key.replace(/_/g, " ");
}

function show(value: unknown): string {
  if (Array.isArray(value)) return value.map(show).join(" → ");
  if (isObj(value)) return JSON.stringify(value);
  return String(value);
}

function defaultFor(schema: JsonSchema | undefined): Json {
  if (!schema) return "";
  if (schema.enum?.length) return schema.enum[0] as Json;
  const t = types(schema);
  if (t.includes("boolean")) return true;
  if (t.includes("integer") || t.includes("number")) return schema.minimum ?? 1;
  if (t.includes("array")) return [];
  if (t.includes("object")) return {};
  return "";
}

function uniqueId(base: string, taken: Set<string>): string {
  const stem = base.replace(/-copy(-\d+)?$/, "");
  let id = `${stem}-copy`;
  for (let n = 2; taken.has(id); n++) id = `${stem}-copy-${n}`;
  return id;
}

/** Fact ids, concept ids, and ids of a sibling list, as a field's choices (from its name and schema description). */
function isFactField(key: string, schema: JsonSchema | undefined): boolean {
  return key === "fact" || /\bfact id\b/i.test(schema?.description ?? "");
}
function isFactList(key: string, schema: JsonSchema | undefined): boolean {
  return key === "wrong" || /\bfact ids\b/i.test(schema?.description ?? "");
}
function isConceptField(key: string, schema: JsonSchema | undefined): boolean {
  return key === "concept" || /\bconcept id\b/i.test(schema?.description ?? "");
}

/**
 * Where in the pack each problem is. Checks name a place as a path, by index or by id:
 * `levels[1].questions[0].fact: ...` or `validate_pack: levels[receive-or-pump].ra-receive: ...`
 * (a bare id after a dot is a card in one of the lists below). `at` is that place's pathKey,
 * `card` the card holding it, `where` the place as the check wrote it.
 */
function placeProblems(problems: string[], pack: Obj): { at: string | null; card: string | null; cardPath: Path; where: string | null; text: string }[] {
  return problems.map((problem) => {
    const body = problem.replace(/^validate_pack:\s*/, "");
    const m = body.match(/^([A-Za-z_][\w.[\]-]*): ([\s\S]*)$/);
    if (!m) return { at: null, card: null, cardPath: [], where: null, text: body };
    const path: Path = [];
    let at: Json = pack;
    for (const [, name, inBrackets] of m[1].matchAll(/\.?([^.[\]]+)|\[([^\]]+)\]/g)) {
      const seg = name ?? inBrackets;
      if (Array.isArray(at)) {
        const list: Json[] = at;
        const i: number = /^\d+$/.test(seg) ? Number(seg) : list.findIndex((x) => isObj(x) && x.id === seg);
        if (i < 0 || i >= at.length) break;
        path.push(i);
        at = at[i];
      } else if (isObj(at) && seg in at) {
        path.push(seg);
        at = at[seg];
      } else if (isObj(at)) {
        const found: [string, Json] | undefined = Object.entries(at).find(([, v]) => Array.isArray(v) && v.some((x) => isObj(x) && x.id === seg));
        if (!found) break;
        const i = (found[1] as Json[]).findIndex((x) => isObj(x) && x.id === seg);
        path.push(found[0], i);
        at = (found[1] as Json[])[i];
      } else break;
    }
    if (!path.length) return { at: null, card: null, cardPath: [], where: m[1], text: m[2] };
    let end = path.length;
    while (end > 0 && typeof path[end - 1] !== "number") end--;
    return { at: pathKey(path), card: end ? pathKey(path.slice(0, end)) : null, cardPath: path.slice(0, end), where: m[1], text: m[2] };
  });
}

// --------------------------------------------------------------------------- shared state

interface Ctx {
  root: JsonSchema | null;
  pack: Obj;
  facts: Map<string, TextbookFact>;
  concepts: Map<string, PackEditorData["concepts"][number]>;
  conceptOrder: PackEditorData["concepts"];
  passages: PackEditorData["passages"];
  problemsAt: Map<string, string[]>;
  problemPaths: string[];
  set: (path: Path, value: Json | undefined) => void;
  openFact: string | null;
  setOpenFact: (id: string | null) => void;
  usedValues: (key: string) => string[];
  envelope: Set<string>;
  expanded: Set<string>;
  toggle: (key: string) => void;
  expand: (keys: string[]) => void;
  selected: string | null;
  select: (key: string | null) => void;
}

const EditorContext = createContext<Ctx | null>(null);
function useEditor(): Ctx {
  return useContext(EditorContext)!;
}

function topicVar(color?: string): string | undefined {
  return color ? `var(--topic-${color})` : undefined;
}

// --------------------------------------------------------------------------- the editor

export default function PackEditor({ entry, game, onSaved }: { entry: LibraryEntry; game?: Ref; onSaved?: (result: PackEditResult) => void }) {
  const [data, setData] = useState<PackEditorData | null>(null);
  const [loadProblem, setLoadProblem] = useState<Problem | null>(null);
  const [draft, setDraft] = useState<Obj | null>(null);
  const [history, setHistory] = useState<Obj[]>([]);
  const [tab, setTab] = useState<"tree" | "json">("tree");
  const [problems, setProblems] = useState<string[]>([]);
  const [checking, setChecking] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveProblem, setSaveProblem] = useState<Problem | null>(null);
  const [openFact, setOpenFact] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<Set<string>>(new Set()); // collapsed to the pack at first
  const [selected, setSelected] = useState<string | null>(null);
  const checkNumber = useRef(0);
  const draftRef = useRef<Obj | null>(null);
  draftRef.current = draft;

  function change(next: Obj) {
    const current = draftRef.current;
    if (current) setHistory((h) => [...h.slice(-49), current]);
    draftRef.current = next;
    setDraft(next);
  }

  useEffect(() => {
    let stop = false;
    api.library.packEditor(entry.id, entry.version).then(
      (d) => {
        if (stop) return;
        setData(d);
        setDraft(d.pack as Obj);
      },
      (e) => !stop && setLoadProblem(toProblem(e)),
    );
    return () => {
      stop = true;
    };
  }, [entry.id, entry.version]);

  const dirty = useMemo(() => !!data && !!draft && JSON.stringify(draft) !== JSON.stringify(data.pack), [data, draft]);

  // Check the edited pack against the engine's own checks, half a second after the last edit.
  useEffect(() => {
    if (!dirty || !draft) {
      setProblems([]);
      setChecking(false);
      return;
    }
    const number = ++checkNumber.current;
    setChecking(true);
    const timer = window.setTimeout(() => {
      api.library.checkPack(entry.id, entry.version, draft).then(
        (r) => number === checkNumber.current && (setProblems(r.problems), setChecking(false)),
        (e) => number === checkNumber.current && (setProblems([toProblem(e).message]), setChecking(false)),
      );
    }, 500);
    return () => window.clearTimeout(timer);
  }, [draft, dirty, entry.id, entry.version]);

  const ctx = useMemo<Ctx | null>(() => {
    if (!data || !draft) return null;
    const problemsAt = new Map<string, string[]>();
    const problemPaths: string[] = [];
    for (const { at, text } of placeProblems(problems, draft)) {
      if (!at) continue;
      problemsAt.set(at, [...(problemsAt.get(at) ?? []), text]);
      problemPaths.push(at);
    }
    const values = new Map<string, Set<string>>();
    (function walk(v: Json) {
      if (Array.isArray(v)) v.forEach(walk);
      else if (isObj(v))
        for (const [k, x] of Object.entries(v)) {
          for (const y of Array.isArray(x) ? x : [x]) if (typeof y === "string" && y) values.set(k, (values.get(k) ?? new Set()).add(y));
          walk(x);
        }
    })(draft);
    return {
      root: data.schema,
      pack: draft,
      facts: new Map(data.facts.map((f) => [f.id, f])),
      concepts: new Map(data.concepts.map((c) => [c.id, c])),
      conceptOrder: data.concepts,
      passages: data.passages,
      problemsAt,
      problemPaths,
      set: (path, value) => draftRef.current && change(setIn(draftRef.current, path, value) as Obj),
      openFact,
      setOpenFact,
      usedValues: (key) => [...(values.get(key) ?? [])].sort(),
      envelope: new Set(data.envelope),
      expanded,
      toggle: (key) =>
        setExpanded((was) => {
          const next = new Set(was);
          if (!next.delete(key)) next.add(key);
          return next;
        }),
      expand: (keys) => setExpanded((was) => new Set([...was, ...keys])),
      selected,
      select: (key) => {
        setSelected(key);
        setOpenFact(null);
      },
    };
  }, [data, draft, problems, openFact, expanded, selected]);

  const tree = useMemo(() => (data && draft ? buildTree(draft, data.schema, new Set(data.envelope)) : null), [data, draft]);

  if (loadProblem) return <ProblemBanner problem={loadProblem} />;
  if (!data || !draft || !ctx || !tree) return <div className="spinner" />;

  function undo() {
    if (!history.length) return;
    draftRef.current = history[history.length - 1];
    setDraft(draftRef.current);
    setHistory(history.slice(0, -1));
  }

  function discard() {
    change(data!.pack as Obj);
  }

  async function save() {
    setSaving(true);
    setSaveProblem(null);
    try {
      const result = await api.library.editPack(entry.id, entry.version, draft, game);
      onSaved?.(result);
    } catch (e) {
      setSaveProblem(toProblem(e));
    } finally {
      setSaving(false);
    }
  }

  const placed = placeProblems(problems, draft);
  const status = !dirty ? (
    <span className="muted small-text">No changes</span>
  ) : checking ? (
    <span className="muted small-text">Checking…</span>
  ) : problems.length ? (
    <span className="pe-status bad">
      {problems.length} problem{problems.length === 1 ? "" : "s"}
    </span>
  ) : (
    <span className="pe-status good">✓ Passes the pack checks</span>
  );

  return (
    <EditorContext.Provider value={ctx}>
      <div className="pack-editor">
        <div className="pe-bar">
          <div className="pe-tabs" role="tablist">
            <button role="tab" aria-selected={tab === "tree"} className={`small ${tab === "tree" ? "" : "ghost"}`} onClick={() => setTab("tree")}>
              Tree
            </button>
            <button role="tab" aria-selected={tab === "json"} className={`small ${tab === "json" ? "" : "ghost"}`} onClick={() => setTab("json")}>
              JSON
            </button>
          </div>
          {status}
          <span className="pe-spacer" />
          {tab === "tree" && (
            <>
              <button className="small ghost" onClick={() => setExpanded(new Set(allKeys(tree)))}>
                Expand all
              </button>
              <button className="small ghost" onClick={() => setExpanded(new Set())}>
                Collapse all
              </button>
            </>
          )}
          <button className="small ghost" onClick={undo} disabled={!history.length}>
            Undo
          </button>
          <button className="small ghost" onClick={discard} disabled={!dirty}>
            Discard changes
          </button>
          <button className="small" onClick={save} disabled={!dirty || checking || problems.length > 0 || saving}>
            {saving ? "Saving…" : `Save as v${entry.version + 1} (draft)`}
          </button>
        </div>
        {dirty && (
          <p className="muted small-text pe-note">
            Saving keeps v{entry.version} as it is and makes a new draft version{game ? `, and the game ${game.id} is re-pinned to it` : ""}. Approve it on the next page.
          </p>
        )}
        <ProblemBanner problem={saveProblem} onDismiss={() => setSaveProblem(null)} />
        {placed.length > 0 && !checking && (
          <div className="error banner problem pe-problem-list">
            <div>
              <p>Fix {placed.length === 1 ? "this" : "these"} before saving (the engine's own pack checks):</p>
              <ul>
                {placed.map((p, i) => (
                  <li key={i}>
                    {p.card && (
                      <button
                        className="pe-icon"
                        onClick={() => {
                          setTab("tree");
                          ctx.expand(ancestorKeys(p.cardPath).slice(0, -1));
                          ctx.select(p.card);
                          window.setTimeout(() => document.getElementById(`pe-node-${p.card}`)?.scrollIntoView({ behavior: "smooth", block: "center" }), 50);
                        }}
                      >
                        Show
                      </button>
                    )}{" "}
                    {p.where && <code>{p.where}</code>} {p.text}
                  </li>
                ))}
              </ul>
            </div>
          </div>
        )}
        {tab === "tree" ? (
          <div className="pe-layout">
            <PackTree tree={tree} />
            <NodePanel node={selected === null ? null : findNode(tree, selected)} />
          </div>
        ) : (
          <JsonView value={draft} onChange={(v) => ctx.set([], v)} />
        )}
      </div>
    </EditorContext.Provider>
  );
}

// --------------------------------------------------------------------------- the tree

/** A node of the pack tree: the pack, a list in it, one card of a list, or a nested object. */
interface TNode {
  key: string; // pathKey of its place in the pack ("" for the pack)
  path: Path;
  kind: "pack" | "list" | "item" | "object";
  type: string; // what it is: "level", "question", "routes", ...
  label: string;
  value: Json;
  schema?: JsonSchema;
  concept?: string;
  children: TNode[];
  index?: number;
  count?: number;
  lists: { name: string; path: Path; schema?: JsonSchema; items: Obj[] }[]; // its lists of cards, to add to
}

function getIn(root: Json, path: Path): Json {
  return path.reduce<Json>((at, k) => (Array.isArray(at) ? at[k as number] : isObj(at) ? at[k as string] : null), root);
}

function orderedKeys(item: Obj, schema?: JsonSchema): string[] {
  const order = Object.keys(schema?.properties ?? {});
  const keys = Object.keys(item);
  return [...order.filter((k) => keys.includes(k)), ...keys.filter((k) => !order.includes(k))];
}

/** The keys of an object that are branches (lists of cards, nested objects), lists of cards whose cards teach a concept first. */
function nestedKeys(obj: Obj, keys: string[], schema: JsonSchema | undefined, root: JsonSchema | null): string[] {
  const nested = keys.filter((k) => isObj(obj[k]) || isObjectList(obj[k], resolve(propSchema(schema, k), root), root));
  const teaches = (k: string) => Array.isArray(obj[k]) && (obj[k] as Json[]).some((x) => isObj(x) && "concept" in x);
  return [...nested.filter(teaches), ...nested.filter((k) => !teaches(k))];
}

function buildTree(pack: Obj, root: JsonSchema | null, envelope: Set<string>): TNode {
  const schema = resolve(root ?? undefined, root);
  const keys = orderedKeys(pack, schema).filter((k) => !envelope.has(k));
  const { children, lists } = branches(pack, [], schema, root, undefined, keys);
  return { key: "", path: [], kind: "pack", type: "pack", label: String(pack.title || pack.pack_id || "pack"), value: pack, schema, children, lists };
}

/** An object's child nodes. A card with a single list of cards (a level's questions) has those cards as its children. */
function branches(
  obj: Obj,
  path: Path,
  schema: JsonSchema | undefined,
  root: JsonSchema | null,
  concept: string | undefined,
  keys?: string[],
): { children: TNode[]; lists: TNode["lists"] } {
  const nested = nestedKeys(obj, keys ?? orderedKeys(obj, schema), schema, root);
  const sub = (k: string) => resolve(propSchema(schema, k), root);
  const lists = nested.filter((k) => Array.isArray(obj[k])).map((k) => ({ name: k, path: [...path, k], schema: sub(k), items: obj[k] as Obj[] }));
  if (nested.length === 1 && lists.length === 1) {
    const l = lists[0];
    return { children: cards(l.name, l.path, l.items, l.schema, root, concept), lists };
  }
  const children = nested.map<TNode>((k) => {
    const at = [...path, k];
    if (Array.isArray(obj[k])) {
      const l = lists.find((x) => x.name === k)!;
      return { key: pathKey(at), path: at, kind: "list", type: "list", label: humanize(k), value: obj[k], schema: l.schema, concept, children: cards(k, at, l.items, l.schema, root, concept), lists: [l] };
    }
    const inner: { children: TNode[]; lists: TNode["lists"] } = branches(obj[k] as Obj, at, sub(k), root, concept);
    return { key: pathKey(at), path: at, kind: "object", type: "", label: humanize(k), value: obj[k], schema: sub(k), concept, ...inner };
  });
  return { children, lists };
}

function cards(name: string, path: Path, items: Obj[], schema: JsonSchema | undefined, root: JsonSchema | null, inherited?: string): TNode[] {
  const itemSchema = resolve(schema?.items, root);
  return items.map((item, i) => {
    const at = [...path, i];
    const concept = typeof item.concept === "string" ? item.concept : inherited;
    return {
      key: pathKey(at),
      path: at,
      kind: "item",
      type: singular(humanize(name)),
      label: labelOf(item, i),
      value: item,
      schema: itemSchema,
      concept,
      index: i,
      count: items.length,
      ...branches(item, at, itemSchema, root, concept),
    };
  });
}

function allKeys(node: TNode): string[] {
  return [node.key, ...node.children.flatMap(allKeys)];
}

function findNode(node: TNode, key: string): TNode | null {
  if (node.key === key) return node;
  for (const c of node.children) {
    const found = findNode(c, key);
    if (found) return found;
  }
  return null;
}

/** The keys of every node above a place in the pack, to open the tree down to it. */
function ancestorKeys(path: Path): string[] {
  return ["", ...path.map((_, i) => pathKey(path.slice(0, i + 1)))];
}

function PackTree({ tree }: { tree: TNode }) {
  return (
    <div className="pe-tree-scroll">
      <ul className="tt">
        <TreeNode node={tree} />
      </ul>
    </div>
  );
}

function TreeNode({ node }: { node: TNode }) {
  const { expanded, toggle, selected, select, concepts, problemPaths } = useEditor();
  const open = expanded.has(node.key);
  const color = topicVar(concepts.get(node.concept ?? "")?.color);
  const mine = (p: string) => (node.key === "" ? true : p === node.key || p.startsWith(node.key + ".") || p.startsWith(node.key + "["));
  const bad = problemPaths.filter(mine).length;
  return (
    <li style={color ? { ["--branch" as string]: color } : undefined}>
      <div className={`tn tn-${node.kind}${selected === node.key ? " selected" : ""}${bad ? " bad" : ""}`} id={`pe-node-${node.key || "pack"}`}>
        <button
          className="tn-body"
          onClick={() => select(node.key)}
          title={[node.kind === "item" ? `${node.type}: ${node.label}` : node.label, node.kind === "item" && node.concept ? concepts.get(node.concept)?.name : ""].filter(Boolean).join(" · ")}
        >
          {color && <span className="tn-dot" />}
          {node.kind === "pack" && <span className="tn-type">pack</span>}
          <span className="tn-label">{node.label}</span>
          {bad > 0 && <span className="tn-bad" title={`${bad} problem${bad === 1 ? "" : "s"}`}>!</span>}
        </button>
        {node.children.length > 0 && (
          <button
            className={`tn-toggle${open ? " open" : ""}`}
            onClick={() => toggle(node.key)}
            aria-expanded={open}
            title={open ? "Collapse" : `Expand (${node.children.length})`}
            aria-label={open ? `Collapse ${node.label}` : `Expand ${node.label}`}
          >
            {open ? "−" : node.children.length}
          </button>
        )}
      </div>
      {open && node.children.length > 0 && (
        <ul>
          {node.children.map((c) => (
            <TreeNode key={c.key} node={c} />
          ))}
        </ul>
      )}
    </li>
  );
}

// --------------------------------------------------------------------------- the selected node

/** A trash can: the button that deletes (✕ only ever closes). */
function TrashIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden style={{ verticalAlign: "-2px" }}>
      <path d="M2.5 4.5h11M6.5 4.5V3a1 1 0 0 1 1-1h1a1 1 0 0 1 1 1v1.5M4 4.5l.7 8.6a1 1 0 0 0 1 .9h4.6a1 1 0 0 0 1-.9l.7-8.6M6.8 7v4.5M9.2 7v4.5" />
    </svg>
  );
}

function NodePanel({ node }: { node: TNode | null }) {
  const { root, set, facts, openFact, problemsAt, pack, envelope, select, expand } = useEditor();
  if (!node) {
    return (
      <aside className="pe-panel">
        <p className="pe-hint small-text">Click a node to see and edit it. Click a number to open its branches.</p>
      </aside>
    );
  }
  const obj = isObj(node.value) ? node.value : null;
  const nested = obj ? new Set(nestedKeys(obj, orderedKeys(obj, node.schema), node.schema, root)) : new Set<string>();
  const fields = obj ? orderedKeys(obj, node.schema).filter((k) => !nested.has(k) && !(node.kind === "pack" && envelope.has(k))) : [];
  const own = fields.flatMap((k) => problemsAt.get(node.key ? `${node.key}.${k}` : k) ?? []).concat(node.key ? problemsAt.get(node.key) ?? [] : []);
  const listPath = node.path.slice(0, -1);

  function move(by: number) {
    const list = (getIn(pack, listPath) as Json[]).slice();
    const [moved] = list.splice(node!.index!, 1);
    list.splice(node!.index! + by, 0, moved);
    set(listPath, list);
    select(pathKey([...listPath, node!.index! + by]));
  }

  function duplicate() {
    const list = (getIn(pack, listPath) as Obj[]).slice();
    const copy = structuredClone(node!.value) as Obj;
    if (typeof copy.id === "string") copy.id = uniqueId(copy.id, new Set(list.map((x) => String(x.id ?? ""))));
    list.splice(node!.index! + 1, 0, copy);
    set(listPath, list);
    select(pathKey([...listPath, node!.index! + 1]));
  }

  function remove() {
    set(node!.path, undefined);
    select(null);
  }

  function add(l: TNode["lists"][number]) {
    const itemSchema = resolve(l.schema?.items, root);
    let item: Obj;
    if (l.items.length) {
      item = structuredClone(l.items[l.items.length - 1]) as Obj;
      if (typeof item.id === "string") item.id = uniqueId(item.id, new Set(l.items.map((i) => String(i.id ?? ""))));
      if (typeof item.title === "string") item.title = `${item.title} (copy)`.slice(0, 40);
    } else {
      item = {};
      for (const k of itemSchema?.required ?? []) item[k] = defaultFor(resolve(propSchema(itemSchema, k), root));
    }
    const at = [...l.path, l.items.length];
    set(at, item);
    expand(ancestorKeys(at).slice(0, -1));
    select(pathKey(at));
  }

  const factId = openFact?.split("|")[0] || (obj && typeof obj.fact === "string" ? obj.fact : "");
  const fact = facts.get(factId);
  const factField = openFact ? openFact.split("|")[1] || undefined : obj && typeof obj.field === "string" ? obj.field : undefined;

  return (
    <aside className="pe-panel">
      <div className="pe-panel-head">
        <span className="tn-type">{node.kind === "list" ? "list" : node.type}</span>
        <strong>{node.label}</strong>
        <span className="pe-panel-tools">
          {node.kind === "item" && (
            <>
              <button className="pe-icon" onClick={() => move(-1)} disabled={node.index === 0} title="Move up" aria-label="Move up">
                ↑
              </button>
              <button className="pe-icon" onClick={() => move(1)} disabled={node.index === node.count! - 1} title="Move down" aria-label="Move down">
                ↓
              </button>
              <button className="pe-icon" onClick={duplicate} title="Duplicate" aria-label="Duplicate">
                ⧉
              </button>
              <button className="pe-icon danger" onClick={remove} title={`Delete this ${node.type} (Undo brings it back)`} aria-label={`Delete this ${node.type}`}>
                <TrashIcon />
              </button>
              <span className="pe-panel-sep" aria-hidden />
            </>
          )}
          <button className="pe-icon" onClick={() => select(null)} title="Close" aria-label="Close">
            ✕
          </button>
        </span>
      </div>
      {node.schema?.description && node.kind !== "item" && <p className="muted small-text pe-panel-desc">{node.schema.description}</p>}
      {own.length > 0 && (
        <ul className="pe-problems">
          {own.map((p, i) => (
            <li key={i}>{p}</li>
          ))}
        </ul>
      )}
      {fields.length > 0 && (
        <div className="pe-fields">
          {fields.map((k) => (
            <FieldRow
              key={k}
              name={k}
              path={[...node.path, k]}
              value={obj![k]}
              schema={resolve(propSchema(node.schema, k), root)}
              parent={obj!}
              optional={node.kind !== "pack" && !node.schema?.required?.includes(k)}
            />
          ))}
          {node.kind !== "pack" && <AddField item={obj!} path={node.path} schema={node.schema} />}
        </div>
      )}
      {node.lists.length > 0 && (
        <div className="pe-panel-adds">
          {node.lists.map((l) => (
            <button
              key={l.name}
              className="small ghost"
              onClick={() => add(l)}
              disabled={l.schema?.maxItems !== undefined && l.items.length >= l.schema.maxItems}
            >
              + Add {singular(humanize(l.name))}
            </button>
          ))}
        </div>
      )}
      {fact && <FactCard fact={fact} field={factField} />}
    </aside>
  );
}

// --------------------------------------------------------------------------- fields

function FieldRow({ name, path, value, schema, parent, optional }: { name: string; path: Path; value: Json; schema?: JsonSchema; parent: Obj; optional?: boolean }) {
  const { set, problemsAt } = useEditor();
  const bad = problemsAt.has(pathKey(path));
  return (
    <div className={`pe-field${bad ? " has-problem" : ""}`} title={schema?.description}>
      <span className="pe-field-name">
        {humanize(name)}
        {schema?.description && <span className="pe-info">ⓘ</span>}
      </span>
      <FieldInput name={name} path={path} value={value} schema={schema} parent={parent} />
      {optional && (
        <button
          className="pe-icon"
          onClick={(e) => {
            e.preventDefault();
            set(path, undefined);
          }}
          title={`Remove ${humanize(name)} (Undo brings it back)`}
          aria-label={`Remove ${humanize(name)}`}
        >
          <TrashIcon />
        </button>
      )}
    </div>
  );
}

function FieldInput({ name, path, value, schema, parent }: { name: string; path: Path; value: Json; schema?: JsonSchema; parent: Obj }) {
  const { set, pack, facts } = useEditor();
  const t = types(schema);

  if (isFactField(name, schema) && (typeof value === "string" || value === undefined)) {
    return <FactSelect value={(value as string) ?? ""} onChange={(v) => set(path, v)} />;
  }
  if (isFactList(name, schema) && Array.isArray(value)) {
    return <FactList path={path} value={value as string[]} field={typeof parent.field === "string" ? parent.field : undefined} />;
  }
  if (isConceptField(name, schema) && typeof value === "string") {
    return <ConceptSelect value={value} onChange={(v) => set(path, v)} />;
  }
  if (name === "field" && typeof parent.fact === "string" && facts.get(parent.fact)) {
    const options = Object.keys(facts.get(parent.fact)!.fields);
    return <Choice value={String(value ?? "")} options={options} onChange={(v) => set(path, v)} />;
  }
  if (schema?.enum && (typeof value === "string" || typeof value === "number")) {
    return <Choice value={String(value)} options={schema.enum.map(String)} onChange={(v) => set(path, typeof value === "number" ? Number(v) : v)} />;
  }
  if (Array.isArray(value) && schema?.items?.enum) {
    const options = schema.items.enum.map(String);
    return (
      <span className="pe-toggles">
        {options.map((o) => (
          <button
            key={o}
            className={`pe-toggle-chip${value.includes(o) ? " on" : ""}`}
            onClick={(e) => {
              e.preventDefault();
              set(path, value.includes(o) ? value.filter((x) => x !== o) : [...value, o]);
            }}
          >
            {o}
          </button>
        ))}
      </span>
    );
  }
  // A list of ids of the cards below this one (a level's `need`: its questions' ids).
  if (Array.isArray(value) && value.every((v) => typeof v === "string")) {
    const ids = Object.values(parent).flatMap((v) => (Array.isArray(v) ? v.filter(isObj).map((x) => x.id).filter((x): x is string => typeof x === "string") : []));
    if (ids.length) {
      return (
        <span className="pe-toggles">
          {ids.map((o) => (
            <button
              key={o}
              className={`pe-toggle-chip${value.includes(o) ? " on" : ""}`}
              onClick={(e) => {
                e.preventDefault();
                set(path, value.includes(o) ? value.filter((x) => x !== o) : [...value, o]);
              }}
            >
              {o}
            </button>
          ))}
        </span>
      );
    }
  }
  // An id of a card in a top-level list named after the field (a level's `route`: one of `routes`).
  if (typeof value === "string" && Array.isArray(pack[`${name}s`]) && (pack[`${name}s`] as Json[]).every(isObj)) {
    const ids = (pack[`${name}s`] as Obj[]).map((x) => String(x.id ?? "")).filter(Boolean);
    if (ids.length) return <Choice value={value} options={ids} onChange={(v) => set(path, v)} />;
  }
  if (Array.isArray(value) && value.every((v) => typeof v === "string")) {
    return <StringList path={path} value={value as string[]} suggest={name} />;
  }
  if (typeof value === "boolean" && t.length <= 1) {
    return <input type="checkbox" checked={value} onChange={(e) => set(path, e.target.checked)} />;
  }
  if (typeof value === "number" && (t.includes("integer") || t.includes("number") || !t.length) && !t.includes("boolean")) {
    return (
      <input
        type="number"
        className="pe-number"
        value={value}
        min={schema?.minimum}
        max={schema?.maximum}
        onChange={(e) => e.target.value !== "" && set(path, Number(e.target.value))}
      />
    );
  }
  if (typeof value === "string") return <TextInput path={path} value={value} suggest={name} />;
  return <JsonInput path={path} value={value} />;
}

function Choice({ value, options, onChange }: { value: string; options: string[]; onChange: (v: string) => void }) {
  const all = options.includes(value) ? options : [value, ...options];
  return (
    <select value={value} onChange={(e) => onChange(e.target.value)}>
      {all.map((o) => (
        <option key={o} value={o}>
          {o || "—"}
        </option>
      ))}
    </select>
  );
}

function TextInput({ path, value, suggest, wide }: { path: Path; value: string; suggest?: string; wide?: boolean }) {
  const { set, usedValues } = useEditor();
  const listId = suggest ? `pe-values-${suggest}` : undefined;
  return (
    <>
      <input className={wide ? "pe-text wide" : "pe-text"} value={value} list={listId} onChange={(e) => set(path, e.target.value)} />
      {listId && (
        <datalist id={listId}>
          {usedValues(suggest!).map((v) => (
            <option key={v} value={v} />
          ))}
        </datalist>
      )}
    </>
  );
}

function StringList({ path, value, suggest }: { path: Path; value: string[]; suggest: string }) {
  const { set, usedValues } = useEditor();
  const [text, setText] = useState("");
  const listId = `pe-list-${suggest}`;
  const add = () => {
    if (text.trim()) set(path, [...value, text.trim()]);
    setText("");
  };
  return (
    <span className="pe-toggles">
      {value.map((v, i) => (
        <span key={`${v}${i}`} className="pe-pill">
          {v}
          <button className="pe-icon" onClick={() => set(path, value.filter((_, j) => j !== i))} aria-label={`Remove ${v}`}>
            ✕
          </button>
        </span>
      ))}
      <input
        className="pe-text short"
        value={text}
        list={listId}
        placeholder="add…"
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), add())}
        onBlur={add}
      />
      <datalist id={listId}>
        {usedValues(suggest).map((v) => (
          <option key={v} value={v} />
        ))}
      </datalist>
    </span>
  );
}

/** Anything the editor has no input for (a value that is a number or `true`, say): its JSON. */
function JsonInput({ path, value }: { path: Path; value: Json }) {
  const { set } = useEditor();
  const [text, setText] = useState(JSON.stringify(value));
  const [bad, setBad] = useState(false);
  useEffect(() => setText(JSON.stringify(value)), [value]);
  return (
    <input
      className={`pe-text mono${bad ? " invalid" : ""}`}
      value={text}
      onChange={(e) => {
        setText(e.target.value);
        try {
          set(path, JSON.parse(e.target.value));
          setBad(false);
        } catch {
          setBad(true);
        }
      }}
    />
  );
}

function AddField({ item, path, schema }: { item: Obj; path: Path; schema?: JsonSchema }) {
  const { root, set } = useEditor();
  const absent = Object.entries(schema?.properties ?? {}).filter(([k, s]) => !(k in item) && !/^kept for older/i.test(resolve(s, root)?.description ?? ""));
  if (!absent.length) return null;
  return (
    <select
      className="pe-add-field"
      value=""
      onChange={(e) => {
        const k = e.target.value;
        if (k) set([...path, k], defaultFor(resolve(schema!.properties![k], root)));
      }}
    >
      <option value="">+ field…</option>
      {absent.map(([k, s]) => (
        <option key={k} value={k} title={resolve(s, root)?.description}>
          {humanize(k)}
        </option>
      ))}
    </select>
  );
}

// --------------------------------------------------------------------------- facts and concepts

function FactSelect({ value, onChange }: { value: string; onChange: (id: string) => void }) {
  const { conceptOrder, facts } = useEditor();
  const byConcept = new Map<string, TextbookFact[]>();
  for (const f of facts.values()) byConcept.set(f.concept, [...(byConcept.get(f.concept) ?? []), f]);
  return (
    <select className="pe-fact-select" value={value} onChange={(e) => onChange(e.target.value)}>
      {!facts.has(value) && <option value={value}>{value ? `unknown fact ${value}` : "— pick a fact —"}</option>}
      {conceptOrder
        .filter((c) => byConcept.has(c.id))
        .map((c) => (
          <optgroup key={c.id} label={c.name}>
            {byConcept.get(c.id)!.map((f) => (
              <option key={f.id} value={f.id}>
                {f.statement}
              </option>
            ))}
          </optgroup>
        ))}
    </select>
  );
}

function FactList({ path, value, field }: { path: Path; value: string[]; field?: string }) {
  const { set } = useEditor();
  return (
    <span className="pe-fact-list">
      {value.map((id, i) => (
        <span key={`${id}${i}`} className="pe-fact-item">
          <FactChip id={id} field={field} wrong />
          <button
            className="pe-icon"
            onClick={(e) => {
              e.preventDefault();
              set(path, value.filter((_, j) => j !== i));
            }}
            title="Remove"
            aria-label="Remove"
          >
            ✕
          </button>
        </span>
      ))}
      <FactSelect value="" onChange={(id) => id && set(path, [...value, id])} />
    </span>
  );
}

function ConceptSelect({ value, onChange }: { value: string; onChange: (id: string) => void }) {
  const { conceptOrder } = useEditor();
  return <Choice value={value} options={conceptOrder.map((c) => c.id)} onChange={onChange} />;
}

/** A textbook fact as a chip: the answer it gives (its `field`), colored by its concept. Click it for the book's words. */
function FactChip({ id, field, answer, wrong }: { id: string; field?: string; answer?: boolean; wrong?: boolean }) {
  const { facts, concepts, openFact, setOpenFact } = useEditor();
  const fact = facts.get(id);
  const open = openFact?.split("|")[0] === id;
  if (!fact) {
    return <span className="pe-fact missing">unknown fact {id}</span>;
  }
  const color = concepts.get(fact.concept)?.color;
  const value = field && field in fact.fields ? show(fact.fields[field]) : null;
  return (
      <button
        className={`pe-fact${wrong ? " wrong" : ""}${answer ? " answer" : ""}${open ? " open" : ""}`}
        style={{ ["--chip" as string]: topicVar(color) }}
        onClick={(e) => {
          e.preventDefault();
          e.stopPropagation();
          setOpenFact(open ? null : `${id}|${field ?? ""}`);
        }}
        title={fact.statement}
      >
        <span className="pe-fact-mark">{wrong ? "✗" : answer ? "✓" : "•"}</span>
        {value !== null ? (
          <>
            <span className="pe-fact-field">{humanize(field!)}</span> {value}
          </>
        ) : (
          fact.statement
        )}
      </button>
  );
}

function FactCard({ fact, field }: { fact: TextbookFact; field?: string }) {
  const { concepts, passages, setOpenFact } = useEditor();
  const passage = passages[fact.passage];
  const concept = concepts.get(fact.concept);
  const highlight = field ? show(fact.fields[field]) : "";
  const at = highlight ? fact.quote.toLowerCase().indexOf(highlight.toLowerCase()) : -1;
  return (
    <div className="pe-fact-card">
      <div className="pe-fact-card-head">
        <span className="pe-concept" style={{ ["--chip" as string]: topicVar(concept?.color) }}>
          {concept?.name ?? fact.concept}
        </span>
        <span className="tag facts">{kindLabel(fact.kind)}</span>
        <code>{fact.id}</code>
        <button className="pe-icon" onClick={() => setOpenFact(null)} aria-label="Close">
          ✕
        </button>
      </div>
      <p className="pe-fact-statement">{fact.statement}</p>
      <blockquote className="pe-quote">
        “{at >= 0 ? (
          <>
            {fact.quote.slice(0, at)}
            <mark>{fact.quote.slice(at, at + highlight.length)}</mark>
            {fact.quote.slice(at + highlight.length)}
          </>
        ) : (
          fact.quote
        )}”
      </blockquote>
      <div className="pe-fact-fields">
        {Object.entries(fact.fields).map(([k, v]) => (
          <span key={k} className={`pe-pill${k === field ? " answer" : ""}`}>
            <span className="muted">{humanize(k)}</span> {show(v)}
          </span>
        ))}
      </div>
      {passage && (
        <details className="pe-passage">
          <summary>
            {passage.heading_path.join(" › ") || "Introduction"} <code>{fact.passage}</code>
          </summary>
          <p className="pe-passage-text">{passage.text}</p>
        </details>
      )}
    </div>
  );
}

// --------------------------------------------------------------------------- JSON tab

function JsonView({ value, onChange }: { value: Obj; onChange: (v: Json) => void }) {
  const pretty = JSON.stringify(value, null, 2);
  const [text, setText] = useState(pretty);
  const [error, setError] = useState<string | null>(null);
  const editing = useRef(false);
  useEffect(() => {
    if (!editing.current) setText(pretty);
  }, [pretty]);
  return (
    <div className="pe-json">
      <p className="muted small-text">The pack's JSON, kept in step with the tree. Edit it here too: the tree follows once it parses.</p>
      {error && <p className="error small-text">{error}</p>}
      <textarea
        spellCheck={false}
        value={text}
        onFocus={() => (editing.current = true)}
        onBlur={() => {
          editing.current = false;
          if (!error) setText(pretty);
        }}
        onChange={(e) => {
          setText(e.target.value);
          try {
            const parsed = JSON.parse(e.target.value);
            if (!isObj(parsed)) throw new Error("The pack must be a JSON object.");
            setError(null);
            onChange(parsed);
          } catch (err) {
            setError(err instanceof Error ? err.message : String(err));
          }
        }}
      />
    </div>
  );
}
