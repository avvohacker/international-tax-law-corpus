"""The coverage claim: which signatories have a position, and which do not.

The MLI atlas holds a table of 107 jurisdictions and 103 published position
documents, and nothing joins them: a reader can see both and cannot say which
row has a document. This module writes that join once, as an artefact, so the
page that prints it is a view and the claim is checkable.

The join is made with the server's own rule, imported from ``mcp/`` rather
than copied here. That rule matches a name after stripping the footnote marker
and, failing an exact match, accepts a leading-words match only when it is
unique; several candidates and no candidate are different facts. It is applied
to the name the document PRINTS (``country``), not to its filename, because a
slug drops accents, apostrophes and parentheses: the corpus holds
``cote-d-ivoire.json`` for ``Côte d'Ivoire``, and matching on the slug reported
five jurisdictions as having no document while their documents sat beside it.

What the artefact carries, and why each part is there:

* one row per line of the table, in the table's order, with the documents that
  matched it (base first, companions after) or the reason no document does;
* the documents declared unread by the positions register, attached to their
  row when the file's name resolves to one and left unattached otherwise —
  never assigned by similarity;
* the documents whose printed name did not resolve to any row, named as
  undecidable with the rule's own reason, so a reader sees the class even when
  it is empty.

The artefact is generated, not written by hand: ``python -m harness coverage
--write`` writes it, ``python -m harness drift`` rebuilds it from the live
corpus and compares it, and ``tests/test_coverage.py`` compares the committed
file with what the command writes.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

FORMAT = "itl-mli-coverage-v1"
TABLE = Path("corpora") / "mli" / "signatories-and-parties.json"
POSITIONS = Path("corpora") / "mli" / "positions"
REPORT = Path("derived") / "mli" / "coverage.json"


def _find_party():
    """The server's own name rule, imported rather than reimplemented."""
    server = Path(__file__).resolve().parent.parent / "mcp"
    if str(server) not in sys.path:
        sys.path.insert(0, str(server))
    from itl_mcp.verdict import find_party

    return find_party


def _method(found) -> str:
    """The rule's own word for how a name was matched."""
    if found.row is not None:
        return "exact" if found.method.startswith("exact") else "leading"
    return "ambiguous" if found.ambiguous else "not found"


def _unread_stem(file: str) -> str:
    """``sources/mli-positions/mli-position-saudi-arabia.pdf`` -> its words."""
    name = Path(file).name
    for prefix in ("mli-position-",):
        if name.startswith(prefix):
            name = name[len(prefix):]
    if name.endswith(".pdf"):
        name = name[: -len(".pdf")]
    return name.replace("-", " ")


def _document(path: Path, table: dict, find_party) -> tuple[dict, object]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    found = find_party(table, str(payload.get("country") or ""))
    document = {
        "slug": payload.get("slug"),
        "country": payload.get("country"),
        "title": payload.get("title_read", ""),
        "n_covered": payload.get("n_covered", 0),
        "is_companion": bool(payload.get("is_companion")),
        "companion_suffix": payload.get("companion_suffix"),
        "base_slug": payload.get("base_slug"),
        "sha256": payload.get("sha256", ""),
        "match": _method(found),
    }
    return document, found


def build(root: Path) -> dict:
    """The coverage artefact, from the table, the positions and the register."""
    root = Path(root)
    table = json.loads((root / TABLE).read_text(encoding="utf-8"))
    directory = root / POSITIONS
    batch = json.loads(
        (directory / "batch-report.json").read_text(encoding="utf-8")
    )
    find_party = _find_party()

    documents: list[dict] = []
    by_row: dict[int, list[dict]] = {}
    undecidable: list[dict] = []
    for path in sorted(directory.glob("*.json")):
        if path.name == "batch-report.json":
            continue
        document, found = _document(path, table, find_party)
        documents.append(document)
        if found.row is None:
            undecidable.append(
                {
                    "slug": document["slug"],
                    "country": document["country"],
                    "verdict": "ambiguous" if found.ambiguous else "not found",
                    "method": found.method,
                }
            )
        else:
            by_row.setdefault(int(found.row["no"]), []).append(document)

    unread_by_row: dict[int, list[dict]] = {}
    unattached_unread: list[dict] = []
    for entry in batch.get("unread", []):
        unread = {
            "file": entry.get("file", ""),
            "sha256": entry.get("sha256", ""),
            "reason": entry.get("reason", ""),
        }
        found = find_party(table, _unread_stem(unread["file"]))
        if found.row is None:
            unattached_unread.append(unread)
        else:
            unread_by_row.setdefault(int(found.row["no"]), []).append(unread)

    rows = []
    for row in table["rows"]:
        number = int(row["no"])
        matched = sorted(
            by_row.get(number, []),
            key=lambda document: (document["is_companion"], document["slug"]),
        )
        unread = unread_by_row.get(number, [])
        rows.append(
            {
                "no": number,
                "jurisdiction": row["jurisdiction"],
                "status": (
                    "published"
                    if matched
                    else "unread"
                    if unread
                    else "none"
                ),
                "documents": matched,
                "unread": unread,
            }
        )

    return {
        "format": FORMAT,
        "status_as_of": table.get("status_as_of", {}).get("printed", ""),
        "source": {
            "table": TABLE.as_posix(),
            "table_sha256": table.get("sha256", ""),
            "positions": POSITIONS.as_posix() + "/",
        },
        "counts": {
            "rows": len(rows),
            "documents": len(documents),
            "jurisdictions_with_a_position": len(by_row),
            "companions": sum(1 for document in documents if document["is_companion"]),
            "without_a_position": sum(1 for row in rows if not row["documents"]),
            "unread": len(batch.get("unread", [])),
            "unattached_unread": len(unattached_unread),
            "undecidable": len(undecidable),
        },
        "rows": rows,
        "undecidable": undecidable,
        "unattached_unread": unattached_unread,
    }


def write(root: Path, destination: Path | None = None) -> list[Path]:
    """Write the artefact under ``destination`` (default: ``root``).

    Returns no path when the corpus this is pointed at does not hold the table
    and the register: a drift run over a checkout whose sources were not
    fetched must not report this file as republished when nothing was read.
    """
    root = Path(root)
    destination = Path(destination) if destination is not None else root
    if not (root / TABLE).is_file() or not (
        root / POSITIONS / "batch-report.json"
    ).is_file():
        return []
    target = destination / REPORT
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(build(root), indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return [target]
