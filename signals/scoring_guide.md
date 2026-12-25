# Scoring guide

The sales team sells help with running clinical trials: finding hospitals and patients, lab work and
managing the data. A signal is a trial or a press release. It gets three labels.

## Type: what happened?

1. `planned`: a trial is planned and has not started yet.
2. `running`: a trial has started or is still going on.
3. `finished`: a trial has ended, or its results are out.
4. `stopped`: a trial was stopped early, paused or cancelled.
5. `product`: news about a medicine but not about a trial, such as an approval, a price or the right
   to sell it.
6. `company`: news about the company itself, such as money, shares, people or meetings.

The status of a trial decides its type, so only press releases need a decision. If two types fit,
take the one that the title is about.

## Relevance: how much help does the company need with a trial, now or soon?

- `high`: a lot. Many patients or hospitals are needed, or the patients are hard to find. This is the
  usual case for Phase 2, Phase 3 and Phase 1/2, and for rare diseases.
- `low`: a little. The trial is small or simple. This is the usual case if it is only Phase 1, is
  Phase 4 or has no phase (NA), and for healthy people, food supplements, cosmetics and devices.
- `none`: no help, because the company looks for nobody. The trial has ended or was stopped. It takes
  no new people (ACTIVE_NOT_RECRUITING), only invited ones (ENROLLING_BY_INVITATION), or only people
  from an earlier trial. Or the news is not about a trial.

If a trial has ended and the text says that the next one is coming, then relevance and urgency are
about the next one.

## Urgency: how soon should the team call?

- 5: this week. The trial starts in the next 3 months, or should have started already. The company
  is choosing its partners now.
- 4: this month. The trial started in the last 3 months and needs people now.
- 3: in the next months. The trial starts in more than 3 months, or it is announced without a date.
- 2: no hurry. The trial started more than 3 months ago and still takes new people.
- 1: do not call. This is always the urgency if the relevance is `none`.
