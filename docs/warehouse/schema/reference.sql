-- Football Intelligence & Prediction Platform | PostgreSQL 15+ reference design.

-- Run after football_core.sql in a new database. For a populated installation, use the CSV archive loader.

-- See DATABASE_DESIGN.md for scope, source evidence, application invariants and validation.

BEGIN;

CREATE SCHEMA operations;

CREATE SCHEMA match_data;

CREATE SCHEMA market_data;

CREATE SCHEMA analytics;

CREATE SCHEMA features;

CREATE SCHEMA predictions;

-- One publisher or feed. Keep the organisation that supplied the data identifiable when other sites repeat the same figure.
CREATE TABLE operations.data_sources (
    source_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_code text NOT NULL,
    display_name text NOT NULL,
    base_url text NOT NULL,
    access_method text NOT NULL,
    UNIQUE (source_code)
);

-- One dated collection and reuse decision for a source. A research import and a public display can require different rights.
CREATE TABLE operations.source_policies (
    policy_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_id bigint NOT NULL,
    reviewed_at timestamptz NOT NULL,
    terms_url text NOT NULL,
    collection_scope text NOT NULL,
    redistribution_scope text NOT NULL,
    expires_at timestamptz,
    UNIQUE (source_id, reviewed_at),
    UNIQUE (policy_id, source_id)
);

-- One attempt to fetch or parse a bounded slice. Separate attempts allow an interrupted backfill to resume.
CREATE TABLE operations.ingestion_runs (
    ingest_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_id bigint NOT NULL,
    policy_id bigint NOT NULL,
    job_key text NOT NULL,
    attempt integer NOT NULL,
    parser_version text NOT NULL,
    started_at timestamptz NOT NULL,
    finished_at timestamptz,
    status text NOT NULL,
    checkpoint jsonb,
    error_detail text,
    UNIQUE (source_id, job_key, attempt),
    UNIQUE (ingest_id, source_id),
    CHECK (attempt > 0 AND (finished_at IS NULL OR finished_at >= started_at)),
    CHECK (status IN ('queued','running','succeeded','partial','failed'))
);

-- One capture of a downloaded file, response or permitted page revision. Content-addressed storage can reuse the bytes across captures.
CREATE TABLE operations.raw_documents (
    document_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ingest_id bigint NOT NULL,
    source_id bigint NOT NULL,
    source_url text NOT NULL,
    retrieved_at timestamptz NOT NULL,
    published_at timestamptz,
    upstream_revision text,
    http_status integer,
    sha256 text NOT NULL,
    storage_uri text NOT NULL,
    media_type text NOT NULL,
    UNIQUE (ingest_id, source_url, sha256),
    CHECK (sha256 ~ '^[0-9a-f]{64}$')
);

-- One attributable record or coherent group of fields inside an archived document. Canonical football observations point here.
CREATE TABLE operations.evidence (
    evidence_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    document_id bigint NOT NULL,
    record_locator text NOT NULL,
    available_at timestamptz NOT NULL,
    time_basis text NOT NULL,
    mapping_version text NOT NULL,
    UNIQUE (document_id, record_locator, mapping_version),
    CHECK (time_basis IN ('captured','verified_publication','unknown'))
);

-- One assessment of a data family in a competition edition, including entirely missing coverage.
CREATE TABLE operations.coverage_audits (
    audit_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    edition_id bigint NOT NULL,
    source_id bigint NOT NULL,
    family text NOT NULL,
    stage_scope text NOT NULL,
    assessed_at timestamptz NOT NULL,
    expected_units integer,
    observed_units integer,
    unit text NOT NULL,
    coverage_status text NOT NULL,
    evidence_id bigint,
    notes text,
    UNIQUE (edition_id, source_id, family, stage_scope, assessed_at),
    CHECK (coverage_status IN ('untested','verified','partial','unavailable','future')),
    CHECK (expected_units >= 0 AND observed_units >= 0 AND observed_units <= expected_units)
);

-- One anomaly or conflicting source claim. Preserve the decision and evidence used to resolve it.
CREATE TABLE operations.quality_issues (
    issue_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    rule_code text NOT NULL,
    scope_key text NOT NULL,
    evidence_id bigint NOT NULL,
    conflicting_evidence_id bigint,
    severity text NOT NULL,
    opened_at timestamptz NOT NULL,
    resolved_at timestamptz,
    resolution text,
    CHECK (resolved_at IS NULL OR (resolved_at >= opened_at AND resolution IS NOT NULL))
);

-- One frozen data release used for analysis, features or training. The manifest names selected evidence and canonical row versions.
CREATE TABLE operations.dataset_releases (
    dataset_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    release_key text NOT NULL,
    created_at timestamptz NOT NULL,
    manifest_uri text NOT NULL,
    manifest_sha256 text NOT NULL,
    selection_version text NOT NULL,
    UNIQUE (release_key),
    CHECK (manifest_sha256 ~ '^[0-9a-f]{64}$')
);

-- One raw capture included in a data release. Enables reverse lookup from a corrected file to impacted releases.
CREATE TABLE operations.dataset_documents (
    member_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dataset_id bigint NOT NULL,
    document_id bigint NOT NULL,
    UNIQUE (dataset_id, document_id)
);

-- One fit attempt, including failed candidates. Its split plan and metadata support reproduction.
CREATE TABLE operations.training_runs (
    training_run_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dataset_id bigint NOT NULL,
    feature_set_id bigint NOT NULL,
    target_code text NOT NULL,
    code_revision text NOT NULL,
    environment_uri text NOT NULL,
    parameters jsonb NOT NULL,
    random_seed integer,
    split_manifest_uri text NOT NULL,
    train_cutoff timestamptz NOT NULL,
    started_at timestamptz NOT NULL,
    finished_at timestamptz,
    status text NOT NULL,
    CHECK (status IN ('running','completed','failed') AND (finished_at IS NULL OR finished_at >= started_at))
);

-- One immutable fitted model or explicit baseline. Many model versions can come from a training run.
CREATE TABLE operations.model_versions (
    model_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    training_run_id bigint NOT NULL,
    model_name text NOT NULL,
    version_tag text NOT NULL,
    artifact_uri text NOT NULL,
    artifact_sha256 text NOT NULL,
    registered_at timestamptz NOT NULL,
    UNIQUE (model_name, version_tag),
    CHECK (artifact_sha256 ~ '^[0-9a-f]{64}$')
);

-- One activation, rollback or retirement in a named model-serving slot. Replay the event history to reconstruct the active model.
CREATE TABLE operations.deployment_events (
    deployment_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    slot text NOT NULL,
    effective_at timestamptz NOT NULL,
    model_id bigint,
    action text NOT NULL,
    reason text NOT NULL,
    actor text NOT NULL,
    UNIQUE (slot, effective_at),
    CHECK ((action IN ('activate','rollback') AND model_id IS NOT NULL) OR (action='retire' AND model_id IS NULL))
);

-- One measured operational signal over a time window. Supports detection of stale fixtures, odds lag, API failures and model drift.
CREATE TABLE operations.service_metrics (
    sample_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    component text NOT NULL,
    metric_code text NOT NULL,
    scope_key text NOT NULL,
    window_start timestamptz NOT NULL,
    window_end timestamptz NOT NULL,
    value numeric NOT NULL,
    sample_count integer NOT NULL,
    UNIQUE (component, metric_code, scope_key, window_start, window_end),
    CHECK (window_end > window_start AND sample_count >= 0)
);

-- One sourced field or dated relationship on a core record. Supports field-level attribution where a club, stadium, player or manager record combines several sources.
CREATE TABLE operations.core_assertions (
    assertion_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    core_relation text NOT NULL,
    core_row_key jsonb NOT NULL,
    field_code text NOT NULL,
    asserted_value jsonb NOT NULL,
    valid_from date,
    valid_until date,
    evidence_id bigint NOT NULL,
    decision text NOT NULL,
    UNIQUE (core_relation, core_row_key, field_code, evidence_id),
    CHECK (valid_until >= valid_from AND decision IN ('accepted','disputed','rejected','superseded'))
);

-- One in-scope competition edition. This is the denominator for coverage reporting even before a source has supplied a single row.
CREATE TABLE operations.tracked_editions (
    scope_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    edition_id bigint NOT NULL,
    competition_code text NOT NULL,
    window_start_year integer NOT NULL,
    coverage_start_stage text NOT NULL,
    edition_state text NOT NULL,
    remarks text,
    UNIQUE (edition_id),
    UNIQUE (competition_code, window_start_year),
    CHECK (competition_code IN ('PL','SA','L1','LL','BL','ED','PT','UCL','UEL','UECL')),
    CHECK (window_start_year >= CASE WHEN competition_code='UECL' THEN 2021 ELSE 2016 END AND edition_state IN ('planned','ongoing','completed','curtailed'))
);

-- One version of the applicable rules for a stage in a specific competition edition. Links a fixture to the historical format in force.
CREATE TABLE match_data.stage_rules (
    stage_rule_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    edition_id bigint NOT NULL,
    stage_code text NOT NULL,
    stage_name text NOT NULL,
    revision integer NOT NULL,
    format_code text NOT NULL,
    planned_legs smallint,
    away_goals_rule text NOT NULL,
    allows_extra_time boolean,
    allows_shootout boolean,
    ranking_rules jsonb,
    effective_from date,
    evidence_id bigint NOT NULL,
    UNIQUE (edition_id, stage_code, revision),
    UNIQUE (stage_rule_id, edition_id),
    CHECK (revision > 0 AND planned_legs > 0)
);

