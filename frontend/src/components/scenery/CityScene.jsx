import { seeded } from "./random";

const W = 1600;
const H = 360;
const WINDOW = "#f6c35b";
const LAVENDER = "#c4b5fd";

const LAYERS = {
  far: {
    seed: 3,
    base: H,
    minH: 150,
    maxH: 250,
    minW: 40,
    maxW: 90,
    colors: ["#251c4a", "#2a2052"],
    lit: 0.12,
    windowOpacity: 0.35,
    spire: 0.15,
  },
  mid: {
    seed: 5,
    base: H,
    minH: 100,
    maxH: 210,
    minW: 46,
    maxW: 100,
    colors: ["#2f2466", "#3a2c7c", "#33286f"],
    lit: 0.28,
    windowOpacity: 0.7,
    spire: 0.25,
  },
  front: {
    seed: 9,
    base: H,
    minH: 60,
    maxH: 165,
    minW: 50,
    maxW: 110,
    colors: ["#3d2a8c", "#4b37b0", "#2b1d63", "#5b45c9", "#221650"],
    lit: 0.5,
    windowOpacity: 1,
    spire: 0.2,
  },
};

function roofPath(x, top, w, kind) {
  const right = x + w;
  switch (kind) {
    case "stepped":
      return `M${x} ${top + 14} H${x + w * 0.15} V${top + 6} H${x + w * 0.3} V${top} H${right - w * 0.3} V${top + 6} H${right - w * 0.15} V${top + 14} H${right}`;
    case "slant":
      return `M${x} ${top + 16} L${right} ${top} `;
    case "dome":
      return `M${x} ${top + 10} Q${x + w / 2} ${top - 14} ${right} ${top + 10}`;
    case "gable":
      return `M${x} ${top + 14} L${x + w / 2} ${top - 6} L${right} ${top + 14}`;
    default:
      return `M${x} ${top} H${right}`;
  }
}

function buildLayer({
  seed,
  base,
  minH,
  maxH,
  minW,
  maxW,
  colors,
  lit,
  spire,
}) {
  const r = seeded(seed);
  const buildings = [];
  let flickers = 0;
  for (let x = -20; x < W + 20;) {
    const w = r.range(minW, maxW);
    const h = r.range(minH, maxH);
    const top = base - h;
    const kind = r.pick(["flat", "flat", "stepped", "slant", "dome", "gable"]);
    const roof = roofPath(x, top, w, kind);
    const outline = `${roof.replace(/^M[^ ]+ [^ ]+/, `M${x} ${base} L${x} ${roof.split(" ")[1]}`)} L${x + w} ${base} Z`;
    const windows = [];
    const cols = Math.max(1, Math.floor((w - 12) / 13));
    const rows = Math.floor((h - 34) / 17);
    const offset = (w - cols * 13 + 5) / 2;
    for (let row = 0; row < rows; row++) {
      for (let col = 0; col < cols; col++) {
        if (r.chance(lit)) {
          const flicker = flickers < 8 && r.chance(0.02);
          if (flicker) flickers += 1;
          windows.push({
            x: x + offset + col * 13,
            y: top + 24 + row * 17,
            flicker,
            delay: r.range(0, 9),
          });
        }
      }
    }
    buildings.push({
      x,
      w,
      top,
      outline,
      color: r.pick(colors),
      spire:
        kind === "flat" && r.chance(spire)
          ? { x: x + w / 2, h: r.range(24, 60) }
          : null,
      windows,
    });
    x += w + r.range(-8, 6);
  }
  return buildings;
}

const BUILT = Object.fromEntries(
  Object.entries(LAYERS).map(([name, cfg]) => [name, buildLayer(cfg)]),
);

function SkylineLayer({ name }) {
  const { windowOpacity } = LAYERS[name];
  return (
    <g className={`skyline-${name}`}>
      {BUILT[name].map((b, i) => (
        <g key={i}>
          {b.spire && (
            <path
              d={`M${b.spire.x - 3} ${b.top} L${b.spire.x} ${b.top - b.spire.h} L${b.spire.x + 3} ${b.top} Z`}
              fill={b.color}
            />
          )}
          <path d={b.outline} fill={b.color} />
          {b.windows.map((w, j) => (
            <rect
              key={j}
              x={w.x}
              y={w.y}
              width="7"
              height="10"
              rx="1"
              fill={WINDOW}
              opacity={windowOpacity}
              className={w.flicker ? "flicker" : undefined}
              style={w.flicker ? { animationDelay: `${w.delay}s` } : undefined}
            />
          ))}
        </g>
      ))}
    </g>
  );
}

