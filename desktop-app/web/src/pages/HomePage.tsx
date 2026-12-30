import React, { useState } from "react";
import type { EnvStatus, PageId, RunSummary } from "../types";
import { useI18n } from "../i18n";
import { WorkbenchShell } from "../components/WorkbenchShell";
import { Icon, StatusDot } from "../components/Icons";

interface Props {
  env: EnvStatus | null;
  runs: RunSummary[];
  onNavigate: (p: PageId) => void;
  onOpenRun: (batchId: string, isRunning: boolean) => void;
  onRunSmokeTest: () => void;
}

export const HomePage: React.FC<Props> = ({ env, runs, onNavigate, onOpenRun, onRunSmokeTest }) => {
  const { t } = useI18n();
  const [query, setQuery] = useState("");
  const filtered = runs.filter((r) => r.batchId.toLowerCase().includes(query.toLowerCase()));

  return (
    <WorkbenchShell
      active="home"
      onNavigate={onNavigate}
      env={env}
      topLeft={
        <>
          <strong style={{ fontSize: 15 }}>{t("Overview", "Ringkasan")}</strong>
          <span style={{ fontSize: 12, color: "var(--muted)" }}>
            · {t("Research Use Only — Not for clinical diagnosis", "Tidak untuk diagnosis klinis (Research Use Only)")}
          </span>
        </>
      }
      topRight={
        <button className="btn btn-primary" onClick={() => onNavigate("new")}>
          <Icon name="plus" size={14} color="#fff" />
          <span>{t("New Analysis", "Analisis Baru")}</span>
        </button>
      }
    >
      <div style={{ display: "flex", flexDirection: "column", gap: 24, maxWidth: 1120 }}>
        <div>
          <h1 style={{ margin: "0 0 4px", fontSize: 22, fontWeight: 700, letterSpacing: "-0.02em" }}>
            {t("Start TB Resistance Analysis", "Mulai Analisis Resistensi TB")}
          </h1>
          <p style={{ margin: 0, fontSize: 14, color: "var(--muted)" }}>
            {t("Choose a data source below or reopen a previous analysis run.", "Pilih sumber data di bawah ini atau buka kembali hasil analisis sebelumnya.")}
          </p>
        </div>

        <div
          style={{
            display: "grid",
            gridTemplateColumns: "1fr 1px 1fr 1px 1fr",
            background: "var(--bg-pane)",
            border: "1px solid var(--line)",
            borderRadius: 8,
            overflow: "hidden",
          }}
        >
          <button
            onClick={() => onNavigate("new")}
            style={{ padding: "18px 22px", textAlign: "left", border: "none", background: "transparent", cursor: "pointer" }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 6 }}>
              <Icon name="folder" size={16} color="var(--ink)" />
              <strong style={{ fontSize: 14, color: "var(--ink)" }}>{t("Open FASTQ Folder", "Buka Folder FASTQ")}</strong>
            </div>
            <p style={{ margin: 0, fontSize: 13, color: "var(--muted)", lineHeight: 1.5 }}>
              {t("Select local paired-end reads (_R1/_R2) for automated profiling.", "Pilih file sekuensing lokal (_R1/_R2) untuk dianalisis otomatis.")}
            </p>
          </button>

          <div style={{ background: "var(--line)" }} />

          <button
            onClick={onRunSmokeTest}
            style={{ padding: "18px 22px", textAlign: "left", border: "none", background: "transparent", cursor: "pointer" }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 6 }}>
              <Icon name="flask" size={16} color="var(--ink)" />
              <strong style={{ fontSize: 14, color: "var(--ink)" }}>{t("Quick Smoke Test (H37Rv)", "Uji Coba Cepat (H37Rv)")}</strong>
            </div>
            <p style={{ margin: 0, fontSize: 13, color: "var(--muted)", lineHeight: 1.5 }}>
              {t("2-minute synthetic check to verify Docker & pipeline execution.", "Simulasi 2 menit untuk memastikan Docker & pipeline berjalan normal.")}
            </p>
          </button>

          <div style={{ background: "var(--line)" }} />

          <button
            onClick={() => onOpenRun("CRYPTIC-BENCHMARK-30", false)}
            style={{ padding: "18px 22px", textAlign: "left", border: "none", background: "transparent", cursor: "pointer" }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 6 }}>
              <Icon name="db" size={16} color="var(--ink)" />
              <strong style={{ fontSize: 14, color: "var(--ink)" }}>{t("Load CRyPTIC Cohort (30)", "Muat Kohort CRyPTIC (30)")}</strong>
            </div>
            <p style={{ margin: 0, fontSize: 13, color: "var(--muted)", lineHeight: 1.5 }}>
              {t("Explore the 30-isolate public benchmark with pDST validation.", "Buka dataset publik 30 isolat lengkap dengan data kultur pDST.")}
            </p>
          </button>
        </div>

        <div>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
            <strong style={{ fontSize: 16 }}>{t("Recent Runs", "Riwayat Analisis")}</strong>
            <div
              style={{
                display: "flex",
                alignItems: "center",
                gap: 8,
                background: "var(--bg-pane)",
                border: "1px solid var(--line)",
                borderRadius: 6,
                padding: "6px 10px",
                width: 240,
              }}
            >
              <Icon name="search" size={13} color="var(--subtle)" />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={t("Search batch...", "Cari batch...")}
                style={{ border: "none", background: "transparent", outline: "none", fontSize: 12, width: "100%", color: "var(--ink)" }}
              />
            </div>
          </div>

          <table className="flat-table">
            <thead>
              <tr>
                <th>{t("Batch Name", "Nama Batch")}</th>
                <th>{t("Samples", "Jumlah")}</th>
                <th>{t("Quality Control", "Kontrol Kualitas")}</th>
                <th>{t("Summary", "Ringkasan Hasil")}</th>
                <th>{t("Status", "Status")}</th>
                <th style={{ textAlign: "right" }}>{t("Duration", "Durasi")}</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((r) => (
                <tr key={r.id} className="clickable" onClick={() => onOpenRun(r.batchId, r.status === "running")}>
                  <td className="mono" style={{ fontWeight: 600, color: "var(--ink)" }}>{r.batchId}</td>
                  <td>{r.sampleCount} {t("samples", "sampel")}</td>
                  <td>{r.qcSummary}</td>
                  <td style={{ color: "var(--ink)" }}>{r.resultSummary}</td>
                  <td>
                    <StatusDot
                      label={r.status === "running" ? t("Running", "Berjalan") : r.status === "failed" ? t("Failed", "Gagal") : t("Completed", "Selesai")}
                      color={r.status === "running" ? "var(--accent)" : r.status === "failed" ? "var(--err)" : "var(--ok)"}
                      textColor="var(--ink)"
                    />
                  </td>
                  <td className="mono" style={{ textAlign: "right", color: "var(--muted)" }}>{r.duration}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </WorkbenchShell>
  );
};
