/** Satellite lab: raster upload/inspect, band mapping, tiled processing. */

import { api, waitForJob } from "../api/client";
import type { RasterMetadata, RasterProcessOutcome, SrfSetInfo } from "../api/types";
import { errorMessage, escapeHtml, setBanner, stateBadge, table } from "../components/ui";
import { fa } from "../i18n/fa";

interface SelectedRaster {
  path: string;
  metadata: RasterMetadata;
}

export async function renderSatellite(container: HTMLElement): Promise<void> {
  container.innerHTML = `
    <div class="view-header">
      <div>
        <p class="eyebrow">SENTINEL / GEOTIFF PIPELINE</p>
        <h1>${fa.satellite.heading}</h1>
        <p class="subhead">${fa.satellite.description}</p>
      </div>
      <div class="view-actions">
        <label class="file-button">${fa.satellite.upload}
          <input id="file" type="file" accept=".tif,.tiff,.jp2,image/tiff" hidden>
        </label>
        <button id="inspect" class="secondary-button">${fa.satellite.inspect}</button>
        <button id="process" class="primary-button">${fa.satellite.run}</button>
      </div>
    </div>
    <div id="banner" class="notice info"></div>
    <div class="lab-grid">
      <aside class="panel">
        <div class="panel-heading"><h2>${fa.satellite.bands}</h2></div>
        <label class="block-label">${fa.satellite.rasterPath}
          <input id="path" type="text" dir="ltr" placeholder="…/uploads/scene.tif">
        </label>
        <div id="srf-note" class="muted"></div>
        <div id="band-map" class="form-grid"></div>
        <div class="form-grid">
          <label>${fa.satellite.tile}
            <input id="tile" type="number" value="256" min="16" max="2048" step="16">
          </label>
          <label>${fa.satellite.previewMax}
            <input id="preview" type="number" min="0" step="1000" placeholder="—">
          </label>
          <label>${fa.common.seed}
            <input id="seed" type="number" value="1" min="0" step="1">
          </label>
        </div>
        <div id="job-progress" class="job-progress" hidden>
          <div class="progress-track"><div id="progress-bar" class="progress-bar"></div></div>
          <div class="progress-meta"><span id="progress-text">—</span><span id="job-state"></span></div>
        </div>
      </aside>
      <div class="stack">
        <section class="panel">
          <div class="panel-heading"><h2>متادیتای تصویر</h2></div>
          <div id="metadata"><div class="chart-placeholder">${fa.satellite.noObservation}</div></div>
        </section>
        <section class="panel">
          <div class="panel-heading"><h2>${fa.satellite.counts}</h2>
            <span id="export-links" class="export-links"></span>
          </div>
          <div id="counts">—</div>
        </section>
      </div>
    </div>`;

  const banner = container.querySelector<HTMLElement>("#banner")!;
  const bandMapBox = container.querySelector<HTMLElement>("#band-map")!;
  const metadataBox = container.querySelector<HTMLElement>("#metadata")!;
  const countsBox = container.querySelector<HTMLElement>("#counts")!;
  const progressBox = container.querySelector<HTMLElement>("#job-progress")!;
  const bar = container.querySelector<HTMLElement>("#progress-bar")!;
  const progressText = container.querySelector<HTMLElement>("#progress-text")!;
  const jobState = container.querySelector<HTMLElement>("#job-state")!;

  let selected: SelectedRaster | null = null;
  let srf: SrfSetInfo | null = null;
  const bandMapping: Record<string, number> = {};

  const renderBandMap = (): void => {
    if (!srf) return;
    const bandCount = selected?.metadata.count ?? 0;
    bandMapBox.innerHTML = srf.bands
      .map((band) => {
        const options = Array.from({ length: bandCount }, (_, index) => {
          const value = index + 1;
          const selectedAttr = bandMapping[band] === value ? "selected" : "";
          return `<option value="${value}" ${selectedAttr}>باند ${value}</option>`;
        }).join("");
        return `<label>${escapeHtml(band)}
          <select data-srf-band="${escapeHtml(band)}">
            <option value="">—</option>${options}
          </select></label>`;
      })
      .join("");
    bandMapBox.querySelectorAll<HTMLSelectElement>("select[data-srf-band]").forEach((select) => {
      select.addEventListener("change", () => {
        const band = select.dataset.srfBand!;
        if (select.value) bandMapping[band] = Number(select.value);
        else delete bandMapping[band];
      });
    });
  };

  const renderMetadata = (metadata: RasterMetadata): void => {
    metadataBox.innerHTML = `
      <div class="metrics-row">
        <span class="metric"><b>${fa.satellite.crs}</b>${escapeHtml(metadata.crs ?? "—")}</span>
        <span class="metric"><b>${fa.satellite.size}</b>${metadata.width} × ${metadata.height}</span>
        <span class="metric"><b>${fa.satellite.bandCount}</b>${metadata.count}</span>
        <span class="metric"><b>${fa.satellite.nodata}</b>${metadata.nodata ?? "—"}</span>
        <span class="metric"><b>مقیاس</b>${metadata.scales.map((s) => String(s)).join(", ")}</span>
      </div>
      ${table(
        ["باند", "نوع", "مقیاس", "جابه‌جایی", "توضیح"],
        metadata.dtypes.map((dtype, index) => [
          index + 1,
          dtype,
          metadata.scales[index] ?? 1,
          metadata.offsets[index] ?? 0,
          metadata.band_descriptions[index] ?? "—",
        ]),
      )}
      ${metadata.warnings.length ? `<p class="warn-note">⚠ ${escapeHtml(metadata.warnings[0])}</p>` : ""}`;
  };

  const inspect = async (path: string): Promise<void> => {
    try {
      const response = await api.rasterInspect(path);
      selected = { path, metadata: response.metadata };
      renderMetadata(response.metadata);
      renderBandMap();
      setBanner(banner, "success", `تصویر بازبینی شد: ${path}`);
    } catch (error) {
      setBanner(banner, "error", errorMessage(error));
    }
  };

  const onFile = async (file: File): Promise<void> => {
    setBanner(banner, "info", "در حال بارگذاری…");
    try {
      const upload = await api.rasterUpload(file);
      const input = container.querySelector<HTMLInputElement>("#path");
      if (input) input.value = upload.path;
      selected = { path: upload.path, metadata: upload.metadata };
      renderMetadata(upload.metadata);
      renderBandMap();
      setBanner(banner, "success", `بارگذاری انجام شد: ${upload.path}`);
    } catch (error) {
      setBanner(banner, "error", errorMessage(error));
    }
  };

  const process = async (): Promise<void> => {
    const button = container.querySelector<HTMLButtonElement>("#process");
    const path = selected?.path ?? container.querySelector<HTMLInputElement>("#path")?.value ?? "";
    if (!path) {
      setBanner(banner, "warning", fa.satellite.noObservation);
      return;
    }
    if (!srf) {
      setBanner(banner, "error", "SRF بارگذاری نشده است.");
      return;
    }
    const mapping = Object.keys(bandMapping).length ? bandMapping : autoMap(srf, selected?.metadata);
    if (!mapping) {
      setBanner(banner, "warning", fa.satellite.needsMapping);
      return;
    }
    if (button) button.disabled = true;
    progressBox.hidden = false;
    bar.style.width = "0%";
    try {
      const previewRaw = container.querySelector<HTMLInputElement>("#preview")?.value ?? "";
      const previewMax = previewRaw ? Number(previewRaw) : null;
      const record = await api.rasterProcess({
        raster_path: path,
        srf_id: srf.id,
        allow_exploratory: srf.authority === "exploratory",
        bands: mapping,
        settings: defaultSettings(),
        optimizer: { algorithm: "lut", lut_samples: 25, max_nfev: 40, seed: Number(
          container.querySelector<HTMLInputElement>("#seed")?.value ?? 1,
        ) },
        tile_size: Number(container.querySelector<HTMLInputElement>("#tile")?.value ?? 256),
        preview: previewMax ? { max_pixels: previewMax } : {},
        outputs: ["cab", "lai"],
        wait: false,
        title: `پردازش ${path.split("/").pop() ?? ""}`,
      });
      const done = await waitForJob(record.run_id, (update) => {
        bar.style.width = `${Math.round(update.progress * 100)}%`;
        progressText.textContent = update.message || "…";
        jobState.innerHTML = stateBadge(update.state);
      });
      jobState.innerHTML = stateBadge(done.state);
      if (done.state !== "succeeded" || !done.result) {
        throw new Error(done.error?.message ?? `کار ${done.state}`);
      }
      const outcome = done.result as unknown as RasterProcessOutcome;
      countsBox.innerHTML = `
        <div class="metrics-row">
          <span class="metric"><b>${fa.satellite.processed}</b>${outcome.counts.processed}</span>
          <span class="metric"><b>${fa.satellite.masked}</b>${outcome.counts.masked}</span>
          <span class="metric"><b>${fa.satellite.failed}</b>${outcome.counts.failed}</span>
          <span class="metric"><b>${fa.satellite.skipped}</b>${outcome.counts.skipped}</span>
        </div>
        ${table(
          ["خروجی", "پرونده"],
          [
            ...Object.entries(outcome.outputs.params).map(([param, file]) => [param, file]),
            ...(outcome.outputs.rmse ? [["rmse", outcome.outputs.rmse]] : []),
            ["status", outcome.outputs.status],
            ["manifest", outcome.outputs.manifest],
          ],
        )}`;
      container.querySelector<HTMLElement>("#export-links")!.innerHTML = done.artifacts
        .map(
          (name) =>
            `<a class="export-link" href="${api.exportUrl(done.run_id, name)}" download>${escapeHtml(
              name.split("/").pop() ?? name,
            )}</a>`,
        )
        .join("");
      setBanner(
        banner,
        outcome.counts.failed ? "warning" : "success",
        outcome.counts.failed
          ? `پردازش با ${outcome.counts.failed} پیکسل ناموفق تمام شد؛ خطاها در لایه status ثبت شد.`
          : "پردازش با موفقیت تمام شد.",
      );
    } catch (error) {
      setBanner(banner, "error", errorMessage(error));
    } finally {
      if (button) button.disabled = false;
    }
  };

  container.querySelector("#file")?.addEventListener("change", (event) => {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    if (file) void onFile(file);
  });
  container.querySelector("#inspect")?.addEventListener("click", () => {
    const path = container.querySelector<HTMLInputElement>("#path")?.value ?? "";
    if (path) void inspect(path);
    else setBanner(banner, "warning", fa.satellite.noObservation);
  });
  container.querySelector("#process")?.addEventListener("click", () => void process());

  try {
    const catalog = await api.srfList();
    srf =
      catalog.sets.find((item) => item.authority === "authoritative" && item.id !== "") ??
      catalog.sets[0] ??
      null;
    if (srf) {
      document.querySelector<HTMLElement>("#srf-note")!.innerHTML = `SRF: <b>${escapeHtml(
        srf.id,
      )}</b> · ${escapeHtml(srf.version)} · ${
        srf.authority === "authoritative" ? "رسمی" : "اکتشافی (فقط آزمایش)"
      }`;
    }
    setBanner(banner, "info", fa.satellite.description);
  } catch (error) {
    setBanner(banner, "error", errorMessage(error));
  }
}