function Skyline() {
  return (
    <svg
      className="ground-art"
      viewBox={`0 0 ${W} ${H}`}
      preserveAspectRatio="xMidYMax slice"
    >
      <defs>
        <linearGradient id="city-haze" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#a78bfa" stopOpacity="0" />
          <stop offset="1" stopColor="#a78bfa" stopOpacity="0.22" />
        </linearGradient>
      </defs>
      <rect x="0" y="120" width={W} height={H - 120} fill="url(#city-haze)" />
      <g transform="translate(0 -40)">
        <SkylineLayer name="far" />
      </g>
      <g transform="translate(0 -14)">
        <SkylineLayer name="mid" />
      </g>
      <SkylineLayer name="front" />
      <rect x="0" y={H - 6} width={W} height="6" fill="#1a1238" />
    </svg>
  );
}

function SideTowers({ side }) {
  const left = side === "left";
  const towers = left
    ? [
        { x: 10, w: 120, h: 560, color: "#2b1d63" },
        { x: 150, w: 90, h: 420, color: "#3d2a8c" },
        { x: 240, w: 110, h: 300, color: "#4b37b0" },
      ]
    : [
        { x: 230, w: 120, h: 600, color: "#2b1d63" },
        { x: 120, w: 100, h: 440, color: "#4b37b0" },
        { x: 10, w: 100, h: 280, color: "#3d2a8c" },
      ];
  const r = seeded(left ? 21 : 34);
  return (
    <svg
      className={`side-art ${side}`}
      viewBox="0 0 360 640"
      preserveAspectRatio={left ? "xMinYMax meet" : "xMaxYMax meet"}
    >
      {towers.map((t, i) => {
        const top = 640 - t.h;
        const cols = Math.floor((t.w - 16) / 18);
        return (
          <g key={i}>
            <path
              d={`M${t.x + t.w / 2 - 3} ${top} L${t.x + t.w / 2} ${top - 50} L${t.x + t.w / 2 + 3} ${top} Z`}
              fill={t.color}
            />
            <rect
              x={t.x + t.w * 0.2}
              y={top - 16}
              width={t.w * 0.6}
              height="20"
              fill={t.color}
            />
            <rect x={t.x} y={top} width={t.w} height={t.h} fill={t.color} />
            {Array.from({ length: Math.floor((t.h - 30) / 24) }, (_, row) =>
              Array.from({ length: cols }, (_, col) =>
                r.chance(0.42) ? (
                  <rect
                    key={`${row}-${col}`}
                    x={t.x + 12 + col * 18}
                    y={top + 18 + row * 24}
                    width="9"
                    height="13"
                    rx="1.5"
                    fill={WINDOW}
                  />
                ) : null,
              ),
            )}
          </g>
        );
      })}
    </svg>
  );
}

