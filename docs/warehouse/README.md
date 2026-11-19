# Database design for the football prediction platform

**Design and first CSV release · 18 November 2026**

The complete database has 88 tables, 688 base-table columns and seven views. The release guide lists the tables populated from football sources, the derived estimates and known gaps. [Data release](DATA_RELEASE.md)

The platform forecasts match results, goals, corners, shots, bookings and individual player shots across seven domestic leagues and three UEFA competitions. Its database must be able to answer two questions about every forecast. What evidence could the model have used when it made the prediction? What happened afterward under the exact rules of the forecasted market?

## What the archive covers

| Competition | First edition | Latest edition in this brief | Editions |
| --- | --- | --- | ---: |
| Premier League · England | 2016/17 | 2026/27, ongoing | 11 |
| Serie A · Italy | 2016/17 | 2026/27, ongoing | 11 |
| Ligue 1 · France | 2016/17 | 2026/27, ongoing | 11 |
| La Liga · Spain | 2016/17 | 2026/27, ongoing | 11 |
| Bundesliga · Germany | 2016/17 | 2026/27, ongoing | 11 |
| Eredivisie · Netherlands | 2016/17 | 2026/27, ongoing | 11 |
| Primeira Liga · Portugal | 2016/17 | 2026/27, ongoing | 11 |
| UEFA Champions League | 2016/17 | 2026/27, ongoing | 11 |
| UEFA Europa League | 2016/17 | 2026/27, ongoing | 11 |
| UEFA Conference League | 2021/22 | 2026/27, ongoing | 6 |
| **Total** | | | **105** |

