import { useEffect, useRef, useState } from "react";
import { getSuggestions } from "../api";
import { Insight, ScoreBars, ScoreHero } from "../components/Scores";
import Suggestions from "../components/Suggestions";
import { capitalize, changesBetween, formatDate } from "../format";

const HEIGHT = 220;
const MARGIN = { top: 12, right: 16, bottom: 44, left: 48 };
const SCORE_TICKS = [0, 25, 50, 75, 100];
const HOUR = 3_600_000;
const DAY = 24 * HOUR;

function tickLabel(time, span) {
  const date = new Date(time);
  if (span < DAY) {
    return date.toLocaleTimeString(undefined, {
      hour: "numeric",
      minute: "2-digit",
    });
  }
  const sameYear = new Date().getFullYear() === date.getFullYear();
  return date.toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    ...(sameYear ? {} : { year: "2-digit" }),
  });
}

function useWidth() {
  const ref = useRef(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const observer = new ResizeObserver(([entry]) =>
      setWidth(entry.contentRect.width),
    );
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, []);
  return [ref, width];
}

function Trend({ responses }) {
  const [ref, width] = useWidth();
  const times = responses.map((r) => new Date(r.created_at).getTime());
  const first = times[0];
  const span = times[times.length - 1] - first;
  const byTime = span >= HOUR;

  const plotW = Math.max(0, width - MARGIN.left - MARGIN.right);
  const plotH = HEIGHT - MARGIN.top - MARGIN.bottom;
  const x = (i) =>
    MARGIN.left +
    (byTime
      ? ((times[i] - first) / span) * plotW
      : (i / (responses.length - 1)) * plotW);
  const y = (value) => MARGIN.top + (1 - value / 100) * plotH;

  const maxLabels = Math.max(2, Math.floor(plotW / 80));
  const every = Math.ceil(responses.length / maxLabels);
  const labelled = responses
    .map((_, i) => i)
    .filter((i) => i % every === 0 || i === responses.length - 1)
    .filter((i, k, all) => k === all.length - 1 || x(all[k + 1]) - x(i) >= 70);
  const points = responses.map((r, i) => `${x(i)},${y(r.overall)}`).join(" ");

  return (
    <div ref={ref} className="trend-wrap">
      {width > 0 && (
        <svg
          className="trend"
          width={width}
          height={HEIGHT}
          role="img"
          aria-label={`Your well-being score over time, from ${Math.round(responses[0].overall)} to ${Math.round(responses[responses.length - 1].overall)}`}
        >
          {SCORE_TICKS.map((v) => (
            <g key={v}>
              <line
                x1={MARGIN.left}
                x2={MARGIN.left + plotW}
                y1={y(v)}
                y2={y(v)}
                className={v === 0 ? "trend-axis" : "trend-grid"}
              />
              <text
                x={MARGIN.left - 10}
                y={y(v)}
                className="trend-label"
                textAnchor="end"
                dominantBaseline="middle"
              >
                {v}
              </text>
            </g>
          ))}
          {labelled.map((i) => (
            <g key={responses[i].id}>
              <line
                x1={x(i)}
                x2={x(i)}
                y1={y(0)}
                y2={y(0) + 5}
                className="trend-axis"
              />
              <text
                x={x(i)}
                y={y(0) + 20}
                className="trend-label"
                textAnchor={
                  i === 0 && labelled.length > 1
                    ? "start"
                    : i === responses.length - 1
                      ? "end"
                      : "middle"
                }
              >
                {tickLabel(times[i], span)}
              </text>
            </g>
          ))}
          <text
            x={14}
            y={MARGIN.top + plotH / 2}
            className="trend-title"
            textAnchor="middle"
            transform={`rotate(-90 14 ${MARGIN.top + plotH / 2})`}
          >
            Score
          </text>
          <text
            x={MARGIN.left + plotW / 2}
            y={HEIGHT - 4}
            className="trend-title"
            textAnchor="middle"
          >
            {span < DAY ? "Time" : "Date"}
          </text>
          <polyline points={points} className="trend-line" />
          {responses.map((r, i) => (
            <circle
              key={r.id}
              cx={x(i)}
              cy={y(r.overall)}
              r={5}
              className="trend-dot"
            >
              <title>
                {formatDate(r.created_at)}: {Math.round(r.overall)}
              </title>
            </circle>
          ))}
        </svg>
      )}
    </div>
  );
}

function CheckInList({ responses, onDelete, deletingId }) {
  return (
    <ul className="checkin-list">
      {[...responses].reverse().map((r) => (
        <li key={r.id}>
          <div className="checkin-main">
            <span className="checkin-date">{formatDate(r.created_at)}</span>
            <span className="checkin-type">{capitalize(r.source)}</span>
          </div>
          <span className="checkin-score">{Math.round(r.overall)}</span>
          <button
            type="button"
            className="link danger"
            disabled={deletingId !== null}
            onClick={() => onDelete(r)}
            aria-label={`Delete check-in from ${formatDate(r.created_at)}`}
          >
            {deletingId === r.id ? "Deleting…" : "Delete"}
          </button>
        </li>
      ))}
    </ul>
  );
}

function useSuggestions(responseId) {
  const [state, setState] = useState({ id: null, items: null, source: null });
  useEffect(() => {
    let cancelled = false;
    getSuggestions(responseId)
      .then((data) => !cancelled && setState({ id: responseId, ...data }))
      .catch(
        () =>
          !cancelled && setState({ id: responseId, items: [], source: null }),
      );
    return () => {
      cancelled = true;
    };
  }, [responseId]);
  return {
    loading: state.id !== responseId,
    items: state.items,
    source: state.source,
  };
}

export default function HistoryScreen({
  responses,
  onStart,
  onDelete,
  deletingId = null,
  error = null,
}) {
  const latest = responses[responses.length - 1];
  const changes = changesBetween(responses[responses.length - 2], latest);
  const suggestions = useSuggestions(latest.id);

  return (
    <section className="screen">
      <div className="card">
        <ScoreHero overall={latest.overall} change={changes?.overall} />
        <div className="inset">
          <ScoreBars subscores={latest.subscores} rest={latest.rest} />
        </div>
        <Insight changes={changes} />
        <div className="button-pair">
          <button
            type="button"
            className="primary"
            onClick={() => onStart("survey")}
          >
            Start check-in
          </button>
          <button
            type="button"
            className="secondary"
            onClick={() => onStart("journal")}
          >
            Write a journal
          </button>
        </div>
      </div>

      <Suggestions
        items={suggestions.items}
        source={suggestions.source}
        loading={suggestions.loading}
      />

      {responses.length > 1 && (
        <div className="card">
          <h2>Over time</h2>
          <Trend responses={responses} />
        </div>
      )}

      <div className="card">
        <div className="card-heading">
          <h2>Check-ins</h2>
          <span className="muted">
            {responses.length} total · latest {formatDate(latest.created_at)}
          </span>
        </div>
        <CheckInList
          responses={responses}
          onDelete={onDelete}
          deletingId={deletingId}
        />
        {error && <p className="status error">{error}</p>}
      </div>
    </section>
  );
}
