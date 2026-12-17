import "./style.css";

type Param = { id: string; symbol: string; label_fa: string; unit: string; minimum: number; maximum: number; default: number; model_group: string };
type State = Param & { value: number };
type Health = { model_available: boolean };
type Spectrum = { wavelength_nm: number[]; reflectance: number[] };

const API = (import.meta.env.VITE_API_BASE ?? "http://127.0.0.1:8765").replace(/\/$/, "");
const groupLabels: Record<string, string> = {
  leaf: "\u0648\u06cc\u0698\u06af\u06cc\u200c\u0647\u0627\u06cc \u0628\u0631\u06af",
  canopy: "\u0633\u0627\u062e\u062a\u0627\u0631 \u062a\u0627\u062c\u200c\u067e\u0648\u0634\u0634",
  geometry: "\u0647\u0646\u062f\u0633\u0647 \u062a\u0635\u0648\u06cc\u0631\u0628\u0631\u062f\u0627\u0631\u06cc",
  soil: "\u067e\u0633\u200c\u0632\u0645\u06cc\u0646\u0647 \u062e\u0627\u06a9",
};
const root = document.querySelector<HTMLDivElement>("#app");
if (!root) throw new Error("Missing app root");
root.innerHTML = `<div class="shell"><header class="topbar"><a class="brand" href="#"><span class="brand-mark">B</span><strong>BioSpectra Studio</strong></a><span id="connection" class="connection pending">Connecting...</span></header><main><section class="intro"><div><p class="eyebrow">PHYSICS-BASED REMOTE SENSING</p><h1>\u0622\u0632\u0645\u0627\u06cc\u0634\u06af\u0627\u0647 \u0637\u06cc\u0641\u06cc \u06af\u06cc\u0627\u0647</h1><p class="subhead">PROSPECT-D + 4SAIL</p></div></section><div id="notice" class="notice info">Loading parameter registry...</div><section class="workspace"><aside class="panel parameter-panel"><div class="panel-heading"><h2>\u067e\u0627\u0631\u0627\u0645\u062a\u0631\u0647\u0627\u06cc \u0641\u06cc\u0632\u06cc\u06a9\u06cc</h2><button id="reset" class="text-button">\u0628\u0627\u0632\u0646\u0634\u0627\u0646\u06cc</button></div><div id="controls"></div></aside><section class="panel spectrum-panel"><div class="panel-heading"><h2>\u0637\u06cc\u0641 \u0628\u0627\u0632\u062a\u0627\u0628\u0646\u062f\u06af\u06cc</h2><span class="unit-tag">Reflectance</span></div><div id="chart" class="chart-wrap"><div class="chart-placeholder">Waiting for PROSAIL engine...</div></div></section></section></main></div>`;
const $ = <T extends HTMLElement>(selector: string) => document.querySelector<T>(selector)!;
let params: State[] = [];
let timer: number | undefined;
let seq = 0;
let controller: AbortController | undefined;

