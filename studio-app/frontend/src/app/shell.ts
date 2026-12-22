/** Application shell: RTL sidebar navigation, view lifecycle cleanup, active-jobs badge, toasts, and mobile drawer. */

import { api } from "../api/client";
import { fa } from "../i18n/fa";
import { getLabState, subscribeLab } from "./state";

export type ViewDispose = () => void;
export type ToastTone = "info" | "success" | "warning" | "error";

export interface ViewDefinition {
  path: string;
  title: string;
  icon?: string;
  render: (container: HTMLElement) => void | ViewDispose | Promise<void | ViewDispose>;
}

const NAV_ICONS: Record<string, string> = {
  "/dashboard":
    '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  "/workbench":
    '<path d="M4 17l4-4 3 3 5-7 4 5"/><path d="M3 20h18"/>',
  "/spectral":
    '<path d="M3 16c2-8 4-8 6 0s4 8 6-6 4-4 6 4"/>',
  "/synthetic":
    '<path d="M9 3h6v4l4 10a2 2 0 0 1-1.9 2.7H6.9A2 2 0 0 1 5 17L9 7V3z"/><path d="M8 14h8"/>',
  "/uncertainty":
    '<path d="M4 12h4m8 0h4"/><circle cx="12" cy="12" r="4"/><path d="M12 4v4m0 8v4"/>',
  "/experiments":
    '<path d="M5 4h14v4H5z"/><path d="M7 8v12m5-12v12m5-12v12"/><path d="M5 14h14"/>',
  "/satellite":
    '<circle cx="12" cy="12" r="3"/><path d="M3 12h3m12 0h3M12 3v3m0 12v3"/><path d="M6.3 6.3l2.1 2.1m7.2 7.2l2.1 2.1m0-11.4l-2.1 2.1m-7.2 7.2l-2.1 2.1"/>',
  "/temporal":
    '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 10h18"/><path d="M7 16l3-3 3 2 4-3"/>',
  "/results":
    '<path d="M6 3h9l4 4v14H6z"/><path d="M14 3v5h5"/><path d="M9 13h6m-6 4h4"/>',
};

function iconSvg(path: string, custom?: string): string {
  const inner = custom ?? NAV_ICONS[path] ?? '<circle cx="12" cy="12" r="4"/>';
  return `<svg class="nav-icon" viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${inner}</svg>`;
}

const views: ViewDefinition[] = [];
let currentDispose: ViewDispose | null = null;
let renderToken = 0;

export function registerView(view: ViewDefinition): void {
  views.push(view);
}

