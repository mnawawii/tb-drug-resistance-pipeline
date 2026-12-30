import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { getActivePipelineDir, getAugmentedEnv, IS_WIN, RUNS_DIR, ensureAppDirs, toPosixOrWslPath } from "./env.mjs";

const activeRuns = new Map();

/**
 * Auto-pairs local FASTQ files (_R1/_R2 or _1/_2 .fastq.gz / .fq.gz) in a given folder.
 */
export function scanFastqFolder(folderPath) {
  if (!folderPath || !fs.existsSync(folderPath)) {
    return { error: "Folder tidak ditemukan.", samples: [] };
  }
  const files = fs.readdirSync(folderPath).filter((f) => /\.(fastq|fq)(\.gz)?$/i.test(f)).sort();
  const pairs = new Map();
  for (const f of files) {
    const m = f.match(/^(.+?)(?:_R?([12])(?:\.|_))(.*)$/i);
    if (!m) continue;
    const sampleId = m[1];
    const readNum = m[2];
    if (!pairs.has(sampleId)) pairs.set(sampleId, { sample_id: sampleId, fastq_1: "", fastq_2: "" });
    const entry = pairs.get(sampleId);
    if (readNum === "1") entry.fastq_1 = path.join(folderPath, f);
    if (readNum === "2") entry.fastq_2 = path.join(folderPath, f);
  }
  const samples = Array.from(pairs.values()).filter((p) => p.fastq_1 && p.fastq_2);
  return { samples, totalFiles: files.length };
}

export function buildSamplesheetCsv(batchId, samples) {
  const header = "sample_id,fastq_1,fastq_2,platform,assay,batch_id,collection_date,pdst_file,fastq_1_md5,fastq_2_md5";
  const rows = samples.map((s) =>
    [
      s.sample_id,
      toPosixOrWslPath(s.fastq_1),
      toPosixOrWslPath(s.fastq_2),
      "illumina",
      "wgs",
      batchId,
      "",
      toPosixOrWslPath(s.pdst_file || ""),
      s.fastq_1_md5 || "",
      s.fastq_2_md5 || "",
    ].join(",")
  );
  return [header, ...rows].join("\n") + "\n";
}

export function listRuns() {
  ensureAppDirs();
  const baseRuns = [
    {
      id: "CRYPTIC-BENCHMARK-30",
      batchId: "CRYPTIC-BENCHMARK-30",
      sampleCount: 30,
      qcSummary: "29 PASS, 1 FAIL",
      resultSummary: "89.1% pDST concordance (benchmark)",
      status: "completed",
      duration: "18m 42s",
      source: "benchmark",
    },
  ];

  // Scan persisted real runs from ~/.local/share/tb-guard/runs/
  const diskRuns = [];
  if (fs.existsSync(RUNS_DIR)) {
    const dirs = fs.readdirSync(RUNS_DIR, { withFileTypes: true }).filter((d) => d.isDirectory());
    for (const d of dirs) {
      if (activeRuns.has(d.name)) continue;
      const manifestsDir = path.join(RUNS_DIR, d.name, "results", "manifests");
      if (!fs.existsSync(manifestsDir)) continue;
      const batchFile = fs.readdirSync(manifestsDir).find((f) => f.startsWith("batch_") && f.endsWith(".manifest.v1.json"));
      if (!batchFile) continue;
      try {
        const m = JSON.parse(fs.readFileSync(path.join(manifestsDir, batchFile), "utf8"));
        const s = m.summary || {};
        const passed = (s.qc_pass ?? 0) + (s.qc_warn ?? 0);
        const failed = s.qc_fail ?? 0;
        diskRuns.push({
          id: d.name,
          batchId: m.batch_id || d.name,
          sampleCount: s.total_samples ?? (m.samples?.length || 0),
          qcSummary: `${passed} PASS, ${failed} FAIL`,
          resultSummary: passed > 0 ? "Manifest v1 ready" : "All samples failed WGS QC Gate",
          status: "completed",
          duration: "Saved",
          source: "disk",
        });
      } catch {
        // ignore unreadable manifest
      }
    }
  }

  const live = Array.from(activeRuns.values()).map((r) => ({
    id: r.id,
    batchId: r.batchId,
    sampleCount: r.sampleCount,
    qcSummary: r.qcSummary,
    resultSummary: r.stageLabel,
    status: r.status,
    duration: formatElapsed(r.startedAt, r.endedAt),
    source: "live",
  }));
  return [...live, ...diskRuns, ...baseRuns];
}

function formatElapsed(start, end) {
  const sec = Math.max(0, Math.floor(((end || Date.now()) - start) / 1000));
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return `${m}m ${String(s).padStart(2, "0")}d`;
}

export function getRunDetail(runId) {
  return activeRuns.get(runId) || null;
}

