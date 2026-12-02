import { useEffect, useRef, useState, type CSSProperties } from "react";
import { api } from "../api";
import { ShareLine, percent } from "../components/charts/Charts";
import type { DashboardChapters, DashboardSummary, DashboardTopic, TopicStatus } from "../types";
import { ProblemBanner, useAction } from "./common";

const POLL_MS = 5000;

/**
 * /instructor/dashboard: how the class does, chapter by chapter (anonymous and class-level).
 * One line on what to reteach, two numbers, and the chapter's topics sorted by need, each opening
 * to its most common wrong answers, its learning curve, and what the textbook says. It refreshes
 * every few seconds while the tab is visible, so a game played in another tab shows up without a reload.
 */
export default function DashboardPage() {
  const [chapters, setChapters] = useState<DashboardChapters | null>(null);
  const [chapter, setChapter] = useState<number | null>(null);
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [previews, setPreviews] = useState(false);
  const [updated, setUpdated] = useState<Date | null>(null);
  const [, problem, load] = useAction();
  const latest = useRef<string>("");

  useEffect(() => {
    let stop = false;
    latest.current = "";
    async function refresh() {
      if (document.visibilityState === "hidden") return;
      await load(async () => {
        const list = await api.instructor.dashboardChapters(previews);
        if (stop) return;
        const numbers = list.chapters.map((c) => c.number);
        const pick = chapter !== null && numbers.includes(chapter) ? chapter : (numbers[0] ?? null);
        const key = `${list.latest}|${pick}|${previews}`;
        setUpdated(new Date());
        if (key === latest.current) return; // nothing new was logged
        setChapters(list);
        if (pick !== chapter) setChapter(pick);
        const data = pick === null ? null : await api.instructor.dashboard(pick, previews);
        if (stop) return;
        latest.current = key;
        setSummary(data);
      });
    }
    refresh();
    const timer = window.setInterval(refresh, POLL_MS);
    return () => {
      stop = true;
      window.clearInterval(timer);
    };
  }, [chapter, previews]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <section className="panel dashboard">
      <div className="panel-head">
        <h2>Dashboard</h2>
        {updated && <span className="muted small-text">Updated {updated.toLocaleTimeString()}</span>}
      </div>
      <div className="dash-controls">
        <label>
          Chapter{" "}
          <select value={chapter ?? ""} onChange={(e) => setChapter(Number(e.target.value))} disabled={!chapters?.chapters.length}>
            {chapters?.chapters.map((c) => (
              <option key={c.number} value={c.number}>
                {c.number}. {c.title ?? "Chapter"}
              </option>
            ))}
          </select>
        </label>
        <details className="dash-options">
          <summary>Options</summary>
          <label className="dash-check">
            <input type="checkbox" checked={previews} onChange={(e) => setPreviews(e.target.checked)} /> Include instructor previews
          </label>
        </details>
      </div>
      <ProblemBanner problem={problem} />
      {!chapters ? (
        <div className="spinner" />
      ) : chapters.chapters.length === 0 ? (
        <Empty hidden={chapters.previews_hidden} />
      ) : !summary ? (
        <div className="spinner" />
      ) : (
        <ChapterView summary={summary} />
      )}
    </section>
  );
}

function Empty({ hidden }: { hidden: number }) {
  return (
    <div className="dash-empty">
      <p>No graded answers yet.</p>
      <p className="muted">
        The dashboard fills as students play approved games from the game picker.
        {hidden > 0 && ` ${hidden} instructor preview game${hidden === 1 ? " is" : "s are"} hidden; turn on “Include instructor previews” under Options to count them.`}
      </p>
      <p className="muted">
        For a demo, fill a separate database with a simulated class (<code>demo-class --reset</code>) and start the demo server (
        <code>python -m server.demo</code>).
      </p>
    </div>
  );
}

const STATUS: Record<TopicStatus, { label: string; icon: string }> = {
  reteach: { label: "Needs reteaching", icon: "!" },
  developing: { label: "Developing", icon: "◐" },
  mastered: { label: "Mastered", icon: "✓" },
  not_enough: { label: "Not enough data yet", icon: "…" },
};

