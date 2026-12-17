import "./style.css";

type Parameter = {
  id: string; symbol: string; label_fa: string; unit: string;
  minimum: number; maximum: number; default: number; model_group: string;
};
type Health = { model_available: boolean };
type Spectrum = { wavelength_nm: number[]; reflectance: number[] };
type ParameterState = Parameter & { value: number };

const API = (import.meta.env.VITE_API_BASE ?? "http://127.0.0.1:8765").replace(/\/$/, "");
const labels: Record<string, string> = {
  leaf: "ویژگی‌های برگ", canopy: "ساختار تاج‌پوشش",
  geometry: "هندسه تصویربرداری", soil: "پس‌زمینه خاک",
};
const app = document.querySelector<HTMLDivElement>("#app");
if (!app) throw new Error("Missing #app root");

app.innerHTML = `
<div class="shell">
  <header class="topbar">
    <a class="brand" href="#"><span class="brand-mark">B</span><span><strong>BioSpectra</strong><small>STUDIO · RESEARCH WORKSPACE</small></span></a>
    <div class="topbar-meta"><span class="model-tag">PROSPECT-D <i>+</i> 4SAIL</span><span id="connection" class="connection pending">در حال اتصال...</span></div>
  </header>
  <main>
    <section class="intro"><div><p class="eyebrow">PHYSICS-BASED REMOTE SENSING</p><h1>آزمایشگاه طیفی گیاه</h1><p class="subhead">شبیه‌سازی فیزیکی و بررسی پاسخ طیفی پوشش گیاهی</p></div><div class="version-card"><span>مدل فعال</span><strong>PROSPECT-D + 4SAIL</strong><small>400–2500 nm · Reflectance</small></div></section>
    <div id="notice" class="notice info" role="status">در حال دریافت تنظیمات مدل...</div>
    <section class="workspace">
      <aside class="panel parameter-panel"><div class="panel-heading"><div><p class="eyebrow">MODEL INPUTS</p><h2>پارامترهای فیزیکی</h2></div><span id="count" class="count">15</span></div><div class="panel-tools"><span>به‌روزرسانی خودکار با تأخیر کوتاه</span><button id="reset" class="text-button" type="button">بازنشانی</button></div><div id="controls" class="parameter-groups"><div class="skeleton"></div></div></aside>
      <section class="panel spectrum-panel"><div class="panel-heading"><div><p class="eyebrow">FORWARD SIMULATION</p><h2>طیف بازتابندگی</h2></div><span class="unit-tag">Reflectance · 0–1</span></div><div id="chart" class="chart-wrap"><div class="chart-placeholder"><span class="chart-icon">⌁</span><strong>منتظر اجرای مدل</strong><small>پس از فعال‌سازی موتور PROSAIL، طیف اینجا نمایش داده می‌شود.</small></div></div><div class="chart-footer"><span>400 nm</span><span>طول موج (nm)</span><span>2500 nm</span></div><div class="result-strip"><div><span>پارامترهای تغییرکرده</span><strong id="changed">0 / 15</strong></div><div><span>آخرین محاسبه</span><strong id="last-run">—</strong></div><div><span>وضعیت مدل</span><strong id="model-state">آماده‌سازی</strong></div></div></section>
    </section>
    <footer><span>BioSpectra Studio</span><span>اجرای محلی · بدون ارسال داده به فضای ابری</span></footer>
  </main>
</div>`;

const $ = <T extends HTMLElement>(selector: string) => document.querySelector<T>(selector)!;
const notice = $("#notice");
const controls = $("#controls");
let parameters: ParameterState[] = [];
let debounce: number | undefined;
let sequence = 0;
let controller: AbortController | undefined;

