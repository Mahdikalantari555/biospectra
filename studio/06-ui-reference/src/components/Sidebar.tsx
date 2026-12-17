"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  LayoutDashboard, FlaskConical, Satellite, SlidersHorizontal,
  Activity, Gauge, FolderOpen, Clock3, Database, Leaf,
} from "lucide-react";

const NAV = [
  { href: "/", label: "داشبورد", en: "Dashboard", icon: LayoutDashboard },
  { href: "/synthetic", label: "آزمایشگاه مصنوعی", en: "Synthetic Lab", icon: FlaskConical },
  { href: "/satellite", label: "آزمایشگاه ماهواره‌ای", en: "Satellite Lab", icon: Satellite },
  { href: "/workbench", label: "میز کار وارون‌سازی", en: "Inversion Workbench", icon: SlidersHorizontal },
  { href: "/spectral", label: "تحلیل طیفی", en: "Spectral Analysis", icon: Activity },
  { href: "/sensitivity", label: "حساسیت و عدم‌قطعیت", en: "Sensitivity", icon: Gauge },
  { href: "/results", label: "کاوشگر نتایج", en: "Results Explorer", icon: FolderOpen },
  { href: "/temporal", label: "تحلیل زمانی", en: "Temporal", icon: Clock3 },
  { href: "/experiments", label: "مدیریت آزمایش‌ها", en: "Experiments", icon: Database },
];

export default function Sidebar() {
  const path = usePathname();
  return (
    <aside className="w-[228px] shrink-0 hidden md:flex flex-col border-l border-[#22314f] bg-[#0d1628] sticky top-0 h-screen">
      <div className="p-4 border-b border-[#22314f]">
        <div className="flex items-center gap-2">
          <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-cyan-500 to-lime-500 flex items-center justify-center">
            <Leaf size={20} className="text-white" />
          </div>
          <div>
            <div className="font-extrabold text-sm text-white leading-tight">PROSAIL Studio</div>
            <div className="text-[10px] text-slate-400">وارون‌سازی پروسایل • Sentinel-2</div>
          </div>
        </div>
        <div className="mt-3 flex gap-1.5">
          <span className="tag">v5.0-ts</span>
          <span className="tag">CPU-only</span>
        </div>
      </div>
      <nav className="flex-1 overflow-y-auto p-2 space-y-0.5">
        {NAV.map((n) => {
          const active = path === n.href;
          const Icon = n.icon;
          return (
            <Link
              key={n.href}
              href={n.href}
              className={`flex items-center gap-2.5 px-3 py-2 rounded-lg text-[13px] transition ${
                active ? "bg-cyan-500/15 text-cyan-300 border border-cyan-500/30" : "text-slate-400 hover:bg-white/5 hover:text-slate-200 border border-transparent"
              }`}
            >
              <Icon size={16} />
              <span className="flex-1">{n.label}</span>
              <span className="text-[9px] text-slate-600 mono">{n.en}</span>
            </Link>
          );
        })}
      </nav>
      <div className="p-3 border-t border-[#22314f] text-[10px] text-slate-500 leading-relaxed">
        هدف اصلی: بازیابی <span className="text-cyan-400 font-bold">EWT (Cw)</span> از Sentinel-2 L2A
        <br />هسته علمی مشترک • بازتولیدپذیر • بدون GPU
      </div>
    </aside>
  );
}
