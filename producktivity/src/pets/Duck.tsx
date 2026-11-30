import { colorInfo } from "./colors";
import "./Duck.css";

interface DuckProps {
  color?: string;
  mood?: string;
  animated?: boolean;
  decorative?: boolean;
  className?: string;
}

const MOODS = ["happy", "content", "sleepy", "sad"];
const INK = "#1a2b2c";
const BILL = "#f2a33a";

function Eye({ mood }: { mood: string }) {
  const line = { fill: "none", stroke: INK, strokeWidth: 2.6, strokeLinecap: "round" as const };
  switch (mood) {
    case "happy":
      return (
        <>
          <path d="M89 30 Q94 24 99 30" {...line} />
          <circle cx="100" cy="40" r="3.6" fill="#ff8fa3" opacity="0.55" />
        </>
      );
    case "sleepy":
      return (
        <>
          <path d="M89 30 Q94 34 99 30" {...line} />
          <path d="M104 12 h6 l-6 7 h6" {...line} strokeWidth={1.8} />
        </>
      );
    case "sad":
      return (
        <>
          <circle cx="94" cy="30" r="3.2" fill={INK} />
          <path d="M88 21 L99 25" {...line} strokeWidth={2} />
          <path d="M100 37 q2.6 3.4 0 5.6 q-2.6 -2.2 0 -5.6z" fill="#7fb1ee" />
        </>
      );
    default:
      return <circle cx="94" cy="29" r="3.2" fill={INK} />;
  }
}

export default function Duck({ color, mood, animated = false, decorative = false, className }: DuckProps) {
  const palette = colorInfo(color);
  const feeling = mood && MOODS.includes(mood) ? mood : "content";
  const a11y = decorative
    ? { "aria-hidden": true as const }
    : { role: "img" as const, "aria-label": `${palette.label} duck feeling ${feeling}` };

  return (
    <svg
      viewBox="0 0 120 90"
      className={["duck", animated && "duck--bob", className].filter(Boolean).join(" ")}
      {...a11y}
    >
      <ellipse cx="62" cy="62" rx="44" ry="22" fill={palette.body} />
      <path d="M30 58 Q40 40 62 52 Q50 66 30 58Z" fill={palette.wing} />
      <circle cx="88" cy="34" r="20" fill={palette.body} />
      <Eye mood={feeling} />
      <path d="M106 36 Q120 38 116 44 Q108 46 104 42Z" fill={BILL} />
    </svg>
  );
}
