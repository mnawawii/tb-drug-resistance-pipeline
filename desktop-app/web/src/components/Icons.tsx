import React from "react";

const PATHS = {
  home: "M 2.5 7.5 L 8 2.5 L 13.5 7.5 M 4 6.5 V 13.5 H 12 V 6.5",
  plus: "M 8 3 V 13 M 3 8 H 13",
  activity: "M 1.5 8 H 4.5 L 6.5 3.5 L 9.5 12.5 L 11.5 8 H 14.5",
  table: "M 2 3 H 14 V 13 H 2 Z M 2 6.5 H 14 M 6.5 6.5 V 13",
  chart: "M 2.5 13.5 H 13.5 M 4.5 11 V 7.5 M 8 11 V 4 M 11.5 11 V 6",
  folder: "M 2 4.5 C 2 3.7 2.7 3 3.5 3 H 6.5 L 8 4.5 H 12.5 C 13.3 4.5 14 5.2 14 6 V 12 C 14 12.8 13.3 13.5 12.5 13.5 H 3.5 C 2.7 13.5 2 12.8 2 12 Z",
  flask: "M 6 2.5 H 10 M 7 2.5 V 6 L 3.5 12.5 C 3.2 13 3.6 13.5 4.2 13.5 H 11.8 C 12.4 13.5 12.8 13 12.5 12.5 L 9 6 V 2.5",
  db: "M 3 4.5 C 3 3.4 5.2 2.5 8 2.5 C 10.8 2.5 13 3.4 13 4.5 V 11.5 C 13 12.6 10.8 13.5 8 13.5 C 5.2 13.5 3 12.6 3 11.5 Z M 3 4.5 C 3 5.6 5.2 6.5 8 6.5 C 10.8 6.5 13 5.6 13 4.5",
  upload: "M 8 11 V 3.5 M 5 6.5 L 8 3.5 L 11 6.5 M 2.5 12.5 H 13.5",
  check: "M 3 8.5 L 6.5 12 L 13 4.5",
  download: "M 8 3 V 10.5 M 5 7.5 L 8 10.5 L 11 7.5 M 2.5 13 H 13.5",
  pause: "M 5.5 3.5 V 12.5 M 10.5 3.5 V 12.5",
  search: "M 7 11.5 C 9.5 11.5 11.5 9.5 11.5 7 C 11.5 4.5 9.5 2.5 7 2.5 C 4.5 2.5 2.5 4.5 2.5 7 C 2.5 9.5 4.5 11.5 7 11.5 Z M 10.5 10.5 L 13.5 13.5",
  book: "M 2.5 3.5 C 4.5 3 6.5 3.2 8 4.2 C 9.5 3.2 11.5 3 13.5 3.5 V 12.5 C 11.5 12 9.5 12.2 8 13.2 C 6.5 12.2 4.5 12 2.5 12.5 Z M 8 4.2 V 13.2",
  printer: "M 4 6 V 2.5 H 12 V 6 M 4 11 H 2.5 V 7 C 2.5 6.4 3 6 3.5 6 H 12.5 C 13 6 13.5 6.4 13.5 7 V 11 H 12 M 4.5 9.5 H 11.5 V 13.5 H 4.5 Z",
} as const;

export type IconName = keyof typeof PATHS;

export const Icon: React.FC<{ name: IconName; size?: number; color?: string; strokeWidth?: number }> = ({
  name,
  size = 15,
  color = "currentColor",
  strokeWidth = 1.5,
}) => (
  <svg width={size} height={size} viewBox="0 0 16 16" fill="none" style={{ flexShrink: 0 }}>
    <path d={PATHS[name]} stroke={color} strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" />
  </svg>
);

export const StatusDot: React.FC<{ label: string; color: string; textColor?: string }> = ({
  label,
  color,
  textColor = "var(--body)",
}) => (
  <span className="status-dot" style={{ color: textColor }}>
    <span className="dot" style={{ background: color }} />
    <span>{label}</span>
  </span>
);