-- One sporting contest linking its legs. A single-leg tie is legitimate and the two fixtures in a two-leg tie can swap home teams.
CREATE TABLE match_data.ties (
    tie_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    edition_id bigint NOT NULL,
    stage_code text NOT NULL,
    tie_key text NOT NULL,
    UNIQUE (edition_id, stage_code, tie_key),
    UNIQUE (tie_id, edition_id)
);

-- One official fixture identity. A postponement retains this ID. A separately ordered replay can have its own ID.
CREATE TABLE match_data.fixtures (
    fixture_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    edition_id bigint NOT NULL,
    fixture_key text NOT NULL,
    replay_of_id bigint,
    created_at timestamptz NOT NULL,
    UNIQUE (edition_id, fixture_key),
    UNIQUE (fixture_id, edition_id),
    CHECK (fixture_id IS DISTINCT FROM replay_of_id)
);

-- One provider-specific fixture identifier connected to a stable fixture.
CREATE TABLE match_data.fixture_source_ids (
    mapping_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_id bigint NOT NULL,
    external_id text NOT NULL,
    fixture_id bigint NOT NULL,
    evidence_id bigint NOT NULL,
    UNIQUE (source_id, external_id)
);

-- One sourced schedule or status revision. Preserve earlier kickoff, venue, planned sides and bracket assignments.
CREATE TABLE match_data.fixture_versions (
    fixture_version_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    fixture_id bigint NOT NULL,
    edition_id bigint NOT NULL,
    stage_rule_id bigint NOT NULL,
    tie_id bigint,
    leg_no smallint,
    group_code text,
    matchday text,
    home_team_id bigint,
    away_team_id bigint,
    home_slot text,
    away_slot text,
    venue_id bigint,
    neutral_site boolean,
    local_match_date date,
    kickoff_at timestamptz,
    venue_timezone text,
    status text NOT NULL,
    revision integer NOT NULL,
    evidence_id bigint NOT NULL,
    UNIQUE (fixture_id, revision),
    UNIQUE (fixture_version_id, fixture_id),
    UNIQUE (fixture_id, evidence_id),
    CHECK (revision > 0 AND (leg_no IS NULL OR leg_no > 0) AND (home_team_id IS NULL OR away_team_id IS NULL OR home_team_id <> away_team_id)),
    CHECK (status IN ('scheduled','postponed','live','suspended','abandoned','completed','awarded','cancelled'))
);

-- One immutable report for one fixture and observation family. Each revision replaces the producer's earlier report only for its stated family and scope.
CREATE TABLE match_data.match_reports (
    report_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    fixture_id bigint NOT NULL,
    fixture_version_id bigint NOT NULL,
    family text NOT NULL,
    scope_key text NOT NULL,
    completeness text NOT NULL,
    supersedes_id bigint,
    evidence_id bigint NOT NULL,
    UNIQUE (fixture_id, family, scope_key, evidence_id),
    UNIQUE (report_id, fixture_id),
    CHECK (completeness IN ('full','partial','retracted'))
);

-- One score for a defined football period in a score report. Regulation score, extra-time goals alone and shootout kicks are separate observations.
CREATE TABLE match_data.scores (
    score_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    report_id bigint NOT NULL,
    period_code text NOT NULL,
    home_value smallint NOT NULL,
    away_value smallint NOT NULL,
    UNIQUE (report_id, period_code),
    CHECK (home_value >= 0 AND away_value >= 0)
);

-- One sourced revision of a tie's official outcome, including administrative awards.
CREATE TABLE match_data.tie_decisions (
    decision_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tie_id bigint NOT NULL,
    qualifying_team_id bigint,
    decision_method text NOT NULL,
    aggregate_a smallint,
    reference_team_id bigint,
    aggregate_b smallint,
    evidence_id bigint NOT NULL,
    UNIQUE (tie_id, evidence_id),
    CHECK (aggregate_a >= 0 AND aggregate_b >= 0)
);

-- One team's lineup announcement in one lineup report. Predicted and confirmed sheets can coexist across reports.
CREATE TABLE match_data.team_sheets (
    sheet_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    report_id bigint NOT NULL,
    team_id bigint NOT NULL,
    manager_id bigint,
    formation text,
    sheet_status text NOT NULL,
    UNIQUE (report_id, team_id),
    CHECK (sheet_status IN ('projected','provisional','confirmed'))
);

-- One named squad member on one team sheet, including unused substitutes.
CREATE TABLE match_data.lineup_players (
    lineup_player_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sheet_id bigint NOT NULL,
    player_id bigint NOT NULL,
    selection_role text NOT NULL,
    position_code text,
    shirt_number smallint,
    is_captain boolean,
    UNIQUE (sheet_id, player_id),
    CHECK (selection_role IN ('starter','bench','reserve'))
);

-- One player's actual participation according to a post-match report, including known non-appearances.
CREATE TABLE match_data.appearances (
    appearance_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    report_id bigint NOT NULL,
    team_id bigint NOT NULL,
    player_id bigint NOT NULL,
    participation text NOT NULL,
    regulation_minutes numeric,
    extra_minutes numeric,
    minutes_method text NOT NULL,
    position_code text,
    UNIQUE (report_id, player_id),
    CHECK (participation IN ('starter','used_sub','unused_sub') AND regulation_minutes >= 0 AND extra_minutes >= 0)
);

-- One official serving in a particular match role.
CREATE TABLE match_data.official_assignments (
    assignment_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    report_id bigint NOT NULL,
    referee_id bigint NOT NULL,
    role_code text NOT NULL,
    UNIQUE (report_id, role_code)
);

-- One ordered event in one revision of an event feed. Store original coordinates, clock convention and event qualifiers for faithful interpretation.
CREATE TABLE match_data.events (
    event_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    report_id bigint NOT NULL,
    event_key text NOT NULL,
    sequence_no integer NOT NULL,
    period_code text NOT NULL,
    minute smallint,
    added_minute smallint,
    second smallint,
    team_id bigint,
    event_type text NOT NULL,
    outcome_code text,
    x numeric,
    y numeric,
    qualifiers jsonb,
    UNIQUE (report_id, event_key),
    UNIQUE (report_id, sequence_no),
    CHECK (minute >= 0 AND added_minute >= 0 AND second BETWEEN 0 AND 59)
);

-- One participant in an event by role. A substitution has incoming and outgoing players, while a goal can have a scorer and an assister.
CREATE TABLE match_data.event_actors (
    actor_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    event_id bigint NOT NULL,
    player_id bigint NOT NULL,
    role_code text NOT NULL,
    UNIQUE (event_id, player_id, role_code)
);

-- One version of a comparable football measure. A total shot, shot on target, xG estimate and booking point have different definitions.
CREATE TABLE match_data.stat_definitions (
    stat_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    stat_code text NOT NULL,
    version_no integer NOT NULL,
    unit text NOT NULL,
    definition text NOT NULL,
    aggregation text NOT NULL,
    UNIQUE (stat_code, version_no)
);

-- One measured team statistic for one period, report and definition. Absence of an observation conveys unknown coverage.
CREATE TABLE match_data.team_statistics (
    observation_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    report_id bigint NOT NULL,
    team_id bigint NOT NULL,
    stat_id bigint NOT NULL,
    period_code text NOT NULL,
    value numeric NOT NULL,
    UNIQUE (report_id, team_id, stat_id, period_code)
);

-- One measured player statistic in a period, e.g. two regulation shots on target.
CREATE TABLE match_data.player_statistics (
    observation_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    report_id bigint NOT NULL,
    team_id bigint NOT NULL,
    player_id bigint NOT NULL,
    stat_id bigint NOT NULL,
    period_code text NOT NULL,
    value numeric NOT NULL,
    UNIQUE (report_id, player_id, stat_id, period_code)
);

-- One sourced pre-match availability update for a player. Important for shots and minutes when the final lineup is still unknown.
CREATE TABLE match_data.availability_updates (
    availability_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    player_id bigint NOT NULL,
    team_id bigint NOT NULL,
    fixture_id bigint,
    edition_id bigint,
    availability_status text NOT NULL,
    effective_from date NOT NULL,
    expected_until date,
    evidence_id bigint NOT NULL,
    UNIQUE NULLS NOT DISTINCT (player_id, team_id, fixture_id, edition_id, evidence_id),
    CHECK (expected_until >= effective_from)
);

-- One price-setting bookmaker or exchange. Several data suppliers can carry its prices.
CREATE TABLE market_data.bookmakers (
    bookmaker_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    bookmaker_code text NOT NULL,
    display_name text NOT NULL,
    operator_type text NOT NULL,
    UNIQUE (bookmaker_code)
);

-- One version of a forecasting and settlement rule. An operator whose rules differ gets a separate definition.
CREATE TABLE market_data.market_definitions (
    definition_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    market_code text NOT NULL,
    version_no integer NOT NULL,
    subject_kind text NOT NULL,
    period_code text NOT NULL,
    stat_id bigint,
    outcome_spec jsonb NOT NULL,
    settlement_rule text NOT NULL,
    rules_uri text,
    UNIQUE (market_code, version_no),
    CHECK (subject_kind IN ('match','team','player') AND version_no > 0)
);

