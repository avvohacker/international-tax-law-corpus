"""The coverage artefact: the table and the positions, joined once.

The join is a claim about two committed records, so it is checked the way this
repository checks generated claims: the committed file must be what the command
writes, and the classes the page prints must exist in the writer even when the
current data leaves one of them empty. An undecidable name is the class that
matters most here — with today's data every document matches, and a branch that
never runs is indistinguishable from a branch that guesses.
"""
from __future__ import annotations

import json
from pathlib import Path

from harness import coverage

ROOT = Path(__file__).resolve().parent.parent


def make_corpus(root: Path, rows: list[dict], positions=(), unread=()) -> Path:
    """A corpus holding only what the join reads."""
    directory = root / "corpora" / "mli" / "positions"
    directory.mkdir(parents=True)
    (root / "corpora" / "mli" / "signatories-and-parties.json").write_text(
        json.dumps(
            {
                "status_as_of": {"printed": "1 January 2026"},
                "sha256": "0" * 64,
                "rows": rows,
            }
        ),
        encoding="utf-8",
    )
    for slug, payload in positions:
        (directory / f"{slug}.json").write_text(
            json.dumps({"slug": slug, **payload}), encoding="utf-8"
        )
    (directory / "batch-report.json").write_text(
        json.dumps({"unread": list(unread)}), encoding="utf-8"
    )
    return root


def test_the_committed_artefact_is_what_the_command_writes():
    committed = json.loads((ROOT / coverage.REPORT).read_text(encoding="utf-8"))
    assert committed == coverage.build(ROOT)


def test_the_join_reconciles_the_table_and_the_positions():
    document = coverage.build(ROOT)
    assert document["counts"] == {
        "rows": 107,
        "documents": 103,
        "jurisdictions_with_a_position": 100,
        "companions": 3,
        "without_a_position": 7,
        "unread": 7,
        "unattached_unread": 0,
        "undecidable": 0,
    }
    assert sum(1 for row in document["rows"] if row["status"] == "published") == 100
    assert all(
        row["unread"] for row in document["rows"] if row["status"] == "unread"
    )


def test_czechia_carries_both_documents_with_the_empty_companion_last():
    """The base is the position; the companion has no covered agreements."""
    document = coverage.build(ROOT)
    row = next(row for row in document["rows"] if row["jurisdiction"] == "Czechia")
    assert [item["slug"] for item in row["documents"]] == [
        "czechia",
        "czechia-additional-notifications",
    ]
    base, companion = row["documents"]
    assert base["is_companion"] is False and base["n_covered"] > 0
    assert companion["is_companion"] is True and companion["n_covered"] == 0


def test_a_name_that_matches_two_rows_is_published_as_undecidable(tmp_path):
    """Several candidates is a refusal, not a tie to break by similarity."""
    make_corpus(
        tmp_path,
        [
            {"no": 1, "jurisdiction": "United Kingdom"},
            {"no": 2, "jurisdiction": "United Arab Emirates"},
        ],
        positions=[
            (
                "united",
                {
                    "country": "United",
                    "title_read": "United",
                    "n_covered": 4,
                    "sha256": "a" * 64,
                },
            )
        ],
    )
    document = coverage.build(tmp_path)
    assert document["counts"]["undecidable"] == 1
    assert document["undecidable"][0]["verdict"] == "ambiguous"
    assert "AMBIGUOUS" in document["undecidable"][0]["method"]
    assert all(not row["documents"] for row in document["rows"])


def test_no_candidate_is_told_apart_from_several(tmp_path):
    make_corpus(
        tmp_path,
        [{"no": 1, "jurisdiction": "United Kingdom"}],
        positions=[
            (
                "atlantis",
                {
                    "country": "Atlantis",
                    "title_read": "Atlantis",
                    "n_covered": 0,
                    "sha256": "b" * 64,
                },
            )
        ],
    )
    document = coverage.build(tmp_path)
    assert document["undecidable"][0]["verdict"] == "not found"
    assert "not found" in document["undecidable"][0]["method"]


def test_an_unread_document_is_attached_only_when_its_name_reaches_a_row(tmp_path):
    make_corpus(
        tmp_path,
        [
            {"no": 1, "jurisdiction": "Saudi Arabia*"},
            {"no": 2, "jurisdiction": "Oman"},
        ],
        unread=[
            {
                "file": "sources/mli-positions/mli-position-saudi-arabia.pdf",
                "sha256": "c" * 64,
                "reason": "no text layer",
            },
            {
                "file": "sources/mli-positions/mli-position-atlantis.pdf",
                "sha256": "d" * 64,
                "reason": "no text layer",
            },
        ],
    )
    document = coverage.build(tmp_path)
    saudi = next(row for row in document["rows"] if row["no"] == 1)
    oman = next(row for row in document["rows"] if row["no"] == 2)
    assert saudi["status"] == "unread"
    assert saudi["unread"][0]["sha256"] == "c" * 64
    assert oman["status"] == "none"
    assert [item["sha256"] for item in document["unattached_unread"]] == ["d" * 64]
