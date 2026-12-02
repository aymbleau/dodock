# MODIFICATIONS

This repository is an unaltered-history import of Dodock (dokos/dodock) (MIT, with a few files under GPL v3) carrying a small number of changes
made for a private Frappe Cloud bench ("Wellness Studio OS"). This file is the visible notice
of modification required by GPL v3 section 5(a). The licence of the whole work is unchanged (see `LICENSE`).

Branch: `v5-frappe-cloud`. Base: upstream commit `d17277d8d1` (v5.62.1).
Our changes are listed below with their dates; `git diff d17277d8d1..v5-frappe-cloud` shows them exactly.
No synchronisation with the upstream repository has been made since the base commit.

| Date | Commit | File | Change |
|---|---|---|---|
| 2026-12-01 | 89305ca910 | pyproject.toml | Static `version = "16.62.1"` instead of dynamic version, so Frappe Cloud can check `[tool.bench.frappe-dependencies]` |

The version deployed for Wellness Studio OS is identified by the Git tag `wso-ref-2026-12-02`.
