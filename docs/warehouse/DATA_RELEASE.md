# Football prediction data release

**18 November 2026 · Private research snapshot**

The archive contains **34,878 fixtures in 105 editions across ten competitions**, including 32,978 completed matches and 1,900 scheduled fixtures. It starts in 2016/17 for nine competitions and 2021/22 for the UEFA Conference League. The ongoing season is 2026/27. The seven schema folders contain one UTF-8 CSV per table or view, with a header matching its database column names.

[Match index](../../runtime/release/audit/match_index.csv) · [Edition coverage](../../runtime/release/audit/edition_coverage.csv) · [Table inventory](../../runtime/release/audit/table_inventory.csv) · [Column coverage](../../runtime/release/audit/column_coverage.csv) · [Core dictionary](schema/football_core.md)

## How to read the football data

Start with the match index. Each line gives the fixture ID, competition, season, clubs, stage, date, venue where known, 90-minute score, contributing source families and evidence IDs. Filter by competition and season. For any score, join its evidence ID to `operations/evidence.csv` and then its document ID to `operations/raw_documents.csv` for the source URL, capture time and checksum.

A fixture can have several provider records or scheduling revisions. The index uses the fixture identity selected in the main capture and takes the later reviewed or reconciled regulation score when available. A blank regulation score means the available evidence did not establish a result under that definition. Some cup records still carry a reported final score in `match_data/scores.csv`.

| Competition | Editions | Fixtures | Accepted 90-minute scores | Scores agreeing across 2+ source families | Fixtures with lineup records | Fixtures with player shots |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Premier League | 11 | 4,180 | 3,900 | 3,900 | 3,800 | 380 |
| Serie A | 11 | 4,180 | 3,909 | 3,909 | 3,799 | 380 |
| Ligue 1 | 11 | 3,783 | 3,566 | 3,566 | 3,473 | 438 |
| La Liga | 11 | 4,180 | 3,919 | 3,919 | 3,751 | 516 |
| Bundesliga | 11 | 3,366 | 3,141 | 3,141 | 3,060 | 340 |
| Eredivisie | 11 | 3,292 | 3,093 | 3,048 | 2,981 | 0 |
| Primeira Liga | 11 | 3,366 | 3,156 | 3,120 | 2,980 | 0 |
| UEFA Champions League | 11 | 2,480 | 2,248 | 1,057 | 2,243 | 3 |
| UEFA Europa League | 11 | 3,613 | 3,168 | 570 | 3,385 | 0 |
| UEFA Conference League | 6 | 2,438 | 2,122 | 397 | 1,788 | 0 |

