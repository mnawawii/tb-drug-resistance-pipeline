import React from "react";
import type { EnvStatus, PageId } from "../types";
import { useI18n, LangSwitch } from "../i18n";
import { Icon, StatusDot, type IconName } from "./Icons";

interface Props {
  active: PageId;
  onNavigate: (p: PageId) => void;
  env: EnvStatus | null;
  topLeft: React.ReactNode;
  topRight?: React.ReactNode;
  noPad?: boolean;
  children: React.ReactNode;
}

export const WorkbenchShell: React.FC<Props> = ({
  active,
  onNavigate,
  env,
  topLeft,
  topRight,
  noPad,
  children,
}) => {
  const { t } = useI18n();

  const nav: { id: PageId; icon: IconName; label: string }[] = [
    { id: "home", icon: "home", label: t("Overview", "Ringkasan") },
    { id: "new", icon: "plus", label: t("New Analysis", "Analisis Baru") },
    { id: "monitor", icon: "activity", label: t("Run Queue", "Antrean Proses") },
    { id: "results", icon: "table", label: t("Results & Drugs", "Hasil & Obat") },
    { id: "validation", icon: "chart", label: t("Validation & Tree", "Validasi & Pohon") },
    { id: "guide", icon: "book", label: t("User Guide", "Panduan") },
  ];

  return (
    <div className="wb-shell">
      <aside className="wb-rail no-print">
        <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
          <button
            onClick={() => onNavigate("welcome")}
            style={{
              display: "flex",
              alignItems: "center",
              gap: 9,
              padding: "4px 8px",
              border: "none",
              background: "transparent",
              cursor: "pointer",
              textAlign: "left",
            }}
          >
            <span
              className="mono"
              style={{
                width: 24,
                height: 24,
                borderRadius: 5,
                background: "var(--ink)",
                color: "#fff",
                display: "inline-flex",
                alignItems: "center",
                justifyContent: "center",
                fontSize: 11,
                fontWeight: 700,
              }}
            >
              TB
            </span>
            <span style={{ fontSize: 15, fontWeight: 700, letterSpacing: "-0.02em", color: "var(--ink)" }}>
              TB-Guard
            </span>
          </button>

          <nav style={{ display: "flex", flexDirection: "column", gap: 3 }}>
            {nav.map((item) => {
              const isAct = active === item.id || (item.id === "guide" && (active === "guide_install" || active === "guide_fastq"));
              return (
                <button
                  key={item.id}
                  className={`nav-item ${isAct ? "active" : ""}`}
                  onClick={() => onNavigate(item.id)}
                >
                  <Icon
                    name={item.icon}
                    size={15}
                    color={isAct ? "var(--ink)" : "var(--muted)"}
                    strokeWidth={isAct ? 1.7 : 1.4}
                  />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>
        </div>

        <div
          style={{
            borderTop: "1px solid var(--line)",
            padding: "12px 8px 4px",
            display: "flex",
            flexDirection: "column",
            gap: 7,
          }}
        >
          <span style={{ fontSize: 10, fontWeight: 600, color: "var(--subtle)", letterSpacing: "0.06em" }}>
            {t("LOCAL ENVIRONMENT", "LINGKUNGAN LOKAL")}
          </span>
          <StatusDot
            label={env?.container.ok ? env.container.detail.slice(0, 20) : t("Docker not active", "Docker belum aktif")}
            color={env?.container.ok ? "var(--ok)" : "var(--warn)"}
            textColor="var(--muted)"
          />
          <StatusDot
            label={env?.nextflow.ok ? t("Nextflow ready", "Nextflow siap") : t("Nextflow missing", "Nextflow belum ada")}
            color={env?.nextflow.ok ? "var(--ok)" : "var(--warn)"}
            textColor="var(--muted)"
          />
          <StatusDot label="WHO v3 (618cf0ff)" color="var(--ok)" textColor="var(--muted)" />
          <span style={{ fontSize: 11, color: "var(--subtle)", marginTop: 2 }}>
            {t("Research Use Only (RUO)", "Khusus Penelitian (RUO)")}
          </span>
        </div>
      </aside>

      <div className="wb-main">
        <header className="wb-topbar no-print">
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>{topLeft}</div>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <LangSwitch />
            {topRight}
          </div>
        </header>
        <main className={`wb-content ${noPad ? "no-pad" : ""}`}>{children}</main>
      </div>
    </div>
  );
};
