# international-tax-law-mcp

[![mcp-drift](https://github.com/avvohacker/international-tax-law-corpus/actions/workflows/mcp-drift.yml/badge.svg)](https://github.com/avvohacker/international-tax-law-corpus/actions/workflows/mcp-drift.yml)
[![python](https://img.shields.io/badge/python-3.11%2B-blue)](pyproject.toml)
[![license: all rights reserved](https://img.shields.io/badge/license-all%20rights%20reserved-lightgrey)](../LICENSE)

The query layer over the corpus and the bilateral library, committed in the
corpus repository under `mcp/`.

## Where this lives now

The server is committed in the corpus repository, under `mcp/`, and it is the
repository that runs it: `.github/workflows/mcp-drift.yml` stands at that
repository's root, because GitHub reads the workflows of a repository from its
root and from nowhere else, and the answers below are checked there on every push
and every week. This folder is the addendum — the package, its tests, its
fixtures and the copy of the shared discipline it holds - and how far it travels
was measured rather than assumed: exported with `git archive` into a temporary
directory and run there against the two roots, **the server answers** (both
verdicts below, and its refusals) while **8 of its 156 tests fail**, because
those tests read this repository's workflows, its board and its machine-trace
rule, and a folder sitting by itself has no `.github` above it. So the portable
part is the server; the suite is the part that holds the seat, and it is to be
run where the server is committed. The repository the server was built in stands
alone and is private now, and it is not a way in: a reader sent there gets
nothing. This folder is its home, and it is where the first version of the whole
thing was also run alone.

Two consequences for a reader, and both are stated rather than discovered:

* `ITL_CORPUS_ROOT` points at the corpus checkout, which is the repository that
  holds this folder — `..`, if you are reading from here;
* the rest of this document describes the server and reads as if it stood alone.
  Where it says "this repository", read "this folder, and the workflows and the
  rights declaration of the repository that holds it": the terms are the corpus'
  own ([LICENSE](../LICENSE), [TDM.md](../TDM.md)), and there is no second copy
  of them in here.

## Where this fits: the corpus, the pinned library, this folder

Three things, one contract of fidelity:

* **corpus** ([international-tax-law-corpus](https://github.com/avvohacker/international-tax-law-corpus)) — the citable base: UN Model 2017 and 2021 plus the OECD MLI framework (mapping, signatories and parties, country positions). Closed scope, byte-reproducible, every unit traceable to its page. **State**: both editions and every view built, anti-drift control in CI; it also holds this server, under `mcp/`.
* **library** ([international-tax-law-library](https://github.com/avvohacker/international-tax-law-library)) — the bilateral treaties people work on, contributed as they go, under the same fidelity contract (source hash, page-anchored units, declared gaps, no invention). Invitation: as you work a treaty, put it here. **State**: contract walking — two treaties in (`uk-us-2001` US–UK 2001, `no-uk-2013` UK–Norway 2013).
* **mcp** ([this folder](.), in the corpus) — the query mind over corpus plus library: treaty questions answered from the data (as-modified verdicts, with the chain of MLI Articles behind each one), never from guesses. **State**: server — six tools answering from the two checkouts and refusing when they cannot; tested over the protocol in CI.

## Current state: the server answers, and refuses

This layer owns no data. It reads the artefacts the corpus and the library
commit, and it must be told where they are — never left to guess a path:

```
ITL_CORPUS_ROOT    the international-tax-law-corpus checkout
ITL_LIBRARY_ROOT   the international-tax-law-library checkout
```

Both are validated at startup against what the repository they claim to be
actually looks like, so a wrong path fails immediately with a message rather
than quietly becoming a wrong answer later. The server reaches for no network
and reads no PDF: the corpus and the library already publish their text as
committed JSON with a hash per unit, and their own registers pin those units'
sources, so that is what it answers from and what it checks against.

## The tools

Six tools, each with a defined answer and a defined refusal, and each kept for
one reason: **it applies a rule the files do not state.** Reading a file is what
GitHub's own MCP server already does, better than this one could, so a tool that
only lists or hands back what is committed would be a second way to do a thing a
reader can already do; what is offered instead is what a plain reading of the
same bytes gets wrong. That is the criterion, and it is why `list_treaties` is
not here any more: what the library holds is its `treaties/` folder, one
directory per treaty, and listing it needs no server. Every row below names the
rule its tool applies.

| Tool | Answers | The rule it applies | Refuses |
|---|---|---|---|
| `read_treaty_page` | one page, with the hash it was built from recomputed and compared | recompute the hash from the bytes and compare it with the one the file declares about itself, instead of trusting the declaration | a page number the treaty does not have |
| `mli_status` | one jurisdiction's MLI standing: signed, deposited, in force since — with the spelling the table prints and the match method | match a name the table may print with a footnote marker or in a longer official form, and say which match it made | to promote a signatory to a party; to pick between two plausible rows (an ambiguous name is reported as ambiguous, not silently resolved) |
| `as_modified_verdict` | what the MLI does to one treaty, and the chain of Articles behind that verdict: each Article beside what the corpus says it changes and the words each party's own position files on it, with the page | decide from the parties' MLI standing and the covered-agreement lookups, and report the links it constructed apart from the ones it looked up | a treaty the library does not hold; a verdict the data cannot support; a committed verdict the data has moved under (`stale`, naming the input that moved and the command to run) |
| `compare_model_editions` | one UN Model Article in the 2017 and the 2021 editions, with each edition's own units cited and the edition that does not print the Article named as silent | read each edition's own node index, so an Article one edition does not print comes back as that edition's silence rather than as an absence from the Model | to answer from the edition that happens to hold the provision; to summarise the corpus's own edition diff rather than quote it |
| `reservation_scope` | whether one treaty falls inside the reservation each party filed on one MLI Article, with the row, the page and the provision the statement prints as the evidence, and the list it read for a `false` | keep the kinds a document files under an Article apart — a `Reservation` from a `Notification` that only announces a list — and answer three-valued | to answer "not on the list" from a table the corpus could not read (that answer is `null` with the reader's own reason); to close a treaty's question when a party whose document the corpus holds leaves it open |
| `sources` | every artefact the server read, how each was verified, and the commit the library is on (or the reason a checkout has none) | keep three strengths of check apart: a hash recomputed from the bytes, a hash the file declares about its source and found in the register, and a check that could not run | to call a check a pass when it could not run |

### The reservation question, on its own

A reservation that prints the agreements within its scope settles, for one
treaty, whether it reaches it — and that is a question an agent usually has by
itself, without wanting the whole as-modified chain. `reservation_scope` asks it
for one MLI Article at a time and answers three-valued, per party:

```
reservation_scope(treaty_id="no-uk-2013", mli_article="Article 4")
→ answer: true, answered_by: [Norway]
  Norway: row 28 on page 6 of norway.json — "United Kingdom", "Article 4(4)"
```

The row and the page travel with the answer, so the match can be checked at the
source and rejected; the treaty's own answer is `true` when any party's list
names it, `false` only when every party whose document the corpus holds answered
false, and `null` otherwise — a party that filed nothing, or a list the corpus
could not read, leaves the question open rather than turning a gap in the data
into a finding about the treaty.

## When the answer is `not-modified`

The library holds the **US–UK convention of 2001**. Asked what the
MLI does to it, the server answers `not-modified`, and it says why: the United
States is not a signatory or party to the MLI at all, so no MLI provision
modifies a treaty it is party to. That rests on a row *absent* from the
signatories table, not on a favourable reading of one — and the reasoning
prints the absence as the reason.

The chain is shown beside it. The UK's own MLI position document carries a
covered-agreements table that names the United States of America, at entry 113
of page 18, and the server reports it as **the UK's** table, naming the USA —
not the other way round. That attribution is asserted by a test, because an
earlier build of this server said the opposite: it read the filed table as the
other state's document. Two facts that look alike are kept apart on purpose:

* the **UK** filed a position document that lists this treaty as covered;
* the **US** has filed no position document in the corpus at all.

## When the answer is `modified`

The second treaty is the **UK–Norway convention of 2013** (`no-uk-2013`), and
it is the case the verdict was built for and could not previously exercise:
both parties are MLI parties with the MLI in force for each (Norway since
1 November 2019, the UK since 1 October 2018), and *both* position documents
list the treaty as a Covered Tax Agreement — Norway at entry 28, the UK at
entry 78, each printing the same signature date, 14 March 2013.

The chain comes back with it: **23 Articles**, because that is how many the
corpus maps as acting on a Covered Tax Agreement. It is deliberately not
shorter than that. An Article nobody spoke about is still an Article that
changes treaties, so it is listed with a reading that says plainly that neither
party's document records a reservation, notification or choice on it — leaving
those out would let the chain read as less than it is.

Each link carries the corpus's own statement of what the Article does and which
of the treaty's articles it targets, beside the words each party filed, with
the page. Two of those links are worth quoting, because reporting them flat
would have produced the wrong answer twice over:

* **Article 8 (dividend transfer transactions)**, which targets the treaty's own
  Article 10, is reserved by **both** parties. The UK's reservation is
  unqualified; Norway's runs "*to the extent that the provisions described in
  Article 8(1) already include a minimum holding period*". Flattened, the two
  would read identically. The qualifier is kept, quoted, and named in the
  reading, so a conditional reservation is never presented as an absolute one.
  Both statements then continue "*the following agreement(s) contain(s)
  provisions that are within the scope of this reservation*", and the corpus
  reads those tables, so the chain answers the question the list was printed
  for — with the row and the page it read from. For this treaty that cuts both
  ways: on **Article 4** Norway's list (9 rows, page 6) names the UK at row 28,
  provision *Article 4(4)*, so the reservation reaches it by that party's own
  list; on **Article 8** Norway's list (5 rows, page 14) does not name it, so by
  that party's own list it does not. Where a statement announces a list whose
  table this corpus could not read, the answer is reported as what it is — the
  position **cannot be read from this data** — because a gap never answers "no".
* **Article 9 (capital gains)** records a reservation on each side that takes out
  *Article 9(1)*, not the whole Article. It is not reported as an entirety
  reservation, because the documents do not say that.

And one thing the chain does not do, stated as a silence rather than a guess:
the corpus holds each party's position and the MLI's Article-to-provision
mapping, but not the Convention's own **compatibility clauses**. Where the two
parties chose differently, or reserved on one side only, or reserved with a
qualifier, the server sets out each party's own words and does not decide which
modification ends up applying. That decision is not in this data.

Every answer also carries what the data cannot say (`silences`) and every rule
the verdict needed that the data itself does not hold (`assumptions`), so the
part a reader has to decide for themselves is labelled rather than smuggled in.

## One Article, two editions

The corpus holds two editions of the UN Model, and they are two documents: the
2021 edition added **Article 12B** (income from automated digital services),
which the 2017 edition does not print at all. `compare_model_editions` puts the
same Article from both editions side by side and cites each edition's own units
— their eIds, numbers and pages, read from that edition's node index.

The half that matters is the silence. An answer that quoted only the edition
holding a provision would present an addition as if it had always been there, so
an edition with no node for the Article is named as **silent**, together with the
eId that was searched for. Where the corpus's own edition diff
(`derived/reports/diff-un-model-2017-2021`) classifies the Article, that entry
travels with the answer unparaphrased — it quotes the whole old and new text of
every unit it calls changed — so the reader sees which half of the answer came
from where.

What the tool does not do is decide what a difference means for any treaty. It
reports what the two editions print, and leaves the reading to the reader.

## What it saves, measured against reading the same files

A server is worth starting only if the answer is not already sitting in the
files a reader would have opened. That is testable, so it was tested here
instead of argued.

**The method.** Four questions — `as_modified_verdict("uk-us-2001")`,
`as_modified_verdict("no-uk-2013")`, `reservation_scope("no-uk-2013",
"Article 7")` and a refusal, `as_modified_verdict("no-treaty-lives-here")` —
were put to a running server with every `open()` traced, so the material below
is the set of files the server really reads rather than an estimate of it. The
four calls touch **24 files, 441.5 KB**, of which seven are data: one MLI
position document at 117.9 KB, two treaties at 103.8 KB and 75.4 KB, the
signatories table, the mapping, and the two provenance files. The expected
answers are the ones recorded in `fixtures/expected-answers.json` — regenerated
by `python -m itl_mcp.drift --write`, never written by hand — so the comparison
is against an answer key that is already a control.

**The material is small enough to read by hand.** Half a megabyte is not a
reason to start a process. The cost is elsewhere: the rules that decide the
answer are not in the files. Asking those same questions of those same seven
artefacts, with no server, splits into cases where a careful reading and the
committed answer part company — each line below checked against the artefacts
in this checkout:

| the question | read plainly, from the same files | the server's answer |
|---|---|---|
| is the UK an MLI party? | a lookup for `"United Kingdom"` matches **no row** of the 107 in `corpora/mli/signatories-and-parties.json`: the row is printed `United Kingdom*`, marker and all (row 105, page 5) | found, with the spelling the table prints and the match method named, so the marker is visible rather than a silent miss |
| is the United States? | also **no row** — the same answer as the UK, from the same lookup | the two nothings are different facts, and it says so: the US shares no leading words with any of the 107 jurisdictions, so `uk-us-2001` is `not-modified` because the MLI cannot bear on it at all |
| is `no-uk-2013` inside Norway's Article 7 reservation? | Norway's document files **2 statements** under Article 7 and neither is a `Reservation`; the second is a Notification that *announces* a list ("the following agreement(s) is(are) not subject to a reservation … identified below") for which the corpus captured no rows | `null`, with `announces_a_list_not_captured: true` and the kinds named: the Article files no scope to be inside, and the announced list is not in the corpus to be quoted |
| the same for Article 4? | Norway's document files **2 entries** there, one `Reservation` and one Notification — the kind is the whole question, and Article 8 mixes the two as well; the `Reservation` prints its agreements, the UK on row 28 of page 6 | `true`, travelling with that row, that page and the provision printed beside it — an answer a reader can reject at the source |
| which Articles modified `no-uk-2013`? | the treaty↔covered-agreement link has **no key in either repository**: it is built from the counterparty's name plus the signature date, and a plain reading either reports it as committed data or drops it | the construct is reported as a construct (`constructed_links`) and the separations that follow from it as `assumptions`, so what was read and what was inferred are not the same field |
| a treaty the library does not hold | a slug that matches no directory returns nothing, and nothing distinguishes "the library does not hold it" from "my lookup missed it" — while the tempting failure is to answer by analogy with a treaty it does hold | `undecidable`, with the reason and the note that this is a real answer |

Read the rows the other way round and the shape is the same: the server's
contribution is not the bytes, it is the naming of a marker, the separation of
two absences, a refusal that stays a refusal, and evidence that travels with
the claim.

**The baseline, measured.** `experiments/plain_reader.py` is a reader with no
server at all — it reads the same artefacts and applies the plainest rule each
question suggests — and `experiments/score_answers.py` scores it against the
key. Three variants, and the differences between them are the finding:

| reader | wrong verdict | gaps filled | citations that do not carry the fact |
| --- | --- | --- | --- |
| a name matched as the table prints it | **1** | **1** | 0 |
| the marker stripped, a longer official form accepted | 0 | **1** | 0 |
| the same, plus answering what it cannot find | 0 | **2** | 0 |

So the marker costs a verdict, the announced list costs a gap in every variant
(the rule that saves it is the server's, and no amount of careful reading
recovers a list that is not in the file), and answering what one cannot find
costs the fourth question. Method, key and counters:
[`docs/score-without-the-server.md`](docs/score-without-the-server.md).

**What is not measured, and why.** No model was called. This repository holds
no model and no credential to one, and the machine these numbers were taken on
has no such key either, so no model's error rate appears in this section and
none is claimed: a number invented here would be exactly the failure this server
exists to prevent. The protocol is one command away, not one experiment away —
`experiments/score_answers.py ask` sends the four questions and the eight
artefacts to an endpoint named by environment variables, and the same scorer
grades the reply with the same three counters, tested against hand-built
transcripts. What is counted, and what each counter means, is in
[`docs/score-without-the-server.md`](docs/score-without-the-server.md).

## Verification: three kinds of check, and they are not equally strong

Every answer is a claim about bytes somebody committed, so the server re-checks
them before answering. `sources()` returns the whole ledger, and each check
names which kind it is:

* **bytes** — the hash was recomputed from the committed file and matched. The
  strongest: the file on disk is the file the project pinned.
* **register** — the hash a file declares about its *source* was found in the
  corpus's own provenance register. The source PDFs are never committed (the
  hash, not the file, is the contract), so this proves the artefact still names
  the registered source, and not that the source is unchanged.
* **self** — a declaration compared with another declaration in the same file.
  A cross-check, and nothing more.
* **absent** — the check could not run at all; the reason is given, and it is
  never counted as a pass.

The chain rests on the corpus's **MLI mapping**, and that the mapping's declared
source hash is the one the corpus register pins for the MLI convention text is
a `register` check like every other: read, not assumed. (That register is
`provenance/sources.yaml`, which is why PyYAML is the one non-`mcp` dependency
here. The PDFs still are not read.)

Against the current checkouts that ledger is **182 checks: 177 matched, 5
unprovable with a stated reason, 0 disproved**. All five are the same limit,
honestly named: a source whose bytes are deliberately not committed (the two
Model PDFs and the two treaty PDFs), and one declaration that is about the table
as printed in the source rather than about the committed JSON.

Getting to that took a repair worth recording, because it is the same
failure in the other direction. The register names six of its files the way the
publisher spells the country (`mli-position-czech-republic.pdf`, `-turkey.pdf`,
`-china.pdf`, `-hong-kong.pdf`, `-russia.pdf`, `-cote-divoire.pdf`) while the
published positions use slug form (`czechia`, `turkiye`,
`china-people-s-republic-of`, `hong-kong-china`,
`russian-federation-provisional`, `cote-d-ivoire`). Deriving the filename from
the slug reported those six as *unprovable* when the data could prove them — a
false silence, which is as wrong as a false claim about bytes. The check now
matches the hash the artefact declares, and names the file the register
actually holds, so a spelling divergence is reported instead of mistaken for
missing evidence. The whole family of 103 positions is asserted in one test, so
the next one cannot slip through as a sample.

## Running it

The shortest way, for someone who wants only the server and no clone — `pip`
builds the package from `mcp/` alone, takes the two dependencies from PyPI at the
versions `requirements.txt` pins, and installs the `itl-mcp` command:

```bash
pip install "git+https://github.com/avvohacker/international-tax-law-corpus.git@main#subdirectory=mcp"
```

Working inside the folder itself:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt     # the pinned versions CI runs
.venv/bin/pip install -e . --no-deps          # the `itl-mcp` command itself

export ITL_CORPUS_ROOT=/path/to/international-tax-law-corpus
export ITL_LIBRARY_ROOT=/path/to/international-tax-law-library
.venv/bin/itl-mcp
```

`requirements.txt` installs the pinned dependencies but not this package, so the
`itl-mcp` command comes from the second line. Running
`.venv/bin/python -m itl_mcp.server` from **this folder** needs no install at
all: `-m` reads a package from the working directory, and the working directory
is `mcp/`. From the corpus root above it, name the folder instead
(`PYTHONPATH=mcp .venv/bin/python -m itl_mcp.server`) — what does not work is
standing at the root and expecting `itl_mcp` to be importable, because that
package is here and not there.

Both roots are required: with either missing the server exits naming the one it
wants instead of starting half-configured. It speaks MCP over stdio, so an MCP
host starts it as a subprocess and has to pass those two variables itself,
because the server does not read them out of an environment the host never set:

```json
{
  "mcpServers": {
    "international-tax-law": {
      "command": "/path/to/.venv/bin/itl-mcp",
      "env": {
        "ITL_CORPUS_ROOT": "/path/to/international-tax-law-corpus",
        "ITL_LIBRARY_ROOT": "/path/to/international-tax-law-library"
      }
    }
  }
}
```

## Testing

```bash
ITL_CORPUS_ROOT=... ITL_LIBRARY_ROOT=... .venv/bin/python -m pytest -q
```

The suite reads the real checkouts, because the point of this server is that it
answers from those artefacts and not from fixtures that could agree with a bug
(`docs/status.md` is the generated board: how many questions are recorded, how
many facts, and what the control reads). Six of them are worth naming:

* it tampered with a page on purpose — one word swapped for another of the same
  length — and asserts that verification then **fails**. A check that cannot
  fail is not a check.
* it starts the server as a subprocess and speaks MCP to it over stdio: the
  handshake, the tool list, and calls whose answers are read off the wire. The
  in-process tests would stay green for a package that cannot finish a
  handshake, and that would not be a server.
* it verifies **every** published MLI position, not a sample, and asserts that
  each one names a source the register actually pins. That guard is what would
  have caught the six false silences above before a reader did.
* it asserts the chain for the UK–Norway convention: that it covers every
  Article the corpus maps and not only the ones a party spoke about, that
  Norway's Article 8 reservation keeps its qualifier while the UK's has none,
  and that the agreements each statement prints inside its reservation are
  looked up for this treaty — on the list with its row and page, or not on it —
  while a list the corpus could not read leaves the question open instead of
  answering "no".
* it asserts the comparison of the two Model editions: that the 2017 edition is
  reported **silent** on Article 12B rather than answered from the edition that
  holds it, that a modified Article names all four of the diff's buckets so an
  empty `renumbered` cannot read as a bucket never looked at, and that the diff
  really does carry the text of every unit the answer then summarises by count.
* it holds the committed verdicts to the data — the bytes a computation writes,
  and a moved digest making the tool refuse, the second by pointing the tool at a
  tampered copy rather than by trusting the first.
* it scores a reader with no server against the key, and holds the baseline
  this README publishes: one wrong verdict for the reader that matches names as
  the table prints them, one gap filled in every variant, two for the reader
  that also answers what it cannot find. A trap that closes in the data is
  reported here rather than quietly leaving a table.
* it compares every answer the README promises with the same answer recorded
  earlier, and names the fact that moved, from what to what, and what kind of
  upstream change could have moved it. See below.

The CI control (`mcp-drift`) reads the corpus where it stands and checks out the
library at the commit `provenance/library.yaml` names — never at its default
branch, because these answers are a claim about specific bytes and a branch moves
under the checkout meant to reproduce them. So a push into the library cannot
turn this run red without a line here changing, and the day the library gains a
treaty the server should answer from, moving that pin is the edit that says so:
the run then fails where the new answers differ, and the claim is re-earned in the
same commit as the pin. The control also refuses to let a missing checkout turn
into a skip, and runs this suite against both checkouts. This layer owns no data
to rebuild, so the drift it can see is the one only it can see: an answer moving
because the bytes it was earned on moved.

To ask whether the library has moved since, without opening the register:
`python -m itl_mcp.library_pin`. It reads the pin, asks the remote for its
`main`, and answers with an exit code as well as a sentence — `0` the pin is the
head, `1` the library has moved and this server still answers from the pinned
bytes, `2` the remote could not be asked, named with the reason, because an
unknown is not a `no`. It clones nothing and writes nothing, so it can be run
while a suite is running.

What that control costs is measured rather than assumed, with the corpus'
`scripts/read-audit.py` — the tool that records every file a command really
opens, however many times it opens it:

| command | corpus | library |
| --- | --- | --- |
| `python -m itl_mcp.drift` | 15 files, 9.5 MB | 2 files, 183 KB |
| `python -m pytest -q` | 116 files, 14.3 MB | 2 files, 183 KB |

The drift job's corpus bytes are nine tenths two files, the two UN Model
editions' span files, because a verdict about their pages has to be re-read from
those pages. The suite's 14.3 MB is essentially all of `corpora/`: one
jurisdiction file per assertion. There is no honest way to read *less* — the
bytes are the evidence, and reading the corpus' `derived/index.json` (207 KB)
instead would replace a verification with trust in a summary of it. What these
jobs do not pay is the corpus' own billed cost: they fetch no PDF, so the 135.7
MB the corpus' control downloads is not here, and the whole control reads about
what the checkout weighs.

What there *was* an honest way to read less is the same bytes again. The table
above is what has to be present; what the commands actually moved was 19.5 MB and
240 MB, because the second question about an edition hashed the same two ledgers a
second time — 94% of the suite's I/O was re-reading 116 files. `itl_mcp/artefacts.py`
now reads each artefact once per run, keyed on its size and its mtime: an
artefact edited under a running process gains a new key and is read again, and one
that is not is served from memory. A digest is a pure function of bytes this
process never writes, and the documents are handed out as they were parsed, so no
answer can change:

| command | corpus, before | corpus, now | library, before | library, now |
| --- | --- | --- | --- | --- |
| `python -m itl_mcp.drift` | 19.5 MB | 9.5 MB | 550 KB | 183 KB |
| `python -m pytest -q` | 240 MB | 14.5 MB | 5.7 MB | 183 KB |

`tests/test_artefacts.py` holds the other half of the claim: a ledger that grew,
and a ledger edited to the same length, both fail their bytes check on the second
read through `verify_manifest_edition`, so the memo is not a place a tampered
artefact hides. The one thing the key cannot see is an in-place write that leaves
both the size and the mtime exactly as they were; nothing in these checkouts does
that, and `forget()` is there for a caller that has.

```bash
# read from the corpus this folder is committed in, and about its own checkout
ITL_CORPUS_ROOT=.. READ_AUDIT_ROOT=$PWD/.. \
  .venv/bin/python ../scripts/read-audit.py module itl_mcp.drift
```

The rules this layer holds about itself are not its own either. What may not be
committed about a machine, how a workflow is read, what the status board owes a
reader, what a pin says about the copy it holds, and where a document sends a
reader who wants the server are vendored from the corpus in `vendor/discipline/`
and pinned in
`provenance/vendored-discipline.yaml`; the `discipline` job of the corpus'
workflow refuses a copy that has drifted from that pin or from the corpus' own
current rules, because the three layers once had three copies of them and nothing
compared them. The workflows that run *these* tests, and the repositories they
check out, are read by `itl_mcp.ci.repository`: the corpus' root when the server
is committed inside it, this folder when it is a checkout of its own.

The same control runs on three interpreters: the pinned 3.13, and - because
`requires-python = ">=3.11"` is a claim and this is the layer a user installs -
the floor (3.11) and the newest release (3.14). The floor job also installs the
package and speaks MCP to the installed `itl-mcp` command, which is the entry
point the suite does not otherwise touch: it drives `python -m itl_mcp.server`.

## The answers are recorded, so a move is named

An assertion that fails says *that* a claim broke. It does not say which answer
moved, from what, or what kind of upstream change could have moved it — and a
verdict moving is a different event from a page hash moving, wanting a different
repair. So the answers the README promises are recorded as named facts in
`fixtures/expected-answers.json` — every tool above, from the verdict and the MLI
standing to the reservation question, the page hash, the silent edition and the
inventory of what was read — and compared field by field:

```bash
export ITL_CORPUS_ROOT=... ITL_LIBRARY_ROOT=...
python -m itl_mcp.drift            # compare; non-zero when anything moved
python -m itl_mcp.drift --write    # record the answers the checkouts give now
python -m itl_mcp.status --write   # regenerate docs/status.md
```

A move prints the fact, what it was, what it is, and what a move of that fact
implies — declared per fact in `itl_mcp/drift.py`, so a page whose text shifted
is not explained in the same sentence as a verdict that flipped. The CI control
runs this before the suite, so a red run leads with the fact rather than with an
assertion line.

The fixture is **generated**, never hand-written. A value somebody typed can
only ever be compared with what somebody typed, and stops being a check the
moment it is copied: `--write` is what records an answer, and running it is a
decision taken after reading the move, not a way to make a red run green.

How a fact is named, and how a report is read, is written down in
[`docs/drift.md`](docs/drift.md).

## The verdict, committed, and readable without installing anything

`fixtures/verdicts/<treaty>.json` holds the citable half of a verdict — the
verdict, the Articles behind it, the lookups, the silences and the **hashes of
every input it was computed from** — one file per treaty the library holds. It is
the smaller half of the study in [`docs/verdict-as-artefact.md`](docs/verdict-as-artefact.md),
built and measured: **4.6 KB** for the US–UK convention and **13.2 KB** for the
UK–Norway one, both far below the megabyte a reader returns in full, so a reader
that installs nothing can read what the MLI does to a treaty and which Articles
do it.

One command writes them and one holds them to the data:

```bash
export ITL_CORPUS_ROOT=... ITL_LIBRARY_ROOT=...
python -m itl_mcp.skeleton --write    # write them, from the data, by command
python -m itl_mcp.skeleton --check    # fail when one is not what a computation writes now
```

The file is a **control, not a source**. `as_modified_verdict` still computes its
answer from the artefacts on every call; what the skeleton adds is the one thing a
computation cannot notice about itself — that an answer was committed and has
since been overtaken. When one of the recorded digests has moved, the tool answers
`stale`, names the artefact and the two digests, and says which command to run: it
does not answer from a file that no longer describes the data, and it does not
repair the file behind the caller's back. `tests/test_the_verdict_travels_as_a_file.py`
holds both halves — that the committed bytes are what the command writes, and that
a moved digest really stops the answer — and the CI job `exported` runs the check
from a copy of this folder alone.

The price is stated where it is paid: any corpus or library push that moves one of
those inputs makes every skeleton stale until the command runs again, and the tool
refuses in the meantime.

## Roadmap

1. **Corpus walks** (done) — both Model editions and the MLI layer,
   byte-reproducible, anti-drift control in CI.
2. **Library walks** (done, still filling) — bilateral treaties enter one by
   one under the same fidelity contract; the first is in (`uk-us-2001`) as the
   proof, with fetch + rebuild + contract tests in CI.
3. **MCP walks** (now) — this server: as-modified verdicts, citations to units,
   and silence where the data is silent.
4. **The verdict as a committed artefact** (studied, not taken) — one file per
   treaty, regenerated and compared byte for byte, so the answer is readable by
   a reader who installs nothing. What it gains, what it costs in freshness and
   the control it would need are in
   [`docs/verdict-as-artefact.md`](docs/verdict-as-artefact.md).
5. **An always-on endpoint** (studied, not taken) — what a remote transport
   would take, in [`docs/remote-endpoint.md`](docs/remote-endpoint.md).
6. **OECD Model** (later) — a corpus extension once 1–3 walk; excluded today
   on scope grounds only.

## Rights

The terms are the corpus repository's own, and there is no second copy of them in
this folder: see [LICENSE](../LICENSE) and [TDM.md](../TDM.md). All rights
reserved; the repository is public and source-visible. Contact
avvohacker@gmail.com before any reuse beyond reading. Text-and-data mining and
AI/ML training rights, including generative training, are expressly reserved.
Third-party rights in the source documents remain with their holders and are not
affected by it.