function notify(message: string, kind: string): void {
  notice.className = `notice ${kind}`;
  notice.textContent = message;
}
function escapeHtml(value: string): string {
  return value.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);
}
function step(p: Parameter): number {
  const span = p.maximum - p.minimum;
  return span <= 0.1 ? 0.0001 : span <= 1 ? 0.001 : span <= 20 ? 0.01 : 0.1;
}
function updateChanged(): void {
  const count = parameters.filter((p) => p.value !== p.default).length;
  $("#changed").textContent = `${count} / ${parameters.length}`;
}
function renderControls(): void {
  const groups = new Map<string, ParameterState[]>();
  parameters.forEach((p) => groups.set(p.model_group, [...(groups.get(p.model_group) ?? []), p]));
  controls.innerHTML = [...groups].map(([key, items]) => `
    <section class="parameter-group"><h3>${escapeHtml(labels[key] ?? key)}</h3>
    ${items.map((p) => `<div class="parameter">
      <div class="parameter-label"><label for="range-${p.id}"><strong>${escapeHtml(p.symbol)}</strong><span>${escapeHtml(p.label_fa)}</span></label>
      <input class="number-input" id="number-${p.id}" type="number" min="${p.minimum}" max="${p.maximum}" step="${step(p)}" value="${p.value}" aria-label="مقدار ${escapeHtml(p.symbol)}"></div>
      <input id="range-${p.id}" type="range" min="${p.minimum}" max="${p.maximum}" step="${step(p)}" value="${p.value}" aria-label="${escapeHtml(p.label_fa)}">
      <div class="parameter-meta"><span>${p.minimum} – ${p.maximum}</span><span>${escapeHtml(p.unit)}</span></div>
    </div>`).join("")}</section>`).join("");

  parameters.forEach((p) => {
    const slider = $<HTMLInputElement>(`#range-${p.id}`);
    const number = $<HTMLInputElement>(`#number-${p.id}`);
    slider.addEventListener("input", () => setValue(p.id, Number(slider.value)));
    number.addEventListener("change", () => {
      const value = Number(number.value);
      setValue(p.id, Number.isFinite(value) ? Math.min(p.maximum, Math.max(p.minimum, value)) : p.value);
    });
  });
  updateChanged();
}
function setValue(id: string, value: number): void {
  const p = parameters.find((item) => item.id === id);
  if (!p) return;
  p.value = value;
  $<HTMLInputElement>(`#range-${id}`).value = String(value);
  $<HTMLInputElement>(`#number-${id}`).value = String(value);
  updateChanged();
  if (debounce !== undefined) window.clearTimeout(debounce);
  controller?.abort();
  sequence += 1;
  debounce = window.setTimeout(() => { void runForward(); }, 220);
}
async function runForward(): Promise<void> {
  const current = ++sequence;
  controller?.abort();
  controller = new AbortController();
  notify("در حال اجرای مدل پیشرو در Python...", "info");
  try {
    const response = await fetch(`${API}/api/v1/forward`, {
      method: "POST", headers: { "Content-Type": "application/json" }, signal: controller.signal,
      body: JSON.stringify({ parameters: Object.fromEntries(parameters.map((p) => [p.id, { value: p.value, mode: "fixed" }])) }),
    });
    const data = await response.json() as Spectrum | { detail?: string };
    if (current !== sequence) return;
    if (!response.ok) throw new Error("detail" in data ? data.detail ?? `HTTP ${response.status}` : `HTTP ${response.status}`);
    drawSpectrum(data as Spectrum);
    notify("شبیه‌سازی با موفقیت انجام شد.", "success");
    $("#last-run").textContent = new Date().toLocaleTimeString("fa-IR");
    $("#model-state").textContent = "موفق";
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") return;
    notify(error instanceof Error ? error.message : "خطای ناشناخته", "warning");
    $("#model-state").textContent = "نیازمند بررسی";
  }
}
function drawSpectrum(data: Spectrum): void {
  if (data.wavelength_nm.length !== data.reflectance.length || data.wavelength_nm.length < 2) throw new Error("طول داده طیفی نامعتبر است.");
  const points = data.wavelength_nm.map((w, i) => `${44 + (w - 400) / 2100 * 832},${20 + (1 - data.reflectance[i]!) * 286}`).join(" ");
  const grid = [0, .25, .5, .75, 1].map((v) => `<g><line x1="44" y1="${20 + (1-v)*286}" x2="876" y2="${20 + (1-v)*286}" class="grid-line"/><text x="34" y="${24 + (1-v)*286}" text-anchor="end" class="axis-label">${v.toFixed(2)}</text></g>`).join("");
  $("#chart").innerHTML = `<svg class="spectrum-chart" viewBox="0 0 900 340" role="img" aria-label="طیف بازتابندگی شبیه‌سازی‌شده">${grid}<polyline points="${points}" class="spectrum-line" fill="none"/></svg>`;
}
async function initialize(): Promise<void> {
  try {
    const [healthResponse, registryResponse] = await Promise.all([fetch(`${API}/api/v1/health`), fetch(`${API}/api/v1/parameters`)]);
    if (!healthResponse.ok || !registryResponse.ok) throw new Error("اتصال به Backend برقرار نشد.");
    const health = await healthResponse.json() as Health;
    const registry = await registryResponse.json() as { parameters: Parameter[] };
    parameters = registry.parameters.map((p) => ({ ...p, value: p.default }));
    renderControls();
    $("#connection").textContent = health.model_available ? "موتور متصل" : "موتور PROSAIL نصب نیست";
    $("#connection").className = `connection ${health.model_available ? "online" : "offline"}`;
    if (health.model_available) { notify("Backend ن��صل است. پارامترها را تغییر دهید.", "success"); void runForward(); }
    else { notify("Backend فعال است، اما موتور PROSAIL نصب نیست؛ اجرای علمی پس از تعیین تکلیف مجوز و نصب نسخه 2.0.5 فعال می‌شود.", "warning"); $("#model-state").textContent = "نصب نشده"; }
  } catch (error) {
    $("#connection").textContent = "Backend در دسترس نیست";
    $("#connection").className = "connection offline";
    notify(error instanceof Error ? error.message : "ابتدا API پایتون را اجرا کنید.", "error");
    controls.innerHTML = "<p class='empty-state'>برای بارگذاری پارامترها، ابتدا Backend را اجرا کنید.</p>";
  }
}

$("#reset").addEventListener("click", () => {
  parameters = parameters.map((p) => ({ ...p, value: p.default }));
  renderControls();
  if (debounce !== undefined) window.clearTimeout(debounce);
  void runForward();
});
void initialize();
