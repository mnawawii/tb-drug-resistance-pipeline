import React from "react";
import type { ValidationRow } from "../types";

export const WilsonForestPlot: React.FC<{ rows: ValidationRow[] }> = ({ rows }) => {
  const x0 = 128;
  const plotW = 360;
  const height = 44 + rows.length * 46;

  return (
    <svg viewBox={`0 0 560 ${height + 24}`} style={{ width: "100%", maxWidth: 560, height: "auto", display: "block" }}>
      {[0, 25, 50, 75, 100].map((pct) => {
        const gx = x0 + (pct / 100) * plotW;
        return (
          <g key={pct}>
            <line
              x1={gx}
              y1={16}
              x2={gx}
              y2={height - 10}
              stroke={pct === 100 ? "#E6E6E3" : "#F0F0ED"}
              strokeWidth={1}
            />
            <text
              x={gx}
              y={height + 10}
              textAnchor="middle"
              fill="#9E9E98"
              fontSize={10}
              fontFamily="var(--mono)"
            >
              {pct}%
            </text>
          </g>
        );
      })}

      {rows.map((r, idx) => {
        const ry = 38 + idx * 46;
        const xLo = x0 + (r.sens_ci_lo / 100) * plotW;
        const xHi = x0 + (r.sens_ci_hi / 100) * plotW;
        const xPt = x0 + (r.sensitivity / 100) * plotW;
        const xSp = x0 + (r.specificity / 100) * plotW;

        return (
          <g key={r.drug}>
            <text x={0} y={ry + 4} fill="#141413" fontSize={12.5} fontWeight={600}>
              {r.drug}
            </text>
            <line x1={xLo} y1={ry} x2={xHi} y2={ry} stroke="#1D4ED8" strokeWidth={1.75} />
            <line x1={xLo} y1={ry - 4} x2={xLo} y2={ry + 4} stroke="#1D4ED8" strokeWidth={1.75} />
            <line x1={xHi} y1={ry - 4} x2={xHi} y2={ry + 4} stroke="#1D4ED8" strokeWidth={1.75} />
            <circle cx={xPt} cy={ry} r={4.5} fill="#1D4ED8" />
            <circle cx={xSp} cy={ry + 13} r={3.8} fill="#FFFFFF" stroke="#141413" strokeWidth={1.75} />
            <text
              x={x0 + plotW + 14}
              y={ry + 4}
              fill="#1D4ED8"
              fontSize={11}
              fontWeight={600}
              fontFamily="var(--mono)"
            >
              {r.sensitivity.toFixed(1)}%
            </text>
          </g>
        );
      })}
    </svg>
  );
};
