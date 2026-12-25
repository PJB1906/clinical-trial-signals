# Sources and their rules

What each website allows was checked **before** any code was written, on 24 December 2026. Terms can
change, so check them again before adding a site or if a site complains.

## Sites we collect

| | Orion Pharma | BioArctic |
|---|---|---|
| News page | [orionpharma.com](https://www.orionpharma.com/newsroom/all-news/?type=Releases) | [bioarctic.com](https://www.bioarctic.com/media/press-releases/) |
| `robots.txt` | Allows it. Only `/episerver/` and `/utils/` are closed. | Allows it. Only `/cdn-cgi/` is closed. |
| Terms of use | [Read in full.](https://www.orionpharma.com/policies/about-this-website-and-site-terms/) "The use of press releases and other documents classified as public is permitted in public communications if the source for the information is referred to in an appropriate manner." | None found. Looked in the footer, the cookie, privacy and media pages, and all 945 addresses in the sitemap. There is only a copyright notice. |
| What that means for us | Permission, if we name the source. Other content may be stored on your own computer for personal use only. | Nothing forbids it, but nobody gave permission either. Copyright still applies. |

### What we promise in return

- Every request says it comes from a program (`press-release-collector/1.0`). We never pretend to be
  a browser.
- At least 2 seconds between requests, and each release is downloaded only once.
- `robots.txt` is read again on every run. If it stops allowing us, that site is not collected.
- The full text is stored only in our own database. Answers and reports name the company and link to
  the release. Do not publish the texts, and do not put copies of the pages in this repository.
- The search runs on our own computer. To write an answer, the parts that fit the question are sent
  to Claude through Anthropic's API. Anthropic
  [may not train on them](https://www.anthropic.com/legal/commercial-terms) and
  [deletes them within 30 days](https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data).
- Releases name press contacts and their phone numbers. They are there for journalists. Never turn
  them into sales contacts.
- Ask both companies first if this becomes a commercial product. Read Orion's terms again before
  step 6 moves the database off your own computer.

## Sites we skip

"Refuses" means the site answers our honest name with an error. Getting past that would mean lying
about who we are, so it counts as a no.

| Reason | Sites |
|---|---|
| `robots.txt` closes the whole site | Akeso |
| Refuses our program | AstraZeneca, Bayer, BeOne, BioNTech, Ferring, Haleon, Incyte, Jazz, Johnson & Johnson, Lilly, Merck KGaA, Mesoblast, Nestlé, Novartis, Pfizer, Regeneron, Revolution Medicines, TG Therapeutics, Zealand |
| Terms forbid scraping or data mining by name | Amgen, Boston Scientific, Cochlear, Genentech, Merck & Co. (MSD), Zimmer Biomet |
| Terms forbid storing content in a database | Gedeon Richter |
| Terms allow only personal, private or non-commercial use. We look for sales signals, so we do not count that as a yes. | Alfasigma, ALK, Alnylam, argenx, Astellas, Bial, Biogen, Biotronik, Camurus, CatalYm, Celltrion, Chiesi, Danone, Eisai, Faron, Galderma, GSK, Idorsia, Krka, LEO Pharma, Lundbeck, Otsuka, Pharming, Sanofi, Servier, Sobi, Takeda, Teva, UCB, ViiV |
| Terms forbid copying, or need written permission | Bavarian Nordic, Edwards, Grifols, Hansa Biopharma, Ipsen, Kyowa Kirin, Menarini, Novaliq, Octapharma, Roche, Siemens Healthineers |
| Press releases may be used for news reporting only | Fresenius |

LinkedIn and G2 are never scraped.

## Possible later

These looked open on the same day (`robots.txt` allows them and their sitemaps list no terms page):
Alligator Bioscience, HepaRegeniX, Isofol, Philogen and Ribocure. Do the full check before adding one.
