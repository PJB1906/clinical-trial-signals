# Clinical Trial Signal Tracker

Collects public clinical trial data every day, finds useful sales signals in it, and answers
questions about it. The plan and the definition of done for each step are in `docs/PLAN.md`.

## Rules

- **Commits and pull requests carry only the owner's name (PJB1906).** No co-author lines, no
  "Generated with" text, no session links, no other author, committer or signature. Before every
  push, run `git log origin/main..HEAD --format='%an <%ae> | %cn <%ce> | %G?%n%B'` and fix anything
  else you see.
- Name branches after the work, such as `feature/scraping`. Do not open pull requests; the owner does.
- Do not add a licence.
- Never ask for, print or commit an API key. The owner's keys are only in `.env` on the owner's
  laptop and in the GitHub secrets of this repository, which the daily job reads. A cloud session has
  no key, so anything that calls Claude has to run on the laptop or in the daily job.
- Work on one step of the plan at a time and stop when its checks pass.
- Do not claim something works unless you ran it. Say what was not run.

## The owner must be able to explain this code in an interview

- Prefer plain, short functions over clever ones. No new framework without asking.
- Comment the reason for a choice, not what the line does.
- After each step, update `docs/HOW_IT_WORKS.md` in simple English, then ask the owner three
  questions an interviewer might ask about that step and correct the answers.

## Commands

    .venv/bin/python -m pytest -q          # tests, using the signals_test database
    .venv/bin/python -m signals.flow       # one collection run

SQL changes go in a new numbered file in `sql/`. Every file must be safe to run twice.
