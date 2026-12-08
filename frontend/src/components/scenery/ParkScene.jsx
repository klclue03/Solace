import { areaUnder, seeded, sineCurve } from "./random";

const W = 1600;
const H = 320;
const TRUNK = "#7a5230";
const LEAVES = {
  far: ["#a9d28b", "#bfe0a2", "#cde8b4"],
  light: ["#6fb043", "#8cc456", "#a8d46c"],
  mid: ["#4e9a35", "#69b043", "#86c257"],
  deep: ["#2f7d3b", "#3f9142", "#5aa94d"],
};

const backHill = sineCurve(150, [
  [18, 0.004, 0.5],
  [9, 0.011, 2],
]);
const midHill = sineCurve(208, [
  [15, 0.005, 2.2],
  [7, 0.013, 0.3],
]);
const frontHill = sineCurve(266, [
  [11, 0.006, 4],
  [5, 0.017, 1],
]);

function Tree({ x, y, s = 1, tone = LEAVES.mid, flip = false }) {
  const [base, mid, light] = tone;
  return (
    <g transform={`translate(${x} ${y}) scale(${flip ? -s : s} ${s})`}>
      <path
        d="M-6 0 C-4 -30 -4 -50 -3 -72 L3 -72 C4 -50 4 -30 6 0 Z"
        fill={TRUNK}
      />
      <circle cx="-30" cy="-82" r="30" fill={base} />
      <circle cx="28" cy="-84" r="29" fill={base} />
      <circle cx="0" cy="-112" r="36" fill={base} />
      <circle cx="-2" cy="-74" r="30" fill={base} />
      <circle cx="-22" cy="-110" r="22" fill={mid} />
      <circle cx="-36" cy="-86" r="16" fill={mid} />
      <circle cx="10" cy="-124" r="20" fill={mid} />
      <circle cx="-14" cy="-120" r="10" fill={light} />
      <circle cx="-38" cy="-92" r="7" fill={light} />
      <path
        d="M0 -38 L-20 -74 M-1 -46 L18 -82 M-1 -58 L-6 -98 M-12 -60 L-30 -78"
        stroke={TRUNK}
        strokeWidth="4.5"
        strokeLinecap="round"
        fill="none"
      />
    </g>
  );
}

function Cypress({ x, y, s = 1, tone = LEAVES.deep }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <path
        d="M0 0 C-22 -34 -20 -100 0 -150 C20 -100 22 -34 0 0 Z"
        fill={tone[0]}
      />
      <path
        d="M-4 -20 C-14 -50 -12 -96 -2 -128 C-6 -90 -6 -50 -4 -20 Z"
        fill={tone[1]}
      />
    </g>
  );
}

function Bush({ x, y, s = 1, tone = LEAVES.deep }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <ellipse cx="-18" cy="-10" rx="20" ry="16" fill={tone[0]} />
      <ellipse cx="14" cy="-12" rx="22" ry="19" fill={tone[0]} />
      <ellipse cx="0" cy="-22" rx="18" ry="16" fill={tone[1]} />
      <ellipse cx="-6" cy="-26" rx="7" ry="5" fill={tone[2]} />
    </g>
  );
}

function Bench({ x, y, s = 1 }) {
  return (
    <g
      transform={`translate(${x} ${y}) scale(${s})`}
      fill="#e3a33c"
      stroke="#b9791f"
      strokeWidth="1.5"
    >
      <rect x="-30" y="-34" width="60" height="5" rx="2" />
      <rect x="-30" y="-27" width="60" height="5" rx="2" />
      <rect x="-32" y="-16" width="64" height="5" rx="2" />
      <rect x="-28" y="-30" width="4" height="30" rx="1" />
      <rect x="24" y="-30" width="4" height="30" rx="1" />
    </g>
  );
}

function Duck({ x, y }) {
  return (
    <g transform={`translate(${x} ${y}) scale(2)`}>
      <ellipse cx="0" cy="0" rx="7" ry="3.5" fill="#f4efe6" />
      <circle cx="5" cy="-4" r="2.6" fill="#2f7d3b" />
      <path d="M7.4 -4 L10 -3.4 L7.4 -2.8 Z" fill="#e3a33c" />
    </g>
  );
}

