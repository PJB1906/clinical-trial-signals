# Clinical Trial Signal Tracker

Collects new and updated company-sponsored trials from
[ClinicalTrials.gov](https://clinicaltrials.gov/data-api/api) and press releases from company news
pages every day, and stores them in PostgreSQL. Trials keep their full history. Questions are answered
from the stored data only, with the sources listed. New signals are scored for a sales team that sells
help with running clinical trials. What comes next is in [the plan](docs/PLAN.md).

**Status:** all 6 steps are done. The daily run in the cloud is turned off at the moment, to save money.

| Part | Tool |
|---|---|
| Collection | Python, requests, BeautifulSoup |
| Schedule, retries, alerts | Prefect |
| Storage and history | PostgreSQL |
| Search by meaning | pgvector and a small model on your own computer |
| Sales list | HubSpot API |
| Answers and scores | Claude Haiku through Anthropic's API, Pydantic |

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

**How good is it?** 14 of 15 test questions were answered completely right on 25 December 2026, with a
month of trials (4,387): all the right sources, no wrong ones, and the right facts. All 4 questions
that the data cannot answer got "not found". The one mistake was a missing company, Bayer. The search
had found its trial, but the model left it out.

The [questions](evals/questions.toml) were written before the system gave its first answer. The first
test with a month of trials scored only 12. After that the search was improved, and two known answers
were corrected, for reasons given in the file. So new questions may score lower than these 15.

The answers come from `claude-haiku-5-5` and cost about $0.001 each. The search model is
`BAAI/bge-small-en-v1.5`. Run the test again with `python -m signals.evaluate`, for about 2 cents.

## Score the signals

Every day the job gives each new signal a type, a relevance (high, low, none), an urgency (1 to 5) and
a short reason. The rules are in the [scoring guide](signals/scoring_guide.md). Three ways were
compared on 50 signals, on 25 December 2026:

| Same label as the answer key | Rules without AI | Haiku, short prompt | Haiku, with the guide |
|---|---|---|---|
| Type (18 press releases) | 11 | 15 | **18** |
| Relevance (50 signals) | 44 | 35 | **48** |
| Urgency (50 signals) | 46 | 33 | **50** |

**Read these numbers with care.** An AI suggested the labels of the answer key with the same guide, and
the owner accepted all 50 without a correction. So the last column shows how well Haiku follows the
guide, not how often it is right in real life. The [numbers for each class](docs/HOW_IT_WORKS.md) are
in the explanation. Run the test again with `python -m signals.evaluate_scores`.

## Send the best signals to HubSpot

```
python -m signals.crm          shows the companies that are worth a call this week
python -m signals.crm send     creates or updates them in HubSpot
```

With a `HUBSPOT_SERVICE_KEY` in `.env` the daily job sends them by itself. Each company is one record,
however often it is sent. Tested in a HubSpot developer test account: the first `send` created 20
companies, and the second created none.

## Run it every day without a laptop

[GitHub Actions](.github/workflows/daily.yml) starts the job every morning, and the data is in a hosted
PostgreSQL. It needs these secrets in the repository:

| Secret | What for |
|---|---|
| `DATABASE_URL` | the hosted database, needed |
| `ANTHROPIC_API_KEY` | scoring; without it nothing is scored |
| `HUBSPOT_SERVICE_KEY` | sending to HubSpot; without it nothing is sent |

To turn the daily run off or on, open the Actions tab, choose **daily**, and use **Disable workflow**
(under the three dots) or **Enable workflow**. While it is off it cannot be started by hand either.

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
