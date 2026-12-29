/**
 * Helper to decode base64-encoded little-endian Float32 arrays into Float64Array.
 * Used by the auto-generated spectral data modules.
 */
export function b64ToF64(b64: string): Float64Array {
  const bin = atob(b64);
  const n = bin.length >>> 2;
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  const f32 = new Float32Array(bytes.buffer);
  const out = new Float64Array(n);
  for (let i = 0; i < n; i++) out[i] = f32[i];
  return out;
}
