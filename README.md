# Clinical Trial Signal Tracker

Collects new and updated company-sponsored trials from
[ClinicalTrials.gov](https://clinicaltrials.gov/data-api/api) and press releases from company news
pages every day, and stores them in PostgreSQL. Trials keep their full history. Questions are answered
from the stored data only, with the sources listed. Scoring is planned: see [the plan](docs/PLAN.md).

**Status:** steps 1 to 3 of 6 are done.

| Part | Tool |
|---|---|
| Collection | Python, requests, BeautifulSoup |
| Schedule, retries, alerts | Prefect |
| Storage and history | PostgreSQL |
| Question answering (RAG) | pgvector, OpenRouter, Pydantic |

## Ask a question

```
> python -m signals.ask "Which Novo Nordisk trials for obesity are recruiting?"

Two Novo Nordisk obesity trials are recruiting, among trials updated since 2026-12-17: NCT07253285
(CagriSema and cagrilintide in children and adolescents with excess body weight) and NCT07607587 ...

Sources:
  https://clinicaltrials.gov/study/NCT07253285
  https://clinicaltrials.gov/study/NCT07607587
```

If the data has no answer, the reply is "Not found in the stored data." and not a guess.

**How good is it?** 14 of 15 test questions were answered completely right on 24 December 2026: all
the right sources, no wrong ones, and the right facts. All 4 questions that the data cannot answer got
"not found". The [questions](evals/questions.toml) were written before the system gave its first
answer. Models: `anthropic/claude-haiku-5.5` and `openai/text-embedding-3-small`, about $0.001 for
each question. Run the test again with `python -m signals.evaluate`.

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

Question answering needs an [OpenRouter](https://openrouter.ai) key with some credit. Write it in
`.env` as `OPENROUTER_API_KEY` before the first run.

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
