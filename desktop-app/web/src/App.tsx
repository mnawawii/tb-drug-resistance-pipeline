import React, { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import type { CohortData, EnvStatus, LiveRun, PageId, RunSummary } from "./types";
import { WelcomePage } from "./pages/WelcomePage";
import { GuidePage } from "./pages/GuidePage";
import { HomePage } from "./pages/HomePage";
import { NewRunPage } from "./pages/NewRunPage";
import { MonitorPage } from "./pages/MonitorPage";
import { ResultsPage } from "./pages/ResultsPage";
import { ValidationPage } from "./pages/ValidationPage";
import { ReportPrintPage } from "./pages/ReportPrintPage";

export const App: React.FC = () => {
  const [page, setPage] = useState<PageId>("welcome");
  const [env, setEnv] = useState<EnvStatus | null>(null);
  const [cohort, setCohort] = useState<CohortData | null>(null);
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [activeRun, setActiveRun] = useState<LiveRun | null>(null);
  const [setupLogs, setSetupLogs] = useState<string[]>([]);
  const [setupBusyTarget, setSetupBusyTarget] = useState<string | null>(null);
  const [selectedSampleId, setSelectedSampleId] = useState("ERR4813953");

  const loadBatch = useCallback((batchId?: string) => {
    api
      .getCohort(batchId)
      .then((data) => {
        setCohort(data);
        if (data.samples.length > 0) {
          setSelectedSampleId(data.samples[0].sample_id);
        }
      })
      .catch(() => {});
  }, []);

  const refreshEnv = useCallback(() => {
    api.getEnv().then(setEnv).catch(() => {});
  }, []);

  const refreshRuns = useCallback(() => {
    api.getRuns().then((r) => setRuns(r.runs)).catch(() => {});
  }, []);

  useEffect(() => {
    refreshEnv();
    refreshRuns();
    loadBatch();

    const ev = new EventSource("/api/events");
    ev.onmessage = (e) => {
      try {
        const msg = JSON.parse(e.data);
        if (msg.type === "setup_log" && msg.line) {
          setSetupLogs((prev) => [...prev.slice(-120), msg.line.trimEnd()]);
        } else if (msg.type === "setup_done") {
          setSetupLogs((prev) => [...prev, `--- ${msg.message} ---`]);
          setSetupBusyTarget((curr) => (curr === msg.target ? null : curr));
          refreshEnv();
        } else if (msg.type === "run_update" && msg.run) {
          setActiveRun(msg.run);
          refreshRuns();
          if (msg.run.status === "completed") {
            loadBatch(msg.run.batchId);
          }
        }
      } catch {
        // ignore parse errors
      }
    };
    return () => ev.close();
  }, [refreshEnv, refreshRuns, loadBatch]);

  const handleOpenRun = (batchId: string, isRunning: boolean) => {
    loadBatch(batchId);
    setPage(isRunning ? "monitor" : "results");
  };

  const handleLaunchRun = async (payload: Record<string, unknown>) => {
    const res = await api.startRun(payload);
    setActiveRun(res.run);
    refreshRuns();
    setPage("monitor");
  };

  const handleRunSmokeTest = () => {
    handleLaunchRun({ batchId: `H37RV-TEST-${new Date().toISOString().slice(11, 16).replace(":", "")}`, mode: "smoke_test" });
  };

  if (page === "welcome") {
    return <WelcomePage env={env} onNavigate={setPage} onRefreshEnv={refreshEnv} />;
  }
  if (page === "guide" || page === "guide_install") {
    return (
      <GuidePage
        tab={page === "guide_install" ? "install" : "workflow"}
        env={env}
        setupLogs={setupLogs}
        setupBusyTarget={setupBusyTarget}
        onSetSetupBusy={setSetupBusyTarget}
        onClearSetupLogs={() => setSetupLogs([])}
        onRefreshEnv={refreshEnv}
        onNavigate={setPage}
        onRunSmokeTest={handleRunSmokeTest}
      />
    );
  }
  if (page === "home") {
    return <HomePage env={env} runs={runs} onNavigate={setPage} onOpenRun={handleOpenRun} onRunSmokeTest={handleRunSmokeTest} />;
  }
  if (page === "new") {
    return <NewRunPage env={env} cohort={cohort} onNavigate={setPage} onLaunchRun={handleLaunchRun} />;
  }
  if (page === "monitor") {
    return <MonitorPage env={env} activeRun={activeRun} cohort={cohort} onNavigate={setPage} />;
  }
  if (page === "results") {
    return (
      <ResultsPage
        env={env}
        cohort={cohort}
        selectedSampleId={selectedSampleId}
        onSelectSample={setSelectedSampleId}
        onNavigate={setPage}
      />
    );
  }
  if (page === "validation") {
    return <ValidationPage env={env} cohort={cohort} onNavigate={setPage} />;
  }
  return (
    <ReportPrintPage
      kind={page === "report_batch" ? "batch" : "sample"}
      cohort={cohort}
      sampleId={selectedSampleId}
      onNavigate={setPage}
    />
  );
};