function buildPark() {
  const r = seeded(7);
  const far = [];
  for (let x = -10; x < W + 20; x += r.range(34, 58)) {
    far.push({
      x,
      s: r.range(0.28, 0.42),
      tone: LEAVES.far,
      cypress: r.chance(0.18),
    });
  }
  const mid = [];
  for (let x = 20; x < W; x += r.range(70, 140)) {
    if (x > 940 && x < 1220) continue;
    mid.push({
      x,
      s: r.range(0.5, 0.75),
      tone: r.pick([LEAVES.light, LEAVES.mid, LEAVES.deep]),
      cypress: r.chance(0.22),
      flip: r.chance(0.5),
    });
  }
  const bushes = [];
  for (let x = 30; x < W; x += r.range(90, 170)) {
    if ((x > 660 && x < 930) || (x > 940 && x < 1260)) continue;
    bushes.push({
      x,
      s: r.range(0.7, 1.1),
      tone: r.pick([LEAVES.deep, LEAVES.mid]),
    });
  }
  const flowers = Array.from({ length: 90 }, () => {
    const x = r.range(0, W);
    return {
      x,
      y: frontHill(x) + r.range(8, 50),
      color: r.pick(["#fcd34d", "#fcd34d", "#fde68a", "#ffffff", "#f9a8d4"]),
      size: r.range(2, 3.6),
    };
  });
  const tufts = Array.from({ length: 70 }, () => {
    const x = r.range(0, W);
    return { x, y: frontHill(x) + r.range(6, 52) };
  });
  return { far, mid, bushes, flowers, tufts };
}

const PARK = buildPark();
const POND = { cx: 1100, cy: midHill(1100) + 24, rx: 142, ry: 21 };

function Landscape() {
  const pathTop = midHill(860) + 4;
  return (
    <svg
      className="ground-art"
      viewBox={`0 0 ${W} ${H}`}
      preserveAspectRatio="xMidYMax slice"
    >
      <path d={areaUnder(backHill, W, H)} fill="#c9e6ad" />
      {PARK.far.map((t, i) =>
        t.cypress ? (
          <Cypress
            key={i}
            x={t.x}
            y={backHill(t.x) + 6}
            s={t.s}
            tone={["#9ccb7c", "#b5d98f"]}
          />
        ) : (
          <Tree key={i} x={t.x} y={backHill(t.x) + 6} s={t.s} tone={t.tone} />
        ),
      )}

      <path d={areaUnder(midHill, W, H)} fill="#9fd37a" />
      {PARK.mid.map((t, i) =>
        t.cypress ? (
          <Cypress key={i} x={t.x} y={midHill(t.x) + 8} s={t.s} />
        ) : (
          <Tree
            key={i}
            x={t.x}
            y={midHill(t.x) + 8}
            s={t.s}
            tone={t.tone}
            flip={t.flip}
          />
        ),
      )}
      <ellipse {...POND} fill="#7fbde9" />
      <ellipse
        cx={POND.cx - 8}
        cy={POND.cy - 3}
        rx={POND.rx - 26}
        ry={POND.ry - 7}
        fill="#9fd0f2"
      />
      {[-60, -10, 40].map((dx, i) => (
        <path
          key={i}
          d={`M${POND.cx + dx} ${POND.cy + 4 + i} h18`}
          stroke="#d8ecfb"
          strokeWidth="2"
          strokeLinecap="round"
        />
      ))}
      <Duck x={POND.cx - 40} y={POND.cy - 2} />
      <Duck x={POND.cx + 30} y={POND.cy + 4} />
      <Duck x={POND.cx + 62} y={POND.cy - 4} />

      <path d={areaUnder(frontHill, W, H)} fill="#7cc05a" />
      <path
        d={`M690 ${H} C 740 ${H - 30}, 840 ${H - 40}, 850 ${pathTop + 14} C 856 ${pathTop + 4}, 872 ${pathTop}, 880 ${pathTop} L 890 ${pathTop} C 884 ${pathTop + 8}, 878 ${pathTop + 20}, 884 ${H - 44} C 892 ${H - 24}, 830 ${H - 8}, 800 ${H} Z`}
        fill="#f0d9a0"
      />
      {PARK.bushes.map((b, i) => (
        <Bush key={i} x={b.x} y={frontHill(b.x) + 10} s={b.s} tone={b.tone} />
      ))}
      <Bench x={560} y={frontHill(560) + 30} s={1.1} />
      {PARK.tufts.map((t, i) => (
        <path
          key={i}
          d={`M${t.x - 4} ${t.y} l2 -7 M${t.x} ${t.y} l0 -9 M${t.x + 4} ${t.y} l-2 -7`}
          stroke="#4e9a35"
          strokeWidth="1.6"
          strokeLinecap="round"
        />
      ))}
      {PARK.flowers.map((f, i) => (
        <g key={i}>
          <path d={`M${f.x} ${f.y} v6`} stroke="#4e9a35" strokeWidth="1.2" />
          <circle cx={f.x} cy={f.y} r={f.size} fill={f.color} />
        </g>
      ))}
      <Tree x={110} y={frontHill(110) + 34} s={1.15} tone={LEAVES.light} />
      <Tree x={1470} y={frontHill(1470) + 34} s={1.2} tone={LEAVES.deep} flip />
    </svg>
  );
}

