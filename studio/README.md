# PROSAIL Studio — historical snapshots (removed)

The six historical PROSAIL Studio UI snapshots (`01-good-live` through
`06-ui-reference`) were removed from `HEAD` once [`studio-app/`](../studio-app/)
superseded them with verified backend and frontend parity.

They remain recoverable from Git history (for example at commit `1cddd39` or
the original import commit `3acf8b7`):

| Directory | Original archive |
|---|---|
| `01-good-live/` | `(good live)build-prosail-inversion-studio.zip` |
| `02-multiparam-live/` | `multiparamlivebuild-prosail-inversion-studio(1).zip` |
| `03-specifications/` | `prosail-inversion-studio-specifications.zip` |
| `04-software-specifications/` | `prosail-inversion-software-specifications.zip` |
| `05-build-engine/` | `build-prosail-inversion-studio.zip` |
| `06-ui-reference/` | `(just good UI)prosail-inversion-studio-specifications(1).zip` |

Example recovery command:

```bash
git checkout 1cddd39 -- studio/06-ui-reference
```
