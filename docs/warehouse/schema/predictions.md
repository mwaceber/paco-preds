# predictions

**Model output, revisions and public forecasts** · 5 tables and one view

The model run records how a result was computed. A forecast records the fixture, target and inputs. A publication event records when a particular audience could actually see it. These are separate because replaying a 2017 fixture today creates a historical simulation.

[Platform design and reading guide](../DATABASE_DESIGN.md)

## Football example

A scoreline model can produce a distribution from which full-time home/draw/away and over 2.5 probabilities are derived. Link each derived forecast to the common parent. Keep any overflow bins and document how much of a tail is ambiguous for a derived threshold.

## Table directory

- [inference_runs](#inference_runs) — One execution of a model on pinned inputs, including a replay or a failed live attempt.
- [forecasts](#forecasts) — One model's forecast for a contract, fixture and input snapshot.
- [selection_probabilities](#selection_probabilities) — One probability for one forecast selection and possible settlement result.
- [distribution_bins](#distribution_bins) — One bin in a count or joint home/away goals distribution.
- [publication_events](#publication_events) — One public release, replacement or withdrawal.

A required column must have a value. An optional column can be null. PostgreSQL generates each primary key. Composite constraints below each table protect relationships that share a fixture, edition, subject or version.

## inference_runs

One execution of a model on pinned inputs, including a replay or a failed live attempt.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `inference_id` | bigint identity | Yes | Primary key for this inference runs record. |
| `model_id` | bigint | Yes | FK → `operations.model_versions.model_id`. Immutable model artifact used. |
| `run_key` | text | Yes | Caller-supplied idempotency key for this execution attempt. |
| `mode` | text | Yes | live, retrospective or shadow. Retrospective outputs retain their actual creation times. |
| `started_at` | timestamptz | Yes | Actual invocation time. |
| `finished_at` | timestamptz | No | Completion time. |
| `status` | text | Yes | running, completed or failed. |
| `runtime_version` | text | Yes | Serving code or container digest. |
| `error_detail` | text | No | Failure reason when applicable. |

**Keys and checks**

- `UNIQUE (run_key)`
- `CHECK (mode IN ('live','retrospective','shadow') AND status IN ('running','completed','failed') AND (finished_at IS NULL OR finished_at >= started_at))`

## forecasts

One model's forecast for a contract, fixture and input snapshot. A revised lineup generates another forecast, preserving earlier editions.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `forecast_id` | bigint identity | Yes | Primary key for this forecasts record. |
| `inference_id` | bigint | Yes | FK → `predictions.inference_runs.inference_id`. Execution producing this output. |
| `fixture_id` | bigint | Yes | FK → `match_data.fixtures.fixture_id`. Target fixture. |
| `contract_id` | bigint | Yes | FK → `market_data.contracts.contract_id`. Target, subject, period, threshold and settlement semantics. |
| `snapshot_id` | bigint | Yes | FK → `features.snapshots.snapshot_id`. Exact inputs and cutoff. |
| `generated_at` | timestamptz | Yes | Actual calculation time. |
| `expected_value` | numeric | No | Expected count for a count target. |
| `variance` | numeric | No | Predicted count variance where available. |
| `output_kind` | text | Yes | categorical, count, scoreline or derived. |
| `parent_forecast_id` | bigint | No | FK → `predictions.forecasts.forecast_id`. Underlying distribution when deriving another market. |
| `method_note` | text | No | Versioned derivation, calibration or approximation used. |

**Keys and checks**

- `UNIQUE (inference_id, contract_id, snapshot_id)`
- `UNIQUE (forecast_id, contract_id)`
- `UNIQUE (forecast_id, fixture_id)`
- `CHECK (variance >= 0 AND output_kind IN ('categorical','count','scoreline','derived'))`
- `(snapshot_id, fixture_id)` references `features.snapshots(snapshot_id, fixture_id)`.
- `(contract_id, fixture_id)` references `market_data.contracts(contract_id, fixture_id)`.
- `(parent_forecast_id, fixture_id)` references `predictions.forecasts(forecast_id, fixture_id)`.

## selection_probabilities

One probability for one forecast selection and possible settlement result. Supports ordinary exclusive choices and pushes or split settlements.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `probability_id` | bigint identity | Yes | Primary key for this selection probabilities record. |
| `forecast_id` | bigint | Yes | FK → `predictions.forecasts.forecast_id`. Forecast header. |
| `contract_id` | bigint | Yes | FK → `market_data.contracts.contract_id`. Common market constraint. |
| `selection_id` | bigint | Yes | FK → `market_data.selections.selection_id`. Choice, e.g. over 2.5. |
| `result_code` | text | Yes | win, loss, push, half_win, half_loss or void. |
| `probability` | numeric | Yes | Probability from zero to one inclusive. |

**Keys and checks**

- `UNIQUE (forecast_id, selection_id, result_code)`
- `CHECK (probability BETWEEN 0 AND 1 AND result_code IN ('win','loss','push','half_win','half_loss','void'))`
- `(forecast_id, contract_id)` references `predictions.forecasts(forecast_id, contract_id)`.
- `(selection_id, contract_id)` references `market_data.selections(selection_id, contract_id)`.

## distribution_bins

One bin in a count or joint home/away goals distribution. Open upper bounds retain probability in the tail.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `bin_id` | bigint identity | Yes | Primary key for this distribution bins record. |
| `forecast_id` | bigint | Yes | FK → `predictions.forecasts.forecast_id`. Distribution owner. |
| `bin_key` | text | Yes | Stable label for this bin. |
| `lower_a` | integer | Yes | Inclusive lower count for total, player or home side. |
| `upper_a` | integer | No | Inclusive upper count on first axis, empty for an open tail. |
| `lower_b` | integer | No | Inclusive lower away count for a joint scoreline, empty for one dimension. |
| `upper_b` | integer | No | Inclusive upper away count, empty for a tail or a single-axis distribution. |
| `probability` | numeric | Yes | Probability mass inside this bin. |

**Keys and checks**

- `UNIQUE (forecast_id, bin_key)`
- `CHECK (lower_a >= 0 AND upper_a >= lower_a AND lower_b >= 0 AND upper_b >= lower_b AND (lower_b IS NOT NULL OR upper_b IS NULL) AND probability BETWEEN 0 AND 1)`

## publication_events

One public release, replacement or withdrawal. The website and API can reconstruct the exact forecast visible at any time.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `publication_id` | bigint identity | Yes | Primary key for this publication events record. |
| `forecast_id` | bigint | Yes | FK → `predictions.forecasts.forecast_id`. Issued or withdrawn forecast. |
| `contract_id` | bigint | Yes | FK → `market_data.contracts.contract_id`. Contract served by this publication. |
| `channel` | text | Yes | Shared public channel or other named release stream. |
| `action` | text | Yes | publish or withdraw. |
| `occurred_at` | timestamptz | Yes | Actual effective publication or withdrawal instant. |
| `reason` | text | No | Release rationale, correction or withdrawal explanation. |

**Keys and checks**

- `UNIQUE (contract_id, channel, occurred_at)`
- `CHECK (action IN ('publish','withdraw'))`
- `(forecast_id, contract_id)` references `predictions.forecasts(forecast_id, contract_id)`.

## View · v_current_publications

Latest active release per contract and channel as of now. To reconstruct a past screen, apply the time cutoff inside the inner query before selecting the latest event.

```sql
SELECT contract_id, channel, forecast_id, occurred_at
FROM (
    SELECT DISTINCT ON (contract_id, channel) contract_id, channel, forecast_id, occurred_at, action
    FROM predictions.publication_events
    WHERE occurred_at <= CURRENT_TIMESTAMP
    ORDER BY contract_id, channel, occurred_at DESC
) latest
WHERE action = 'publish'
```

## Rules for the writer and publisher

Validate a complete output in one transaction before publication. For each selection its mutually exclusive settlement states sum to one, including push or void when the model includes them. For ordinary 1X2, the three win probabilities also sum to one. Disjoint count bins must cover their support, including tail mass, with sum one within 0.000001. The serving role reads published live rows. A withdrawal targets the currently visible forecast for its channel and contract. Retain old releases to reconstruct what a visitor saw.
