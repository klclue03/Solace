import { useEffect, useState } from "react";
import { getSuggestions } from "../api";
import { Insight, ScoreBars, ScoreHero } from "../components/Scores";
import Suggestions from "../components/Suggestions";
import TrendChart from "../components/TrendChart";
import { capitalize, changesBetween, formatDate } from "../format";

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
          <TrendChart responses={responses} />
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
