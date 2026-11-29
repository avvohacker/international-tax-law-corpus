"""The atlas is a view of the corpus, and a view can be checked.

Four things are asserted here, and each one is a promise the site makes:

* every published position has a page, and the page count is the record count;
* the build is a function of its inputs, not of what an earlier build left in
  `site/` - two fresh builds are byte-identical, index included;
* every relative link the site writes points at a page that exists, and no page
  carries the absolute path of the machine that built it;
* the static search index covers every Article and position, resolves to the
  pages it cites, and answers a known query the way the browser does.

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


def test_the_search_page_carries_the_static_index(atlas):
    text = (atlas / "search.html").read_text(encoding="utf-8")
    assert 'id="search-form"' in text
    assert 'src="assets/search.js"' in text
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
