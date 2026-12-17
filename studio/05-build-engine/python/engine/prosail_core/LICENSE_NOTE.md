# PROSAIL physics core (vendored)

This directory vendors the `prosail` 2.0.5 Python package by J. Gomez-Dans
(PROSPECT-D leaf optics + 4SAIL canopy reflectance, with bundled spectral
libraries). Upstream license: GPLv3. Modifications for PROSPECT Inversion
Studio: relative imports, `numba` replaced by a no-op shim (`_nojit.py`), and
spectral data loaded from the package directory instead of `pkgutil`.
