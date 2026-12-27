import { capitalize } from "../format";
import Gears from "./Gears";
import "./Suggestions.css";

function SuggestionItem({ item }) {
  return (
    <li
      className="suggestion"
      style={{ "--dot": `var(--dim-${item.dimension}, var(--brand))` }}
    >
      <div className="suggestion-head">
        <span className="suggestion-dot" aria-hidden="true" />
        <div>
          <h3>{item.title}</h3>
          <p className="suggestion-meta">
            {capitalize(item.dimension)} · {item.reason}
          </p>
        </div>
      </div>
      <p className="suggestion-step">
        <strong>Try this:</strong> {item.first_step}
      </p>
      <details className="suggestion-more">
        <summary>How to do it</summary>
        <ol>
          {item.steps.map((step) => (
            <li key={step}>{step}</li>
          ))}
        </ol>
        <p>{item.why_it_helps}</p>
        <p className="suggestion-source">Source: {item.source}</p>
      </details>
    </li>
  );
}

const INTRO = {
  ai: "Chosen and tailored by AI from Solace's research-based library, using your check-in. Small steps, not medical advice.",
  library:
    "Chosen from Solace's research-based library using your answers. Small steps, not medical advice.",
};

export default function Suggestions({
  items,
  source = "library",
  loading = false,
  personalizing = false,
}) {
  if (loading) {
    return (
      <div className="card">
        <h2>Ideas to try</h2>
        <p className="muted">Finding ideas for you…</p>
      </div>
    );
  }
  if (!items?.length) return null;

  return (
    <section className="card suggestions" aria-labelledby="suggestions-title">
      <div className="stack-tight">
        <div className="title-row">
          <h2 id="suggestions-title">Ideas to try</h2>
          {source === "ai" && <span className="tag">Personalised</span>}
        </div>
        <p className="muted">{INTRO[source] ?? INTRO.library}</p>
        <p className="personalizing" aria-live="polite">
          {personalizing && (
            <>
              <Gears />
              Personalising these ideas for you…
            </>
          )}
        </p>
      </div>
      <ul className="suggestion-list">
        {items.map((item) => (
          <SuggestionItem key={item.id} item={item} />
        ))}
      </ul>
    </section>
  );
}
