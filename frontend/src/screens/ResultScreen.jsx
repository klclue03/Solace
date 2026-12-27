import { useEffect, useState } from "react";
import { personalizeSuggestions } from "../api";
import { Insight, ScoreBars, ScoreHero } from "../components/Scores";
import Suggestions from "../components/Suggestions";
import SupportMessage from "../components/SupportMessage";

const requests = new Map();

function personalizeOnce(id, journalEntries) {
  if (!requests.has(id)) {
    requests.set(id, personalizeSuggestions(id, journalEntries));
  }
  return requests.get(id);
}

function usePersonalized(result, journalEntries) {
  const [state, setState] = useState({
    id: null,
    source: "library",
    items: null,
  });
  const wanted = result.ai_personalize && result.id != null;

  useEffect(() => {
    if (!wanted) return;
    let cancelled = false;
    personalizeOnce(result.id, journalEntries)
      .then((data) => !cancelled && setState({ id: result.id, ...data }))
      .catch(
        () =>
          !cancelled &&
          setState({ id: result.id, source: "library", items: null }),
      );
    return () => {
      cancelled = true;
    };
  }, [wanted, result.id, journalEntries]);

  const done = state.id === result.id;
  return {
    items: (done && state.items) || result.suggestions,
    source: done ? state.source : "library",
    personalizing: wanted && !done,
  };
}

export default function ResultScreen({
  result,
  journalEntries = null,
  onViewHistory,
  onNewCheckIn,
  onOpenDimension,
}) {
  const suggestions = usePersonalized(result, journalEntries);
  const note = `Higher than ${Math.round(result.overall)}% of people in our reference data`;

  return (
    <section className="screen">
      <SupportMessage support={result.support} />
      <div className="card">
        <p className="eyebrow">Check-in saved</p>
        <ScoreHero
          overall={result.overall}
          change={result.changes?.overall}
          note={note}
        />
        <div className="inset">
          <ScoreBars
            subscores={result.subscores}
            rest={result.rest}
            onOpen={onOpenDimension}
          />
        </div>
        <Insight changes={result.changes} />
        <div className="button-pair">
          <button type="button" className="primary" onClick={onViewHistory}>
            View my progress
          </button>
          <button type="button" className="secondary" onClick={onNewCheckIn}>
            New check-in
          </button>
        </div>
      </div>
      <Suggestions
        items={suggestions.items}
        source={suggestions.source}
        personalizing={suggestions.personalizing}
      />
    </section>
  );
}