The archive has **32,222 accepted regulation scores**. Explicit source records account for 29,685. For another 2,537, every recorded goal occurred before minute 90 and the tally for each side exactly matched the provider’s reported final score. An eligible scoreless game also required an observed match event. Applying the same rule to 1,171 other fixtures with a separately stated regulation result produced zero disagreements. One additional reconstruction corroborated the official Ajax result. The match index labels how each score was established. For **26,627**, at least two source families agree. Related OpenFootball collections count as one family. Publishers can share upstream data. A separate spot check used a club, league or UEFA match report for one fixture in each competition. It supplied the previously missing explicit regulation result for Ajax against Manchester United in the 2017 Europa League final. [UEFA full-time team statistics](https://www.uefa.com/newsfiles/uefacup/2017/2019702_TS.pdf)

## What each schema contributes

| Schema | Tables | Contents in this release |
| --- | ---: | --- |
| Football core | 22 | 10 competitions, 11 seasons, 786 teams, 35,130 player identities, 1,832 manager identities and 736 ground labels, together with aliases, transfers, observed appointments and memberships. |
| Match data | 18 | Fixture versions and source IDs, stages and ties, period scores, lineups, 807,501 appearance records, officials, player and team statistics, availability updates and events. |
| Market data | 8 | Market and bookmaker definitions, research contracts, selections, 834,797 observed prices, outcomes and settlements. A contract can exist for a measured player or team statistic without a price. |
| Analytics | 13 | Selected source reports, team and player match facts, observed form, standings, the historical evaluation and its calibration. |
| Features | 7 | Versioned inputs and time cutoffs for match forecasts, including the evidence supporting each fixture snapshot and the 1,752 held-out cases. |
| Predictions | 5 | Stored forecasts, selection probabilities and distributions for the two benchmark runs. The publication log has a header and awaits a real release. |
| Operations | 15 | Source and rights records, ingest history, source evidence, coverage checks, quality issues, model versions and dataset releases. The deployment log awaits a real deployment. |

The original core SQL was unavailable. This release reconstructs all 22 tables and the team-season participation view. Every schema has its own view, for **88 tables, seven views and 13,998,732 base-table rows**. The view CSVs are saved query results and repeat some underlying facts.

## Coverage boundaries

- **Results.** 756 completed fixtures still lack an accepted 90-minute result. Extra time, shootouts, awarded outcomes and ambiguous source periods need separate treatment. The 272 unmatched source records remain available for reconciliation. Official stage-by-stage fixture totals across all editions still require independent certification.
- **Players.** There are match-level player-shot records for 2,057 fixtures. The current-season supplement includes 4,566 player, club and competition observations with reported appearances, minutes, goals, assists, shots and expected goals across eight competitions. These are season aggregates. Current-season matchday lineups and per-match player shots are missing. Records with uncertain historical identity retain the provider’s player ID.
- **People and grounds.** The 3,200 managerial spells describe observed matchday spans. Formal appointment start dates remain unfilled. Historical ground names can change or repeat across cities. Venue coordinates are unfilled. Provider-native person IDs and name-only identities can require further reconciliation.
- **Odds.** Bookmaker prices cover 24,689 fixtures. The snapshots distinguish source price labels, including closing prices. Exact intraday quote times are unavailable in this release.
- **Blanks.** Blank fields mean unknown or inapplicable. An observed zero is stored as zero. The column report gives populated and blank counts across all 753 base-table and view columns. The two operational logs and the current-publications view contain headers only.
- **Rights.** Public and commercial redistribution rights vary by source. The publisher records and rights notes are in `operations/source_policies.csv`. The source archive includes original downloaded data and ten factual transcriptions from official reports. Source URLs and checksums accompany the captures.

## Forecasts in the archive

The retrospective home/draw/away benchmark trained on earlier scores in a public July 2025 OpenFootball revision and replayed 1,752 scheduled fixtures in the 2025/26 Premier League, Serie A, Ligue 1, La Liga and Bundesliga. Club strength is absent from this baseline. The model uses each competition’s historical home/draw/away frequencies. The raw predictions, observed outcomes, sample counts, log loss and Brier scores are included.

A second model used the main November 2026 capture to estimate home/draw/away, over or under 2.5 goals, and both teams to score for 1,450 scheduled fixtures with known kickoff times. Those 4,350 forecasts were generated in shadow mode. The later official score checks and event-based reconciliations form two separate data releases. Historical training inputs and predictions retain the source evidence available to their own runs.

## Validation and import

The CSVs parse with their declared headers and row counts. The data were loaded into PostgreSQL 18 and checked against 88 primary keys, 228 foreign keys, 94 additional uniqueness constraints and 60 check constraints. Eighteen additional checks cover fixture identity, evidence timestamps, forecast cutoffs, required features, forecast subjects and probability totals. The source-file checks cover 566 downloaded documents and ten preserved official fact extracts.

To install, extract the main CSV archive, open a terminal in the folder containing `load.psql`, and direct it to a new, empty PostgreSQL database. The role needs permission to create schemas and tables. PostgreSQL 18 was used for verification.

```sh
psql --dbname=football_research --file=load.psql
```

The loader creates all seven schemas, loads the 88 table CSVs, installs the relationships and views, and advances identity sequences. A database transaction protects the import. The seven view CSVs are included for use outside PostgreSQL. Unpacking the optional source-evidence archive alongside the data restores the relative capture paths recorded in the document registry.
