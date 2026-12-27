import DimensionArt from "../components/DimensionArt";
import { DIMENSIONS, dimensionById } from "../dimensions";
import "./DimensionScreen.css";

function About({ parts }) {
  return (
    <p className="dimension-about">
      {parts.map((part, i) =>
        typeof part === "string" ? (
          part
        ) : (
          <strong key={i}>{part.strong}</strong>
        ),
      )}
    </p>
  );
}

export default function DimensionScreen({ id, onOpen, onBack, backLabel }) {
  const dimension = dimensionById(id) ?? DIMENSIONS[0];
  const index = DIMENSIONS.indexOf(dimension);
  const previous =
    DIMENSIONS[(index + DIMENSIONS.length - 1) % DIMENSIONS.length];
  const next = DIMENSIONS[(index + 1) % DIMENSIONS.length];

  return (
    <section
      className="screen dimension-screen"
      style={{ "--dim": `var(--dim-${dimension.id})` }}
    >
      <header>
        <button type="button" className="link back" onClick={onBack}>
          ← {backLabel}
        </button>
        <div className="dimension-hero">
          <div className="dimension-title">
            <h1>
              {dimension.name}
              <svg
                className="dimension-swash"
                viewBox="0 0 200 16"
                preserveAspectRatio="none"
                aria-hidden="true"
              >
                <path d="M3 11C40 4 80 3 118 6s56 5 79-1" />
              </svg>
            </h1>
            <p className="dimension-summary">{dimension.summary}</p>
          </div>
          <DimensionArt id={dimension.id} className="dimension-hero-art" />
        </div>
        <About parts={dimension.about} />
      </header>

      <div className="card dimension-card">
        <section>
          <h2>Why it matters</h2>
          <ul className="dimension-points">
            {dimension.why.map((point) => (
              <li key={point.title}>
                <p>
                  <strong>{point.title}</strong> {point.text}
                </p>
                {point.source && (
                  <span className="dimension-source">{point.source}</span>
                )}
              </li>
            ))}
          </ul>
        </section>

        <section>
          <h2>Things to try</h2>
          <ul className="dimension-tries">
            {dimension.try.map((idea) => (
              <li key={idea.title}>
                <strong>{idea.title}</strong> {idea.text}
              </li>
            ))}
          </ul>
        </section>

        <section>
          <h2>Ask yourself</h2>
          <ul className="dimension-ask">
            {dimension.ask.map((question) => (
              <li key={question}>{question}</li>
            ))}
          </ul>
        </section>

        <aside className="dimension-keep">
          <h2>Keep in mind</h2>
          <p>{dimension.keep}</p>
        </aside>
      </div>

      <nav className="dimension-nav" aria-label="Other dimensions">
        {[
          ["Previous", previous],
          ["Next", next],
        ].map(([label, other]) => (
          <button
            key={label}
            type="button"
            className={`dimension-next ${label.toLowerCase()}`}
            style={{ "--dim": `var(--dim-${other.id})` }}
            onClick={() => onOpen(other.id)}
          >
            <DimensionArt id={other.id} className="dimension-next-art" />
            <span className="dimension-next-text">
              <span className="dimension-next-label">
                {label === "Previous" ? "← Previous" : "Next →"}
              </span>
              <strong>{other.name}</strong>
              <span className="dimension-next-summary">{other.summary}</span>
            </span>
          </button>
        ))}
      </nav>
    </section>
  );
}