function SideGrove({ side }) {
  const left = side === "left";
  return (
    <svg
      className={`side-art ${side}`}
      viewBox="0 0 360 640"
      preserveAspectRatio={left ? "xMinYMax meet" : "xMaxYMax meet"}
    >
      <g transform={left ? undefined : "translate(360 0) scale(-1 1)"}>
        <Cypress x={262} y={610} s={2} tone={LEAVES.deep} />
        <Tree x={150} y={640} s={2.5} tone={left ? LEAVES.light : LEAVES.mid} />
        <Tree
          x={300}
          y={640}
          s={1.8}
          tone={left ? LEAVES.deep : LEAVES.light}
          flip
        />
        <Bush x={210} y={640} s={2} tone={LEAVES.deep} />
      </g>
    </svg>
  );
}

function Sun() {
  return (
    <svg className="sun" viewBox="0 0 240 240">
      <defs>
        <radialGradient id="sun-glow">
          <stop offset="0.35" stopColor="#fde68a" stopOpacity="0.7" />
          <stop offset="1" stopColor="#fde68a" stopOpacity="0" />
        </radialGradient>
      </defs>
      <circle cx="120" cy="120" r="120" fill="url(#sun-glow)" />
      <g
        className="sun-rays"
        stroke="#fbd24e"
        strokeWidth="7"
        strokeLinecap="round"
      >
        {Array.from({ length: 16 }, (_, i) => {
          const long = i % 2 === 0;
          return (
            <line
              key={i}
              x1="120"
              y1={long ? 18 : 30}
              x2="120"
              y2={long ? 44 : 46}
              transform={`rotate(${i * 22.5} 120 120)`}
            />
          );
        })}
      </g>
      <circle cx="120" cy="120" r="52" fill="#fcd34d" />
      <circle cx="104" cy="104" r="20" fill="#fde68a" opacity="0.7" />
    </svg>
  );
}

function Cloud({ className, style }) {
  return (
    <svg className={`cloud ${className}`} style={style} viewBox="0 0 220 100">
      <ellipse cx="110" cy="84" rx="92" ry="12" fill="#e4ebfb" />
      <circle cx="58" cy="62" r="30" fill="#fff" />
      <circle cx="100" cy="44" r="40" fill="#fff" />
      <circle cx="148" cy="54" r="32" fill="#fff" />
      <circle cx="184" cy="68" r="20" fill="#fff" />
      <rect x="34" y="60" width="164" height="26" rx="13" fill="#fff" />
    </svg>
  );
}

const r = seeded(11);
const FLOCKS = [
  { name: "main", top: "13%", left: "64%", scale: 1, birds: 7 },
  { name: "by-sun", scale: 0.8, birds: 5 },
  { top: "8%", left: "36%", scale: 0.65, birds: 4 },
].map((f) => ({
  ...f,
  birds: Array.from({ length: f.birds }, () => ({
    x: r.range(0, 120),
    y: r.range(0, 50),
    s: r.range(0.7, 1.2),
    delay: r.range(0, 1.2),
  })),
}));
const CLOUDS = [
  { top: "6%", width: 200, duration: 140, delay: -20 },
  { top: "18%", width: 140, duration: 180, delay: -95 },
  { top: "30%", width: 240, duration: 210, delay: -150 },
  { top: "10%", width: 120, duration: 160, delay: -60 },
  { top: "42%", width: 160, duration: 230, delay: -200 },
];

export default function ParkScene() {
  return (
    <>
      <div className="sky park-sky" />
      <div className="sunbeams" />
      <Sun />
      {CLOUDS.map((c, i) => (
        <Cloud
          key={i}
          className={i % 2 ? "far" : ""}
          style={{
            top: c.top,
            width: c.width,
            animationDuration: `${c.duration}s`,
            animationDelay: `${c.delay}s`,
          }}
        />
      ))}
      {FLOCKS.map((f, i) => (
        <div
          key={i}
          className={f.name ? `flock ${f.name}` : "flock"}
          style={{ top: f.top, left: f.left, transform: `scale(${f.scale})` }}
        >
          {f.birds.map((b, j) => (
            <svg
              key={j}
              className="bird"
              viewBox="0 0 24 10"
              style={{
                left: b.x,
                top: b.y,
                width: 26 * b.s,
                animationDelay: `${b.delay}s`,
              }}
            >
              <path
                d="M1 7 Q6 0 12 6 Q18 0 23 7"
                fill="none"
                stroke="#2e2a3a"
                strokeWidth="2.2"
                strokeLinecap="round"
              />
            </svg>
          ))}
        </div>
      ))}
      <SideGrove side="left" />
      <SideGrove side="right" />
      <Landscape />
    </>
  );
}
