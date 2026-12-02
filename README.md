# international-tax-law-corpus

[![corpus drift](https://github.com/avvohacker/international-tax-law-corpus/actions/workflows/corpus-drift.yml/badge.svg)](https://github.com/avvohacker/international-tax-law-corpus/actions/workflows/corpus-drift.yml)
[![publish atlas](https://github.com/avvohacker/international-tax-law-corpus/actions/workflows/pages.yml/badge.svg)](https://github.com/avvohacker/international-tax-law-corpus/actions/workflows/pages.yml)
[![python](https://img.shields.io/badge/python-3.11%2B-blue)](pyproject.toml)
[![license: all rights reserved](https://img.shields.io/badge/license-all%20rights%20reserved-lightgrey)](LICENSE)

A citable corpus of the UN Model Double Taxation Convention (2017 and 2021) and
the OECD material on the Multilateral Instrument — article by article, page by
page, every gap declared — and the server in `mcp/` that answers from it.

**This is the only active repository of the project.** It holds the corpus, the
atlas and the server. The bilateral treaty library is an external input: read at
the commit `mcp/provenance/library.yaml` names, never edited from here. There is
no second repository to keep in step.

**For machines:** [`corpora/`](corpora/) — the AKN, JSON and reading ledgers,
hashed and byte-reproducible — and [`mcp/`](mcp/), the MCP server that answers
from them; the contract they are held to is [`SPEC.md`](SPEC.md).

**For humans:** the atlas at
<https://avvohacker.github.io/international-tax-law-corpus/>, a view generated
from the committed artefacts.

## The atlas (a human view)

The published page is generated from what this repository commits, by
`tools/build_site.py`, and rebuilt by `.github/workflows/pages.yml` on every push
that changes an artefact. The generated HTML and search index are not tracked;
the design under `site/assets/` is. It gives you:

* the **2017 and 2021 editions** in full, article by article, with the
  alternatives kept as branches, the notes kept beside their paragraphs, and a
  stable anchor for every Article;
* the **2017 → 2021 diff**, computed from the two AKN documents rather than from
  the PDFs again: one Article added, 27 modified, six unchanged;
* the **MLI atlas**: a world map of the 107 jurisdictions in the OECD table, the
  39 Convention Articles and what each one does, and **one page per published
  position** with its reservations, notifications, choices, covered agreements
  and the lists its reservations announce;
* the **Model ↔ MLI crossing**, read in both directions: every Model Article
  names the MLI Articles that target it (or says that none does), and every
  mapping row links to each edition that prints the Article it changes;
* a **coverage page** joining the 107 rows of the signatories table with the
  103 published positions: which row has a document, which seven do not and
  why, the three companion documents, and the documents whose name the rule
  could not decide — computed once with the server's own matching rule into
  `derived/mli/coverage.json`;
* a **full-text search** over every Article — 67 Model articles and the 39
  Articles of the MLI Convention — and every published position: the inverted
  index is generated into `site/search-index.json` and queried in the browser,
  so the atlas can be searched without a server and no query leaves the page;
* the **declared gaps**, named with the reader's own reason, next to the
  material they qualify.

The first Pages run cannot create the site with the repository's automatic
token — the API answers `Resource not accessible by integration`. Enable it once
under **Settings → Pages → Source: GitHub Actions**, then re-run **Publish
atlas**. After that the workflow republishes on every push that changes an
artefact; the `enablement` step becomes a no-op once the site exists. A `smoke`
job then fetches what was published and compares the search page and the index
with a fresh build of the same commit, byte for byte, so a deployment that
uploaded the wrong bytes fails the run instead of being found by a reader.

## What the corpus holds

| Family | Held | Built from |
|---|---|---|
| UN Model **2017** | 33 articles, 4 notes, 828 source pages | `corpora/un-model/2017/` — AKN, manifest, span ledger, node index, markdown views |
| UN Model **2021** | 34 articles, 5 notes, 933 source pages; Article 12B is new | `corpora/un-model/2021/` — same shape, same provenance |
| MLI **signatories and parties** | 107 numbered rows, 91 parties, no gaps, status as of 15 September 2026 | one table read row by row, including three cells whose printed placements disagree |
| MLI **Convention mapping** | 39 Articles, titles read from the Convention itself | `corpora/mli/mapping.json`, with each row's effect and targets declared |
| MLI **country positions** | 110 documents declared → **103 published**, 7 declared unread; 2,092 options; 4,500 covered-agreement rows | one register entry per publisher's document, one JSON per jurisdiction |
| **Reservation scope lists** | 127 announced, **126 read**, 2,176 rows; six statements print two lists | the tables a reservation prints under itself, one reading per announcement |
| **Edition comparison** | 1 Article added, 27 modified, 6 unchanged | `derived/reports/diff-un-model-2017-2021.{json,md}` |

Every count above is produced by the artefacts; the atlas prints them from the
same files.

## What “faithful” means

1. **No claim without the bytes.** A citation names the artefact, the page and,
   where the project has one, the hash it was verified against. The source PDF is
   fetched and hash-verified, never redistributed; `provenance/sources.yaml`
   records the URL, the SHA-256 and what is built from it.
2. **A gap is an answer.** A list a document announces but never prints, a page
   the reading could not read, a jurisdiction absent from a table: the answer is
   the gap, named, with the reader's reason. It is not filled by analogy with a
   document that does hold it, and a `null` is not a “no”.
3. **Text and structure from the source.** The reading layer records every
   printed span with its page and position, decides each span by a rule in
   `rules/`, projects the kept spans into AKN, and proves by round-trip that the
   projection reproduces the classified stream exactly.
4. **Byte-reproducible.** Same sources, same code, same bytes. The drift control
   rebuilds every artefact and compares it with what is committed; the atlas is
   rebuilt before it is uploaded.

`SPEC.md` states the invariants one by one; `fixtures/invariants.yaml` is the
machine-readable half, and the meta-tests keep the two tied together.

The input PDFs are **not committed**: they are published documents with their
own terms, fetched, hashed and read locally; the repository commits the hash,
not the file. A country's position is quoted in the language its publisher used;
only this project's own text — code, comments, tests, reports, documents — is
English (invariant F13).

## The server, in `mcp/`

Six tools answer what a plain reading of the same files gets wrong: an
as-modified verdict with the chain of MLI Articles behind it, an MLI standing
with the name-match it made, a reservation-scope answer that refuses to close a
question the data leaves open, and a source list that keeps a check that could
not run apart from a check that passed.

```bash
pip install "git+https://github.com/avvohacker/international-tax-law-corpus.git@main#subdirectory=mcp"

export ITL_CORPUS_ROOT=/path/to/this/checkout
export ITL_LIBRARY_ROOT=/path/to/the/library/checkout
itl-mcp                      # speaks MCP over stdio
```

The server owns no data and reads no PDF. It answers from the two checkouts,
refuses when it cannot, and names the rule each tool applies in
[`mcp/README.md`](mcp/README.md). The library is checked out at the commit the
pin names, so a push there cannot silently change an answer here.

## Run it

```bash
python3 -m venv .venv                  # 3.11 or newer; pyproject.toml says so
.venv/bin/pip install -r requirements.txt

.venv/bin/python scripts/fetch-sources.py   # download and hash-verify the PDFs
                                            # (never committed; set ITL_SOURCE_CACHE
                                            # to reuse bytes an earlier run verified)

.venv/bin/python -m pytest -q               # the invariants and the probes
.venv/bin/python -m harness drift           # every artefact against its rebuild
.venv/bin/python -m harness status          # one line: is there a corpus, and what does it see
.venv/bin/python -m harness probes          # every probe, with its verdict

.venv/bin/python tools/build_site.py        # write the atlas into site/
.venv/bin/python tools/build_site.py --check  # compare site/ with a fresh build
```

`make test`, `make drift`, `make site` and `make check` wrap the same commands.
The atlas build uses the Python standard library only: no network, no PDF and no
new dependency.

CI runs the corpus control and the server control on the pinned interpreter and
on the two ends `requires-python = ">=3.11"` claims (3.11 and 3.14). Both
controls are filtered by the paths they read, so a README, a stylesheet or the
atlas does not fetch the 135.7 MB of sources; `guards.yml` runs the checks that
need no sources - F13, F14, the spec meta-tests and the atlas - on every push,
which is what keeps the filter a saving rather than a gap. The corpus control
prints the drift report and checks that every difference names a line or a
field in one rebuild (`--with-schema`), where it used to rebuild the corpus
twice. The block-reader gate runs as three shards beside the drift control
rather than after it, and the pinned interpreter and each compatibility
interpreter run the same five complementary partitions - the page-reading
gates split by their measured cost into three, the drift's own tests, and
everything else - so the floor and the newest release still run every test
once, without a shard waiting for another to finish. A red check is a finding: the repository
says which fact moved and why, or says that the check could not run.

## Declared gaps

The atlas prints these beside the material; they are repeated here because a
corpus that hides its gaps is claiming more than it holds.

* **7 documents are unread** — the OECD deposit notices, whose every page is a
  scanned image and whose only text is a rotated stamp. No OCR is used, so they
  are declared unread rather than published as jurisdictions that notified
  nothing.
* **One announced list is not read** — Gabon's Article 17: the statement
  announces a table and the table prints no row numbers in a left column.
* **One scope-list row has an empty cell** — Chile's Article 3, row 33; it is
  published empty rather than filled.
* **Three positions have no covered-agreements table** — Czechia's additional
  notifications and Morocco have no Article 2 section to read one from;
  Switzerland's has no dated table in that section.
* **One table has a gap in its numbering** — Papua New Guinea has no row 5. The
  run is published with the hole; a renumbered table cannot be checked against
  the page it came from.
* **Three cells in the signatories table disagree with a second placement** —
  published with their measurements, not decided silently.

The full list, with page numbers and reasons, is on the atlas under “What this
atlas does not hold” and in `corpora/mli/positions/batch-report.json`.

## Repository layout

| Path | What it is |
|---|---|
| `SPEC.md` | what faithful means, invariant by invariant |
| `DESIGN.md` | how the pipeline is built, and why |
| `corpora/un-model/` | the two Model editions: AKN, manifest, span ledger, node index |
| `corpora/mli/` | the signatories table, the Convention mapping, every position |
| `derived/markdown/` | one Markdown view per Article and per position |
| `derived/reports/` | the 2017 → 2021 diff, in Markdown and JSON |
| `rules/` | the classification rules the reader applies, one rule per line |
| `provenance/` | every source with its URL, hash, date, rights note and outputs |
| `harness/` | the reading, projection, views, probes and generated status board |
| `tests/` | the invariants, the probes, and the atlas checks |
| `scripts/` | fetch, read-audit, discipline vendoring and the discipline drift |
| `vendor/akn/` | the AKN 3.0 schema, vendored and hash-pinned |
| `sealed/` | the one source that cannot be fetched automatically, encrypted |
| `mcp/` | the server: six tools, its fixtures, its tests, its own README |
| `tools/build_site.py` | the atlas and search-index generator |
| `site/assets/` | the tracked design of the atlas, including the search client |
| `data/natural-earth/` | public-domain boundaries for the MLI map |
| `docs/guide-maps-and-tables.md` | the project in plain language, for a reader with no software background |

## Rights

See [`LICENSE`](LICENSE) and [`TDM.md`](TDM.md). All rights reserved; the
repository is public and source-visible. Contact avvohacker@gmail.com before any
reuse beyond reading. Text-and-data mining and AI/ML training rights, including
generative training, are expressly reserved. Third-party rights in the source
documents remain with their holders.

Not legal advice. Before quoting an instrument, check the official source and
the current status.