-- One forecastable market on a fixture for a specific subject and threshold. Can exist before a bookmaker offers prices.
CREATE TABLE market_data.contracts (
    contract_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    fixture_id bigint NOT NULL,
    definition_id bigint NOT NULL,
    team_id bigint,
    player_id bigint,
    line_value numeric,
    UNIQUE NULLS NOT DISTINCT (fixture_id, definition_id, team_id, player_id, line_value),
    UNIQUE (contract_id, fixture_id)
);

-- One possible choice on a contract. A home/draw/away market has three rows; a totals market commonly has over and under.
CREATE TABLE market_data.selections (
    selection_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    contract_id bigint NOT NULL,
    selection_code text NOT NULL,
    display_label text NOT NULL,
    UNIQUE (contract_id, selection_code),
    UNIQUE (selection_id, contract_id)
);

-- One bookmaker's market state at one source observation. Grouping all selections identifies a coherent price set.
CREATE TABLE market_data.quote_snapshots (
    quote_snapshot_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    contract_id bigint NOT NULL,
    bookmaker_id bigint NOT NULL,
    evidence_id bigint NOT NULL,
    quote_time timestamptz,
    timing_label text NOT NULL,
    market_state text NOT NULL,
    is_complete boolean NOT NULL,
    UNIQUE (contract_id, bookmaker_id, evidence_id),
    UNIQUE (quote_snapshot_id, contract_id)
);

-- One price for one selection and price side in a single coherent snapshot.
CREATE TABLE market_data.quotes (
    quote_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    quote_snapshot_id bigint NOT NULL,
    contract_id bigint NOT NULL,
    selection_id bigint NOT NULL,
    price_side text NOT NULL,
    decimal_odds numeric,
    available_size numeric,
    currency_code text,
    UNIQUE (quote_snapshot_id, selection_id, price_side),
    CHECK (decimal_odds > 1 AND available_size >= 0)
);

-- One revision of the realised value for a contract. This is the supervised-learning label and is also used to settle each selection.
CREATE TABLE market_data.outcomes (
    outcome_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    contract_id bigint NOT NULL,
    fixture_id bigint NOT NULL,
    report_id bigint,
    evidence_id bigint NOT NULL,
    revision integer NOT NULL,
    value_numeric numeric,
    value_code text,
    status text NOT NULL,
    available_at timestamptz NOT NULL,
    UNIQUE (contract_id, revision),
    UNIQUE (outcome_id, contract_id),
    CHECK (revision > 0 AND status IN ('provisional','final','void','corrected')),
    CHECK (num_nonnulls(value_numeric, value_code) > 0 OR status='void')
);

-- One selection's interpretation of an outcome, including pushes, split Asian lines and voids.
CREATE TABLE market_data.settlements (
    settlement_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    outcome_id bigint NOT NULL,
    contract_id bigint NOT NULL,
    selection_id bigint NOT NULL,
    result_code text NOT NULL,
    settled_at timestamptz NOT NULL,
    UNIQUE (outcome_id, selection_id),
    CHECK (result_code IN ('win','loss','push','half_win','half_loss','void'))
);

-- One reproducible analytical build for a data release and a knowledge cutoff. Earlier snapshots retain the historical source selection.
CREATE TABLE analytics.builds (
    build_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dataset_id bigint NOT NULL,
    as_of timestamptz NOT NULL,
    knowledge_mode text NOT NULL,
    transform_version text NOT NULL,
    built_at timestamptz NOT NULL,
    UNIQUE (dataset_id, as_of, knowledge_mode, transform_version),
    CHECK (knowledge_mode IN ('captured_replay','public_reconstruction'))
);

-- One side's performance for one fixture in a build. Compare home/away performance without multiplying totals by squad size.
CREATE TABLE analytics.team_match_facts (
    fact_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    build_id bigint NOT NULL,
    fixture_id bigint NOT NULL,
    team_id bigint NOT NULL,
    opponent_id bigint NOT NULL,
    side text NOT NULL,
    goals_for smallint,
    goals_against smallint,
    shots_for smallint,
    shots_on_target smallint,
    corners smallint,
    yellows smallint,
    reds smallint,
    xg numeric,
    UNIQUE (build_id, fixture_id, team_id),
    UNIQUE (build_id, fixture_id, side),
    CHECK (team_id <> opponent_id AND side IN ('home','away'))
);

-- One player's regulation performance in a fixture in a build, including known bench non-appearances where covered.
CREATE TABLE analytics.player_match_facts (
    fact_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    build_id bigint NOT NULL,
    fixture_id bigint NOT NULL,
    player_id bigint NOT NULL,
    team_id bigint NOT NULL,
    started boolean,
    minutes numeric,
    shots smallint,
    shots_on_target smallint,
    goals smallint,
    xg numeric,
    UNIQUE (build_id, fixture_id, player_id)
);

-- One team's standing within one edition, stage and group at a build cutoff. Retain officially reported or documented computed tie-breaks.
CREATE TABLE analytics.standings (
    standings_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    build_id bigint NOT NULL,
    edition_id bigint NOT NULL,
    stage_code text NOT NULL,
    pool_key text NOT NULL,
    team_id bigint NOT NULL,
    rank integer,
    played integer NOT NULL,
    wins integer NOT NULL,
    draws integer NOT NULL,
    losses integer NOT NULL,
    goals_for integer NOT NULL,
    goals_against integer NOT NULL,
    adjustment_points numeric NOT NULL,
    points numeric NOT NULL,
    evidence_id bigint,
    UNIQUE (build_id, edition_id, stage_code, pool_key, team_id),
    CHECK (played = wins+draws+losses AND least(wins,draws,losses,goals_for,goals_against) >= 0 AND rank > 0)
);

-- One versioned definition of the historical sample behind a rolling metric. Makes “last five” reproducible.
CREATE TABLE analytics.form_windows (
    window_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    window_key text NOT NULL,
    version_no integer NOT NULL,
    definition jsonb NOT NULL,
    UNIQUE (window_key, version_no)
);

-- One team's rolling metric in a build, under a specific window and optional edition restriction.
CREATE TABLE analytics.team_form (
    form_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    build_id bigint NOT NULL,
    team_id bigint NOT NULL,
    window_id bigint NOT NULL,
    edition_id bigint,
    metric_code text NOT NULL,
    value numeric,
    sample_count integer NOT NULL,
    coverage_status text NOT NULL,
    UNIQUE NULLS NOT DISTINCT (build_id, team_id, window_id, edition_id, metric_code),
    CHECK (sample_count >= 0)
);

-- One player's rolling measure, including the minutes that support a per-90 shot estimate.
CREATE TABLE analytics.player_form (
    form_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    build_id bigint NOT NULL,
    player_id bigint NOT NULL,
    window_id bigint NOT NULL,
    edition_id bigint,
    metric_code text NOT NULL,
    value numeric,
    sample_count integer NOT NULL,
    minutes_observed numeric,
    coverage_status text NOT NULL,
    UNIQUE NULLS NOT DISTINCT (build_id, player_id, window_id, edition_id, metric_code),
    CHECK (sample_count >= 0 AND minutes_observed >= 0)
);

-- One frozen backtest or monitoring evaluation. Models and benchmarks use the same eligible out-of-time fixtures.
CREATE TABLE analytics.evaluation_runs (
    evaluation_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dataset_id bigint NOT NULL,
    evaluation_key text NOT NULL,
    protocol_version text NOT NULL,
    forecast_manifest_uri text NOT NULL,
    evaluated_at timestamptz NOT NULL,
    period_start timestamptz NOT NULL,
    period_end timestamptz NOT NULL,
    UNIQUE (evaluation_key),
    CHECK (period_end > period_start)
);

-- One scored metric for one model and a fully specified cohort.
CREATE TABLE analytics.evaluation_metrics (
    metric_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    evaluation_id bigint NOT NULL,
    model_id bigint NOT NULL,
    cohort_key text NOT NULL,
    metric_code text NOT NULL,
    value numeric,
    sample_count integer NOT NULL,
    excluded_count integer NOT NULL,
    UNIQUE (evaluation_id, model_id, cohort_key, metric_code),
    CHECK (sample_count >= 0 AND excluded_count >= 0)
);

-- One probability band for one model and cohort. Shows whether 60% forecasts occur about six times in ten.
CREATE TABLE analytics.calibration_bins (
    bin_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    evaluation_id bigint NOT NULL,
    model_id bigint NOT NULL,
    cohort_key text NOT NULL,
    lower_bound numeric NOT NULL,
    upper_bound numeric NOT NULL,
    sample_count integer NOT NULL,
    event_count integer NOT NULL,
    mean_probability numeric,
    UNIQUE (evaluation_id, model_id, cohort_key, lower_bound),
    CHECK (0 <= lower_bound AND lower_bound < upper_bound AND upper_bound <= 1 AND event_count BETWEEN 0 AND sample_count AND mean_probability BETWEEN 0 AND 1)
);

