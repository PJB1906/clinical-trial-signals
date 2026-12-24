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

## Step 2: Collecting press releases

The daily job now has a second kind of source: the news pages of Orion Pharma and BioArctic.
[SOURCES.md](SOURCES.md) says why these two, and which sites are skipped.

1. **Read the site's rules.** Every run starts with `robots.txt`, the file where a site says which
   pages programs may open. If our pages are closed, we stop.
2. **Read the news page.** It lists the newest releases. We take the address and date of each one.
3. **Skip what we already have.** Only addresses that are not in the database are opened, one by
   one, at least 2 seconds apart.
4. **Find the title and the text.** BeautifulSoup turns the page into a tree. CSS selectors such as
   `.__bodytext` say which part of the tree we want. They are listed for each site in `SITES`, in
   `signals/press_releases.py`.
5. **Clean the text.** BioArctic puts invisible hyphens inside words. You cannot see them, but a
   search for "presented" would find nothing. They are removed.
6. **Save.** The web address is the primary key, so a release cannot be stored twice. Each release
   is saved as soon as it is read, so a failure later in the run does not lose it.

### When a website changes its design

This is how scrapers usually break. The dangerous case is not an error but silence: the program
finds nothing, saves nothing and looks fine. So these cases stop the run for that site with a clear
message: no releases on the news page, a date in a new format, or a release without a title or text.
The message is stored in `runs.error` and sent as an alert.

The tests use saved pages. They have the real structure of each site but made-up text, because the
real text belongs to the companies. One test renames a part of the page and checks for the error.

### One source fails, the others continue

`collect_all` runs the sources one after the other. If one fails, the others still run. At the end
the job is marked as failed if any source failed, because that is what sends the alert.

### Limits

- Only the first page of each list is read: 18 releases for Orion and 6 for BioArctic. If the job is
  off for a few weeks, some can be missed. The log then warns that every release on the page is new.
- A release is read once. If the company edits it later, we do not notice.
- Pages that are built by JavaScript in the browser cannot be read this way.
