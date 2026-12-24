# Clinical Trial Signal Tracker

Collects new and updated company-sponsored trials from
[ClinicalTrials.gov](https://clinicaltrials.gov/data-api/api) and press releases from company news
pages every day, and stores them in PostgreSQL. Trials keep their full history. Question answering
(RAG) and scoring are planned: see [the plan](docs/PLAN.md).

**Status:** steps 1 and 2 of 6 are done.

| Part | Tool |
|---|---|
| Collection | Python, requests, BeautifulSoup |
| Schedule, retries, alerts | Prefect |
| Storage and history | PostgreSQL |

## Run it on your laptop

You need Python 3.11 or newer and Docker.

```powershell
docker compose up -d
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python -m signals.flow
```

To run it every day, start `prefect server start` in one window. In a second one, run:

```powershell
prefect config set PREFECT_API_URL=http://127.0.0.1:4200/api
python -m signals.flow --serve
```

The dashboard is at http://127.0.0.1:4200.

## Tests

```powershell
docker compose exec db createdb -U signals signals_test
python -m pytest -q
```

[How it works](docs/HOW_IT_WORKS.md) explains each part in plain English.
[Sources](docs/SOURCES.md) lists what each website allows, and which sites are skipped.
