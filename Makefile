PY ?= python3

.PHONY: test drift status site check fetch

# The invariants and the probes. The source PDFs are fetched first when they
# are not already in `sources/`; the suite names what it cannot evaluate.
test:
	$(PY) -m pytest -q

# Rebuild every artefact with the corpus' own writers and compare it with what
# is committed. A difference names the row and the field that moved.
drift:
	$(PY) -m harness drift

# One line: is there a corpus, and what does the harness see.
status:
	$(PY) -m harness status

# Download and hash-verify the source PDFs. They are never committed.
fetch:
	$(PY) scripts/fetch-sources.py

# Regenerate the static atlas and its search index. The HTML and index are a
# view; `site/assets/` is tracked. `--check` compares a fresh build with `site/`.
site:
	$(PY) tools/build_site.py

# The whole check, in the order the repository documents it.
check: drift
	$(PY) -m pytest -q
	$(PY) tools/build_site.py --check
