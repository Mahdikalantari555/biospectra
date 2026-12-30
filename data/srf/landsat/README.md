# Landsat spectral response functions (SRF/RSR)

Downloaded 2026-12-29 from the official USGS Landsat Spectral
Characteristics Viewer (https://landsat.usgs.gov/spectral-characteristics-viewer):

- `L8_OLI_RSR.xlsx` — https://landsat.usgs.gov/landsat/spectral_viewer/bands/L8_OLI_RSR.xlsx
  SHA-256 `6b8bb8bf0c6f1a3cef56eb497096283f6cd66f1af163989eb03c59aa6588cfe0`
- `L9_OLI2_RSR.xlsx` — https://landsat.usgs.gov/landsat/spectral_viewer/bands/L9_OLI2_RSR.xlsx
  SHA-256 `31b6c3c618716419d2c2a650b77ae8c4604abde36af84c7bd38031e58c174812`

`landsat8_rsr.csv` / `landsat9_rsr.csv` are tidy conversions
(band, wavelength_nm, response) produced by
`experiments/applications_and_benchmarks/36_landsat_stress/src/landsat_stress.py`; per-band centroid,
FWHM and support verification is in that experiment's outputs
(`srf_landsat8_stats.csv`, `srf_landsat9_stats.csv`). Response is relative
(peak-normalised per band in the source workbooks); convolution normalises
by the response sum, so absolute scale does not affect band reflectance.
