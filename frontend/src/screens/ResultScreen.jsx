import { Insight, ScoreBars, ScoreHero } from "../components/Scores";
import SupportMessage from "../components/SupportMessage";

export default function ResultScreen({ result, onViewHistory, onNewCheckIn }) {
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
          <ScoreBars subscores={result.subscores} rest={result.rest} />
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
    </section>
  );
}
