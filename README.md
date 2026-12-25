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
| Search by meaning | pgvector and a small model on your own computer |
| Answers | Claude Haiku through Anthropic's API, Pydantic |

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

**How good is it?** 12 of 15 test questions were answered completely right on 25 December 2026: all
the right sources, no wrong ones, and the right facts. The database held a month of trials (4,387).
The day before, with only eight days of trials and a paid search model, it had been 14 of 15. Among
so many trials the search lost some of the right ones. That is fixed, but the questions have not been
asked again since. All 4 questions that the data cannot answer got "not found" every time.

The [questions](evals/questions.toml) were written before the system gave its first answer. Two known
answers were corrected after this test, and the file says why. With them it would have been 13 of 15.

The answers come from `claude-haiku-5-5` and cost about $0.001 each. The search model is
`BAAI/bge-small-en-v1.5`. Run the test again with `python -m signals.evaluate`, for about 2 cents.

## Run it on your laptop

You need Python 3.11 or newer and Docker. These commands work in the Command Prompt and in PowerShell.

```powershell
docker compose up -d
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env
.\.venv\Scripts\python -m signals.flow
```

The first run takes a few minutes. Asking questions also needs an
[Anthropic API key](https://platform.claude.com/) with some credit. Write it in `.env` as
`ANTHROPIC_API_KEY`.

To run it every day, start `.\.venv\Scripts\prefect server start` in one window. In a second one, run:

```powershell
.\.venv\Scripts\prefect config set PREFECT_API_URL=http://127.0.0.1:4200/api
.\.venv\Scripts\python -m signals.flow --serve
```

The dashboard is at http://127.0.0.1:4200.

## Tests

```powershell
docker compose exec db createdb -U signals signals_test
.\.venv\Scripts\python -m pytest -q
```

[How it works](docs/HOW_IT_WORKS.md) explains each part in plain English.
[Sources](docs/SOURCES.md) lists what each website allows, and which sites are skipped.
