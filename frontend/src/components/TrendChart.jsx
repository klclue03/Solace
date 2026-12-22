import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { capitalize, formatDate } from "../format";
import "./TrendChart.css";

const HEIGHT = 240;
const MARGIN = { top: 16, right: 20, bottom: 44, left: 48 };
const SCORE_TICKS = [0, 25, 50, 75, 100];
const MINUTE = 60_000;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;
const MIN_WINDOW = 15 * MINUTE;
const MIN_GAP = 18;
const ZOOM_STEP = 2;
const INFO_GAP = 16;
const RANGES = [
  { label: "1W", ms: 7 * DAY },
  { label: "1M", ms: 30 * DAY },
  { label: "3M", ms: 91 * DAY },
  { label: "1Y", ms: 365 * DAY },
];
const STEPS = [
  { minutes: 5 },
  { minutes: 15 },
  { minutes: 30 },
  { hours: 1 },
  { hours: 3 },
  { hours: 6 },
  { hours: 12 },
  { days: 1 },
  { days: 2 },
  { days: 7 },
  { days: 14 },
  { months: 1 },
  { months: 3 },
  { months: 6 },
  { months: 12 },
];

const clamp = (value, low, high) => Math.min(high, Math.max(low, value));
const mean = (values) => values.reduce((a, b) => a + b, 0) / values.length;
const plural = (count, word) => `${count} ${word}${count === 1 ? "" : "s"}`;

function fullDomain(times) {
  const first = times[0];
  const last = times[times.length - 1];
  if (last - first < MIN_WINDOW) {
    const middle = (first + last) / 2;
    return [middle - MIN_WINDOW, middle + MIN_WINDOW];
  }
  const pad = Math.max((last - first) * 0.04, 5 * MINUTE);
  return [first - pad, last + pad];
}

function fitDomain([start, end], [low, high]) {
  const width = clamp(end - start, MIN_WINDOW, high - low);
  const from = clamp(start, low, high - width);
  return [from, from + width];
}

function stepTicks(start, end, step, limit) {
  const d = new Date(start);
  const ticks = [];
  if (step.months) {
    d.setHours(0, 0, 0, 0);
    d.setDate(1);
    while (d.getTime() < start || d.getMonth() % step.months) {
      d.setMonth(d.getMonth() + 1);
    }
  } else if (step.days) {
    d.setHours(0, 0, 0, 0);
    if (d.getTime() < start) d.setDate(d.getDate() + 1);
  } else if (step.hours) {
    d.setMinutes(0, 0, 0);
    while (d.getTime() < start || d.getHours() % step.hours) {
      d.setHours(d.getHours() + 1);
    }
  } else {
    d.setSeconds(0, 0);
    while (d.getTime() < start || d.getMinutes() % step.minutes) {
      d.setMinutes(d.getMinutes() + 1);
    }
  }
  while (d.getTime() <= end && ticks.length <= limit) {
    ticks.push(d.getTime());
    if (step.months) d.setMonth(d.getMonth() + step.months);
    else if (step.days) d.setDate(d.getDate() + step.days);
    else if (step.hours) d.setHours(d.getHours() + step.hours);
    else d.setMinutes(d.getMinutes() + step.minutes);
  }
  return ticks;
}

function timeTicks(start, end, limit) {
  for (const step of STEPS) {
    const ticks = stepTicks(start, end, step, limit);
    if (ticks.length <= limit) return { ticks, step };
  }
  return { ticks: [], step: STEPS[STEPS.length - 1] };
}

function tickLabel(time, step) {
  const date = new Date(time);
  if (step.minutes) {
    return date.toLocaleTimeString(undefined, {
      hour: "numeric",
      minute: "2-digit",
    });
  }
  if (step.hours && (date.getHours() || step.hours < 12)) {
    return date.toLocaleTimeString(undefined, { hour: "numeric" });
  }
  if (step.months) {
    return date.toLocaleDateString(undefined, {
      month: "short",
      ...(date.getMonth() === 0 ? { year: "numeric" } : {}),
    });
  }
  return date.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

function shortDate(time) {
  return new Date(time).toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
  });
}

