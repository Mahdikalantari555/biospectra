/** Spectral Analysis & SRF view: filled bandpass curves, frozen reference spectrum, residuals, live spectral indices. */

import "../styles/analytics.css";
import { api } from "../api/client";
import type {
  ForwardResponse,
  SpectralIndexResult,
  SrfBandCurve,
  SrfDetail,
  SrfSetInfo,
} from "../api/types";
import type { ViewDispose } from "../app/shell";
import { getLabState, setLabState } from "../app/state";
import { InteractiveLineChart, type Series } from "../components/charts";
import { loadParams, renderControls, toSettings, type ParamState } from "../components/controls";
import { escapeHtml, fmt, setBanner, warnList } from "../components/ui";
import { fa } from "../i18n/fa";
import { createSequencer } from "../utils/debounce";

const BAND_COLORS = [
  "#5c9eff",
  "#39d98a",
  "#ff7b7b",
  "#f3c879",
  "#c792ea",
  "#52e0d4",
  "#ffa86b",
  "#a8e063",
  "#f080b8",
  "#7cc4ff",
  "#80f0a8",
  "#ffd97d",
  "#b39ddb",
];

function isAbort(error: unknown): boolean {
  return (
    (error instanceof DOMException && error.name === "AbortError") ||
    (error instanceof Error && error.name === "AbortError")
  );
}

/** Normalize SRF band curve objects gracefully across minor payload differences. */
function normalizeSrfBands(detail: SrfDetail): SrfBandCurve[] {
  if (!Array.isArray(detail.bands)) return [];
  return detail.bands
    .map((band) => {
      const raw = band as unknown as Record<string, unknown>;
      const name = String(raw.name ?? raw.id ?? raw.band ?? "B?");
      const wl = Array.isArray(raw.wavelength_nm) ? raw.wavelength_nm.map(Number) : [];
      const resp = Array.isArray(raw.response)
        ? raw.response.map(Number)
        : Array.isArray(raw.weights)
          ? raw.weights.map(Number)
          : [];
      const centroid = Number(raw.centroid_nm ?? raw.center_nm ?? (wl.length ? wl[Math.floor(wl.length / 2)] : 0));
      const peak = Number(raw.peak_nm ?? centroid);
      const fwhm = Number(raw.fwhm_nm ?? 0);
      return {
        name,
        wavelength_nm: wl,
        response: resp,
        centroid_nm: centroid,
        peak_nm: peak,
        fwhm_nm: fwhm,
      };
    })
    .filter((b) => b.wavelength_nm.length > 0 && b.response.length === b.wavelength_nm.length);
}

/** Resolve convolved band reflectance even if keys differ by leading zero (B04 vs B4). */
function lookupBandValue(
  bands: Record<string, number> | undefined,
  bandName: string,
): number | null {
  if (!bands) return null;
  if (bandName in bands && Number.isFinite(bands[bandName])) return bands[bandName];
  const m = bandName.match(/^B0?(\d+)(A?)$/i);
  if (m) {
    const padded = `B${m[1].padStart(2, "0")}${m[2].toUpperCase()}`;
    const short = `B${Number(m[1])}${m[2].toUpperCase()}`;
    if (padded in bands && Number.isFinite(bands[padded])) return bands[padded];
    if (short in bands && Number.isFinite(bands[short])) return bands[short];
  }
  return null;
}

