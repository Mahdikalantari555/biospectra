import React, { createContext, useContext, useEffect, useMemo, useState } from "react";
import { AllResults, PhaseEvent, RESULTS_VERSION, runCampaign } from "./experiments";
import { PRECOMPUTED_RESULTS } from "./data/precomputedResults";

const LS_KEY = `sugarcaneRTM.liveResults.v${RESULTS_VERSION}`;

interface AppState {
  results: AllResults;
  source: "precomputed" | "live";
  status: "idle" | "running" | "done" | "error";
  phase: { id: string; labelFa: string; frac: number } | null;
  error: string | null;
  runLive: () => void;
}

const Ctx = createContext<AppState | null>(null);

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [live, setLive] = useState<AllResults | null>(null);
  const [status, setStatus] = useState<AppState["status"]>("idle");
  const [phase, setPhase] = useState<AppState["phase"]>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    try {
      const raw = localStorage.getItem(LS_KEY);
      if (raw) {
        const parsed = JSON.parse(raw) as AllResults;
        if (parsed.version === RESULTS_VERSION && parsed.e1 && parsed.e8) setLive(parsed);
      }
    } catch {
      /* corrupted cache -> ignore */
    }
  }, []);

  const runLive = useMemo(
    () => async () => {
      if (status === "running") return;
      setStatus("running");
      setError(null);
      setPhase({ id: "start", labelFa: "آماده‌سازی…", frac: 0 });
      try {
        const res = await runCampaign((e: PhaseEvent) => setPhase(e));
        setLive(res);
        try { localStorage.setItem(LS_KEY, JSON.stringify(res)); } catch { /* quota */ }
        setStatus("done");
        setPhase(null);
      } catch (err) {
        console.error(err);
        setError(String(err));
        setStatus("error");
        setPhase(null);
      }
    },
    [status],
  );

  const value: AppState = {
    results: live ?? PRECOMPUTED_RESULTS,
    source: live ? "live" : "precomputed",
    status, phase, error, runLive,
  };
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useApp(): AppState {
  const v = useContext(Ctx);
  if (!v) throw new Error("useApp outside provider");
  return v;
}