function groupPoints(points) {
  const groups = [];
  for (const point of points) {
    const last = groups[groups.length - 1];
    if (last && point.px - last.points[0].px < MIN_GAP) last.points.push(point);
    else groups.push({ points: [point] });
  }
  return groups.map(({ points: members }) => ({
    key: members.map((p) => p.entry.id).join("-"),
    points: members,
    px: mean(members.map((p) => p.px)),
    score: mean(members.map((p) => p.entry.overall)),
    journal: members.some((p) => p.entry.source === "journal"),
  }));
}

function useWidth() {
  const ref = useRef(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const observer = new ResizeObserver(([entry]) =>
      setWidth(entry.contentRect.width),
    );
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, []);
  return [ref, width];
}

function Extremes({ entry }) {
  const scores = Object.entries({ ...entry.subscores, rest: entry.rest });
  scores.sort((a, b) => b[1] - a[1]);
  const [best, worst] = [scores[0], scores[scores.length - 1]];
  return (
    <dl className="trend-info-extremes">
      {[
        ["Strongest", best],
        ["Needs care", worst],
      ].map(([label, [dimension, value]]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>
            <span
              className="trend-info-dot"
              style={{ background: `var(--dim-${dimension})` }}
            />
            {capitalize(dimension)} {Math.round(value)}
          </dd>
        </div>
      ))}
    </dl>
  );
}

function EntryInfo({ entry, previous, onOpenCheckIn }) {
  const change = previous ? Math.round(entry.overall - previous.overall) : null;
  return (
    <>
      <div className="trend-info-head">
        <span className={`tag source-${entry.source}`}>
          {capitalize(entry.source)}
        </span>
        <span className="trend-info-date">{formatDate(entry.created_at)}</span>
      </div>
      <p className="trend-info-score">
        <strong>{Math.round(entry.overall)}</strong> well-being score
        {change !== null && (
          <span
            className={`delta ${change > 0 ? "up" : change < 0 ? "down" : ""}`}
          >
            {change > 0 ? "+" : ""}
            {change} since previous
          </span>
        )}
      </p>
      <Extremes entry={entry} />
      {entry.journal_quotes?.length > 0 && (
        <ul className="trend-info-quotes">
          {entry.journal_quotes.map((quote) => (
            <li key={quote}>“{quote}”</li>
          ))}
        </ul>
      )}
      {onOpenCheckIn && (
        <button
          type="button"
          className="link trend-info-open"
          onClick={() => onOpenCheckIn(entry.id)}
        >
          View in check-ins ↓
        </button>
      )}
    </>
  );
}

function timeOfDay(time) {
  return new Date(time).toLocaleTimeString(undefined, {
    hour: "numeric",
    minute: "2-digit",
  });
}

function GroupList({ group, onOpen }) {
  return (
    <ul className="trend-info-list">
      {group.points.map(({ entry, time }) => (
        <li key={entry.id}>
          <button type="button" onClick={() => onOpen(entry.id)}>
            <span className={`trend-key ${entry.source}`} />
            <span className="trend-info-list-when">
              {capitalize(entry.source)} · {shortDate(time)}, {timeOfDay(time)}
            </span>
            <strong>{Math.round(entry.overall)}</strong>
          </button>
        </li>
      ))}
    </ul>
  );
}

function GroupInfo({ group, expanded, canZoom, onOpen }) {
  const entries = group.points.map((p) => p.entry);
  const scores = entries.map((e) => Math.round(e.overall));
  const [low, high] = [Math.min(...scores), Math.max(...scores)];
  const journals = entries.filter((e) => e.source === "journal").length;
  const surveys = entries.length - journals;
  const first = group.points[0].time;
  const last = group.points[group.points.length - 1].time;
  return (
    <>
      <div className="trend-info-head">
        <span className="tag">{entries.length} check-ins</span>
        <span className="trend-info-date">
          {shortDate(first) === shortDate(last)
            ? shortDate(first)
            : `${shortDate(first)} – ${shortDate(last)}`}
        </span>
      </div>
      <p className="trend-info-score">
        <strong>{Math.round(group.score)}</strong> average score
        {low !== high && (
          <span className="delta">
            {low}–{high}
          </span>
        )}
      </p>
      <p className="trend-info-note">
        {[
          journals && plural(journals, "journal"),
          surveys && plural(surveys, "survey"),
        ]
          .filter(Boolean)
          .join(" · ")}
        .{" "}
        {expanded
          ? "Choose one to see its details."
          : canZoom
            ? "Click to zoom in."
            : "Click to see each check-in."}
      </p>
      {expanded && <GroupList group={group} onOpen={onOpen} />}
    </>
  );
}

