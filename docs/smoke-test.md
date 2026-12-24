# Live extraction smoke test

Date: 2026-12-24 (Toronto local date).

All three official CKAN tables returned 500 actual rows across three paginated requests per table. Hash and row counts were verified after writing. Full source counts below were reported by CKAN, not downloaded.

| Mode | Downloaded rows | Reported source rows |
|---|---:|---:|
| bus | 500 | 117,611 |
| streetcar | 500 | 27,146 |
| subway | 500 | 53,411 |

Total reported source rows: 198,168.

Observed source columns:
- **bus**: `_id`, `Date`, `Line`, `Time`, `Day`, `Station`, `Code`, `Min Delay`, `Min Gap`, `Bound`, `Vehicle`
- **streetcar**: `_id`, `Date`, `Line`, `Time`, `Day`, `Station`, `Code`, `Min Delay`, `Min Gap`, `Bound`, `Vehicle`
- **subway**: `_id`, `Date`, `Time`, `Day`, `Station`, `Code`, `Min Delay`, `Min Gap`, `Bound`, `Line`, `Vehicle`

Five offline unit tests passed: resource selection, pagination and manifest, sample isolation, rejection of duplicate source IDs, and rejection of incomplete downloads.

Full-table extraction was not executed. Smoke test data is excluded from this repository archive.
