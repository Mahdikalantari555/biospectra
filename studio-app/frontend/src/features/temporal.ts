/** Temporal EKF-RTS canopy-water trajectory lab (explicitly synthetic demo). */

import "../styles/analytics.css";
import { api } from "../api/client";
import type { TemporalDemoRequest, TemporalDemoResponse } from "../api/types";
import type { ViewDispose } from "../app/shell";
import { InteractiveLineChart, type ChartVerticalMarker, type Series } from "../components/charts";
import { escapeHtml, fmt, setBanner } from "../components/ui";
import { fa } from "../i18n/fa";

const DEFAULT_PARAMS: Required<TemporalDemoRequest> = {
  days: 120,
  seed: 42,
  obs_interval_days: 10,
  noise_std: 0.08,
  irrigation_day: 55,
  irrigation_mm: 45,
};

function isAbort(error: unknown): boolean {
  return (
    (error instanceof DOMException && error.name === "AbortError") ||
    (error instanceof Error && error.name === "AbortError")
  );
}

function csvCell(value: unknown): string {
  const s = value === null || value === undefined ? "" : String(value);
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

function downloadTemporalCsv(data: TemporalDemoResponse, params: Required<TemporalDemoRequest>): void {
  const obsMap = new Map<number, number>();
  data.observed_days.forEach((d, idx) => obsMap.set(d, data.observed_cwc[idx]));
  const irrSet = new Set(data.irrigation_days ?? []);

  const comments = [
    `# evidence_level: ${data.evidence_level}`,
    `# target_note: ${data.target_note}`,
    `# seed: ${params.seed}, days: ${params.days}, obs_interval_days: ${params.obs_interval_days}, noise_std: ${params.noise_std}, irrigation_day: ${params.irrigation_day}, irrigation_mm: ${params.irrigation_mm}`,
    `# caveat: Local Gaussian EKF-RTS covariance only — NOT a Bayesian posterior or field validation.`,
  ];
  const header = [
    "day",
    "truth_cwc_kg_m2",
    "observed_cwc_kg_m2",
    "smoothed_cwc_kg_m2",
    "local_std_1sigma_kg_m2",
    "delta_cwc_since_prev_obs_kg_m2",
    "truth_lai_m2_m2",
    "smoothed_lai_m2_m2",
    "is_observed",
    "is_irrigation",
  ].join(",");

  let lastObsCwc: number | null = null;
  const rows = data.dates_day.map((day, i) => {
    const obs = obsMap.has(day) ? obsMap.get(day)! : null;
    let deltaObs: number | null = null;
    if (obs !== null) {
      if (lastObsCwc !== null) deltaObs = obs - lastObsCwc;
      lastObsCwc = obs;
    }
    return [
      day,
      data.truth_cwc[i],
      obs ?? "",
      data.smoothed_cwc[i],
      data.smoothed_std[i],
      deltaObs ?? "",
      data.truth_lai[i],
      data.smoothed_lai[i],
      obs !== null ? 1 : 0,
      irrSet.has(day) ? 1 : 0,
    ]
      .map(csvCell)
      .join(",");
  });

  const blob = new Blob([[...comments, header, ...rows].join("\n")], {
    type: "text/csv;charset=utf-8",
  });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `temporal-ekf-rts-synthetic-demo-seed${params.seed}.csv`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export async function renderTemporal(container: HTMLElement): Promise<ViewDispose> {
  const controller = new AbortController();
  const { signal } = controller;
  let disposed = false;
  let lastData: TemporalDemoResponse | null = null;
  let lastParams: Required<TemporalDemoRequest> = { ...DEFAULT_PARAMS };
  let filterEventsOnly = false;

  container.innerHTML = `
    <div class="view-header">
      <div>
        <p class="eyebrow">TEMPORAL EKF-RTS DEMO</p>
        <h1>${fa.temporal.heading}</h1>
        <p class="subhead">${fa.temporal.subtitle}</p>
      </div>
      <div class="view-actions">
        <button type="button" class="secondary-button" id="temp-csv-btn" disabled>${fa.common.downloadCsv}</button>
        <button type="button" class="secondary-button" id="temp-reset-btn">${fa.common.reset}</button>
        <button type="button" class="primary-button" id="temp-run-btn">${fa.temporal.runDemo}</button>
      </div>
    </div>

    <div class="caution-banner" role="note" style="margin-bottom:16px">
      <div class="temporal-evidence-bar">
        <span class="badge badge-warning ltr" id="temp-evidence-badge">evidence_level: synthetic_demo</span>
        <span class="badge badge-info">تشخیص گاوسی موضعی — نه توزیع پسین</span>
        <strong>${fa.science.syntheticDemo}</strong>
      </div>
      <div id="temp-target-note" style="font-weight:600;color:#f5dba2;margin-bottom:4px">
        CWC برگ سبز = 10 × Cw × LAI <span class="ltr">kg m⁻²</span>؛ بدون آب ساقه و غلاف
      </div>
      <ul id="temp-caveats" class="caution-points">
        <li>نوار ±1σ حاصل کوواریانس موضعی گاوسی فیلتر/هموارساز EKF-RTS است و نباید به‌عنوان بازه اطمینان یا توزیع پسین بیزی تفسیر شود.</li>
        <li>هیچ داده میدانی یا ماهواره‌ای واقعی در این دمو به‌کار نرفته است.</li>
      </ul>
    </div>

    <div id="temp-notice" class="notice info" hidden></div>

    <section class="panel" style="margin-bottom:16px">
      <div class="temporal-controls">
        <label>${fa.temporal.days}
          <input id="temp-days" type="number" min="10" max="365" step="5" value="${DEFAULT_PARAMS.days}">
        </label>
        <label>${fa.common.seed}
          <input id="temp-seed" type="number" min="0" max="999999" step="1" value="${DEFAULT_PARAMS.seed}">
        </label>
        <label>${fa.temporal.obsInterval}
          <input id="temp-interval" type="number" min="1" max="30" step="1" value="${DEFAULT_PARAMS.obs_interval_days}">
        </label>
        <label>${fa.temporal.noiseStd}
          <input id="temp-noise" type="number" min="0" max="0.5" step="0.01" value="${DEFAULT_PARAMS.noise_std}">
        </label>
        <label>${fa.temporal.irrigationDay}
          <input id="temp-irr-day" type="number" min="1" max="365" step="1" value="${DEFAULT_PARAMS.irrigation_day}">
        </label>
        <label>${fa.temporal.irrigationMm}
          <input id="temp-irr-mm" type="number" min="0" max="300" step="5" value="${DEFAULT_PARAMS.irrigation_mm}">
        </label>
      </div>
    </section>

    <div class="dash-kpi-grid" style="margin-bottom:16px">
      <div class="dash-kpi accent-amber">
        <span class="dash-kpi-label">${fa.temporal.rmseObs}</span>
        <strong class="dash-kpi-value num" id="temp-rmse-obs">—</strong>
        <span class="dash-kpi-sub"><span class="ltr">kg m⁻²</span> نسبت به مقدار واقعی مصنوعی</span>
      </div>
      <div class="dash-kpi">
        <span class="dash-kpi-label">${fa.temporal.rmseSmoothed}</span>
        <strong class="dash-kpi-value num" id="temp-rmse-smooth">—</strong>
        <span class="dash-kpi-sub"><span class="ltr">kg m⁻²</span> پس از هموارسازی EKF-RTS</span>
      </div>
      <div class="dash-kpi accent-blue">
        <span class="dash-kpi-label">${fa.temporal.meanStd}</span>
        <strong class="dash-kpi-value num" id="temp-mean-std">—</strong>
        <span class="dash-kpi-sub">میانگین انحراف موضعی گاوسی (±1σ)</span>
      </div>
      <div class="dash-kpi accent-purple">
        <span class="dash-kpi-label">کاهش RMSE (توصیفی)</span>
        <strong class="dash-kpi-value num" id="temp-improve">—</strong>
        <span class="dash-kpi-sub">صرفاً روی این سناریوی مصنوعی</span>
      </div>
    </div>

    <section class="panel" style="margin-bottom:16px">
      <div class="panel-heading">
        <div>
          <p class="eyebrow">DUAL Y-AXIS TRAJECTORY</p>
          <h2>مسیر زمانی CWC برگ سبز (چپ) و LAI (راست)</h2>
        </div>
        <div class="toolbar">
          <span class="tag tag-sm">${fa.temporal.stdBand}</span>
          <span class="event-pill irr">آبیاری</span>
        </div>
      </div>
      <div id="temp-chart" class="chart-wrap"></div>
    </section>

    <section class="panel">
      <div class="panel-heading">
        <div>
          <p class="eyebrow">SERIES &amp; DELTA TABLE</p>
          <h2>${fa.temporal.deltaTable}</h2>
        </div>
        <div class="chip-group">
          <button type="button" class="chip active" id="temp-filter-all">همه روزها</button>
          <button type="button" class="chip" id="temp-filter-events">فقط روزهای مشاهده / آبیاری</button>
        </div>
      </div>
      <div id="temp-table" class="table-wrap temporal-table-scroll">
        <div class="empty-state">${fa.common.loading}</div>
      </div>
    </section>`;

  const noticeEl = container.querySelector<HTMLElement>("#temp-notice")!;
  const runBtn = container.querySelector<HTMLButtonElement>("#temp-run-btn")!;
  const resetBtn = container.querySelector<HTMLButtonElement>("#temp-reset-btn")!;
  const csvBtn = container.querySelector<HTMLButtonElement>("#temp-csv-btn")!;
  const filterAllBtn = container.querySelector<HTMLButtonElement>("#temp-filter-all")!;
  const filterEventsBtn = container.querySelector<HTMLButtonElement>("#temp-filter-events")!;
  const evidenceBadge = container.querySelector<HTMLElement>("#temp-evidence-badge")!;
  const targetNoteEl = container.querySelector<HTMLElement>("#temp-target-note")!;
  const caveatsEl = container.querySelector<HTMLElement>("#temp-caveats")!;
  const tableBox = container.querySelector<HTMLElement>("#temp-table")!;

  const chart = new InteractiveLineChart(
    container.querySelector<HTMLElement>("#temp-chart")!,
    {
      title: "EKF-RTS — دموی مصنوعی CWC برگ سبز و LAI",
      xLabel: "روز",
      yLabel: "CWC برگ سبز (kg m⁻²)",
      y2Label: "LAI (m² m⁻²)",
      xUnit: "روز",
      yUnit: "kg m⁻²",
      y2Unit: "m² m⁻²",
      height: 360,
      exportFilename: "temporal-ekf-rts-synthetic-demo",
    },
  );

  function readInputs(): Required<TemporalDemoRequest> {
    const val = (id: string, fallback: number): number => {
      const n = Number(container.querySelector<HTMLInputElement>(id)?.value);
      return Number.isFinite(n) ? n : fallback;
    };
    const days = Math.max(10, Math.min(365, Math.round(val("#temp-days", DEFAULT_PARAMS.days))));
    return {
      days,
      seed: Math.max(0, Math.round(val("#temp-seed", DEFAULT_PARAMS.seed))),
      obs_interval_days: Math.max(1, Math.min(30, Math.round(val("#temp-interval", DEFAULT_PARAMS.obs_interval_days)))),
      noise_std: Math.max(0, Math.min(0.5, val("#temp-noise", DEFAULT_PARAMS.noise_std))),
      irrigation_day: Math.max(1, Math.min(days, Math.round(val("#temp-irr-day", DEFAULT_PARAMS.irrigation_day)))),
      irrigation_mm: Math.max(0, Math.min(300, val("#temp-irr-mm", DEFAULT_PARAMS.irrigation_mm))),
    };
  }

  function renderTable(data: TemporalDemoResponse): void {
    const obsMap = new Map<number, number>();
    data.observed_days.forEach((d, idx) => obsMap.set(d, data.observed_cwc[idx]));
    const irrSet = new Set(data.irrigation_days ?? []);

    let lastObsCwc: number | null = null;
    const rows = data.dates_day.map((day, i) => {
      const obs = obsMap.has(day) ? obsMap.get(day)! : null;
      const isIrr = irrSet.has(day);
      let deltaObs: number | null = null;
      if (obs !== null) {
        if (lastObsCwc !== null) deltaObs = obs - lastObsCwc;
        lastObsCwc = obs;
      }
      return {
        day,
        truthCwc: data.truth_cwc[i],
        obsCwc: obs,
        smoothCwc: data.smoothed_cwc[i],
        std: data.smoothed_std[i],
        deltaObs,
        truthLai: data.truth_lai[i],
        smoothLai: data.smoothed_lai[i],
        isObs: obs !== null,
        isIrr,
      };
    });

    const visible = filterEventsOnly ? rows.filter((r) => r.isObs || r.isIrr) : rows;
    if (visible.length === 0) {
      tableBox.innerHTML = `<div class="empty-state">${fa.chart.noData}</div>`;
      return;
    }

    tableBox.innerHTML = `
      <table>
        <thead>
          <tr>
            <th>روز</th>
            <th>CWC واقعی</th>
            <th>CWC مشاهده‌شده</th>
            <th>CWC هموارشده</th>
            <th>±1σ موضعی</th>
            <th>ΔCWC بین مشاهدات</th>
            <th>LAI واقعی</th>
            <th>LAI هموارشده</th>
            <th>رویداد</th>
          </tr>
        </thead>
        <tbody>
          ${visible
            .map((r) => {
              const pills: string[] = [];
              if (r.isObs) pills.push(`<span class="event-pill obs">مشاهده</span>`);
              if (r.isIrr) pills.push(`<span class="event-pill irr">آبیاری</span>`);
              const dClass =
                r.deltaObs === null ? "" : r.deltaObs > 0 ? "delta-pos" : r.deltaObs < 0 ? "delta-neg" : "";
              return `
                <tr>
                  <td class="num">${r.day}</td>
                  <td class="num">${fmt(r.truthCwc, 3)}</td>
                  <td class="num">${r.obsCwc !== null ? fmt(r.obsCwc, 3) : "—"}</td>
                  <td class="num">${fmt(r.smoothCwc, 3)}</td>
                  <td class="num">±${fmt(r.std, 3)}</td>
                  <td class="num ${dClass}">${
                    r.deltaObs !== null ? `${r.deltaObs >= 0 ? "+" : ""}${fmt(r.deltaObs, 3)}` : "—"
                  }</td>
                  <td class="num">${fmt(r.truthLai, 2)}</td>
                  <td class="num">${fmt(r.smoothLai, 2)}</td>
                  <td>${pills.join(" ") || "—"}</td>
                </tr>`;
            })
            .join("")}
        </tbody>
      </table>`;
  }

  function renderData(data: TemporalDemoResponse): void {
    lastData = data;
    csvBtn.disabled = false;

    evidenceBadge.textContent = `evidence_level: ${data.evidence_level || "synthetic_demo"}`;
    if (data.target_note) {
      targetNoteEl.innerHTML = `<span class="ltr">${escapeHtml(data.target_note)}</span>`;
    }
    if (Array.isArray(data.caveats) && data.caveats.length > 0) {
      caveatsEl.innerHTML = data.caveats.map((c) => `<li>${escapeHtml(c)}</li>`).join("");
    }

    const rmseObs = data.metrics?.rmse_obs;
    const rmseSmooth = data.metrics?.rmse_smoothed;
    const meanStd = data.metrics?.mean_std;
    container.querySelector<HTMLElement>("#temp-rmse-obs")!.textContent = fmt(rmseObs, 4);
    container.querySelector<HTMLElement>("#temp-rmse-smooth")!.textContent = fmt(rmseSmooth, 4);
    container.querySelector<HTMLElement>("#temp-mean-std")!.textContent = fmt(meanStd, 4);
    const improve =
      typeof rmseObs === "number" && rmseObs > 0 && typeof rmseSmooth === "number"
        ? ((1 - rmseSmooth / rmseObs) * 100)
        : null;
    container.querySelector<HTMLElement>("#temp-improve")!.textContent =
      improve !== null ? `${improve >= 0 ? "" : "+"}${improve.toFixed(1)}%` : "—";

    const primary: Series[] = [
      {
        label: fa.temporal.truthSeries,
        color: "#89a697",
        dashed: true,
        strokeWidth: 1.8,
        points: data.dates_day.map((d, i) => ({ x: d, y: data.truth_cwc[i] })),
      },
      {
        label: fa.temporal.smoothedSeries,
        color: "#39d98a",
        strokeWidth: 2.3,
        fillOpacity: 0.16,
        points: data.dates_day.map((d, i) => ({ x: d, y: data.smoothed_cwc[i] })),
        envelope: {
          lower: data.dates_day.map((d, i) => ({
            x: d,
            y: Math.max(0, data.smoothed_cwc[i] - (data.smoothed_std[i] ?? 0)),
          })),
          upper: data.dates_day.map((d, i) => ({
            x: d,
            y: data.smoothed_cwc[i] + (data.smoothed_std[i] ?? 0),
          })),
        },
      },
      {
        label: fa.temporal.observedSeries,
        color: "#f3c879",
        mode: "markers",
        markerRadius: 4.5,
        points: data.observed_days.map((d, i) => ({ x: d, y: data.observed_cwc[i] })),
      },
    ];

    const secondary: Series[] = [
      {
        label: "LAI واقعی",
        color: "#6ea8d9",
        dashed: true,
        strokeWidth: 1.5,
        yAxis: "right",
        points: data.dates_day.map((d, i) => ({ x: d, y: data.truth_lai[i] })),
      },
      {
        label: "LAI هموارشده",
        color: "#7cc4ff",
        strokeWidth: 1.9,
        yAxis: "right",
        points: data.dates_day.map((d, i) => ({ x: d, y: data.smoothed_lai[i] })),
      },
    ];

    const verticalMarkers: ChartVerticalMarker[] = (data.irrigation_days ?? []).map((day) => ({
      x: day,
      label: "آبیاری",
      color: "#7cc4ff",
      dashed: true,
    }));

    chart.setOptions({ verticalMarkers, secondarySeries: secondary });
    chart.setSeries(primary, fa.chart.noData);
    renderTable(data);
  }

  async function runDemo(): Promise<void> {
    if (disposed) return;
    lastParams = readInputs();
    noticeEl.hidden = true;
    runBtn.disabled = true;
    try {
      const res = await api.temporalDemo(lastParams, { signal });
      if (disposed) return;
      renderData(res);
    } catch (error) {
      if (disposed || isAbort(error)) return;
      noticeEl.hidden = false;
      setBanner(noticeEl, "error", error instanceof Error ? error.message : fa.errors.generic);
    } finally {
      if (!disposed) runBtn.disabled = false;
    }
  }

  runBtn.addEventListener("click", () => void runDemo());
  resetBtn.addEventListener("click", () => {
    container.querySelector<HTMLInputElement>("#temp-days")!.value = String(DEFAULT_PARAMS.days);
    container.querySelector<HTMLInputElement>("#temp-seed")!.value = String(DEFAULT_PARAMS.seed);
    container.querySelector<HTMLInputElement>("#temp-interval")!.value = String(DEFAULT_PARAMS.obs_interval_days);
    container.querySelector<HTMLInputElement>("#temp-noise")!.value = String(DEFAULT_PARAMS.noise_std);
    container.querySelector<HTMLInputElement>("#temp-irr-day")!.value = String(DEFAULT_PARAMS.irrigation_day);
    container.querySelector<HTMLInputElement>("#temp-irr-mm")!.value = String(DEFAULT_PARAMS.irrigation_mm);
    void runDemo();
  });
  csvBtn.addEventListener("click", () => {
    if (lastData) downloadTemporalCsv(lastData, lastParams);
  });
  filterAllBtn.addEventListener("click", () => {
    filterEventsOnly = false;
    filterAllBtn.classList.add("active");
    filterEventsBtn.classList.remove("active");
    if (lastData) renderTable(lastData);
  });
  filterEventsBtn.addEventListener("click", () => {
    filterEventsOnly = true;
    filterEventsBtn.classList.add("active");
    filterAllBtn.classList.remove("active");
    if (lastData) renderTable(lastData);
  });

  await runDemo();

  return () => {
    disposed = true;
    chart.destroy();
    controller.abort();
  };
}