-- One accepted schedule revision per fixture per analytical build. This freezes both sides and kickoff before historical joins.
CREATE TABLE analytics.fixture_inputs (
    fixture_input_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    build_id bigint NOT NULL,
    fixture_id bigint NOT NULL,
    fixture_version_id bigint NOT NULL,
    UNIQUE (build_id, fixture_id)
);

-- One winning report for an explicitly defined unit in a build. Granular units let one source supply corners and another supply cards without double-counting.
CREATE TABLE analytics.report_inputs (
    report_input_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    build_id bigint NOT NULL,
    fixture_id bigint NOT NULL,
    unit_key text NOT NULL,
    report_id bigint NOT NULL,
    selection_reason text NOT NULL,
    UNIQUE (build_id, fixture_id, unit_key)
);

-- One evaluated selection linked to its actual forecast and settlement. Aggregate reports can be audited down to the fixture.
CREATE TABLE analytics.scored_selections (
    score_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    evaluation_id bigint NOT NULL,
    forecast_id bigint NOT NULL,
    contract_id bigint NOT NULL,
    selection_id bigint NOT NULL,
    outcome_id bigint NOT NULL,
    scoring_status text NOT NULL,
    metric_components jsonb NOT NULL,
    UNIQUE (evaluation_id, forecast_id, selection_id),
    CHECK (scoring_status IN ('scored','void','excluded'))
);

-- One version of an individual model input. A change to its formula, unit or missing-data policy creates a new version.
CREATE TABLE features.definitions (
    feature_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    feature_code text NOT NULL,
    version_no integer NOT NULL,
    description text NOT NULL,
    value_type text NOT NULL,
    unit text NOT NULL,
    definition_uri text NOT NULL,
    missing_policy text NOT NULL,
    UNIQUE (feature_code, version_no),
    CHECK (value_type IN ('numeric','categorical','boolean') AND version_no > 0)
);

-- One version of the ordered input contract expected by a model.
CREATE TABLE features.feature_sets (
    feature_set_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    set_code text NOT NULL,
    version_no integer NOT NULL,
    subject_kind text NOT NULL,
    transform_version text NOT NULL,
    UNIQUE (set_code, version_no),
    CHECK (subject_kind IN ('match','team','player') AND version_no > 0)
);

-- One feature's place and requirement in an input contract.
CREATE TABLE features.set_members (
    member_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    feature_set_id bigint NOT NULL,
    feature_id bigint NOT NULL,
    ordinal integer NOT NULL,
    required boolean NOT NULL,
    UNIQUE (feature_set_id, feature_id),
    UNIQUE (feature_set_id, ordinal),
    CHECK (ordinal > 0)
);

-- One immutable set of inputs for a match and optional team/player, at a precise forecast cutoff. It pins the fixture version and analytical history.
CREATE TABLE features.snapshots (
    snapshot_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    fixture_id bigint NOT NULL,
    fixture_version_id bigint NOT NULL,
    feature_set_id bigint NOT NULL,
    build_id bigint NOT NULL,
    team_id bigint,
    player_id bigint,
    cutoff_at timestamptz NOT NULL,
    horizon_code text NOT NULL,
    computed_at timestamptz NOT NULL,
    input_digest text NOT NULL,
    UNIQUE NULLS NOT DISTINCT (fixture_id, feature_set_id, build_id, team_id, player_id, cutoff_at, horizon_code),
    UNIQUE (snapshot_id, feature_set_id),
    UNIQUE (snapshot_id, fixture_id),
    CHECK (input_digest ~ '^[0-9a-f]{64}$')
);

-- One feature value or explicit missing reason in a snapshot. The two composite links enforce bundle membership.
CREATE TABLE features.feature_values (
    value_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    snapshot_id bigint NOT NULL,
    feature_set_id bigint NOT NULL,
    feature_id bigint NOT NULL,
    numeric_value numeric,
    category_value text,
    bool_value boolean,
    missing_reason text,
    UNIQUE (snapshot_id, feature_id),
    CHECK (num_nonnulls(numeric_value, category_value, bool_value, missing_reason) = 1)
);

-- One raw evidence item actually used in a snapshot. Includes evidenced core relationships and lineup announcements as well as match statistics.
CREATE TABLE features.input_evidence (
    input_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    snapshot_id bigint NOT NULL,
    evidence_id bigint NOT NULL,
    use_role text NOT NULL,
    UNIQUE (snapshot_id, evidence_id, use_role)
);

-- One snapshot paired with a versioned observed outcome in one frozen supervised dataset.
CREATE TABLE features.training_examples (
    example_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dataset_id bigint NOT NULL,
    fixture_id bigint NOT NULL,
    snapshot_id bigint NOT NULL,
    contract_id bigint NOT NULL,
    outcome_id bigint NOT NULL,
    fold_key text NOT NULL,
    split_role text NOT NULL,
    UNIQUE (dataset_id, snapshot_id, contract_id, fold_key),
    CHECK (split_role IN ('train','validation','test'))
);

-- One execution of a model on pinned inputs, including a replay or a failed live attempt.
CREATE TABLE predictions.inference_runs (
    inference_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    model_id bigint NOT NULL,
    run_key text NOT NULL,
    mode text NOT NULL,
    started_at timestamptz NOT NULL,
    finished_at timestamptz,
    status text NOT NULL,
    runtime_version text NOT NULL,
    error_detail text,
    UNIQUE (run_key),
    CHECK (mode IN ('live','retrospective','shadow') AND status IN ('running','completed','failed') AND (finished_at IS NULL OR finished_at >= started_at))
);

-- One model's forecast for a contract, fixture and input snapshot. A revised lineup generates another forecast, preserving earlier editions.
CREATE TABLE predictions.forecasts (
    forecast_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    inference_id bigint NOT NULL,
    fixture_id bigint NOT NULL,
    contract_id bigint NOT NULL,
    snapshot_id bigint NOT NULL,
    generated_at timestamptz NOT NULL,
    expected_value numeric,
    variance numeric,
    output_kind text NOT NULL,
    parent_forecast_id bigint,
    method_note text,
    UNIQUE (inference_id, contract_id, snapshot_id),
    UNIQUE (forecast_id, contract_id),
    UNIQUE (forecast_id, fixture_id),
    CHECK (variance >= 0 AND output_kind IN ('categorical','count','scoreline','derived'))
);

-- One probability for one forecast selection and possible settlement result. Supports ordinary exclusive choices and pushes or split settlements.
CREATE TABLE predictions.selection_probabilities (
    probability_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    forecast_id bigint NOT NULL,
    contract_id bigint NOT NULL,
    selection_id bigint NOT NULL,
    result_code text NOT NULL,
    probability numeric NOT NULL,
    UNIQUE (forecast_id, selection_id, result_code),
    CHECK (probability BETWEEN 0 AND 1 AND result_code IN ('win','loss','push','half_win','half_loss','void'))
);

-- One bin in a count or joint home/away goals distribution. Open upper bounds retain probability in the tail.
CREATE TABLE predictions.distribution_bins (
    bin_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    forecast_id bigint NOT NULL,
    bin_key text NOT NULL,
    lower_a integer NOT NULL,
    upper_a integer,
    lower_b integer,
    upper_b integer,
    probability numeric NOT NULL,
    UNIQUE (forecast_id, bin_key),
    CHECK (lower_a >= 0 AND upper_a >= lower_a AND lower_b >= 0 AND upper_b >= lower_b AND (lower_b IS NOT NULL OR upper_b IS NULL) AND probability BETWEEN 0 AND 1)
);

-- One public release, replacement or withdrawal. The website and API can reconstruct the exact forecast visible at any time.
CREATE TABLE predictions.publication_events (
    publication_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    forecast_id bigint NOT NULL,
    contract_id bigint NOT NULL,
    channel text NOT NULL,
    action text NOT NULL,
    occurred_at timestamptz NOT NULL,
    reason text,
    UNIQUE (contract_id, channel, occurred_at),
    CHECK (action IN ('publish','withdraw'))
);

ALTER TABLE operations.source_policies ADD FOREIGN KEY (source_id)
    REFERENCES operations.data_sources (source_id);

ALTER TABLE operations.ingestion_runs ADD FOREIGN KEY (source_id)
    REFERENCES operations.data_sources (source_id);

ALTER TABLE operations.ingestion_runs ADD FOREIGN KEY (policy_id)
    REFERENCES operations.source_policies (policy_id);

ALTER TABLE operations.ingestion_runs ADD FOREIGN KEY (policy_id, source_id)
    REFERENCES operations.source_policies (policy_id, source_id);

ALTER TABLE operations.raw_documents ADD FOREIGN KEY (ingest_id)
    REFERENCES operations.ingestion_runs (ingest_id);

ALTER TABLE operations.raw_documents ADD FOREIGN KEY (source_id)
    REFERENCES operations.data_sources (source_id);

ALTER TABLE operations.raw_documents ADD FOREIGN KEY (ingest_id, source_id)
    REFERENCES operations.ingestion_runs (ingest_id, source_id);

ALTER TABLE operations.evidence ADD FOREIGN KEY (document_id)
    REFERENCES operations.raw_documents (document_id);

ALTER TABLE operations.coverage_audits ADD FOREIGN KEY (edition_id)
    REFERENCES football_core.competition_seasons (competition_season_id);

