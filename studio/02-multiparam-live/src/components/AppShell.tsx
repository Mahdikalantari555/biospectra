"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useAppStore } from "@/lib/store";
import {
  FlaskConical,
  Satellite,
  Moon,
  Sun,
  Menu,
  X,
  Activity,
  Settings2,
  Database,
  Info,
} from "lucide-react";
import { cn } from "@/lib/utils";

const NAV_ITEMS = [
  {
    href: "/synthetic",
    label: "Synthetic Lab",
    icon: FlaskConical,
    short: "SYN",
    description: "Simulation & inversion",
  },
  {
    href: "/satellite",
    label: "Satellite Lab",
    icon: Satellite,
    short: "SAT",
    description: "GeoTIFF retrieval",
  },
  {
    href: "/experiments",
    label: "Experiments",
    icon: Database,
    short: "EXP",
    description: "Saved runs",
  },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const theme = useAppStore((s) => s.theme);
  const setTheme = useAppStore((s) => s.setTheme);
  const sidebarOpen = useAppStore((s) => s.sidebarOpen);
  const setSidebarOpen = useAppStore((s) => s.setSidebarOpen);
  const pathname = usePathname();
  const [engineStatus, setEngineStatus] = useState<
    "checking" | "ok" | "error"
  >("checking");

  useEffect(() => {
    // Sync theme to DOM and localStorage
    const root = document.documentElement;
    if (theme === "dark") root.classList.add("dark");
    else root.classList.remove("dark");
    try {
      localStorage.setItem("prosail-theme", theme);
    } catch {}
  }, [theme]);

  useEffect(() => {
    let cancelled = false;
    const check = async () => {
      try {
        const r = await fetch("/api/prosail/health", { method: "GET" });
        if (!cancelled) setEngineStatus(r.ok ? "ok" : "error");
      } catch {
        if (!cancelled) setEngineStatus("error");
      }
    };
    check();
    const t = setInterval(check, 10000);
    return () => {
      cancelled = true;
      clearInterval(t);
    };
  }, []);

  return (
    <div className="flex h-screen w-screen overflow-hidden">
      {/* Sidebar */}
      <aside
        className={cn(
          "flex flex-col border-r transition-all duration-200 shrink-0 z-20",
          sidebarOpen ? "w-64" : "w-20",
          "glass"
        )}
      >
        <div className="flex items-center gap-2 px-4 py-4 border-b">
          <div className="w-9 h-9 rounded-lg bg-gradient-to-br from-cyan-400 to-cyan-600 flex items-center justify-center text-slate-950 font-bold shadow-lg shadow-cyan-500/20">
            <Activity size={20} strokeWidth={2.5} />
          </div>
          {sidebarOpen && (
            <div className="flex-1 min-w-0">
              <div className="text-sm font-bold leading-tight tracking-tight">
                PROSAIL
              </div>
              <div className="text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                Inversion Studio
              </div>
            </div>
          )}
        </div>

        <nav className="flex-1 py-3 px-2 space-y-1">
          {NAV_ITEMS.map((item) => {
            const active = pathname?.startsWith(item.href);
            const Icon = item.icon;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "flex items-center gap-3 px-3 py-2.5 rounded-lg transition-all group",
                  active
                    ? "bg-cyan-500/15 text-cyan-300 border border-cyan-500/30"
                    : "text-[var(--text-muted)] hover:bg-white/5 hover:text-[var(--text)] border border-transparent"
                )}
                title={item.label}
              >
                <Icon
                  size={18}
                  className={cn(active ? "text-cyan-300" : "text-[var(--text-faint)] group-hover:text-cyan-400")}
                />
                {sidebarOpen && (
                  <div className="flex-1 min-w-0">
                    <div className="text-[13px] font-semibold leading-none">
                      {item.label}
                    </div>
                    <div className="text-[10px] text-[var(--text-faint)] leading-tight mt-0.5">
                      {item.description}
                    </div>
                  </div>
                )}
              </Link>
            );
          })}
        </nav>

        <div className="px-3 py-3 border-t space-y-2">
          <div
            className={cn(
              "flex items-center gap-2 px-2 py-2 rounded-md",
              sidebarOpen ? "justify-start" : "justify-center"
            )}
          >
            {engineStatus === "ok" ? (
              <div className="pulse-dot" />
            ) : engineStatus === "checking" ? (
              <div className="w-2 h-2 rounded-full bg-amber-400 animate-pulse" />
            ) : (
              <div className="w-2 h-2 rounded-full bg-red-400" />
            )}
            {sidebarOpen && (
              <div className="text-[11px] text-[var(--text-muted)]">
                {engineStatus === "ok"
                  ? "Engine ready"
                  : engineStatus === "checking"
                    ? "Starting..."
                    : "Engine error"}
              </div>
            )}
          </div>
          <div className="flex items-center gap-1">
            <button
              onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
              className="flex items-center justify-center gap-2 flex-1 btn btn-ghost py-1.5 text-xs"
              title="Toggle theme"
            >
              {theme === "dark" ? <Sun size={15} /> : <Moon size={15} />}
              {sidebarOpen && (
                <span>{theme === "dark" ? "Light" : "Dark"}</span>
              )}
            </button>
            <button
              onClick={() => setSidebarOpen(!sidebarOpen)}
              className="btn btn-ghost p-2"
              title="Toggle sidebar"
            >
              {sidebarOpen ? <X size={15} /> : <Menu size={15} />}
            </button>
          </div>
          {sidebarOpen && (
            <div className="px-2 pt-1 text-[10px] text-[var(--text-faint)] leading-tight">
              v1.0 · CPU build
              <br />
              PROSPECT-5 + 4SAIL
            </div>
          )}
        </div>
      </aside>

      {/* Main */}
      <main className="flex-1 flex flex-col overflow-hidden">
        {/* Top bar */}
        <header className="h-12 border-b flex items-center justify-between px-6 glass">
          <div className="flex items-center gap-3">
            <h1 className="text-[13px] font-semibold tracking-tight">
              {NAV_ITEMS.find((n) => pathname?.startsWith(n.href))?.label ??
                "Dashboard"}
            </h1>
            <span className="text-[var(--text-faint)] text-xs">
              Physics-based vegetation biophysical retrieval
            </span>
          </div>
          <div className="flex items-center gap-2">
            <div className="mono text-[11px] text-[var(--text-faint)]">
              {new Date().toLocaleDateString(undefined, {
                year: "numeric",
                month: "short",
                day: "numeric",
              })}
            </div>
            <button
              className="btn btn-ghost p-1.5"
              title="About PROSAIL"
              onClick={() => {
                alert(
                  "PROSAIL Inversion Studio\n\n" +
                    "Combines PROSPECT-5 (leaf optics) with 4SAIL (canopy radiative transfer) " +
                    "to retrieve vegetation biophysical parameters (Cab, Cw, Cm, LAI, ALA, N) " +
                    "from Sentinel-2 multispectral reflectance.\n\n" +
                    "Inversion methods: Look-Up Table, Nelder-Mead optimization, " +
                    "Random Forest, Hybrid.\n\n" +
                    "CPU-only, no GPU required."
                );
              }}
            >
              <Info size={15} />
            </button>
          </div>
        </header>

        <div className="flex-1 overflow-auto">{children}</div>
      </main>
    </div>
  );
}
