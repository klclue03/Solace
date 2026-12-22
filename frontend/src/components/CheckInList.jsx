import { useEffect, useState } from "react";
import { capitalize, changesBetween, formatDate, moodFor } from "../format";
import "./TrendChart.css";
import "./CheckInList.css";

const PAGE_SIZE = 5;
const FILTERS = [
  ["all", "All"],
  ["survey", "Surveys"],
  ["journal", "Journals"],
];

const monthKey = (iso) => {
  const date = new Date(iso);
  return `${date.getFullYear()}-${date.getMonth()}`;
};
const monthLabel = (iso) =>
  new Date(iso).toLocaleString(undefined, { month: "long", year: "numeric" });
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

// Splits newest-first check-ins into months, keeping each month's full count
// and average so a partly shown month still describes the whole month.
function byMonth(shown, all) {
  const totals = new Map();
  for (const r of all) {
    const key = monthKey(r.created_at);
    const t = totals.get(key) ?? { count: 0, sum: 0 };
    totals.set(key, { count: t.count + 1, sum: t.sum + r.overall });
  }
  const groups = [];
  for (const r of shown) {
    const key = monthKey(r.created_at);
    if (groups.at(-1)?.key !== key) {
      const t = totals.get(key);
      groups.push({
        key,
        label: monthLabel(r.created_at),
        count: t.count,
        average: Math.round(t.sum / t.count),
        items: [],
      });
    }
    groups.at(-1).items.push(r);
  }
  return groups;
}

function Delta({ value, suffix = "" }) {
  if (value == null) return null;
  const rounded = Math.round(value);
  const kind = rounded > 0 ? "up" : rounded < 0 ? "down" : "same";
  return (
    <span className={`checkin-delta ${kind}`}>
      {rounded === 0
        ? "No change"
        : `${rounded > 0 ? "▲" : "▼"} ${Math.abs(rounded)}`}
      {suffix}
    </span>
  );
}

function AreaTiles({ entry, changes }) {
  const areas = [...Object.entries(entry.subscores), ["rest", entry.rest]];
  const deltas = changes && { ...changes.subscores, rest: changes.rest };
  return (
    <ul className="checkin-areas">
      {areas.map(([dimension, value]) => (
        <li
          key={dimension}
          style={{ "--area": `var(--dim-${dimension}, var(--brand))` }}
        >
          <span className="checkin-area-name">{capitalize(dimension)}</span>
          <span className="checkin-area-value">{Math.round(value)}</span>
          <span
            className="checkin-area-track"
            role="meter"
            aria-label={capitalize(dimension)}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={Math.round(value)}
          >
            <span style={{ width: `${Math.max(3, Math.min(100, value))}%` }} />
          </span>
          {deltas && <Delta value={deltas[dimension]} />}
        </li>
      ))}
    </ul>
  );
}

const HIGHLIGHT_HEADINGS = {
  strength: "Going well",
  work_on: "Room to grow",
};

function SurveyHighlights({ highlights }) {
  return (
    <div className="checkin-highlights">
      {Object.entries(HIGHLIGHT_HEADINGS).map(([kind, heading]) => {
        const items = highlights.filter((h) => h.kind === kind);
        if (items.length === 0) return null;
        return (
          <section key={kind} className={`checkin-highlight-group ${kind}`}>
            <h4>{heading}</h4>
            <ul>
              {items.map((h) => (
                <li
                  key={h.item}
                  style={{
                    "--area": `var(--dim-${h.dimension}, var(--brand))`,
                  }}
                >
                  <span className="checkin-highlight-text">{h.text}</span>
                  <span className="checkin-highlight-area">
                    {capitalize(h.dimension)}
                  </span>
                </li>
              ))}
            </ul>
          </section>
        );
      })}
    </div>
  );
}

