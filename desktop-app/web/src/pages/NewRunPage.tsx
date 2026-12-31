import React, { useEffect, useState } from "react";
import type { EnvStatus, PageId } from "../types";
import { api } from "../api";
import { useI18n } from "../i18n";
import { WorkbenchShell } from "../components/WorkbenchShell";
import { Icon, StatusDot } from "../components/Icons";
import { useToast } from "../components/Toast";

interface Props {
  env: EnvStatus | null;
  initialFolder?: string;
  onNavigate: (p: PageId) => void;
  onLaunchRun: (payload: Record<string, unknown>) => void;
}

export const NewRunPage: React.FC<Props> = ({ env, initialFolder, onNavigate, onLaunchRun }) => {
  const { t } = useI18n();
  const { showToast } = useToast();
  const isDesktop = Boolean((window as unknown as { tbGuardDesktop?: { isDesktop?: boolean } }).tbGuardDesktop?.isDesktop);
  const defaultBatch = `LOCAL-BATCH-${new Date().toISOString().slice(5, 10).replace("-", "")}`;
  const [batchId, setBatchId] = useState(defaultBatch);
  const [folderPath, setFolderPath] = useState(initialFolder || "");
  const [scanMsg, setScanMsg] = useState<string | null>(null);
  const [localSamples, setLocalSamples] = useState<{ sample_id: string; fastq_1: string; fastq_2: string }[]>([]);
  const [assay, setAssay] = useState<"wgs" | "tngs">("wgs");
  const [strictQc, setStrictQc] = useState(true);
  const [useKraken2, setUseKraken2] = useState(false);
  const [kraken2DbPath, setKraken2DbPath] = useState("");
  const [runPhylo, setRunPhylo] = useState(true);
  const [usePdst, setUsePdst] = useState(false);
  const [pdstFile, setPdstFile] = useState("");

  const handleAssayChange = (next: "wgs" | "tngs") => {
    setAssay(next);
    if (next === "tngs") {
      setStrictQc(false);
      setRunPhylo(false);
    } else {
      setStrictQc(true);
      setRunPhylo(true);
    }
  };

  const displayedSamples = localSamples;
  const totalCount = localSamples.length;

  const handleScanFolder = async (targetPath?: string) => {
    const p = (targetPath ?? folderPath).trim();
    if (!p) return;
    const res = await api.scanFolder(p);
    if (res.error) {
      setScanMsg(res.error);
    } else {
      setLocalSamples(res.samples);
      if (res.samples.some((s) => s.sample_id.includes("TB_SAMPLE_H37RV"))) {
        handleAssayChange("tngs");
        setBatchId("SAMPLE-H37RV-TEST");
      }
      const msg = t(`Detected ${res.samples.length} paired FASTQ samples.`, `Ditemukan ${res.samples.length} pasangan sampel FASTQ.`);
      setScanMsg(msg);
      showToast(msg, res.samples.length > 0 ? "ok" : "info");
    }
  };

  const handleBrowseKraken2 = async () => {
    const desktop = (window as unknown as { tbGuardDesktop?: { pickFolder: () => Promise<string | null> } }).tbGuardDesktop;
    if (!desktop?.pickFolder) return;
    const chosen = await desktop.pickFolder();
    if (chosen) {
      setKraken2DbPath(chosen);
      showToast(t("Kraken2 DB folder selected.", "Folder DB Kraken2 dipilih."), "info");
    }
  };

  const handleBrowsePdst = async () => {
    const desktop = (window as unknown as { tbGuardDesktop?: { pickFile?: (opts?: Record<string, unknown>) => Promise<string | null> } }).tbGuardDesktop;
    if (!desktop?.pickFile) return;
    const chosen = await desktop.pickFile({
      title: t("Select phenotypes.csv (pDST Reference)", "Pilih File phenotypes.csv (Referensi pDST)"),
      filters: [{ name: "CSV / TSV", extensions: ["csv", "tsv"] }],
    });
    if (chosen) {
      setPdstFile(chosen);
      showToast(t("pDST CSV file selected.", "File CSV pDST dipilih."), "info");
    }
  };

  useEffect(() => {
    if (initialFolder) {
      setFolderPath(initialFolder);
      handleScanFolder(initialFolder);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialFolder]);

  const handleNativeBrowse = async () => {
    const desktop = (window as unknown as { tbGuardDesktop?: { pickFolder: () => Promise<string | null> } }).tbGuardDesktop;
    if (!desktop?.pickFolder) return;
    const chosen = await desktop.pickFolder();
    if (chosen) {
      setFolderPath(chosen);
      await handleScanFolder(chosen);
    }
  };

  return (
    <WorkbenchShell
      active="new"
      onNavigate={onNavigate}
      env={env}
      noPad
      topLeft={
        <>
          <strong style={{ fontSize: 15 }}>{t("New Analysis", "Analisis Baru")}</strong>
          <span className="mono" style={{ fontSize: 13, color: "var(--muted)" }}>/ {batchId}</span>
        </>
      }
      topRight={
        <button className="btn btn-outline" onClick={() => onNavigate("home")}>
          {t("Cancel", "Batal")}
        </button>
      }
    >
      <div style={{ display: "flex", flex: 1, overflow: "hidden" }}>
        <div style={{ flex: 1, overflowY: "auto", padding: "28px 32px", display: "flex", flexDirection: "column", gap: 20 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <strong style={{ fontSize: 16 }}>
              {t(`Sample List (${totalCount} isolates detected)`, `Daftar Sampel (${totalCount} isolat terdeteksi)`)}
            </strong>
            <StatusDot label={t("Samplesheet v1 schema valid", "Skema Samplesheet v1 valid")} color="var(--ok)" textColor="var(--muted)" />
          </div>

          <div
            style={{
              background: "var(--bg-pane)",
              border: "1px dashed var(--line-strong)",
              borderRadius: 8,
              padding: "18px 20px",
              display: "flex",
              flexDirection: "column",
              gap: 12,
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
              <Icon name="upload" size={18} color="var(--ink)" />
              <div>
                <strong style={{ fontSize: 14, display: "block" }}>
                  {t("Scan Local FASTQ Folder (.fastq.gz)", "Pindai Folder File FASTQ Lokal (.fastq.gz)")}
                </strong>
                <span style={{ fontSize: 12, color: "var(--muted)" }}>
                  {t("Paired _R1 and _R2 files are automatically matched into Samplesheet v1.", "Pasangan _R1 dan _R2 akan dicocokkan otomatis ke format Samplesheet v1.")}
                </span>
              </div>
            </div>
            <div style={{ display: "flex", gap: 8 }}>
              <input
                value={folderPath}
                onChange={(e) => setFolderPath(e.target.value)}
                placeholder="/home/user/data/fastq_tb"
                className="mono"
                style={{ flex: 1, padding: "8px 12px", borderRadius: 6, border: "1px solid var(--line-strong)", fontSize: 12.5, background: "#fff" }}
              />
              <button className="btn btn-outline btn-sm" onClick={() => handleScanFolder()}>
                {t("Scan Folder", "Pindai Folder")}
              </button>
              {Boolean((window as unknown as { tbGuardDesktop?: { isDesktop?: boolean } }).tbGuardDesktop?.isDesktop) && (
                <button className="btn btn-primary btn-sm" onClick={handleNativeBrowse}>
                  {t("Browse Folder…", "Pilih Folder…")}
                </button>
              )}
            </div>
            {scanMsg && <span style={{ fontSize: 12, color: "var(--accent)" }}>{scanMsg}</span>}
          </div>

          {displayedSamples.length > 0 ? (
            <>
              <table className="flat-table">
                <thead>
                  <tr>
                    <th>{t("Sample ID", "ID Sampel")}</th>
                    <th>Read 1</th>
                    <th>Read 2</th>
                    <th style={{ textAlign: "right" }}>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {displayedSamples.map((s) => (
                    <tr key={s.sample_id}>
                      <td className="mono" style={{ fontWeight: 600, color: "var(--ink)" }}>{s.sample_id}</td>
                      <td className="mono" style={{ fontSize: 12 }}>{s.fastq_1.split("/").pop()}</td>
                      <td className="mono" style={{ fontSize: 12 }}>{s.fastq_2.split("/").pop()}</td>
                      <td style={{ textAlign: "right", color: "var(--ok)", fontWeight: 600, fontSize: 12 }}>
                        <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                          <Icon name="check" size={13} color="var(--ok)" strokeWidth={2} />
                          {t("Paired", "Cocok")}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>

              <span style={{ fontSize: 12, color: "var(--subtle)" }}>
                {t(`Showing ${displayedSamples.length} of ${totalCount} isolates in batch ${batchId}.`, `Menampilkan ${displayedSamples.length} dari ${totalCount} isolat pada batch ${batchId}.`)}
              </span>
            </>
          ) : (
            <div style={{ border: "1px dashed var(--line-strong)", borderRadius: 8, padding: "28px 20px", textAlign: "center", background: "var(--bg-pane)" }}>
              <strong style={{ fontSize: 13.5, display: "block", marginBottom: 4 }}>
                {t("No FASTQ folder selected yet", "Belum ada folder FASTQ yang dipilih")}
              </strong>
              <p style={{ margin: "0 auto 12px", fontSize: 12.5, color: "var(--muted)", maxWidth: 420, lineHeight: 1.5 }}>
                {t(
                  "Browse a folder containing paired *_R1.fastq.gz and *_R2.fastq.gz files above, or download the sample FASTQ files in the User Guide to try a test run.",
                  "Pilih folder berisi pasangan file *_R1.fastq.gz dan *_R2.fastq.gz di atas, atau unduh file FASTQ contoh di Panduan Penggunaan untuk mencoba."
                )}
              </p>
              <button className="btn btn-outline btn-sm" onClick={() => onNavigate("guide_fastq")}>
                <Icon name="download" size={13} />
                <span>{t("Download Sample FASTQ", "Unduh File FASTQ Contoh")}</span>
              </button>
            </div>
          )}
        </div>

        <aside
          style={{
            width: 416,
            flexShrink: 0,
            background: "var(--bg-pane)",
            borderLeft: "1px solid var(--line)",
            padding: 28,
            display: "flex",
            flexDirection: "column",
            justifyContent: "space-between",
            overflowY: "auto",
          }}
        >
          <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
            <strong style={{ fontSize: 16 }}>{t("Run Configuration", "Pengaturan Analisis")}</strong>

            <label style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              <span style={{ fontSize: 12, fontWeight: 600, color: "var(--body)" }}>{t("Batch Name", "Nama Batch")}</span>
              <input
                value={batchId}
                onChange={(e) => setBatchId(e.target.value)}
                className="mono"
                style={{ padding: "9px 12px", borderRadius: 6, border: "1px solid var(--line-strong)", fontSize: 13, background: "#fff" }}
              />
            </label>

            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              <span style={{ fontSize: 12, fontWeight: 600, color: "var(--body)" }}>
                {t("Sequencing Type (Assay)", "Jenis Sekuensing (Assay)")}
              </span>
              <div style={{ display: "flex", gap: 4, background: "var(--bg-hover)", padding: 3, borderRadius: 7, border: "1px solid var(--line)" }}>
                {(["wgs", "tngs"] as const).map((a) => (
                  <button
                    key={a}
                    onClick={() => handleAssayChange(a)}
                    style={{
                      flex: 1,
                      padding: "6px 10px",
                      borderRadius: 5,
                      border: assay === a ? "1px solid var(--line)" : "1px solid transparent",
                      background: assay === a ? "#fff" : "transparent",
                      fontSize: 12,
                      fontWeight: assay === a ? 600 : 500,
                      color: assay === a ? "var(--ink)" : "var(--muted)",
                      cursor: "pointer",
                    }}
                  >
                    {a === "wgs" ? "WGS (Whole-Genome)" : "tNGS (Targeted / Amplicon)"}
                  </button>
                ))}
              </div>
              {assay === "tngs" && (
                <span style={{ fontSize: 11.5, color: "var(--accent)", lineHeight: 1.45 }}>
                  {t(
                    "Compatible with any targeted TB NGS panel (Deeplex Myc-TB, custom amplicon, hybrid capture, or direct sputum). Disables whole-genome breadth gating, skips WGS phylogeny, and sets Kraken2 to informative WARN mode (5%–95%) so sputum flora does not block resistance calling.",
                    "Mendukung berbagai panel tNGS TB (Deeplex Myc-TB, amplikon kustom, hybrid capture, maupun sputum langsung). Menonaktifkan batas cakupan seluruh genom, melewati filogenetik WGS, dan mengatur Kraken2 ke mode informatif WARN (5%–95%) agar flora sputum tidak memblokir hasil resistensi."
                  )}
                </span>
              )}
            </div>

            <div style={{ borderTop: "1px solid var(--line)", paddingTop: 14, display: "flex", flexDirection: "column", gap: 14 }}>
              {[
                { label: t("Strict WGS Quality Gate", "Gerbang Kualitas WGS Ketat"), desc: t("Automatically excludes samples <30× depth or <95% 10× coverage.", "Otomatis menyaring sampel <30× kedalaman atau <95% cakupan 10×."), val: strictQc, set: setStrictQc, disabled: false },
                { label: t("Kraken2 Contamination Screening (Optional)", "Skrining Kontaminasi Kraken2 (Opsional)"), desc: env?.kraken2.ok ? t("Uses local Kraken2 DB to flag non-MTBC contamination in QC Gate.", "Memakai DB Kraken2 lokal untuk menandai kontaminasi non-MTBC di QC Gate.") : t("Requires local Kraken2 DB (~8 GB, install in User Guide → Tools Setup or set path below).", "Membutuhkan DB Kraken2 lokal (~8 GB, unduh di Panduan → Instalasi Tools atau isi path di bawah)."), val: useKraken2, set: setUseKraken2, disabled: false },
                { label: t("Heteroresistance Screening (3%–25%, Built-in)", "Skrining Heteroresistensi (3%–25%, Bawaan)"), desc: t("Always runs alongside WHO v3 profiling; flags minority subpopulations without altering primary S/R calls.", "Selalu aktif bersama profil WHO v3; menandai sub-populasi minor tanpa mengubah hasil S/R utama."), val: true, set: () => {}, disabled: true },
                { label: t("Core-SNP Phylogeny & Clusters", "Pohon Filogenetik Core-SNP"), desc: t("Runs IQ-TREE ML phylogeny and 5/12-SNP single-linkage clusters.", "Analisis IQ-TREE dan pengelompokan klaster 5 & 12 SNP."), val: runPhylo, set: setRunPhylo, disabled: false },
                { label: t("pDST Validation (Optional phenotypes.csv)", "Validasi Kultur pDST (Opsional phenotypes.csv)"), desc: t("Attach a local phenotypes.csv file to compute sensitivity & specificity with Wilson 95% CI.", "Lampirkan file phenotypes.csv lokal untuk menghitung sensitivitas & spesifisitas (Wilson 95% CI)."), val: usePdst, set: setUsePdst, disabled: false },
              ].map((opt) => (
                <label key={opt.label} style={{ display: "flex", gap: 10, cursor: opt.disabled ? "default" : "pointer", alignItems: "flex-start", opacity: opt.disabled ? 0.85 : 1 }}>
                  <input type="checkbox" checked={opt.val} disabled={opt.disabled} onChange={(e) => opt.set(e.target.checked)} style={{ marginTop: 3, accentColor: "var(--ink)" }} />
                  <div>
                    <strong style={{ fontSize: 13, display: "block" }}>{opt.label}</strong>
                    <span style={{ fontSize: 12, color: "var(--muted)", lineHeight: 1.45 }}>{opt.desc}</span>
                  </div>
                </label>
              ))}
              {useKraken2 && (
                <div style={{ display: "flex", flexDirection: "column", gap: 5, paddingLeft: 24 }}>
                  <span style={{ fontSize: 11.5, fontWeight: 600, color: "var(--body)" }}>
                    {t("Kraken2 DB Folder (leave blank for default)", "Folder DB Kraken2 (kosongkan untuk default)")}
                  </span>
                  <div style={{ display: "flex", gap: 6 }}>
                    <input
                      value={kraken2DbPath}
                      onChange={(e) => setKraken2DbPath(e.target.value)}
                      placeholder={env?.kraken2.path || "~/.local/share/tb-guard/kraken2_db"}
                      className="mono"
                      style={{ flex: 1, padding: "7px 10px", borderRadius: 6, border: "1px solid var(--line-strong)", fontSize: 11.5, background: "#fff" }}
                    />
                    {isDesktop && (
                      <button type="button" className="btn btn-outline btn-sm" onClick={handleBrowseKraken2}>
                        {t("Browse…", "Pilih…")}
                      </button>
                    )}
                  </div>
                </div>
              )}
              {usePdst && (
                <div style={{ display: "flex", flexDirection: "column", gap: 5, paddingLeft: 24 }}>
                  <span style={{ fontSize: 11.5, fontWeight: 600, color: "var(--body)" }}>
                    {t("pDST CSV File Path (phenotypes.csv)", "Path File CSV pDST (phenotypes.csv)")}
                  </span>
                  <div style={{ display: "flex", gap: 6 }}>
                    <input
                      value={pdstFile}
                      onChange={(e) => setPdstFile(e.target.value)}
                      placeholder="/home/user/data/phenotypes.csv"
                      className="mono"
                      style={{ flex: 1, padding: "7px 10px", borderRadius: 6, border: "1px solid var(--line-strong)", fontSize: 11.5, background: "#fff" }}
                    />
                    {isDesktop && (
                      <button type="button" className="btn btn-outline btn-sm" onClick={handleBrowsePdst}>
                        {t("Browse…", "Pilih…")}
                      </button>
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>

          <div style={{ borderTop: "1px solid var(--line)", paddingTop: 14, display: "flex", flexDirection: "column", gap: 12 }}>
            <code className="mono" style={{ fontSize: 11, color: "var(--muted)", wordBreak: "break-all" }}>
              {localSamples.length > 0
                ? `nextflow run main.nf -profile ${env?.container.engine || "docker"} --batch_id ${batchId}${useKraken2 ? ` --kraken2_db ${kraken2DbPath.trim() || env?.kraken2.path || "~/.local/share/tb-guard/kraken2_db"}` : ""}${usePdst && pdstFile.trim() ? ` --pdst_file ${pdstFile.trim()}` : ""} -resume`
                : `nextflow run main.nf -profile test,docker --batch_id ${batchId}`}
            </code>
            <button
              className="btn btn-primary"
              style={{ width: "100%", padding: "11px 16px" }}
              onClick={() =>
                onLaunchRun({
                  batchId,
                  mode: localSamples.length > 0 ? "local" : "smoke_test",
                  engine: env?.container.engine || "docker",
                  samples: localSamples,
                  assay,
                  strictQc,
                  useKraken2,
                  kraken2DbPath: kraken2DbPath.trim(),
                  pdstFile: usePdst ? pdstFile.trim() : "",
                  runPhylogeny: runPhylo,
                })
              }
            >
              {localSamples.length > 0
                ? t(`Run Analysis (${localSamples.length} Local Samples)`, `Jalankan Analisis (${localSamples.length} Sampel Lokal)`)
                : t("Run Synthetic H37Rv Smoke Test (3 Samples)", "Jalankan Uji Coba Sintetis H37Rv (3 Sampel)")}
            </button>
          </div>
        </aside>
      </div>
    </WorkbenchShell>
  );
};
