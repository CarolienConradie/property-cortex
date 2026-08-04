// Shared recharts tooltip styling. Without an explicit itemStyle/labelStyle,
// recharts renders tooltip text in near-black defaults, which is unreadable on
// the app's dark panels. Spread these onto every <Tooltip>.

export const tooltipContentStyle: React.CSSProperties = {
  background: "#0f172a",
  border: "1px solid rgba(148, 163, 184, 0.25)",
  borderRadius: 10,
  color: "#e2e8f0",
  fontSize: 12,
  boxShadow: "0 8px 24px rgba(0,0,0,0.45)",
};

export const tooltipItemStyle: React.CSSProperties = { color: "#e2e8f0" };

export const tooltipLabelStyle: React.CSSProperties = { color: "#94a3b8" };

export const tooltipCursor = { fill: "rgba(148, 163, 184, 0.08)" };
