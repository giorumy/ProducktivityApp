import "./PondScene.css";

export default function PondScene() {
  const reed = { fill: "none", stroke: "#6aa882", strokeWidth: 4, strokeLinecap: "round" as const };
  const petals = [0, 72, 144, 216, 288];
  return (
    <svg className="pond-scene" viewBox="0 0 600 420" preserveAspectRatio="xMidYMid slice" aria-hidden="true" focusable="false">
      <defs>
        <linearGradient id="pond-sky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#d8efee" />
          <stop offset="1" stopColor="#f6f6e4" />
        </linearGradient>
        <linearGradient id="pond-water" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#b4ded8" />
          <stop offset="1" stopColor="#6db5b8" />
        </linearGradient>
        <filter id="pond-wash" x="-10%" y="-10%" width="120%" height="120%">
          <feTurbulence type="fractalNoise" baseFrequency="0.018" numOctaves="3" seed="4" result="noise" />
          <feDisplacementMap in="SourceGraphic" in2="noise" scale="16" />
          <feGaussianBlur stdDeviation="1.4" />
        </filter>
        <filter id="pond-grain" x="0" y="0" width="100%" height="100%">
          <feTurbulence type="fractalNoise" baseFrequency="0.85" numOctaves="2" seed="9" />
          <feColorMatrix type="saturate" values="0" />
        </filter>
      </defs>

      <rect width="600" height="420" fill="url(#pond-sky)" />

      <g filter="url(#pond-wash)">
        <path d="M-20 175 Q90 118 190 150 T380 140 T620 150 V200 H-20Z" fill="#bfe0c8" opacity="0.8" />
        {[[80, 140, 28], [128, 152, 22], [505, 136, 30], [550, 152, 22]].map(([cx, cy, r]) => (
          <circle key={cx} cx={cx} cy={cy} r={r} fill="#a8d6b5" opacity="0.65" />
        ))}
        <path d="M-20 190 Q120 156 240 182 T470 174 T620 184 V215 H-20Z" fill="#98cfae" opacity="0.75" />
        <path d="M-20 196 Q150 180 300 196 T620 194 V430 H-20Z" fill="url(#pond-water)" />
        <ellipse cx="180" cy="262" rx="150" ry="26" fill="#d6f1ee" opacity="0.5" />
        <ellipse cx="440" cy="335" rx="170" ry="30" fill="#d6f1ee" opacity="0.45" />
        <ellipse cx="300" cy="228" rx="120" ry="14" fill="#5aa9ac" opacity="0.25" />
        <ellipse cx="90" cy="372" rx="110" ry="20" fill="#5aa9ac" opacity="0.28" />
        <ellipse cx="520" cy="250" rx="90" ry="14" fill="#5aa9ac" opacity="0.22" />
      </g>

      <g filter="url(#pond-wash)">
        {[[34, 250], [58, 280], [20, 300]].map(([x, top]) => (
          <g key={x}>
            <path d={`M${x} 425 Q${x - 6} ${(425 + top) / 2} ${x + 4} ${top}`} {...reed} />
            <ellipse cx={x + 4} cy={top - 6} rx="5.5" ry="17" fill="#b07a52" />
          </g>
        ))}
        <path d="M30 420 Q70 350 100 340 M40 420 Q10 360 -6 350" {...reed} strokeWidth={3} />
        {[[566, 262], [542, 292], [584, 308]].map(([x, top]) => (
          <g key={x}>
            <path d={`M${x} 425 Q${x + 6} ${(425 + top) / 2} ${x - 4} ${top}`} {...reed} />
            <ellipse cx={x - 4} cy={top - 6} rx="5.5" ry="17" fill="#b07a52" />
          </g>
        ))}
        <path d="M570 420 Q530 350 500 342 M560 420 Q590 365 606 356" {...reed} strokeWidth={3} />

        <ellipse cx="120" cy="356" rx="48" ry="16" fill="#86c795" />
        <ellipse cx="112" cy="353" rx="30" ry="8" fill="#a8dcb0" opacity="0.7" />
        <g transform="translate(124 348)">
          {petals.map((angle) => (
            <ellipse key={angle} cx="0" cy="-9" rx="5.5" ry="10" fill="#ffc9d9" transform={`rotate(${angle})`} />
          ))}
          <circle r="4" fill="#ffe08a" />
        </g>
        <ellipse cx="486" cy="318" rx="38" ry="12" fill="#86c795" />
        <ellipse cx="480" cy="316" rx="22" ry="6" fill="#a8dcb0" opacity="0.7" />
        <ellipse cx="520" cy="334" rx="22" ry="7" fill="#7fc08f" />
      </g>

      <g fill="none" stroke="#fff" strokeWidth="2.4" strokeLinecap="round" opacity="0.55">
        <path d="M230 300 q40 9 80 0" />
        <path d="M330 372 q36 8 72 0" />
        <path d="M60 322 q26 6 52 0" />
      </g>
      <g fill="#fff" opacity="0.85">
        <circle cx="200" cy="236" r="2.6" />
        <circle cx="384" cy="270" r="2.2" />
        <circle cx="338" cy="214" r="2" />
        <circle cx="270" cy="342" r="2.4" />
      </g>

      <rect width="600" height="420" filter="url(#pond-grain)" opacity="0.14" style={{ mixBlendMode: "multiply" }} />
    </svg>
  );
}
