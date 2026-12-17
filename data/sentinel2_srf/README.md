# Sentinel-2 spectral response inputs

These two files were supplied in the user's Dropbox and copied locally without modification on 2026-12-17. At the user's request they are **not committed**. Obtain them separately and place them in this directory before conversion. Their filenames match entries in the [Copernicus SentiWiki document library](https://sentiwiki.copernicus.eu/web/document-library) and its [Sentinel-2 documents list](https://sentiwiki.copernicus.eu/web/s2-documents). Their bytes match the Dropbox content hashes below; this establishes transfer integrity **from Dropbox**, not independent byte-for-byte verification against the official download.

| File | Contents | SHA-256 | Dropbox content hash |
|---|---|---|---|
| `sentinel-2-spectral-response-functions-v5.xlsx` | Average band SRFs for S2A, S2B and S2C; COPE-GSEG-EOPG-TN-15-0007 v5 | `42be3ebd8bfcbde11c37caeb2e2fdda65fefa8d2b6f8329559b7806d02cdc9e2` | `b71062f88e024053cd905c980fa9470fbd815e8907d485797f9749b7bf79e6cd` |
| `sentinel-2-spectral-response-functions-per-detector-v1.zip` | Three XML files for S2A/B/C detector-level SRFs; ZIP integrity tested | `b34bc26d3b4a6fdbad33d6580ea0c9af09da4428c70b0bed40b9a3de70ebb043` | `8b76ea5b7eadb0ca2af17ddba893c2fceaa224ace76ae5bcc55ad391464e1562` |

The local ZIP is retained compressed; it is not consumed by the current experiment converter or treated as a band average. Do not infer detector membership from a scene without appropriate metadata. No PDF was added.

The [2026 ESA announcement](https://sentinels.copernicus.eu/-/sentinel-2-spectral-response-functions-update) describes the v5 refinements and relates them to Processing Baseline (PB) 05.13. Match satellite, product metadata and baseline to the relevant SRF; do not silently substitute v5 for older inputs or historical experiments. Check reprocessed products' actual PB rather than relying only on sensing date. The older v4 workbook currently resides in the unrelated SugarcaneRTM tree and has not been independently authenticated for the experiments.

**Attribution:** source as identified above: Copernicus Sentinel / ESA, 2026. See the [Copernicus Sentinel data legal notice](https://cds.climate.copernicus.eu/licences/ec-sentinel); if applicable to these SRF reference documents, derived CSV redistribution should carry `Contains modified Copernicus Sentinel data 2026`. The precise redistribution terms for the reference workbook and detector XMLs should be confirmed; this notice is not a legal determination.

Conversion and smoke-test instructions: [Experiment 01](../../experiments/01_parameter_identifiability/README.md#supplied-sentinel-2-v5-srfs). Generated CSVs are deliberately ignored; originals and historical results are not overwritten.