function Sparkle({ style, className = "" }) {
  return (
    <svg className={`sparkle ${className}`} style={style} viewBox="0 0 100 100">
      <path
        d="M54 8 C57 40 64 47 96 52 C64 57 57 64 54 96 C51 64 44 57 12 52 C44 47 51 40 54 8 Z"
        fill="#f5c451"
      />
      <path
        d="M50 4 C53 38 60 45 94 50 C60 55 53 62 50 96 C47 62 40 55 6 50 C40 45 47 38 50 4 Z"
        fill="none"
        stroke={LAVENDER}
        strokeWidth="4"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function starPoints(cx, cy, outer, inner) {
  return Array.from({ length: 10 }, (_, i) => {
    const radius = i % 2 ? inner : outer;
    const angle = (Math.PI / 5) * i - Math.PI / 2;
    return `${(cx + radius * Math.cos(angle)).toFixed(1)},${(cy + radius * Math.sin(angle)).toFixed(1)}`;
  }).join(" ");
}

function Moon() {
  return (
    <svg className="moon" viewBox="0 0 260 240">
      <defs>
        <radialGradient id="moon-glow">
          <stop offset="0.3" stopColor="#c4b5fd" stopOpacity="0.35" />
          <stop offset="1" stopColor="#c4b5fd" stopOpacity="0" />
        </radialGradient>
        <mask id="crescent">
          <circle cx="110" cy="120" r="64" fill="#fff" />
          <circle cx="140" cy="98" r="54" fill="#000" />
        </mask>
        <mask id="crescent-outer">
          <rect width="260" height="240" fill="#fff" />
          <circle cx="140" cy="98" r="54" fill="#000" />
        </mask>
        <clipPath id="crescent-inner">
          <circle cx="110" cy="120" r="64" />
        </clipPath>
      </defs>
      <circle cx="115" cy="120" r="115" fill="url(#moon-glow)" />
      <g transform="translate(6 5)">
        <rect width="260" height="240" fill="#fce38a" mask="url(#crescent)" />
      </g>
      <g fill="none" stroke={LAVENDER} strokeWidth="5">
        <circle cx="110" cy="120" r="64" mask="url(#crescent-outer)" />
        <circle cx="140" cy="98" r="54" clipPath="url(#crescent-inner)" />
      </g>
      <polygon
        points={starPoints(206, 62, 22, 10)}
        fill="#fce38a"
        transform="translate(3 3)"
      />
      <polygon
        points={starPoints(206, 62, 22, 10)}
        fill="none"
        stroke={LAVENDER}
        strokeWidth="4"
        strokeLinejoin="round"
      />
    </svg>
  );
}

const rs = seeded(42);
const STARS = Array.from({ length: 110 }, () => ({
  left: `${rs.range(0, 100)}%`,
  top: `${rs.range(0, 78)}%`,
  size: rs.range(1.2, 3),
  color: rs.pick(["#ffffff", "#ffffff", LAVENDER, "#fde68a"]),
  opacity: rs.range(0.35, 0.9),
  twinkle: rs.chance(0.4),
  delay: `${rs.range(-6, 0)}s`,
  duration: `${rs.range(2.5, 6)}s`,
}));
const SPARKLES = [
  { left: "6%", top: "38%", size: 46 },
  { left: "17%", top: "56%", size: 26 },
  { left: "84%", top: "12%", size: 54 },
  { left: "92%", top: "30%", size: 28 },
  { left: "78%", top: "46%", size: 36 },
  { left: "44%", top: "4%", size: 22 },
  { left: "62%", top: "20%", size: 18 },
  { left: "28%", top: "16%", size: 30 },
  { left: "10%", top: "70%", size: 20 },
  { left: "88%", top: "64%", size: 24 },
].map((s, i) => ({ ...s, delay: `${-i * 0.7}s` }));
const SHOOTING = [
  { top: "10%", left: "70%", delay: "-3s", duration: "13s" },
  { top: "26%", left: "30%", delay: "-9s", duration: "19s" },
];

export default function CityScene() {
  return (
    <>
      <div className="sky city-sky" />
      {STARS.map((s, i) => (
        <span
          key={i}
          className={s.twinkle ? "star twinkle" : "star"}
          style={{
            left: s.left,
            top: s.top,
            width: s.size,
            height: s.size,
            background: s.color,
            opacity: s.opacity,
            animationDelay: s.delay,
            animationDuration: s.duration,
          }}
        />
      ))}
      {SHOOTING.map((s, i) => (
        <span
          key={i}
          className="shooting-star"
          style={{
            top: s.top,
            left: s.left,
            animationDelay: s.delay,
            animationDuration: s.duration,
          }}
        />
      ))}
      {SPARKLES.map((s, i) => (
        <Sparkle
          key={i}
          className={`${s.size < 30 ? "small" : ""} ${i >= 4 ? "extra" : ""}`}
          style={{
            left: s.left,
            top: s.top,
            width: s.size,
            height: s.size,
            animationDelay: s.delay,
          }}
        />
      ))}
      <Moon />
      <SideTowers side="left" />
      <SideTowers side="right" />
      <Skyline />
    </>
  );
}
