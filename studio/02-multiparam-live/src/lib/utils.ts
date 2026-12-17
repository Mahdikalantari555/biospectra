export function cn(...args: Array<string | false | null | undefined | Record<string, boolean>>): string {
  const classes: string[] = [];
  for (const a of args) {
    if (!a) continue;
    if (typeof a === "string") classes.push(a);
    else if (typeof a === "object") {
      for (const [k, v] of Object.entries(a)) if (v) classes.push(k);
    }
  }
  return classes.join(" ");
}

export function fmt(n: number, digits: number = 3): string {
  if (!isFinite(n)) return "—";
  return n.toFixed(digits);
}

export function clamp(n: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, n));
}
