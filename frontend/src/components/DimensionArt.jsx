import "./DimensionArt.css";

// An illustration for each dimension, in its colour (--dim).

function Sparkle({ x, y, size = 6 }) {
  const s = size;
  return (
    <path
      className="art-main"
      d={`M${x} ${y - s} Q${x} ${y} ${x + s} ${y} Q${x} ${y} ${x} ${y + s} Q${x} ${y} ${x - s} ${y} Q${x} ${y} ${x} ${y - s}Z`}
    />
  );
}

const ART = {
  engagement: (
    <>
      <path
        className="art-soft-strong"
        d="M60 22C34 22 18 40 18 60c0 20 16 36 38 36 9 0 11-7 7-13-4-6 0-12 8-12h10c13 0 21-8 21-19 0-17-18-30-42-30Z"
      />
      <circle className="art-main" cx="40" cy="48" r="7" />
      <circle className="art-mid" cx="60" cy="38" r="7" />
      <circle className="art-main" cx="79" cy="46" r="6" />
      <circle className="art-mid" cx="36" cy="69" r="6" />
      <path className="art-line" d="M104 26 74 66" />
      <path className="art-main" d="M74 66c-5 1-9 5-9 11 6 1 11-2 13-7Z" />
      <Sparkle x={100} y={88} />
    </>
  ),
  calm: (
    <>
      <circle className="art-mid" cx="60" cy="40" r="15" />
      <path
        className="art-soft-strong"
        d="M60 84C44 82 32 72 28 58c14-1 27 8 32 26ZM60 84c16-2 28-12 32-26-14-1-27 8-32 26Z"
      />
      <path
        className="art-main"
        d="M60 86C49 74 50 58 60 46c10 12 11 28 0 40Z"
      />
      <path
        className="art-line"
        d="M18 96q10-7 21 0t21 0 21 0 21 0M32 106q7-5 14 0t14 0 14 0 14 0"
      />
    </>
  ),
  giving: (
    <>
      <rect
        className="art-soft-strong"
        x="28"
        y="58"
        width="64"
        height="44"
        rx="6"
      />
      <rect className="art-main" x="24" y="46" width="72" height="15" rx="5" />
      <rect className="art-paper" x="55" y="46" width="10" height="56" />
      <path
        className="art-mid"
        d="M60 46c-6-12-22-16-24-6-2 8 12 8 24 6Zm0 0c6-12 22-16 24-6 2 8-12 8-24 6Z"
      />
      <path
        className="art-main"
        d="M96 22c-4-4-10-1-10 4 0 6 10 11 10 11s10-5 10-11c0-5-6-8-10-4Z"
      />
      <Sparkle x={20} y={30} size={5} />
    </>
  ),
  active: (
    <>
      <path className="art-line" d="M10 60h18M14 72h14M18 84h10" />
      <path
        className="art-main"
        d="M34 84V70c0-9 6-14 14-14l12-8c5-3 10-2 13 3l6 12c11 2 22 6 28 14v7Z"
      />
      <rect
        className="art-soft-strong"
        x="31"
        y="82"
        width="80"
        height="11"
        rx="5.5"
      />
      <path className="art-paper-line" d="M60 56l6 8M66 52l6 8" />
      <circle className="art-mid" cx="94" cy="32" r="11" />
    </>
  ),
  social: (
    <>
      <path
        className="art-soft-strong"
        d="M20 30h48a10 10 0 0 1 10 10v22a10 10 0 0 1-10 10H40l-12 11v-11h-8a10 10 0 0 1-10-10V40a10 10 0 0 1 10-10Z"
      />
      <path
        className="art-main"
        d="M100 50H56a10 10 0 0 0-10 10v20a10 10 0 0 0 10 10h26l12 10V90h6a10 10 0 0 0 10-10V60a10 10 0 0 0-10-10Z"
      />
      <circle className="art-paper" cx="66" cy="70" r="4" />
      <circle className="art-paper" cx="78" cy="70" r="4" />
      <circle className="art-paper" cx="90" cy="70" r="4" />
      <path
        className="art-main"
        d="M30 44c-3-3-8-1-8 3 0 5 8 9 8 9s8-4 8-9c0-4-5-6-8-3Z"
      />
    </>
  ),
  rest: (
    <>
      <path
        className="art-main"
        d="M66 20a34 34 0 1 0 36 46 28 28 0 1 1-36-46Z"
      />
      <path
        className="art-soft-strong"
        d="M30 100a14 14 0 0 1 2-28 18 18 0 0 1 34-4 13 13 0 0 1 18 12 10 10 0 0 1-2 20Z"
      />
      <Sparkle x={92} y={26} size={6} />
      <Sparkle x={104} y={44} size={4} />
      <Sparkle x={22} y={38} size={5} />
    </>
  ),
};

export default function DimensionArt({ id, className = "" }) {
  return (
    <svg
      className={`dimension-art ${className}`}
      viewBox="0 0 120 120"
      aria-hidden="true"
      style={{ "--dim": `var(--dim-${id})` }}
    >
      <circle className="art-bg" cx="60" cy="62" r="56" />
      {ART[id]}
    </svg>
  );
}