export async function renderSpectral(container: HTMLElement): Promise<ViewDispose> {
  const controller = new AbortController();
  const { signal } = controller;
  const forwardSeq = createSequencer(220);
  const indicesSeq = createSequencer(240);
  let disposed = false;

  let params: ParamState[] = [];
  let srfSets: SrfSetInfo[] = [];
  let activeSrfId = "";
  let normalizedBands: SrfBandCurve[] = [];
  let currentSpectrum: ForwardResponse | null = null;
  let refSpectrum: ForwardResponse | null = null;

  container.innerHTML = `
    <div class="view-header">
      <div>
        <p class="eyebrow">SPECTRAL &amp; SRF</p>
        <h1>${fa.spectral.heading}</h1>
        <p class="subhead">${fa.spectral.subtitle}</p>
      </div>
      <div class="view-actions">
        <span class="ref-chip" id="spec-ref-chip" hidden>مرجع ثبت‌شده است</span>
        <button type="button" class="secondary-button" id="spec-freeze-btn">${fa.spectral.freezeRef}</button>
        <button type="button" class="secondary-button" id="spec-clear-ref-btn" hidden>${fa.spectral.clearRef}</button>
      </div>
    </div>

    <div id="spec-notice" class="notice info" hidden></div>

    <section class="panel">
      <div class="srf-header-bar">
        <div class="srf-selector-group">
          <label for="spec-srf-select" style="font-size:12px;color:var(--text-soft);font-weight:600">${fa.workbench.srfSelect}:</label>
          <select id="spec-srf-select" aria-label="${fa.workbench.srfSelect}"></select>
          <span id="spec-srf-badge" class="badge badge-muted">—</span>
        </div>
        <div id="spec-srf-meta" class="srf-meta-strip" style="margin-top:0"></div>
      </div>
      <div id="spec-srf-authority-warn" class="caution-banner" style="margin-top:12px" hidden></div>
    </section>

    <div class="spectral-layout">
      <section class="panel parameter-panel">
        <div class="panel-heading">
          <div>
            <p class="eyebrow">PROSAIL INPUTS</p>
            <h2>${fa.workbench.heading}</h2>
          </div>
          <button type="button" class="text-button" id="spec-reset-params">${fa.common.reset}</button>
        </div>
        <p class="muted" style="margin:6px 0 8px">پارامترها با تأخیر کوتاه روی طیف بازتابندگی، باندهای SRF و شاخص‌های طیفی اعمال می‌شوند.</p>
        <div id="spec-controls" class="spectral-params-scroll" data-show-advanced="true">
          <div class="empty-state">${fa.common.loading}</div>
        </div>
      </section>

      <div class="stack">
        <section class="panel">
          <div class="panel-heading">
            <div>
              <p class="eyebrow">HYPERSPECTRAL + SRF BANDS</p>
              <h2>${fa.workbench.spectrum}</h2>
            </div>
            <span class="tag tag-sm" id="spec-status-tag">${fa.common.loading}</span>
          </div>
          <div id="spec-spectrum-chart" class="chart-wrap"></div>
          <div id="spec-delta-wrap" hidden>
            <div class="panel-heading residual-heading">
              <div>
                <p class="eyebrow">REFERENCE DELTA</p>
                <h2>${fa.spectral.deltaRef}</h2>
              </div>
              <span class="muted ltr" id="spec-delta-stats">—</span>
            </div>
            <div id="spec-delta-chart" class="chart-wrap compact"></div>
          </div>
        </section>

        <section class="panel">
          <div class="panel-heading">
            <div>
              <p class="eyebrow">VEGETATION &amp; WATER INDICES</p>
              <h2>${fa.spectral.indices}</h2>
            </div>
            <span class="muted" id="spec-indices-srf">—</span>
          </div>
          <div id="spec-indices-warnings"></div>
          <div id="spec-indices-grid" class="indices-grid">
            <div class="empty-state">${fa.common.loading}</div>
          </div>
        </section>
      </div>
    </div>

    <section class="panel" style="margin-top:18px">
      <div class="panel-heading">
        <div>
          <p class="eyebrow">BANDPASS RESPONSE</p>
          <h2>${fa.spectral.srfCurves}</h2>
        </div>
        <span class="tag tag-sm" id="spec-srf-count">—</span>
      </div>
      <div id="spec-srf-chart" class="chart-wrap"></div>
      <div class="panel-heading" style="margin-top:16px">
        <h2 style="font-size:14px">${fa.spectral.srfBands}</h2>
      </div>
      <div id="spec-srf-table" class="table-wrap">
        <div class="empty-state">${fa.common.loading}</div>
      </div>
    </section>`;

  const noticeEl = container.querySelector<HTMLElement>("#spec-notice")!;
  const srfSelect = container.querySelector<HTMLSelectElement>("#spec-srf-select")!;
  const srfBadge = container.querySelector<HTMLElement>("#spec-srf-badge")!;
  const srfMeta = container.querySelector<HTMLElement>("#spec-srf-meta")!;
  const srfAuthWarn = container.querySelector<HTMLElement>("#spec-srf-authority-warn")!;
  const srfCountTag = container.querySelector<HTMLElement>("#spec-srf-count")!;
  const srfTableBox = container.querySelector<HTMLElement>("#spec-srf-table")!;
  const controlsBox = container.querySelector<HTMLElement>("#spec-controls")!;
  const statusTag = container.querySelector<HTMLElement>("#spec-status-tag")!;
  const refChip = container.querySelector<HTMLElement>("#spec-ref-chip")!;
  const freezeBtn = container.querySelector<HTMLButtonElement>("#spec-freeze-btn")!;
  const clearRefBtn = container.querySelector<HTMLButtonElement>("#spec-clear-ref-btn")!;
  const resetParamsBtn = container.querySelector<HTMLButtonElement>("#spec-reset-params")!;
  const deltaWrap = container.querySelector<HTMLElement>("#spec-delta-wrap")!;
  const deltaStats = container.querySelector<HTMLElement>("#spec-delta-stats")!;
  const indicesGrid = container.querySelector<HTMLElement>("#spec-indices-grid")!;
  const indicesWarn = container.querySelector<HTMLElement>("#spec-indices-warnings")!;
  const indicesSrf = container.querySelector<HTMLElement>("#spec-indices-srf")!;

  const spectrumChart = new InteractiveLineChart(
    container.querySelector<HTMLElement>("#spec-spectrum-chart")!,
    {
      title: "طیف بازتابندگی PROSAIL",
      xLabel: "طول موج (nm)",
      yLabel: "بازتابندگی (ρ)",
      xUnit: "nm",
      height: 320,
      exportFilename: "spectral-reflectance",
    },
  );

  const deltaChart = new InteractiveLineChart(
    container.querySelector<HTMLElement>("#spec-delta-chart")!,
    {
      title: "اختلاف بازتابندگی (فعلی − مرجع)",
      xLabel: "طول موج (nm)",
      yLabel: "Δρ",
      xUnit: "nm",
      height: 195,
      horizontalLine: 0,
      exportFilename: "spectral-delta-ref",
    },
  );

  const srfChart = new InteractiveLineChart(
    container.querySelector<HTMLElement>("#spec-srf-chart")!,
    {
      title: "تابع پاسخ طیفی (SRF)",
      xLabel: "طول موج (nm)",
      yLabel: "پاسخ نسبی",
      xUnit: "nm",
      height: 290,
      yDomain: [0, 1.08],
      exportFilename: "srf-bandpass-curves",
    },
  );

  function renderSrfAuthority(info: SrfSetInfo | null, detail: SrfDetail | null): void {
    const auth = detail?.authority ?? info?.authority ?? "exploratory";
    const isAuth = auth === "authoritative";
    srfBadge.className = `badge ${isAuth ? "badge-success" : "badge-warning"}`;
    srfBadge.textContent = isAuth
      ? fa.science.authoritativeSrf
      : "اکتشافی / تقریبی (exploratory)";

    const prov = detail?.provenance ?? info?.provenance ?? {};
    const parts: string[] = [];
    const ver = detail?.version ?? info?.version;
    if (ver) parts.push(`نسخه: <span class="ltr">${escapeHtml(ver)}</span>`);
    if (info?.source) parts.push(`منبع: <span class="ltr">${escapeHtml(info.source)}</span>`);
    if (detail?.sensor) parts.push(`سنسور: <span class="ltr">${escapeHtml(detail.sensor)}</span>`);
    if (typeof prov.official_url === "string") {
      parts.push(`مرجع: <span class="ltr">${escapeHtml(prov.official_url)}</span>`);
    }
    if (typeof prov.note === "string") {
      parts.push(escapeHtml(prov.note));
    }
    srfMeta.innerHTML = parts.join(" · ");

    if (!isAuth) {
      srfAuthWarn.hidden = false;
      srfAuthWarn.innerHTML = `<strong>⚠ ${fa.common.warning}:</strong> ${fa.science.exploratorySrf}`;
    } else {
      srfAuthWarn.hidden = true;
    }
  }

  function renderSrfCurvesAndTable(): void {
    srfCountTag.textContent = `${normalizedBands.length} باند`;
    const series: Series[] = normalizedBands.map((band, idx) => ({
      label: band.name,
      color: BAND_COLORS[idx % BAND_COLORS.length],
      fill: true,
      fillOpacity: 0.2,
      strokeWidth: 1.8,
      points: band.wavelength_nm.map((wl, i) => ({ x: wl, y: band.response[i] })),
    }));
    srfChart.setSeries(series, "منحنی عبور باندی برای این SRF در دسترس نیست.");
    renderBandTable();
  }

  function renderBandTable(): void {
    if (normalizedBands.length === 0) {
      srfTableBox.innerHTML = `<div class="empty-state">${fa.chart.noData}</div>`;
      return;
    }
    const hasRef = Boolean(refSpectrum?.bands);
    srfTableBox.innerHTML = `
      <table>
        <thead>
          <tr>
            <th>باند</th>
            <th>${fa.spectral.centroid}</th>
            <th>${fa.spectral.peak}</th>
            <th>${fa.spectral.fwhm}</th>
            <th>محدوده (nm)</th>
            <th>بازتابندگی فعلی</th>
            ${hasRef ? `<th>بازتابندگی مرجع</th><th>Δ</th>` : ""}
          </tr>
        </thead>
        <tbody>
          ${normalizedBands
            .map((band, idx) => {
              const color = BAND_COLORS[idx % BAND_COLORS.length];
              const lo = Math.min(...band.wavelength_nm);
              const hi = Math.max(...band.wavelength_nm);
              const cur = lookupBandValue(currentSpectrum?.bands, band.name);
              const ref = lookupBandValue(refSpectrum?.bands, band.name);
              const delta = cur !== null && ref !== null ? cur - ref : null;
              return `
                <tr>
                  <td><span class="band-swatch" style="background:${color}"></span><span class="ltr">${escapeHtml(band.name)}</span></td>
                  <td class="num">${fmt(band.centroid_nm, 1)}</td>
                  <td class="num">${fmt(band.peak_nm, 1)}</td>
                  <td class="num">${fmt(band.fwhm_nm, 1)}</td>
                  <td class="num">${fmt(lo, 0)}–${fmt(hi, 0)}</td>
                  <td class="num">${cur !== null ? fmt(cur, 4) : "—"}</td>
                  ${
                    hasRef
                      ? `<td class="num">${ref !== null ? fmt(ref, 4) : "—"}</td>
                         <td class="num ${delta !== null ? (delta > 0 ? "delta-pos" : delta < 0 ? "delta-neg" : "") : ""}">${
                           delta !== null ? `${delta >= 0 ? "+" : ""}${fmt(delta, 4)}` : "—"
                         }</td>`
                      : ""
                  }
                </tr>`;
            })
            .join("")}
        </tbody>
      </table>`;
  }

  function renderSpectrumAndDelta(): void {
    const series: Series[] = [];
    if (refSpectrum) {
      series.push({
        label: fa.spectral.referenceLabel,
        color: "#7cc4ff",
        dashed: true,
        strokeWidth: 1.9,
        points: refSpectrum.wavelength_nm.map((wl, i) => ({ x: wl, y: refSpectrum!.reflectance[i] })),
      });
    }
    if (currentSpectrum) {
      series.push({
        label: fa.spectral.currentLabel,
        color: "#39d98a",
        strokeWidth: 2.2,
        points: currentSpectrum.wavelength_nm.map((wl, i) => ({ x: wl, y: currentSpectrum!.reflectance[i] })),
      });
      if (currentSpectrum.bands && normalizedBands.length > 0) {
        const bandPts: { x: number; y: number }[] = [];
        for (const band of normalizedBands) {
          const val = lookupBandValue(currentSpectrum.bands, band.name);
          if (val !== null) bandPts.push({ x: band.centroid_nm, y: val });
        }
        if (bandPts.length > 0) {
          series.push({
            label: "باندهای SRF",
            color: "#f3c879",
            mode: "markers",
            markerRadius: 4.2,
            points: bandPts,
          });
        }
      }
    }
    spectrumChart.setSeries(series, "طیفی برای نمایش در دسترس نیست.");

    if (refSpectrum && currentSpectrum) {
      const len = Math.min(currentSpectrum.wavelength_nm.length, refSpectrum.wavelength_nm.length);
      const pts: { x: number; y: number }[] = [];
      let sumSq = 0;
      let maxAbs = 0;
      for (let i = 0; i < len; i++) {
        const d = currentSpectrum.reflectance[i] - refSpectrum.reflectance[i];
        pts.push({ x: currentSpectrum.wavelength_nm[i], y: d });
        sumSq += d * d;
        maxAbs = Math.max(maxAbs, Math.abs(d));
      }
      const rmse = len > 0 ? Math.sqrt(sumSq / len) : 0;
      deltaStats.textContent = `RMSE: ${fmt(rmse, 5)} · max|Δρ|: ${fmt(maxAbs, 5)}`;
      deltaWrap.hidden = false;
      deltaChart.setSeries(
        [{ label: "Δρ (فعلی − مرجع)", color: "#f3c879", points: pts }],
        fa.chart.noData,
      );
    } else {
      deltaWrap.hidden = true;
    }
    renderBandTable();
  }

  function renderIndices(indices: SpectralIndexResult[], warnings: string[], srfId?: string | null): void {
    indicesSrf.textContent = srfId ? `SRF: ${srfId}` : "محاسبه مستقیم طیفی";
    indicesWarn.innerHTML = warnList(warnings);
    if (!indices.length) {
      indicesGrid.innerHTML = `<div class="empty-state">${fa.chart.noData}</div>`;
      return;
    }
    indicesGrid.innerHTML = indices
      .map((item) => {
        const missing = item.value === null || !Number.isFinite(item.value);
        const bandsHtml = (item.bands_used ?? [])
          .map((b) => `<span class="tag tag-sm ltr">${escapeHtml(b)}</span>`)
          .join("");
        return `
          <article class="index-card ${missing ? "missing" : ""}">
            <div class="index-card-head">
              <span class="index-id">${escapeHtml(item.id)}</span>
              <strong class="index-value num">${missing ? "—" : fmt(item.value, 4)}</strong>
            </div>
            <div class="index-label">${escapeHtml(item.label)}</div>
            <code class="index-formula">${escapeHtml(item.formula)}</code>
            ${bandsHtml ? `<div class="index-bands">${bandsHtml}</div>` : ""}
            ${
              item.note || missing
                ? `<div class="index-note">${escapeHtml(item.note ?? "باند مورد نیاز در این SRF موجود نیست.")}</div>`
                : ""
            }
          </article>`;
      })
      .join("");
  }

  function scheduleIndices(spec: ForwardResponse): void {
    indicesSeq.schedule(
      () =>
        api.spectralIndices(
          {
            wavelengths_nm: spec.wavelength_nm,
            reflectance: spec.reflectance,
            bands: spec.bands,
            srf_id: activeSrfId || undefined,
          },
          { signal },
        ),
      (res) => {
        if (disposed) return;
        renderIndices(res.indices ?? [], res.warnings ?? [], res.srf_id);
      },
      (error) => {
        if (disposed || isAbort(error)) return;
        indicesWarn.innerHTML = `<div class="warn-note">محاسبه شاخص‌های طیفی ناموفق بود: ${escapeHtml(
          error instanceof Error ? error.message : fa.errors.generic,
        )}</div>`;
      },
    );
  }

  function scheduleForward(): void {
    if (!params.length) return;
    statusTag.textContent = "در حال شبیه‌سازی…";
    const settings = toSettings(params);
    setLabState({ settings });
    forwardSeq.schedule(
      () => api.forward(settings, activeSrfId || undefined, { signal }),
      (spec) => {
        if (disposed) return;
        currentSpectrum = spec;
        statusTag.textContent = `PROSAIL ${spec.model_version ?? ""}`.trim();
        if (spec.warnings?.length) {
          noticeEl.hidden = false;
          setBanner(noticeEl, "warning", spec.warnings.join("؛ "));
        } else {
          noticeEl.hidden = true;
        }
        renderSpectrumAndDelta();
        scheduleIndices(spec);
      },
      (error) => {
        if (disposed || isAbort(error)) return;
        statusTag.textContent = fa.common.error;
        noticeEl.hidden = false;
        setBanner(noticeEl, "error", error instanceof Error ? error.message : fa.errors.generic);
      },
    );
  }

  async function selectSrf(srfId: string): Promise<void> {
    activeSrfId = srfId;
    setLabState({ activeSrfId: srfId });
    const info = srfSets.find((item) => item.id === srfId) ?? null;
    renderSrfAuthority(info, null);
    try {
      const detail = await api.srfDetail(srfId, { signal });
      if (disposed || activeSrfId !== srfId) return;
      normalizedBands = normalizeSrfBands(detail);
      renderSrfAuthority(info, detail);
      renderSrfCurvesAndTable();
    } catch (error) {
      if (disposed || isAbort(error)) return;
      normalizedBands = [];
      srfChart.setSeries([], "دریافت جزئیات منحنی SRF ممکن نشد.");
      srfTableBox.innerHTML = `<div class="warn-note">خطا در دریافت جزئیات SRF: ${escapeHtml(
        error instanceof Error ? error.message : fa.errors.generic,
      )}</div>`;
    }
    scheduleForward();
  }

  freezeBtn.addEventListener("click", () => {
    if (!currentSpectrum) return;
    refSpectrum = {
      ...currentSpectrum,
      wavelength_nm: [...currentSpectrum.wavelength_nm],
      reflectance: [...currentSpectrum.reflectance],
      bands: currentSpectrum.bands ? { ...currentSpectrum.bands } : undefined,
    };
    refChip.hidden = false;
    clearRefBtn.hidden = false;
    renderSpectrumAndDelta();
  });

  clearRefBtn.addEventListener("click", () => {
    refSpectrum = null;
    refChip.hidden = true;
    clearRefBtn.hidden = true;
    renderSpectrumAndDelta();
  });

  resetParamsBtn.addEventListener("click", () => {
    if (!params.length) return;
    params = loadParams(params);
    renderControls(controlsBox, params, { on_change: scheduleForward });
    scheduleForward();
  });

  srfSelect.addEventListener("change", () => {
    void selectSrf(srfSelect.value);
  });

  // Initial load: parameters + SRF list
  try {
    const [registry, srfResp] = await Promise.all([
      api.parameters({ signal }),
      api.srfList({ signal }),
    ]);
    if (disposed) return () => {};

    params = loadParams(registry.parameters);
    const saved = getLabState().settings;
    if (saved) {
      for (const p of params) {
        const s = saved[p.id];
        if (s && Number.isFinite(s.value)) {
          p.value = Math.min(p.maximum, Math.max(p.minimum, s.value));
        }
      }
    }
    renderControls(controlsBox, params, { on_change: scheduleForward });

    srfSets = srfResp.sets ?? [];
    if (srfSets.length > 0) {
      srfSelect.innerHTML = srfSets
        .map(
          (s) =>
            `<option value="${escapeHtml(s.id)}">${escapeHtml(s.id)} [${s.authority}] (${s.n_bands} bands)</option>`,
        )
        .join("");
      const savedSrf = getLabState().activeSrfId;
      const preferred =
        srfSets.find((s) => s.authority === "authoritative" && s.id !== "") ?? srfSets[0];
      const initial =
        savedSrf && srfSets.some((s) => s.id === savedSrf) ? savedSrf : preferred.id;
      srfSelect.value = initial;
      await selectSrf(initial);
    } else {
      srfSelect.innerHTML = `<option value="">بدون SRF</option>`;
      renderSrfAuthority(null, null);
      srfChart.setSeries([], "مجموعه SRF در سرور یافت نشد.");
      srfTableBox.innerHTML = `<div class="empty-state">هیچ SRF ثبت نشده است.</div>`;
      scheduleForward();
    }
  } catch (error) {
    if (!disposed && !isAbort(error)) {
      noticeEl.hidden = false;
      setBanner(noticeEl, "error", error instanceof Error ? error.message : fa.errors.generic);
    }
  }

  return () => {
    disposed = true;
    forwardSeq.invalidate();
    indicesSeq.invalidate();
    spectrumChart.destroy();
    deltaChart.destroy();
    srfChart.destroy();
    controller.abort();
  };
}