ALTER TABLE operations.coverage_audits ADD FOREIGN KEY (source_id)
    REFERENCES operations.data_sources (source_id);

ALTER TABLE operations.coverage_audits ADD FOREIGN KEY (evidence_id)
    REFERENCES operations.evidence (evidence_id);

ALTER TABLE operations.quality_issues ADD FOREIGN KEY (evidence_id)
    REFERENCES operations.evidence (evidence_id);

ALTER TABLE operations.quality_issues ADD FOREIGN KEY (conflicting_evidence_id)
    REFERENCES operations.evidence (evidence_id);

ALTER TABLE operations.dataset_documents ADD FOREIGN KEY (dataset_id)
    REFERENCES operations.dataset_releases (dataset_id);

ALTER TABLE operations.dataset_documents ADD FOREIGN KEY (document_id)
    REFERENCES operations.raw_documents (document_id);

ALTER TABLE operations.training_runs ADD FOREIGN KEY (dataset_id)
    REFERENCES operations.dataset_releases (dataset_id);

ALTER TABLE operations.training_runs ADD FOREIGN KEY (feature_set_id)
    REFERENCES features.feature_sets (feature_set_id);

ALTER TABLE operations.model_versions ADD FOREIGN KEY (training_run_id)
    REFERENCES operations.training_runs (training_run_id);

ALTER TABLE operations.deployment_events ADD FOREIGN KEY (model_id)
    REFERENCES operations.model_versions (model_id);

ALTER TABLE operations.core_assertions ADD FOREIGN KEY (evidence_id)
    REFERENCES operations.evidence (evidence_id);

ALTER TABLE operations.tracked_editions ADD FOREIGN KEY (edition_id)
    REFERENCES football_core.competition_seasons (competition_season_id);

ALTER TABLE match_data.stage_rules ADD FOREIGN KEY (edition_id)
    REFERENCES football_core.competition_seasons (competition_season_id);

ALTER TABLE match_data.stage_rules ADD FOREIGN KEY (evidence_id)
    REFERENCES operations.evidence (evidence_id);

ALTER TABLE match_data.ties ADD FOREIGN KEY (edition_id)
    REFERENCES football_core.competition_seasons (competition_season_id);

ALTER TABLE match_data.fixtures ADD FOREIGN KEY (edition_id)
    REFERENCES football_core.competition_seasons (competition_season_id);

ALTER TABLE match_data.fixtures ADD FOREIGN KEY (replay_of_id)
    REFERENCES match_data.fixtures (fixture_id);

ALTER TABLE match_data.fixtures ADD FOREIGN KEY (edition_id)
    REFERENCES operations.tracked_editions (edition_id);

ALTER TABLE match_data.fixture_source_ids ADD FOREIGN KEY (source_id)
    REFERENCES operations.data_sources (source_id);

ALTER TABLE match_data.fixture_source_ids ADD FOREIGN KEY (fixture_id)
    REFERENCES match_data.fixtures (fixture_id);

ALTER TABLE match_data.fixture_source_ids ADD FOREIGN KEY (evidence_id)
    REFERENCES operations.evidence (evidence_id);

ALTER TABLE match_data.fixture_versions ADD FOREIGN KEY (fixture_id)
    REFERENCES match_data.fixtures (fixture_id);

ALTER TABLE match_data.fixture_versions ADD FOREIGN KEY (edition_id)
    REFERENCES football_core.competition_seasons (competition_season_id);

ALTER TABLE match_data.fixture_versions ADD FOREIGN KEY (stage_rule_id)
    REFERENCES match_data.stage_rules (stage_rule_id);

ALTER TABLE match_data.fixture_versions ADD FOREIGN KEY (tie_id)
    REFERENCES match_data.ties (tie_id);

ALTER TABLE match_data.fixture_versions ADD FOREIGN KEY (home_team_id)
    REFERENCES football_core.teams (team_id);

ALTER TABLE match_data.fixture_versions ADD FOREIGN KEY (away_team_id)
    REFERENCES football_core.teams (team_id);

ALTER TABLE match_data.fixture_versions ADD FOREIGN KEY (venue_id)
    REFERENCES football_core.venues (venue_id);

ALTER TABLE match_data.fixture_versions ADD FOREIGN KEY (evidence_id)
    REFERENCES operations.evidence (evidence_id);

ALTER TABLE match_data.fixture_versions ADD FOREIGN KEY (fixture_id, edition_id)
    REFERENCES match_data.fixtures (fixture_id, edition_id);

ALTER TABLE match_data.fixture_versions ADD FOREIGN KEY (stage_rule_id, edition_id)
    REFERENCES match_data.stage_rules (stage_rule_id, edition_id);

ALTER TABLE match_data.fixture_versions ADD FOREIGN KEY (tie_id, edition_id)
    REFERENCES match_data.ties (tie_id, edition_id);

ALTER TABLE match_data.match_reports ADD FOREIGN KEY (fixture_id)
    REFERENCES match_data.fixtures (fixture_id);

ALTER TABLE match_data.match_reports ADD FOREIGN KEY (fixture_version_id)
    REFERENCES match_data.fixture_versions (fixture_version_id);

ALTER TABLE match_data.match_reports ADD FOREIGN KEY (supersedes_id)
    REFERENCES match_data.match_reports (report_id);

ALTER TABLE match_data.match_reports ADD FOREIGN KEY (evidence_id)
    REFERENCES operations.evidence (evidence_id);

ALTER TABLE match_data.match_reports ADD FOREIGN KEY (fixture_version_id, fixture_id)
    REFERENCES match_data.fixture_versions (fixture_version_id, fixture_id);

ALTER TABLE match_data.scores ADD FOREIGN KEY (report_id)
    REFERENCES match_data.match_reports (report_id);

ALTER TABLE match_data.tie_decisions ADD FOREIGN KEY (tie_id)
    REFERENCES match_data.ties (tie_id);

ALTER TABLE match_data.tie_decisions ADD FOREIGN KEY (qualifying_team_id)
    REFERENCES football_core.teams (team_id);

ALTER TABLE match_data.tie_decisions ADD FOREIGN KEY (reference_team_id)
    REFERENCES football_core.teams (team_id);

ALTER TABLE match_data.tie_decisions ADD FOREIGN KEY (evidence_id)
    REFERENCES operations.evidence (evidence_id);

ALTER TABLE match_data.team_sheets ADD FOREIGN KEY (report_id)
    REFERENCES match_data.match_reports (report_id);

ALTER TABLE match_data.team_sheets ADD FOREIGN KEY (team_id)
    REFERENCES football_core.teams (team_id);

ALTER TABLE match_data.team_sheets ADD FOREIGN KEY (manager_id)
    REFERENCES football_core.managers (manager_id);

ALTER TABLE match_data.lineup_players ADD FOREIGN KEY (sheet_id)
    REFERENCES match_data.team_sheets (sheet_id);

ALTER TABLE match_data.lineup_players ADD FOREIGN KEY (player_id)
    REFERENCES football_core.players (player_id);

ALTER TABLE match_data.appearances ADD FOREIGN KEY (report_id)
    REFERENCES match_data.match_reports (report_id);

ALTER TABLE match_data.appearances ADD FOREIGN KEY (team_id)
    REFERENCES football_core.teams (team_id);

ALTER TABLE match_data.appearances ADD FOREIGN KEY (player_id)
    REFERENCES football_core.players (player_id);

ALTER TABLE match_data.official_assignments ADD FOREIGN KEY (report_id)
    REFERENCES match_data.match_reports (report_id);

ALTER TABLE match_data.official_assignments ADD FOREIGN KEY (referee_id)
    REFERENCES football_core.referees (referee_id);

ALTER TABLE match_data.events ADD FOREIGN KEY (report_id)
    REFERENCES match_data.match_reports (report_id);

ALTER TABLE match_data.events ADD FOREIGN KEY (team_id)
    REFERENCES football_core.teams (team_id);

ALTER TABLE match_data.event_actors ADD FOREIGN KEY (event_id)
    REFERENCES match_data.events (event_id);

ALTER TABLE match_data.event_actors ADD FOREIGN KEY (player_id)
    REFERENCES football_core.players (player_id);

ALTER TABLE match_data.team_statistics ADD FOREIGN KEY (report_id)
    REFERENCES match_data.match_reports (report_id);

ALTER TABLE match_data.team_statistics ADD FOREIGN KEY (team_id)
    REFERENCES football_core.teams (team_id);

ALTER TABLE match_data.team_statistics ADD FOREIGN KEY (stat_id)
    REFERENCES match_data.stat_definitions (stat_id);

ALTER TABLE match_data.player_statistics ADD FOREIGN KEY (report_id)
    REFERENCES match_data.match_reports (report_id);

ALTER TABLE match_data.player_statistics ADD FOREIGN KEY (team_id)
    REFERENCES football_core.teams (team_id);

ALTER TABLE match_data.player_statistics ADD FOREIGN KEY (player_id)
    REFERENCES football_core.players (player_id);

ALTER TABLE match_data.player_statistics ADD FOREIGN KEY (stat_id)
    REFERENCES match_data.stat_definitions (stat_id);

ALTER TABLE match_data.availability_updates ADD FOREIGN KEY (player_id)
    REFERENCES football_core.players (player_id);

