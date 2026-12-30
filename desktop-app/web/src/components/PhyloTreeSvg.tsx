import React from "react";
import { useI18n } from "../i18n";

export const PhyloTreeSvg: React.FC = () => {
  const { t } = useI18n();
  const leaves = [
    { y: 24, id: "ERR4796447", cls: "XDR-TB", color: "#B91C1C" },
    { y: 50, id: "ERR4796869", cls: "Pre-XDR", color: "#B91C1C" },
    { y: 76, id: "ERR4798358", cls: "Pre-XDR", color: "#B91C1C" },
    { y: 120, id: "ERR4813953", cls: "MDR-TB", color: "#A16207" },
    { y: 152, id: "ERR4813274", cls: "MDR-TB", color: "#A16207" },
    { y: 204, id: "ERR4808932", cls: t("Susceptible", "Sensitif"), color: "#15803D" },
  ];

  return (
    <svg
      viewBox="0 0 510 230"
      style={{
        width: "100%",
        height: "auto",
        display: "block",
        background: "#FFFFFF",
        border: "1px solid var(--line)",
        borderRadius: 8,
      }}
    >
      <path
        d="M 18 112 H 58 M 58 50 V 172 M 58 50 H 126 M 126 24 V 76 M 126 24 H 206 M 126 50 H 206 M 126 76 H 206 M 58 172 H 112 M 112 136 V 204 M 112 136 H 166 M 166 120 V 152 M 166 120 H 206 M 166 152 H 206 M 112 204 H 206"
        stroke="#141413"
        strokeWidth={1.5}
        fill="none"
      />

      {leaves.map((lf) => (
        <g key={lf.id}>
          <circle cx={212} cy={lf.y} r={3.5} fill={lf.color} />
          <text x={226} y={lf.y + 4} fontSize={12} fontWeight={600} fill="#141413" fontFamily="var(--mono)">
            {lf.id}
          </text>
          <text x={320} y={lf.y + 4} fontSize={11} fill="#73736E">
            {lf.cls}
          </text>
        </g>
      ))}

      <path d="M 390 18 H 398 V 82 H 390" stroke="#1D4ED8" strokeWidth={1.5} fill="none" />
      <text x={408} y={45} fontSize={11} fontWeight={600} fill="#1D4ED8">
        {t("Cluster C1", "Klaster C1")}
      </text>
      <text x={408} y={60} fontSize={11} fontWeight={600} fill="#1D4ED8">
        ≤ 5 SNP
      </text>

      <path d="M 390 114 H 398 V 158 H 390" stroke="#A16207" strokeWidth={1.5} fill="none" />
      <text x={408} y={132} fontSize={11} fontWeight={600} fill="#A16207">
        {t("Cluster C2", "Klaster C2")}
      </text>
      <text x={408} y={147} fontSize={11} fontWeight={600} fill="#A16207">
        ≤ 12 SNP
      </text>
    </svg>
  );
};
