import "./Avatar.css";

interface AvatarProps {
  name: string;
  color?: string;
  photo?: string | null;
  size?: number;
}

// First letters of up to two words, so "Daniel Perez" becomes "DP" and "maya_lin" becomes "ML"
export function initials(name: string): string {
  const words = name.trim().split(/[\s_]+/).filter(Boolean);
  if (words.length === 0) return "?";
  return words.slice(0, 2).map((word) => word[0]).join("").toUpperCase();
}

// Dark initials on light colors (like the orange), white initials on dark ones
function textColorFor(hex: string): string {
  const value = parseInt(hex.replace("#", ""), 16);
  const [r, g, b] = [(value >> 16) & 255, (value >> 8) & 255, value & 255];
  return 0.299 * r + 0.587 * g + 0.114 * b > 160 ? "#1a2b2c" : "#ffffff";
}

export default function Avatar({ name, color = "#1f5e63", photo, size = 48 }: AvatarProps) {
  const style = { width: size, height: size, fontSize: size * 0.38 };
  if (photo) {
    return <img className="avatar" src={photo} alt="" style={style} />;
  }
  return (
    <span className="avatar" style={{ ...style, backgroundColor: color, color: textColorFor(color) }} aria-hidden="true">
      {initials(name)}
    </span>
  );
}
