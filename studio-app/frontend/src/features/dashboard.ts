/** Executive Dashboard view: KPI strip, engine/SRF provenance, quick-launch cards, recent runs, scientific cautions. */

import "../styles/analytics.css";
import { api } from "../api/client";
import type { Health, JobRecord, RunSummary, SrfSetInfo } from "../api/types";
import { navigate, type ViewDispose } from "../app/shell";
import { getLabState, setLabState } from "../app/state";
import { escapeHtml, setBanner, stateBadge } from "../components/ui";
import { fa } from "../i18n/fa";

interface LaunchCardDef {
  path: string;
  title: string;
  subtitle: string;
  tag: string;
  tone: "green" | "blue" | "amber" | "purple";
  icon: string;
}

const LAUNCH_CARDS: LaunchCardDef[] = [
  {
    path: "/workbench",
    title: fa.nav.workbench,
    subtitle: "شبیه‌سازی زنده PROSAIL، مقایسه سناریوها، بارگذاری CSV و وارون‌سازی مستقیم با پخش زنده SSE.",
    tag: "FORWARD + INVERT",
    tone: "green",
    icon: '<path d="M4 17l4-4 3 3 5-7 4 5"/><path d="M3 20h18"/>',
  },
  {
    path: "/spectral",
    title: fa.nav.spectral,
    subtitle: "منحنی‌های عبور باندی SRF، مقایسه با طیف مرجع فریز‌شده و محاسبه زنده شاخص‌های طیفی.",
    tag: "SRF & INDICES",
    tone: "blue",
    icon: '<path d="M3 16c2-8 4-8 6 0s4 8 6-6 4-4 6 4"/>',
  },
  {
    path: "/synthetic",
    title: fa.nav.synthetic,
    subtitle: "آزمایشگاه بازیابی مصنوعی (inverse-crime): مقایسه چندالگوریتم و خروجی CSV واقعی/بازیابی‌شده.",
    tag: "SYNTHETIC TEST",
    tone: "amber",
    icon: '<path d="M9 3h6v4l4 10a2 2 0 0 1-1.9 2.7H6.9A2 2 0 0 1 5 17L9 7V3z"/><path d="M8 14h8"/>',
  },
  {
    path: "/uncertainty",
    title: fa.nav.uncertainty,
    subtitle: "حساسیت موضعی، شاخص هم‌خطی، پروفایل‌لایکلیهود و پراکندگی چندشروع (نه توزیع پسین).",
    tag: "DIAGNOSTICS",
    tone: "purple",
    icon: '<path d="M4 12h4m8 0h4"/><circle cx="12" cy="12" r="4"/><path d="M12 4v4m0 8v4"/>',
  },
  {
    path: "/satellite",
    title: fa.nav.satellite,
    subtitle: "پردازش پنجره‌ای GeoTIFF با حفظ CRS، پیش‌نمایش رستر، ROI، راهنمای وضعیت و هیستوگرام.",
    tag: "RASTER GIS",
    tone: "blue",
    icon: '<circle cx="12" cy="12" r="3"/><path d="M3 12h3m12 0h3M12 3v3m0 12v3"/>',
  },
  {
    path: "/temporal",
    title: fa.nav.temporal,
    subtitle: "دموی مصنوعی EKF-RTS برای CWC برگ سبز با محور Y دوگانه (LAI) و نشانگر آبیاری.",
    tag: "EKF-RTS DEMO",
    tone: "amber",
    icon: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 10h18"/><path d="M7 16l3-3 3 2 4-3"/>',
  },
  {
    path: "/experiments",
    title: fa.nav.experiments,
    subtitle: "آزمایش‌های خودکار قابل بازتولید از روی manifest و مقایسه سطوح نویز/الگوریتم.",
    tag: "BENCHMARK",
    tone: "purple",
    icon: '<path d="M5 4h14v4H5z"/><path d="M7 8v12m5-12v12m5-12v12"/><path d="M5 14h14"/>',
  },
  {
    path: "/results",
    title: fa.nav.results,
    subtitle: "مدیریت، جستجو، مقایسه کنارهم، حذف، اجرای مجدد و دریافت خروجی‌های تمام اجراها.",
    tag: "RUN ARCHIVE",
    tone: "green",
    icon: '<path d="M6 3h9l4 4v14H6z"/><path d="M14 3v5h5"/><path d="M9 13h6m-6 4h4"/>',
  },
];