function autoMap(srf: SrfSetInfo, metadata?: RasterMetadata): Record<string, number> | null {
  if (!metadata) return null;
  // Map by band order when the raster count matches the SRF subset request.
  const mapping: Record<string, number> = {};
  const wanted = ["B02", "B04", "B08", "B11"].filter((band) => srf.bands.includes(band));
  if (metadata.count >= wanted.length) {
    wanted.forEach((band, index) => {
      mapping[band] = index + 1;
    });
    return mapping;
  }
  if (metadata.count >= srf.bands.length) {
    srf.bands.forEach((band, index) => {
      mapping[band] = index + 1;
    });
    return mapping;
  }
  return null;
}

function defaultSettings(): Record<string, { value: number; mode: "free" | "fixed" }> {
  return {
    n: { value: 1.5, mode: "fixed" },
    cab: { value: 40, mode: "free" },
    car: { value: 8, mode: "fixed" },
    cbrown: { value: 0, mode: "fixed" },
    cw: { value: 0.015, mode: "fixed" },
    cm: { value: 0.009, mode: "fixed" },
    ant: { value: 0, mode: "fixed" },
    lai: { value: 3, mode: "free" },
    lidfa: { value: 50, mode: "fixed" },
    hspot: { value: 0.1, mode: "fixed" },
    tts: { value: 30, mode: "fixed" },
    tto: { value: 0, mode: "fixed" },
    psi: { value: 0, mode: "fixed" },
    rsoil: { value: 1, mode: "fixed" },
    psoil: { value: 1, mode: "fixed" },
  };
}
