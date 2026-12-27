import { useEffect, useState } from "react";
import { getSuggestions } from "../api";
import CheckInList from "../components/CheckInList";
import DailyQuote from "../components/DailyQuote";
import DimensionList from "../components/DimensionList";
import { Insight, ScoreBars, ScoreHero } from "../components/Scores";
import Suggestions from "../components/Suggestions";
import TrendChart from "../components/TrendChart";
import { changesBetween, formatDate } from "../format";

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
  onOpenDimension,
  deletingId = null,
  error = null,
}) {
  const latest = responses[responses.length - 1];
  const changes = changesBetween(responses[responses.length - 2], latest);
  const suggestions = useSuggestions(latest.id);
  // Counted, so picking the same check-in twice still jumps and highlights.
  const [focus, setFocus] = useState(null);

  return (
    <section className="screen">
      <DailyQuote />
      <div className="card">
        <ScoreHero overall={latest.overall} change={changes?.overall} />
        <div className="inset">
          <ScoreBars
            subscores={latest.subscores}
            rest={latest.rest}
            onOpen={onOpenDimension}
          />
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
          <TrendChart
            responses={responses}
            onOpenCheckIn={(id) =>
              setFocus((f) => ({ id, count: (f?.count ?? 0) + 1 }))
            }
          />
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
          focus={focus}
        />
        {error && <p className="status error">{error}</p>}
      </div>

      <DimensionList onOpen={onOpenDimension} />
    </section>
  );
}
