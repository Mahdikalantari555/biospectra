# BioSpectra Studio Backend

Python scientific backend for the local-first BioSpectra Studio application.

## Development setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e '.[test]'
pytest
```

Run the API:

```bash
uvicorn biospectra.api.app:app --host 127.0.0.1 --port 8765
```

The API binds to loopback by default. The PROSAIL adapter is deliberately optional until the
project's distribution/licensing decision is complete:

```bash
pip install -e '.[prosail-upstream]'
```

The upstream `prosail` package declares GPLv3. This repository does not vendor or copy its source.
Review `docs/prosail_engine_decision.md` before distributing an application that bundles it.
