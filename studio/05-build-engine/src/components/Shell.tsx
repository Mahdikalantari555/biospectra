"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

const NAV = [
  { href: "/", label: "Overview" },
  { href: "/synthetic", label: "Synthetic Lab" },
  { href: "/satellite", label: "Satellite Lab" },
  { href: "/experiments", label: "Experiments" },
];

export function LogoMark({ size = 30 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
      <defs>
        <linearGradient id="lg" x1="0" x2="1" y1="0" y2="1">
          <stop offset="0" stopColor="var(--c1)" />
          <stop offset="1" stopColor="var(--c3)" />
        </linearGradient>
      </defs>
      <rect x="1" y="1" width="30" height="30" rx="8" fill="var(--panel-3)" stroke="var(--line-2)" />
      <path
        d="M4 21 C 8 21, 9 9, 13 11 S 18 24, 22 17 S 26 9, 28 10"
        fill="none"
        stroke="url(#lg)"
        strokeWidth="2.2"
        strokeLinecap="round"
      />
      <path d="M4 26 H28" stroke="var(--line-2)" strokeWidth="1" />
      <circle cx="22" cy="17" r="2" fill="var(--c2)" />
    </svg>
  );
}

function ThemeToggle() {
  const [theme, setTheme] = useState<"dark" | "light">("dark");
  useEffect(() => {
    setTheme((document.documentElement.dataset.theme as "dark" | "light") || "dark");
  }, []);
  const toggle = () => {
    const next = theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try {
      localStorage.setItem("pis-theme", next);
    } catch {
      /* ignore */
    }
    setTheme(next);
  };
  return (
    <button
      type="button"
      className="btn btn-sm"
      onClick={toggle}
      aria-label="Toggle colour theme"
      title={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
    >
      {theme === "dark" ? (
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" />
        </svg>
      ) : (
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <circle cx="12" cy="12" r="4" />
          <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
        </svg>
      )}
      <span className="hidden sm:inline">{theme === "dark" ? "Light" : "Dark"}</span>
    </button>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  return (
    <div className="min-h-screen flex flex-col">
      <header className="sticky top-0 z-40 backdrop-blur-md" style={{ background: "color-mix(in oklab, var(--bg) 80%, transparent)", borderBottom: "1px solid var(--line)" }}>
        <div className="mx-auto flex max-w-[1680px] items-center gap-4 px-4 py-2.5 lg:px-6">
          <Link href="/" className="flex items-center gap-3 shrink-0">
            <LogoMark />
            <div className="leading-tight">
              <div className="text-[15px] font-semibold tracking-tight">PROSAIL Inversion Studio</div>
              <div className="eyebrow hidden md:block" style={{ fontSize: 9.5 }}>
                PROSPECT-D · 4SAIL · retrieval workstation
              </div>
            </div>
          </Link>
          <nav className="ml-4 hidden items-center gap-1 lg:flex" aria-label="Primary">
            {NAV.map((n) => {
              const active = n.href === "/" ? pathname === "/" : pathname?.startsWith(n.href);
              return (
                <Link
                  key={n.href}
                  href={n.href}
                  className="relative rounded-lg px-3 py-1.5 text-[13px] font-medium transition-colors"
                  style={{ color: active ? "var(--ink)" : "var(--ink-2)", background: active ? "var(--panel-3)" : "transparent" }}
                >
                  {n.label}
                  {active && (
                    <span className="absolute inset-x-3 -bottom-[11px] h-[2px] rounded-full" style={{ background: "var(--accent)" }} />
                  )}
                </Link>
              );
            })}
          </nav>
          <div className="ml-auto flex items-center gap-3">
            <span className="badge hidden xl:inline-flex">
              <span className="dot" /> engine v1.0 · CPU
            </span>
            <ThemeToggle />
          </div>
        </div>
        <nav className="flex gap-1 overflow-x-auto px-3 pb-2 lg:hidden" aria-label="Mobile">
          {NAV.map((n) => {
            const active = n.href === "/" ? pathname === "/" : pathname?.startsWith(n.href);
            return (
              <Link
                key={n.href}
                href={n.href}
                className="shrink-0 rounded-lg px-3 py-1.5 text-[12.5px] font-medium"
                style={{ color: active ? "var(--ink)" : "var(--ink-2)", background: active ? "var(--panel-3)" : "transparent" }}
              >
                {n.label}
              </Link>
            );
          })}
        </nav>
      </header>
      <main className="mx-auto w-full max-w-[1680px] flex-1 px-4 py-5 lg:px-6">{children}</main>
      <footer className="mx-auto w-full max-w-[1680px] px-4 pb-6 pt-2 lg:px-6">
        <div className="eyebrow flex flex-wrap justify-between gap-2" style={{ fontSize: 10 }}>
          <span>PROSPECT-D leaf optics · 4SAIL canopy reflectance · Sentinel-2 band convolution</span>
          <span>Reproducible: seeds · configuration hashes · engine v1.0.0</span>
        </div>
      </footer>
    </div>
  );
}
