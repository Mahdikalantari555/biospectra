# Experiment 09 — Finding

**Status: implemented; no scene inventory or execution has been performed in this environment.**

Question: can the frozen Experiment 06 candidate and Experiment 08 abstention detector be applied reproducibly to Sentinel-2 L2A BOA scenes?

The B11 native 20 m grid is authoritative; 10 m and other-resolution inputs are warped once to this grid. Reflectance formula: (DN + band-specific BOA_ADD_OFFSET) / QUANTIFICATION_VALUE. Optional SCL masks no-data, saturated/defective, cloud shadow, cloud, cirrus and snow classes. Reason codes distinguish invalid input, SCL mask and OOD abstention.

No ground-truth CWC is available or assumed. Results can support technical transfer and plausibility only, not accuracy, crop-specific calibration or physiological stress. Candidate was discovered with S2A SRF; S2B/S2C transfer is exploratory. Viewing geometry is not corrected by this pipeline and must be recorded as a limitation.
