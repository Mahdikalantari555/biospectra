/** Perceptually-uniform and diverging colormaps for scientific rasters. */

type RGB = [number, number, number];

const hex = (h: string): RGB => [
  parseInt(h.slice(1, 3), 16),
  parseInt(h.slice(3, 5), 16),
  parseInt(h.slice(5, 7), 16),
];

const STOPS: Record<string, string[]> = {
  viridis: ["#440154", "#482878", "#3e4989", "#31688e", "#26828e", "#1f9e89", "#35b779", "#6ece58", "#b5de2b", "#fde725"],
  magma: ["#000004", "#180f3d", "#440f76", "#721f81", "#9e2f7f", "#cd4071", "#f1605d", "#fd9668", "#fec287", "#fcfdbf"],
  greens: ["#f7fcf5", "#e5f5e0", "#c7e9c0", "#a1d99b", "#74c476", "#41ab5d", "#238b45", "#006d2c", "#00441b"],
  blues: ["#f7fbff", "#deebf7", "#c6dbef", "#9ecae1", "#6baed6", "#4292c6", "#2171b5", "#08519c", "#08306b"],
  ndvi: ["#7f3b08", "#b35806", "#e08214", "#fdb863", "#fee0b6", "#f7f7f7", "#d8daeb", "#b2abd2", "#8073ac", "#542788"],
  rdylgn: ["#a50026", "#d73027", "#f46d43", "#fdae61", "#fee08b", "#ffffbf", "#d9ef8b", "#a6d96a", "#66bd63", "#1a9850", "#006837"],
  spectral: ["#9e0142", "#d53e4f", "#f46d43", "#fdae61", "#fee08b", "#e6f598", "#abdda4", "#66c2a5", "#3288bd", "#5e4fa2"],
  gray: ["#0b0f14", "#e7eef5"],
};

const LUTS: Record<string, RGB[]> = {};

function build(name: string): RGB[] {
  if (LUTS[name]) return LUTS[name];
  const stops = (STOPS[name] || STOPS.viridis).map(hex);
  const N = 256;
  const lut: RGB[] = [];
  for (let i = 0; i < N; i++) {
    const t = (i / (N - 1)) * (stops.length - 1);
    const j = Math.min(Math.floor(t), stops.length - 2);
    const f = t - j;
    const a = stops[j];
    const b = stops[j + 1];
    lut.push([a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f]);
  }
  LUTS[name] = lut;
  return lut;
}

export const COLORMAPS = Object.keys(STOPS);

export function mapColor(name: string, t: number): RGB {
  const lut = build(name);
  const x = Math.max(0, Math.min(1, Number.isFinite(t) ? t : 0));
  return lut[Math.round(x * (lut.length - 1))];
}

export function colormapCss(name: string): string {
  const stops = STOPS[name] || STOPS.viridis;
  return `linear-gradient(90deg, ${stops.join(", ")})`;
}