ALTER TABLE match_data.availability_updates ADD FOREIGN KEY (team_id)
    REFERENCES football_core.teams (team_id);

ALTER TABLE match_data.availability_updates ADD FOREIGN KEY (fixture_id)
    REFERENCES match_data.fixtures (fixture_id);

ALTER TABLE match_data.availability_updates ADD FOREIGN KEY (edition_id)
    REFERENCES football_core.competition_seasons (competition_season_id);

ALTER TABLE match_data.availability_updates ADD FOREIGN KEY (evidence_id)
    REFERENCES operations.evidence (evidence_id);

ALTER TABLE market_data.market_definitions ADD FOREIGN KEY (stat_id)
    REFERENCES match_data.stat_definitions (stat_id);

ALTER TABLE market_data.contracts ADD FOREIGN KEY (fixture_id)
    REFERENCES match_data.fixtures (fixture_id);

ALTER TABLE market_data.contracts ADD FOREIGN KEY (definition_id)
    REFERENCES market_data.market_definitions (definition_id);

ALTER TABLE market_data.contracts ADD FOREIGN KEY (team_id)
    REFERENCES football_core.teams (team_id);

ALTER TABLE market_data.contracts ADD FOREIGN KEY (player_id)
    REFERENCES football_core.players (player_id);

ALTER TABLE market_data.selections ADD FOREIGN KEY (contract_id)
    REFERENCES market_data.contracts (contract_id);

ALTER TABLE market_data.quote_snapshots ADD FOREIGN KEY (contract_id)
    REFERENCES market_data.contracts (contract_id);

ALTER TABLE market_data.quote_snapshots ADD FOREIGN KEY (bookmaker_id)
    REFERENCES market_data.bookmakers (bookmaker_id);

ALTER TABLE market_data.quote_snapshots ADD FOREIGN KEY (evidence_id)
    REFERENCES operations.evidence (evidence_id);

ALTER TABLE market_data.quotes ADD FOREIGN KEY (quote_snapshot_id)
    REFERENCES market_data.quote_snapshots (quote_snapshot_id);

ALTER TABLE market_data.quotes ADD FOREIGN KEY (contract_id)
    REFERENCES market_data.contracts (contract_id);

ALTER TABLE market_data.quotes ADD FOREIGN KEY (selection_id)
    REFERENCES market_data.selections (selection_id);

ALTER TABLE market_data.quotes ADD FOREIGN KEY (quote_snapshot_id, contract_id)
    REFERENCES market_data.quote_snapshots (quote_snapshot_id, contract_id);

ALTER TABLE market_data.quotes ADD FOREIGN KEY (selection_id, contract_id)
    REFERENCES market_data.selections (selection_id, contract_id);

ALTER TABLE market_data.outcomes ADD FOREIGN KEY (contract_id)
    REFERENCES market_data.contracts (contract_id);

ALTER TABLE market_data.outcomes ADD FOREIGN KEY (fixture_id)
    REFERENCES match_data.fixtures (fixture_id);

ALTER TABLE market_data.outcomes ADD FOREIGN KEY (report_id)
    REFERENCES match_data.match_reports (report_id);

ALTER TABLE market_data.outcomes ADD FOREIGN KEY (evidence_id)
    REFERENCES operations.evidence (evidence_id);

ALTER TABLE market_data.outcomes ADD FOREIGN KEY (contract_id, fixture_id)
    REFERENCES market_data.contracts (contract_id, fixture_id);

ALTER TABLE market_data.outcomes ADD FOREIGN KEY (report_id, fixture_id)
    REFERENCES match_data.match_reports (report_id, fixture_id);

ALTER TABLE market_data.settlements ADD FOREIGN KEY (outcome_id)
    REFERENCES market_data.outcomes (outcome_id);

ALTER TABLE market_data.settlements ADD FOREIGN KEY (contract_id)
    REFERENCES market_data.contracts (contract_id);

ALTER TABLE market_data.settlements ADD FOREIGN KEY (selection_id)
    REFERENCES market_data.selections (selection_id);

ALTER TABLE market_data.settlements ADD FOREIGN KEY (outcome_id, contract_id)
    REFERENCES market_data.outcomes (outcome_id, contract_id);

ALTER TABLE market_data.settlements ADD FOREIGN KEY (selection_id, contract_id)
    REFERENCES market_data.selections (selection_id, contract_id);

ALTER TABLE analytics.builds ADD FOREIGN KEY (dataset_id)
    REFERENCES operations.dataset_releases (dataset_id);

ALTER TABLE analytics.team_match_facts ADD FOREIGN KEY (build_id)
    REFERENCES analytics.builds (build_id);

ALTER TABLE analytics.team_match_facts ADD FOREIGN KEY (fixture_id)
    REFERENCES match_data.fixtures (fixture_id);

ALTER TABLE analytics.team_match_facts ADD FOREIGN KEY (team_id)
    REFERENCES football_core.teams (team_id);

ALTER TABLE analytics.team_match_facts ADD FOREIGN KEY (opponent_id)
    REFERENCES football_core.teams (team_id);

ALTER TABLE analytics.player_match_facts ADD FOREIGN KEY (build_id)
    REFERENCES analytics.builds (build_id);

ALTER TABLE analytics.player_match_facts ADD FOREIGN KEY (fixture_id)
    REFERENCES match_data.fixtures (fixture_id);

ALTER TABLE analytics.player_match_facts ADD FOREIGN KEY (player_id)
    REFERENCES football_core.players (player_id);

ALTER TABLE analytics.player_match_facts ADD FOREIGN KEY (team_id)
    REFERENCES football_core.teams (team_id);

ALTER TABLE analytics.player_match_facts ADD FOREIGN KEY (build_id, fixture_id, team_id)
    REFERENCES analytics.team_match_facts (build_id, fixture_id, team_id);

ALTER TABLE analytics.standings ADD FOREIGN KEY (build_id)
    REFERENCES analytics.builds (build_id);

ALTER TABLE analytics.standings ADD FOREIGN KEY (edition_id)
    REFERENCES football_core.competition_seasons (competition_season_id);

ALTER TABLE analytics.standings ADD FOREIGN KEY (team_id)
    REFERENCES football_core.teams (team_id);

ALTER TABLE analytics.standings ADD FOREIGN KEY (evidence_id)
    REFERENCES operations.evidence (evidence_id);

ALTER TABLE analytics.team_form ADD FOREIGN KEY (build_id)
    REFERENCES analytics.builds (build_id);

ALTER TABLE analytics.team_form ADD FOREIGN KEY (team_id)
    REFERENCES football_core.teams (team_id);

ALTER TABLE analytics.team_form ADD FOREIGN KEY (window_id)
    REFERENCES analytics.form_windows (window_id);

ALTER TABLE analytics.team_form ADD FOREIGN KEY (edition_id)
    REFERENCES football_core.competition_seasons (competition_season_id);

ALTER TABLE analytics.player_form ADD FOREIGN KEY (build_id)
    REFERENCES analytics.builds (build_id);

ALTER TABLE analytics.player_form ADD FOREIGN KEY (player_id)
    REFERENCES football_core.players (player_id);

ALTER TABLE analytics.player_form ADD FOREIGN KEY (window_id)
    REFERENCES analytics.form_windows (window_id);

ALTER TABLE analytics.player_form ADD FOREIGN KEY (edition_id)
    REFERENCES football_core.competition_seasons (competition_season_id);

ALTER TABLE analytics.evaluation_runs ADD FOREIGN KEY (dataset_id)
    REFERENCES operations.dataset_releases (dataset_id);

ALTER TABLE analytics.evaluation_metrics ADD FOREIGN KEY (evaluation_id)
    REFERENCES analytics.evaluation_runs (evaluation_id);

ALTER TABLE analytics.evaluation_metrics ADD FOREIGN KEY (model_id)
    REFERENCES operations.model_versions (model_id);

ALTER TABLE analytics.calibration_bins ADD FOREIGN KEY (evaluation_id)
    REFERENCES analytics.evaluation_runs (evaluation_id);

ALTER TABLE analytics.calibration_bins ADD FOREIGN KEY (model_id)
    REFERENCES operations.model_versions (model_id);

ALTER TABLE analytics.fixture_inputs ADD FOREIGN KEY (build_id)
    REFERENCES analytics.builds (build_id);

ALTER TABLE analytics.fixture_inputs ADD FOREIGN KEY (fixture_id)
    REFERENCES match_data.fixtures (fixture_id);

ALTER TABLE analytics.fixture_inputs ADD FOREIGN KEY (fixture_version_id)
    REFERENCES match_data.fixture_versions (fixture_version_id);

ALTER TABLE analytics.fixture_inputs ADD FOREIGN KEY (fixture_version_id, fixture_id)
    REFERENCES match_data.fixture_versions (fixture_version_id, fixture_id);

ALTER TABLE analytics.report_inputs ADD FOREIGN KEY (build_id)
    REFERENCES analytics.builds (build_id);

ALTER TABLE analytics.report_inputs ADD FOREIGN KEY (fixture_id)
    REFERENCES match_data.fixtures (fixture_id);

ALTER TABLE analytics.report_inputs ADD FOREIGN KEY (report_id)
    REFERENCES match_data.match_reports (report_id);

