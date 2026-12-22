/** Small UI helpers: banners (never colour-only), tables, formatting, logs, and confirm dialog. */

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
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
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

/** Format byte counts cleanly as B / KB / MB / GB. */
export function fmtBytes(bytes: unknown): string {
  if (typeof bytes !== "number" || !Number.isFinite(bytes) || bytes < 0) return "—";
  if (bytes < 1024) return `${Math.round(bytes)} B`;
  const units = ["KB", "MB", "GB", "TB"];
  let value = bytes / 1024;
  let idx = 0;
  while (value >= 1024 && idx < units.length - 1) {
    value /= 1024;
    idx += 1;
  }
  return `${value >= 100 ? value.toFixed(0) : value >= 10 ? value.toFixed(1) : value.toFixed(2)} ${units[idx]}`;
}

/** Wrap a numeric/signed value in an LTR-isolated tabular-nums span for RTL tables & metrics. */
export function fmtLtr(value: unknown, digits?: number): string {
  let text: string;
  if (typeof value === "number") {
    if (!Number.isFinite(value)) text = "—";
    else if (typeof digits === "number") text = value.toFixed(digits);
    else text = String(value);
  } else if (typeof value === "string") {
    text = value.trim() ? value : "—";
  } else {
    text = "—";
  }
  return `<span class="num" dir="ltr">${escapeHtml(text)}</span>`;
}

/** Escape a log line and wrap leading `[HH:MM:SS]` (or timestamp) in an LTR span. */
export function formatLogLine(line: string): string {
  const safe = escapeHtml(line);
  const match = safe.match(/^(\[\d{2}:\d{2}:\d{2}(?:\.\d+)?\])\s*(.*)$/);
  if (match) {
    return `<span class="log-ts" dir="ltr">${match[1]}</span>${match[2]}`;
  }
  return safe;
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
  const items = Array.isArray(warnings)
    ? warnings.map((item) => String(item ?? "").trim()).filter(Boolean)
    : [];
  if (items.length === 0) return "";
  return `<ul class="warning-list" role="note">${items
    .map((item) => `<li><span aria-hidden="true">⚠</span> ${escapeHtml(item)}</li>`)
    .join("")}</ul>`;
}

export interface ConfirmDialogOptions {
  title: string;
  message: string;
  confirmLabel?: string;
  cancelLabel?: string;
  danger?: boolean;
}

/** Accessible inline confirmation modal matching the Studio design system. */
export function confirmDialog(options: ConfirmDialogOptions): Promise<boolean> {
  const {
    title,
    message,
    confirmLabel = fa.common.confirm,
    cancelLabel = fa.common.cancel,
    danger = false,
  } = options;

  const previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
  const titleId = `confirm-title-${Math.random().toString(36).slice(2, 8)}`;
  const descId = `confirm-desc-${Math.random().toString(36).slice(2, 8)}`;

  return new Promise<boolean>((resolve) => {
    const backdrop = document.createElement("div");
    backdrop.className = "modal-backdrop";
    backdrop.setAttribute("role", "presentation");

    const card = document.createElement("div");
    card.className = "modal-card";
    card.setAttribute("role", "dialog");
    card.setAttribute("aria-modal", "true");
    card.setAttribute("aria-labelledby", titleId);
    card.setAttribute("aria-describedby", descId);

    card.innerHTML = `
      <h2 id="${titleId}" class="confirm-title">${escapeHtml(title)}</h2>
      <p id="${descId}" class="confirm-message">${escapeHtml(message)}</p>
      <div class="confirm-actions">
        <button type="button" data-action="cancel" class="secondary-button">${escapeHtml(cancelLabel)}</button>
        <button type="button" data-action="confirm" class="${danger ? "danger-button" : "primary-button"}">${escapeHtml(confirmLabel)}</button>
      </div>`;

    backdrop.appendChild(card);
    document.body.appendChild(backdrop);

    const confirmBtn = card.querySelector<HTMLButtonElement>('[data-action="confirm"]')!;
    const cancelBtn = card.querySelector<HTMLButtonElement>('[data-action="cancel"]')!;

    let settled = false;
    const finish = (result: boolean): void => {
      if (settled) return;
      settled = true;
      window.removeEventListener("keydown", onKeyDown, true);
      backdrop.remove();
      if (previousFocus && document.contains(previousFocus)) {
        previousFocus.focus();
      }
      resolve(result);
    };

    const onKeyDown = (event: KeyboardEvent): void => {
      if (event.key === "Escape") {
        event.preventDefault();
        event.stopPropagation();
        finish(false);
        return;
      }
      if (event.key === "Tab") {
        const focusables = [cancelBtn, confirmBtn];
        const currentIndex = focusables.indexOf(document.activeElement as HTMLButtonElement);
        event.preventDefault();
        if (event.shiftKey) {
          focusables[(currentIndex <= 0 ? focusables.length : currentIndex) - 1].focus();
        } else {
          focusables[(currentIndex + 1) % focusables.length].focus();
        }
      }
    };

    window.addEventListener("keydown", onKeyDown, true);
    backdrop.addEventListener("click", (event) => {
      if (event.target === backdrop) finish(false);
    });
    cancelBtn.addEventListener("click", () => finish(false));
    confirmBtn.addEventListener("click", () => finish(true));

    // Default focus to cancel button on dangerous actions to prevent accidental Enter deletes.
    (danger ? cancelBtn : confirmBtn).focus();
  });
}
