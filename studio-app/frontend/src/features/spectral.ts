/** Spectral analysis view stub — replaced by Builder A. */

import { fa } from "../i18n/fa";

export async function renderSpectral(container: HTMLElement): Promise<void> {
  container.innerHTML = `
    <div class="view-header">
      <div>
        <p class="eyebrow">SPECTRAL &amp; SRF</p>
        <h1>${fa.spectral.heading}</h1>
        <p class="subhead">${fa.spectral.subtitle}</p>
      </div>
    </div>
    <section class="panel">
      <div class="chart-placeholder">${fa.common.loading}</div>
    </section>`;
}