export function startPipelineRun(opts, broadcast) {
  ensureAppDirs();
  const runId = opts.batchId || `RUN-${Date.now()}`;
  const outDir = path.join(RUNS_DIR, runId);
  fs.mkdirSync(outDir, { recursive: true });

  const pipelineDir = getActivePipelineDir();
  const mainNf = toPosixOrWslPath(path.join(pipelineDir, "main.nf"));
  const args = ["run", mainNf];

  if (opts.mode === "smoke_test") {
    args.push("-profile", "test,docker");
  } else {
    args.push("-profile", opts.engine === "podman" ? "podman" : "docker");
    if (opts.samples && opts.samples.length > 0) {
      const ssPath = path.join(outDir, "samplesheet.v1.csv");
      fs.writeFileSync(ssPath, buildSamplesheetCsv(runId, opts.samples));
      args.push("--input", toPosixOrWslPath(ssPath));
    }
    if (opts.pdstFile) args.push("--pdst_file", toPosixOrWslPath(opts.pdstFile));
    if (opts.runPhylogeny === false) args.push("--run_phylogeny", "false");
    if (opts.strictQc === false) {
      args.push("--qc_depth_metric", "target", "--min_mean_depth", "5", "--min_genome_cov_10x", "0", "--min_pct_mapped", "0");
    }
    args.push("-resume");
  }
  args.push("--outdir", toPosixOrWslPath(path.join(outDir, "results")), "--batch_id", runId);

  const runState = {
    id: runId,
    batchId: runId,
    mode: opts.mode || "local",
    sampleCount: opts.mode === "smoke_test" ? 3 : (opts.samples?.length || 30),
    status: "running",
    progress: 5,
    stageIndex: 0,
    stageLabel: "Validasi Input",
    qcSummary: "Menunggu hasil QC...",
    startedAt: Date.now(),
    endedAt: null,
    command: `nextflow ${args.join(" ")}`,
    logs: [],
    child: null,
  };

  activeRuns.set(runId, runState);

  const pushLog = (line) => {
    // Strip ANSI & OSC terminal hyperlink escape sequences for clean log output
    const clean = line
      .replace(/\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)/g, "")
      .replace(/\x1b\[[0-9;?]*[a-zA-Z]/g, "")
      .trim();
    if (!clean) return;
    runState.logs.push(clean);
    if (runState.logs.length > 200) runState.logs.shift();

    // Parse Nextflow DSL2 stage transitions into friendly progress
    if (/VALIDATE_SAMPLESHEET|GENERATE_TEST_READS/i.test(clean)) {
      runState.stageIndex = 0; runState.progress = 15; runState.stageLabel = "Validasi Input";
    } else if (/FASTP|FASTQC/i.test(clean)) {
      runState.stageIndex = 1; runState.progress = 32; runState.stageLabel = "Pembersihan Read (fastp)";
    } else if (/QC_GATE|H37RV_QC|KRAKEN2/i.test(clean)) {
      runState.stageIndex = 2; runState.progress = 48; runState.stageLabel = "Kontrol Kualitas (QC Gate)";
    } else if (/TBPROFILER|INTERPRET_RESISTANCE/i.test(clean)) {
      runState.stageIndex = 3; runState.progress = 68; runState.stageLabel = "Profil Resistensi WHO v3";
    } else if (/HETERORESISTANCE/i.test(clean)) {
      runState.stageIndex = 4; runState.progress = 82; runState.stageLabel = "Skrining Heteroresistensi";
    } else if (/PHYLOGENY|IQTREE|GENERATE_REPORTS|BUILD_MANIFESTS/i.test(clean)) {
      runState.stageIndex = 5; runState.progress = 94; runState.stageLabel = "Filogenetik & Laporan PDF";
    }
    broadcast({ type: "run_update", run: serializeRun(runState) });
  };

  const child = IS_WIN
    ? spawn(
        "wsl",
        [
          "-e",
          "bash",
          "-lc",
          `export PATH="$HOME/.local/share/tb-guard/bin:$PATH"; cd "${toPosixOrWslPath(outDir)}" && nextflow ${args.map((a) => `"${a}"`).join(" ")}`,
        ],
        { env: getAugmentedEnv() }
      )
    : spawn("nextflow", args, { cwd: outDir, env: getAugmentedEnv() });
  runState.child = child;
  pushLog(`Menjalankan: ${runState.command}`);

  child.stdout.on("data", (d) => d.toString().split(/\r?\n/).forEach(pushLog));
  child.stderr.on("data", (d) => d.toString().split(/\r?\n/).forEach(pushLog));
  child.on("error", (err) => {
    runState.status = "failed";
    runState.endedAt = Date.now();
    pushLog(`Gagal memulai Nextflow: ${err.message}. Pastikan Nextflow sudah terpasang di menu Panduan -> Instalasi Tools.`);
    broadcast({ type: "run_update", run: serializeRun(runState) });
  });
  child.on("close", (code) => {
    runState.endedAt = Date.now();
    if (runState.status === "running") {
      runState.status = code === 0 ? "completed" : "failed";
      runState.progress = code === 0 ? 100 : runState.progress;
      runState.stageLabel = code === 0 ? "Selesai — Laporan siap dibuka" : `Berhenti dengan kode ${code}`;
      broadcast({ type: "run_update", run: serializeRun(runState) });
    }
  });

  return serializeRun(runState);
}

export function stopPipelineRun(runId, broadcast) {
  const r = activeRuns.get(runId);
  if (!r || !r.child) return false;
  r.status = "stopped";
  r.endedAt = Date.now();
  r.stageLabel = "Dihentikan oleh pengguna (dapat dilanjutkan dengan -resume)";
  r.child.kill("SIGINT");
  broadcast({ type: "run_update", run: serializeRun(r) });
  return true;
}

export function serializeRun(r) {
  const { child, ...safe } = r;
  return { ...safe, duration: formatElapsed(r.startedAt, r.endedAt) };
}