The 105 editions are the coverage target. Ten are ongoing as of the design date. Register all eligible editions even when the coverage audit has yet to find a usable provider. Expand the register as future seasons open. Conference League seasons before 2021/22 never enter the denominator. Its former UEFA Europa Conference League name is an alias of the same competition. [UEFA first Conference League edition](https://www.uefa.com/uefaconferenceleague/history/seasons/2022/)

**Participation defines the historical population.** Include clubs, players, managers, match officials and stadiums through their involvement in a tracked edition, including a qualifying team whose domestic league falls outside the seven. Include promoted, relegated, transferred and retired participants. Preserve true birth, founding, opening and appointment dates even when they precede 2016. An appointment already active at the boundary can span into the archive. Store its actual start if known and distinguish an unknown start from the archive boundary. Use dated relationships for transfers, loans, caretaker spells, venue moves and renamings. The fixture carries its actual ground, including neutral grounds. Store future fixtures separately from completed observations through fixture status. At the 2016/17 boundary, and for newly promoted or qualifying teams, record short history explicitly. A rolling window with two observed matches carries a sample size of two and can fall back to a competition baseline.

**Stage assumption.** Include UEFA qualifying rounds, qualifying playoffs, historic groups, the league phase and knockouts. Include domestic playoffs officially belonging to a tracked edition and document how cross-division playoffs are classified by the governing competition. Scheduled legs, exceptional one-leg rounds, extra time, shootouts and awards are explicit. UEFA moved away from the away-goals rule from 2021/22 and introduced the league-phase format from 2024/25. Store rules by edition and stage. Each edition supplies its own denominator of fixtures. [UEFA away-goals decision](https://www.uefa.com/news/027d-17172d2190e2-03070c1a3001-1000--does-the-away-goals-rule-still-apply/) · [UEFA format explanation](https://www.uefa.com/uefachampionsleague/news/0268-12157d69ce2d-9f011c70f6fa-1000--new-format-for-champions-league-post-2024-everything-you-ne/)

## Six schema dictionaries

Every dictionary states what one row represents, why each table exists, and every column's name, PostgreSQL type, required/optional status, meaning and foreign-key target. The key and check sections specify uniqueness, allowed values, compound relationships and numerical bounds. The view at the end of each chapter shows how its tables are used together.

| Detailed dictionary | Tables | View | Design question |
| --- | ---: | --- | --- |
| [football_core](schema/football_core.md) | 22 | v_team_season_participation | Which people, clubs and grounds participated in each edition? |
| [match_data](schema/match_data.md) | 18 | v_score_periods | What happened in a particular fixture or tie, and who took part? |
| [market_data](schema/market_data.md) | 8 | v_quote_history | Which outcome was offered, under what rules, at which observed price? |
| [analytics](schema/analytics.md) | 13 | v_calibration | What do the verified observations tell us about a team, player or model? |
| [features](schema/features.md) | 7 | v_snapshot_values | Which inputs could a model use at one forecast cutoff? |
| [predictions](schema/predictions.md) | 5 | v_current_publications | Which model issued which distribution, and what did the visitor see? |
| [operations](schema/operations.md) | 15 | v_latest_coverage | Where did each fact come from, and can the pipeline reproduce it? |
| **Additional to football_core** | **66** | **6 views** | **519 table columns and 188 foreign keys, including composite consistency checks.** |

The [PostgreSQL reference SQL](schema/reference.sql) creates these six schemas in one transaction. It uses generated bigint keys, exact decimals for lines and probabilities, timestamp-with-time-zone for instants, and nullable columns for genuinely unknown facts. A blank source field remains unknown. A recorded zero is an observed value. Source snapshots are archived by checksum, so large HTML pages, PDFs and feed payloads can live outside the database.

## Core identity relationships

The owner requested a reconstruction of the missing core. The 22-table design and its view are now defined, populated and checked against the six interfaces below. [Core dictionary](schema/football_core.md) · [Core SQL](schema/football_core.sql)

| Expected core interface | Used by |
| --- | --- |
| teams.team_id | Fixture sides, lineups, observations, team markets and team form |
| players.player_id | Squad announcements, actual minutes, shot events, statistics, features and player markets |
| managers.manager_id | Manager attached to the matchday team sheet, checked against dated appointments |
| venues.venue_id | Scheduled and actual match grounds as known at each fixture revision |
| referees.referee_id | Matchday officials by role, including assistants and VAR officials |
| competition_seasons.competition_season_id | Scope register, stages, fixtures, standings, form and source coverage |

The six keys use bigint. Football core owns person, club and competition identities. Match data owns provider fixture IDs. Matchday team sheets establish who managed a particular side, and appointment records group dated observations. A formal appointment date requires a dated appointment source.

## One fixture across the whole database

Consider Juventus and Real Madrid in the 2016/17 Champions League final. Both clubs also belong to tracked domestic competitions. The final was played in Cardiff, Felix Brych was appointed in advance, and Real Madrid won 4–1. The appointment announcement and the final report make a useful distinction between a fact known before kickoff and a fact known afterward. This illustrates the design using human-readable official records. Bulk collection and training need a source permitting that use. [Referee appointment](https://www.uefa.com/news-media/news/0239-0f8e51f777ec-71e709eb4922-1000--referees-appointed-for-2017-uefa-club-competition-finals/) · [Match information](https://www.uefa.com/uefachampionsleague/match/2019641--juventus-vs-real-madrid/matchinfo/) · [UEFA terms, section 6.2](https://www.uefa.com/termsconditions/)

1. Resolve each club once in core. The fixture points to the 2016/17 Champions League edition, the final and the Cardiff venue. “Home” and “away” are designations that can coexist with a neutral venue.
2. Archive permitted source evidence with two times: when the specific information was publicly observable, if provable, and when our collector obtained it. The referee announcement can support a pre-match input. The final match report can support post-match scoring.
3. Build team form from eligible domestic and European appearances with their competition context preserved. Record which fixtures and reports supplied the values. Keep projected and confirmed lineups distinct.
4. Freeze one feature snapshot per cutoff. The individual player forecast includes the player's identity, expected minutes and shot rate. The final’s actual minutes and shots are labels or future history for later matches.
5. Give the regulation total-goals market a contract at 2.5 and two selections. A model can issue probabilities even if historical odds are missing. Any bookmaker benchmark needs an observed selection price, applicable rules and a sufficiently precise timestamp.
6. After the match, store five regulation goals as the realised total and settle over 2.5 as a win. An evaluation can now connect the original forecast, model, snapshot and outcome revision. A forecast generated today for a 2017 fixture is marked retrospective.

## Where the data comes from

| Target records | Collection route | What to verify before relying on it |
| --- | --- | --- |
| Club and player IDs, aliases, venues, historical names, manager spells | Use Wikidata entity IDs, qualifiers and references. Wikipedia season pages can identify candidates and club announcements can corroborate dates. Capture the revision ID, specific row or claim and the cited source. | Match people with the same name, distinguish clubs from reserve teams, cross-check temporary grounds and caretaker spells, and preserve uncertainty in date precision. Use Wikimedia's API or dumps with its access policy. [Wikidata data access](https://www.wikidata.org/wiki/Wikidata:Data_access) · [Wikipedia revisions API](https://www.mediawiki.org/wiki/API:Revisions) · [Wikimedia access policy](https://www.mediawiki.org/wiki/API:REST_API/Policies) |
| Domestic fixtures, regulation scores and some team statistics and odds | Read permitted structured files by country, division and season. Football-Data.co.uk lists the seven domestic countries and documents its fields. Football-data.org is another fixture source to evaluate. | Inspect each season's actual header, row count, gaps and terms. For Portugal, the publisher lists match statistics for 2017/18, while its 2016/17 listing advertises results and odds. Even adjacent seasons require separate checks. [Country file index](https://football-data.co.uk/data) · [Portugal archive](https://football-data.co.uk/portugalm.php) · [Field definitions](https://football-data.co.uk/notes.txt) · [Alternative API coverage](https://www.football-data.org/coverage) |
| UEFA fixtures, stages, legs and results | Evaluate the CC0 OpenFootball files and a feed that permits the intended use for gaps. The repository names all three UEFA competitions. UEFA's season archives are reference material for understanding official competition structure. | Check each competition, edition and round, especially qualifiers and the current season. UEFA's standard site terms prohibit systematic collection, automated scraping and using its content to train models. A bulk UEFA feed requires a separately permitted route. [OpenFootball archive](https://github.com/openfootball/champions-league) · [UEFA terms, section 6.2](https://www.uefa.com/termsconditions/) |
| Announced lineups, actual minutes, substitutions, shots and bookings | Compare permitted match feeds by competition and season. StatsBomb Open Data gives event and lineup files for selected editions and can be inspected for research coverage. A licensed event feed may fill a historic gap. | Check the actual competition list, match overlap, player IDs, completeness, disciplinary definitions and permitted uses. A final teamsheet alone cannot establish the earlier publication time of a starting XI. [StatsBomb Open Data](https://github.com/hudl/open-data) · [Competition catalogue](https://github.com/hudl/open-data/blob/master/data/competitions.json) |
| Opening prices, snapshots, closing prices and outcomes | Use permitted historical odds archives or capture live snapshots through an authorised feed. Bind each price to the bookmaker, line, selection and rule version. Derive settlements from verified football outcomes and the market rules. | Check historical depth per market. Full-time result odds provide no evidence for an individual player's shots price. Keep an undated historic quote out of time-sensitive comparisons. [Football-Data odds definitions](https://football-data.co.uk/notes.txt) |
| Analytical facts, feature snapshots, forecasts, evaluations and operating logs | Compute these internally from frozen inputs. Log data and model versions with each run. | Rebuild a sample and check input digests, row counts, sums and forecast chronology. Each derived number must lead back to the raw evidence or model that produced it. |

**Conflict example.** Two sources report different shot totals. Archive both versions and compare their definitions, including blocked attempts, extra time and later corrections. Add the discrepancy to operations.quality_issues. For a specific analytical build, analytics.report_inputs records the selected report, scope and reason. A correction produces a new result revision and analytical release. The earlier published forecast stays recoverable.

## Markets and the observations they require

| Forecast | Observations needed for scoring | Examples of model inputs before kickoff |
| --- | --- | --- |
| Home/draw/away, totals, both teams to score | Confirmed regulation scores for both sides. Qualification uses the separate tie decision. | Venue, opponent strength, attack/defence form, competition stage and first-leg state. |
| Team or match corners | Awarded corners by side and period under one definition. | Corners for/against, opponent patterns and home/away context. |
| Team shots and shots on target | Separate attempts and on-target measures. | Team attacking volume, opponent concessions, likely lineup and goalkeeper context where covered. |
| Bookings or booking points | Card type, recipient, period, second-yellow convention and policy on bench/staff cards. | Referee assignment and disciplinary history by team and competition. |
| Player shots or shots on target | Player identity, actual participation and minutes, player shot definition and the market's non-appearance rule. | Probability of starting, expected minutes, historical attempts per 90, position, team and opponent. |

The stat catalogue makes new metrics possible without a new column in every raw observation table. Give each metric a unit, version, period and aggregation method. Map a provider's native field to that definition explicitly. The analytics tables promote frequently used measures to named columns for readable SQL. Add a promoted metric when it has a stable definition and a repeated analytical use.

## Production integrity and tests

**Time has three meanings.** Effective time describes the football world. Evidence availability describes when the exact revision became knowable. Capture or computation time says when our system obtained or processed it. In a captured replay, earlier archival publication cannot bypass a late local capture. In a public reconstruction, a verified historical publication may be used and the output carries the reconstruction label. A modern page showing an old appointment does not establish what the page contained before a 2017 kickoff.

**Database responsibilities.** The reference enforces keys, subject and type constraints, snapshot/fixture and target/selection agreement, numerical ranges, and specific point-in-time and live-publication checks. It includes indexes for history, odds, cutoffs and serving. PostgreSQL 18.6 created the six schemas, 66 tables and six views in an isolated test database using six minimal core key tables. Synthetic tests exercised a fixture through publication and withdrawal and checked rejection of a pre-2021/22 Conference League edition, cross-edition fixture references, cross-market quotes, backdated evidence without support, post-cutoff inputs, wrong feature types and publishing a replay. Compatibility with the full physical core remains an integration check.

**Loader and service responsibilities.** Before accepting imports, validate source rights, source-row idempotency, team membership in the fixture, report family, correct stage/tie and participant identities. Reconcile revisions per source and scope before selecting analytical facts. Before training, validate that every constituent of the build belongs to its manifest and met the knowledge cutoff, including label availability for each fold. Seal manifests, input snapshots, forecasts and their children using a transaction and write roles restricted to the responsible service. A declarative foreign key only checks the existence of a referenced row.

**Publication responsibilities.** Lock the contract and channel during publication or withdrawal. Validate that all required features exist, probability bins are disjoint and complete, all required selections are present, and each distribution sums to one within the declared tolerance. Where the same score distribution produces several markets, verify they agree. Check the latest known kickoff for postponements or early starts. Give the API access to published outputs and approved comparison data. Load-test high-volume odds and events before choosing partitions. These release checks, access roles, retention policies, backup and restore drills form part of deployment.

## Build and backfill order

1. The release registers all 105 editions and exercises the six physical core interfaces. Its coverage files report observed fields and stages. Independent stage denominators remain open.
2. Backfill fixtures and scores across all ten competitions. Check stage-level fixture counts against independent evidence. Resolve duplicate IDs and record gaps explicitly. Store future fixtures in the ongoing season as scheduled.
3. Add identities and dated squad, manager and ground relationships for those fixtures. Backfill officials, announcements, appearances, team/player statistics and event detail where coverage supports them. Capture upcoming fixtures and permitted odds snapshots incrementally while historical backfill proceeds.
4. Freeze a first analytical release. Replay an older group-stage edition, an edition with the newer league phase, a two-leg tie and a domestic opponent that also played in Europe. Train and evaluate by time and competition before selecting markets for a public release.
5. Publish a verified pre-match forecast and score it from the next official result obtained through an eligible source. Exercise a postponement, a late lineup, a disputed stat and a withdrawal before opening the public service.