ALTER TABLE analytics.report_inputs ADD FOREIGN KEY (build_id, fixture_id)
    REFERENCES analytics.fixture_inputs (build_id, fixture_id);

ALTER TABLE analytics.report_inputs ADD FOREIGN KEY (report_id, fixture_id)
    REFERENCES match_data.match_reports (report_id, fixture_id);

ALTER TABLE analytics.scored_selections ADD FOREIGN KEY (evaluation_id)
    REFERENCES analytics.evaluation_runs (evaluation_id);

ALTER TABLE analytics.scored_selections ADD FOREIGN KEY (forecast_id)
    REFERENCES predictions.forecasts (forecast_id);

ALTER TABLE analytics.scored_selections ADD FOREIGN KEY (contract_id)
    REFERENCES market_data.contracts (contract_id);

ALTER TABLE analytics.scored_selections ADD FOREIGN KEY (selection_id)
    REFERENCES market_data.selections (selection_id);

ALTER TABLE analytics.scored_selections ADD FOREIGN KEY (outcome_id)
    REFERENCES market_data.outcomes (outcome_id);

ALTER TABLE analytics.scored_selections ADD FOREIGN KEY (forecast_id, contract_id)
    REFERENCES predictions.forecasts (forecast_id, contract_id);

ALTER TABLE analytics.scored_selections ADD FOREIGN KEY (selection_id, contract_id)
    REFERENCES market_data.selections (selection_id, contract_id);

ALTER TABLE analytics.scored_selections ADD FOREIGN KEY (outcome_id, selection_id)
    REFERENCES market_data.settlements (outcome_id, selection_id);

ALTER TABLE features.set_members ADD FOREIGN KEY (feature_set_id)
    REFERENCES features.feature_sets (feature_set_id);

ALTER TABLE features.set_members ADD FOREIGN KEY (feature_id)
    REFERENCES features.definitions (feature_id);

ALTER TABLE features.snapshots ADD FOREIGN KEY (fixture_id)
    REFERENCES match_data.fixtures (fixture_id);

ALTER TABLE features.snapshots ADD FOREIGN KEY (fixture_version_id)
    REFERENCES match_data.fixture_versions (fixture_version_id);

ALTER TABLE features.snapshots ADD FOREIGN KEY (feature_set_id)
    REFERENCES features.feature_sets (feature_set_id);

ALTER TABLE features.snapshots ADD FOREIGN KEY (build_id)
    REFERENCES analytics.builds (build_id);

ALTER TABLE features.snapshots ADD FOREIGN KEY (team_id)
    REFERENCES football_core.teams (team_id);

ALTER TABLE features.snapshots ADD FOREIGN KEY (player_id)
    REFERENCES football_core.players (player_id);

ALTER TABLE features.snapshots ADD FOREIGN KEY (fixture_version_id, fixture_id)
    REFERENCES match_data.fixture_versions (fixture_version_id, fixture_id);

ALTER TABLE features.feature_values ADD FOREIGN KEY (snapshot_id)
    REFERENCES features.snapshots (snapshot_id);

ALTER TABLE features.feature_values ADD FOREIGN KEY (feature_set_id)
    REFERENCES features.feature_sets (feature_set_id);

ALTER TABLE features.feature_values ADD FOREIGN KEY (feature_id)
    REFERENCES features.definitions (feature_id);

ALTER TABLE features.feature_values ADD FOREIGN KEY (snapshot_id, feature_set_id)
    REFERENCES features.snapshots (snapshot_id, feature_set_id);

ALTER TABLE features.feature_values ADD FOREIGN KEY (feature_set_id, feature_id)
    REFERENCES features.set_members (feature_set_id, feature_id);

ALTER TABLE features.input_evidence ADD FOREIGN KEY (snapshot_id)
    REFERENCES features.snapshots (snapshot_id);

ALTER TABLE features.input_evidence ADD FOREIGN KEY (evidence_id)
    REFERENCES operations.evidence (evidence_id);

ALTER TABLE features.training_examples ADD FOREIGN KEY (dataset_id)
    REFERENCES operations.dataset_releases (dataset_id);

ALTER TABLE features.training_examples ADD FOREIGN KEY (fixture_id)
    REFERENCES match_data.fixtures (fixture_id);

ALTER TABLE features.training_examples ADD FOREIGN KEY (snapshot_id)
    REFERENCES features.snapshots (snapshot_id);

ALTER TABLE features.training_examples ADD FOREIGN KEY (contract_id)
    REFERENCES market_data.contracts (contract_id);

ALTER TABLE features.training_examples ADD FOREIGN KEY (outcome_id)
    REFERENCES market_data.outcomes (outcome_id);

ALTER TABLE features.training_examples ADD FOREIGN KEY (snapshot_id, fixture_id)
    REFERENCES features.snapshots (snapshot_id, fixture_id);

ALTER TABLE features.training_examples ADD FOREIGN KEY (contract_id, fixture_id)
    REFERENCES market_data.contracts (contract_id, fixture_id);

ALTER TABLE features.training_examples ADD FOREIGN KEY (outcome_id, contract_id)
    REFERENCES market_data.outcomes (outcome_id, contract_id);

ALTER TABLE predictions.inference_runs ADD FOREIGN KEY (model_id)
    REFERENCES operations.model_versions (model_id);

ALTER TABLE predictions.forecasts ADD FOREIGN KEY (inference_id)
    REFERENCES predictions.inference_runs (inference_id);

ALTER TABLE predictions.forecasts ADD FOREIGN KEY (fixture_id)
    REFERENCES match_data.fixtures (fixture_id);

ALTER TABLE predictions.forecasts ADD FOREIGN KEY (contract_id)
    REFERENCES market_data.contracts (contract_id);

ALTER TABLE predictions.forecasts ADD FOREIGN KEY (snapshot_id)
    REFERENCES features.snapshots (snapshot_id);

ALTER TABLE predictions.forecasts ADD FOREIGN KEY (parent_forecast_id)
    REFERENCES predictions.forecasts (forecast_id);

ALTER TABLE predictions.forecasts ADD FOREIGN KEY (snapshot_id, fixture_id)
    REFERENCES features.snapshots (snapshot_id, fixture_id);

ALTER TABLE predictions.forecasts ADD FOREIGN KEY (contract_id, fixture_id)
    REFERENCES market_data.contracts (contract_id, fixture_id);

ALTER TABLE predictions.forecasts ADD FOREIGN KEY (parent_forecast_id, fixture_id)
    REFERENCES predictions.forecasts (forecast_id, fixture_id);

ALTER TABLE predictions.selection_probabilities ADD FOREIGN KEY (forecast_id)
    REFERENCES predictions.forecasts (forecast_id);

ALTER TABLE predictions.selection_probabilities ADD FOREIGN KEY (contract_id)
    REFERENCES market_data.contracts (contract_id);

ALTER TABLE predictions.selection_probabilities ADD FOREIGN KEY (selection_id)
    REFERENCES market_data.selections (selection_id);

ALTER TABLE predictions.selection_probabilities ADD FOREIGN KEY (forecast_id, contract_id)
    REFERENCES predictions.forecasts (forecast_id, contract_id);

ALTER TABLE predictions.selection_probabilities ADD FOREIGN KEY (selection_id, contract_id)
    REFERENCES market_data.selections (selection_id, contract_id);

ALTER TABLE predictions.distribution_bins ADD FOREIGN KEY (forecast_id)
    REFERENCES predictions.forecasts (forecast_id);

ALTER TABLE predictions.publication_events ADD FOREIGN KEY (forecast_id)
    REFERENCES predictions.forecasts (forecast_id);

ALTER TABLE predictions.publication_events ADD FOREIGN KEY (contract_id)
    REFERENCES market_data.contracts (contract_id);

ALTER TABLE predictions.publication_events ADD FOREIGN KEY (forecast_id, contract_id)
    REFERENCES predictions.forecasts (forecast_id, contract_id);

-- Apply to new input rows. Dataset sealing must also validate the complete dependency set.
CREATE FUNCTION operations.check_evidence_clock() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE d operations.raw_documents%ROWTYPE;
BEGIN
    SELECT * INTO STRICT d FROM operations.raw_documents WHERE document_id = NEW.document_id;
    IF NEW.available_at < d.retrieved_at AND
       (NEW.time_basis <> 'verified_publication' OR d.published_at IS NULL OR NEW.available_at < d.published_at) THEN
        RAISE EXCEPTION 'Historical availability requires dated evidence for the exact revision';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER evidence_clock BEFORE INSERT OR UPDATE ON operations.evidence
FOR EACH ROW EXECUTE FUNCTION operations.check_evidence_clock();

CREATE FUNCTION features.check_snapshot_cutoff() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE b analytics.builds%ROWTYPE; k timestamptz; available timestamptz; captured timestamptz;
BEGIN
    SELECT * INTO STRICT b FROM analytics.builds WHERE build_id = NEW.build_id;
    SELECT v.kickoff_at, e.available_at, d.retrieved_at INTO STRICT k, available, captured
    FROM match_data.fixture_versions v JOIN operations.evidence e USING (evidence_id)
    JOIN operations.raw_documents d USING (document_id) WHERE v.fixture_version_id = NEW.fixture_version_id;
    IF b.as_of > NEW.cutoff_at OR available > NEW.cutoff_at OR NEW.computed_at < NEW.cutoff_at OR
       (b.knowledge_mode = 'captured_replay' AND captured > NEW.cutoff_at) OR
       (k IS NOT NULL AND NEW.cutoff_at >= k) THEN
        RAISE EXCEPTION 'Fixture or build violates pre-match cutoff';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER snapshot_cutoff BEFORE INSERT OR UPDATE ON features.snapshots
