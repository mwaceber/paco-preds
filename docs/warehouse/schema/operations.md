# operations

**Sources, evidence, releases and model operations** · 15 tables and one view

This schema records how an item became trustworthy enough to use. Follow an individual input back through its evidence locator, raw document, collection attempt and source policy. The same chain works for a Wikipedia revision, a CSV row or a licensed API response.

[Platform design and reading guide](../DATABASE_DESIGN.md)

## Football example

If two feeds give a player different shot totals, retain both captures and open a quality issue. The analytical release records which report won and why. A later correction creates a new release; earlier features and forecasts still resolve to the data used at the time.

## Table directory

- [data_sources](#data_sources) — One publisher or feed.
- [source_policies](#source_policies) — One dated collection and reuse decision for a source.
- [ingestion_runs](#ingestion_runs) — One attempt to fetch or parse a bounded slice.
- [raw_documents](#raw_documents) — One capture of a downloaded file, response or permitted page revision.
- [evidence](#evidence) — One attributable record or coherent group of fields inside an archived document.
- [coverage_audits](#coverage_audits) — One assessment of a data family in a competition edition, including entirely missing coverage.
- [quality_issues](#quality_issues) — One anomaly or conflicting source claim.
- [dataset_releases](#dataset_releases) — One frozen data release used for analysis, features or training.
- [dataset_documents](#dataset_documents) — One raw capture included in a data release.
- [training_runs](#training_runs) — One fit attempt, including failed candidates.
- [model_versions](#model_versions) — One immutable fitted model or explicit baseline.
- [deployment_events](#deployment_events) — One activation, rollback or retirement in a named model-serving slot.
- [service_metrics](#service_metrics) — One measured operational signal over a time window.
- [core_assertions](#core_assertions) — One sourced field or dated relationship on a core record.
- [tracked_editions](#tracked_editions) — One in-scope competition edition.

A required column must have a value. An optional column can be null. PostgreSQL generates each primary key. Composite constraints below each table protect relationships that share a fixture, edition, subject or version.

## data_sources

One publisher or feed. Keep the organisation that supplied the data identifiable when other sites repeat the same figure.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `source_id` | bigint identity | Yes | Primary key for this data sources record. |
| `source_code` | text | Yes | Stable short key, e.g. football_data_uk. |
| `display_name` | text | Yes | Publisher or feed name shown in provenance. |
| `base_url` | text | Yes | Official entry point for the feed or archive. |
| `access_method` | text | Yes | Supported route such as download, API, permitted HTML or manual verification. |

**Keys and checks**

- `UNIQUE (source_code)`

## source_policies

One dated collection and reuse decision for a source. A research import and a public display can require different rights.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `policy_id` | bigint identity | Yes | Primary key for this source policies record. |
| `source_id` | bigint | Yes | FK → `operations.data_sources.source_id`. Publisher governed by this decision. |
| `reviewed_at` | timestamptz | Yes | When the access and usage terms were checked. |
| `terms_url` | text | Yes | Terms, permission record or licence reference. |
| `collection_scope` | text | Yes | Allowed routes, fields, competitions and operational limits. |
| `redistribution_scope` | text | Yes | Permitted publication and attribution, including unresolved rights. |
| `expires_at` | timestamptz | No | Review or permission expiry when applicable. |

**Keys and checks**

- `UNIQUE (source_id, reviewed_at)`
- `UNIQUE (policy_id, source_id)`

## ingestion_runs

One attempt to fetch or parse a bounded slice. Separate attempts allow an interrupted backfill to resume.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `ingest_id` | bigint identity | Yes | Primary key for this ingestion runs record. |
| `source_id` | bigint | Yes | FK → `operations.data_sources.source_id`. Source being collected. |
| `policy_id` | bigint | Yes | FK → `operations.source_policies.policy_id`. Policy used for this attempt. |
| `job_key` | text | Yes | Logical job and scope, shared across retries. |
| `attempt` | integer | Yes | Positive attempt number for this job. |
| `parser_version` | text | Yes | Exact adapter or parser release. |
| `started_at` | timestamptz | Yes | Actual start time. |
| `finished_at` | timestamptz | No | Completion time, including failed attempts. |
| `status` | text | Yes | queued, running, succeeded, partial or failed. |
| `checkpoint` | jsonb | No | Last completed page, cursor or file. |
| `error_detail` | text | No | Diagnostic for a failed or partial attempt. |

**Keys and checks**

- `UNIQUE (source_id, job_key, attempt)`
- `UNIQUE (ingest_id, source_id)`
- `CHECK (attempt > 0 AND (finished_at IS NULL OR finished_at >= started_at))`
- `CHECK (status IN ('queued','running','succeeded','partial','failed'))`
- `(policy_id, source_id)` references `operations.source_policies(policy_id, source_id)`.

## raw_documents

One capture of a downloaded file, response or permitted page revision. Content-addressed storage can reuse the bytes across captures.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `document_id` | bigint identity | Yes | Primary key for this raw documents record. |
| `ingest_id` | bigint | Yes | FK → `operations.ingestion_runs.ingest_id`. Fetch attempt that recorded this capture. |
| `source_id` | bigint | Yes | FK → `operations.data_sources.source_id`. Publisher, checked against the fetch attempt. |
| `source_url` | text | Yes | Exact resource with credentials removed. |
| `retrieved_at` | timestamptz | Yes | When our collector first obtained these bytes in this capture. |
| `published_at` | timestamptz | No | Publisher's timestamp for this exact revision when verified. |
| `upstream_revision` | text | No | Revision ID, version, ETag or release identifier. |
| `http_status` | integer | No | Response status if the transport was HTTP. |
| `sha256` | text | Yes | Lowercase SHA-256 of the archived payload. |
| `storage_uri` | text | Yes | Location of the immutable bytes in local or object storage. |
| `media_type` | text | Yes | CSV, JSON, HTML, PDF or another identified format. |

**Keys and checks**

- `UNIQUE (ingest_id, source_url, sha256)`
- `CHECK (sha256 ~ '^[0-9a-f]{64}$')`
- `(ingest_id, source_id)` references `operations.ingestion_runs(ingest_id, source_id)`.

## evidence

One attributable record or coherent group of fields inside an archived document. Canonical football observations point here.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `evidence_id` | bigint identity | Yes | Primary key for this evidence record. |
| `document_id` | bigint | Yes | FK → `operations.raw_documents.document_id`. Capture containing the evidence. |
| `record_locator` | text | Yes | CSV row key, page section and revision, JSON path or event ID. |
| `available_at` | timestamptz | Yes | Earliest supported time this exact information was observable for the stated replay mode. |
| `time_basis` | text | Yes | captured, verified_publication or unknown. Unknown uses capture time conservatively. |
| `mapping_version` | text | Yes | Adapter and field-mapping version used to interpret the record. |

**Keys and checks**

- `UNIQUE (document_id, record_locator, mapping_version)`
- `CHECK (time_basis IN ('captured','verified_publication','unknown'))`

## coverage_audits

One assessment of a data family in a competition edition, including entirely missing coverage.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `audit_id` | bigint identity | Yes | Primary key for this coverage audits record. |
| `edition_id` | bigint | Yes | FK → `football_core.competition_seasons.competition_season_id`. Competition and season being audited. |
| `source_id` | bigint | Yes | FK → `operations.data_sources.source_id`. Candidate or verified provider. |
| `family` | text | Yes | Field or group, e.g. regulation goals, player shots, dated starting XI or opening odds. |
| `stage_scope` | text | Yes | All, qualifiers, league phase, playoff or a finer documented scope. |
| `assessed_at` | timestamptz | Yes | Time of this audit snapshot. |
| `expected_units` | integer | No | Count of eligible fixtures, teams or appearances when independently known. |
| `observed_units` | integer | No | Count actually found with this field. |
| `unit` | text | Yes | Denominator definition allowing the counts to be interpreted. |
| `coverage_status` | text | Yes | untested, verified, partial, unavailable or future. |
| `evidence_id` | bigint | No | FK → `operations.evidence.evidence_id`. Archive or sample supporting the assessment. |
| `notes` | text | No | Missing seasons, definition changes, restrictions or unresolved discrepancies. |

**Keys and checks**

- `UNIQUE (edition_id, source_id, family, stage_scope, assessed_at)`
- `CHECK (coverage_status IN ('untested','verified','partial','unavailable','future'))`
- `CHECK (expected_units >= 0 AND observed_units >= 0 AND observed_units <= expected_units)`

## quality_issues

One anomaly or conflicting source claim. Preserve the decision and evidence used to resolve it.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `issue_id` | bigint identity | Yes | Primary key for this quality issues record. |
| `rule_code` | text | Yes | Check that raised the issue, such as duplicate fixture or disagreement on cards. |
| `scope_key` | text | Yes | Context identifying the affected object or import. |
| `evidence_id` | bigint | Yes | FK → `operations.evidence.evidence_id`. Primary evidence. |
| `conflicting_evidence_id` | bigint | No | FK → `operations.evidence.evidence_id`. Other source or revision in a dispute. |
| `severity` | text | Yes | info, warning or error. |
| `opened_at` | timestamptz | Yes | Detection time. |
| `resolved_at` | timestamptz | No | Resolution time. |
| `resolution` | text | No | Chosen interpretation, rationale and action. |

**Keys and checks**

- `CHECK (resolved_at IS NULL OR (resolved_at >= opened_at AND resolution IS NOT NULL))`

## dataset_releases

One frozen data release used for analysis, features or training. The manifest names selected evidence and canonical row versions.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `dataset_id` | bigint identity | Yes | Primary key for this dataset releases record. |
| `release_key` | text | Yes | Unique, human-readable release name. |
| `created_at` | timestamptz | Yes | Time release was sealed. |
| `manifest_uri` | text | Yes | Immutable manifest of accepted row IDs, source precedence, coverage and schema versions. |
| `manifest_sha256` | text | Yes | Checksum of the full manifest. |
| `selection_version` | text | Yes | Version of reconciliation and conflict-selection rules. |

**Keys and checks**

- `UNIQUE (release_key)`
- `CHECK (manifest_sha256 ~ '^[0-9a-f]{64}$')`

## dataset_documents

One raw capture included in a data release. Enables reverse lookup from a corrected file to impacted releases.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `member_id` | bigint identity | Yes | Primary key for this dataset documents record. |
| `dataset_id` | bigint | Yes | FK → `operations.dataset_releases.dataset_id`. Frozen release. |
| `document_id` | bigint | Yes | FK → `operations.raw_documents.document_id`. Exact source capture included. |

**Keys and checks**

- `UNIQUE (dataset_id, document_id)`

## training_runs

One fit attempt, including failed candidates. Its split plan and metadata support reproduction.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `training_run_id` | bigint identity | Yes | Primary key for this training runs record. |
| `dataset_id` | bigint | Yes | FK → `operations.dataset_releases.dataset_id`. Immutable training data release. |
| `feature_set_id` | bigint | Yes | FK → `features.feature_sets.feature_set_id`. Versioned input schema. |
| `target_code` | text | Yes | Versioned target definition or market definition code and version. |
| `code_revision` | text | Yes | Commit or verified code digest. |
| `environment_uri` | text | Yes | Immutable dependency lock or image digest reference. |
| `parameters` | jsonb | Yes | Hyperparameters, preprocessing and training configuration. |
| `random_seed` | integer | No | Seed where training is stochastic. |
| `split_manifest_uri` | text | Yes | Frozen time folds, feature snapshot IDs, outcome IDs and label-availability cutoffs. |
| `train_cutoff` | timestamptz | Yes | Maximum permitted knowledge time for this fit. |
| `started_at` | timestamptz | Yes | Run start time. |
| `finished_at` | timestamptz | No | Completion time. |
| `status` | text | Yes | running, completed or failed. |

**Keys and checks**

- `CHECK (status IN ('running','completed','failed') AND (finished_at IS NULL OR finished_at >= started_at))`

## model_versions

One immutable fitted model or explicit baseline. Many model versions can come from a training run.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `model_id` | bigint identity | Yes | Primary key for this model versions record. |
| `training_run_id` | bigint | Yes | FK → `operations.training_runs.training_run_id`. Run that produced the artifact. |
| `model_name` | text | Yes | Stable model family name. |
| `version_tag` | text | Yes | Version within the family. |
| `artifact_uri` | text | Yes | Location of weights or executable baseline. |
| `artifact_sha256` | text | Yes | Digest checked by the prediction worker. |
| `registered_at` | timestamptz | Yes | Registry insertion time. |

**Keys and checks**

- `UNIQUE (model_name, version_tag)`
- `CHECK (artifact_sha256 ~ '^[0-9a-f]{64}$')`

## deployment_events

One activation, rollback or retirement in a named model-serving slot. Replay the event history to reconstruct the active model.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `deployment_id` | bigint identity | Yes | Primary key for this deployment events record. |
| `slot` | text | Yes | Serving scope, such as production regulation-goals. |
| `effective_at` | timestamptz | Yes | When the change took effect. |
| `model_id` | bigint | No | FK → `operations.model_versions.model_id`. Newly active version, empty for retirement. |
| `action` | text | Yes | activate, rollback or retire. |
| `reason` | text | Yes | Evidence or operational reason for this transition. |
| `actor` | text | Yes | Operator or service identity. |

**Keys and checks**

- `UNIQUE (slot, effective_at)`
- `CHECK ((action IN ('activate','rollback') AND model_id IS NOT NULL) OR (action='retire' AND model_id IS NULL))`

## service_metrics

One measured operational signal over a time window. Supports detection of stale fixtures, odds lag, API failures and model drift.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `sample_id` | bigint identity | Yes | Primary key for this service metrics record. |
| `component` | text | Yes | Importer, model service, API or data-quality job. |
| `metric_code` | text | Yes | Versioned metric, e.g. data_lag_seconds. |
| `scope_key` | text | Yes | Competition, provider, model slot or environment. |
| `window_start` | timestamptz | Yes | Inclusive interval start. |
| `window_end` | timestamptz | Yes | Exclusive interval end. |
| `value` | numeric | Yes | Measured value in the unit defined by metric_code. |
| `sample_count` | integer | Yes | Size of the supporting sample. |

**Keys and checks**

- `UNIQUE (component, metric_code, scope_key, window_start, window_end)`
- `CHECK (window_end > window_start AND sample_count >= 0)`

## core_assertions

One sourced field or dated relationship on a core record. Supports field-level attribution where a club, stadium, player or manager record combines several sources.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `assertion_id` | bigint identity | Yes | Primary key for this core assertions record. |
| `core_relation` | text | Yes | Allowlisted relation in the approved core catalogue. |
| `core_row_key` | jsonb | Yes | Exact primary-key tuple in that relation. Resolve and verify using the core catalogue at import. |
| `field_code` | text | Yes | Attribute or relationship being asserted. |
| `asserted_value` | jsonb | Yes | Normalised field value or dated membership endpoints. |
| `valid_from` | date | No | Earliest effective date evidenced, when the source gives one. |
| `valid_until` | date | No | Exclusive end of effective period where known. |
| `evidence_id` | bigint | Yes | FK → `operations.evidence.evidence_id`. Archived source locator and supported knowledge time. |
| `decision` | text | Yes | accepted, disputed, rejected or superseded for this revision. |

**Keys and checks**

- `UNIQUE (core_relation, core_row_key, field_code, evidence_id)`
- `CHECK (valid_until >= valid_from AND decision IN ('accepted','disputed','rejected','superseded'))`

## tracked_editions

One in-scope competition edition. This is the denominator for coverage reporting even before a source has supplied a single row.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `scope_id` | bigint identity | Yes | Primary key for this tracked editions record. |
| `edition_id` | bigint | Yes | FK → `football_core.competition_seasons.competition_season_id`. Core edition for one of the ten competitions and one eligible season. |
| `competition_code` | text | Yes | Internal scope key PL, SA, L1, LL, BL, ED, PT, UCL, UEL or UECL, reconciled to the official core competition. |
| `window_start_year` | integer | Yes | Starting year of the season label, including qualifiers owned by that edition. |
| `coverage_start_stage` | text | Yes | Earliest stage in scope, including qualifying rounds where applicable. |
| `edition_state` | text | Yes | planned, ongoing, completed or curtailed. |
| `remarks` | text | No | Document exceptions such as a curtailed season or unusual tournament structure. |

**Keys and checks**

- `UNIQUE (edition_id)`
- `UNIQUE (competition_code, window_start_year)`
- `CHECK (competition_code IN ('PL','SA','L1','LL','BL','ED','PT','UCL','UEL','UECL'))`
- `CHECK (window_start_year >= CASE WHEN competition_code='UECL' THEN 2021 ELSE 2016 END AND edition_state IN ('planned','ongoing','completed','curtailed'))`

## View · v_latest_coverage

Most recent assessment for each provider, edition, stage and field. Join this to the full list of editions to identify entirely unaudited combinations.

```sql
SELECT DISTINCT ON (edition_id, source_id, family, stage_scope)
       edition_id, source_id, family, stage_scope, assessed_at, coverage_status,
       expected_units, observed_units, unit, evidence_id, notes
FROM operations.coverage_audits
ORDER BY edition_id, source_id, family, stage_scope, assessed_at DESC
```

## Rules for the writer and publisher

Seal manifests and model artifacts by checksum. Give the loader write access only to ingestion areas, transformation workers their own write roles, and the public API read access through approved views. Keep job attempts resumable, monitor missing fields and ingestion lag, and test backup restoration. Validate core_assertions keys against the real core catalogue on ingestion because each assertion can refer to a different core table.
