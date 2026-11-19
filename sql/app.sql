\set ON_ERROR_STOP on
BEGIN;
CREATE SCHEMA IF NOT EXISTS paco;
CREATE TABLE IF NOT EXISTS paco.catalog (
 fixture_id bigint primary key, edition_id bigint not null, competition text not null, season text not null,
 local_match_date date, kickoff_utc timestamptz, stage text, matchday text, home_team text not null, away_team text not null,
 venue text, status text not null, home_goals_90 int, away_goals_90 int, fixture_sources text,
 fixture_source_families int, agreeing_score_source_families int, score_report_id bigint, score_evidence_id bigint, score_basis text
);
SELECT NOT EXISTS (SELECT FROM paco.catalog) AS needs_catalog \gset
\if :needs_catalog
\copy paco.catalog FROM 'audit/match_index.csv' WITH (FORMAT CSV, HEADER MATCH)
\endif
CREATE INDEX IF NOT EXISTS catalog_by_date ON paco.catalog(status,local_match_date,fixture_id);
CREATE INDEX IF NOT EXISTS fact_team_fixture_idx ON analytics.team_match_facts(fixture_id);
CREATE INDEX IF NOT EXISTS fact_player_fixture_idx ON analytics.player_match_facts(fixture_id);
CREATE TABLE IF NOT EXISTS paco.model_runs (
 version text primary key, generated_at timestamptz not null, active boolean not null default false,
 evaluation jsonb not null, imported_at timestamptz not null default now()
);
CREATE UNIQUE INDEX IF NOT EXISTS one_active_run ON paco.model_runs(active) WHERE active;
CREATE TABLE IF NOT EXISTS paco.forecast (
 id bigint generated always as identity primary key, version text not null references paco.model_runs,
 fixture_id bigint not null, market text not null, subject_kind text not null, subject_id text not null default '',
 issued_at timestamptz not null, details jsonb not null,
 unique(version, fixture_id, market, subject_kind, subject_id,issued_at)
);
CREATE INDEX IF NOT EXISTS forecast_fixture ON paco.forecast (fixture_id,version);
CREATE TABLE IF NOT EXISTS paco.edition_coverage (
 edition_id bigint primary key,competition text,season text,fixtures int,completed int,scheduled int,
 accepted_regulation_scores int,fixtures_matched_across_publishers int,scores_agreeing_across_publishers int,
 lineup_fixtures int,appearance_fixtures int,player_shot_fixtures int,odds_fixtures int,
 completed_without_accepted_regulation_score int,scores_reconciled_from_goal_events int,official_score_spot_checks int
);
SELECT NOT EXISTS (SELECT FROM paco.edition_coverage) AS needs_coverage \gset
\if :needs_coverage
\copy paco.edition_coverage FROM 'audit/edition_coverage.csv' WITH (FORMAT CSV, HEADER MATCH)
\endif
COMMIT;
CREATE TABLE IF NOT EXISTS paco.settlement (
 id bigint generated always as identity primary key,
 forecast_id bigint not null references paco.forecast,
 observed_label text, observed_value numeric, evidence text not null,
 settled_at timestamptz not null default clock_timestamp(), log_loss double precision, absolute_error double precision,
 unique(forecast_id,evidence)
);
CREATE INDEX IF NOT EXISTS settlement_latest ON paco.settlement(forecast_id,settled_at desc,id desc);
CREATE INDEX IF NOT EXISTS match_fixture_source_idx ON match_data.fixture_source_ids(fixture_id);
CREATE INDEX IF NOT EXISTS historical_forecast_fixture_idx ON predictions.forecasts(fixture_id);
