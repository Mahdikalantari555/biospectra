/** Temporal analysis view stub — replaced by Builder A. */

import { fa } from "../i18n/fa";

export async function renderTemporal(container: HTMLElement): Promise<void> {
  container.innerHTML = `
    <div class="view-header">
      <div>
        <p class="eyebrow">TEMPORAL EKF-RTS DEMO</p>
        <h1>${fa.temporal.heading}</h1>
        <p class="subhead">${fa.temporal.subtitle}</p>
      </div>
    </div>
    <section class="panel">
      <div class="chart-placeholder">${fa.common.loading}</div>
    </section>`;
}
