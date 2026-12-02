"""The atlas is a view of the corpus, and a view can be checked.

Four things are asserted here, and each one is a promise the site makes:

* every published position has a page, and the page count is the record count;
* the build is a function of its inputs, not of what an earlier build left in
  `site/` - two fresh builds are byte-identical, index included;
* every relative link the site writes points at a page that exists, and no page
  carries the absolute path of the machine that built it;
* the static search index covers every Article and position, resolves to the
  pages it cites, and answers a known query the way the browser does — the
  last of which is checked by running the real `site/assets/search.js` under
  Node over the generated index and comparing every answer with
  `build_site.search_documents`, so the two sides cannot drift apart while
  each one passes its own tests.

The builder reads only committed artefacts, so this file needs no source PDF
and no network. It runs the real command in a temporary directory, which is
also how the Pages workflow runs it, and imports the module only to exercise
the reference search that `site/assets/search.js` mirrors.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
BUILDER = ROOT / "tools" / "build_site.py"
sys.path.insert(0, str(ROOT / "tools"))
import build_site  # noqa: E402  (the reference search, not the build itself)


def build(where: Path) -> None:
    subprocess.run(
        [sys.executable, str(BUILDER), "--out", str(where)],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    # The design is tracked, not generated; a complete site carries it.
    shutil.copytree(ROOT / "site" / "assets", where / "assets", dirs_exist_ok=True)


@pytest.fixture(scope="module")
def atlas(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("atlas")
    build(out)
    return out


def pages(atlas: Path) -> dict[str, str]:
    return {
        path.relative_to(atlas).as_posix(): path.read_text(encoding="utf-8")
        for path in sorted(atlas.rglob("*.html"))
    }


def generated(atlas: Path) -> dict[Path, bytes]:
    """The pages and the search index; assets are tracked, not generated."""
    return {
        path.relative_to(atlas): path.read_bytes()
        for path in sorted(atlas.rglob("*"))
        if path.is_file()
        and (path.suffix == ".html" or path.name == "search-index.json")
    }


def test_every_published_position_has_a_page(atlas):
    positions = [
        path
        for path in (ROOT / "corpora" / "mli" / "positions").glob("*.json")
        if path.name != "batch-report.json"
    ]
    written = sorted(
        path.name for path in (atlas / "mli" / "positions").glob("*.html")
    )
    assert len(written) == len(positions) == 103
    assert written == sorted(path.stem + ".html" for path in positions)


def test_the_build_is_byte_identical_when_built_twice(atlas, tmp_path):
    again = tmp_path / "again"
    build(again)
    first = generated(atlas)
    second = generated(again)
    assert first.keys() == second.keys()
    moved = [name for name in first if first[name] != second[name]]
    assert not moved, f"a second build changed {moved[:5]}"


def test_every_relative_link_resolves(atlas):
    broken = []
    for name, text in pages(atlas).items():
        for href in re.findall(r'href="([^"]+)"', text):
            if href.startswith(("http://", "https://", "mailto:", "#")):
                continue
            target = (atlas / name).parent / href.split("#", 1)[0].split("?", 1)[0]
            if not target.exists():
                broken.append((name, href))
    assert not broken, f"the site links pages that were not written: {broken[:10]}"


def test_every_article_anchor_is_reachable(atlas):
    for edition in ("2017", "2021"):
        text = (atlas / "model" / f"{edition}.html").read_text(encoding="utf-8")
        anchors = set(re.findall(r'<article class="article" id="([^"]+)"', text))
        wanted = set(re.findall(r'href="#(art-[^"]+)"', text))
        assert wanted <= anchors, f"{edition}: unreachable anchors {wanted - anchors}"


def mapping_rows() -> list[dict]:
    return json.loads(
        (ROOT / "corpora" / "mli" / "mapping.json").read_text(encoding="utf-8")
    )["rows"]


def article_section(text: str, number: str) -> str:
    found = re.search(
        rf'<article class="article" id="art-{re.escape(number)}">(.*?)</article>',
        text,
        re.S,
    )
    assert found, f"the page prints no Article {number}"
    return found.group(1)


def test_every_mapping_target_links_to_the_article_it_changes(atlas):
    """The mapping is not a dead table: each target reaches the Article."""
    page = (atlas / "mli" / "index.html").read_text(encoding="utf-8")
    anchors_2017 = set(
        re.findall(
            r'<article class="article" id="art-([^"]+)"',
            (atlas / "model" / "2017.html").read_text(encoding="utf-8"),
        )
    )
    for row in mapping_rows():
        for group in row.get("targets", []):
            for number in group:
                assert f'../model/2021.html#art-{anchor_number(number)}' in page, (
                    row["article"],
                    number,
                )
                if number in anchors_2017:
                    assert f'../model/2017.html#art-{anchor_number(number)}' in page


def test_a_model_article_names_the_mli_articles_that_target_it(atlas):
    """The other direction: an Article says which MLI Articles change it."""
    targets: dict[str, set[str]] = {}
    for row in mapping_rows():
        for group in row.get("targets", []):
            for number in group:
                targets.setdefault(number, set()).add(row["article"])
    text = (atlas / "model" / "2021.html").read_text(encoding="utf-8")
    for number, articles in sorted(targets.items()):
        section = article_section(text, number)
        for article in sorted(articles):
            assert f'mli/index.html#mli-art-{article}"' in section, (number, article)


def test_a_model_article_no_mli_article_targets_says_so(atlas):
    """Silence would be indistinguishable from a mapping nobody checked."""
    targeted = {
        str(number)
        for row in mapping_rows()
        for group in row.get("targets", [])
        for number in group
    }
    text = (atlas / "model" / "2021.html").read_text(encoding="utf-8")
    untargeted = [
        number
        for number in re.findall(r'<article class="article" id="art-([^"]+)"', text)
        if number not in targeted
    ]
    assert untargeted, "every Article is targeted; the quiet branch is untested"
    for number in untargeted:
        assert (
            "No MLI Article targets this Article in the corpus mapping."
            in article_section(text, number)
        ), number


def anchor_number(number: str) -> str:
    """The part of the anchor `article_anchor` keeps: letters and digits only."""
    return "".join(character for character in number if character.isalnum())


def test_the_coverage_page_reconciles_the_table_and_the_positions(atlas):
    document = json.loads(
        (ROOT / "derived" / "mli" / "coverage.json").read_text(encoding="utf-8")
    )
    text = (atlas / "mli" / "coverage.html").read_text(encoding="utf-8")
    assert text.count('class="coverage-row"') == document["counts"]["rows"] == 107
    assert text.count('class="coverage-tag"') == document["counts"]["companions"]
    for row in document["rows"]:
        for item in row["documents"]:
            assert f'positions/{item["slug"]}.html' in text, item["slug"]
        for entry in row["unread"]:
            # The gap is checkable: the page carries the whole digest.
            assert entry["sha256"] in text, entry["file"]


def test_the_coverage_page_publishes_a_name_the_rule_cannot_decide():
    """The empty class is still rendered, and its content is the reason."""
    synthetic = {
        "format": "itl-mli-coverage-v1",
        "status_as_of": "1 January 2026",
        "counts": {
            "rows": 1,
            "documents": 1,
            "jurisdictions_with_a_position": 0,
            "companions": 0,
            "without_a_position": 1,
            "unread": 0,
            "unattached_unread": 0,
            "undecidable": 1,
        },
        "rows": [
            {
                "no": 1,
                "jurisdiction": "Freedonia",
                "status": "none",
                "documents": [],
                "unread": [],
            }
        ],
        "undecidable": [
            {
                "slug": "united",
                "country": "United",
                "verdict": "ambiguous",
                "method": "AMBIGUOUS: two rows share the leading words of 'United'",
            }
        ],
        "unattached_unread": [],
    }
    text = build_site.build_coverage(
        synthetic, {"rows": [{"no": 1, "jurisdiction": "Freedonia"}]}
    )
    assert "Names the rule could not decide" in text
    assert "ambiguous" in text and "United" in text
    assert "AMBIGUOUS: two rows share the leading words" in text


def test_the_map_draws_every_jurisdiction(atlas):
    text = (atlas / "mli" / "index.html").read_text(encoding="utf-8")
    assert "Every jurisdiction in the table is drawn." in text
    assert text.count('<path d="') >= 200
    rows = json.loads(
        (ROOT / "corpora" / "mli" / "signatories-and-parties.json").read_text(
            encoding="utf-8"
        )
    )["rows"]
    assert text.count('<tbody>') >= 3
    assert all(str(row["no"]) in text for row in rows)


def test_the_search_index_covers_every_article_and_position(atlas):
    index = json.loads((atlas / "search-index.json").read_text(encoding="utf-8"))
    assert index["format"] == "itl-search-v1"
    assert index["counts"] == {
        "documents": 209,
        "articles": 67,
        "mli_articles": 39,
        "positions": 103,
    }
    documents = index["documents"]
    assert len(documents) == 209
    assert len({document["id"] for document in documents}) == 209
    assert {document["type"] for document in documents} == {
        "article",
        "mli-article",
        "position",
    }
    for document in documents:
        assert document["title"].strip()
        assert document["text"].strip()
        page, _, anchor = document["url"].partition("#")
        target = atlas / page
        assert target.is_file(), document["url"]
        if anchor:
            assert f'id="{anchor}"' in target.read_text(encoding="utf-8")
    for token, postings in index["terms"].items():
        assert token == build_site.fold(token).strip()
        assert postings
        assert all(
            0 <= document_index < len(documents) and 0 < weight <= 60
            for document_index, weight in postings
        )


def test_the_search_finds_known_passages(atlas):
    index = json.loads((atlas / "search-index.json").read_text(encoding="utf-8"))
    top = build_site.search_documents(
        index, "permanent establishment", kind="article", limit=2
    )
    assert [document["id"] for document in top] == [
        "model-2017-art-5",
        "model-2021-art-5",
    ]
    assert build_site.search_documents(index, "12B", kind="article", limit=1)[0][
        "id"
    ] == "model-2021-art-12B"
    assert build_site.search_documents(
        index, "scope of the convention", kind="mli-article", limit=1
    )[0]["id"] == "mli-convention-art-1"
    assert build_site.search_documents(index, "Türkiye", kind="position", limit=1)[
        0
    ]["id"] == "mli-position-turkiye"
    assert build_site.search_documents(index, "Gabon", kind="position", limit=1)[0][
        "id"
    ] == "mli-position-gabon"
    assert build_site.search_documents(index, "zzzz-not-a-word") == []


NODE = shutil.which("node")

# Run by Node, not by the browser: the same file the page loads, over the index
# the build just wrote. It prints the fold of every sample, the query tokens of
# every query and, for each query, the ranked `[id, score]` pairs.
PARITY_HARNESS = """
const fs = require("fs");
const engine = require(process.argv[2]);
const index = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
const payload = JSON.parse(fs.readFileSync(process.argv[4], "utf8"));
process.stdout.write(
  JSON.stringify({
    fold: payload.fold.map(function (value) {
      return engine.fold(value);
    }),
    tokens: payload.queries.map(function (item) {
      return engine.queryTokens(item.query);
    }),
    results: payload.queries.map(function (item) {
      return engine
        .search(index, item.query, item.kind, item.limit)
        .map(function (result) {
          return [result.doc.id, result.score];
        });
    }),
  })
);
"""

# The fold is the key the index and the browser share: if these diverge, a
# query stops finding a document that is in the index, and no markup test sees
# it. Accents, ligatures, dotted capitals and punctuation carry the cases.
FOLD_SAMPLES = [
    "Türkiye",
    "Article 12B",
    "permanent-establishment",
    "  Double   Taxation  ",
    "société",
    "İstanbul",
    "Côte d'Ivoire",
    "naïve",
    "Ærøskøbing",
    "article 5 (permanent establishment)",
]


@pytest.mark.skipif(NODE is None, reason="node is needed to run site/assets/search.js")
def test_the_browser_search_answers_like_the_reference(atlas, tmp_path):
    index_path = atlas / "search-index.json"
    index = json.loads(index_path.read_text(encoding="utf-8"))
    queries = [
        {"query": "permanent establishment", "kind": "article", "limit": 200},
        {"query": "12B", "kind": "article", "limit": 50},
        {"query": "12b", "kind": "all", "limit": 50},
        {"query": "scope of the convention", "kind": "mli-article", "limit": 50},
        {"query": "Türkiye", "kind": "position", "limit": 50},
        {"query": "turkiye", "kind": None, "limit": 200},
        {"query": "reservation", "kind": "all", "limit": 200},
        {"query": "income", "kind": None, "limit": 200},
        {"query": "  Digital   Services  ", "kind": "article", "limit": 25},
        {"query": "covered agreements", "kind": "position", "limit": 200},
        {"query": "the of", "kind": None, "limit": 10},
        {"query": "", "kind": None, "limit": 10},
        {"query": "zzzz-not-a-word", "kind": None, "limit": 10},
    ]
    harness = tmp_path / "parity.js"
    harness.write_text(PARITY_HARNESS, encoding="utf-8")
    payload = tmp_path / "queries.json"
    payload.write_text(
        json.dumps({"fold": FOLD_SAMPLES, "queries": queries}), encoding="utf-8"
    )
    run = subprocess.run(
        [
            NODE,
            str(harness),
            str(ROOT / "site" / "assets" / "search.js"),
            str(index_path),
            str(payload),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert run.returncode == 0, f"node could not run the search engine: {run.stderr}"
    browser = json.loads(run.stdout)

    assert browser["fold"] == [build_site.fold(value) for value in FOLD_SAMPLES]
    assert browser["tokens"] == [
        list(dict.fromkeys(build_site.tokens(item["query"]))) for item in queries
    ], "the browser and the builder disagree on how a query is tokenised"

    for item, answered in zip(queries, browser["results"]):
        expected = [
            [document["id"], document["score"]]
            for document in build_site.search_documents(
                index, item["query"], kind=item["kind"], limit=item["limit"]
            )
        ]
        assert answered == expected, (
            f"search.js and search_documents disagree on {item['query']!r} "
            f"({item['kind']}): {len(answered)} answers against {len(expected)}"
        )


def test_the_search_page_carries_the_static_index(atlas):
    text = (atlas / "search.html").read_text(encoding="utf-8")
    assert 'id="search-form"' in text
    assert re.search(r'src="assets/search\.js(?:\?v=[0-9a-f]+)?"', text), (
        "the search page does not load assets/search.js"
    )
    assert 'href="search-index.json"' in text
    assert "209 documents" in text


def test_no_page_carries_the_path_of_the_machine_that_built_it(atlas):
    machine = str(ROOT)
    # Written as a join so that this test does not itself carry the trace it
    # forbids: F14 reads the source of this file as an artefact.
    home = "/" + "home/"
    for name, text in pages(atlas).items():
        assert machine not in text, f"{name} carries {machine}"
        assert home not in text, f"{name} carries a home path"
    index = (atlas / "search-index.json").read_text(encoding="utf-8")
    assert machine not in index, "the search index carries the build path"
    assert home not in index, "the search index carries a home path"