function formatDate(iso: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("fa-IR", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function isAbort(error: unknown): boolean {
  return (
    (error instanceof DOMException && error.name === "AbortError") ||
    (error instanceof Error && error.name === "AbortError")
  );
}

export async function renderDashboard(container: HTMLElement): Promise<ViewDispose> {
  const controller = new AbortController();
  const { signal } = controller;
  let disposed = false;

  container.innerHTML = `
    <div class="view-header">
      <div>
        <p class="eyebrow">OVERVIEW</p>
        <h1>${fa.dashboard.heading}</h1>
        <p class="subhead">${fa.dashboard.subtitle}</p>
      </div>
      <div class="view-actions">
        <button type="button" class="secondary-button" id="dash-refresh">↻ بازخوانی</button>
        <a href="#/workbench" class="primary-button" style="text-decoration:none">${fa.nav.workbench}</a>
      </div>
    </div>

    <div id="dash-notice" class="notice info" hidden></div>

    <div class="caution-banner" role="note" style="margin-bottom:18px">
      <strong>⚠ ${fa.science.cautionTitle}:</strong>
      <ul class="caution-points">
        <li>${fa.science.rmseNotAccuracy}</li>
        <li>${fa.science.cwVsCwc}</li>
        <li>${fa.science.localDiagnosticOnly}</li>
      </ul>
    </div>

    <div class="dash-kpi-grid" id="dash-kpis">
      <div class="dash-kpi">
        <span class="dash-kpi-label">${fa.dashboard.targetLabel}</span>
        <strong class="dash-kpi-value ltr">Cw (g cm⁻²)</strong>
        <span class="dash-kpi-sub">≠ CWC تاج‌پوشش برگ (Cw × LAI) بدون آب ساقه و غلاف</span>
      </div>
      <div class="dash-kpi accent-blue">
        <span class="dash-kpi-label">${fa.dashboard.modelStatus}</span>
        <strong class="dash-kpi-value" id="kpi-engine">…</strong>
        <span class="dash-kpi-sub ltr" id="kpi-engine-sub">${fa.common.loading}</span>
      </div>
      <div class="dash-kpi accent-amber">
        <span class="dash-kpi-label">${fa.dashboard.srfCatalog}</span>
        <strong class="dash-kpi-value num" id="kpi-srf">—</strong>
        <span class="dash-kpi-sub" id="kpi-srf-sub">در حال بررسی مرجعیت…</span>
      </div>
      <div class="dash-kpi">
        <span class="dash-kpi-label">${fa.dashboard.totalRuns}</span>
        <strong class="dash-kpi-value num" id="kpi-runs">—</strong>
        <span class="dash-kpi-sub" id="kpi-runs-sub">—</span>
      </div>
      <div class="dash-kpi accent-blue">
        <span class="dash-kpi-label">${fa.dashboard.activeJobs}</span>
        <strong class="dash-kpi-value num" id="kpi-jobs">—</strong>
        <span class="dash-kpi-sub" id="kpi-jobs-sub">در صف یا در حال اجرا</span>
      </div>
      <div class="dash-kpi accent-purple">
        <span class="dash-kpi-label">آخرین اجرا</span>
        <div class="dash-kpi-value" id="kpi-latest">—</div>
        <span class="dash-kpi-sub" id="kpi-latest-sub">—</span>
      </div>
    </div>

    <section class="panel">
      <div class="panel-heading">
        <div>
          <p class="eyebrow">DUAL-LAB WORKSPACE</p>
          <h2>${fa.dashboard.quickLaunch}</h2>
        </div>
        <span class="tag">PROSAIL • 4SAIL • EKF-RTS</span>
      </div>
      <div class="launch-grid">
        ${LAUNCH_CARDS.map(
          (card) => `
          <a class="launch-card tone-${card.tone}" href="#${card.path}">
            <div class="launch-card-top">
              <span class="launch-icon" aria-hidden="true">
                <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${card.icon}</svg>
              </span>
              <span class="tag tag-sm ltr">${card.tag}</span>
            </div>
            <h3>${escapeHtml(card.title)}</h3>
            <p>${escapeHtml(card.subtitle)}</p>
            <span class="launch-cta">${fa.dashboard.openView} ←</span>
          </a>`,
        ).join("")}
      </div>
    </section>

    <div class="dash-section-grid">
      <section class="panel">
        <div class="panel-heading">
          <div>
            <p class="eyebrow">RECENT ACTIVITY</p>
            <h2>${fa.dashboard.recentRuns}</h2>
          </div>
          <a href="#/results" class="text-button">مشاهده همه ←</a>
        </div>
        <div id="dash-recent-runs" class="table-wrap">
          <div class="empty-state">${fa.common.loading}</div>
        </div>
      </section>

      <section class="panel">
        <div class="panel-heading">
          <div>
            <p class="eyebrow">PROVENANCE &amp; AUTHORITY</p>
            <h2>مرجعیت موتور و SRF</h2>
          </div>
        </div>
        <div id="dash-provenance" class="stack" style="gap:12px;margin-top:10px">
          <div class="muted">${fa.common.loading}</div>
        </div>
      </section>
    </div>`;

  const noticeEl = container.querySelector<HTMLElement>("#dash-notice")!;
  const refreshBtn = container.querySelector<HTMLButtonElement>("#dash-refresh")!;

  async function load(): Promise<void> {
    if (disposed) return;
    noticeEl.hidden = true;
    refreshBtn.disabled = true;

    const [healthRes, srfRes, runsRes, jobsRes] = await Promise.allSettled([
      api.health({ signal }),
      api.srfList({ signal }),
      api.runs({ signal }),
      api.jobs(undefined, { signal }),
    ]);

    if (disposed) return;
    refreshBtn.disabled = false;

    const allFailed =
      healthRes.status === "rejected" &&
      srfRes.status === "rejected" &&
      runsRes.status === "rejected" &&
      jobsRes.status === "rejected";

    if (allFailed) {
      if (isAbort(healthRes.reason)) return;
      noticeEl.hidden = false;
      setBanner(noticeEl, "error", "ارتباط با API محلی BioSpectra برقرار نشد. وضعیت سرور پشتیبان را بررسی کنید.");
    }

    const health: Health | null = healthRes.status === "fulfilled" ? healthRes.value : null;
    const srfs: SrfSetInfo[] = srfRes.status === "fulfilled" ? srfRes.value.sets ?? [] : [];
    const runs: RunSummary[] = runsRes.status === "fulfilled" ? runsRes.value.runs ?? [] : [];
    const jobs: JobRecord[] = jobsRes.status === "fulfilled" ? jobsRes.value.jobs ?? [] : [];

    // Engine KPI
    const kpiEngine = container.querySelector<HTMLElement>("#kpi-engine")!;
    const kpiEngineSub = container.querySelector<HTMLElement>("#kpi-engine-sub")!;
    if (health) {
      kpiEngine.innerHTML = health.model_available
        ? `<span class="badge badge-success">${fa.app.engineReady}</span>`
        : `<span class="badge badge-danger">${fa.app.engineMissing}</span>`;
      kpiEngineSub.textContent = `${health.model_id} · ${health.model_version}`;
    } else {
      kpiEngine.innerHTML = `<span class="badge badge-warning">${fa.app.offline}</span>`;
      kpiEngineSub.textContent = "—";
    }

    // SRF KPI
    const authCount =
      health?.srf_authoritative_count ??
      srfs.filter((item) => item.authority === "authoritative").length;
    const expCount = srfs.filter((item) => item.authority !== "authoritative").length;
    const totalSrf = health?.srf_count ?? srfs.length;
    container.querySelector<HTMLElement>("#kpi-srf")!.textContent = String(totalSrf);
    container.querySelector<HTMLElement>("#kpi-srf-sub")!.innerHTML =
      totalSrf > 0
        ? `<span class="ok-note" style="font-size:10.5px">${authCount} رسمی</span> · <span class="warn-note" style="font-size:10.5px">${expCount} اکتشافی</span>`
        : "هیچ SRF ثبت نشده";

    // Runs KPI
    const succeededCount = runs.filter((r) => r.state === "succeeded").length;
    const failedCount = runs.filter((r) => r.state === "failed").length;
    container.querySelector<HTMLElement>("#kpi-runs")!.textContent = String(runs.length);
    container.querySelector<HTMLElement>("#kpi-runs-sub")!.textContent =
      runs.length > 0 ? `${succeededCount} موفق · ${failedCount} ناموفق` : fa.common.noRuns;

    // Active jobs KPI (combine server jobs + local tracked jobs)
    const activeStates = new Set(["queued", "running"]);
    const activeIds = new Set<string>([
      ...jobs.filter((j) => activeStates.has(j.state)).map((j) => j.run_id),
      ...Object.keys(getLabState().activeJobs),
    ]);
    container.querySelector<HTMLElement>("#kpi-jobs")!.textContent = String(activeIds.size);
    container.querySelector<HTMLElement>("#kpi-jobs-sub")!.textContent =
      activeIds.size > 0 ? "در حال پردازش یا در صف" : "هیچ کار فعالی وجود ندارد";

    // Latest run KPI
    const latest = runs[0] ?? null;
    const kpiLatest = container.querySelector<HTMLElement>("#kpi-latest")!;
    const kpiLatestSub = container.querySelector<HTMLElement>("#kpi-latest-sub")!;
    if (latest) {
      kpiLatest.innerHTML = stateBadge(latest.state ?? "queued");
      kpiLatestSub.textContent = `${latest.kind ?? "run"} · ${formatDate(latest.created_at)}`;
    } else {
      kpiLatest.textContent = "—";
      kpiLatestSub.textContent = fa.common.noRuns;
    }

    // Recent runs table
    const recentBox = container.querySelector<HTMLElement>("#dash-recent-runs")!;
    const recent = runs.slice(0, 8);
    if (recent.length === 0) {
      recentBox.innerHTML = `<div class="empty-state">${fa.common.noRuns}</div>`;
    } else {
      recentBox.innerHTML = `
        <table>
          <thead>
            <tr>
              <th>${fa.common.state}</th>
              <th>${fa.common.kind}</th>
              <th>${fa.common.title} / شناسه</th>
              <th>${fa.common.created}</th>
            </tr>
          </thead>
          <tbody>
            ${recent
              .map(
                (run) => `
              <tr class="dash-row-clickable" data-run-id="${escapeHtml(run.run_id)}" data-run-kind="${escapeHtml(run.kind ?? "")}" tabindex="0">
                <td>${stateBadge(run.state ?? "queued")}</td>
                <td><span class="tag tag-sm ltr">${escapeHtml(run.kind ?? "—")}</span></td>
                <td>
                  <div style="font-weight:600;color:var(--text-soft)">${escapeHtml(run.title || run.message || run.run_id.slice(0, 12))}</div>
                  <div class="muted ltr" style="font-size:10px">${escapeHtml(run.run_id.slice(0, 16))}</div>
                </td>
                <td class="muted">${escapeHtml(formatDate(run.created_at))}</td>
              </tr>`,
              )
              .join("")}
          </tbody>
        </table>`;
      recentBox.querySelectorAll<HTMLTableRowElement>("[data-run-id]").forEach((row) => {
        const openRun = (): void => {
          const runId = row.dataset.runId;
          if (runId) setLabState({ lastInversionRunId: runId });
          navigate("/results");
        };
        row.addEventListener("click", openRun);
        row.addEventListener("keydown", (event) => {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            openRun();
          }
        });
      });
    }

    // Provenance panel
    const provBox = container.querySelector<HTMLElement>("#dash-provenance")!;
    const srfCards = srfs.length
      ? srfs
          .map((s) => {
            const isAuth = s.authority === "authoritative";
            return `
            <div class="prov-card ${isAuth ? "authoritative" : "exploratory"}">
              <span class="badge ${isAuth ? "badge-success" : "badge-warning"}">${
                isAuth ? "authoritative" : "exploratory"
              }</span>
              <div>
                <div class="ltr" style="font-weight:600">${escapeHtml(s.id)}</div>
                <div class="muted">${escapeHtml(s.source)} · v${escapeHtml(s.version)} · <span class="num">${s.n_bands}</span> باند</div>
              </div>
            </div>`;
          })
          .join("")
      : `<div class="muted">اطلاعات SRF در دسترس نیست.</div>`;

    const deps = health?.dependencies
      ? Object.entries(health.dependencies)
          .map(
            ([name, ver]) =>
              `<span class="tag tag-sm ltr">${escapeHtml(name)}: ${escapeHtml(ver ?? "missing")}</span>`,
          )
          .join("")
      : "";

    provBox.innerHTML = `
      <div>
        <div class="muted" style="margin-bottom:6px">مجموعه‌های SRF بارگذاری‌شده (تفکیک دقیق رسمی و اکتشافی):</div>
        <div class="provenance-grid">${srfCards}</div>
      </div>
      ${
        expCount > 0
          ? `<div class="label-note">⚠ ${expCount} مجموعه SRF از نوع <strong>exploratory</strong> است و نباید به‌عنوان منحنی رسمی ESA گزارش شود.</div>`
          : ""
      }
      ${
        deps
          ? `<div>
              <div class="muted">نسخه وابستگی‌های عددی موتور:</div>
              <div class="dep-list">${deps}</div>
            </div>`
          : ""
      }
      <div class="label-note">
        تمایز علمی: آب برگ (<span class="ltr">Cw / EWT, g cm⁻²</span>) با آب تاج‌پوشش برگ (<span class="ltr">CWC = 10 × Cw × LAI, kg m⁻²</span>) برابر نیست و هیچ‌کدام شامل آب ساقه یا غلاف نیستند.
      </div>`;
  }

  refreshBtn.addEventListener("click", () => void load());
  await load();

  return () => {
    disposed = true;
    controller.abort();
  };
}
