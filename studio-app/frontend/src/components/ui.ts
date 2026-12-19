/** Small UI helpers: banners (never colour-only), tables and formatting. */

import { fa } from "../i18n/fa";

export type BannerKind = "info" | "success" | "warning" | "error";

const ICONS: Record<BannerKind, string> = {
  info: "ℹ",
  success: "✓",
  warning: "⚠",
  error: "✗",
};

export function setBanner(container: HTMLElement, kind: BannerKind, text: string): void {
  container.className = `notice ${kind}`;
  container.innerHTML = `<span class="notice-icon" aria-hidden="true">${ICONS[kind]}</span> ${escapeHtml(
    text,
  )}`;
}

export function escapeHtml(text: string): string {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

export function errorMessage(error: unknown): string {
  if (error && typeof error === "object" && "message" in error) {
    const message = (error as { message: unknown }).message;
    if (typeof message === "string" && message.trim() && message !== "[object Object]") {
      return message;
    }
  }
  if (typeof error === "string" && error.trim()) return error;
  return fa.errors.generic;
}

export function table(headers: string[], rows: (string | number)[][]): string {
  const head = headers.map((item) => `<th>${escapeHtml(String(item))}</th>`).join("");
  const body = rows
    .map(
      (row) =>
        `<tr>${row
          .map((cell) => `<td>${escapeHtml(String(cell))}</td>`)
          .join("")}</tr>`,
    )
    .join("");
  return `<div class="table-wrap"><table><thead><tr>${head}</tr></thead><tbody>${
    body || `<tr><td colspan="${headers.length}" class="muted">${fa.results.empty}</td></tr>`
  }</tbody></table></div>`;
}

export function fmt(value: unknown, digits = 4): string {
  if (typeof value !== "number" || !Number.isFinite(value)) return "—";
  return value.toFixed(digits);
}

export function stateBadge(state: string): string {
  const map: Record<string, string> = {
    succeeded: "badge-success",
    failed: "badge-danger",
    cancelled: "badge-muted",
    running: "badge-info",
    queued: "badge-muted",
  };
  const labels: Record<string, string> = {
    succeeded: "موفق",
    failed: "ناموفق",
    cancelled: "لغوشده",
    running: "در حال اجرا",
    queued: "در صف",
  };
  return `<span class="badge ${map[state] ?? "badge-muted"}">${
    labels[state] ?? escapeHtml(state)
  }</span>`;
}

export function warnList(warnings: unknown): string {
  const items = Array.isArray(warnings) ? warnings : [];
  if (items.length === 0) return "";
  return `<ul class="warning-list">${items
    .map((item) => `<li>${escapeHtml(String(item))}</li>`)
    .join("")}</ul>`;
}
