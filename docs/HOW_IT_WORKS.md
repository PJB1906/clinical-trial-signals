# How it works

## Step 1: Collecting trials

1. **Decide where to start.** The first run looks back 31 days, so that questions about "this month"
   are covered. After that, each run starts 2 days before the API's *data date*: the day the API had
   last refreshed its data when our last successful run read it. The overlap catches trials that
   were published late.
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

## Step 3: Answering questions

    python -m signals.ask "Which Novo Nordisk trials for obesity are recruiting?"

This is called RAG, retrieval-augmented generation. First we find the right records in our own data.
Then a language model writes the answer from those records only.

### Before anyone asks: the search index

1. **Cut the texts into chunks.** A chunk holds whole paragraphs, up to about 1,200 characters, so no
   sentence is cut in two. Each chunk starts with the title, because a paragraph from the middle of
   a text often does not say what the text is about.
2. **Turn each chunk into an embedding.** That is a list of 1,536 numbers that stands for the meaning
   of the text. Texts with a similar meaning get similar numbers. So "hair loss" is close to
   "alopecia", although the two share no word.
3. **Store them in pgvector**, an extension that lets PostgreSQL compare such lists. The daily job
   does this only for new and changed texts, so unchanged ones cost nothing.

### When a question comes in

1. **A model fills in a form.** It reads the question and writes down the phases, dates, companies,
   status and topic. The form is the class `Filters`, and a reply in another shape is an error.
2. **SQL applies the filters.** "Phase 3" and "December" are exact, so SQL gets them exactly right.
   A search by meaning would only get them roughly right.
3. **Vector search sorts by meaning.** Trials are compared with the topic. Press releases are compared
   with the whole question, because one release holds many small facts.
4. **A model writes the answer.** It reads at most 50 trials and 30 parts of press releases, and it
   may use nothing else.
5. **Our code checks the answer.** The answer becomes "Not found in the stored data." if it has no
   source, names a source that the model was never given, or contains an unknown trial number. We do
   not trust the model to check itself.

### What testing showed

Each of these looked fine until it was compared with the data:

- **It counted only what it saw.** Asked how many trials were new, it said 30, the number of records
  it was given. The right answer was 101. Now the model and the reader are told how much was read.
- **"The third quarter" was taken for a publication date.** The report about that quarter came out
  later, so it was left out. The right part was found for 7 of 14 test questions, and now for all 14.
  It was also found for 13 of 13 new questions that were not used to improve the search.
- **It named a trial but did not list it as a source.** Now our code adds every trial it names.
- **The answer was right for our data but not for the world.** We store 3 Phase 3 trials by Akeso,
  and ClinicalTrials.gov has 35. Every answer about trials now says since when our data goes back.

A search by exact words was tried as well. It did not find more, so it was left out.

### How good is it?

`python -m signals.evaluate` asks the 15 questions in `evals/questions.toml`. Each question has its own
SQL query that finds the right sources, so they stay right when new data arrives. An answer counts
only if it lists all the right sources, no wrong ones, and the facts. The score is in the
[README](../README.md).

The model does not write the same answer every time, so the score can differ by a question or so.

### Limits

- For a wide topic such as cancer, 50 trials are not all of them. The answer then says so.
- The first run on a new database needs an OpenRouter key with some credit. Without it the trials and
  press releases are still collected, but the search index fails and the job sends an alert.
- With hundreds of thousands of chunks the search would need an index in pgvector. With a few
  thousand, comparing every chunk is fast enough, and it never misses one.
