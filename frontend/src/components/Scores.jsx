import { useId } from "react";
import { capitalize, moodFor } from "../format";
import "./Scores.css";

function Arrow({ up }) {
  return (
    <svg className="badge-arrow" viewBox="0 0 16 16" aria-hidden="true">
      <path d={up ? "M4 12 L12 4 M6 4 H12 V10" : "M4 4 L12 12 M12 6 V12 H6"} />
    </svg>
  );
}

function ChangeBadge({ value }) {
  if (value == null) return null;
  const rounded = Math.round(value);
  if (rounded === 0) {
    return <span className="badge neutral">No change since last check-in</span>;
  }
  const up = rounded > 0;
  return (
    <span className={up ? "badge up" : "badge neutral"}>
      <Arrow up={up} />
      {up ? "+" : "−"}
      {Math.abs(rounded)} since last check-in
    </span>
  );
}

const RADIUS = 68;
const CIRCUMFERENCE = 2 * Math.PI * RADIUS;

function ScoreRing({ value }) {
  const id = useId();
  const clamped = Math.max(0, Math.min(100, value));
  const angle = ((clamped / 100) * 360 - 90) * (Math.PI / 180);
  const tip = {
    x: 80 + RADIUS * Math.cos(angle),
    y: 80 + RADIUS * Math.sin(angle),
  };

  return (
    <div className="score-ring">
      <svg viewBox="0 0 160 160" aria-hidden="true">
        <defs>
          <linearGradient id={`${id}-arc`} x1="1" y1="0" x2="0" y2="1">
            <stop offset="0" style={{ stopColor: "var(--brand)" }} />
            <stop offset="1" style={{ stopColor: "var(--coral)" }} />
          </linearGradient>
        </defs>
        <circle cx="80" cy="80" r={RADIUS} className="ring-track" />
        <circle
          cx="80"
          cy="80"
          r={RADIUS}
          className="ring-arc"
          stroke={`url(#${id}-arc)`}
          strokeDasharray={CIRCUMFERENCE}
          style={{
            "--full": CIRCUMFERENCE,
            strokeDashoffset: CIRCUMFERENCE * (1 - clamped / 100),
          }}
          transform="rotate(-90 80 80)"
        />
        {clamped > 2 && (
          <circle className="ring-knob" cx={tip.x} cy={tip.y} r="5.5" />
        )}
      </svg>
      <div className="ring-center">
        <span className="score-number">{Math.round(value)}</span>
        <span className="score-outof">out of 100</span>
      </div>
    </div>
  );
}

export function ScoreHero({ overall, change, note }) {
  return (
    <div className={change == null ? "score-hero solo" : "score-hero"}>
      <ScoreRing value={overall} />
      <div className="score-copy">
        <p className="score-kicker">Your well-being score</p>
        <p className="score-mood">{moodFor(overall)}</p>
        {note && <p className="score-note">{note}</p>}
      </div>
      {change != null && (
        <div className="score-change">
          <ChangeBadge value={change} />
        </div>
      )}
    </div>
  );
}

export function ScoreBars({ subscores, rest, onOpen }) {
  const rows = [...Object.entries(subscores), ["rest", rest]];
  return (
    <ul className="score-bars">
      {rows.map(([dimension, value]) => (
        <li
          key={dimension}
          style={{ "--bar": `var(--dim-${dimension}, var(--brand))` }}
        >
          {onOpen ? (
            <button
              type="button"
              className="score-name"
              onClick={() => onOpen(dimension)}
              title={`About ${capitalize(dimension)}`}
            >
              {capitalize(dimension)}
            </button>
          ) : (
            <span className="score-name">{capitalize(dimension)}</span>
          )}
          <span
            className="score-track"
            role="meter"
            aria-label={capitalize(dimension)}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={Math.round(value)}
          >
            <span
              className="score-fill"
              style={{ width: `${Math.max(2, Math.min(100, value))}%` }}
            />
          </span>
          <span className="score-value">{Math.round(value)}</span>
        </li>
      ))}
    </ul>
  );
}

export function Insight({ changes }) {
  if (!changes) return null;
  const candidates = [
    ...Object.entries(changes.subscores),
    ["rest", changes.rest],
  ];
  const [dimension, delta] = candidates.reduce((best, current) =>
    Math.abs(current[1]) > Math.abs(best[1]) ? current : best,
  );
  const points = Math.round(Math.abs(delta));
  if (points < 1) return null;
  return (
    <p className="insight">
      {capitalize(dimension)} is {delta > 0 ? "up" : "down"} {points} point
      {points === 1 ? "" : "s"} since your last check-in
    </p>
  );
}
