# Paco Preds

Paco Preds is a local football forecasting and research application. Choose a fixture to see the home/draw/away probabilities, goals, corners, shots, shots on target and bookings. The match page also shows earlier forecasts, archived bookmaker prices, observed results and source evidence. Open **Model lab** to compare candidates on later fixtures and **Data coverage** to inspect gaps and feed operations.

![Paco Preds match centre](docs/match-centre.jpg)

## Start on this Ubuntu PC

From a terminal in this folder, run the following command. Leave the terminal open while using the application.

```bash
./scripts/start
```

Open **[Paco Preds on localhost](http://127.0.0.1:8790)**. If the service is already running, open that address. Press Ctrl+C in the launching terminal to stop the web service and its poller. Use `./scripts/start --offline` to explore the installed history without fetching updates. To stop the project's database after the website stops, use `.venv/bin/python -m paco.bootstrap stop-db`.

## Install from the private bundle

1. Extract the complete distribution ZIP. Open a terminal in its `paco-preds` folder.
2. Use Ubuntu with PostgreSQL 18 server and client tools, Python 3.12 with virtual environments, Bash and GNU core utilities. Reserve about 8 GB for installation, plus space for backups and future generations. Port 8790 must be available. The installer detects the Codex Python 3.12 runtime on this workstation. On another Linux machine set `PACO_PYTHON` to your Python 3.12 executable if needed.
3. Run `./scripts/install`. This installs the locked Python dependencies, verifies and restores the historical release, reconciles the bundled provider captures and loads the fitted model files. The first dependency install needs Internet access. The dataset and trained models are included.
4. Run `./scripts/start`. You can select a different port using `./scripts/start --port 8800`.

PostgreSQL uses a private project-owned data directory and Unix socket. The existing Ubuntu system cluster has its own storage and settings. The HTTP service binds to loopback. For a separate pre-created PostgreSQL 18 database, set `PACO_DSN` to its connection string before installing. Keep that setting for the web and feed processes.

## What ships

| Area | Contents |
| --- | --- |
| Historical archive | 34,878 fixtures across 105 competition editions in ten competitions. Nine start in 2016/17 and UEFA Conference League starts in 2021/22. The archive runs through 2026/27. Seven research schemas contain 88 tables and seven views. |
| Automated updates | The local worker polls public football feeds on launch and every six hours while it runs. It archives original responses, maps provider records to fixtures and retains conflicts for review. A new accepted observation triggers settlement and rescoring. With fresh observations a full tournament becomes due weekly. |
| Forecasts | Separate match, team and player targets. Winning models are chosen on a chronological validation block and reported on a later holdout. Genuine pre-match issues and historical reconstructions carry distinct labels. Player markets depend on fresh squad and source-specific shot coverage. |
| Inspection | Search by team, filter by competition, season or status, open the fixture and compare its forecasts with observations. The model lab reports sample size, scores and calibration. A read-only JSON API exposes the same saved records. |
| Operator tools | Restore, audit, reforecast, retrain, roll back a model, inspect disputed records and back up the database and captured documents. |

## Read the evidence

- [Model results, validation and limitations](docs/MODELS.md)
- [Website and API walkthrough](docs/WEB.md)
- [Ingestion, scheduling, supported providers and conflict review](docs/INGESTION.md)
- [Architecture, warehouse and operational recovery](docs/OPERATIONS.md)
- [Warehouse relationships and table dictionaries](docs/warehouse/README.md)
- [Historical data coverage and reconstruction notes](docs/warehouse/DATA_RELEASE.md)
- [Release verification and exploratory statistics](docs/VERIFICATION.md)

The historical release has 756 completed matches without a confirmed regulation score. Current-season aggregate player totals cannot establish individual match shots. The optional API-Football adapter reads `PACO_APISPORTS_KEY` from the environment. The supplied free-feed capture has no mapped current player observations. The application withholds prospective player forecasts when the applicable evidence is missing.

The release ZIP and original source evidence are under `data/`. The November live capture and pretrained generation are under `artifacts/`. These are private research assets. Git tracks the source code and project documentation. Publication rights for provider data require a separate review before sharing the archive or hosting publicly.

The private distribution includes the local source commit history in `artifacts/source-history.bundle`. To recreate a separate source checkout, use `git clone artifacts/source-history.bundle paco-preds-source`. The private data and fitted artifacts remain in the extracted distribution. If your ZIP extractor does not preserve executable permissions, run `chmod +x scripts/*` in the extracted folder before starting.
