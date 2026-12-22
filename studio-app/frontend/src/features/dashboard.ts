/** Dashboard view stub — replaced by Builder A. */

import { fa } from "../i18n/fa";

export async function renderDashboard(container: HTMLElement): Promise<void> {
  container.innerHTML = `
    <div class="view-header">
      <div>
        <p class="eyebrow">OVERVIEW</p>
        <h1>${fa.dashboard.heading}</h1>
        <p class="subhead">${fa.dashboard.subtitle}</p>
      </div>
    </div>
    <section class="panel">
      <div class="chart-placeholder">${fa.common.loading}</div>
    </section>`;
}
