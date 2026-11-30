# AGENTS.md — how to work in this repository

Repo-level instructions for any coding agent working here. They are the rules
that are easy to break by being helpful; the README says what the project is.

## What this is

A citable corpus of the UN Model Double Taxation Convention (2017 and 2021) and
the OECD material on the Multilateral Instrument, the static atlas generated
from it, and the server in `mcp/` that answers from it and from the bilateral
library. One active repository, one contract of fidelity: every unit carries the
page and hash it came from, and every gap is published with its reason.

## The two rules that decide almost everything

**A gap is an answer.** Where the data does not hold something — a list a
document announces but never prints, a page the reading could not read, a
jurisdiction absent from the signatories table — the answer *is* the gap, named,
with the reader's own reason. Do not fill it by analogy with a document that
does hold it, do not read a `null` as a "no", and do not report a table that
could not be read as a finding about the treaty. `null`, `undecidable`,
`NOT-EVALUATED` and `announces_a_list_not_captured` are outputs of this project,
not defects in it.

**No claim without the bytes.** Every answer that cites a provision must name
the artefact, the page and, where the project has one, the hash it was verified
against. A citation to a page that does not carry the fact is worse than no
citation: it is the failure mode this repository exists to make impossible.
Where the corpus and the library disagree, report both.

## One active repository, one pinned input

This is the only repository of the project that receives changes. It holds the
corpus, the atlas and the server. The bilateral library is an external input,
read at the commit `mcp/provenance/library.yaml` names, never at its default
branch: the server's answers are a claim about those bytes. Do not edit the
library from here, and do not present it as a sibling to keep in step. Move the
pin only when the server should answer from a treaty the library has just
gained, and move it in the same commit as the answers it re-earns.

## Ask the server, or read the file

Both are correct, for different questions:

* **Reading is right** for what the files say: what a treaty's text is, what a
  position document prints, what a rule in `rules/` declares, what a page
  contains. GitHub's own MCP server is a fine reader here — every committed file
  of `mcp/` is far below its 1 MB limit.
* **The server is right** where the answer needs a rule the files do not state:
  whether one treaty falls inside a reservation, which edition is silent on an
  Article, what the MLI does to a treaty and by which chain, whether a name in
  the table matches the one a document prints, and what any of it was verified
  against. Those are the six tools of `mcp/`, and `mcp/README.md` names the rule
  each one applies.

A refusal from the server is an answer: relay it with its reason rather than
answering around it.

## The atlas

`tools/build_site.py` writes `site/index.html`, the two Model pages, the edition
diff, the MLI atlas, the coverage page, one page per position, `site/search.html`
and `site/search-index.json`. It is a view, not a second corpus:

* it reads only committed artefacts and the vendored Natural Earth boundaries;
  no PDF, no network, no new dependency;
* it is deterministic. Two fresh builds are byte-identical; `--check` compares
  `site/` with a fresh build, and `tests/test_site.py` holds both promises;
* generated HTML and the search index are **not** tracked (`.gitignore`), and
  `site/assets/` **is**: the design is a source, the pages are output. Never
  hand-edit a generated page or index, and never commit one;
* the search fold and ranking live in `build_site.py` and are mirrored in
  `site/assets/search.js`; `tests/test_site.py` checks the index, its anchors
  and a set of known queries, and runs the browser engine itself under Node
  over the generated index to compare every answer with `search_documents`
  (that test skips only where Node is absent, and says so). Change both sides
  together;
* a count printed on a page must be counted from the files. A gap the artefacts
  declare belongs on the page with its reason, not smoothed over;
* the Pages workflow rebuilds the atlas before uploading it, so a push that
  changes an artefact cannot leave the published page behind.

## Generated files are not edited by hand

`docs/harness-status.md`, `derived/mli/coverage.json`, `mcp/docs/status.md`,
`mcp/fixtures/expected-answers.json` and `mcp/fixtures/verdicts/*.json` are
written by commands, and a test compares each with what its command writes:
`python -m harness --write` (corpus), `python -m harness coverage --write`,
`python -m itl_mcp.status --write`, `python -m itl_mcp.drift --write` and
`python -m itl_mcp.skeleton --write` (in `mcp/`, with the two roots exported).
Hand-editing one turns a check into a copy of itself.

A committed verdict is a claim with a date. `mcp/fixtures/verdicts/` holds the
citable half of each verdict, with the digest of every input it was computed
from. Edit the corpus or the library and the tool answers `stale` until
`python -m itl_mcp.skeleton --write` runs: do not silence it by editing the
file, and do not answer past it.

## Commands

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

.venv/bin/python -m pytest -q                    # invariants, probes, atlas
.venv/bin/python -m harness drift                # every artefact against its rebuild
.venv/bin/python -m harness drift --with-schema # the same rebuild, and the schema check
.venv/bin/python -m harness --write              # regenerate docs/harness-status.md
.venv/bin/python -m harness status               # one line: what the harness sees
.venv/bin/python tools/build_site.py             # write site/
.venv/bin/python tools/build_site.py --check     # compare site/ with a fresh build

