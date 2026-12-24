import "./Gears.css";

// A gear outline: `teeth` flat-topped teeth between radius `root` and `outer`, with a round
// hole of radius `hole` (cut out by the even-odd fill rule).
function gearPath(cx, cy, teeth, outer, root, hole) {
  const step = (2 * Math.PI) / teeth;
  const point = (r, a) =>
    `${(cx + r * Math.cos(a)).toFixed(2)},${(cy + r * Math.sin(a)).toFixed(2)}`;
  const outline = [];
  for (let i = 0; i < teeth; i++) {
    const a = i * step;
    // A tooth is a little narrower at the top than at the root.
    outline.push(
      point(root, a - step * 0.3),
      point(outer, a - step * 0.2),
      point(outer, a + step * 0.2),
      point(root, a + step * 0.3),
    );
  }
  const circle =
    `M${cx - hole},${cy}a${hole},${hole} 0 1,0 ${hole * 2},0` +
    `a${hole},${hole} 0 1,0 ${-hole * 2},0`;
  return `M${outline.join("L")}Z${circle}`;
}

// Laid out like the gears in the design: two large ones nearly touching, one small.
const GEARS = [
  { className: "gear gear-left", d: gearPath(28, 43, 8, 26, 20, 7) },
  { className: "gear gear-small", d: gearPath(69, 21, 8, 19.5, 15, 5.3) },
  { className: "gear gear-right", d: gearPath(73, 70, 8, 26, 20, 7) },
];

export default function Gears() {
  return (
    <svg className="gears" viewBox="0 0 101 98" aria-hidden="true">
      {GEARS.map((gear) => (
        <path key={gear.className} className={gear.className} d={gear.d} />
      ))}
    </svg>
  );
}
