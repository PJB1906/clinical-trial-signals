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
   a text often does not say what the text is about. The diseases of a trial also get a short chunk
   of their own, because in the full text they can drown in other words.
2. **Turn each chunk into an embedding.** That is a list of 384 numbers that stands for the meaning
   of the text. Texts with a similar meaning get similar numbers. So "hair loss" is close to
   "alopecia", although the two share no word. A small model on our own computer does this. It is
   free, it has no daily limit, and the texts do not leave the computer.
3. **Store them in pgvector**, an extension that lets PostgreSQL compare such lists. The daily job
   does this only for new and changed texts.

### When a question comes in

1. **A model fills in a form.** It reads the question and writes down the phases, dates, companies,
   status and topic. It adds the medical names of the topic, because people ask about a "heart
   attack" and trials write "myocardial infarction". The form is the class `Filters`, and a reply in
   another shape is an error.
2. **SQL applies the filters.** "Phase 3" and "December" are exact, so SQL gets them exactly right.
   A search by meaning would only get them roughly right.
3. **Vector search sorts by meaning.** Trials are compared with the topic and its medical names. Press
   releases are compared with the whole question, because one release holds many small facts.
4. **A model writes the answer.** It reads at most 50 trials and 30 parts of press releases, and it
   may use nothing else. This model and the one in step 1 are Claude Haiku.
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
- **It worked with eight days of trials, but not with a month.** The score fell from 14 to 12 of 15,
  and the search was one reason. The model reads the 50 closest trials, and now four times as many
  competed for these places. One right trial about hair loss was at place 79. One about wrinkles was
  at place 1,038, because the small search model does not know that "glabellar lines" are wrinkles.
  So the diseases got their own chunk, and the medical names are searched as well. In a test with 28
  everyday topics such as "heart attack", 466 right trials fit into the 50 places. The search found
  264 of them before and finds 435 now. For that test the medical names were written by hand. When the
  model wrote them itself, on the laptop, both lost trials were found and the score was 14 again.
- **Two known answers were wrong too.** In the same test, a trial of a hair loss medicine was counted
  as wrong, because its list of conditions says only "Healthy". And one food supplement against hot
  flashes was required while another one was forbidden, although the question asks for a medicine.
  Both were corrected, with the reason next to them. The real mistakes in that test still count.

A search by exact words was tried as well. It did not find more, so it was left out.

### Why the search model runs on our own computer

The first version used a paid model from OpenAI. The free models on OpenRouter did not work, allow
only 50 requests a day, and may keep what they are sent. So small local models were measured on the
same tests, with eight days of trials: 20 diseases with 232 matching trials, and 27 facts from press
releases.

| Search model | Right trials in the first 50 | Facts in the first 30 parts | Runs |
|---|---|---|---|
| OpenAI `text-embedding-3-small` | 227 of 232 | 27 of 27 | at OpenAI, paid |
| `BAAI/bge-small-en-v1.5` | 225 of 232 | 27 of 27 | here, free |
| `nomic-embed-text-v1.5-Q` | 228 of 232 | 27 of 27 | here, free, half as fast |

The first local model finds almost exactly as much as the paid one, and it is the fastest and the
simplest to use.

### How good is it?

`python -m signals.evaluate` asks the 15 questions in `evals/questions.toml`. Each question has its own
SQL query that finds the right sources, so new trials are included by themselves. An answer counts
only if it lists all the right sources, no wrong ones, and the facts. The score is in the
[README](../README.md).

The model does not write the same answer every time, so the score can differ by a question or so. The
best example is a trial by Bayer, which compares two forms of a hot flash medicine in healthy women.
The search finds it, but in six runs the model mentioned it three times and left it out three times.

These 15 questions are no longer a completely fair test, because the search was improved after looking
at the mistakes. New questions may score lower.

### Limits

- For a wide topic, 50 trials are not all of them. Obesity alone has 165 in one month. The answer
  then says so.
- The answers need an Anthropic key with some credit. Collecting and searching do not.
- The first run on a new database takes a few minutes longer, because the computer has to turn more
  than 9,000 chunks into embeddings. After that only the new ones are left each day.
- With hundreds of thousands of chunks the search would need an index in pgvector. With a few
  thousand, comparing every chunk is fast enough, and it never misses one.

## Step 4: Scoring signals

A sales team cannot read 20 to 30 new trials every day. So the model gives each signal three labels and a
reason in one sentence. The team sells help with running clinical trials.

- **Type:** what happened, such as a planned trial or news about the company.
- **Relevance:** how much help the company needs with a trial (high, low, none).
- **Urgency:** how soon to call, from 1 (do not call) to 5 (this week).

### How a signal is scored

1. **SQL finds the news of the last 7 days:** press releases, newly registered trials that look for
   people, and trials whose status changed so that they look for people now.
2. **Code does the exact part.** The status gives the type of a trial, and the days to its start are
   counted before the model sees the text.
3. **The model does the rest** with the [scoring guide](../signals/scoring_guide.md). Its reply must
   fit the class `Label`. A relevance of "medium" or an urgency of 6 is an error.
4. **The score is stored** in the table `scores`. A trial is scored once for each status, so nothing
   is paid for twice. If one reply is bad, that signal is skipped and tried again the next day.

### How it was tested

50 signals were drawn at random within groups, so that rare kinds such as stopped trials are included.
An AI suggested their labels, and the owner accepted all 50. Only then did the model label them.
"Rules" use status, phase and start date, and take every press release for company news.