/** What each number means, shown when the instructor hovers over (or tabs to) its title. */
const DEFINITIONS = {
  sessions: "Times students started a game in this chapter, replays included. All students combined, all play so far.",
  accuracy: "The share of graded answers that were correct.",
};

function ChapterView({ summary }: { summary: DashboardSummary }) {
  const { overview, topics, mastery_rule: rule } = summary;
  const bySection = summary.sections.map((s) => ({ ...s, topics: topics.filter((t) => t.section === s.section) })).filter((s) => s.topics.length);
  const grouped = bySection.length > 1;
  return (
    <>
      <p className="dash-scope muted small-text">
        Chapter {summary.chapter.number} · whole class, combined · all play so far
      </p>
      <p className="dash-takeaway">{takeaway(topics)}</p>

      <div className="dash-tiles">
        <Tile label="Practice sessions" definition={DEFINITIONS.sessions} value={String(overview.sessions)} />
        <Tile label="Accuracy" definition={DEFINITIONS.accuracy} value={percent(overview.accuracy)} end />
      </div>

      <h3 className="dash-h">Topics</h3>
      <p className="muted small-text">
        Most in need first. <Defined label="Mastery" definition={masteryDefinition(rule)} /> is the share of sessions that ended a topic with its last{" "}
        {rule.last} answers right.
      </p>
      {topics.length === 0 ? (
        <p className="muted">No answers in this chapter could be tied to a topic yet.</p>
      ) : (
        bySection.map((s) => (
          <div key={s.section}>
            {grouped && (
              <h4 className="dash-section">
                {s.section} {s.title}
              </h4>
            )}
            <ol className="dash-topics">
              {s.topics.map((t) => (
                <TopicRow key={`${t.section}/${t.concept}`} topic={t} />
              ))}
            </ol>
          </div>
        ))
      )}

      <p className="muted small-text dash-foot">
        {percent(overview.mapped)} of answers could be matched to a topic.
        {summary.previews_hidden > 0 &&
          ` ${summary.previews_hidden} instructor preview game${summary.previews_hidden === 1 ? "" : "s"} hidden (see Options).`}
      </p>
    </>
  );
}

function takeaway(topics: DashboardTopic[]): string {
  const reteach = topics.filter((t) => t.status === "reteach").map((t) => t.name);
  if (reteach.length) {
    const named = reteach.length > 3 ? [...reteach.slice(0, 3), `${reteach.length - 3} more`] : reteach;
    return `Reteach first: ${listOf(named)}.`;
  }
  const developing = topics.filter((t) => t.status === "developing").map((t) => t.name);
  if (developing.length) return `Nothing needs reteaching. Still developing: ${listOf(developing.slice(0, 3))}.`;
  if (topics.some((t) => t.status === "mastered")) return "Every topic with enough data is mastered.";
  return "Not enough play yet to say which topics need reteaching.";
}