FOR EACH ROW EXECUTE FUNCTION features.check_snapshot_cutoff();

CREATE FUNCTION features.check_input_cutoff() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE cutoff_time timestamptz; replay_mode text; public_time timestamptz; capture_time timestamptz;
BEGIN
    SELECT s.cutoff_at, b.knowledge_mode INTO STRICT cutoff_time, replay_mode
    FROM features.snapshots s JOIN analytics.builds b USING (build_id) WHERE s.snapshot_id=NEW.snapshot_id;
    SELECT e.available_at, d.retrieved_at INTO STRICT public_time, capture_time
    FROM operations.evidence e JOIN operations.raw_documents d USING (document_id) WHERE e.evidence_id=NEW.evidence_id;
    IF public_time > cutoff_time OR (replay_mode='captured_replay' AND capture_time > cutoff_time) THEN
        RAISE EXCEPTION 'Input evidence arrived after this snapshot cutoff';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER input_cutoff BEFORE INSERT OR UPDATE ON features.input_evidence
FOR EACH ROW EXECUTE FUNCTION features.check_input_cutoff();

CREATE FUNCTION market_data.check_subject() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE kind text;
BEGIN
    SELECT subject_kind INTO STRICT kind FROM market_data.market_definitions WHERE definition_id=NEW.definition_id;
    IF (kind='match' AND num_nonnulls(NEW.team_id, NEW.player_id) <> 0)
       OR (kind='team' AND (NEW.team_id IS NULL OR NEW.player_id IS NOT NULL))
       OR (kind='player' AND NEW.player_id IS NULL) THEN
        RAISE EXCEPTION 'Market participants do not match the definition';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER market_subject BEFORE INSERT OR UPDATE ON market_data.contracts
FOR EACH ROW EXECUTE FUNCTION market_data.check_subject();

CREATE FUNCTION predictions.check_live_release() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE mode_used text; run_status text; made_at timestamptz; schedule_time timestamptz;
BEGIN
    SELECT r.mode, r.status, f.generated_at, v.kickoff_at INTO STRICT mode_used, run_status, made_at, schedule_time
    FROM predictions.forecasts f JOIN predictions.inference_runs r USING (inference_id)
    JOIN features.snapshots s USING (snapshot_id) JOIN match_data.fixture_versions v USING (fixture_version_id)
    WHERE f.forecast_id=NEW.forecast_id;
    IF mode_used <> 'live' OR run_status <> 'completed' OR NEW.occurred_at < made_at OR
       (NEW.action = 'publish' AND (schedule_time IS NULL OR NEW.occurred_at >= schedule_time)) THEN
        RAISE EXCEPTION 'Public release requires a completed live forecast and valid issue time';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER live_release BEFORE INSERT OR UPDATE ON predictions.publication_events
FOR EACH ROW EXECUTE FUNCTION predictions.check_live_release();

CREATE INDEX evidence_lookup_time ON operations.evidence (available_at, document_id);
CREATE INDEX fixture_history ON match_data.fixture_versions (fixture_id, revision DESC);
CREATE INDEX fixture_home_kickoff ON match_data.fixture_versions (home_team_id, kickoff_at);
CREATE INDEX fixture_away_kickoff ON match_data.fixture_versions (away_team_id, kickoff_at);
CREATE INDEX report_history ON match_data.match_reports (fixture_id, family, scope_key);
CREATE INDEX odds_history ON market_data.quote_snapshots (contract_id, bookmaker_id, quote_time DESC);
CREATE INDEX player_form_lookup ON analytics.player_form (player_id, window_id, build_id);
CREATE INDEX cutoff_lookup ON features.snapshots (fixture_id, cutoff_at DESC);
CREATE INDEX published_lookup ON predictions.publication_events (contract_id, channel, occurred_at DESC);

CREATE FUNCTION features.check_value_type() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE kind text;
BEGIN
    SELECT value_type INTO STRICT kind FROM features.definitions WHERE feature_id=NEW.feature_id;
    IF NEW.missing_reason IS NULL AND
       ((kind='numeric' AND NEW.numeric_value IS NULL) OR
        (kind='categorical' AND NEW.category_value IS NULL) OR
        (kind='boolean' AND NEW.bool_value IS NULL)) THEN
        RAISE EXCEPTION 'Stored value does not match its feature definition';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER feature_value_type BEFORE INSERT OR UPDATE ON features.feature_values
FOR EACH ROW EXECUTE FUNCTION features.check_value_type();

CREATE FUNCTION predictions.check_forecast_inputs() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE s features.snapshots%ROWTYPE; contract market_data.contracts%ROWTYPE;
        required_set bigint;
BEGIN
    SELECT * INTO STRICT s FROM features.snapshots WHERE snapshot_id=NEW.snapshot_id;
    SELECT * INTO STRICT contract FROM market_data.contracts WHERE contract_id=NEW.contract_id;
    SELECT t.feature_set_id INTO STRICT required_set FROM predictions.inference_runs r
    JOIN operations.model_versions m USING (model_id) JOIN operations.training_runs t USING (training_run_id)
    WHERE r.inference_id=NEW.inference_id;
    IF required_set <> s.feature_set_id OR NEW.generated_at < s.computed_at OR
       (s.player_id IS NOT NULL AND s.player_id IS DISTINCT FROM contract.player_id) OR
       (s.team_id IS NOT NULL AND contract.team_id IS NOT NULL AND s.team_id <> contract.team_id) THEN
        RAISE EXCEPTION 'Model, snapshot, subject or generation time is inconsistent';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER forecast_inputs BEFORE INSERT OR UPDATE ON predictions.forecasts
FOR EACH ROW EXECUTE FUNCTION predictions.check_forecast_inputs();

-- One observed score per fixture, report and period with its source time. Competing reports remain visible for reconciliation.
CREATE VIEW match_data.v_score_periods AS
SELECT r.fixture_id, r.report_id, s.period_code, s.home_value, s.away_value,
       r.evidence_id, e.available_at
FROM match_data.scores s
JOIN match_data.match_reports r USING (report_id)
JOIN operations.evidence e USING (evidence_id);

-- One observed selection price with supplier, bookmaker, period semantics and both observation clocks. Filter by the replay policy before computing a benchmark.
CREATE VIEW market_data.v_quote_history AS
SELECT c.fixture_id, c.definition_id, q.contract_id, q.selection_id, s.selection_code,
       b.bookmaker_id, b.quote_snapshot_id, d.source_id, b.quote_time, e.available_at,
       d.retrieved_at, b.timing_label, b.market_state, b.is_complete, q.price_side, q.decimal_odds
FROM market_data.quotes q
JOIN market_data.quote_snapshots b USING (quote_snapshot_id, contract_id)
JOIN market_data.selections s USING (selection_id, contract_id)
JOIN market_data.contracts c USING (contract_id)
JOIN operations.evidence e USING (evidence_id)
JOIN operations.raw_documents d USING (document_id);

-- One observed rate by evaluation, model, cohort and probability band. Empty bins produce a missing rate.
CREATE VIEW analytics.v_calibration AS
SELECT evaluation_id, model_id, cohort_key, lower_bound, upper_bound,
       sample_count, mean_probability, event_count::numeric / NULLIF(sample_count, 0) AS observed_rate
FROM analytics.calibration_bins;

-- One named, typed feature per fixture snapshot, including an explicit missing reason.
CREATE VIEW features.v_snapshot_values AS
SELECT s.snapshot_id, s.fixture_id, s.team_id, s.player_id, s.cutoff_at, d.feature_code, d.version_no,
       v.numeric_value, v.category_value, v.bool_value, v.missing_reason
FROM features.feature_values v
JOIN features.snapshots s USING (snapshot_id, feature_set_id)
JOIN features.definitions d USING (feature_id);

-- Latest active release per contract and channel as of now. To reconstruct a past screen, apply the time cutoff inside the inner query before selecting the latest event.
CREATE VIEW predictions.v_current_publications AS
SELECT contract_id, channel, forecast_id, occurred_at
FROM (
    SELECT DISTINCT ON (contract_id, channel) contract_id, channel, forecast_id, occurred_at, action
    FROM predictions.publication_events
    WHERE occurred_at <= CURRENT_TIMESTAMP
    ORDER BY contract_id, channel, occurred_at DESC
) latest
WHERE action = 'publish';

-- Most recent assessment for each provider, edition, stage and field. Join this to the full list of editions to identify entirely unaudited combinations.
CREATE VIEW operations.v_latest_coverage AS
SELECT DISTINCT ON (edition_id, source_id, family, stage_scope)
       edition_id, source_id, family, stage_scope, assessed_at, coverage_status,
       expected_units, observed_units, unit, evidence_id, notes
FROM operations.coverage_audits
ORDER BY edition_id, source_id, family, stage_scope, assessed_at DESC;

COMMIT;
