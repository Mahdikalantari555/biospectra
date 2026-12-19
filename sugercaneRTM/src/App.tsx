import { useState } from "react";
import { AppProvider, useApp } from "./state";
import Overview from "./pages/Overview";
import Forward from "./pages/Forward";
import Validation from "./pages/Validation";
import Experiments from "./pages/Experiments";
import Inversion from "./pages/Inversion";
import Stages from "./pages/Stages";
import Docs from "./pages/Docs";
import {
  LayoutDashboard, Waves, ShieldCheck, FlaskConical, ScanSearch, Sprout, BookOpen,
  Play, Loader2, CheckCircle2, XCircle,
} from "lucide-react";
import { cn } from "./utils/cn";

const PAGES = [
  { id: "overview", label: "چشم‌انداز", icon: <LayoutDashboard size={17} /> },
  { id: "forward", label: "مدل پیشرو", icon: <Waves size={17} /> },
  { id: "validation", label: "اعتبارسنجی", icon: <ShieldCheck size={17} /> },
  { id: "experiments", label: "آزمایش‌ها", icon: <FlaskConical size={17} /> },
  { id: "inversion", label: "وارون‌سازی و عدم‌قطعیت", icon: <ScanSearch size={17} /> },
  { id: "stages", label: "مراحل رشد", icon: <Sprout size={17} /> },
  { id: "docs", label: "مستندات و مآخذ", icon: <BookOpen size={17} /> },
];

