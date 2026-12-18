/** Application shell: RTL sidebar navigation, topbar and connection state. */

import { api } from "../api/client";
import { fa } from "../i18n/fa";

export interface ViewDefinition {
  path: string;
  title: string;
  render: (container: HTMLElement) => void | Promise<void>;
}

const views: ViewDefinition[] = [];
export function registerView(view: ViewDefinition): void {
  views.push(view);
}

export function currentPath(): string {
  const raw = window.location.hash.replace(/^#/, "");
  return raw && views.some((view) => view.path === raw) ? raw : views[0]?.path ?? "/";
}

export function navigate(path: string): void {
  window.location.hash = path;
}

function renderShell(): HTMLElement {
  const root = document.querySelector<HTMLDivElement>("#app");
  if (!root) throw new Error("Missing #app root");
  root.innerHTML = `
    <div class="shell">
      <header class="topbar">
        <a class="brand" href="#/workbench">
          <span class="brand-mark">B</span>
          <span>
            <strong>${fa.app.brand}</strong>
            <small>PROSPECT-D + 4SAIL</small>
          </span>
        </a>
        <div class="topbar-meta">
          <span class="model-tag" id="engine-tag">…</span>
          <span class="connection pending" id="connection">${fa.app.connecting}</span>
        </div>
      </header>
      <div class="layout">
        <nav class="sidebar" aria-label="ناوبری اصلی">
          ${views
            .map(
              (view) =>
                `<a class="nav-item" href="#${view.path}" data-path="${view.path}">${view.title}</a>`,
            )
            .join("")}
        </nav>
        <main id="view" class="view" tabindex="-1"></main>
      </div>
    </div>`;
  return root;
}

function highlightNav(path: string): void {
  document.querySelectorAll<HTMLAnchorElement>(".nav-item").forEach((item) => {
    item.classList.toggle("active", item.dataset.path === path);
  });
}

async function renderCurrent(): Promise<void> {
  const path = currentPath();
  const view = views.find((item) => item.path === path) ?? views[0];
  if (!view) return;
  highlightNav(path);
  const container = document.querySelector<HTMLElement>("#view");
  if (!container) return;
  container.innerHTML = "";
  await view.render(container);
}

export async function mountShell(): Promise<void> {
  if (views.length === 0) throw new Error("No views registered");
  renderShell();
  window.addEventListener("hashchange", () => void renderCurrent());
  await renderCurrent();
  void updateConnection();
}

export async function updateConnection(): Promise<void> {
  const connection = document.querySelector<HTMLElement>("#connection");
  const engineTag = document.querySelector<HTMLElement>("#engine-tag");
  if (!connection || !engineTag) return;
  try {
    const health = await api.health();
    engineTag.innerHTML = health.model_available
      ? `<i>●</i> ${health.model_version}`
      : `<i>○</i> ${fa.app.engineMissing}`;
    connection.className = health.model_available ? "connection online" : "connection offline";
    connection.textContent = health.model_available ? fa.app.engineReady : fa.errors.engine;
  } catch {
    engineTag.innerHTML = "—";
    connection.className = "connection offline";
    connection.textContent = fa.app.offline;
  }
}
