# Architecture and operations

## Data flow

```text
Historical ZIP → checksum and transactional restore → seven PostgreSQL research schemas
Public feeds → raw document store → validation and identity resolution → accepted revisions
                                                ↘ disputed rows → operator review
Release + accepted revisions → dated team and player features → per-market tournament
                                        ↓                               ↓
                             upcoming fixture scoring ← fitted champions
                                        ↓
                                forecast registry → read-only API → match centre
                                        ↓
                             observed outcome → settlement → monitoring
```

The historical schemas describe identities, fixtures, markets, observations, features, forecasts and operations. The `paco_feed` schema preserves changes after the release. Its effective fixture view gives each fixture one current row while preserving previous source observations. The `paco` schema stores the application catalog, evaluations, versioned forecasts and settlements. PostgreSQL resolves the joins. The browser receives only the rows required by the selected view.

## Data and model contracts

A fixture ID identifies one game across its providers. A club can be a home or away side in several competitions. Official competition editions and dated assignments preserve historical context. The importer distinguishes zero from unknown and regulation from extra time. Rejected records have a reason and capture reference.

Model selection uses chronological training, validation and holdout blocks for each target. The archived July 2025 benchmark also permits an issue-time replay from a witnessed data vintage. Other reconstructed tests use information ordered by match date, with the limitations documented in the model report. A future forecast records the model version, issue time, cutoff, team or player, market and probabilities. Historic inputs and outputs are kept in the generation directory. The database publishes each generation within a transaction. Retried publication detects conflicting values for an existing forecast key.

## Regular operation

Run the following from the project folder. The normal launcher starts the feed worker as a child process. Polling stops when the workstation sleeps or the service exits. The next launch checks providers again. To run unattended, a process supervisor on this machine can run `scripts/start` as the owning, unprivileged user with this project as its working directory.

| Operation | Command or location |
| --- | --- |
| Check website and active model | `http://127.0.0.1:8790/api/health` |
| See feed freshness and prospective scores | `http://127.0.0.1:8790/api/monitoring` |
| Inspect data issues | `.venv/bin/python -m paco.feed_review issues --limit 10` |
| Run one update cycle | `./scripts/feed once` |
| Reforecast with the current fitted models | `./scripts/refresh-models --score-only` |
| Refit and evaluate all eligible candidates | `./scripts/refresh-models` |
| Restore a previous fitted model for subsequent scoring | `./scripts/rollback GENERATION`, using a registered directory name from `runtime/model/versions` |
| Verify database counts and probability invariants | `.venv/bin/python -m paco.audit` |
| Recompute saved model scores and hashes | `.venv/bin/python -m paco.model_verify --directory artifacts/model --release data/release.zip` |
| Run integration tests against the installed local DB | `PACO_TEST_DATABASE=1 .venv/bin/python -m unittest discover -s tests -v` |
| Inspect logs | `runtime/feed.log` and `runtime/postgres.log` |

Rollback changes the active version used for future scoring. Earlier issue records remain accessible through the fixture history endpoint. A model change and a corrected outcome are recorded separately. A provider outage leaves the last accepted data available. The current-operations view reports the most recent outcome for each feed.

## Backup and recovery

Run `./scripts/backup` to make a private, dated directory under `backups/`, or supply a new directory on another disk as its argument. The job serializes itself with feed imports, model refreshes and registry publication. It writes a PostgreSQL custom-format dump, a table inventory, the latest and earlier model generations, raw feed captures, and checksums. A completed job writes a VERIFIED marker. Keep the application distribution and its original data ZIPs alongside your backups.

To rehearse recovery, create an empty disposable database and choose a new artifact folder. With the website and worker pointed elsewhere, run `scripts/restore-backup BACKUP_FOLDER EMPTY_DATABASE_DSN NEW_ARTIFACT_FOLDER`. The command rejects a nonempty target, verifies both checksums and restores the SQL dump in one transaction. Set `PACO_DSN` and `PACO_RUNTIME` to the restored destinations. Run `.venv/bin/python -m paco.bootstrap` to restore the verified release files needed for future training, then audit before starting. Backups and the full private distribution contain provider data.

## Before external hosting

The tested deployment is a single Ubuntu workstation. For a shared deployment, make explicit choices about provider distribution licenses, domain and TLS, authentication, access logs, external backups, retention and service availability. Local basic authentication is optional using `PACO_WEB_PASSWORD` with username `paco`. Keep credentials in the environment. The HTTP server serves only the `web/` folder and a fixed set of parameterized read-only endpoints. GitHub Actions includes a source-only test workflow. Full release tests use the private local warehouse.
