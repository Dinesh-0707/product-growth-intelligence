export const money = (v) => {
  const a = Math.abs(v);
  const sign = v < 0 ? "-" : "";
  if (a >= 1e6) return `${sign}$${(a / 1e6).toFixed(2)}M`;
  if (a >= 1e4) return `${sign}$${(a / 1e3).toFixed(0)}K`;
  return `${sign}$${Math.round(a).toLocaleString("en-US")}`;
};
export const pct = (v, digits = 1) => `${(v * 100).toFixed(digits)}%`;
export const count = (v) => Math.round(v).toLocaleString("en-US");
export const monthLabel = (m) =>
  new Date(`${m}-01T00:00:00Z`).toLocaleDateString("en-GB", { month: "short", year: "2-digit", timeZone: "UTC" });
export const label = (s) =>
  ({ smb: "SMB", mid_market: "Mid-market", enterprise: "Enterprise", at_risk: "At risk" })[s] ??
  String(s).replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());

export const COLORS = { blue: "#3567a8", light: "#8fb0da", red: "#d0574d", grid: "#e6e9f0", ink: "#5b667a" };
