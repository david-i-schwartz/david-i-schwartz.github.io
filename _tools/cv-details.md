# Publication details (the `details` field)

Each entry in `_data/cv/publications.yml` can carry a `details` block. It holds the facts that records systems and exports ask for but the public CV leaves out: event dates, cities, chairs, editors, pages, article numbers, and where each fact came from.

**The CV page and the PDF never print `details`.** `_includes/pub-list.html` shows only the number, year, citation, link or DOI, and extra links, so a detail can be added or corrected without changing the public CV. To change what the CV shows, edit the citation.

Edit it in Pages CMS under **CV · 5. Publications**, in the box "Details for records and exports". Every field is optional, and every value is text (write dates as `'2026-06-15'`, quoted, so YAML keeps them as text).

| Field | What it holds | Used by |
|---|---|---|
| `event` | Event or conference name | records export |
| `event_start`, `event_end` | Event dates, YYYY-MM-DD | BibTeX `month` (start), records export |
| `session_date` | Day of your own session, YYYY-MM-DD | BibTeX `month` (first choice), records export |
| `session` | Session, track, or board | records export |
| `place` | Venue or building | records export |
| `city` | City, state, and country of the event | BibTeX `address` (talks and other works), records export |
| `host` | Host or sponsor | records export |
| `organizers` | Organizers or chairs, a list | records export |
| `editors` | Editors, a list ("et al." is skipped in BibTeX) | BibTeX `editor` (chapters, papers, books), records export |
| `listed_title` | Title as the event or publisher listed it, when it differs from yours | records export |
| `publisher`, `publisher_city` | Publisher and its city | BibTeX `publisher`, `address` |
| `series`, `volume`, `issue`, `chapter` | Where it sits in a series or journal | BibTeX `series`, `volume`, `number` |
| `article_number` | Article number, for journals and ACM papers without page ranges | records export |
| `pages` | Page range, like 153-194 | BibTeX `pages` (written 153--194) |
| `isbn`, `book_doi` | ISBN, and the DOI of the whole book or proceedings | BibTeX `isbn`, records export |
| `published` | Date published, YYYY-MM-DD or YYYY-MM | BibTeX `month` (last choice) |
| `status` | Like Online first or In press | records export |
| `event_link` | Event web page | records export |
| `rit_fs` | What happened in RIT's Faculty Scholarship system: when it was entered, and any difference from the CV | your own records |
| `sources` | Web addresses the details came from, a list | checking |
| `notes` | Anything else | your own records |

**Exports.** `_tools/make_bib.py` (the ORCID BibTeX files) uses the fields marked BibTeX above; a `month` is written only when the date falls in the entry's year. The keys (`schwartz-<type>-<number>`) don't change. A later export for RIT's next records system should read the citation fields (`title`, `authors`, `venue`, `year`, `doi`, `link`) plus this block, and map each row of the table to that system's form. Fields that system doesn't have can be skipped.

**Privacy.** This repo is public. Keep emails, home addresses, and anything confidential out of `details`, as everywhere else in `_data/`.
