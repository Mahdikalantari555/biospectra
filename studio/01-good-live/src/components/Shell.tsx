"use client";
import { useEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  LayoutDashboard, FlaskConical, Satellite, Database, Cpu, Leaf,
  Sun, Moon, Activity, Menu, X,
} from "lucide-react";

const NAV = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/synthetic", label: "Synthetic Lab", icon: FlaskConical },
  { href: "/satellite", label: "Satellite Lab", icon: Satellite },
  { href: "/experiments", label: "Experiments", icon: Database },
  { href: "/engine", label: "Engine & Docs", icon: Cpu },
];

export function Shell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const [theme, setTheme] = useState<"dark" | "light">("dark");
  const [engine, setEngine] = useState<"checking" | "online" | "offline">("checking");
  const [open, setOpen] = useState(false);

  useEffect(() => {
    const saved = localStorage.getItem("prosail-theme");
    if (saved === "light" || saved === "dark") setTheme(saved);
  }, []);
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("prosail-theme", theme);
  }, [theme]);
  useEffect(() => {
    fetch("/api/engine")
      .then((r) => r.json())
      .then((d) => setEngine(d.ok ? "online" : "offline"))
      .catch(() => setEngine("offline"));
  }, []);

  const active = (href: string) => (href === "/" ? pathname === "/" : pathname.startsWith(href));

  return (
    <div className="flex h-screen overflow-hidden">
      {/* ── Sidebar ── */}
      <aside
        className={`fixed lg:static z-40 h-full w-[228px] shrink-0 flex flex-col border-r transition-transform duration-200 ${
          open ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
        }`}
        style={{ background: "var(--bg-2)", borderColor: "var(--border-soft)" }}
      >
        <div className="px-4 pt-5 pb-4 border-b hairline">
          <div className="flex items-center gap-2.5">
            <div
              className="w-9 h-9 rounded-lg flex items-center justify-center shrink-0"
              style={{ background: "linear-gradient(135deg, var(--accent), var(--accent-2))" }}
            >
              <Leaf size={19} color="#06281c" strokeWidth={2.2} />
            </div>
            <div>
              <div className="font-semibold text-[14px] leading-tight tracking-tight">PROSAIL Studio</div>
              <div className="mono text-[9.5px] tracking-[0.18em]" style={{ color: "var(--faint)" }}>
                INVERSION WORKSTATION
              </div>
            </div>
            <button className="ml-auto lg:hidden" onClick={() => setOpen(false)} aria-label="Close menu">
              <X size={18} />
            </button>
          </div>
        </div>

        <nav className="flex-1 overflow-y-auto p-3 space-y-1">
          <div className="panel-title px-2 pt-1 pb-2">Laboratories</div>
          {NAV.map((n) => (
            <Link key={n.href} href={n.href} className={`nav-link ${active(n.href) ? "active" : ""}`} onClick={() => setOpen(false)}>
              <n.icon size={16} />
              <span>{n.label}</span>
              {active(n.href) && <span className="ml-auto w-1.5 h-1.5 rounded-full" style={{ background: "var(--accent)" }} />}
            </Link>
          ))}

          <div className="panel-title px-2 pt-5 pb-2">Instrument</div>
          <div className="panel-flat p-3 space-y-2">
            <div className="flex items-center gap-2 text-[12px]">
              <span
                className={`w-2 h-2 rounded-full ${engine === "online" ? "pulse-dot" : ""}`}
                style={{ background: engine === "online" ? "var(--accent)" : engine === "checking" ? "var(--amber)" : "var(--red)" }}
              />
              <span style={{ color: "var(--muted)" }}>Python engine</span>
              <span className="mono ml-auto text-[10.5px]" style={{ color: engine === "online" ? "var(--accent)" : "var(--red)" }}>
                {engine === "online" ? "ONLINE" : engine === "checking" ? "···" : "OFFLINE"}
              </span>
            </div>
            <div className="mono text-[10px] leading-relaxed" style={{ color: "var(--faint)" }}>
              PROSPECT-D + FourSAILh
              <br />TS core · Python/scipy bridge
            </div>
          </div>
        </nav>

        <div className="p-3 border-t hairline">
          <div className="mono text-[9.5px] leading-relaxed" style={{ color: "var(--faint)" }}>
            v1.0 · CPU-only · reproducible
            <br />Tauri-ready architecture
          </div>
        </div>
      </aside>
      {open && <div className="fixed inset-0 bg-black/50 z-30 lg:hidden" onClick={() => setOpen(false)} />}

      {/* ── Main ── */}
      <div className="flex-1 flex flex-col min-w-0">
        <header
          className="h-[52px] shrink-0 flex items-center gap-3 px-4 border-b hairline"
          style={{ background: "var(--bg-2)" }}
        >
          <button className="lg:hidden" onClick={() => setOpen(true)} aria-label="Open menu">
            <Menu size={20} />
          </button>
          <div className="mono text-[11px] tracking-[0.14em] uppercase" style={{ color: "var(--muted)" }}>
            {NAV.find((n) => active(n.href))?.label ?? "PROSAIL Studio"}
          </div>
          <div className="ml-auto flex items-center gap-2">
            <span className="chip hidden md:inline-flex">
              <Activity size={11} style={{ color: "var(--accent)" }} />
              PROSPECT-D · SAILh
            </span>
            <button
              className="btn !px-2.5 !py-1.5"
              onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
              aria-label="Toggle theme"
            >
              {theme === "dark" ? <Sun size={15} /> : <Moon size={15} />}
            </button>
          </div>
        </header>
        <main className="flex-1 overflow-y-auto instrument-bg">
          <div className="max-w-[1560px] mx-auto p-4 lg:p-6">{children}</div>
        </main>
      </div>
    </div>
  );
}
