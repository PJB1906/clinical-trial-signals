# How it works

## Step 1: Collecting trials

1. **Decide where to start.** The first run looks back 7 days. After that, each run starts 2 days
   before the API's *data date*: the day the API had last refreshed its data when our last
   successful run read it. The overlap catches trials that were published late.
2. **Ask the API for one page at a time.** Each reply holds up to 100 trials and a token for the
   next page. No token means it was the last page.
3. **Retry temporary problems.** Timeouts, rate limits (429) and server errors are tried 3 more
   times, after 10, 30 and 60 seconds. A bad request (400) is not retried, because it would fail
   the same way again.
4. **Save without duplicates.** The trial number is the primary key. Each trial also gets a
   fingerprint (a SHA-256 hash of its content). If the fingerprint is the same, nothing is written.
   If it is different, the row is updated and the new version is added to `trial_versions`.
5. **Record the run.** `runs` stores when it ran, the API's data date, and how many trials were
   new, changed, unchanged or skipped. A failed run is recorded but never used as a starting point,
   so the next run covers the same days again.
6. **Repeat daily.** Prefect starts the job at 6:30 every morning, Indian time, while the
   `--serve` command is running. If a run fails, it can send a message to a webhook.

### Why the start date does not come from the day we ran

The first version did that, and the first live run showed the mistake. On 24 December 2026 the
API's newest data was from the 22nd. ClinicalTrials.gov only refreshes on weekdays, and sometimes
it is late.

If we count from the day we ran, the start date moves forward every day, even while the API stands
still. After a few days it passes the 23rd. When the API then publishes the trials of the 23rd, we
no longer ask for them, and nothing shows an error.

The API reports its refresh time at `/api/v2/version`. Each run stores that date in
`runs.data_date`, and the next run starts from it. If the API stands still, so does the start date.

### Limits

- The filter only collects interventional trials with an industry sponsor. That is a choice made in
  `signals/config.py`.
- Trials removed from ClinicalTrials.gov are not removed here.
