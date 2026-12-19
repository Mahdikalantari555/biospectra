# PROSAIL engine dependency and licensing decision

**Status:** adapter implemented; redistribution decision remains open.

The selected Python adapter targets the upstream `jgomezdans/prosail` API, version 2.0.5.
The upstream package's `prosail/__init__.py` declares `__license__ = "GPLv3"` and exports
`run_prosail` and `run_prospect`. The package repository metadata does not expose a recognized
GitHub license field. Treat the declared GPLv3 status as the operative warning until the full
license text and distribution obligations have been reviewed.

The 2.0.5 source also has inconsistent units in its docstrings: `run_prospect` documents Cab,
Car and Ant in µg cm⁻², while the `run_prosail` wrapper docstring describes some of those values
in g cm⁻² even though it forwards them to `run_prospect` without conversion. The adapter follows
the leaf-model API convention for now, but Ant and all biochemical units must be independently
verified against the selected spectral coefficients and reference vectors before scientific
retrieval is enabled. The software must not silently insert a unit conversion.

BioSpectra does not vendor, copy, or modify upstream PROSAIL source. The dependency is an
optional extra (`prosail-upstream`) and is imported lazily. The core Registry, SRF operator,
API contracts, and tests do not require it.

Before distributing an executable or bundling the dependency:

1. Review the upstream license text and all bundled spectral-library assets.
2. Decide whether GPLv3 is compatible with the intended BioSpectra distribution model.
3. If not compatible, evaluate a separately licensed implementation or obtain appropriate
   permission. Do not remove attribution or relicense upstream code.
4. Pin and test the exact selected implementation and document its version in every result.

References:
- https://github.com/jgomezdans/prosail
- https://raw.githubusercontent.com/jgomezdans/prosail/master/prosail/__init__.py
- https://raw.githubusercontent.com/jgomezdans/prosail/master/prosail/sail_model.py
