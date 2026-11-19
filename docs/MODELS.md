# Forecast models and evaluation

Paco Preds issues separate forecasts for a fixture, team or named player. Every forecast records its subject, model version, input cutoff, computation time, market definition and probability or expected value. These are research forecasts. Their scores describe the cases reported in the evaluation, with missing observations excluded.

## Reproduce a generation

Run these commands from the project root after setup. The ZIP release and its extracted directory are both supported. Omit the two updates arguments for an archive-only run.

```bash
.venv/bin/python -m paco.model_train --release runtime/release --output runtime/model \
  --updates runtime/updates.csv --player-updates runtime/player_updates.csv --jobs 2
.venv/bin/python -m paco.registry --directory runtime/model
```

For scheduled fixture or evidence changes between refits, add `--score-only` to the first command. This rebuilds the features and applies the selected estimators. It preserves the original test report. At a full refit each entrant is reevaluated. Compare the previous version before promoting a changed champion. The monthly or weekly refit report describes the model selection run; its forecast count can differ from a later scoring-only issue. Verify any generation, its source files and its held-out metrics with `python3 -m paco.model_verify --directory runtime/model --release runtime/release`. Runtime model files contain trusted local Python estimators and must come from your own controlled builds or the supplied project bundle.

`evaluation.json` contains the full tournament, the champion's calibration bins, train/validation/test dates and counts, and test scores by competition. `forecasts.jsonl` carries prospective issues. `replay.jsonl.gz` carries the champion's individual retrospective cases. Each immutable generation has a SHA256 manifest covering its data sources, implementation and output artifacts. The `current` symlink changes only after the generation completes. A process lock serializes writers. Seeds are fixed and numerical libraries use one thread per worker. Floating-point output can vary across CPU architectures. The registry stores successive issues and the website identifies the active generation.

## What enters a forecast

The unit for a result or match total is one fixture. Team forecasts carry a stable team ID and use that team's perspective. Player forecasts carry a stable player ID and an explicit observation source. Opponents and league identities follow the same cross-competition mapping as the warehouse.

All fixtures of the same source-calendar date receive their features before any result from that date enters the team's history. Features include home advantage, Elo difference, observed days of rest, competition, opponent form, form within the competition and all-competition form. The 12-match histories distinguish missing measurements and recorded zeros. Rates shrink toward competition estimates using four prior observations. The competition prior itself starts with twenty generic observations. The sequence model separately sees both clubs' last six score pairs and coverage flags. Known future results, match statistics, minutes and closing odds are excluded from the feature vector.

The general backtest reconstructs historical form from a later snapshot. A fixture's occurrence date alone cannot establish the time a historic provider correction became available. It therefore has `mode=retrospective`. A separate July 2025 source-vintage benchmark preserves independently witnessed input availability and 1,752 subsequent scored results in the research warehouse. The website's retrospective estimates and genuine future issues retain separate labels. Exact odds quote times are missing; these results establish neither a price edge nor returns.

## Definitions and scoring

| Market | Question | Selection criterion |
| --- | --- | --- |
| Match result | Home, draw or away after regulation including added time | Multiclass log loss |
| Over 2.5 goals, both teams to score | Probability that the defined event happens | Binary log loss |
| Goals, corners, shots, shots on target, yellow cards | Regulation-time counts for one team or both teams combined | Full discrete count negative log likelihood |
| Player shots and shots on target | Count given an appearance. The shots threshold is 1.5, and shots on target uses 0.5, with provider-specific definitions | Discrete count negative log likelihood |
| Appearance | Probability of an appearance for a player from the recent observed squad pool | Binary log loss |
| Player minutes | Minutes for an eligible player conditional on playing, on a 1–90 scale | Mean absolute error |

The two goal outputs answer related questions. `goals_ou` is selected directly for the over-2.5 probability. `total_goals` is selected for the entire count distribution, and its threshold probability follows from that fitted distribution. The website can show both with their respective model names. A count prediction includes its mean, over/under probabilities at the stated half-line, its dispersion, and its central nominal 90% interval.

Count diagnostics include MAE, RMSE, Poisson deviance, interval coverage, threshold Brier score and threshold log loss. Binary Brier is the mean squared probability error for the first outcome. The three-way score sums squared errors over all outcomes per fixture. Calibration bins show predicted probability, observed event rate and case count, separately by outcome. Accuracy is secondary. Yellow cards follow the source's yellow-card count convention. Booking points and second-yellow settlement variants require their own rules.

## Candidate families

