# analytics

**Analytical facts, form and evaluation** · 13 tables and one view

An analytical build freezes both the dataset and an as-of time. It resolves revisions before producing facts. Team and player records have different grains; join on the stated keys and aggregate player observations before adding team totals.

[Platform design and reading guide](../DATABASE_DESIGN.md)

## Football example

To compare Feyenoord’s domestic form with its European workload, compute a competition-specific window and another over tracked competitions. Keep the number of observed matches and the minutes underlying each player rate. A missed domestic cup fixture can still make “days since last observed match” differ from true rest.

## Table directory

- [builds](#builds) — One reproducible analytical build for a data release and a knowledge cutoff.
- [team_match_facts](#team_match_facts) — One side's performance for one fixture in a build.
- [player_match_facts](#player_match_facts) — One player's regulation performance in a fixture in a build, including known bench non-appearances where covered.
- [standings](#standings) — One team's standing within one edition, stage and group at a build cutoff.
- [form_windows](#form_windows) — One versioned definition of the historical sample behind a rolling metric.
- [team_form](#team_form) — One team's rolling metric in a build, under a specific window and optional edition restriction.
- [player_form](#player_form) — One player's rolling measure, including the minutes that support a per-90 shot estimate.
- [evaluation_runs](#evaluation_runs) — One frozen backtest or monitoring evaluation.
- [evaluation_metrics](#evaluation_metrics) — One scored metric for one model and a fully specified cohort.
- [calibration_bins](#calibration_bins) — One probability band for one model and cohort.
- [fixture_inputs](#fixture_inputs) — One accepted schedule revision per fixture per analytical build.
- [report_inputs](#report_inputs) — One winning report for an explicitly defined unit in a build.
- [scored_selections](#scored_selections) — One evaluated selection linked to its actual forecast and settlement.

A required column must have a value. An optional column can be null. PostgreSQL generates each primary key. Composite constraints below each table protect relationships that share a fixture, edition, subject or version.

## builds

One reproducible analytical build for a data release and a knowledge cutoff. Earlier snapshots retain the historical source selection.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `build_id` | bigint identity | Yes | Primary key for this builds record. |
| `dataset_id` | bigint | Yes | FK → `operations.dataset_releases.dataset_id`. Frozen inputs and precedence rules. |
| `as_of` | timestamptz | Yes | Latest permitted source-knowledge instant in this build. |
| `knowledge_mode` | text | Yes | captured_replay or public_reconstruction. Use the same mode throughout a comparison. |
| `transform_version` | text | Yes | Version of analytical SQL and metric definitions. |
| `built_at` | timestamptz | Yes | Actual computation time, which may be years after as_of. |

**Keys and checks**

- `UNIQUE (dataset_id, as_of, knowledge_mode, transform_version)`
- `CHECK (knowledge_mode IN ('captured_replay','public_reconstruction'))`

## team_match_facts

One side's performance for one fixture in a build. Compare home/away performance without multiplying totals by squad size.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `fact_id` | bigint identity | Yes | Primary key for this team match facts record. |
| `build_id` | bigint | Yes | FK → `analytics.builds.build_id`. Analytical release and knowledge cutoff. |
| `fixture_id` | bigint | Yes | FK → `match_data.fixtures.fixture_id`. Observed fixture. |
| `team_id` | bigint | Yes | FK → `football_core.teams.team_id`. Side measured. |
| `opponent_id` | bigint | Yes | FK → `football_core.teams.team_id`. Other side. |
| `side` | text | Yes | home or away by fixture designation. |
| `goals_for` | smallint | No | Confirmed regulation goals scored. |
| `goals_against` | smallint | No | Confirmed regulation goals conceded. |
| `shots_for` | smallint | No | Comparable regulation attempts. |
| `shots_on_target` | smallint | No | Comparable on-target attempts. |
| `corners` | smallint | No | Awarded corners under the selected definition. |
| `yellows` | smallint | No | Yellow cards under the documented convention. |
| `reds` | smallint | No | Red cards under the documented convention. |
| `xg` | numeric | No | Expected goals under a named model in the release manifest. |

**Keys and checks**

- `UNIQUE (build_id, fixture_id, team_id)`
- `UNIQUE (build_id, fixture_id, side)`
- `CHECK (team_id <> opponent_id AND side IN ('home','away'))`

## player_match_facts

One player's regulation performance in a fixture in a build, including known bench non-appearances where covered.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `fact_id` | bigint identity | Yes | Primary key for this player match facts record. |
| `build_id` | bigint | Yes | FK → `analytics.builds.build_id`. Analytical release and cutoff. |
| `fixture_id` | bigint | Yes | FK → `match_data.fixtures.fixture_id`. Observed fixture. |
| `player_id` | bigint | Yes | FK → `football_core.players.player_id`. Player appearing in the report. |
| `team_id` | bigint | Yes | FK → `football_core.teams.team_id`. Club represented on that date. |
| `started` | boolean | No | Known starter indicator. |
| `minutes` | numeric | No | Minutes under the declared convention. |
| `shots` | smallint | No | All shot attempts under the selected definition. |
| `shots_on_target` | smallint | No | Subset of attempts on target. |
| `goals` | smallint | No | Goals credited. |
| `xg` | numeric | No | Sum of shot quality estimates if the source supports it. |

**Keys and checks**

- `UNIQUE (build_id, fixture_id, player_id)`
- `(build_id, fixture_id, team_id)` references `analytics.team_match_facts(build_id, fixture_id, team_id)`.

## standings

One team's standing within one edition, stage and group at a build cutoff. Retain officially reported or documented computed tie-breaks.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `standings_id` | bigint identity | Yes | Primary key for this standings record. |
| `build_id` | bigint | Yes | FK → `analytics.builds.build_id`. Knowledge instant and release. |
| `edition_id` | bigint | Yes | FK → `football_core.competition_seasons.competition_season_id`. Competition edition. |
| `stage_code` | text | Yes | Domestic season, historical group or UEFA league phase. |
| `pool_key` | text | Yes | Group key or all. |
| `team_id` | bigint | Yes | FK → `football_core.teams.team_id`. Team ranked. |
| `rank` | integer | No | Official or computed placing if determinable. |
| `played` | integer | Yes | Confirmed matches counted. |
| `wins` | integer | Yes | Wins in scope. |
| `draws` | integer | Yes | Draws in scope. |
| `losses` | integer | Yes | Losses in scope. |
| `goals_for` | integer | Yes | Goals scored in these fixtures. |
| `goals_against` | integer | Yes | Goals conceded. |
| `adjustment_points` | numeric | Yes | Signed official adjustment to earned points. |
| `points` | numeric | Yes | Total after applicable points rules and deductions. |
| `evidence_id` | bigint | No | FK → `operations.evidence.evidence_id`. Official table or adjustment where used. |

**Keys and checks**

- `UNIQUE (build_id, edition_id, stage_code, pool_key, team_id)`
- `CHECK (played = wins+draws+losses AND least(wins,draws,losses,goals_for,goals_against) >= 0 AND rank > 0)`

## form_windows

One versioned definition of the historical sample behind a rolling metric. Makes “last five” reproducible.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `window_id` | bigint identity | Yes | Primary key for this form windows record. |
| `window_key` | text | Yes | Stable name, e.g. last_five_all_tracked. |
| `version_no` | integer | Yes | Version of the filters and weights. |
| `definition` | jsonb | Yes | Match count or days, competition scope, venue filter, recency weights and treatment of missing coverage. |

**Keys and checks**

- `UNIQUE (window_key, version_no)`

## team_form

One team's rolling metric in a build, under a specific window and optional edition restriction.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `form_id` | bigint identity | Yes | Primary key for this team form record. |
| `build_id` | bigint | Yes | FK → `analytics.builds.build_id`. Known results at this cutoff. |
| `team_id` | bigint | Yes | FK → `football_core.teams.team_id`. Team being summarised. |
| `window_id` | bigint | Yes | FK → `analytics.form_windows.window_id`. Sampling and aggregation rule. |
| `edition_id` | bigint | No | FK → `football_core.competition_seasons.competition_season_id`. Edition for a restricted window, empty for cross-edition windows. |
| `metric_code` | text | Yes | Versioned measure such as mean_shots_for or days_since_last_observed_match. |
| `value` | numeric | No | Aggregate when enough observations exist. |
| `sample_count` | integer | Yes | Contributing fixtures with a usable observation. |
| `coverage_status` | text | Yes | complete, partial or unknown for the declared scope. |

**Keys and checks**

- `UNIQUE NULLS NOT DISTINCT (build_id, team_id, window_id, edition_id, metric_code)`
- `CHECK (sample_count >= 0)`

## player_form

One player's rolling measure, including the minutes that support a per-90 shot estimate.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `form_id` | bigint identity | Yes | Primary key for this player form record. |
| `build_id` | bigint | Yes | FK → `analytics.builds.build_id`. Knowledge cutoff and release. |
| `player_id` | bigint | Yes | FK → `football_core.players.player_id`. Player being summarised. |
| `window_id` | bigint | Yes | FK → `analytics.form_windows.window_id`. Window and team/competition filtering policy. |
| `edition_id` | bigint | No | FK → `football_core.competition_seasons.competition_season_id`. Optional specific competition edition. |
| `metric_code` | text | Yes | Versioned measure, e.g. shots_per_90 or start_frequency. |
| `value` | numeric | No | Estimate when the denominator is adequate. |
| `sample_count` | integer | Yes | Number of covered appearances or squad observations. |
| `minutes_observed` | numeric | No | Actual denominator for per-90 measures. |
| `coverage_status` | text | Yes | complete, partial or unknown for this window. |

**Keys and checks**

- `UNIQUE NULLS NOT DISTINCT (build_id, player_id, window_id, edition_id, metric_code)`
- `CHECK (sample_count >= 0 AND minutes_observed >= 0)`

## evaluation_runs

One frozen backtest or monitoring evaluation. Models and benchmarks use the same eligible out-of-time fixtures.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `evaluation_id` | bigint identity | Yes | Primary key for this evaluation runs record. |
| `dataset_id` | bigint | Yes | FK → `operations.dataset_releases.dataset_id`. Source and label release. |
| `evaluation_key` | text | Yes | Stable report or experiment identifier. |
| `protocol_version` | text | Yes | Version of split, settlement, scoring and sampling protocol. |
| `forecast_manifest_uri` | text | Yes | Immutable manifest of issued/replayed forecast IDs, forecast times, outcome revisions, exclusions and fold membership. |
| `evaluated_at` | timestamptz | Yes | Actual scoring time. |
| `period_start` | timestamptz | Yes | Inclusive evaluation period start. |
| `period_end` | timestamptz | Yes | Exclusive evaluation period end. |

**Keys and checks**

- `UNIQUE (evaluation_key)`
- `CHECK (period_end > period_start)`

## evaluation_metrics

One scored metric for one model and a fully specified cohort.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `metric_id` | bigint identity | Yes | Primary key for this evaluation metrics record. |
| `evaluation_id` | bigint | Yes | FK → `analytics.evaluation_runs.evaluation_id`. Evaluation protocol and frozen cohort. |
| `model_id` | bigint | Yes | FK → `operations.model_versions.model_id`. Evaluated model or registered benchmark. |
| `cohort_key` | text | Yes | Manifest-defined market, competition, horizon, fold and coverage group. |
| `metric_code` | text | Yes | Brier, log_loss, count_MAE or another defined metric. |
| `value` | numeric | No | Metric value when defined. |
| `sample_count` | integer | Yes | Number of comparable scored predictions. |
| `excluded_count` | integer | Yes | Unscorable cases under the protocol, including voids as defined. |

**Keys and checks**

- `UNIQUE (evaluation_id, model_id, cohort_key, metric_code)`
- `CHECK (sample_count >= 0 AND excluded_count >= 0)`

## calibration_bins

One probability band for one model and cohort. Shows whether 60% forecasts occur about six times in ten.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `bin_id` | bigint identity | Yes | Primary key for this calibration bins record. |
| `evaluation_id` | bigint | Yes | FK → `analytics.evaluation_runs.evaluation_id`. Evaluation protocol. |
| `model_id` | bigint | Yes | FK → `operations.model_versions.model_id`. Forecast model. |
| `cohort_key` | text | Yes | Scored target and population. |
| `lower_bound` | numeric | Yes | Inclusive lower bound. |
| `upper_bound` | numeric | Yes | Exclusive upper bound except the last band includes 1. |
| `sample_count` | integer | Yes | Predictions in the band. |
| `event_count` | integer | Yes | Positive outcomes under the protocol. |
| `mean_probability` | numeric | No | Mean forecast in this band; empty if the band has no cases. |

**Keys and checks**

- `UNIQUE (evaluation_id, model_id, cohort_key, lower_bound)`
- `CHECK (0 <= lower_bound AND lower_bound < upper_bound AND upper_bound <= 1 AND event_count BETWEEN 0 AND sample_count AND mean_probability BETWEEN 0 AND 1)`

## fixture_inputs

One accepted schedule revision per fixture per analytical build. This freezes both sides and kickoff before historical joins.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `fixture_input_id` | bigint identity | Yes | Primary key for this fixture inputs record. |
| `build_id` | bigint | Yes | FK → `analytics.builds.build_id`. Selection policy, source release and cutoff. |
| `fixture_id` | bigint | Yes | FK → `match_data.fixtures.fixture_id`. Stable identity. |
| `fixture_version_id` | bigint | Yes | FK → `match_data.fixture_versions.fixture_version_id`. Exact revision selected. |

**Keys and checks**

- `UNIQUE (build_id, fixture_id)`
- `(fixture_version_id, fixture_id)` references `match_data.fixture_versions(fixture_version_id, fixture_id)`.

## report_inputs

One winning report for an explicitly defined unit in a build. Granular units let one source supply corners and another supply cards without double-counting.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `report_input_id` | bigint identity | Yes | Primary key for this report inputs record. |
| `build_id` | bigint | Yes | FK → `analytics.builds.build_id`. Release and reconciliation policy. |
| `fixture_id` | bigint | Yes | FK → `match_data.fixtures.fixture_id`. Match whose facts are being selected. |
| `unit_key` | text | Yes | Canonical selection key including family, team/player, metric and period, or a documented complete family bundle. |
| `report_id` | bigint | Yes | FK → `match_data.match_reports.report_id`. Selected version providing the unit. |
| `selection_reason` | text | Yes | Primary provider, verified override or fallback with explanation. |

**Keys and checks**

- `UNIQUE (build_id, fixture_id, unit_key)`
- `(build_id, fixture_id)` references `analytics.fixture_inputs(build_id, fixture_id)`.
- `(report_id, fixture_id)` references `match_data.match_reports(report_id, fixture_id)`.

## scored_selections

One evaluated selection linked to its actual forecast and settlement. Aggregate reports can be audited down to the fixture.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `score_id` | bigint identity | Yes | Primary key for this scored selections record. |
| `evaluation_id` | bigint | Yes | FK → `analytics.evaluation_runs.evaluation_id`. Frozen evaluation protocol. |
| `forecast_id` | bigint | Yes | FK → `predictions.forecasts.forecast_id`. Forecast being assessed. |
| `contract_id` | bigint | Yes | FK → `market_data.contracts.contract_id`. Common target. |
| `selection_id` | bigint | Yes | FK → `market_data.selections.selection_id`. Choice being scored. |
| `outcome_id` | bigint | Yes | FK → `market_data.outcomes.outcome_id`. Versioned observed result. |
| `scoring_status` | text | Yes | scored, void or excluded under this evaluation protocol. |
| `metric_components` | jsonb | Yes | Elementary losses or exclusion reason for aggregation. |

**Keys and checks**

- `UNIQUE (evaluation_id, forecast_id, selection_id)`
- `CHECK (scoring_status IN ('scored','void','excluded'))`
- `(forecast_id, contract_id)` references `predictions.forecasts(forecast_id, contract_id)`.
- `(selection_id, contract_id)` references `market_data.selections(selection_id, contract_id)`.
- `(outcome_id, selection_id)` references `market_data.settlements(outcome_id, selection_id)`.

## View · v_calibration

One observed rate by evaluation, model, cohort and probability band. Empty bins produce a missing rate.

```sql
SELECT evaluation_id, model_id, cohort_key, lower_bound, upper_bound,
       sample_count, mean_probability, event_count::numeric / NULLIF(sample_count, 0) AS observed_rate
FROM analytics.calibration_bins
```

## Rules for the writer and publisher

Select only eligible report and fixture versions in a repeatable transaction, persist the winning inputs, then compute facts. The manifest specifies the source precedence and exactly what each unit_key covers. Scope-aware materialisation deduplicates partial reports. Competition ranking rules, disciplinary adjustments and tied standings must be edition-specific. Preserve null where a source did not measure a statistic.
