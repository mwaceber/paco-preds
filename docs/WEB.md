# Local match centre

The website reads the same PostgreSQL-backed API that external clients can use. The browser loads its HTML, JavaScript, styles and stadium artwork from the local server. It makes no third-party font, analytics or image requests. The stadium illustration was generated for Paco Preds and represents a generic ground.

![Paco Preds match centre](match-centre.jpg)

## Match centre

Search by either team, select the competition edition and switch between scheduled fixtures, results or all records. The fixture list shows the local match date and gives kickoff times in UTC when known. The list retains the selected filters and page in its URL. Each fixture has a permanent hash link using the archive's numeric identifier.

The fixture page shows its regulation score, team statistics, players, bookmaker observations and dated evidence references. Forecast cards identify the market, subject, line, issuing model and cutoff. Count models can provide both an expectation and a prediction interval. Open the forecast record for the issue and version details. Historical replays carry an explicit label and their saved observed outcome. The archive's earlier probability sets remain accessible when a new model has forecasts for the same match.

Prices carry their source timing labels. An unreported quote time remains unknown. Incoming observations display capture times separately. Player filters search historical match appearances, saved model subjects, observed lineups and provider measurements when those records exist.

## Model lab

The initial table shows the candidate selected for each market. Choose **All candidates** to compare models. The validation score selected the winner. The test column describes a later period held out from that selection. Use **Inspect** to view split dates, case counts and secondary metrics. Selected models also expose test scores by competition and probability calibration bins where available. The July 2025 preseason benchmark uses its own archived data revision and test cohort.

## Data coverage

Select a competition and season to inspect source coverage. The historical table uses the immutable release. The match centre includes accepted subsequent ingestion changes. Operations shows recent feed outcomes, records awaiting review, the active model generation and the scores of settled prospective forecasts.

## Browser architecture

The client requests `/api/overview`, `/api/fixtures`, `/api/fixtures/{id}`, `/api/models`, `/api/coverage` and `/api/monitoring`. The server serves the static site at its root. The browser stores view state in URL fragments and keeps the read-only data on the device. Filters discard obsolete list responses if an older search finishes late. Missing evidence, empty searches and unavailable services get explicit states. Probability charts require finite, nonnegative values that sum to one. Distribution errors cannot silently become a new forecast through automatic renormalisation.

## Recheck the workflow

1. Open the local URL printed by the launcher. In **Results**, filter the Premier League, 2016/17 and Arsenal. The historical release yields 38 matches. Page two starts at match 11.
2. Open `/#fixture/2697986/odds` to see Arsenal–Liverpool on 14 August 2016. The historical Bet365 prices include away 3.1, draw 3.5 and home 2.4 with unknown exact quote times. Its Players section records Aaron Ramsey at 61 minutes and Theo Walcott at 90.
3. Open `/#fixture/2872044/players` and search Bernardo. The saved Wyscout player-shot replay can be compared with his recorded appearance when the supplied model generation is active.
4. In **Model lab**, choose **Match result**, inspect its selected candidate and expand the calibration bins. Each row reports the bin range, number of cases, mean prediction and observed frequency.
5. In **Data coverage**, select the UEFA Conference League and 2021/22. The release table shows 423 fixtures and 356 accepted regulation scores.

Historical checks refer to the supplied research archive. Generated probabilities, selected models, feed states and the scheduled fixture counts can change after a new run.