function JournalQuotes({ quotes }) {
  return (
    <section className="checkin-highlight-group quotes">
      <h4>In your words</h4>
      <ul>
        {quotes.map((quote) => (
          <li key={quote}>
            <span className="checkin-highlight-text">{quote}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

function CheckInDetails({ entry, previous, id }) {
  const changes = changesBetween(previous, entry);
  const quotes = entry.journal_quotes ?? [];
  const highlights = entry.highlights ?? [];
  return (
    <div className="checkin-details" id={id}>
      <div className="checkin-details-head">
        <span
          className="checkin-big-score"
          style={{ "--score": Math.max(0, Math.min(100, entry.overall)) }}
          aria-hidden="true"
        >
          {Math.round(entry.overall)}
        </span>
        <div>
          <p className="checkin-mood">{moodFor(entry.overall)}</p>
          {changes ? (
            <Delta
              value={changes.overall}
              suffix=" since the check-in before"
            />
          ) : (
            <span className="muted">Your first check-in</span>
          )}
        </div>
      </div>
      <AreaTiles entry={entry} changes={changes} />
      {highlights.length > 0 && <SurveyHighlights highlights={highlights} />}
      {quotes.length > 0 && <JournalQuotes quotes={quotes} />}
    </div>
  );
}

export default function CheckInList({
  responses,
  onDelete,
  deletingId,
  focus = null,
}) {
  const [filter, setFilter] = useState("all");
  const [page, setPage] = useState(0);
  const [openId, setOpenId] = useState(null);
  const [handledFocus, setHandledFocus] = useState(null);

  // Changes are measured against the check-in just before, of either type.
  const previousOf = new Map(
    responses.map((r, i) => [r.id, i > 0 ? responses[i - 1] : null]),
  );

  const newestFirst = [...responses].reverse();
  const counts = {
    all: responses.length,
    survey: responses.filter((r) => r.source === "survey").length,
    journal: responses.filter((r) => r.source === "journal").length,
  };
  const matching =
    filter === "all"
      ? newestFirst
      : newestFirst.filter((r) => r.source === filter);
  const pages = Math.max(1, Math.ceil(matching.length / PAGE_SIZE));
  // Deleting the last check-in on the last page would leave it empty.
  const current = Math.min(page, pages - 1);
  const first = current * PAGE_SIZE;
  const shown = matching.slice(first, first + PAGE_SIZE);
  const showFilters = counts.survey > 0 && counts.journal > 0;

  // A check-in picked on the chart: show the page it's on (clearing a filter
  // that hides it) and open it. Done while rendering so it shows at once.
  if (focus !== handledFocus) {
    setHandledFocus(focus);
    const target = focus && responses.find((r) => r.id === focus.id);
    if (target) {
      const keep = filter === "all" || filter === target.source;
      const list = keep ? matching : newestFirst;
      if (!keep) setFilter("all");
      setPage(Math.floor(list.indexOf(target) / PAGE_SIZE));
      setOpenId(target.id);
    }
  }

  useEffect(() => {
    if (!focus) return;
    const row = document.getElementById(`checkin-row-${focus.id}`);
    if (!row) return;
    const smooth = !window.matchMedia("(prefers-reduced-motion: reduce)")
      .matches;
    row.scrollIntoView({
      behavior: smooth ? "smooth" : "auto",
      block: "center",
    });
    row.querySelector(".checkin-row")?.focus({ preventScroll: true });
  }, [focus]);

  function choose(value) {
    setFilter(value);
    setPage(0);
  }

  return (
    <div className="checkins">
      {showFilters && (
        <div
          className="trend-ranges checkin-filters"
          role="group"
          aria-label="Show check-ins"
        >
          {FILTERS.map(([value, label]) => (
            <button
              key={value}
              type="button"
              className="trend-chip"
              aria-pressed={filter === value}
              onClick={() => choose(value)}
            >
              {label} <span className="checkin-count">{counts[value]}</span>
            </button>
          ))}
        </div>
      )}

      {byMonth(shown, matching).map((group) => (
        <section key={group.key} className="checkin-month">
          <h3>
            <span>{group.label}</span>
            <span className="muted">
              {plural(group.count, "check-in")} · avg {group.average}
            </span>
          </h3>
          <ul className="checkin-list">
            {group.items.map((r) => (
              <li
                // Remounting the focused row replays its highlight.
                key={focus?.id === r.id ? `${r.id}-${focus.count}` : r.id}
                id={`checkin-row-${r.id}`}
                className={[
                  openId === r.id ? "open" : "",
                  focus?.id === r.id ? "flash" : "",
                ].join(" ")}
              >
                <button
                  type="button"
                  className="checkin-row"
                  aria-expanded={openId === r.id}
                  aria-controls={`checkin-${r.id}`}
                  onClick={() => setOpenId((id) => (id === r.id ? null : r.id))}
                >
                  <span className="checkin-main">
                    <span className="checkin-date">
                      {formatDate(r.created_at)}
                    </span>
                    <span className="checkin-type">{capitalize(r.source)}</span>
                  </span>
                  <span className="checkin-score">{Math.round(r.overall)}</span>
                  <span className="checkin-chevron" aria-hidden="true" />
                </button>
                <button
                  type="button"
                  className="link danger"
                  disabled={deletingId !== null}
                  onClick={() => onDelete(r)}
                  aria-label={`Delete check-in from ${formatDate(r.created_at)}`}
                >
                  {deletingId === r.id ? "Deleting…" : "Delete"}
                </button>
                {openId === r.id && (
                  <CheckInDetails
                    entry={r}
                    previous={previousOf.get(r.id)}
                    id={`checkin-${r.id}`}
                  />
                )}
              </li>
            ))}
          </ul>
        </section>
      ))}

      {pages > 1 && (
        <nav className="checkin-pager" aria-label="Check-in pages">
          <button
            type="button"
            className="trend-chip icon"
            disabled={current === 0}
            onClick={() => setPage(current - 1)}
            aria-label="Newer check-ins"
          >
            ‹
          </button>
          <span className="muted" aria-live="polite">
            {first + 1}–{first + shown.length} of {matching.length}
          </span>
          <button
            type="button"
            className="trend-chip icon"
            disabled={current === pages - 1}
            onClick={() => setPage(current + 1)}
            aria-label="Older check-ins"
          >
            ›
          </button>
        </nav>
      )}
    </div>
  );
}
