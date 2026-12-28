import { useRef, useState } from "react";
import { DIMENSIONS } from "../dimensions";
import { isApp } from "../platform";
import DimensionArt from "./DimensionArt";
import "./DimensionList.css";

// A grid on the website; swipeable cards in the phone app.
export default function DimensionList({ onOpen, swipe = isApp }) {
  const row = useRef(null);
  const [shown, setShown] = useState(0);

  function onScroll() {
    const el = row.current;
    const card = el.firstElementChild;
    if (!card) return;
    const step =
      card.offsetWidth + parseFloat(getComputedStyle(el).columnGap || 0);
    setShown(Math.min(DIMENSIONS.length - 1, Math.round(el.scrollLeft / step)));
  }

  function scrollTo(index) {
    row.current.children[index]?.scrollIntoView({
      behavior: "smooth",
      block: "nearest",
      inline: "center",
    });
  }

  return (
    <section className={`card dimension-list${swipe ? " swipe" : ""}`}>
      <div className="stack-tight">
        <h2>Six dimensions of wellbeing</h2>
        <p className="muted">
          {swipe
            ? "What your check-ins measure. Swipe to see all six."
            : "What your check-ins measure, and ideas for each."}
        </p>
      </div>
      <ul ref={swipe ? row : undefined} onScroll={swipe ? onScroll : undefined}>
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
              {swipe && (
                <span className="dimension-list-more">Read more →</span>
              )}
            </button>
          </li>
        ))}
      </ul>
      {swipe && (
        <div className="dimension-dots" role="tablist" aria-label="Dimensions">
          {DIMENSIONS.map((d, i) => (
            <button
              key={d.id}
              type="button"
              role="tab"
              aria-selected={i === shown}
              aria-label={d.name}
              className={i === shown ? "active" : undefined}
              style={{ "--dim": `var(--dim-${d.id})` }}
              onClick={() => scrollTo(i)}
            />
          ))}
        </div>
      )}
    </section>
  );
}
