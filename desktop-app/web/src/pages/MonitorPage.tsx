import React, { useState } from "react";
import type { EnvStatus, LiveRun, PageId } from "../types";
import { api } from "../api";
import { useI18n } from "../i18n";
import { WorkbenchShell } from "../components/WorkbenchShell";
import { Icon, StatusDot } from "../components/Icons";

interface Props {
  env: EnvStatus | null;
  activeRun: LiveRun | null;
  onNavigate: (p: PageId) => void;
}

export const MonitorPage: React.FC<Props> = ({ env, activeRun, onNavigate }) => {
  const { t } = useI18n();
  const [showLogs, setShowLogs] = useState(false);

  const stages = [
    { title: t("Validate Input", "Validasi Input"), sub: "Samplesheet v1" },
    { title: t("Read Trimming", "Pembersihan Read"), sub: "fastp & FastQC" },
    { title: t("Quality Gate", "Kontrol Kualitas"), sub: "QC Gate H37Rv" },
    { title: t("WHO v3 Profile", "Profil WHO v3"), sub: "TB-Profiler 7.0.1" },
    { title: t("Heteroresistance", "Heteroresistensi"), sub: "FreeBayes 3–25%" },
    { title: t("Phylogeny & PDF", "Filogenetik & PDF"), sub: "IQ-TREE & Manifest" },
  ];

  const run: LiveRun = activeRun || {
    id: "CRYPTIC-COHORT-30",
    batchId: "CRYPTIC-COHORT-30",
    sampleCount: 30,
    status: "completed",
    progress: 100,
    stageIndex: 5,
    stageLabel: t("Completed — 29 QC passed, 1 QC failed", "Selesai — 29 lolos QC, 1 gagal QC"),
    qcSummary: t("29 passed, 1 failed", "29 lolos, 1 gagal QC"),
    duration: "18m 42s",
    command: "nextflow run main.nf -profile docker --input samplesheet.v1.csv --pdst_file phenotypes.csv -resume",
    logs: [
      "[a1/4f02bc] process > VALIDATE_SAMPLESHEET (30/30) [100%]",
      "[b3/9c11de] process > QC_GATE:EVALUATE_QC_GATE (30/30) [29 PASS, 1 FAIL: ERR2184327]",
      "[e4/8a2c11] process > TBPROFILER_PROFILE (29/29) [100%]",
      "[f7/3d90aa] process > GENERATE_REPORTS (Manifest v1) [100%]",
    ],
  };

  return (
    <WorkbenchShell
      active="monitor"
      onNavigate={onNavigate}
      env={env}
      topLeft={
        <>
          <strong style={{ fontSize: 15 }}>{t("Run Queue", "Antrean Proses")}</strong>
          <StatusDot
            label={run.status === "running" ? t("1 active run", "1 proses aktif") : t("Completed", "Selesai")}
            color={run.status === "running" ? "var(--accent)" : "var(--ok)"}
            textColor="var(--muted)"
          />
        </>
      }
      topRight={
        run.status === "running" ? (
          <button className="btn btn-danger" onClick={() => api.stopRun(run.id)}>
            <Icon name="pause" size={14} color="var(--err)" />
            <span>{t("Stop (-resume safe)", "Hentikan (-resume aman)")}</span>
          </button>
        ) : (
          <button className="btn btn-primary" onClick={() => onNavigate("results")}>
            {t("Open Results & Drugs →", "Buka Hasil & Obat →")}
          </button>
        )
      }
    >
      <div style={{ display: "flex", flexDirection: "column", gap: 24, maxWidth: 1120 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-end" }}>
          <div>
            <h1 className="mono" style={{ margin: "0 0 4px", fontSize: 20, fontWeight: 700 }}>{run.batchId}</h1>
            <span style={{ fontSize: 13, color: "var(--muted)" }}>
              {t("Elapsed", "Durasi")} {run.duration} · {run.stageLabel} · {run.progress}%
            </span>
          </div>
          <span style={{ fontSize: 12, color: "var(--muted)" }}>
            {t("Cache enabled (-resume): safe to pause anytime", "Cache aktif (-resume): aman dijeda kapan saja")}
          </span>
        </div>

        <div style={{ height: 5, background: "var(--bg-hover)", borderRadius: 99, overflow: "hidden" }}>
          <div style={{ width: `${run.progress}%`, height: "100%", background: "var(--accent)", transition: "width 0.3s ease" }} />
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(6, 1fr)", gap: 12 }}>
          {stages.map((st, idx) => {
            const done = run.status === "completed" || idx < run.stageIndex;
            const active = run.status === "running" && idx === run.stageIndex;
            return (
              <div key={st.title} style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <span
                    style={{
                      width: 20,
                      height: 20,
                      borderRadius: 99,
                      display: "inline-flex",
                      alignItems: "center",
                      justifyContent: "center",
                      background: done ? "var(--ok)" : active ? "var(--accent-soft)" : "#fff",
                      border: done ? "none" : active ? "2px solid var(--accent)" : "1.5px solid var(--line-strong)",
                    }}
                  >
                    {done && <Icon name="check" size={11} color="#fff" strokeWidth={2.2} />}
                    {active && <span style={{ width: 7, height: 7, borderRadius: 99, background: "var(--accent)" }} />}
                  </span>
                  {idx < stages.length - 1 && (
                    <div style={{ flex: 1, height: 2, background: done ? "var(--ok)" : "var(--line)" }} />
                  )}
                </div>
                <strong style={{ fontSize: 13, color: active ? "var(--accent)" : done ? "var(--ink)" : "var(--muted)" }}>{st.title}</strong>
                <span style={{ fontSize: 12, color: "var(--muted)" }}>{st.sub}</span>
              </div>
            );
          })}
        </div>

        <div>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", paddingBottom: 12, borderBottom: "1px solid var(--line)" }}>
            <strong style={{ fontSize: 14 }}>{t("Per-Sample Status Summary", "Ringkasan Status Sampel")}</strong>
            <button
              onClick={() => setShowLogs((v) => !v)}
              style={{ border: "none", background: "none", color: "var(--muted)", fontWeight: 600, fontSize: 12, cursor: "pointer" }}
            >
              {showLogs ? t("Hide Nextflow technical logs ▴", "Sembunyikan log teknis Nextflow ▴") : t("Show Nextflow technical logs ▾", "Lihat log teknis Nextflow ▾")}
            </button>
          </div>

          {showLogs && (
            <pre className="mono" style={{ margin: "12px 0", padding: 14, background: "var(--bg-pane)", border: "1px solid var(--line)", borderRadius: 6, fontSize: 11.5, maxHeight: 200, overflowY: "auto", color: "var(--body)" }}>
              {run.logs.join("\n")}
            </pre>
          )}

          <table className="flat-table">
            <thead>
              <tr>
                <th>{t("Sample ID", "ID Sampel")}</th>
                <th>{t("Depth", "Kedalaman")}</th>
                <th>{t("10× Cov", "Cakupan 10×")}</th>
                <th>Status</th>
                <th>{t("Details", "Keterangan")}</th>
              </tr>
            </thead>
            <tbody>
              {[
                { id: "ERR2184327", dep: "110×", cov: "87.3%", st: t("QC Failed", "Gagal QC"), err: true, msg: t("Genome ≥10× breadth below 95% (GC-bias dropout). Bypassed resistance profiling.", "Cakupan genom 10× di bawah 95% (GC-bias). Dilewati dari profil resistensi.") },
                { id: "ERR4813953", dep: "108×", cov: "99.0%", st: t("Done", "Selesai"), err: false, msg: t("MDR-TB · Exploratory heteroresistance embB p.Gln497Arg (9.18% AF) flagged.", "MDR-TB · Varian heteroresistensi embB p.Gln497Arg (9.18% AF) tercatat.") },
                { id: "ERR4796869", dep: "90×", cov: "99.2%", st: t("Done", "Selesai"), err: false, msg: t("Pre-XDR-TB · 9 WHO v3 resistance variants detected.", "Pre-XDR-TB · 9 varian resistensi WHO v3 terdeteksi.") },
                { id: "ERR4813274", dep: "132×", cov: "99.1%", st: t("Done", "Selesai"), err: false, msg: t("MDR-TB · 2 sub-clonal heteroresistance flags recorded.", "MDR-TB · 2 tanda heteroresistensi sub-klonal.") },
                { id: "ERR4809063", dep: "94×", cov: "98.9%", st: t("Done", "Selesai"), err: false, msg: t("Susceptible · 0 resistance variants detected.", "Sensitif · 0 varian resistensi terdeteksi.") },
              ].map((row) => (
                <tr key={row.id}>
                  <td className="mono" style={{ fontWeight: 600, color: "var(--ink)" }}>{row.id}</td>
                  <td className="mono">{row.dep}</td>
                  <td className="mono" style={{ color: row.err ? "var(--err)" : undefined, fontWeight: row.err ? 600 : 400 }}>{row.cov}</td>
                  <td><StatusDot label={row.st} color={row.err ? "var(--err)" : "var(--ok)"} textColor={row.err ? "var(--err)" : "var(--ink)"} /></td>
                  <td style={{ color: row.err ? "var(--err)" : "var(--body)" }}>{row.msg}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </WorkbenchShell>
  );
};
