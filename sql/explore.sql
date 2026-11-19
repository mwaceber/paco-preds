-- Summary of the verified regulation-time results in the original release.
SELECT competition,
       count(*) AS fixtures,
       count(home_goals_90) AS accepted_scores,
       round(100 * avg((home_goals_90 > away_goals_90)::int), 1) AS home_win_pct,
       round(avg(home_goals_90 + away_goals_90), 2) AS goals_per_match
FROM paco.catalog
GROUP BY competition
ORDER BY competition;

-- Team-level counts can have different coverage from a fixture score.
SELECT competition, sum(accepted_regulation_scores) AS scores,
       sum(lineup_fixtures) AS lineup_fixtures,
       sum(player_shot_fixtures) AS player_shot_fixtures,
       sum(odds_fixtures) AS odds_fixtures
FROM paco.edition_coverage
GROUP BY competition
ORDER BY competition;
