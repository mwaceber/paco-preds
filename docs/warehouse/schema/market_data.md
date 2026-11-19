# market_data

**Market definitions, historical prices and settlement** · 8 tables and one view

This schema gives each question an exact meaning even when odds are unavailable. A market definition describes a generic rule, a contract binds it to a match and subject, and selections enumerate the possible choices. Quotes and results attach to that common identity.

[Platform design and reading guide](../DATABASE_DESIGN.md)

## Football example

For over 2.5 regulation goals, create one totals contract at line 2.5 with over and under selections. A 2–1 regulation score gives a numerical outcome of 3 and a win for over. An operator that includes extra time needs a different definition. For an integer or quarter line, retain the push or half-result prescribed by that rule.

## Table directory

- [bookmakers](#bookmakers) — One price-setting bookmaker or exchange.
- [market_definitions](#market_definitions) — One version of a forecasting and settlement rule.
- [contracts](#contracts) — One forecastable market on a fixture for a specific subject and threshold.
- [selections](#selections) — One possible choice on a contract.
- [quote_snapshots](#quote_snapshots) — One bookmaker's market state at one source observation.
- [quotes](#quotes) — One price for one selection and price side in a single coherent snapshot.
- [outcomes](#outcomes) — One revision of the realised value for a contract.
- [settlements](#settlements) — One selection's interpretation of an outcome, including pushes, split Asian lines and voids.

A required column must have a value. An optional column can be null. PostgreSQL generates each primary key. Composite constraints below each table protect relationships that share a fixture, edition, subject or version.

## bookmakers

One price-setting bookmaker or exchange. Several data suppliers can carry its prices.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `bookmaker_id` | bigint identity | Yes | Primary key for this bookmakers record. |
| `bookmaker_code` | text | Yes | Stable internal key. |
| `display_name` | text | Yes | Name for attribution. |
| `operator_type` | text | Yes | Bookmaker or exchange. |

**Keys and checks**

- `UNIQUE (bookmaker_code)`

## market_definitions

One version of a forecasting and settlement rule. An operator whose rules differ gets a separate definition.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `definition_id` | bigint identity | Yes | Primary key for this market definitions record. |
| `market_code` | text | Yes | E.g. result_1x2, total_goals, btts, team_corners, total_bookings or player_shots. |
| `version_no` | integer | Yes | Increment when any settlement meaning changes. |
| `subject_kind` | text | Yes | match, team or player. |
| `period_code` | text | Yes | Regulation including stoppage, a half, extra time or qualification as defined. |
| `stat_id` | bigint | No | FK → `match_data.stat_definitions.stat_id`. Versioned count used for this market where applicable. |
| `outcome_spec` | jsonb | Yes | Allowed selections, line requirements, mutually exclusive groups and allowed line increments. |
| `settlement_rule` | text | Yes | How to handle scores, second yellows, refunds, non-appearance, abandonment and corrections. |
| `rules_uri` | text | No | Official terms or internal version-controlled specification. |

**Keys and checks**

- `UNIQUE (market_code, version_no)`
- `CHECK (subject_kind IN ('match','team','player') AND version_no > 0)`

## contracts

One forecastable market on a fixture for a specific subject and threshold. Can exist before a bookmaker offers prices.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `contract_id` | bigint identity | Yes | Primary key for this contracts record. |
| `fixture_id` | bigint | Yes | FK → `match_data.fixtures.fixture_id`. Match being forecast. |
| `definition_id` | bigint | Yes | FK → `market_data.market_definitions.definition_id`. Semantics and period. |
| `team_id` | bigint | No | FK → `football_core.teams.team_id`. Team subject, or represented side for a player. |
| `player_id` | bigint | No | FK → `football_core.players.player_id`. Player subject for individual markets. |
| `line_value` | numeric | No | Exact threshold such as 1.5, 2.25 or 9.5. |

**Keys and checks**

- `UNIQUE NULLS NOT DISTINCT (fixture_id, definition_id, team_id, player_id, line_value)`
- `UNIQUE (contract_id, fixture_id)`

## selections

One possible choice on a contract. A home/draw/away market has three rows; a totals market commonly has over and under.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `selection_id` | bigint identity | Yes | Primary key for this selections record. |
| `contract_id` | bigint | Yes | FK → `market_data.contracts.contract_id`. Parent market instance. |
| `selection_code` | text | Yes | Stable outcome token such as home, draw, away, yes, no, over or under. |
| `display_label` | text | Yes | Human-readable label for the API. |

**Keys and checks**

- `UNIQUE (contract_id, selection_code)`
- `UNIQUE (selection_id, contract_id)`

## quote_snapshots

One bookmaker's market state at one source observation. Grouping all selections identifies a coherent price set.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `quote_snapshot_id` | bigint identity | Yes | Primary key for this quote snapshots record. |
| `contract_id` | bigint | Yes | FK → `market_data.contracts.contract_id`. Market being priced. |
| `bookmaker_id` | bigint | Yes | FK → `market_data.bookmakers.bookmaker_id`. Price setter. |
| `evidence_id` | bigint | Yes | FK → `operations.evidence.evidence_id`. Source capture used to recover the prices. |
| `quote_time` | timestamptz | No | Exact upstream time for this quote only when supported by evidence. |
| `timing_label` | text | Yes | opening, closing, pre_close, live or unspecified as defined by the feed. |
| `market_state` | text | Yes | Open, suspended or closed. |
| `is_complete` | boolean | Yes | Whether all selections in this price set were captured together. |

**Keys and checks**

- `UNIQUE (contract_id, bookmaker_id, evidence_id)`
- `UNIQUE (quote_snapshot_id, contract_id)`

## quotes

One price for one selection and price side in a single coherent snapshot.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `quote_id` | bigint identity | Yes | Primary key for this quotes record. |
| `quote_snapshot_id` | bigint | Yes | FK → `market_data.quote_snapshots.quote_snapshot_id`. Market book at the observation time. |
| `contract_id` | bigint | Yes | FK → `market_data.contracts.contract_id`. Common contract enforced on snapshot and selection. |
| `selection_id` | bigint | Yes | FK → `market_data.selections.selection_id`. Priced outcome. |
| `price_side` | text | Yes | back, lay or offered. |
| `decimal_odds` | numeric | No | Decimal price inclusive of returned stake; a suspended quote may lack a price. |
| `available_size` | numeric | No | Available exchange liquidity if reported. |
| `currency_code` | text | No | Currency of available size. |

**Keys and checks**

- `UNIQUE (quote_snapshot_id, selection_id, price_side)`
- `CHECK (decimal_odds > 1 AND available_size >= 0)`
- `(quote_snapshot_id, contract_id)` references `market_data.quote_snapshots(quote_snapshot_id, contract_id)`.
- `(selection_id, contract_id)` references `market_data.selections(selection_id, contract_id)`.

## outcomes

One revision of the realised value for a contract. This is the supervised-learning label and is also used to settle each selection.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `outcome_id` | bigint identity | Yes | Primary key for this outcomes record. |
| `contract_id` | bigint | Yes | FK → `market_data.contracts.contract_id`. Forecast target with its rules locked in. |
| `fixture_id` | bigint | Yes | FK → `match_data.fixtures.fixture_id`. Fixture shared with the contract and optional result report. |
| `report_id` | bigint | No | FK → `match_data.match_reports.report_id`. Chosen score, statistics or appearance report. |
| `evidence_id` | bigint | Yes | FK → `operations.evidence.evidence_id`. Provenance, including manually evidenced official decisions. |
| `revision` | integer | Yes | Increasing version within the contract. |
| `value_numeric` | numeric | No | Realised count such as two player shots. |
| `value_code` | text | No | Categorical result such as draw or a void reason. |
| `status` | text | Yes | provisional, final, void or corrected. |
| `available_at` | timestamptz | Yes | Earliest supported availability of the label and every required input. |

**Keys and checks**

- `UNIQUE (contract_id, revision)`
- `UNIQUE (outcome_id, contract_id)`
- `CHECK (revision > 0 AND status IN ('provisional','final','void','corrected'))`
- `CHECK (num_nonnulls(value_numeric, value_code) > 0 OR status='void')`
- `(contract_id, fixture_id)` references `market_data.contracts(contract_id, fixture_id)`.
- `(report_id, fixture_id)` references `match_data.match_reports(report_id, fixture_id)`.

## settlements

One selection's interpretation of an outcome, including pushes, split Asian lines and voids.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `settlement_id` | bigint identity | Yes | Primary key for this settlements record. |
| `outcome_id` | bigint | Yes | FK → `market_data.outcomes.outcome_id`. Realised observation and revision. |
| `contract_id` | bigint | Yes | FK → `market_data.contracts.contract_id`. Enforces a common target. |
| `selection_id` | bigint | Yes | FK → `market_data.selections.selection_id`. Outcome choice being assessed. |
| `result_code` | text | Yes | win, loss, push, half_win, half_loss or void. |
| `settled_at` | timestamptz | Yes | When the settlement calculation completed. |

**Keys and checks**

- `UNIQUE (outcome_id, selection_id)`
- `CHECK (result_code IN ('win','loss','push','half_win','half_loss','void'))`
- `(outcome_id, contract_id)` references `market_data.outcomes(outcome_id, contract_id)`.
- `(selection_id, contract_id)` references `market_data.selections(selection_id, contract_id)`.

## View · v_quote_history

One observed selection price with supplier, bookmaker, period semantics and both observation clocks. Filter by the replay policy before computing a benchmark.

```sql
SELECT c.fixture_id, c.definition_id, q.contract_id, q.selection_id, s.selection_code,
       b.bookmaker_id, b.quote_snapshot_id, d.source_id, b.quote_time, e.available_at,
       d.retrieved_at, b.timing_label, b.market_state, b.is_complete, q.price_side, q.decimal_odds
FROM market_data.quotes q
JOIN market_data.quote_snapshots b USING (quote_snapshot_id, contract_id)
JOIN market_data.selections s USING (selection_id, contract_id)
JOIN market_data.contracts c USING (contract_id)
JOIN operations.evidence e USING (evidence_id)
JOIN operations.raw_documents d USING (document_id)
```

## Rules for the writer and publisher

Validate subject kind, allowed selection set, permitted thresholds and active players against the definition. A missing quote time stays missing. An undated end-of-season CSV with closing odds cannot substantiate a price available the day before kickoff. Use complete, same-book, same-time price sets for margin-adjusted benchmarks. Reconcile revised same-time quotes using source revisions and their availability.
