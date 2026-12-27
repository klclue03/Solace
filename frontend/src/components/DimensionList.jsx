import { DIMENSIONS } from "../dimensions";
import DimensionArt from "./DimensionArt";
import "./DimensionList.css";

// The six dimensions with their short descriptions, each opening its page.
export default function DimensionList({ onOpen }) {
  return (
    <section className="card dimension-list">
      <div className="stack-tight">
        <h2>Six dimensions of wellbeing</h2>
        <p className="muted">
          What your check-ins measure, and ideas for each.
        </p>
      </div>
      <ul>
        {DIMENSIONS.map((d) => (
          <li key={d.id}>
            <button
              type="button"
              onClick={() => onOpen(d.id)}
              style={{ "--dim": `var(--dim-${d.id})` }}
            >
              <DimensionArt id={d.id} className="dimension-list-art" />
              <strong>{d.name}</strong>
              <span>{d.short}</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
