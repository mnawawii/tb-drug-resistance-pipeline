import React, { useEffect, useRef, useState } from "react";
import type { EnvStatus, PageId, RunSummary } from "../types";
import { api } from "../api";
import { useI18n } from "../i18n";
import { WorkbenchShell } from "../components/WorkbenchShell";
import { Icon, StatusDot } from "../components/Icons";
import { useToast } from "../components/Toast";

interface Props {
  env: EnvStatus | null;
  runs: RunSummary[];
  onNavigate: (p: PageId) => void;
  onOpenRun: (runId: string, isRunning: boolean) => void;
  onDeleteRun: (runId: string) => Promise<void>;
  onRefreshRuns: () => void;
  onRunSmokeTest: () => void;
}

const HOLD_MS = 1500;

export const HomePage: React.FC<Props> = ({ env, runs, onNavigate, onOpenRun, onDeleteRun, onRefreshRuns, onRunSmokeTest }) => {
  const { t } = useI18n();
  const { showToast } = useToast();
  const [query, setQuery] = useState("");
  const [pendingDelete, setPendingDelete] = useState<RunSummary | null>(null);
  const [holdPct, setHoldPct] = useState(0);
  const [deleting, setDeleting] = useState(false);
  const holdStartRef = useRef<number | null>(null);
  const rafRef = useRef<number | null>(null);

  const filtered = runs.filter((r) => r.batchId.toLowerCase().includes(query.toLowerCase()));

  const cancelHold = () => {
    holdStartRef.current = null;
    if (rafRef.current != null) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    setHoldPct(0);
  };

  useEffect(() => {
    return () => {
      if (rafRef.current != null) cancelAnimationFrame(rafRef.current);
    };
  }, []);

  const startHold = () => {
    if (!pendingDelete || deleting) return;
    holdStartRef.current = performance.now();
    const tick = (now: number) => {
      if (holdStartRef.current == null) return;
      const elapsed = now - holdStartRef.current;
      const pct = Math.min(100, (elapsed / HOLD_MS) * 100);
      setHoldPct(pct);
      if (pct >= 100) {
        const target = pendingDelete;
        holdStartRef.current = null;
        rafRef.current = null;
        setDeleting(true);
        onDeleteRun(target.id)
          .then(() => {
            showToast(t(`Deleted batch "${target.batchId}".`, `Batch "${target.batchId}" berhasil dihapus.`), "ok");
          })
          .catch(() => {
            showToast(t("Failed to delete batch.", "Gagal menghapus batch."), "err");
          })
          .finally(() => {
            setDeleting(false);
            setPendingDelete(null);
            setHoldPct(0);
          });
        return;
      }
      rafRef.current = requestAnimationFrame(tick);
    };
    rafRef.current = requestAnimationFrame(tick);
  };

  const handleDownloadManifest = (runId: string) => {
    const a = document.createElement("a");
    a.href = `/api/manifest?runId=${encodeURIComponent(runId)}`;
    a.download = `batch_${runId}.manifest.v1.json`;
    a.click();
    showToast(t(`Downloading batch_${runId}.manifest.v1.json`, `Mengunduh batch_${runId}.manifest.v1.json`), "info");
  };

  const handleCleanCache = async (r: RunSummary) => {
    try {
      const res = await api.cleanRunCache(r.id);
      if (res.ok) {
        showToast(
          t(`Cleared Nextflow work/ cache for "${r.batchId}" (results preserved).`, `Cache work/ untuk "${r.batchId}" dibersihkan (hasil & laporan tetap aman).`),
          "ok"
        );
        onRefreshRuns();
      } else {
        showToast(t("Could not clean work/ cache.", "Gagal membersihkan cache work/."), "err");
      }
    } catch {
      showToast(t("Could not clean work/ cache.", "Gagal membersihkan cache work/."), "err");
    }
  };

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
            {t("Choose a data source below or manage your saved analysis runs.", "Pilih sumber data di bawah ini atau kelola riwayat hasil analisis yang tersimpan.")}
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
              {t("Select local paired-end reads (_R1/_R2) for automated WGS or tNGS profiling.", "Pilih file sekuensing lokal (_R1/_R2) untuk analisis WGS atau tNGS otomatis.")}
            </p>
          </button>

          <div style={{ background: "var(--line)" }} />

          <button
            onClick={() => onNavigate("guide_fastq")}
            style={{ padding: "18px 22px", textAlign: "left", border: "none", background: "transparent", cursor: "pointer" }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 6 }}>
              <Icon name="download" size={16} color="var(--ink)" />
              <strong style={{ fontSize: 14, color: "var(--ink)" }}>{t("Download Sample FASTQ", "Unduh File FASTQ Contoh")}</strong>
            </div>
            <p style={{ margin: 0, fontSize: 13, color: "var(--muted)", lineHeight: 1.5 }}>
              {t("Get the bundled synthetic H37Rv paired FASTQ files from the User Guide to try running a test yourself.", "Unduh pasangan file FASTQ sintetis H37Rv dari Panduan untuk mencoba menjalankan analisis sendiri.")}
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
        </div>

        <div>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
            <strong style={{ fontSize: 16 }}>
              {t("Saved Runs", "Riwayat Analisis Tersimpan")} ({runs.length})
            </strong>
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

          {filtered.length === 0 ? (
            <div
              style={{
                border: "1px dashed var(--line-strong)",
                borderRadius: 8,
                padding: "36px 24px",
                textAlign: "center",
                background: "var(--bg-pane)",
              }}
            >
              <strong style={{ fontSize: 14, display: "block", marginBottom: 6 }}>
                {runs.length === 0
                  ? t("No analysis runs yet", "Belum ada riwayat analisis")
                  : t("No batches match your search", "Tidak ada batch yang cocok dengan pencarian")}
              </strong>
              <p style={{ margin: "0 auto 16px", fontSize: 13, color: "var(--muted)", maxWidth: 460, lineHeight: 1.55 }}>
                {runs.length === 0
                  ? t(
                      "Download the bundled sample FASTQ pair in the User Guide or open your own FASTQ folder to start your first analysis. All results are saved automatically on disk.",
                      "Unduh pasangan file FASTQ contoh di Panduan Penggunaan atau pilih folder FASTQ Anda sendiri untuk memulai analisis pertama. Semua hasil tersimpan otomatis di disk."
                    )
                  : t("Try a different batch name filter.", "Coba kata kunci nama batch yang lain.")}
              </p>
              {runs.length === 0 && (
                <div style={{ display: "inline-flex", gap: 10 }}>
                  <button className="btn btn-primary btn-sm" onClick={() => onNavigate("guide_fastq")}>
                    <Icon name="download" size={13} color="#fff" />
                    <span>{t("Download Sample FASTQ", "Unduh FASTQ Contoh")}</span>
                  </button>
                  <button className="btn btn-outline btn-sm" onClick={() => onNavigate("new")}>
                    <span>{t("New Analysis", "Analisis Baru")}</span>
                  </button>
                </div>
              )}
            </div>
          ) : (
            <table className="flat-table">
              <thead>
                <tr>
                  <th>{t("Batch Name", "Nama Batch")}</th>
                  <th>{t("Samples", "Jumlah")}</th>
                  <th>{t("Quality Control", "Kontrol Kualitas")}</th>
                  <th>{t("Summary", "Ringkasan Hasil")}</th>
                  <th>{t("Status", "Status")}</th>
                  <th>{t("Duration", "Durasi")}</th>
                  <th style={{ textAlign: "right" }}>{t("Actions", "Aksi")}</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((r) => (
                  <tr key={r.id}>
                    <td
                      className="mono"
                      style={{ fontWeight: 600, color: "var(--ink)", cursor: r.hasManifest || r.status === "running" ? "pointer" : "default" }}
                      onClick={() => (r.hasManifest || r.status === "running") && onOpenRun(r.id, r.status === "running")}
                    >
                      {r.batchId}
                    </td>
                    <td>{r.sampleCount} {t("samples", "sampel")}</td>
                    <td>{r.qcSummary}</td>
                    <td style={{ color: "var(--ink)" }}>{r.resultSummary}</td>
                    <td>
                      <StatusDot
                        label={
                          r.status === "running"
                            ? t("Running", "Berjalan")
                            : r.status === "failed"
                              ? t("Failed", "Gagal")
                              : r.status === "stopped"
                                ? t("Stopped", "Dijeda")
                                : t("Completed", "Selesai")
                        }
                        color={
                          r.status === "running"
                            ? "var(--accent)"
                            : r.status === "failed"
                              ? "var(--err)"
                              : r.status === "stopped"
                                ? "var(--warn)"
                                : "var(--ok)"
                        }
                        textColor="var(--ink)"
                      />
                    </td>
                    <td className="mono" style={{ color: "var(--muted)" }}>{r.duration}</td>
                    <td style={{ textAlign: "right", whiteSpace: "nowrap" }}>
                      <div style={{ display: "inline-flex", gap: 6, alignItems: "center" }}>
                        {(r.hasManifest || r.status === "running") && (
                          <button
                            className="btn btn-outline btn-sm"
                            style={{ padding: "4px 9px", fontSize: 11.5 }}
                            onClick={() => onOpenRun(r.id, r.status === "running")}
                          >
                            {r.status === "running" ? t("Monitor", "Pantau") : t("Results", "Hasil")}
                          </button>
                        )}
                        <button
                          className="btn btn-outline btn-sm"
                          style={{ padding: "4px 9px", fontSize: 11.5 }}
                          title={t("Open results folder", "Buka folder hasil")}
                          onClick={() => api.openRunFolder(r.id)}
                        >
                          {t("Folder", "Folder")}
                        </button>
                        {r.hasManifest && (
                          <button
                            className="btn btn-outline btn-sm"
                            style={{ padding: "4px 9px", fontSize: 11.5 }}
                            title={t("Download Manifest v1 JSON", "Unduh Manifest v1 JSON")}
                            onClick={() => handleDownloadManifest(r.id)}
                          >
                            JSON
                          </button>
                        )}
                        {r.hasWorkCache && r.status !== "running" && (
                          <button
                            className="btn btn-outline btn-sm"
                            style={{ padding: "4px 9px", fontSize: 11.5 }}
                            title={t("Remove Nextflow work/ cache to free disk space while keeping results", "Hapus cache work/ Nextflow untuk menghemat disk tanpa menghapus hasil")}
                            onClick={() => handleCleanCache(r)}
                          >
                            {t("Clean Cache", "Hapus Cache")}
                          </button>
                        )}
                        <button
                          className="btn btn-danger btn-sm"
                          style={{ padding: "4px 9px", fontSize: 11.5 }}
                          onClick={() => {
                            cancelHold();
                            setPendingDelete(r);
                          }}
                        >
                          {t("Delete", "Hapus")}
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>

      {/* Hold-to-Confirm Delete Modal */}
      {pendingDelete && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="delete-modal-title"
          onClick={() => {
            if (!deleting) {
              cancelHold();
              setPendingDelete(null);
            }
          }}
          style={{
            position: "fixed",
            inset: 0,
            zIndex: 50,
            background: "rgba(20, 20, 19, 0.45)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            padding: 20,
          }}
        >
          <div
            onClick={(e) => e.stopPropagation()}
            style={{
              width: "100%",
              maxWidth: 440,
              background: "#fff",
              borderRadius: 10,
              border: "1px solid var(--line)",
              padding: 24,
              boxShadow: "0 16px 40px rgba(0, 0, 0, 0.16)",
              display: "flex",
              flexDirection: "column",
              gap: 14,
            }}
          >
            <div>
              <strong id="delete-modal-title" style={{ fontSize: 16, display: "block", marginBottom: 6 }}>
                {t("Delete Analysis Run?", "Hapus Riwayat Analisis?")}
              </strong>
              <p style={{ margin: 0, fontSize: 13, color: "var(--body)", lineHeight: 1.55 }}>
                {t(
                  `This will permanently remove batch "${pendingDelete.batchId}" along with its manifests, Nextflow work cache, and generated reports from disk.`,
                  `Tindakan ini akan menghapus permanen batch "${pendingDelete.batchId}" beserta manifest, cache Nextflow, dan seluruh laporan yang dihasilkan dari disk.`
                )}
              </p>
            </div>

            <div style={{ display: "flex", gap: 10, justifyContent: "flex-end", marginTop: 6 }}>
              <button
                className="btn btn-outline"
                disabled={deleting}
                onClick={() => {
                  cancelHold();
                  setPendingDelete(null);
                }}
              >
                {t("Cancel", "Batal")}
              </button>

              <button
                type="button"
                disabled={deleting}
                onPointerDown={startHold}
                onPointerUp={cancelHold}
                onPointerLeave={cancelHold}
                onPointerCancel={cancelHold}
                onKeyDown={(e) => {
                  if ((e.key === " " || e.key === "Enter") && !e.repeat) {
                    e.preventDefault();
                    startHold();
                  }
                }}
                onKeyUp={cancelHold}
                style={{
                  position: "relative",
                  overflow: "hidden",
                  minWidth: 210,
                  padding: "9px 16px",
                  borderRadius: 6,
                  border: "1px solid #b91c1c",
                  background: "#fef2f2",
                  color: holdPct > 45 ? "#ffffff" : "#991b1b",
                  fontSize: 13,
                  fontWeight: 600,
                  cursor: deleting ? "wait" : "pointer",
                  userSelect: "none",
                  transition: "color 0.1s ease",
                }}
              >
                <span
                  aria-hidden="true"
                  style={{
                    position: "absolute",
                    left: 0,
                    top: 0,
                    bottom: 0,
                    width: `${holdPct}%`,
                    background: "#b91c1c",
                    transition: holdPct === 0 ? "width 0.15s ease" : "none",
                  }}
                />
                <span style={{ position: "relative", zIndex: 1 }}>
                  {deleting
                    ? t("Deleting...", "Menghapus...")
                    : holdPct > 0
                      ? t(`Keep holding... ${Math.round(holdPct)}%`, `Tahan terus... ${Math.round(holdPct)}%`)
                      : t("Hold 1.5s to Delete", "Tahan 1,5 dtk untuk Hapus")}
                </span>
              </button>
            </div>
          </div>
        </div>
      )}
    </WorkbenchShell>
  );
};