function listOf(names: string[]): string {
  return names.length < 2 ? names.join("") : `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
}

function masteryDefinition(rule: DashboardSummary["mastery_rule"]): string {
  return (
    `A session has mastered a topic when its last ${rule.last} answers on it (or all of them, if it answered fewer) were right. ` +
    `Mastered: at least ${Math.round(rule.mastered_at * 100)}% of sessions. Developing: ${Math.round(rule.developing_at * 100)}% or more. ` +
    `A topic needs ${rule.min_sessions} sessions before it gets a status.`
  );
}

/** A title whose definition appears on hover or keyboard focus. */
function Defined({ label, definition, end }: { label: string; definition: string; end?: boolean }) {
  return (
    <span className={`dash-def${end ? " end" : ""}`} tabIndex={0} data-tip={definition}>
      {label}
      <span className="dash-sr">: {definition}</span>
    </span>
  );
}

function Tile({ label, definition, value, end }: { label: string; definition: string; value: string; end?: boolean }) {
  return (
    <div className="dash-tile">
      <span className="dash-tile-label">
        <Defined label={label} definition={definition} end={end} />
      </span>
      <span className="dash-big">{value}</span>
    </div>
  );
}

function TopicRow({ topic: t }: { topic: DashboardTopic }) {
  const status = STATUS[t.status];
  return (
    <li className="dash-topic" style={{ "--chip": t.color ? `var(--topic-${t.color})` : "var(--muted)" } as CSSProperties}>
      <div className="dash-topic-head">
        <span className="dash-chip" aria-hidden />
        <strong>{t.name}</strong>
        <span className="muted small-text">§{t.section}</span>
        <span className={`dash-status ${t.status}`}>
          <span aria-hidden>{status.icon}</span> {status.label}
        </span>
      </div>
      <div className="small-text">
        <strong>{t.mastery === null ? "–" : `${percent(t.mastery)} mastered`}</strong>
        <span className="muted">
          {" "}
          · {t.sessions} session{t.sessions === 1 ? "" : "s"} · {percent(t.accuracy)} of {t.answers} answers right
        </span>
      </div>
      <details className="dash-reteach">
        <summary>Details</summary>
        <div className="dash-detail-grid">
          {t.calculated ? (
            <Tries tries={t.tries} />
          ) : (
            <WrongAnswers wrong={t.wrong_answers} />
          )}
          <div>
            <h5>Learning curve</h5>
            <p className="muted small-text">How often students got it right on each try. A rising line means practice is helping.</p>
            <ShareLine
              label={`Share right by answer number for ${t.name}`}
              unit="Answer"
              labelHead="Answer on the topic"
              xTitle="Answer number on this topic"
              yTitle="Answers right (%)"
              points={t.curve.map((c) => ({ label: c.attempt, value: c.accuracy, n: c.answers }))}
            />
          </div>
        </div>
        {t.objectives.length > 0 && (
          <>
            <h5>Learning objectives</h5>
            <ul>
              {t.objectives.map((o) => (
                <li key={o}>{o}</li>
              ))}
            </ul>
          </>
        )}
        {t.passage && (
          <details className="dash-passage">
            <summary>
              The textbook says <span className="muted small-text">({t.passage.heading_path.join(" › ") || `§${t.section}`}, {t.passage.id})</span>
            </summary>
            <blockquote>{t.passage.text}</blockquote>
            <p className="muted small-text">OpenStax Biology 2e, CC BY-NC-SA 4.0.</p>
          </details>
        )}
      </details>
    </li>
  );
}

/** For a topic answered from textbook facts: its most common wrong answers, with their questions. */
function WrongAnswers({ wrong }: { wrong: DashboardTopic["wrong_answers"] }) {
  return (
    <div>
      <h5>Most common wrong answers</h5>
      {wrong.length === 0 ? (
        <p className="muted small-text">No wrong answers recorded.</p>
      ) : (
        <ol className="dash-wrong">
          {wrong.map((w) => (
            <li key={`${w.question}|${w.answer}`}>
              {w.question && (
                <span className="dash-wrong-q">
                  {w.asked ? "Q: " : "Tests: "}
                  {w.question}
                </span>
              )}
              <span>
                <Defined label="Students answered" definition={`${percent(w.share)} of wrong answers`} />{" "}
                <span className="dash-wrong-answer">“{w.answer}”</span>
              </span>
              {w.expected && <span className="dash-wrong-right">Right answer: {w.expected}</span>}
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

/** For a calculated topic: how many tries sessions took to get it right the first time. */
function Tries({ tries }: { tries: DashboardTopic["tries"] }) {
  const count = (n: number) => `${n} session${n === 1 ? "" : "s"}`;
  return (
    <div>
      <h5>
        <Defined
          label="Tries to first right answer"
          definition="How many answers a session took to get this topic right the first time: the median over the sessions that did."
        />
      </h5>
      {tries.median === null ? (
        <p className="dash-tries-none">No session has got it right yet.</p>
      ) : (
        <p>
          <span className="dash-big">{Number.isInteger(tries.median) ? tries.median : tries.median.toFixed(1)}</span>{" "}
          <span className="muted small-text">median, over {count(tries.sessions)}</span>
        </p>
      )}
      {tries.never_right > 0 && <p className="muted small-text">{count(tries.never_right)} never got it right.</p>}
    </div>
  );
}
