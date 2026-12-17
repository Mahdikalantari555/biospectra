import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatNum(val: number | undefined | null, digits = 4): string {
  if (val === undefined || val === null || !Number.isFinite(val)) return "—";
  if (Math.abs(val) > 0 && Math.abs(val) < 0.0005 && digits < 6) {
    return val.toExponential(2);
  }
  return val.toFixed(digits);
}

export function formatDateFa(iso: string | Date): string {
  try {
    const d = typeof iso === "string" ? new Date(iso) : iso;
    if (Number.isNaN(d.getTime())) return String(iso);
    return d.toISOString().slice(0, 16).replace("T", " ");
  } catch {
    return String(iso);
  }
}
