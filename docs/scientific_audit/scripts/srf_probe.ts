// Probe the actual SugarcaneRTM observation operator on three analytic spectra.
import { toS2Bands, S2_BANDS } from '../../../sugercaneRTM/src/model/sentinel2';
const wavelengths = Array.from({ length: 2101 }, (_, i) => i + 400);
const spectra = {
  constant: wavelengths.map(() => 0.37),
  ramp: wavelengths.map(w => 0.1 + 0.8 * (w - 400) / 2100),
  wavy: wavelengths.map(w => 0.4 + 0.2 * Math.sin(w / 33)),
};
console.log(JSON.stringify(Object.fromEntries(Object.entries(spectra).map(
  ([name, values]) => [name, toS2Bands(Float64Array.from(values), S2_BANDS)]
))));
