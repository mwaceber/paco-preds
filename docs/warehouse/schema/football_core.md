# Football core

This release reconstructs the 22-table core and its team-season participation view from the available design discussion and the owner’s request. It supplies the six identity keys required by the downstream schemas. All dates in an observed interval refer to the evidence in this release. Formal start and end dates remain separate.

| Table | What one record represents |
| --- | --- |
| [confederations](#confederations) | One governing confederation. European competition editions in this release link to UEFA. |
| [countries](#countries) | One source-recognised country or football jurisdiction. Home nations can be distinct football jurisdictions without separate ISO country codes. |
| [competitions](#competitions) | One persistent competition identity shared across seasons, sponsors and historical names. |
| [competition_aliases](#competition_aliases) | One attested name for a competition. The original Europa Conference League name links to the current competition ID. |
| [seasons](#seasons) | One European season label and its two calendar years. A label alone cannot identify a competition edition. |
| [competition_seasons](#competition_seasons) | One competition in one season. This is the parent of an edition’s fixtures, entries, coverage and standings. |
| [teams](#teams) | One resolved senior club identity, reused across domestic and European competitions where the provider or match evidence supports that link. |
| [team_aliases](#team_aliases) | One source spelling linked to a team. Names are evidence for identification and may be shared by different teams or change over time. |
| [team_competition_entries](#team_competition_entries) | One team observed in one competition edition. The first and last fixture dates bound the observations. |
| [venues](#venues) | One identified ground label in the archive. A historical stadium spelling is retained. Ground identity can require further city or coordinate evidence when names coincide. |
| [venue_aliases](#venue_aliases) | One venue label used by a source. This keeps future verified renamings separate from the original match record. |
| [team_venue_usage](#team_venue_usage) | One ground observed for a designated home side in an edition. This includes temporary grounds and can include neutral fixtures. |
| [managers](#managers) | One manager identity at the resolution supported by the source. Where only a display name is supplied, namesakes remain a data-quality risk. |
| [team_manager_appointments](#team_manager_appointments) | One consecutive sequence of matchday managerial observations for a club. A different observed manager ends the sequence. Formal appointment dates require separate evidence. |
| [players](#players) | One player identity. Published player IDs anchor the row. Some shot providers require separate identities where a cross-provider match cannot be established. |
| [player_aliases](#player_aliases) | One source-provided player display name. Multiple players can share a spelling. |
| [player_positions](#player_positions) | One observed playing position and, where supplied, the broader position group. |
| [player_position_assignments](#player_position_assignments) | One provider’s profile position for a player at capture. A historical matchday position belongs on its own team sheet. |
| [team_player_memberships](#team_player_memberships) | One player observed with one team in one edition. Appearances and submitted lineups establish the observed interval. |
| [referees](#referees) | One identified match official. A name-only record may need additional identity evidence when two officials share a name. |
| [external_entity_ids](#external_entity_ids) | One source-native identifier mapped to a canonical entity of the stated type. Keys are scoped to the provider and entity type. |
| [transfers](#transfers) | One dated movement with at least one in-scope club and a player observed in the archive. External club IDs retain the other endpoint when it falls outside the archive. |

## confederations

One governing confederation. European competition editions in this release link to UEFA.

| Column | PostgreSQL type | Required | Meaning |
| --- | --- | --- | --- |
| confederation_id | bigint | Yes | Primary key for this record. |
| confederation_code | text | Yes | Confederation code. |
| confederation_name | text | Yes | Confederation name. |
| headquarters_country_id | bigint | No | Headquarters country id. References football_core.countries(country_id). |
| website_url | text | No | Website url. |
| created_at | timestamptz | Yes | Time this release created the record. |

## countries

One source-recognised country or football jurisdiction. Home nations can be distinct football jurisdictions without separate ISO country codes.

| Column | PostgreSQL type | Required | Meaning |
| --- | --- | --- | --- |
| country_id | bigint | Yes | Primary key for this record. |
| country_name | text | Yes | Country name. |
| official_name | text | No | Formal jurisdiction name when matched to the ISO reference. |
| iso_alpha2 | text | No | ISO 3166 two-letter code where available. |
| iso_alpha3 | text | No | ISO 3166 three-letter code where available. |
| iso_numeric | text | No | ISO numeric code preserved as text, including leading zeros. |
| confederation_id | bigint | No | Confederation id. References football_core.confederations(confederation_id). |
| is_active | boolean | No | Confirmed current activity where independently supported. |
| created_at | timestamptz | Yes | Time this release created the record. |
| updated_at | timestamptz | Yes | Time this release last wrote the record. |

## competitions

One persistent competition identity shared across seasons, sponsors and historical names.

| Column | PostgreSQL type | Required | Meaning |
| --- | --- | --- | --- |
| competition_id | bigint | Yes | Primary key for this record. |
| competition_code | text | Yes | Competition code. |
| competition_name | text | Yes | Competition name. |
| country_id | bigint | No | Country or football jurisdiction relevant to this entity. References football_core.countries(country_id). |
| confederation_id | bigint | No | Confederation id. References football_core.confederations(confederation_id). |
| competition_type | text | Yes | Domestic league or continental cup in this scope. |
| gender | text | Yes | Competition or team classification supplied by the scope. |
| tier | integer | No | Domestic pyramid tier when applicable. |

## competition_aliases

One attested name for a competition. The original Europa Conference League name links to the current competition ID.

| Column | PostgreSQL type | Required | Meaning |
| --- | --- | --- | --- |
| competition_alias_id | bigint | Yes | Primary key for this record. |
| competition_id | bigint | Yes | Competition id. References football_core.competitions(competition_id). |
| alias_name | text | Yes | Alias name. |
| source_id | bigint | No | Source id. References operations.data_sources(source_id). |

## seasons

One European season label and its two calendar years. A label alone cannot identify a competition edition.

| Column | PostgreSQL type | Required | Meaning |
| --- | --- | --- | --- |
| season_id | bigint | Yes | Primary key for this record. |
| season_label | text | Yes | Conventional season label such as 2025/26. |
| start_year | integer | Yes | Start year. |
| end_year | integer | Yes | End year. |

## competition_seasons

One competition in one season. This is the parent of an edition’s fixtures, entries, coverage and standings.

| Column | PostgreSQL type | Required | Meaning |
| --- | --- | --- | --- |
| competition_season_id | bigint | Yes | Primary key for this record. |
| competition_id | bigint | Yes | Competition id. References football_core.competitions(competition_id). |
| season_id | bigint | Yes | Season id. References football_core.seasons(season_id). |
| edition_label | text | Yes | Competition name and season label. |
| status | text | Yes | Edition state at the capture date, including curtailed and ongoing. |

## teams

One resolved senior club identity, reused across domestic and European competitions where the provider or match evidence supports that link.

| Column | PostgreSQL type | Required | Meaning |
| --- | --- | --- | --- |
| team_id | bigint | Yes | Primary key for this record. |
| team_name | text | Yes | Team name. |
| short_name | text | No | Short display form when known. |
| team_code | text | No | Abbreviated club code where verified. |
| country_id | bigint | No | Country or football jurisdiction relevant to this entity. References football_core.countries(country_id). |
| founded_year | integer | No | Founded year. |
| team_type | text | Yes | Football side category, such as CLUB. |
| gender | text | Yes | Competition or team classification supplied by the scope. |
| age_group | text | No | Senior or age-limited side classification. |
| parent_team_id | bigint | No | Parent team id. References football_core.teams(team_id). |
| primary_venue_id | bigint | No | Known main ground, distinct from a particular fixture venue. References football_core.venues(venue_id). |
| logo_url | text | No | Logo url. |
| website_url | text | No | Website url. |
| is_active | boolean | No | Confirmed current activity where independently supported. |
| created_at | timestamptz | Yes | Time this release created the record. |
| updated_at | timestamptz | Yes | Time this release last wrote the record. |

## team_aliases

One source spelling linked to a team. Names are evidence for identification and may be shared by different teams or change over time.

| Column | PostgreSQL type | Required | Meaning |
| --- | --- | --- | --- |
| team_alias_id | bigint | Yes | Primary key for this record. |
| team_id | bigint | Yes | Team id. References football_core.teams(team_id). |
| alias_name | text | Yes | Alias name. |
| alias_type | text | Yes | Meaning of this spelling in the source. |
| source_id | bigint | No | Source id. References operations.data_sources(source_id). |
| valid_from | date | No | Documented effective start, if known. |
| valid_to | date | No | Documented effective end, if known. |

## team_competition_entries

One team observed in one competition edition. The first and last fixture dates bound the observations.

| Column | PostgreSQL type | Required | Meaning |
| --- | --- | --- | --- |
| entry_id | bigint | Yes | Primary key for this record. |
| team_id | bigint | Yes | Team id. References football_core.teams(team_id). |
| competition_season_id | bigint | Yes | Competition season id. References football_core.competition_seasons(competition_season_id). |
| first_observed_date | date | Yes | Earliest included observation in this group. |
| last_observed_date | date | Yes | Latest included observation in this group. |
| observed_fixtures | integer | Yes | Count of observed fixtures involving this team in this edition. |

## venues

One identified ground label in the archive. A historical stadium spelling is retained. Ground identity can require further city or coordinate evidence when names coincide.

| Column | PostgreSQL type | Required | Meaning |
| --- | --- | --- | --- |
| venue_id | bigint | Yes | Primary key for this record. |
| venue_name | text | Yes | Venue name. |
| short_name | text | No | Short display form when known. |
| country_id | bigint | No | Country or football jurisdiction relevant to this entity. References football_core.countries(country_id). |
| city | text | No | Municipality of the ground if established. |
| address | text | No | Published ground address if established. |
| latitude | numeric | No | Latitude in decimal degrees. |
| longitude | numeric | No | Longitude in decimal degrees. |
| identity_scope | text | Yes | Qualification on how the venue was identified. |
| created_at | timestamptz | Yes | Time this release created the record. |
| updated_at | timestamptz | Yes | Time this release last wrote the record. |

## venue_aliases

One venue label used by a source. This keeps future verified renamings separate from the original match record.

| Column | PostgreSQL type | Required | Meaning |
| --- | --- | --- | --- |
| venue_alias_id | bigint | Yes | Primary key for this record. |
| venue_id | bigint | Yes | Venue id. References football_core.venues(venue_id). |
| alias_name | text | Yes | Alias name. |
| source_id | bigint | Yes | Source id. References operations.data_sources(source_id). |

## team_venue_usage

One ground observed for a designated home side in an edition. This includes temporary grounds and can include neutral fixtures.

| Column | PostgreSQL type | Required | Meaning |
| --- | --- | --- | --- |
| usage_id | bigint | Yes | Primary key for this record. |
| team_id | bigint | Yes | Team id. References football_core.teams(team_id). |
| venue_id | bigint | Yes | Venue id. References football_core.venues(venue_id). |
| competition_season_id | bigint | Yes | Competition season id. References football_core.competition_seasons(competition_season_id). |
| first_observed_date | date | Yes | Earliest included observation in this group. |
| last_observed_date | date | Yes | Latest included observation in this group. |
| designated_home_fixtures | integer | Yes | Count of fixtures carrying this side’s home designation at the venue. |

## managers

One manager identity at the resolution supported by the source. Where only a display name is supplied, namesakes remain a data-quality risk.

| Column | PostgreSQL type | Required | Meaning |
| --- | --- | --- | --- |
| manager_id | bigint | Yes | Primary key for this record. |
| first_name | text | No | First name. |
| last_name | text | No | Last name. |
| full_name | text | Yes | Full name. |
| known_as | text | No | Documented alternative personal display form. |
| date_of_birth | date | No | Date of birth. |
| nationality_id | bigint | No | Nationality id. References football_core.countries(country_id). |
| photo_url | text | No | Photo url. |
| created_at | timestamptz | Yes | Time this release created the record. |
| updated_at | timestamptz | Yes | Time this release last wrote the record. |

## team_manager_appointments

One consecutive sequence of matchday managerial observations for a club. A different observed manager ends the sequence. Formal appointment dates require separate evidence.

| Column | PostgreSQL type | Required | Meaning |
| --- | --- | --- | --- |
| appointment_id | bigint | Yes | Primary key for this record. |
| team_id | bigint | Yes | Team id. References football_core.teams(team_id). |
| manager_id | bigint | Yes | Manager id. References football_core.managers(manager_id). |
| role | text | Yes | Observed or documented managerial role. |
| start_date | date | No | Documented start of the appointment, if known. |
| end_date | date | No | Documented end of the appointment, if known. |
| is_caretaker | boolean | No | Whether the source explicitly confirms a caretaker role. |
| first_observed_date | date | Yes | Earliest included observation in this group. |
| last_observed_date | date | Yes | Latest included observation in this group. |
| observation_count | integer | Yes | Number of supporting matchday observations. |
| created_at | timestamptz | Yes | Time this release created the record. |

## players

One player identity. Published player IDs anchor the row. Some shot providers require separate identities where a cross-provider match cannot be established.

| Column | PostgreSQL type | Required | Meaning |
| --- | --- | --- | --- |
| player_id | bigint | Yes | Primary key for this record. |
| first_name | text | No | First name. |
| middle_name | text | No | Middle name. |
| last_name | text | No | Last name. |
| full_name | text | Yes | Full name. |
| known_as | text | No | Documented alternative personal display form. |
| date_of_birth | date | No | Date of birth. |
| country_of_birth_id | bigint | No | Country of birth id. References football_core.countries(country_id). |
| primary_nationality_id | bigint | No | Primary nationality id. References football_core.countries(country_id). |
| preferred_foot | text | No | Preferred foot. |
| height_cm | integer | No | Height in centimetres as reported. |
| photo_url | text | No | Photo url. |
| is_active | boolean | No | Confirmed current activity where independently supported. |
| created_at | timestamptz | Yes | Time this release created the record. |
| updated_at | timestamptz | Yes | Time this release last wrote the record. |

## player_aliases

One source-provided player display name. Multiple players can share a spelling.

| Column | PostgreSQL type | Required | Meaning |
| --- | --- | --- | --- |
| player_alias_id | bigint | Yes | Primary key for this record. |
| player_id | bigint | Yes | Player id. References football_core.players(player_id). |
| alias_name | text | Yes | Alias name. |
| source_id | bigint | Yes | Source id. References operations.data_sources(source_id). |

## player_positions

One observed playing position and, where supplied, the broader position group.

| Column | PostgreSQL type | Required | Meaning |
| --- | --- | --- | --- |
| position_id | bigint | Yes | Primary key for this record. |
| position_name | text | Yes | Position name. |
| position_group | text | No | Broader position category from the same source. |

## player_position_assignments

One provider’s profile position for a player at capture. A historical matchday position belongs on its own team sheet.

| Column | PostgreSQL type | Required | Meaning |
| --- | --- | --- | --- |
| assignment_id | bigint | Yes | Primary key for this record. |
| player_id | bigint | Yes | Player id. References football_core.players(player_id). |
| position_id | bigint | Yes | Position id. References football_core.player_positions(position_id). |
| source_id | bigint | Yes | Source id. References operations.data_sources(source_id). |
| observed_at | timestamptz | Yes | Capture time of the cited observation. |

## team_player_memberships

One player observed with one team in one edition. Appearances and submitted lineups establish the observed interval.

| Column | PostgreSQL type | Required | Meaning |
| --- | --- | --- | --- |
| membership_id | bigint | Yes | Primary key for this record. |
| team_id | bigint | Yes | Team id. References football_core.teams(team_id). |
| player_id | bigint | Yes | Player id. References football_core.players(player_id). |
| competition_season_id | bigint | Yes | Competition season id. References football_core.competition_seasons(competition_season_id). |
| valid_from | date | No | Documented effective start, if known. |
| valid_to | date | No | Documented effective end, if known. |
| first_observed_date | date | Yes | Earliest included observation in this group. |
| last_observed_date | date | Yes | Latest included observation in this group. |
| observations | integer | Yes | Number of distinct observed player-fixture memberships. |

## referees

One identified match official. A name-only record may need additional identity evidence when two officials share a name.

| Column | PostgreSQL type | Required | Meaning |
| --- | --- | --- | --- |
| referee_id | bigint | Yes | Primary key for this record. |
| first_name | text | No | First name. |
| last_name | text | No | Last name. |
| full_name | text | Yes | Full name. |
| date_of_birth | date | No | Date of birth. |
| nationality_id | bigint | No | Nationality id. References football_core.countries(country_id). |
| photo_url | text | No | Photo url. |
| is_active | boolean | No | Confirmed current activity where independently supported. |
| created_at | timestamptz | Yes | Time this release created the record. |
| updated_at | timestamptz | Yes | Time this release last wrote the record. |

## external_entity_ids

One source-native identifier mapped to a canonical entity of the stated type. Keys are scoped to the provider and entity type.

| Column | PostgreSQL type | Required | Meaning |
| --- | --- | --- | --- |
| mapping_id | bigint | Yes | Primary key for this record. |
| source_id | bigint | Yes | Source id. References operations.data_sources(source_id). |
| entity_type | text | Yes | Entity type. |
| internal_id | bigint | Yes | Key in the core table selected by entity_type. |
| external_id | text | Yes | Identifier in the named source’s namespace. |

## transfers

One dated movement with at least one in-scope club and a player observed in the archive. External club IDs retain the other endpoint when it falls outside the archive.

| Column | PostgreSQL type | Required | Meaning |
| --- | --- | --- | --- |
| transfer_id | bigint | Yes | Primary key for this record. |
| player_id | bigint | Yes | Player id. References football_core.players(player_id). |
| transfer_date | date | Yes | Transfer date. |
| from_team_id | bigint | No | From team id. References football_core.teams(team_id). |
| to_team_id | bigint | No | To team id. References football_core.teams(team_id). |
| source_from_club_id | text | No | Original departure club ID, including out-of-scope endpoints. |
| source_to_club_id | text | No | Original destination club ID, including out-of-scope endpoints. |
| transfer_fee_eur | numeric | No | Reported transfer fee in euros. A blank denotes an unknown fee. |
| source_id | bigint | Yes | Source id. References operations.data_sources(source_id). |

## Team-season participation view

One row per team and season, with its number of tracked editions, observed fixture count and earliest and latest recorded fixture dates. Joining the observed entries to the competition edition preserves the distinction between a domestic season and a European edition.

```sql
SELECT e.team_id, t.team_name, ce.season_id, s.season_label,
       count(DISTINCT e.competition_season_id) AS competition_editions,
       sum(e.observed_fixtures) AS observed_fixtures,
       min(e.first_observed_date) AS first_observed_date,
       max(e.last_observed_date) AS last_observed_date
FROM football_core.team_competition_entries e
JOIN football_core.teams t ON t.team_id = e.team_id
JOIN football_core.competition_seasons ce ON ce.competition_season_id = e.competition_season_id
JOIN football_core.seasons s ON s.season_id = ce.season_id
GROUP BY e.team_id, t.team_name, ce.season_id, s.season_label;
```