function placeInfo(box, point, area) {
  const { width, height } = box;
  const top = clamp(point.y - height / 2, -8, area.height - height + 8);
  if (point.x + INFO_GAP + width <= area.width) {
    return { left: point.x + INFO_GAP, top };
  }
  if (point.x - INFO_GAP - width >= 0) {
    return { left: point.x - INFO_GAP - width, top };
  }
  const left = clamp(point.x - width / 2, 0, area.width - width);
  const roomBelow = area.height - point.y;
  return roomBelow > point.y
    ? { left, top: point.y + INFO_GAP }
    : { left, top: point.y - INFO_GAP - height };
}

function InfoBox({ x, y, width, height, interactive, children }) {
  const ref = useRef(null);
  const [position, setPosition] = useState(null);

  useLayoutEffect(() => {
    const box = ref.current.getBoundingClientRect();
    setPosition(placeInfo(box, { x, y }, { width, height }));
  }, [x, y, width, height, children]);

  return (
    <div
      ref={ref}
      className={interactive ? "trend-info interactive" : "trend-info"}
      style={position ?? { left: 0, top: 0, visibility: "hidden" }}
      role="status"
    >
      {children}
    </div>
  );
}

function Marker({ group, x, y, active, onShow, onSelect }) {
  const single = group.points.length === 1;
  const size = single ? 6 : 9 + Math.min(group.points.length, 9) * 0.6;
  const label = single
    ? `${capitalize(group.points[0].entry.source)} check-in, ${formatDate(group.points[0].entry.created_at)}, score ${Math.round(group.score)}. Show in check-ins`
    : `${group.points.length} check-ins, average score ${Math.round(group.score)}. Zoom in`;
  const className = [
    "trend-marker",
    group.journal ? "journal" : "survey",
    single ? "" : "group",
    active ? "active" : "",
  ].join(" ");

  return (
    <g
      className={className}
      transform={`translate(${x} ${y})`}
      role="button"
      tabIndex={0}
      aria-label={label}
      onPointerEnter={() => onShow(group.key)}
      onFocus={() => onShow(group.key)}
      onPointerDown={(event) => event.stopPropagation()}
      onClick={() => onSelect(group)}
      onKeyDown={(event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          onSelect(group);
        }
      }}
    >
      <circle r={size + 8} className="trend-hit" />
      {group.journal && single ? (
        <rect
          x={-size}
          y={-size}
          width={size * 2}
          height={size * 2}
          rx={2}
          transform="rotate(45)"
          className="trend-shape"
        />
      ) : (
        <circle r={size} className="trend-shape" />
      )}
      {!single && (
        <text className="trend-count" dominantBaseline="central">
          {group.points.length}
        </text>
      )}
    </g>
  );
}

