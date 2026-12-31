import type { CohortData, EnvStatus, LiveRun, RunSummary } from "./types";

async function jsonFetch<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json() as Promise<T>;
}

export const api = {
  getEnv: () => jsonFetch<EnvStatus>("/api/env"),
  getCohort: (runId?: string) =>
    jsonFetch<CohortData>(runId ? `/api/cohort?runId=${encodeURIComponent(runId)}` : "/api/cohort"),
  getRuns: () => jsonFetch<{ runs: RunSummary[] }>("/api/runs"),
  scanFolder: (folderPath: string) =>
    jsonFetch<{ samples: { sample_id: string; fastq_1: string; fastq_2: string }[]; error?: string }>(
      "/api/scan-folder",
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ folderPath }) }
    ),
  installNextflow: () => jsonFetch<{ started: boolean }>("/api/setup/nextflow", { method: "POST" }),
  pullContainers: (engine: string) =>
    jsonFetch<{ started: boolean }>("/api/setup/containers", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ engine }),
    }),
  installKraken2: () => jsonFetch<{ started: boolean }>("/api/setup/kraken2", { method: "POST" }),
  startRun: (payload: Record<string, unknown>) =>
    jsonFetch<{ run: LiveRun }>("/api/runs/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  stopRun: (runId: string) => jsonFetch<{ stopped: boolean }>(`/api/runs/${encodeURIComponent(runId)}/stop`, { method: "POST" }),
  deleteRun: (runId: string) => jsonFetch<{ ok: boolean; deleted?: string }>(`/api/runs/${encodeURIComponent(runId)}`, { method: "DELETE" }),
  cleanRunCache: (runId: string) => jsonFetch<{ ok: boolean; cleaned?: boolean; message?: string }>(`/api/runs/${encodeURIComponent(runId)}/clean-cache`, { method: "POST" }),
  openRunFolder: (runId: string) => jsonFetch<{ ok: boolean; path?: string }>(`/api/runs/${encodeURIComponent(runId)}/open-folder`, { method: "POST" }),
  listSampleFastq: () => jsonFetch<{ available: boolean; files: { name: string; sizeBytes: number }[] }>("/api/sample-fastq/list"),
  saveSampleFastqFolder: (folderPath?: string) =>
    jsonFetch<{ saved: boolean; folder: string; files: string[] }>("/api/sample-fastq/save-folder", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ folderPath: folderPath || "" }),
    }),
};