export function currentPath(): string {
  const raw = window.location.hash.replace(/^#/, "").split("?")[0];
  return raw && views.some((view) => view.path === raw) ? raw : views[0]?.path ?? "/";
}

export function navigate(path: string): void {
  window.location.hash = path;
}

function setDrawerOpen(open: boolean): void {
  const sidebar = document.querySelector<HTMLElement>("#sidebar-nav");
  const backdrop = document.querySelector<HTMLElement>("#sidebar-backdrop");
  const toggle = document.querySelector<HTMLButtonElement>("#menu-toggle");
  if (!sidebar || !backdrop || !toggle) return;
  sidebar.classList.toggle("open", open);
  backdrop.hidden = !open;
  toggle.setAttribute("aria-expanded", String(open));
  toggle.setAttribute("aria-label", open ? fa.app.closeMenu : fa.app.menu);
}

function updateJobsBadge(): void {
  const badge = document.querySelector<HTMLAnchorElement>("#jobs-badge");
  if (!badge) return;
  const activeCount = Object.keys(getLabState().activeJobs).length;
  if (activeCount === 0) {
    badge.hidden = true;
    return;
  }
  badge.hidden = false;
  badge.innerHTML = `<span class="jobs-dot" aria-hidden="true"></span><span class="num">${activeCount}</span> ${fa.app.activeJobs}`;
}

function renderShell(): HTMLElement {
  const root = document.querySelector<HTMLDivElement>("#app");
  if (!root) throw new Error("Missing #app root");
  const defaultPath = views[0]?.path ?? "/dashboard";
  root.innerHTML = `
    <div class="shell">
      <header class="topbar">
        <div class="topbar-start">
          <button type="button" id="menu-toggle" class="icon-button menu-toggle" aria-label="${fa.app.menu}" aria-controls="sidebar-nav" aria-expanded="false">
            <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">
              <path d="M4 7h16M4 12h16M4 17h16"/>
            </svg>
          </button>
          <a class="brand" href="#${defaultPath}">
            <span class="brand-mark">B</span>
            <span>
              <strong>${fa.app.brand}</strong>
              <small>PROSPECT-D + 4SAIL</small>
            </span>
          </a>
        </div>
        <div class="topbar-meta">
          <a href="#/results" id="jobs-badge" class="jobs-badge" hidden aria-live="polite"></a>
          <span class="model-tag ltr" id="engine-tag">…</span>
          <span class="connection pending" id="connection">${fa.app.connecting}</span>
        </div>
      </header>
      <div class="sidebar-backdrop" id="sidebar-backdrop" hidden></div>
      <div class="layout">
        <nav id="sidebar-nav" class="sidebar" aria-label="${fa.app.menu}">
          ${views
            .map(
              (view) =>
                `<a class="nav-item" href="#${view.path}" data-path="${view.path}">${iconSvg(view.path, view.icon)}<span>${view.title}</span></a>`,
            )
            .join("")}
        </nav>
        <main id="view" class="view" tabindex="-1"></main>
      </div>
    </div>
    <div id="toast-root" class="toast-root" role="status" aria-live="polite" aria-atomic="false"></div>`;

  root.querySelector<HTMLButtonElement>("#menu-toggle")?.addEventListener("click", () => {
    const sidebar = root.querySelector<HTMLElement>("#sidebar-nav");
    setDrawerOpen(!sidebar?.classList.contains("open"));
  });
  root.querySelector<HTMLElement>("#sidebar-backdrop")?.addEventListener("click", () => {
    setDrawerOpen(false);
  });
  root.querySelectorAll<HTMLAnchorElement>(".nav-item").forEach((item) => {
    item.addEventListener("click", () => setDrawerOpen(false));
  });
  window.addEventListener("keydown", (event) => {
    if (event.key === "Escape") setDrawerOpen(false);
  });

  subscribeLab(() => updateJobsBadge());
  updateJobsBadge();

  return root;
}

function highlightNav(path: string): void {
  document.querySelectorAll<HTMLAnchorElement>(".nav-item").forEach((item) => {
    const active = item.dataset.path === path;
    item.classList.toggle("active", active);
    if (active) item.setAttribute("aria-current", "page");
    else item.removeAttribute("aria-current");
  });
}

function runDispose(): void {
  if (!currentDispose) return;
  const dispose = currentDispose;
  currentDispose = null;
  try {
    dispose();
  } catch {
    // Never block navigation on cleanup error.
  }
}

async function renderCurrent(): Promise<void> {
  const token = ++renderToken;
  runDispose();
  setDrawerOpen(false);

  const path = currentPath();
  const view = views.find((item) => item.path === path) ?? views[0];
  if (!view) return;
  highlightNav(view.path);

  const container = document.querySelector<HTMLElement>("#view");
  if (!container) return;
  container.innerHTML = "";
  const maybeDispose = await view.render(container);

  if (typeof maybeDispose === "function") {
    if (token === renderToken) {
      currentDispose = maybeDispose;
    } else {
      // User already navigated away while async render was running.
      try {
        maybeDispose();
      } catch {
        // Ignore stale cleanup error.
      }
    }
  }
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
    engineTag.textContent = "—";
    connection.className = "connection offline";
    connection.textContent = fa.app.offline;
  }
}

const TOAST_ICONS: Record<ToastTone, string> = {
  info: "ℹ",
  success: "✓",
  warning: "⚠",
  error: "✗",
};

export function showToast(message: string, tone: ToastTone = "info", durationMs = 4000): void {
  const root = document.querySelector<HTMLElement>("#toast-root");
  if (!root) return;
  const toast = document.createElement("div");
  toast.className = `toast toast-${tone}`;
  const icon = document.createElement("span");
  icon.className = "toast-icon";
  icon.setAttribute("aria-hidden", "true");
  icon.textContent = TOAST_ICONS[tone];
  const text = document.createElement("span");
  text.className = "toast-text";
  text.textContent = message;
  const close = document.createElement("button");
  close.type = "button";
  close.className = "toast-close";
  close.setAttribute("aria-label", fa.common.close);
  close.textContent = "×";
  close.addEventListener("click", () => toast.remove());
  toast.append(icon, text, close);
  root.appendChild(toast);

  if (durationMs > 0) {
    window.setTimeout(() => {
      toast.classList.add("leaving");
      window.setTimeout(() => toast.remove(), 220);
    }, durationMs);
  }
}
