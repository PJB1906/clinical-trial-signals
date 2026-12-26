# Plan

## Step 1: Collect and schedule (done)

Daily Prefect job that collects company-sponsored trials from the ClinicalTrials.gov API into
PostgreSQL, with retries, a failure alert, no duplicates and a history of every version.

Done when:
- [x] A real run finishes and `trials` has rows. (24 Dec 2026 UTC: 1,051 trials.)
- [x] A second run straight after reports 0 new trials. (0 new, 242 unchanged.)
- [x] The owner can explain `worth_retrying`, `ON CONFLICT` and why a failed run does not move
      the start date.

## Step 2: Web scraping (done)

Collect press releases from 2 or 3 company news pages with BeautifulSoup, as a second source in
the same daily job.

- First check each site's terms and `robots.txt`, and write down what was found. Skip any site that
  does not allow it. Never scrape LinkedIn or G2.
- Identify the scraper in the User-Agent and wait at least 2 seconds between requests.
- Store title, company, date, URL and text. The URL is the unique key.

Done when:
- [x] Two sites are collected in the scheduled job, and a second run adds no duplicates.
      (24 Dec 2026 UTC: 24 releases, then 0 new.)
- [x] A saved HTML page is used as a test, and a layout change gives a clear error, not empty data.

## Step 3: RAG with pgvector (done)

Answer questions such as "Which companies started Phase 3 asthma trials this month?" from the
stored data only.

- Split text into chunks, create embeddings with a free model on our own computer and store them in
  pgvector. (Changed on 25 Dec 2026. The first plan was OpenRouter.)
- Dates, phases and sponsors are filters, so use SQL for them and vector search for meaning.
- Every answer lists the trial numbers or URLs it used, and says so when the data has no answer.
- Model names come from settings.

Done when:
- [x] 15 written questions with known answers are checked, and the score is in the README.
      (25 Dec 2026, on the laptop with a month of trials: 14 of 15.)
- [x] A question the data cannot answer gets "not found" and not a guess.

## Step 4: LLM scoring with evaluation (done)

Label each signal by type, urgency (1 to 5) and relevance, as JSON checked against a schema.
Not every model supports structured output, so always validate the reply.

- The signals are for a sales team that sells help with running clinical trials. (Decided on 25 Dec
  2026.) What the labels mean is in `signals/scoring_guide.md`, for the owner and for the model.

Done when:
- [x] 50 signals have labels that an AI suggested and the owner accepted, before the tested model
      labelled them. (Changed on 25 Dec 2026. The first plan was to label all 50 by hand.)
- [x] Accuracy against those labels is reported per class for at least two prompts or models.
      (25 Dec 2026: relevance 35 of 50 with a short prompt, 48 of 50 with the guide.)

## Step 5: Send to a CRM (done)

Push the top signals to a free HubSpot test account, without creating duplicate records.

- One company record for each company, with its best signal: urgency, reason, link and date.
- HubSpot replaced private apps with service keys in autumn 2026, so we use a service key.

Done when:
- [x] The best signals are in a real HubSpot account.
      (25 Dec 2026: 20 companies, in a developer test account.)
- [x] Sending them a second time creates no new record. (0 created, 20 updated.)

## Step 6: Run without a laptop (done)

Move the database to a hosted PostgreSQL and run the job daily from a scheduler in the cloud.

- The database is on Neon's free plan, and GitHub Actions starts the job. The keys are GitHub
  secrets. (Decided on 25 Dec 2026.)

Done when:
- [x] A run started by the schedule, not by hand, writes to the hosted database with the laptop off.
      (26 Dec 2026: passed, 6 hours late. The job was then turned off to save money.)
- [x] A second run straight after adds no duplicates. (25 Dec 2026: 0 new trials, 0 new companies.)
- [x] A failed run shows as failed and the owner is told. (25 Dec 2026: a wrong database address
      on purpose, and GitHub sent an email.)
- [x] A question asked from the laptop is answered from the hosted database.