* The historical classification baseline estimates frequencies within each competition, shrinking toward the global training frequency. The count baseline fits a constant Poisson mean. Mean minutes supplies the minutes baseline.
* Logistic regression models probabilities directly. The Elo challenger fits a logistic model to rating difference and home status. Team Elo uses an online update with a 55-point home allowance and K=20.
* Independent goal regressions yield a joint Poisson scoreline. Dixon–Coles fits a bounded low-score correlation on training data. Its adjustments cancel exactly for over 2.5, so that duplicate contestant is omitted for that target. The hierarchical scoreline uses partially pooled team, competition and opponent goal rates.
* The count tournament compares a Poisson GLM, a negative-binomial predictive distribution with GLM mean and training-residual dispersion, and partially pooled count rates. Variance in the negative-binomial model is `mean + dispersion × mean²`. This is an empirical estimate of overdispersion. The hierarchical rates use pooled pseudo-count priors, not a full MCMC posterior.
* Random forest, XGBoost, LightGBM and CatBoost compete on applicable classification and regression targets. For counts their outputs are bounded positive means and training-only residuals determine the dispersion used to produce a full predictive distribution.
* A two-hidden-layer neural network competes on each target. The joint neural scoreline has a shared representation and separate expected home and away goal outputs. A trainable small Transformer competes on match-result and goal-event classification using past score sequences. It includes position encoding, scaled dot-product attention, a feed-forward block, residual connections and normalization and trains locally on CPU. Finite-difference tests check gradients through its attention and output parameters.
* Reinforcement learning is a policy-learning method. These stored outcomes supply supervised labels, without rewards for alternative actions, so the tournament does not report an RL betting policy. Formal counterfactual policy evaluation would need separately defined actions, rewards and a credible decision dataset.

## Validation and coverage

For each market, approximately 65% of labeled observations supply the training block, 17% the validation block and 18% the test block. Boundaries fall between distinct dates. A market's data coverage determines its calendar window; two metrics from different windows cannot establish that a market is easier to forecast. Each candidate uses the same eligible cases and time boundaries within its market. The validation winner is the one with lowest primary loss. The test block supplies a separate report for the frozen winner and every candidate. Feature histories update as older matches resolve in these blocks while coefficients remain fixed. The live champion is then refit on every eligible completed day. Finite held-out metrics and probability normalization are checked before release.

Player appearances use candidates from the three most recent sufficiently complete observed squads within 60 days, with the latest known team assignment. An observed complete retrospective lineup has exactly eleven recorded starters and at least one recorded substitute who appeared. Conditional minutes include observed 1–90 values. For these two large squad targets the tournament uses whole fixtures selected by `fixture_id % 8 == 0` and keeps all eligible players within each selected fixture. Counts and splits refer to included player-fixture cases. This convenience sample can have coverage bias. Player shots condition on recorded participation and a previous source-specific observation within 180 days; Wyscout, StatsBomb and API-Football units retain separate market codes. A substitute listed on the bench with no verified playing time does not become an appearance.

Future player candidates require recent observed evidence. Player season aggregates are unsuitable as labels for individual fixtures. Dated live imports can supply verified IDs, minutes, settled player shots and lineups, with `fetched_at` at or before the issue cutoff. A sizeable announced squad can narrow the prospective candidate list. Wyscout on-target labels use goals and accurate-shot tags. StatsBomb on-target labels count goals, saved shots and saved-to-post events. These providers produce different labels even for similar football events. The API-Football shot and on-target tournaments activate on full retraining when the provider has sufficient dated examples. A newly appearing market needs at least fifteen distinct dates and thirty cases in each split. A team/match count forecast also requires thirty recent supporting observations in that competition within two years. The current warehouse's missing live player coverage can therefore yield a valid evaluated historical market and zero prospective player forecasts.

The registry deliberately keeps superseded issues and settled observations for review. To compare versions, evaluate identical fixture IDs, subjects, definition, cutoff and market. Report sample sizes and the likelihood of a meaningful change alongside any best-score claim.

## Evaluated generation

This comparison covers generation `20261119T164357-10f1a2a2`. The winner for each market minimizes its validation score. The last column reports that frozen candidate on later examples. Full candidate-level metrics and date ranges are in [MODEL_RESULTS.csv](MODEL_RESULTS.csv).

| Market | Model selected on validation | Metric | Test cases | Held-out score |
| --- | --- | --- | ---: | ---: |
| Match result | Logistic regression | Log loss | 5,780 | 0.9808 |
| Total goals over 2.5 | Independent Poisson scoreline | Log loss | 5,780 | 0.6774 |
| Both teams to score | CatBoost | Log loss | 5,780 | 0.6870 |
| Total goals | LightGBM | Count NLL | 5,780 | 1.8876 |
| Team goals | CatBoost | Count NLL | 11,560 | 1.4783 |
| Team corners | Negative binomial | Count NLL | 8,652 | 2.3261 |
| Team shots | Negative binomial | Count NLL | 8,853 | 2.9491 |
| Team yellow cards | LightGBM | Count NLL | 8,652 | 1.6457 |
| Team shots on target | Negative binomial | Count NLL | 8,857 | 2.1944 |
| Match corners | Negative binomial | Count NLL | 4,326 | 2.6159 |
| Match shots | Negative binomial | Count NLL | 4,429 | 3.1933 |
| Match yellow cards | LightGBM | Count NLL | 4,326 | 2.1022 |
| Match shots on target | LightGBM | Count NLL | 4,428 | 2.5361 |
| Player shots · Wyscout | Random forest | Count NLL | 8,256 | 1.1209 |
| Player shots · StatsBomb | CatBoost | Count NLL | 867 | 1.2686 |
| Player shots on target · Wyscout | CatBoost | Count NLL | 8,295 | 0.6494 |
| Player shots on target · StatsBomb | CatBoost | Count NLL | 867 | 0.7418 |
| Player appearance | LightGBM | Log loss | 21,277 | 0.4783 |
| Player minutes given appearance | Random forest | MAE (minutes) | 14,846 | 18.9454 |
