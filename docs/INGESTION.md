# Data ingestion and operations

Paco Preds stores the 18 November 2026 release in its original seven PostgreSQL schemas. A separate `paco_feed` schema records later observations and their evidence. The website reads the combined catalog. A postponed match with a verified provider ID keeps its fixture ID when its date changes, so earlier forecasts still refer to the correct game.

## Run locally

Run these commands inside the Paco Preds project folder after `scripts/install`.

```bash
scripts/start
```

The local service starts a worker that polls immediately and repeats six hours after each completed cycle. Leave the process running to keep polling. `scripts/start --offline` serves previously committed data. A computer that is shut down resumes polling on its next launch. For a different schedule, run the site offline and launch one of the following in a second terminal.

```bash
scripts/feed once
scripts/feed watch --interval 3600
scripts/feed status
```

Run either `once` or `watch` for collection. A PostgreSQL session lock prevents two writers from running a cycle at the same time. `status` reports the most recent 30 provider fetches. Source-specific refreshes accept the competition name and season start year.

```bash
scripts/feed once --source xg --competition 'UEFA Champions League' --season 2026
scripts/feed once --source fd --competition 'Premier League' --season 2026
```

The worker selects the European season starting in the current calendar year from July onward, or the previous year before July. Specify `--season` for another edition or overlapping qualifiers. Editions are created from an existing tracked competition and its season. New clubs and ambiguous names require a canonical identity review.

## Providers and field coverage

| Adapter | Competition coverage | Accepted records |
| --- | --- | --- |
| `fd` | All seven domestic leagues | Published season CSVs supply results, regulation team shots, shots on target, corners, fouls and separately counted yellows and reds where present. Selected 1X2 price fields retain their original opening/closing column labels. |
| `of` | All seven domestic leagues | OpenFootball supplies domestic calendars, local dates, listed kickoff times and full-time scores. Changes with uncertain fixture identity go to review. |
| `xg` | Premier League, Serie A, Ligue 1, La Liga, Bundesliga, Champions League, Europa League and Conference League | xGTables’ Sportmonks-derived CSVs give stable fixture IDs, kickoff timestamps, status, explicit 90-minute goals and available shot counts. Cup matches that went to extra time use the explicit 90-minute score. Full-match shot totals from those games are excluded. |
| `api` | All ten requested competitions, subject to the account’s season, competition and endpoint coverage | Optional API-Football fixture lists and fixture details supply team statistics, lineups, player minutes and individual shots. The collector polls a window from three days ago through two days ahead and batches detail requests across up to 20 fixture IDs. Missing minutes or shots remain unknown. |

The complimentary sources operated without credentials in the inaugural poll. The default worker polls only the free providers. To opt in separately, start the website with `./scripts/start --with-player-feed`, or explicitly select `--source api` for a manual poll. For optional player collection, provide an operator-owned API-Sports key as the `PACO_APISPORTS_KEY` environment variable to the worker process. Obtain plan and permitted-use details from the provider before enabling it. A provider quota or permission response is logged as a failed fetch. Provider-native player IDs are retained until their exact canonical identities have been verified. The inaugural live capture used the three public adapters. API-Football’s player parser was tested against a controlled fixture response. An authenticated live API-Football account has yet to be verified.

