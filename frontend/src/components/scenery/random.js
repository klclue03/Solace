export function seeded(seed) {
  let a = seed >>> 0;
  const next = () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  return {
    next,
    range: (min, max) => min + next() * (max - min),
    pick: (items) => items[Math.floor(next() * items.length)],
    chance: (p) => next() < p,
  };
}

export const sineCurve = (base, waves) => (x) =>
  base +
  waves.reduce(
    (y, [amp, freq, phase]) => y + amp * Math.sin(x * freq + phase),
    0,
  );

export function areaUnder(curve, width, height, step = 20) {
  let d = `M0 ${height} L0 ${curve(0).toFixed(1)}`;
  for (let x = step; x <= width; x += step)
    d += ` L${x} ${curve(x).toFixed(1)}`;
  return `${d} L${width} ${height} Z`;
}
