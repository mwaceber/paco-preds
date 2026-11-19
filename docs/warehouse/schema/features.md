# features

**Point-in-time model inputs and training examples** · 7 tables and one view

A feature definition is a recipe; a feature value is the result of applying it to one subject at one time. The feature set fixes the formulas and their input order. A training example pairs that immutable snapshot with a later outcome under an explicit historical split.

[Platform design and reading guide](../DATABASE_DESIGN.md)

## Football example

Build one day-before snapshot with the probable lineup. When the official XI becomes public, create a separate snapshot. Both can describe the same player and fixture. In a replay, an injury article edited the next morning contributes only if a qualifying earlier revision supports the specific claim.

## Table directory

- [definitions](#definitions) — One version of an individual model input.
- [feature_sets](#feature_sets) — One version of the ordered input contract expected by a model.
- [set_members](#set_members) — One feature's place and requirement in an input contract.
- [snapshots](#snapshots) — One immutable set of inputs for a match and optional team/player, at a precise forecast cutoff.
- [feature_values](#feature_values) — One feature value or explicit missing reason in a snapshot.
- [input_evidence](#input_evidence) — One raw evidence item actually used in a snapshot.
- [training_examples](#training_examples) — One snapshot paired with a versioned observed outcome in one frozen supervised dataset.

A required column must have a value. An optional column can be null. PostgreSQL generates each primary key. Composite constraints below each table protect relationships that share a fixture, edition, subject or version.

## definitions

One version of an individual model input. A change to its formula, unit or missing-data policy creates a new version.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `feature_id` | bigint identity | Yes | Primary key for this definitions record. |
| `feature_code` | text | Yes | Stable name, e.g. away_rest_days or expected_player_minutes. |
| `version_no` | integer | Yes | Formula version. |
| `description` | text | Yes | Football meaning, numerator, denominator and transformation. |
| `value_type` | text | Yes | numeric, categorical or boolean. |
| `unit` | text | Yes | Goals per 90, days, probability, category or other unit. |
| `definition_uri` | text | Yes | Version-controlled formula, dependencies and cutoff policy. |
| `missing_policy` | text | Yes | Training-time handling and whether a missing indicator is required. |

**Keys and checks**

- `UNIQUE (feature_code, version_no)`
- `CHECK (value_type IN ('numeric','categorical','boolean') AND version_no > 0)`

## feature_sets

One version of the ordered input contract expected by a model.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `feature_set_id` | bigint identity | Yes | Primary key for this feature sets record. |
| `set_code` | text | Yes | Human-readable bundle name. |
| `version_no` | integer | Yes | Input-contract version. |
| `subject_kind` | text | Yes | Fixture, team or player for which rows are constructed. |
| `transform_version` | text | Yes | Exact feature-generation code revision. |

**Keys and checks**

- `UNIQUE (set_code, version_no)`
- `CHECK (subject_kind IN ('match','team','player') AND version_no > 0)`

## set_members

One feature's place and requirement in an input contract.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `member_id` | bigint identity | Yes | Primary key for this set members record. |
| `feature_set_id` | bigint | Yes | FK → `features.feature_sets.feature_set_id`. Input bundle. |
| `feature_id` | bigint | Yes | FK → `features.definitions.feature_id`. Exact feature formula and type. |
| `ordinal` | integer | Yes | Stable model-column order. |
| `required` | boolean | Yes | Whether a usable value is mandatory for inference. |

**Keys and checks**

- `UNIQUE (feature_set_id, feature_id)`
- `UNIQUE (feature_set_id, ordinal)`
- `CHECK (ordinal > 0)`

## snapshots

One immutable set of inputs for a match and optional team/player, at a precise forecast cutoff. It pins the fixture version and analytical history.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `snapshot_id` | bigint identity | Yes | Primary key for this snapshots record. |
| `fixture_id` | bigint | Yes | FK → `match_data.fixtures.fixture_id`. Target fixture. |
| `fixture_version_id` | bigint | Yes | FK → `match_data.fixture_versions.fixture_version_id`. Schedule and sides visible to this run. |
| `feature_set_id` | bigint | Yes | FK → `features.feature_sets.feature_set_id`. Input contract. |
| `build_id` | bigint | Yes | FK → `analytics.builds.build_id`. Frozen analysis, dataset and knowledge mode. |
| `team_id` | bigint | No | FK → `football_core.teams.team_id`. Subject club for team or player snapshots. |
| `player_id` | bigint | No | FK → `football_core.players.player_id`. Individual for a player snapshot. |
| `cutoff_at` | timestamptz | Yes | Latest permitted instant of knowledge. |
| `horizon_code` | text | Yes | Definition such as day_before or confirmed_lineups. |
| `computed_at` | timestamptz | Yes | When the snapshot was physically built. |
| `input_digest` | text | Yes | SHA-256 of ordered input values, source revisions and inference assumptions. |

**Keys and checks**

- `UNIQUE NULLS NOT DISTINCT (fixture_id, feature_set_id, build_id, team_id, player_id, cutoff_at, horizon_code)`
- `UNIQUE (snapshot_id, feature_set_id)`
- `UNIQUE (snapshot_id, fixture_id)`
- `CHECK (input_digest ~ '^[0-9a-f]{64}$')`
- `(fixture_version_id, fixture_id)` references `match_data.fixture_versions(fixture_version_id, fixture_id)`.

## feature_values

One feature value or explicit missing reason in a snapshot. The two composite links enforce bundle membership.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `value_id` | bigint identity | Yes | Primary key for this feature values record. |
| `snapshot_id` | bigint | Yes | FK → `features.snapshots.snapshot_id`. Frozen input row. |
| `feature_set_id` | bigint | Yes | FK → `features.feature_sets.feature_set_id`. Set shared by snapshot and feature. |
| `feature_id` | bigint | Yes | FK → `features.definitions.feature_id`. Feature being supplied. |
| `numeric_value` | numeric | No | Numeric input. |
| `category_value` | text | No | Categorical input. |
| `bool_value` | boolean | No | Boolean input. |
| `missing_reason` | text | No | Missing source, too little history, unknown lineup or another reason. |

**Keys and checks**

- `UNIQUE (snapshot_id, feature_id)`
- `CHECK (num_nonnulls(numeric_value, category_value, bool_value, missing_reason) = 1)`
- `(snapshot_id, feature_set_id)` references `features.snapshots(snapshot_id, feature_set_id)`.
- `(feature_set_id, feature_id)` references `features.set_members(feature_set_id, feature_id)`.

## input_evidence

One raw evidence item actually used in a snapshot. Includes evidenced core relationships and lineup announcements as well as match statistics.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `input_id` | bigint identity | Yes | Primary key for this input evidence record. |
| `snapshot_id` | bigint | Yes | FK → `features.snapshots.snapshot_id`. Input set that used this evidence. |
| `evidence_id` | bigint | Yes | FK → `operations.evidence.evidence_id`. Exact source record or group, with publication and capture provenance. |
| `use_role` | text | Yes | Example roles include historical form, membership, announced lineup and fixture schedule. |

**Keys and checks**

- `UNIQUE (snapshot_id, evidence_id, use_role)`

## training_examples

One snapshot paired with a versioned observed outcome in one frozen supervised dataset.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `example_id` | bigint identity | Yes | Primary key for this training examples record. |
| `dataset_id` | bigint | Yes | FK → `operations.dataset_releases.dataset_id`. Dataset release freezing the feature and target pairing. |
| `fixture_id` | bigint | Yes | FK → `match_data.fixtures.fixture_id`. Shared fixture for both sides of this example. |
| `snapshot_id` | bigint | Yes | FK → `features.snapshots.snapshot_id`. Inputs restricted to the forecast cutoff. |
| `contract_id` | bigint | Yes | FK → `market_data.contracts.contract_id`. Exact target and subject. |
| `outcome_id` | bigint | Yes | FK → `market_data.outcomes.outcome_id`. Frozen result revision used as the label. |
| `fold_key` | text | Yes | Time-block identifier in this release. |
| `split_role` | text | Yes | train, validation or test for the specified fold. |

**Keys and checks**

- `UNIQUE (dataset_id, snapshot_id, contract_id, fold_key)`
- `CHECK (split_role IN ('train','validation','test'))`
- `(snapshot_id, fixture_id)` references `features.snapshots(snapshot_id, fixture_id)`.
- `(contract_id, fixture_id)` references `market_data.contracts(contract_id, fixture_id)`.
- `(outcome_id, contract_id)` references `market_data.outcomes(outcome_id, contract_id)`.

## View · v_snapshot_values

One named, typed feature per fixture snapshot, including an explicit missing reason.

```sql
SELECT s.snapshot_id, s.fixture_id, s.team_id, s.player_id, s.cutoff_at, d.feature_code, d.version_no,
       v.numeric_value, v.category_value, v.bool_value, v.missing_reason
FROM features.feature_values v
JOIN features.snapshots s USING (snapshot_id, feature_set_id)
JOIN features.definitions d USING (feature_id)
```

## Rules for the writer and publisher

Check all dependencies, including core assertions, against the cutoff. In captured replay use local capture time as well as evidence availability. In public reconstruction require evidence for the exact revision’s historical availability. Validate typed values, required fields, model-set compatibility and completeness before sealing. For training, admit final labels only when available by that fold’s training cutoff. Evaluate separately on later fixtures and keep all horizons for a fixture together within a split.
