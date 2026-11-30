import { useEffect, useRef, useState, type CSSProperties } from "react";
import { api } from "../api";
import { ShareColumns, ShareLine, percent } from "../components/charts/Charts";
import type { DashboardChapters, DashboardSummary, DashboardTopic } from "../types";
import { ProblemBanner, useAction } from "./common";

const POLL_MS = 5000;

/**
 * /instructor/dashboard: how the class does, chapter by chapter (anonymous and class-level).
 * The most-missed topics with what to reteach, and whether play is improving accuracy.
 * While "Live" is on and the tab is visible it refreshes every few seconds, so a game played in
 * another tab shows up without a reload.
 */
export default function DashboardPage() {
  const [chapters, setChapters] = useState<DashboardChapters | null>(null);
  const [chapter, setChapter] = useState<number | null>(null);
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [previews, setPreviews] = useState(false);
  const [live, setLive] = useState(true);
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
    const timer = live ? window.setInterval(refresh, POLL_MS) : undefined;
    return () => {
      stop = true;
      window.clearInterval(timer);
    };
  }, [chapter, previews, live]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <section className="panel dashboard">
      <div className="panel-head">
        <h2>Dashboard</h2>
        <span className="muted">Anonymous, class-level results from the games students played</span>
      </div>
      <div className="dash-controls">
        <label>
          Chapter{" "}
          <select value={chapter ?? ""} onChange={(e) => setChapter(Number(e.target.value))} disabled={!chapters?.chapters.length}>
            {chapters?.chapters.map((c) => (
              <option key={c.number} value={c.number}>
                {c.number}. {c.title ?? "Chapter"} ({c.games} game{c.games === 1 ? "" : "s"})
              </option>
            ))}
          </select>
        </label>
        <label className="dash-check">
          <input type="checkbox" checked={previews} onChange={(e) => setPreviews(e.target.checked)} /> Include instructor previews
        </label>
        <label className="dash-check">
          <input type="checkbox" checked={live} onChange={(e) => setLive(e.target.checked)} /> Live
          <span className={`dash-live${live ? " on" : ""}`} aria-hidden />
        </label>
        {updated && <span className="muted small-text">Updated {updated.toLocaleTimeString()}</span>}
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
        {hidden > 0 && ` ${hidden} instructor preview game${hidden === 1 ? " is" : "s are"} hidden; turn on “Include instructor previews” to count them.`}
      </p>
      <p className="muted">
        For a demo, fill a separate database with a simulated class: <code>demo-class --reset</code>, then start the server with{" "}
        <code>GAME_AGENT_DB=data/demo.sqlite</code>.
      </p>
    </div>
  );
}

