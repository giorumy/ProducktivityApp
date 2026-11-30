// The colors a duck can be. Keep the keys in sync with COLORS in backend/pets.py.

export type DuckColor = "yellow" | "white" | "orange" | "pink" | "lavender" | "blue" | "mint" | "gray";

export interface DuckColorInfo {
  key: DuckColor;
  label: string;
  body: string;
  wing: string;
}

export const DUCK_COLORS: DuckColorInfo[] = [
  { key: "yellow", label: "Yellow", body: "#ffd95a", wing: "#f5c842" },
  { key: "white", label: "White", body: "#f6f8f7", wing: "#d9dfdd" },
  { key: "orange", label: "Orange", body: "#f7b267", wing: "#e89a4b" },
  { key: "pink", label: "Pink", body: "#ffb8cc", wing: "#f09ab3" },
  { key: "lavender", label: "Lavender", body: "#cdb8ff", wing: "#b39af0" },
  { key: "blue", label: "Blue", body: "#9ccbff", wing: "#7fb1ee" },
  { key: "mint", label: "Mint", body: "#a8e6c8", wing: "#86d1ad" },
  { key: "gray", label: "Gray", body: "#c9cfd1", wing: "#aeb6b9" },
];

export const DEFAULT_COLOR: DuckColor = "yellow";

/** Look up a color by key, falling back to the default for anything unknown. */
export function colorInfo(key: unknown): DuckColorInfo {
  return DUCK_COLORS.find((color) => color.key === key) ?? DUCK_COLORS[0];
}
