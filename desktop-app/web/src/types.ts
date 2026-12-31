export type PageId =
  | "welcome"
  | "guide"
  | "guide_install"
  | "guide_fastq"
  | "home"
  | "new"
  | "monitor"
  | "results"
  | "validation"
  | "report_sample"
  | "report_batch";

export interface EnvStatus {
  os: { platform: string; arch: string; release: string; label: string };
  container: { ok: boolean; engine: string | null; detail: string };
  java: { ok: boolean; detail: string };
  nextflow: { ok: boolean; detail: string };
  python: { ok: boolean; detail: string };
  pipeline: { ok: boolean; path: string };
  biocontainers: { ok: boolean; sizeHint: string };
  kraken2: { ok: boolean; path: string; sizeHint: string };
}

export type DrugCode =
  | "RIF"
  | "INH"
  | "EMB"
  | "PZA"
  | "LEV"
  | "MXF"
  | "BDQ"
  | "LZD"
  | "CFZ"
  | "DLM"
  | "AMI"
  | "STM"
  | "ETH";

export interface Kraken2SpeciesRow {
  name: string;
  taxid: string;
  reads: number;
  pct: number;
  category: "Target (MTBC)" | "Non-MTBC (NTM)" | "Host DNA" | "Contaminant" | "Unclassified";
}

export interface Kraken2Summary {
  mtbcPct: number;
  nonMtbcPct: number;
  unclassifiedPct: number;
  status: "PASS" | "WARN" | "FAIL";
  ntmDetected: boolean;
  topSpecies: Kraken2SpeciesRow[];
}

export interface SampleRecord {
  sample_id: string;
  qc_status: string;
  qc_flags: string;
  depth: number;
  pct_mapped: number;
  cov_10x: number;
  sub_lineage: string;
  drtype: string;
  drugs: Record<DrugCode, string>;
  variants: { gene: string; change: string; drug: string; af: string; depth: string }[];
  hetNote: { drug: string; variant: string; af: string; depth: string; detail: string } | null;
  kraken2?: Kraken2Summary | null;
  discordances: Record<string, string>[];
}

export interface ValidationRow {
  drug: string;
  n: number;
  tp: number;
  tn: number;
  fp: number;
  fn: number;
  sensitivity: number;
  sens_ci_lo: number;
  sens_ci_hi: number;
  specificity: number;
  spec_ci_lo: number;
  spec_ci_hi: number;
  ppv: number;
  npv: number;
}

export interface CohortData {
  batchId: string;
  isRealRun?: boolean;
  totalSamples: number;
  qcPassed: number;
  qcFailed: number;
  concordancePct: number | null;
  concordancePairs: string;
  samples: SampleRecord[];
  samplesheet: Record<string, string>[];
  validation: ValidationRow[];
  discordances: Record<string, string>[];
}

export interface RunSummary {
  id: string;
  batchId: string;
  sampleCount: number;
  qcSummary: string;
  resultSummary: string;
  status: string;
  duration: string;
  startedAt?: number;
  hasManifest?: boolean;
  hasWorkCache?: boolean;
  source: string;
}

export interface LiveRun {
  id: string;
  batchId: string;
  sampleCount: number;
  status: string;
  progress: number;
  stageIndex: number;
  stageLabel: string;
  qcSummary: string;
  duration: string;
  command: string;
  logs: string[];
}
