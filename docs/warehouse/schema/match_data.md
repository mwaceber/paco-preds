# match_data

**Fixtures, teamsheets, events and observed performance** · 18 tables and one view

This schema answers what was scheduled, who took part and what actually happened. A stable fixture ties the records together. Two other keys do different work: a fixture version identifies what the schedule looked like at a particular time, and a report identifies the source and revision of a family of football observations.

[Platform design and reading guide](../DATABASE_DESIGN.md)

## Football example

For a European second leg, resolve the edition, applicable stage rules and tie. Read the first leg by its own fixture ID. Retrieve the second leg’s regulation score for 1X2, extra time and shootout separately, and the official advancing team from the tie decision. On an awarded or abandoned match, retain the official status and period-specific evidence.

## Table directory

- [stage_rules](#stage_rules) — One version of the applicable rules for a stage in a specific competition edition.
- [ties](#ties) — One sporting contest linking its legs.
- [fixtures](#fixtures) — One official fixture identity.
- [fixture_source_ids](#fixture_source_ids) — One provider-specific fixture identifier connected to a stable fixture.
- [fixture_versions](#fixture_versions) — One sourced schedule or status revision.
- [match_reports](#match_reports) — One immutable report for one fixture and observation family.
- [scores](#scores) — One score for a defined football period in a score report.
- [tie_decisions](#tie_decisions) — One sourced revision of a tie's official outcome, including administrative awards.
- [team_sheets](#team_sheets) — One team's lineup announcement in one lineup report.
- [lineup_players](#lineup_players) — One named squad member on one team sheet, including unused substitutes.
- [appearances](#appearances) — One player's actual participation according to a post-match report, including known non-appearances.
- [official_assignments](#official_assignments) — One official serving in a particular match role.
- [events](#events) — One ordered event in one revision of an event feed.
- [event_actors](#event_actors) — One participant in an event by role.
- [stat_definitions](#stat_definitions) — One version of a comparable football measure.
- [team_statistics](#team_statistics) — One measured team statistic for one period, report and definition.
- [player_statistics](#player_statistics) — One measured player statistic in a period, e.g.
- [availability_updates](#availability_updates) — One sourced pre-match availability update for a player.

A required column must have a value. An optional column can be null. PostgreSQL generates each primary key. Composite constraints below each table protect relationships that share a fixture, edition, subject or version.

## stage_rules

One version of the applicable rules for a stage in a specific competition edition. Links a fixture to the historical format in force.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `stage_rule_id` | bigint identity | Yes | Primary key for this stage rules record. |
| `edition_id` | bigint | Yes | FK → `football_core.competition_seasons.competition_season_id`. Core competition edition. |
| `stage_code` | text | Yes | Edition-local stage key, e.g. Q1, GROUP, LEAGUE_PHASE, R16 or FINAL. |
| `stage_name` | text | Yes | Published stage name for that edition. |
| `revision` | integer | Yes | Revision of these rules for this stage. |
| `format_code` | text | Yes | round_robin, league_phase, knockout or other documented format. |
| `planned_legs` | smallint | No | Normal number of legs for a knockout tie. |
| `away_goals_rule` | text | Yes | none, regulation_only, including_extra_time, other or unknown. |
| `allows_extra_time` | boolean | No | Whether this stage can use extra time. |
| `allows_shootout` | boolean | No | Whether this stage can use penalties to decide advancement. |
| `ranking_rules` | jsonb | No | Ordered tie-breakers, points scheme and exceptional provisions. |
| `effective_from` | date | No | Date rules took effect where known. |
| `evidence_id` | bigint | Yes | FK → `operations.evidence.evidence_id`. Regulation or archived source for this version. |

**Keys and checks**

- `UNIQUE (edition_id, stage_code, revision)`
- `UNIQUE (stage_rule_id, edition_id)`
- `CHECK (revision > 0 AND planned_legs > 0)`

## ties

One sporting contest linking its legs. A single-leg tie is legitimate and the two fixtures in a two-leg tie can swap home teams.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `tie_id` | bigint identity | Yes | Primary key for this ties record. |
| `edition_id` | bigint | Yes | FK → `football_core.competition_seasons.competition_season_id`. Competition edition holding the tie. |
| `stage_code` | text | Yes | Edition-local round. |
| `tie_key` | text | Yes | Stable bracket slot or curated contest key within the stage. |

**Keys and checks**

- `UNIQUE (edition_id, stage_code, tie_key)`
- `UNIQUE (tie_id, edition_id)`

## fixtures

One official fixture identity. A postponement retains this ID. A separately ordered replay can have its own ID.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `fixture_id` | bigint identity | Yes | Primary key for this fixtures record. |
| `edition_id` | bigint | Yes | FK → `football_core.competition_seasons.competition_season_id`. Competition edition that owns this fixture. |
| `fixture_key` | text | Yes | Immutable internal reconciliation key independent of current kickoff and team spelling. |
| `replay_of_id` | bigint | No | FK → `match_data.fixtures.fixture_id`. Original fixture if this is an official replay. |
| `created_at` | timestamptz | Yes | When the identity was first recorded. |

**Keys and checks**

- `UNIQUE (edition_id, fixture_key)`
- `UNIQUE (fixture_id, edition_id)`
- `CHECK (fixture_id IS DISTINCT FROM replay_of_id)`
- `(edition_id)` references `operations.tracked_editions(edition_id)`.

## fixture_source_ids

One provider-specific fixture identifier connected to a stable fixture.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `mapping_id` | bigint identity | Yes | Primary key for this fixture source ids record. |
| `source_id` | bigint | Yes | FK → `operations.data_sources.source_id`. Provider namespace. |
| `external_id` | text | Yes | Provider's fixture ID including any needed namespace. |
| `fixture_id` | bigint | Yes | FK → `match_data.fixtures.fixture_id`. Canonical fixture. |
| `evidence_id` | bigint | Yes | FK → `operations.evidence.evidence_id`. Evidence used to match the IDs. |

**Keys and checks**

- `UNIQUE (source_id, external_id)`

## fixture_versions

One sourced schedule or status revision. Preserve earlier kickoff, venue, planned sides and bracket assignments.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `fixture_version_id` | bigint identity | Yes | Primary key for this fixture versions record. |
| `fixture_id` | bigint | Yes | FK → `match_data.fixtures.fixture_id`. Stable fixture being described. |
| `edition_id` | bigint | Yes | FK → `football_core.competition_seasons.competition_season_id`. Edition shared with the fixture, stage rules and optional tie. |
| `stage_rule_id` | bigint | Yes | FK → `match_data.stage_rules.stage_rule_id`. Rule version for this fixture. |
| `tie_id` | bigint | No | FK → `match_data.ties.tie_id`. Knockout contest when applicable. |
| `leg_no` | smallint | No | 1 or 2 in a typical tie. Single matches can use 1. |
| `group_code` | text | No | Historic group or pool designation. |
| `matchday` | text | No | Published round or matchday label. |
| `home_team_id` | bigint | No | FK → `football_core.teams.team_id`. Designated home team once known. |
| `away_team_id` | bigint | No | FK → `football_core.teams.team_id`. Designated away team once known. |
| `home_slot` | text | No | Unresolved draw placeholder, e.g. winner of tie A. |
| `away_slot` | text | No | Unresolved draw placeholder for the away side. |
| `venue_id` | bigint | No | FK → `football_core.venues.venue_id`. Actual or scheduled venue in this revision. |
| `neutral_site` | boolean | No | Confirmed neutral designation, unknown allowed. |
| `local_match_date` | date | No | Published local date when time may still be unknown. |
| `kickoff_at` | timestamptz | No | Scheduled kickoff instant when the source gives sufficient precision. |
| `venue_timezone` | text | No | IANA zone used to interpret local kickoff. |
| `status` | text | Yes | scheduled, postponed, live, suspended, abandoned, completed, awarded or cancelled. |
| `revision` | integer | Yes | Candidate revision sequence for this fixture. |
| `evidence_id` | bigint | Yes | FK → `operations.evidence.evidence_id`. Source evidence and time of availability. |

**Keys and checks**

- `UNIQUE (fixture_id, revision)`
- `UNIQUE (fixture_version_id, fixture_id)`
- `UNIQUE (fixture_id, evidence_id)`
- `CHECK (revision > 0 AND (leg_no IS NULL OR leg_no > 0) AND (home_team_id IS NULL OR away_team_id IS NULL OR home_team_id <> away_team_id))`
- `CHECK (status IN ('scheduled','postponed','live','suspended','abandoned','completed','awarded','cancelled'))`
- `(fixture_id, edition_id)` references `match_data.fixtures(fixture_id, edition_id)`.
- `(stage_rule_id, edition_id)` references `match_data.stage_rules(stage_rule_id, edition_id)`.
- `(tie_id, edition_id)` references `match_data.ties(tie_id, edition_id)`.

## match_reports

One immutable report for one fixture and observation family. Each revision replaces the producer's earlier report only for its stated family and scope.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `report_id` | bigint identity | Yes | Primary key for this match reports record. |
| `fixture_id` | bigint | Yes | FK → `match_data.fixtures.fixture_id`. Match to which the evidence belongs. |
| `fixture_version_id` | bigint | Yes | FK → `match_data.fixture_versions.fixture_version_id`. Schedule and participants used to interpret this report. |
| `family` | text | Yes | scores, lineups, appearances, officials, events, team_stats or player_stats. |
| `scope_key` | text | Yes | Stable scope, e.g. full fixture or a named team and period. |
| `completeness` | text | Yes | full, partial or retracted. A full revision lists every observation within its declared scope. |
| `supersedes_id` | bigint | No | FK → `match_data.match_reports.report_id`. Earlier report replaced or withdrawn in this revision. |
| `evidence_id` | bigint | Yes | FK → `operations.evidence.evidence_id`. Source record and supported knowledge time for this report. |

**Keys and checks**

- `UNIQUE (fixture_id, family, scope_key, evidence_id)`
- `UNIQUE (report_id, fixture_id)`
- `CHECK (completeness IN ('full','partial','retracted'))`
- `(fixture_version_id, fixture_id)` references `match_data.fixture_versions(fixture_version_id, fixture_id)`.

## scores

One score for a defined football period in a score report. Regulation score, extra-time goals alone and shootout kicks are separate observations.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `score_id` | bigint identity | Yes | Primary key for this scores record. |
| `report_id` | bigint | Yes | FK → `match_data.match_reports.report_id`. Owning score report. |
| `period_code` | text | Yes | first_half, second_half, regulation, extra_time_only, after_extra_time, shootout or official_award. |
| `home_value` | smallint | Yes | Goals or successful shootout kicks for the designated home side in this period. |
| `away_value` | smallint | Yes | Same measure for the designated away side. |

**Keys and checks**

- `UNIQUE (report_id, period_code)`
- `CHECK (home_value >= 0 AND away_value >= 0)`

## tie_decisions

One sourced revision of a tie's official outcome, including administrative awards.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `decision_id` | bigint identity | Yes | Primary key for this tie decisions record. |
| `tie_id` | bigint | Yes | FK → `match_data.ties.tie_id`. Knockout tie. |
| `qualifying_team_id` | bigint | No | FK → `football_core.teams.team_id`. Official advancing side when decided. |
| `decision_method` | text | Yes | aggregate, away_goals, extra_time, penalties, awarded or pending. |
| `aggregate_a` | smallint | No | Aggregate goals for the explicitly named first reference team. |
| `reference_team_id` | bigint | No | FK → `football_core.teams.team_id`. Team to which aggregate_a refers, independent of second-leg home designation. |
| `aggregate_b` | smallint | No | Aggregate goals for the other side. |
| `evidence_id` | bigint | Yes | FK → `operations.evidence.evidence_id`. Official decision or subsequent correction. |

**Keys and checks**

- `UNIQUE (tie_id, evidence_id)`
- `CHECK (aggregate_a >= 0 AND aggregate_b >= 0)`

## team_sheets

One team's lineup announcement in one lineup report. Predicted and confirmed sheets can coexist across reports.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `sheet_id` | bigint identity | Yes | Primary key for this team sheets record. |
| `report_id` | bigint | Yes | FK → `match_data.match_reports.report_id`. Lineup report containing this edition. |
| `team_id` | bigint | Yes | FK → `football_core.teams.team_id`. Announcing side. |
| `manager_id` | bigint | No | FK → `football_core.managers.manager_id`. Manager in charge as reported for the match. |
| `formation` | text | No | Published formation, e.g. 4-3-3. |
| `sheet_status` | text | Yes | projected, provisional or confirmed. |

**Keys and checks**

- `UNIQUE (report_id, team_id)`
- `CHECK (sheet_status IN ('projected','provisional','confirmed'))`

## lineup_players

One named squad member on one team sheet, including unused substitutes.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `lineup_player_id` | bigint identity | Yes | Primary key for this lineup players record. |
| `sheet_id` | bigint | Yes | FK → `match_data.team_sheets.sheet_id`. Team and announcement version. |
| `player_id` | bigint | Yes | FK → `football_core.players.player_id`. Stable player identity. |
| `selection_role` | text | Yes | starter, bench or reserve. |
| `position_code` | text | No | Source-normalised tactical position for this team sheet. |
| `shirt_number` | smallint | No | Number worn for this fixture. |
| `is_captain` | boolean | No | Confirmed captaincy status if supplied. |

**Keys and checks**

- `UNIQUE (sheet_id, player_id)`
- `CHECK (selection_role IN ('starter','bench','reserve'))`

## appearances

One player's actual participation according to a post-match report, including known non-appearances.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `appearance_id` | bigint identity | Yes | Primary key for this appearances record. |
| `report_id` | bigint | Yes | FK → `match_data.match_reports.report_id`. Appearance report. |
| `team_id` | bigint | Yes | FK → `football_core.teams.team_id`. Represented team on the match date. |
| `player_id` | bigint | Yes | FK → `football_core.players.player_id`. Player whose participation was reported. |
| `participation` | text | Yes | starter, used_sub or unused_sub. |
| `regulation_minutes` | numeric | No | Minutes under the documented regulation-time convention. |
| `extra_minutes` | numeric | No | Additional minutes played in extra time. |
| `minutes_method` | text | Yes | Provider's convention for stoppage time, rounding and substituted players. |
| `position_code` | text | No | Primary role in this appearance. |

**Keys and checks**

- `UNIQUE (report_id, player_id)`
- `CHECK (participation IN ('starter','used_sub','unused_sub') AND regulation_minutes >= 0 AND extra_minutes >= 0)`

## official_assignments

One official serving in a particular match role.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `assignment_id` | bigint identity | Yes | Primary key for this official assignments record. |
| `report_id` | bigint | Yes | FK → `match_data.match_reports.report_id`. Match officials report or announcement. |
| `referee_id` | bigint | Yes | FK → `football_core.referees.referee_id`. Official's core identity. |
| `role_code` | text | Yes | Referee, assistant_1, assistant_2, fourth, VAR, AVAR or other published slot. |

**Keys and checks**

- `UNIQUE (report_id, role_code)`

## events

One ordered event in one revision of an event feed. Store original coordinates, clock convention and event qualifiers for faithful interpretation.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `event_id` | bigint identity | Yes | Primary key for this events record. |
| `report_id` | bigint | Yes | FK → `match_data.match_reports.report_id`. Complete or explicitly partial event report. |
| `event_key` | text | Yes | Stable source event identifier or deterministic within-report key. |
| `sequence_no` | integer | Yes | Feed ordering when multiple events share a minute. |
| `period_code` | text | Yes | Regulation half, extra-time half or shootout. |
| `minute` | smallint | No | Reported clock minute base. |
| `added_minute` | smallint | No | Stoppage-time increment, e.g. 3 in 90+3. |
| `second` | smallint | No | Seconds component where available. |
| `team_id` | bigint | No | FK → `football_core.teams.team_id`. Team credited under the provider's event definition. |
| `event_type` | text | Yes | Goal, shot, substitution, card, corner, foul, VAR decision or another mapped event. |
| `outcome_code` | text | No | Outcome, e.g. saved, second_yellow, straight_red or overturned. |
| `x` | numeric | No | Source pitch coordinate, interpreted using the feed's convention. |
| `y` | numeric | No | Source pitch coordinate along the other axis. |
| `qualifiers` | jsonb | No | Event-specific attributes, coordinate system and source-linked event keys. |

**Keys and checks**

- `UNIQUE (report_id, event_key)`
- `UNIQUE (report_id, sequence_no)`
- `CHECK (minute >= 0 AND added_minute >= 0 AND second BETWEEN 0 AND 59)`

## event_actors

One participant in an event by role. A substitution has incoming and outgoing players, while a goal can have a scorer and an assister.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `actor_id` | bigint identity | Yes | Primary key for this event actors record. |
| `event_id` | bigint | Yes | FK → `match_data.events.event_id`. Parent event. |
| `player_id` | bigint | Yes | FK → `football_core.players.player_id`. Player appearing in this role. |
| `role_code` | text | Yes | Shooter, assister, player_on, player_off, booked or another defined role. |

**Keys and checks**

- `UNIQUE (event_id, player_id, role_code)`

## stat_definitions

One version of a comparable football measure. A total shot, shot on target, xG estimate and booking point have different definitions.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `stat_id` | bigint identity | Yes | Primary key for this stat definitions record. |
| `stat_code` | text | Yes | Short stable measure name. |
| `version_no` | integer | Yes | Definition version. |
| `unit` | text | Yes | Count, minutes, proportion, points or expected goals. |
| `definition` | text | Yes | Includes inclusions, exclusions and applicable periods. |
| `aggregation` | text | Yes | Additive, rate, weighted average or supplier estimate. |

**Keys and checks**

- `UNIQUE (stat_code, version_no)`

## team_statistics

One measured team statistic for one period, report and definition. Absence of an observation conveys unknown coverage.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `observation_id` | bigint identity | Yes | Primary key for this team statistics record. |
| `report_id` | bigint | Yes | FK → `match_data.match_reports.report_id`. Team-statistics report. |
| `team_id` | bigint | Yes | FK → `football_core.teams.team_id`. Side measured. |
| `stat_id` | bigint | Yes | FK → `match_data.stat_definitions.stat_id`. Exact measure version. |
| `period_code` | text | Yes | Regulation, first half, extra time or another explicit interval. |
| `value` | numeric | Yes | Observed quantity, including observed zero. |

**Keys and checks**

- `UNIQUE (report_id, team_id, stat_id, period_code)`

## player_statistics

One measured player statistic in a period, e.g. two regulation shots on target.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `observation_id` | bigint identity | Yes | Primary key for this player statistics record. |
| `report_id` | bigint | Yes | FK → `match_data.match_reports.report_id`. Player-statistics report. |
| `team_id` | bigint | Yes | FK → `football_core.teams.team_id`. Side represented in this fixture. |
| `player_id` | bigint | Yes | FK → `football_core.players.player_id`. Player measured. |
| `stat_id` | bigint | Yes | FK → `match_data.stat_definitions.stat_id`. Versioned measure. |
| `period_code` | text | Yes | Observation interval. |
| `value` | numeric | Yes | Observed quantity, including observed zero. |

**Keys and checks**

- `UNIQUE (report_id, player_id, stat_id, period_code)`

## availability_updates

One sourced pre-match availability update for a player. Important for shots and minutes when the final lineup is still unknown.

| Column | PostgreSQL type | Required | Relationship and meaning |
| --- | --- | --- | --- |
| `availability_id` | bigint identity | Yes | Primary key for this availability updates record. |
| `player_id` | bigint | Yes | FK → `football_core.players.player_id`. Player named in the update. |
| `team_id` | bigint | Yes | FK → `football_core.teams.team_id`. Relevant club. |
| `fixture_id` | bigint | No | FK → `match_data.fixtures.fixture_id`. Fixture-specific update if known. |
| `edition_id` | bigint | No | FK → `football_core.competition_seasons.competition_season_id`. Applicable competition edition, e.g. a competition-specific suspension. |
| `availability_status` | text | Yes | Available, doubtful, injured, suspended, rested or unknown. |
| `effective_from` | date | Yes | First applicable date reported. |
| `expected_until` | date | No | Expected return or end date when known at publication. |
| `evidence_id` | bigint | Yes | FK → `operations.evidence.evidence_id`. Dated public squad or availability announcement. |

**Keys and checks**

- `UNIQUE NULLS NOT DISTINCT (player_id, team_id, fixture_id, edition_id, evidence_id)`
- `CHECK (expected_until >= effective_from)`

## View · v_score_periods

One observed score per fixture, report and period with its source time. Competing reports remain visible for reconciliation.

```sql
SELECT r.fixture_id, r.report_id, s.period_code, s.home_value, s.away_value,
       r.evidence_id, e.available_at
FROM match_data.scores s
JOIN match_data.match_reports r USING (report_id)
JOIN operations.evidence e USING (evidence_id)
```

## Rules for the writer and publisher

The importer validates that reporting teams are fixture participants, assigns the correct report family, and checks manager and player affiliations against date-effective core data. Keep actual matchday evidence for valid exceptions such as emergency registrations. A report replacing an earlier one must concern the same publisher, fixture, family and scope. If a partial revision removes an event, preserve that fact explicitly in the next selected event set. For a stage catalogue already in core, map stage_code to its canonical key and keep only edition-specific rules here.
