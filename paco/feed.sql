CREATE SCHEMA IF NOT EXISTS paco_feed;
CREATE TABLE IF NOT EXISTS paco_feed.snapshot (
    snapshot_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sha256 text NOT NULL UNIQUE CHECK(length(sha256) = 64),
    size_bytes bigint NOT NULL CHECK(size_bytes >= 0),
    relative_path text NOT NULL
);
CREATE TABLE IF NOT EXISTS paco_feed.run (
    run_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source text NOT NULL, competition text NOT NULL, url text NOT NULL,
    started_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    fetched_at timestamptz, finished_at timestamptz, status text NOT NULL DEFAULT 'running',
    snapshot_id bigint REFERENCES paco_feed.snapshot, applied int NOT NULL DEFAULT 0,
    unchanged int NOT NULL DEFAULT 0, quarantined int NOT NULL DEFAULT 0, error text
);
CREATE INDEX IF NOT EXISTS feed_runs_by_url ON paco_feed.run(url,run_id DESC);
CREATE TABLE IF NOT EXISTS paco_feed.quarantine (
    issue_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id bigint NOT NULL REFERENCES paco_feed.run, row_key text NOT NULL, reason text NOT NULL,
    payload jsonb NOT NULL, resolved_at timestamptz
);
CREATE SEQUENCE IF NOT EXISTS paco_feed.new_fixture_id START WITH 8000000000;
CREATE TABLE IF NOT EXISTS paco_feed.fixture (
    LIKE paco.catalog INCLUDING DEFAULTS,
    PRIMARY KEY(fixture_id), home_team_id bigint NOT NULL REFERENCES football_core.teams,
    away_team_id bigint NOT NULL REFERENCES football_core.teams,
    updated_at timestamptz NOT NULL, CHECK(home_team_id <> away_team_id)
);
CREATE INDEX IF NOT EXISTS feed_fixture_by_pair ON paco_feed.fixture(edition_id,home_team_id,away_team_id);
CREATE TABLE IF NOT EXISTS paco_feed.fixture_map (
    source text NOT NULL, external_id text NOT NULL, fixture_id bigint NOT NULL,
    PRIMARY KEY(source,external_id)
);
CREATE TABLE IF NOT EXISTS paco_feed.alias (
    source text NOT NULL, competition text NOT NULL, provider_name text NOT NULL,
    team_id bigint NOT NULL REFERENCES football_core.teams,
    PRIMARY KEY(source,competition,provider_name)
);
CREATE TABLE IF NOT EXISTS paco_feed.player_map (
    source text NOT NULL, external_id text NOT NULL,
    player_id bigint NOT NULL REFERENCES football_core.players,
    PRIMARY KEY(source,external_id)
);
CREATE TABLE IF NOT EXISTS paco_feed.observation (
    observation_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    fixture_id bigint NOT NULL REFERENCES paco_feed.fixture,
    source text NOT NULL, stream text NOT NULL, run_id bigint NOT NULL REFERENCES paco_feed.run,
    fetched_at timestamptz NOT NULL, payload jsonb NOT NULL
);
CREATE INDEX IF NOT EXISTS feed_observation_recent ON paco_feed.observation(fixture_id,source,stream,fetched_at DESC, observation_id DESC);
CREATE TABLE IF NOT EXISTS paco_feed.team_observation (
    observation_id bigint NOT NULL REFERENCES paco_feed.observation, fixture_id bigint NOT NULL,
    team_id bigint NOT NULL REFERENCES football_core.teams, side text NOT NULL CHECK(side IN ('home','away')),
    stat_code text NOT NULL, value numeric NOT NULL CHECK(value >= 0),
    PRIMARY KEY(observation_id,team_id,stat_code)
);
CREATE INDEX IF NOT EXISTS feed_team_lookup ON paco_feed.team_observation(fixture_id,team_id,stat_code);
CREATE TABLE IF NOT EXISTS paco_feed.player_observation (
    observation_id bigint NOT NULL REFERENCES paco_feed.observation, fixture_id bigint NOT NULL,
    team_id bigint NOT NULL REFERENCES football_core.teams, external_player_id text NOT NULL, player_name text,
    stat_code text NOT NULL, value numeric NOT NULL CHECK(value >= 0),
    PRIMARY KEY(observation_id,team_id,external_player_id,stat_code)
);
CREATE TABLE IF NOT EXISTS paco_feed.lineup_observation (
    observation_id bigint NOT NULL REFERENCES paco_feed.observation, fixture_id bigint NOT NULL,
    team_id bigint NOT NULL REFERENCES football_core.teams, external_player_id text NOT NULL, player_name text,
    selection_role text NOT NULL, position text,
    PRIMARY KEY(observation_id,team_id,external_player_id)
);
CREATE OR REPLACE VIEW paco_feed.effective_fixtures AS
SELECT c.* FROM paco.catalog c WHERE NOT EXISTS(SELECT 1 FROM paco_feed.fixture f WHERE f.fixture_id=c.fixture_id)
UNION ALL SELECT fixture_id,edition_id,competition,season,local_match_date,kickoff_utc,stage,matchday,
    home_team,away_team,venue,status,home_goals_90,away_goals_90,fixture_sources,fixture_source_families,
    agreeing_score_source_families,score_report_id,score_evidence_id,score_basis FROM paco_feed.fixture;