.venv/bin/python scripts/vendor-discipline.py --check --into mcp
.venv/bin/python scripts/discipline-drift.py --corpus . --mcp mcp
```

The server, from this checkout:

```bash
pip install "git+https://github.com/avvohacker/international-tax-law-corpus.git@main#subdirectory=mcp"
export ITL_CORPUS_ROOT=/path/to/this/checkout
export ITL_LIBRARY_ROOT=/path/to/the/library/checkout
itl-mcp
```

In `mcp/`, with both roots exported, `python -m pytest -q` runs the server's
suite and `python -m itl_mcp.skeleton --check` asks whether a committed verdict
is stale.

## House rules

* **Vendored copies are never edited either.** `harness/discipline/` is the one
  implementation of what may not be committed about a machine, how a workflow is
  read, what a status board owes a reader, what a pin says about the copy it
  holds and where a document sends a reader who wants the server; it is copied
  into `mcp/vendor/discipline/` by `python scripts/vendor-discipline.py`, and
  each copy carries the pin that says which bytes travelled. Re-vendor, never
  patch a copy — `python scripts/vendor-discipline.py --into mcp`, then
  `--check`.
* **No machine traces.** No absolute path of the machine that built anything, no
  user name, no host name, in code, comments, documents, fixtures or commit
  messages (invariant F14). The rule is implemented once, in
  `harness/discipline/machine_traces.py`, and the tests run it under the CI
  account as well.
* **A commit message ends with what changed, not with the tool that changed it.**
  No footer naming a tool, an assistant or a persona: no `Generated with …`
  line, and no co-author trailer carrying a tool's name, a `noreply@` address,
  or one of the names this family's agents have worn — `freebuff`, `codebuff`,
  `zio paperone` included. A `Co-authored-by` trailer is not a signature: it
  declares a second author, so a tool that appends one by default has added a
  name nobody chose to the commit and to the repository's contributor list.
  This is a
  request to the agent, not a test, deliberately — the family rebuilt both of
  its histories once to take these out, and the cheapest place not to have one
  is the moment of writing. Strip it before the commit, and if one is already
  in the branch you are working on, amend or rebase it away and say what you
  did.
* **Prose here is dense on purpose.** It states what is known, by what check,
  and what is not: do not soften a limitation into a promise, and do not delete
  a stated defect. `SPEC.md` holds the invariants, one per section.

## Git and publication

* **Commit and push when a change is complete.** A request to edit this
  repository authorises both the commit and the push to `main` when the relevant
  checks pass; do not leave finished work only on a cloud branch. The atlas is
  published from `main` by the Pages workflow.
* The remote is
  `https://github.com/avvohacker/international-tax-law-corpus`.
* The sole author for every commit is `Avvohacker <avvohacker@gmail.com>`.
* Do not add tool, assistant or co-author attribution to commits, source,
  documentation, generated files or GitHub metadata. No agent, tool or persona
  as author or co-author — `freebuff`, `codebuff`, `zio paperone` included: the
  trailer adds a contributor, not a signature.
* Do not commit caches, virtual environments, secrets or files outside the
  repository. `sources/` is fetched, never committed.
* If a push is rejected, resolve the divergence without discarding user
  changes, then push. Do not force-push.

## Keep the work moving

These are the family's working conventions, kept here because this repository is
one of several an agent moves between; they are the rules
`international-ai-cybersecurity-law-corpus` and `requmexre` state in their own
`AGENTS.md`.

* **Batch independent work.** Every independent read, search, edit and command
  belongs in the same response. A round trip that waits on nothing decides
  nothing and costs the time it takes.
* **Do not idle on a long-running process.** A rebuild, a full suite, a deploy
  or a CI run reports later and has nothing to say now: start it (a persistent
  process in the background with its output in a log and its PID recorded, a CI
  run on the pushed commit), say plainly that the result is pending, and
  continue with the work that does not depend on it. Do not poll CI or a deploy
  unless the user asks for that result.
* **Delegate the wait.** If the next step genuinely needs the result - a check
  the user asked to see, a build whose output decides the next edit - hand the
  wait to a subagent and keep working on independent steps. Collect the result
  at the checkpoint before the step that needs it.
* **Never skip the check.** The rule is about idle round trips, not about
  coverage: a validator, a build or a test whose output decides the next edit
  still runs, and a slow one runs in a subagent rather than not at all.
* **Verify once, narrowly.** Run the smallest check that covers the change and
  rerun only what failed. Do not repeat a passing suite, or widen validation,
  without a concrete reason.

## Checking your work

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest -q
.venv/bin/python -m harness drift
.venv/bin/python tools/build_site.py --check
.venv/bin/python scripts/discipline-drift.py --corpus . --mcp mcp
```

A red check is a finding, not an obstacle: say which fact moved and why, or say
that the check could not run. Both are better than a green run that checked
nothing.