Football-Data’s historical price labels describe provider-defined quote windows. A price first downloaded after kickoff cannot establish what this system knew before kickoff. xGTables identifies its competition coverage and separates regulation scores from extra-time totals in its published dictionary. Source terms and the original release’s policy records should be reviewed before public redistribution. [Football-Data field guide](https://www.football-data.co.uk/notes.txt) · [OpenFootball’s JSON repository](https://github.com/openfootball/football.json) · [xGTables data directory](https://www.xgtables.io/data/) · [API-Football documentation](https://www.api-football.com/documentation-v3)

## Evidence, retries and reconciliation

For each request, the worker records its URL, fetching time, source, competition, status, row counts and error details. It bounds response size, retries transient network errors and respects short provider retry delays. The SHA-256 of the downloaded bytes identifies the compressed raw document at `runtime/feed/raw/`. Credentials are passed in request headers and never stored in fetch URLs.

Each document is applied inside one database transaction. A parser or database failure leaves the last good fixture projection available. Independently invalid rows enter the quarantine table with the original provider row and locator. A partial run can therefore contain verified rows plus records awaiting review. A worker interruption leaves a running entry, which the next exclusive poll marks interrupted. The next successful capture can be retried safely.

Exact hashes identify unchanged downloads. Within changed documents, the collector compares each record to its last accepted payload for that provider and stream. Financial odds, match stats, lineup snapshots and player counts retain their capture time. Committed observations and historical source tables remain available after newer evidence arrives.

Team reconciliation uses provider aliases, competition-edition memberships and canonical club identities. A stable provider fixture ID has to fit the edition and known sides. Without such an ID, the ordered home and away identities, date and edition must agree. A different date on a repeated pairing, an unknown team, or a conflicting settled score goes to review. A provider listing a settled game as scheduled cannot erase the result. The original capture date of a backfilled result is the earliest time the platform can claim to have observed it.

Use the following operator tools to inspect the evidence. Mapping commands take explicit canonical IDs and a supporting public URL. `link-fixture` can approve a particular regulation-score correction when `--approve-regulation-score` is explicitly supplied. Recheck the source with `--force` after review.

```bash
.venv/bin/python -m paco.feed_review issues --limit 10
.venv/bin/python -m paco.feed_review map-team --help
.venv/bin/python -m paco.feed_review map-player --help
.venv/bin/python -m paco.feed_review link-fixture --help
```

## Database interfaces

| Object | Intended use |
| --- | --- |
| `paco_feed.effective_fixtures` | One row per fixture, with the same 20 columns as the release’s match index. |
| `paco_feed.fixture_identity` | Home and away canonical team IDs for every fixture touched by ingestion. |
| `paco_feed.run`, `snapshot`, `observation` | Poll history, source documents and historical record versions. Join observations to runs using `run_id`, then to documents using `snapshot_id`. |
| `paco_feed.team_stats` | Latest accepted nonmissing measurement per fixture, team and stat, with side, value, capture time, source and snapshot ID. |
| `paco_feed.player_stats`, `lineups` | Provider player ID, optional canonical player ID, team, measurement or lineup role, source and capture time. Lineups select the most recent observed team sheet. |
| `paco_feed.observed_odds` | Historical 1X2 price labels, decimal prices and capture time by fixture and source. |
| `paco_feed.quarantine`, `fixture_review`, `mapping_audit` | Original disputed rows and operator-supported corrections or identity decisions. |

After a successful change, the worker calls `scripts/refresh-models --score-only` against the committed data. This settles observed outcomes and refreshes upcoming forecasts with the current model. A full model comparison becomes due after seven days with new observations. The worker stores the last successfully processed observation ID after the hook returns. Failed hooks remain pending for the next poll. The CPU-intensive model job has a separate lock. `--no-hook` leaves new records pending for the next ordinary cycle. Hook activity is visible in `runtime/feed.log` when running the website.

## Inaugural capture and verification

On 19 November 2026 the first live poll fetched 22 documents across all ten competitions. It accepted 5,182 provider observations covering 3,188 distinct fixtures. The latest team-stat view contained 10,590 measurements. The combined match catalog still had 34,878 distinct fixtures. Seven OpenFootball documents included 464 quarantined source rows. Of those, 301 still listed settled matches as upcoming and 163 had a different date or an ambiguous pairing. All seven Football-Data and eight xGTables fetches passed row validation. A second complete poll marked all 22 documents unchanged, with zero additional observations.

The private distribution includes `artifacts/feed/feed-2026-11-19.zip`. The installer restores it after creating the feed schema. Restore verifies the published archive digest and each document before reconciliation. It preserves the original capture times and skips URLs whose recorded state is at least as recent. A fresh, isolated PostgreSQL restore reproduced the same 22 documents, 5,182 accepted observations, 464 quarantined rows, 3,188 fixture projections, 10,590 latest team statistics and 34,878 catalog rows. Repeating the restore processed zero documents.

```bash
.venv/bin/python -m paco.feed_snapshot restore
PACO_TEST_DATABASE=1 .venv/bin/python -m unittest discover -s tests -p 'test_feed*.py' -v
```

In addition to parser and coverage checks, database tests exercise a repeated import, a malformed upstream document, a disputed score, the raw-document checksum and a stable-ID reschedule. Database tests run inside rolled-back transactions. For disaster recovery preserve the PostgreSQL database **and** the raw documents under `runtime/feed/raw/`. A database backup can reference captures made after the inaugural pack.
