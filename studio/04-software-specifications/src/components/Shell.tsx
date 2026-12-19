"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";

const NAV = [
  { href: "/", label: "Dashboard", sub: "Engine & audit" },
  { href: "/synthetic", label: "Synthetic Lab", sub: "Known-truth experiments" },
  { href: "/satellite", label: "Satellite Lab", sub: "GeoTIFF · ROI · masks" },
  { href: "/workbench", label: "Inversion Workbench", sub: "Single spectrum / pixel" },
  { href: "/spectral", label: "Spectral Analysis", sub: "Forward model" },
  { href: "/sensitivity", label: "Sensitivity Analysis", sub: "Identifiability · uncertainty" },
  { href: "/results", label: "Results Explorer", sub: "Maps & validation" },
  { href: "/temporal", label: "Temporal Analysis", sub: "Multi-date series" },
  { href: "/experiments", label: "Experiment Manager", sub: "Storage · reproducibility" },
];

export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 hidden h-screen w-60 shrink-0 flex-col border-r border-slate-800 bg-slate-900 text-slate-200 md:flex">
        <div className="border-b border-slate-700 px-4 py-4">
          <div className="text-[15px] font-semibold tracking-tight text-white">PROSAIL Inversion Studio</div>
          <div className="mt-0.5 text-[11px] text-teal-300">PROSPECT-D + 4SAIL · Sentinel-2 L2A</div>
        </div>
        <nav className="flex-1 overflow-y-auto py-2">
          {NAV.map((n) => {
            const active = n.href === "/" ? path === "/" : path.startsWith(n.href);
            return (
              <Link key={n.href} href={n.href} className={`block border-l-2 px-4 py-2 ${active ? "border-teal-400 bg-slate-800 text-white" : "border-transparent text-slate-300 hover:bg-slate-800/60"}`}>
                <div className="text-[13px] font-medium">{n.label}</div>
                <div className="text-[10.5px] text-slate-400">{n.sub}</div>
              </Link>
            );
          })}
        </nav>
        <div className="border-t border-slate-700 px-4 py-3 text-[10.5px] leading-4 text-slate-400">CPU-only · local · seeded & reproducible. Low spectral RMSE ≠ accurate EWT: always inspect uncertainty.</div>
      </aside>
      <div className="min-w-0 flex-1">
        <div className="border-b border-slate-300 bg-slate-900 px-3 py-2 text-white md:hidden">
          <select className="w-full rounded bg-slate-800 p-1 text-sm" value={NAV.find((n) => (n.href === "/" ? path === "/" : path.startsWith(n.href)))?.href} onChange={(e) => (window.location.href = e.target.value)}>
            {NAV.map((n) => (
              <option key={n.href} value={n.href}>
                {n.label}
              </option>
            ))}
          </select>
        </div>
        <main className="mx-auto max-w-[1500px] px-4 py-5 md:px-6">{children}</main>
      </div>
    </div>
  );
}