CREATE OR REPLACE VIEW paco_feed.fixture_identity AS
SELECT fixture_id,home_team_id,away_team_id FROM paco_feed.fixture;
CREATE OR REPLACE VIEW paco_feed.team_stats AS
SELECT DISTINCT ON(t.fixture_id,t.team_id,t.stat_code) t.fixture_id,t.team_id,t.stat_code,t.value,t.side,
    o.fetched_at,o.source,r.snapshot_id FROM paco_feed.team_observation t
JOIN paco_feed.observation o USING(observation_id) JOIN paco_feed.run r USING(run_id)
ORDER BY t.fixture_id,t.team_id,t.stat_code,o.fetched_at DESC,o.observation_id DESC;
CREATE OR REPLACE VIEW paco_feed.player_stats AS
SELECT DISTINCT ON(p.fixture_id,p.team_id,o.source,p.external_player_id,p.stat_code)
    p.fixture_id,p.team_id,m.player_id,p.external_player_id,p.player_name,p.stat_code,p.value,o.fetched_at,o.source,r.snapshot_id
FROM paco_feed.player_observation p JOIN paco_feed.observation o USING(observation_id)
JOIN paco_feed.run r USING(run_id) LEFT JOIN paco_feed.player_map m ON m.source=o.source AND m.external_id=p.external_player_id
ORDER BY p.fixture_id,p.team_id,o.source,p.external_player_id,p.stat_code,o.fetched_at DESC,o.observation_id DESC;
CREATE OR REPLACE VIEW paco_feed.lineups AS
SELECT DISTINCT ON(l.fixture_id,l.team_id,o.source,l.external_player_id)
    l.fixture_id,l.team_id,m.player_id,l.external_player_id,l.player_name,l.selection_role,l.position,o.fetched_at,o.source,r.snapshot_id
FROM paco_feed.lineup_observation l JOIN paco_feed.observation o USING(observation_id)
JOIN paco_feed.run r USING(run_id) LEFT JOIN paco_feed.player_map m ON m.source=o.source AND m.external_id=l.external_player_id
ORDER BY l.fixture_id,l.team_id,o.source,l.external_player_id,o.fetched_at DESC,o.observation_id DESC;
CREATE TABLE IF NOT EXISTS paco_feed.hook_state (
    name text PRIMARY KEY, last_success timestamptz NOT NULL, last_observation_id bigint NOT NULL
);
CREATE TABLE IF NOT EXISTS paco_feed.fixture_review (
    source text NOT NULL, edition_id bigint NOT NULL REFERENCES football_core.competition_seasons,
    day date NOT NULL, home_key text NOT NULL, away_key text NOT NULL, fixture_id bigint NOT NULL,
    approved_home_goals integer, approved_away_goals integer,
    issue_id bigint NOT NULL REFERENCES paco_feed.quarantine, reference text NOT NULL,
    reviewed_by text NOT NULL DEFAULT current_user, reviewed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    CHECK ((approved_home_goals IS NULL) = (approved_away_goals IS NULL)),
    PRIMARY KEY(source,edition_id,day,home_key,away_key)
);
CREATE OR REPLACE VIEW paco_feed.observed_odds AS
SELECT o.fixture_id,p.key AS price_label,(p.value #>> '{}')::numeric AS decimal_odds,
    o.fetched_at,o.source,r.snapshot_id FROM paco_feed.observation o JOIN paco_feed.run r USING(run_id)
CROSS JOIN LATERAL jsonb_each(coalesce(o.payload->'prices','{}'::jsonb)) p;
CREATE OR REPLACE VIEW paco_feed.lineups AS
WITH sheets AS (
    SELECT DISTINCT ON(l.fixture_id,l.team_id,o.source) l.fixture_id,l.team_id,o.source,o.observation_id
    FROM paco_feed.lineup_observation l JOIN paco_feed.observation o USING(observation_id)
    ORDER BY l.fixture_id,l.team_id,o.source,o.fetched_at DESC,o.observation_id DESC
)
SELECT l.fixture_id,l.team_id,m.player_id,l.external_player_id,l.player_name,l.selection_role,l.position,o.fetched_at,o.source,r.snapshot_id
FROM sheets s JOIN paco_feed.lineup_observation l USING(fixture_id,team_id,observation_id)
JOIN paco_feed.observation o USING(observation_id) JOIN paco_feed.run r USING(run_id)
LEFT JOIN paco_feed.player_map m ON m.source=o.source AND m.external_id=l.external_player_id;
CREATE TABLE IF NOT EXISTS paco_feed.mapping_audit (
    audit_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, kind text NOT NULL, source text NOT NULL,
    lookup_key text NOT NULL, canonical_id bigint NOT NULL, reference text NOT NULL,
    reviewed_by text NOT NULL DEFAULT current_user, reviewed_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