function notice(message: string, type: string): void { $("#notice").className = `notice ${type}`; $("#notice").textContent = message; }
function step(p: Param): number { const span = p.maximum - p.minimum; return span <= 0.1 ? 0.0001 : span <= 1 ? 0.001 : span <= 20 ? 0.01 : 0.1; }
function render(): void {
  const groups = new Map<string, State[]>();
  params.forEach(p => groups.set(p.model_group, [...(groups.get(p.model_group) ?? []), p]));
  $("#controls").innerHTML = [...groups].map(([group, items]) => `<section class="parameter-group"><h3>${groupLabels[group] ?? group}</h3>${items.map(p => `<div class="parameter"><div class="parameter-label"><label for="r-${p.id}"><strong>${p.symbol}</strong><span>${p.label_fa}</span></label><input class="number-input" id="n-${p.id}" type="number" min="${p.minimum}" max="${p.maximum}" step="${step(p)}" value="${p.value}"></div><input id="r-${p.id}" type="range" min="${p.minimum}" max="${p.maximum}" step="${step(p)}" value="${p.value}"><div class="parameter-meta"><span>${p.minimum} – ${p.maximum}</span><span>${p.unit}</span></div></div>`).join("")}</section>`).join("");
  params.forEach(p => {
    $<HTMLInputElement>(`#r-${p.id}`).addEventListener("input", e => setValue(p.id, Number((e.target as HTMLInputElement).value)));
    $<HTMLInputElement>(`#n-${p.id}`).addEventListener("change", e => { const v = Number((e.target as HTMLInputElement).value); setValue(p.id, Number.isFinite(v) ? Math.min(p.maximum, Math.max(p.minimum, v)) : p.value); });
  });
}
function setValue(id: string, value: number): void {
  const p = params.find(item => item.id === id); if (!p) return; p.value = value;
  $<HTMLInputElement>(`#r-${id}`).value = String(value); $<HTMLInputElement>(`#n-${id}`).value = String(value);
  if (timer !== undefined) clearTimeout(timer); controller?.abort(); seq++;
  timer = window.setTimeout(() => { void forward(); }, 220);
}
async function forward(): Promise<void> {
  const current = ++seq; controller?.abort(); controller = new AbortController(); notice("Running PROSAIL forward model...", "info");
  try {
    const response = await fetch(`${API}/api/v1/forward`, { method: "POST", headers: { "Content-Type": "application/json" }, signal: controller.signal, body: JSON.stringify({ parameters: Object.fromEntries(params.map(p => [p.id, { value: p.value, mode: "fixed" }])) }) });
    const data = await response.json() as Spectrum | { detail?: string }; if (current !== seq) return;
    if (!response.ok) throw new Error("detail" in data ? data.detail ?? `HTTP ${response.status}` : `HTTP ${response.status}`);
    draw(data as Spectrum); notice("\u0634\u0628\u06cc\u0647\u200c\u0633\u0627\u0632\u06cc \u0628\u0627 \u0645\u0648\u0641\u0642\u06cc\u062a \u0627\u0646\u062c\u0627\u0645 \u0634\u062f.", "success");
  } catch (error) { if (error instanceof DOMException && error.name === "AbortError") return; notice(error instanceof Error ? error.message : "Unknown error", "warning"); }
}
function draw(data: Spectrum): void {
  if (data.wavelength_nm.length !== data.reflectance.length || data.wavelength_nm.length < 2) throw new Error("Invalid spectrum arrays");
  const points = data.wavelength_nm.map((w, i) => `${40 + (w - 400) / 2100 * 840},${20 + (1 - data.reflectance[i]!) * 280}`).join(" ");
  $("#chart").innerHTML = `<svg class="spectrum-chart" viewBox="0 0 900 340" role="img" aria-label="Reflectance spectrum"><polyline points="${points}" class="spectrum-line" fill="none"/></svg>`;
}
async function boot(): Promise<void> {
  try {
    const [h, r] = await Promise.all([fetch(`${API}/api/v1/health`), fetch(`${API}/api/v1/parameters`)]);
    if (!h.ok || !r.ok) throw new Error("Backend unavailable");
    const health = await h.json() as Health; const registry = await r.json() as { parameters: Param[] };
    params = registry.parameters.map(p => ({ ...p, value: p.default })); render();
    $("#connection").textContent = health.model_available ? "Engine ready" : "PROSAIL not installed";
    if (health.model_available) { notice("Backend connected.", "success"); void forward(); }
    else notice("Backend is ready, but optional prosail==2.0.5 is not installed. Check GPLv3 compatibility before installing it.", "warning");
  } catch (error) { notice(error instanceof Error ? error.message : "Start the Python API first.", "error"); }
}
$("#reset").addEventListener("click", () => { params = params.map(p => ({ ...p, value: p.default })); render(); if (timer !== undefined) clearTimeout(timer); void forward(); });
void boot();