function ChapterView({ summary }: { summary: DashboardSummary }) {
  const { overview, improvement } = summary;
  return (
    <>
      {summary.previews_hidden > 0 && (
        <p className="muted small-text">
          {summary.previews_hidden} instructor preview game{summary.previews_hidden === 1 ? "" : "s"} in this chapter hidden.
        </p>
      )}
      <div className="dash-tiles">
        <Tile label="Practice sessions" definition={DEFINITIONS.sessions} value={String(overview.games)} note={overview.game_titles.join(", ")} />
        <Tile
          label="Questions answered"
          definition={DEFINITIONS.questions}
          value={String(overview.answers)}
          note={`${overview.sections} section${overview.sections === 1 ? "" : "s"}`}
        />
        <Tile label="Accuracy" definition={DEFINITIONS.accuracy} value={percent(overview.accuracy)} />
        <Tile label="Reasoning written" definition={DEFINITIONS.reasoning} value={percent(overview.reasoning)} end />
      </div>
      <p className="muted small-text">{percent(overview.mapped)} of answers could be matched to a topic.</p>

      <h3 className="dash-h">Class's most-missed topics</h3>
      <p className="muted small-text">
        Most-missed first. Topics with fewer than 5 answers are listed last, marked “low data”.
      </p>
      {summary.topics.length === 0 ? (
        <p className="muted">No answers in this chapter could be tied to a topic yet.</p>
      ) : (
        <ol className="dash-topics">
          {summary.topics.map((t) => (
            <TopicRow key={`${t.section}/${t.concept}`} topic={t} />
          ))}
        </ol>
      )}

      <h3 className="dash-h">Is play improving learning?</h3>
      <p className="muted small-text">
        These are patterns in play data, not a controlled study: students who keep playing may differ from those who stop.
      </p>
      <div className="dash-grid">
        <div className="dash-card">
          <h4>Accuracy with practice</h4>
          <p className="muted small-text">The nth answer on the same topic within a game.</p>
          <ShareLine
            label="Accuracy by answer number on a topic"
            unit="Answer"
            labelHead="Answer on the topic"
            points={improvement.curve.map((c) => ({ label: c.attempt, value: c.accuracy, n: c.answers }))}
          />
        </div>
        <div className="dash-card">
          <h4>Start of a game vs. its end</h4>
          <p className="muted small-text">Games with at least {improvement.halves.min_answers} answers, split into halves.</p>
          {improvement.halves.games === 0 ? (
            <p className="muted">No game has enough answers yet.</p>
          ) : (
            <div className="dash-halves">
              <div>
                <span className="dash-big">{percent(improvement.halves.first_half)}</span>
                <span className="muted">first half</span>
              </div>
              <span className="dash-arrow" aria-hidden>
                →
              </span>
              <div>
                <span className="dash-big">{percent(improvement.halves.second_half)}</span>
                <span className="muted">second half</span>
              </div>
              <p className="dash-halves-note">
                {percent(improvement.halves.improved)} of {improvement.halves.games} games improved, {percent(improvement.halves.worse)} got worse.
              </p>
            </div>
          )}
        </div>
        <div className="dash-card">
          <h4>First answers, week by week</h4>
          <p className="muted small-text">Each game's first answer on each topic, by the week it was played.</p>
          {improvement.weekly.length === 0 ? (
            <p className="muted">No answers yet.</p>
          ) : (
            <ShareColumns
              label="First-answer accuracy by week"
              unit="Week of"
              labelHead="Week of"
              points={improvement.weekly.map((w) => ({ label: shortDate(w.week), value: w.accuracy, n: w.answers }))}
            />
          )}
        </div>
      </div>

      <h3 className="dash-h">Sections</h3>
      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th>Section</th>
              <th>
                <Defined label="Games used" definition={DEFINITIONS.games} />
              </th>
              <th>
                <Defined label="Sessions" definition={DEFINITIONS.sectionSessions} />
              </th>
              <th>
                <Defined label="Questions answered" definition={DEFINITIONS.sectionQuestions} end />
              </th>
              <th>
                <Defined label="Accuracy" definition={DEFINITIONS.accuracy} end />
              </th>
            </tr>
          </thead>
          <tbody>
            {summary.sections.map((s) => (
              <tr key={s.section}>
                <td>
                  {s.section} {s.title}
                </td>
                <td>{s.games.join(", ")}</td>
                <td>{s.plays}</td>
                <td>{s.answers}</td>
                <td>{percent(s.accuracy)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

/** What each number means, shown when the instructor hovers over (or tabs to) its title. */
const DEFINITIONS = {
  sessions: "Times students started a game in this chapter, replays included. All students combined, all play so far.",
  questions: "Every graded answer, across all practice sessions.",
  accuracy: "The share of graded answers that were correct.",
  reasoning: "The share of answers that came with a written claim, evidence, and reasoning.",
  games: "The games students played for this section.",
  sectionSessions: "Times students started a game for this section, replays included.",
  sectionQuestions: "Every graded answer for this section.",
};

/** A title whose definition appears on hover or keyboard focus. */
function Defined({ label, definition, end }: { label: string; definition: string; end?: boolean }) {
  return (
    <span className={`dash-def${end ? " end" : ""}`} tabIndex={0} data-tip={definition}>
      {label}
      <span className="dash-sr">: {definition}</span>
    </span>
  );
}

function Tile({ label, definition, value, note, end }: { label: string; definition: string; value: string; note?: string; end?: boolean }) {
  return (
    <div className="dash-tile">
      <span className="dash-tile-label">
        <Defined label={label} definition={definition} end={end} />
      </span>
      <span className="dash-big">{value}</span>
      {note && <span className="muted small-text">{note}</span>}
    </div>
  );
}

function TopicRow({ topic: t }: { topic: DashboardTopic }) {
  return (
    <li className={`dash-topic${t.low_data ? " low" : ""}`} style={{ "--chip": t.color ? `var(--topic-${t.color})` : "var(--muted)" } as CSSProperties}>
      <div className="dash-topic-head">
        <span className="dash-chip" aria-hidden />
        <strong>{t.name}</strong>
        <span className="muted small-text">§{t.section}</span>
        {t.stuck && <span className="dash-flag stuck">⚠ Practice isn't fixing it</span>}
        {t.low_data && <span className="dash-flag">Low data</span>}
      </div>
      <div className="dash-meter" role="img" aria-label={`${percent(t.miss_rate)} of ${t.answers} answers missed`}>
        <div className="dash-meter-fill" style={{ width: `${Math.max(t.miss_rate * 100, t.miss_rate > 0 ? 1.5 : 0)}%` }} />
      </div>
      <div className="small-text">
        <strong>{percent(t.miss_rate)} missed</strong>
        <span className="muted">
          {" "}
          · {t.misses} of {t.answers} answers
          {t.late_accuracy !== null && ` · ${percent(t.late_accuracy)} right from the 3rd answer on`}
        </span>
      </div>
      <details className="dash-reteach">
        <summary>What to reteach</summary>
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
          <>
            <h5>
              The textbook says <span className="muted small-text">({t.passage.heading_path.join(" › ") || `§${t.section}`}, {t.passage.id})</span>
            </h5>
            <blockquote>{t.passage.text}</blockquote>
            <p className="muted small-text">OpenStax Biology 2e, CC BY-NC-SA 4.0.</p>
          </>
        )}
      </details>
    </li>
  );
}

function shortDate(iso: string): string {
  const d = new Date(`${iso}T00:00:00`);
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}
