# Local release verification

**19 November 2026.** This release was exercised on Ubuntu with PostgreSQL 18.6 and Python 3.12. Model generation `20261119T164357-10f1a2a2` ships in the private bundle. The application can continue to issue updated forecasts as new data arrives.

## What passed

| Check | Observed outcome |
| --- | --- |
| Database restore | Restored the seven research schemas and all 88 base tables into a separate, empty PostgreSQL database. Loaded 34,878 unique fixtures and 32,222 accepted regulation scores. All 95 application audit checks passed. |
| Capture restore | Replayed all 22 bundled provider documents without a network fetch. Repeating the restore skipped all 22. |
| Model installation | Imported 173,813 forecast and replay records from the packaged generation. Repeating publication inserted zero new rows. |
| Model remeasurement | Recomputed the primary held-out score for all 19 selected models from the saved predictions. Verified model, data, feature implementation and artifact digests. |
| Prospective issue | The bundled generation contains 32,202 forecast records for 1,855 distinct future fixtures across 13 match and team targets. A separate simulated new fixture received forecasts via the score-only workflow. |
| Live collection | First poll accepted 5,182 observations. Second poll reported 22 unchanged documents. The importer retained 464 conflicting source rows for review. |
| Outcome processing | A rollback-only test issued a result distribution for a historical match, settled against the known outcome twice and verified one settlement, the expected log loss and an unchanged original probability record. |
| API and browser | Verified fixture search, season and competition filters, pagination, odds, evidence URLs, probability normalization, player replay, model calibration and feed monitoring. Desktop and mobile views were inspected. |
| Disaster recovery | Backed up the full running database, model generations and raw feed captures. Restored the backup into another empty database and a new artifact folder. All 95 database audit checks passed after restoration. |
| Scheduled model hook | Reconsumed the accepted feed overlay, settled observed results, and issued 32,202 fresh prospective records using the registered champions. All 22 source documents were unchanged on this poll. |
| Automated tests | 23 tests passed with PostgreSQL integration enabled. These include parsers, player definitions, duplicate imports, invalid responses, data leakage checks, model gradients, API responses and settlements. |

[Per-table checks](database-checks.json) · [Model verification counts](MODEL_CHECKS.json) · [All 178 candidate results](MODEL_RESULTS.csv) · [Browser checks](WEB.md)

## What the history says

The table below counts regulation results in the initial release. Home-win percentages and average goals use only accepted scores. Cup aggregates include the recorded competition stages and should be interpreted alongside each edition’s coverage.

| Competition | Fixtures | Accepted scores | Home wins | Goals per match |
| --- | ---: | ---: | ---: | ---: |
| Bundesliga | 3,366 | 3,141 | 44.4% | 3.11 |
| Eredivisie | 3,292 | 3,093 | 44.9% | 3.12 |
| La Liga | 4,180 | 3,919 | 45.4% | 2.63 |
| Ligue 1 | 3,783 | 3,566 | 44.0% | 2.73 |
| Premier League | 4,180 | 3,900 | 44.6% | 2.83 |
| Primeira Liga | 3,366 | 3,156 | 44.1% | 2.60 |
| Serie A | 4,180 | 3,909 | 42.1% | 2.75 |
| UEFA Champions League | 2,480 | 2,248 | 47.0% | 2.94 |
| UEFA Conference League | 2,438 | 2,122 | 47.8% | 2.69 |
| UEFA Europa League | 3,613 | 3,168 | 47.1% | 2.66 |

The SQL for this table and a second query on player and odds coverage is included. [Exploratory queries](../sql/explore.sql)

## Interpretation and access

The tournament is a chronological reconstruction of an archive collected later. Later historical corrections can be present in that archive. The separately preserved 1,752-match benchmark uses a known pre-season data vintage. A live prospective score becomes available only when an issued fixture receives a verified outcome. The November captures do not establish a profitable betting strategy or a service-availability target.

The live tests used the three free feed providers. The optional authenticated player-data adapter passed controlled tests. Player shot, shot-on-target, appearance and minute targets were evaluated historically. Current named-player forecasts await fresh verified evidence and model-specific eligibility.