export default function TrendChart({ responses, onOpenCheckIn }) {
  const [ref, width] = useWidth();
  const svgRef = useRef(null);
  const drag = useRef(null);
  const [domain, setDomain] = useState(null);
  const [activeKey, setActiveKey] = useState(null);
  const [pinned, setPinned] = useState(false);
  const [openId, setOpenId] = useState(null);

  const times = useMemo(
    () => responses.map((r) => new Date(r.created_at).getTime()),
    [responses],
  );
  const full = useMemo(() => fullDomain(times), [times]);
  const [start, end] = domain ?? full;
  const zoomed = end - start < full[1] - full[0] - 1;

  const plotW = Math.max(0, width - MARGIN.left - MARGIN.right);
  const plotH = HEIGHT - MARGIN.top - MARGIN.bottom;
  const x = (time) => MARGIN.left + ((time - start) / (end - start)) * plotW;
  const y = (value) => MARGIN.top + (1 - value / 100) * plotH;
  const timeAt = (px) => start + ((px - MARGIN.left) / plotW) * (end - start);

  const points = responses.map((entry, i) => ({
    entry,
    previous: responses[i - 1],
    time: times[i],
    px: x(times[i]),
  }));
  const visible = points.filter((p) => p.time >= start && p.time <= end);
  const groups = groupPoints(visible);
  const before = points.filter((p) => p.time < start).at(-1);
  const after = points.find((p) => p.time > end);
  const line = [
    ...(before ? [[before.px, y(before.entry.overall)]] : []),
    ...groups.map((g) => [g.px, y(g.score)]),
    ...(after ? [[after.px, y(after.entry.overall)]] : []),
  ];
  const { ticks: allTicks, step } = timeTicks(
    start,
    end,
    Math.max(2, Math.floor(plotW / 84)),
  );
  const ticks = allTicks.filter(
    (tick) => x(tick) > MARGIN.left + 20 && x(tick) < MARGIN.left + plotW - 20,
  );
  const active = groups.find((g) => g.key === activeKey);
  const opened = active?.points.find((p) => p.entry.id === openId);

  function zoom(factor, anchor = (start + end) / 2) {
    const ratio = (anchor - start) / (end - start);
    const span = (end - start) * factor;
    const next = fitDomain(
      [anchor - ratio * span, anchor + (1 - ratio) * span],
      full,
    );
    setDomain(next[1] - next[0] >= full[1] - full[0] - 1 ? null : next);
  }

  function showRange(ms) {
    const end = times.at(-1) + ms * 0.04;
    setDomain(fitDomain([end - ms, end], full));
  }

  function zoomWindow(group) {
    const first = group.points[0].time;
    const last = group.points.at(-1).time;
    const gaps = group.points
      .slice(1)
      .map((p, i) => p.time - group.points[i].time);
    const separates = (Math.min(...gaps) * plotW) / (MIN_GAP * 1.5);
    const fits = (last - first) * 1.5;
    return Math.max(MIN_WINDOW, fits, separates);
  }

  function canZoom(group) {
    return zoomWindow(group) < (end - start) * 0.9;
  }

  function pin(group) {
    setActiveKey(group.key);
    setOpenId(null);
    setPinned(true);
  }

  function close() {
    setActiveKey(null);
    setOpenId(null);
    setPinned(false);
  }

  function select(group) {
    if (group.points.length === 1 && onOpenCheckIn) {
      onOpenCheckIn(group.points[0].entry.id);
      return;
    }
    if (group.points.length === 1 || !canZoom(group)) {
      pin(group);
      return;
    }
    const target = zoomWindow(group);
    const middle = (group.points[0].time + group.points.at(-1).time) / 2;
    setDomain(fitDomain([middle - target / 2, middle + target / 2], full));
    close();
  }

  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;
    function onWheel(event) {
      if (!(event.ctrlKey || event.metaKey)) return;
      event.preventDefault();
      const bounds = svg.getBoundingClientRect();
      zoom(Math.exp(event.deltaY * 0.01), timeAt(event.clientX - bounds.left));
    }
    svg.addEventListener("wheel", onWheel, { passive: false });
    return () => svg.removeEventListener("wheel", onWheel);
  });

  useEffect(() => {
    if (!pinned) return;
    function onKey(event) {
      if (event.key === "Escape") close();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [pinned]);

  function onPointerDown(event) {
    close();
    if (!zoomed) return;
    drag.current = { x: event.clientX, domain: [start, end] };
    event.currentTarget.setPointerCapture(event.pointerId);
  }

  function onPointerMove(event) {
    if (!drag.current) return;
    const [from, to] = drag.current.domain;
    const shift = ((drag.current.x - event.clientX) / plotW) * (to - from);
    setDomain(fitDomain([from + shift, to + shift], full));
  }

  const ranges = RANGES.filter((r) => r.ms < full[1] - full[0]);
  const first = Math.round(responses[0].overall);
  const last = Math.round(responses[responses.length - 1].overall);

  return (
    <div className="trend-chart">
      <div className="trend-toolbar">
        <div className="trend-ranges" role="group" aria-label="Time range">
          {ranges.map((r) => (
            <button
              key={r.label}
              type="button"
              className="trend-chip"
              aria-pressed={
                domain !== null && Math.abs(end - start - r.ms) < HOUR
              }
              onClick={() => showRange(r.ms)}
            >
              {r.label}
            </button>
          ))}
          <button
            type="button"
            className="trend-chip"
            aria-pressed={!zoomed}
            onClick={() => setDomain(null)}
          >
            All
          </button>
        </div>
        <div className="trend-zoom" role="group" aria-label="Zoom">
          <button
            type="button"
            className="trend-chip icon"
            aria-label="Zoom out"
            disabled={!zoomed}
            onClick={() => zoom(ZOOM_STEP)}
          >
            −
          </button>
          <button
            type="button"
            className="trend-chip icon"
            aria-label="Zoom in"
            disabled={end - start <= MIN_WINDOW + 1}
            onClick={() => zoom(1 / ZOOM_STEP)}
          >
            +
          </button>
        </div>
      </div>

      <div
        ref={ref}
        className="trend-wrap"
        onPointerLeave={() => !pinned && setActiveKey(null)}
      >
        {width > 0 && (
          <svg
            ref={svgRef}
            className={zoomed ? "trend zoomed" : "trend"}
            width={width}
            height={HEIGHT}
            role="group"
            aria-label={`Your well-being score over time, from ${first} to ${last}`}
            onPointerDown={onPointerDown}
            onPointerMove={onPointerMove}
            onPointerUp={() => (drag.current = null)}
            onPointerCancel={() => (drag.current = null)}
            onDoubleClick={() => setDomain(null)}
          >
            <defs>
              <clipPath id="trend-line-area">
                <rect x={MARGIN.left} y={0} width={plotW} height={HEIGHT} />
              </clipPath>
              <clipPath id="trend-marker-area">
                <rect
                  x={MARGIN.left - 14}
                  y={0}
                  width={plotW + 28}
                  height={HEIGHT}
                />
              </clipPath>
            </defs>
            {SCORE_TICKS.map((v) => (
              <g key={v}>
                <line
                  x1={MARGIN.left}
                  x2={MARGIN.left + plotW}
                  y1={y(v)}
                  y2={y(v)}
                  className={v === 0 ? "trend-axis" : "trend-grid"}
                />
                <text
                  x={MARGIN.left - 10}
                  y={y(v)}
                  className="trend-label"
                  textAnchor="end"
                  dominantBaseline="middle"
                >
                  {v}
                </text>
              </g>
            ))}
            {ticks.map((tick) => (
              <g key={tick}>
                <line
                  x1={x(tick)}
                  x2={x(tick)}
                  y1={y(0)}
                  y2={y(0) + 5}
                  className="trend-axis"
                />
                <text
                  x={x(tick)}
                  y={y(0) + 20}
                  className="trend-label"
                  textAnchor="middle"
                >
                  {tickLabel(tick, step)}
                </text>
              </g>
            ))}
            <text
              x={14}
              y={MARGIN.top + plotH / 2}
              className="trend-title"
              textAnchor="middle"
              transform={`rotate(-90 14 ${MARGIN.top + plotH / 2})`}
            >
              Score
            </text>
            <polyline
              points={line.map((p) => p.join(",")).join(" ")}
              className="trend-line"
              clipPath="url(#trend-line-area)"
            />
            <g clipPath="url(#trend-marker-area)">
              {groups.map((group) => (
                <Marker
                  key={group.key}
                  group={group}
                  x={group.px}
                  y={y(group.score)}
                  active={group.key === activeKey}
                  onShow={(key) => !pinned && setActiveKey(key)}
                  onSelect={select}
                />
              ))}
            </g>
          </svg>
        )}

        {active && (
          <InfoBox
            key={active.key}
            x={active.px}
            y={y(active.score)}
            width={width}
            height={HEIGHT}
            interactive={pinned && active.points.length > 1}
          >
            {active.points.length === 1 ? (
              <EntryInfo
                entry={active.points[0].entry}
                previous={active.points[0].previous}
              />
            ) : opened ? (
              <>
                <button
                  type="button"
                  className="link trend-info-back"
                  onClick={() => setOpenId(null)}
                >
                  ← All {active.points.length} check-ins
                </button>
                <EntryInfo
                  entry={opened.entry}
                  previous={opened.previous}
                  onOpenCheckIn={onOpenCheckIn}
                />
              </>
            ) : (
              <GroupInfo
                group={active}
                expanded={pinned}
                canZoom={canZoom(active)}
                onOpen={setOpenId}
              />
            )}
          </InfoBox>
        )}
      </div>

      <div className="trend-footer">
        <span className="trend-legend">
          <span className="trend-key survey" /> Survey
          <span className="trend-key journal" /> Journal
        </span>
        <span className="trend-hint">
          {zoomed ? (
            "Drag to move · double-click to reset"
          ) : (
            <>
              <span className="wide-only">
                Zoom with + and −, a trackpad pinch or ⌘/Ctrl + scroll
              </span>
              <span className="narrow-only">Use + and − to zoom</span>
            </>
          )}
        </span>
      </div>
    </div>
  );
}
