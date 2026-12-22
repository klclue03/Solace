import "./Boombox.css";

// Key tops that peek out above the body: [x, width, height].
const KEYS = [
  [102, 44, 26],
  [173, 37, 20],
  [233, 22, 12],
  [280, 30, 16],
  [312, 30, 16],
  [344, 29, 16],
  [376, 29, 16],
  [407, 29, 16],
  [438, 30, 16],
  [481, 30, 15],
  [547, 30, 15],
];

function Speaker({ cx, cy, delay }) {
  return (
    <g className="boombox-speaker" style={{ animationDelay: delay }}>
      <circle cx={cx} cy={cy} r="117" className="bb-dark" />
      <circle cx={cx} cy={cy} r="110" className="bb-light" />
      <circle cx={cx} cy={cy} r="103" className="bb-dark" />
      <circle cx={cx} cy={cy} r="27" className="bb-cap" />
    </g>
  );
}

function Reel({ cx }) {
  return (
    <g className="boombox-reel">
      <circle cx={cx} cy="625" r="24" className="bb-tape" />
      <circle cx={cx} cy="625" r="10" className="bb-light" />
      <path
        d={`M${cx} 615v-6M${cx} 635v6M${cx - 10} 625h-6M${cx + 10} 625h6`}
        className="bb-spokes"
      />
    </g>
  );
}

// A boombox drawn from a few flat shapes, so each genre can recolour it with
// one colour (--genre). The speakers pulse and the reels turn while playing.
export default function Boombox({ playing = false, className = "" }) {
  return (
    <svg
      viewBox="-6 0 754 790"
      className={`boombox ${playing ? "playing" : ""} ${className}`}
      aria-hidden="true"
    >
      <path
        d="M30 390V300q0-18 18-18h647q18 0 18 18v90h-8v-72q0-8-8-8H46q-8 0-8 8v72z"
        className="bb-handle"
      />
      <line x1="285" y1="10" x2="630" y2="388" className="boombox-antenna" />
      {KEYS.map(([x, width, height]) => (
        <rect
          key={x}
          x={x}
          y={388 - height}
          width={width}
          height={height + 10}
          rx="7"
          className="bb-keys"
        />
      ))}

      <rect
        x="0"
        y="383"
        width="742"
        height="398"
        rx="12"
        className="bb-body"
      />
      <path
        d="M25 403L729 408V494H511L480 519H270L238 490H25z"
        className="bb-trim"
      />
      <path d="M60 425H685M60 446H685M60 468H685" className="bb-grille" />

      <path d="M270 492V781M480 519V781" className="bb-divider" />
      <rect x="276" y="500" width="198" height="42" className="bb-body" />
      <path d="M290 520H338M352 520H400M414 520H462" className="bb-buttons" />
      <rect x="273" y="552" width="204" height="144" className="bb-trim" />
      <rect
        x="289"
        y="566"
        width="172"
        height="116"
        rx="4"
        className="bb-window"
      />
      <Reel cx={335} />
      <Reel cx={415} />
      <path d="M335 649H415" className="bb-tape-line" />
      <rect
        x="276"
        y="704"
        width="198"
        height="71"
        className="bb-body bb-outline"
      />

      <Speaker cx={137} cy={625} delay="0s" />
      <Speaker cx={605} cy={625} delay="-0.22s" />
      <path d="M0 779H742" className="bb-base" />
    </svg>
  );
}