| Class | In the key | Rules | Short prompt | With the guide |
|---|---|---|---|---|
| Type: running | 2 | 0 | 2 | 2 |
| Type: finished | 3 | 0 | 1 | 3 |
| Type: product | 2 | 0 | 1 | 2 |
| Type: company | 11 | 11 | 11 | 11 |
| Relevance: high | 16 | 12 | 16 | 14 |
| Relevance: low | 6 | 5 | 2 | 6 |
| Relevance: none | 28 | 27 | 17 | 28 |
| Urgency: 5 | 10 | 10 | 4 | 10 |
| Urgency: 4 | 6 | 4 | 5 | 6 |
| Urgency: 3 | 3 | 2 | 2 | 3 |
| Urgency: 2 | 3 | 3 | 0 | 3 |
| Urgency: 1 | 28 | 27 | 22 | 28 |

The types are only tested on press releases, because the status gives away the type of a trial.

### What testing showed

- **The model cannot guess what we mean.** With the short prompt it called 11 signals relevant that
  need no call. The guide says what each label means, and that made the difference.
- **Without the guide, simple rules were better than the model** on relevance and urgency.
- **On trials the rules are almost as good as the model with the guide:** 29 against 30 of 32 for
  relevance. The model is worth its money on press releases, where the text has to be understood, and
  it gives a reason that a salesperson can read.
- **The two mistakes are open questions.** Both trials were marked "not sure" in the suggestions.

### Limits

- The answer key is mostly the opinion of an AI that used the same guide. So the test shows how well
  the model follows the guide, not whether the guide or the key is right. A fair test needs labels
  from a person who sees no suggestion, best of all from a salesperson.
- Some classes have only 2 or 3 examples.
- An urgency is right on the day of the score. It is not counted again when time passes.
- If the job is off for more than 7 days, older news is not scored. `SCORE_DAYS` changes that.
- Without an Anthropic key nothing is scored. The rest of the daily job still works.

## Step 5: Sending the best signals to HubSpot

HubSpot is a CRM, the program where a sales team keeps its companies and notes. The daily job puts the
best signals there, so that nobody has to look into our database.

1. **SQL picks the best signal of each company.** Only signals of the last 7 days with high relevance
   and an urgency of 4 or 5, and at most 20 companies a day.
2. **Our own fields are created in HubSpot** if they are missing: urgency, reason, link, date and the
   company key.
3. **The companies are sent with "create or update"** (an upsert). HubSpot looks for the company key.
   If it finds it, the record is updated. If not, a new one is created.

### Why there are no duplicates

The company key is the name in small letters, and HubSpot allows each key only once. So HubSpot itself
prevents a second record, even if our program crashes in the middle and sends everything again. This
is the same idea as the primary key and `ON CONFLICT` in our own database. A program for which it does
not matter whether it runs once or twice is called idempotent.

That is also why a failed request can simply be tried again.

### How it was tested

The tests use a stand-in for HubSpot. On 25 December 2026 it was also run against HubSpot itself,
from the laptop, with a service key that may only read and write companies and their fields. The
first `send` created 20 companies. The second created none and updated the same 20.

This was done in a developer test account and not in the main account, so that companies from a test
are not mixed with real customers. The daily job's own step for HubSpot has only been run with the
stand-in. It uses the same `send` function.

### Limits

- Two different names of one company, such as "Astellas Pharma Inc" and "Astellas Pharma Global
  Development", become two records.
- We write only our own fields and the name. If a salesperson changes the name, the next signal
  changes it back.
- An old signal stays in HubSpot until the company has a new one. The date shows how old it is.

## Step 6: Running without a laptop

Before this step the job ran only while the laptop was on. Now two things live in the cloud:

- **The database** is on Neon, a hosted PostgreSQL with pgvector.
- **The schedule** is GitHub Actions. Every morning at 6:17 Indian time GitHub starts a new, empty
  machine, installs the program, runs `python -m signals.flow` once and throws the machine away.
  So everything that must be kept is in the database.

Prefect still runs the steps and retries them. Its own schedule is not used here, because it needs
a program that runs all the time.

The keys are **GitHub secrets**. GitHub gives them to the one step that runs the job, and hides them
in the log. They are not in the code.

The data was copied from the laptop with `pg_dump` and `pg_restore`, so nothing had to be collected
or scored a second time. It was 42 MB.

### How it was tested

On 25 December 2026 the job ran once on GitHub, from the branch and not yet by the schedule. It took
under two minutes. It read 475 trials and found no new one, because the copy already had them. It
updated 20 companies in HubSpot and created none. There was nothing to score, so the Anthropic key
has not been used there yet.

A second run, from the main branch, also added nothing. A question asked from the laptop was
answered from the hosted database. To test a failure, one run got a wrong database address. It was
shown as failed and GitHub sent an email.

The first run by the schedule came on 26 December 2026. It was due at 6:17 Indian time and GitHub
started it at 12:16, so the schedule is not exact. It found nothing new, scored nothing and updated
the same 20 companies. After it, the job was turned off.

### Turning it off, and what it costs

GitHub has a switch for it: **Disable workflow**. Only scoring costs money, and each signal is
scored once. So running once a week costs about the same as every day. Money is saved only when
the job is off for more than 7 days, and then the older news is never scored.

### Limits

- GitHub can start a scheduled job late. It turns the schedule off after 60 days in which nothing
  happened in the repository.
- The repository is public, so the logs of the runs are public too.
- The free database holds 1 GB. Every version of every trial is kept, so it keeps growing.