function Shell() {
  const [page, setPage] = useState("overview");
  const { status, phase, error, runLive, source, results } = useApp();

  return (
    <div className="mx-auto flex min-h-screen max-w-[1680px] flex-col lg:flex-row">
      {/* ---------------- sidebar ---------------- */}
      <aside className="relative sticky top-0 z-30 shrink-0 border-b border-line bg-[#080d0ae6] backdrop-blur-md lg:h-screen lg:w-[248px] lg:border-b-0 lg:border-l">
        <div className="flex items-center gap-3 px-4 py-4 lg:px-5">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-brand/40 bg-brand/10 text-[18px]">🎋</div>
          <div>
            <div className="text-[15px] font-black leading-tight text-ink">
              <span className="text-brand">SugarcaneRTM</span>
              <span className="text-faint">-Hybrid</span>
            </div>
            <div className="text-[10.5px] text-muted">مدل انتقال تابش اختصاصی نیشکر</div>
          </div>
        </div>
        <nav className="flex gap-1 overflow-x-auto px-3 pb-3 lg:flex-col lg:overflow-visible lg:px-3 lg:pb-0">
          {PAGES.map((p) => (
            <button
              key={p.id}
              onClick={() => setPage(p.id)}
              className={cn(
                "flex shrink-0 items-center gap-2.5 rounded-xl px-3.5 py-2.5 text-[12.5px] font-medium transition-all lg:shrink",
                page === p.id
                  ? "border border-brand/40 bg-brand/12 text-brand shadow-[0_0_20px_-8px_rgba(74,222,128,0.4)]"
                  : "border border-transparent text-muted hover:bg-panel2 hover:text-ink",
              )}
            >
              {p.icon}
              {p.label}
            </button>
          ))}
        </nav>
        <div className="hidden px-4 pb-4 lg:block lg:absolute lg:bottom-0 lg:w-full">
          <div className="rounded-xl border border-line bg-panel2/60 p-3">
            <div className="mb-1.5 flex items-center justify-between text-[10.5px]">
              <span className="text-faint">وضعیت نتایج</span>
              <span className={cn("num flex items-center gap-1", source === "live" ? "text-brand" : "text-sky")} dir="ltr">
                {source === "live" ? <CheckCircle2 size={12} /> : <Waves size={12} />}
                {source === "live" ? "LIVE" : "SNAPSHOT"}
              </span>
            </div>
            <div className="num text-[10px] leading-4 text-faint" dir="ltr">
              results v{results.version} · {results.dateUtc}
              <br />LUT: {results.lutSizes.canopy}+{results.lutSizes.generic}+{results.lutSizes.leaf}
            </div>
            <button
              onClick={runLive}
              disabled={status === "running"}
              className="mt-2.5 flex w-full items-center justify-center gap-1.5 rounded-lg border border-brand/40 bg-brand/10 px-2 py-1.5 text-[11.5px] font-bold text-brand transition-colors hover:bg-brand/20 disabled:opacity-60"
            >
              {status === "running" ? <Loader2 size={13} className="animate-spin" /> : <Play size={13} />}
              {status === "running" ? "در حال محاسبه…" : source === "live" ? "بازاجرای کامل زنده" : "اجرای زنده در مرورگر"}
            </button>
            {status === "error" && (
              <div className="mt-2 flex items-start gap-1.5 text-[10.5px] text-rose">
                <XCircle size={12} className="mt-0.5 shrink-0" />
                <span className="break-all">{error}</span>
              </div>
            )}
          </div>
        </div>
      </aside>

      {/* ---------------- main ---------------- */}
      <main className="min-w-0 flex-1 px-3 pb-16 pt-4 sm:px-5">
        {status === "running" && phase && (
          <div className="sticky top-0 z-40 -mx-3 mb-3 border-b border-brand/25 bg-[#0a1410f2] px-4 py-2.5 backdrop-blur-md sm:-mx-5 sm:px-5">
            <div className="flex items-center gap-3">
              <Loader2 size={15} className="shrink-0 animate-spin text-brand" />
              <span className="shrink-0 text-[12px] font-medium text-ink">{phase.labelFa}</span>
              <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-panel2">
                <div className="h-full rounded-full bg-gradient-to-l from-brand to-lime transition-all duration-150" style={{ width: `${Math.max(3, phase.frac * 100)}%` }} />
              </div>
              <span className="num w-10 shrink-0 text-left text-[11px] text-muted">{Math.round(phase.frac * 100)}٪</span>
            </div>
          </div>
        )}

        {/* mobile run bar */}
        <div className="mb-3 flex items-center justify-between rounded-xl border border-line bg-panel2/60 px-3 py-2 lg:hidden">
          <span className={cn("num text-[10.5px]", source === "live" ? "text-brand" : "text-sky")} dir="ltr">
            {source === "live" ? "LIVE RESULTS" : "SNAPSHOT RESULTS"} · v{results.version}
          </span>
          <button onClick={runLive} disabled={status === "running"}
            className="flex items-center gap-1.5 rounded-lg border border-brand/40 bg-brand/10 px-3 py-1.5 text-[11px] font-bold text-brand disabled:opacity-60">
            {status === "running" ? <Loader2 size={12} className="animate-spin" /> : <Play size={12} />}
            {status === "running" ? "محاسبه…" : "اجرای زنده"}
          </button>
        </div>

        <div key={page} className="fade-up">
          {page === "overview" && <Overview go={setPage} />}
          {page === "forward" && <Forward />}
          {page === "validation" && <Validation />}
          {page === "experiments" && <Experiments />}
          {page === "inversion" && <Inversion />}
          {page === "stages" && <Stages />}
          {page === "docs" && <Docs />}
        </div>

        <footer className="mt-8 border-t border-line pt-4 text-center text-[10.5px] leading-5 text-faint">
          SugarcaneRTM-Hybrid — ساخت پژوهشی فاز ۰–۳ (بدون داده محلی). هسته فیزیکی: PROSPECT‑D + FourSAIL (اعتبارسنجی‌شده در برابر prosail v2.0.5) •
          SRF: ESA COPE‑GSEG‑EOPG‑TN‑15‑0007 v4.0 • همه محاسبات سمت کاربر و بدون شبکه انجام می‌شود.
          <br />
          خروجی‌ها شبیه‌سازی‌شده‌اند و جایگزین اندازه‌گیری میدانی نیستند — فاز ۴ (اعتبارسنجی خارجی) در انتظار داده مستقل است.
        </footer>
      </main>
    </div>
  );
}

export default function App() {
  return (
    <AppProvider>
      <Shell />
    </AppProvider>
  );
}
