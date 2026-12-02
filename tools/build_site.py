#!/usr/bin/env python3
"""Generate the static atlas of this corpus, from the artefacts it commits.

The site is a view, not a second corpus. It reads the manifests, the node
indexes, the markdown views, the MLI signatories table, the Convention mapping
and every published position, and writes HTML. It never reads a PDF, never
touches the network and never adds a fact: a count printed on a page is counted
from the files, and a gap the artefacts declare is printed as a gap.

Python standard library only. The map is drawn from the public-domain Natural
Earth 1:50m boundaries vendored under `data/natural-earth/`, so small States are
drawn rather than lost at world scale; the ones still too small are printed as
dots and named in the legend.

    python tools/build_site.py            # write site/
    python tools/build_site.py --check    # compare site/ with a fresh build

The generated HTML is not tracked: the Pages workflow rebuilds it. The assets
under `site/assets/` are tracked because they are the design, not a view.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
import tempfile
import unicodedata
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def asset_version(name: str) -> str:
    """The content hash of a tracked asset, so a changed file gets a new URL."""
    return hashlib.sha256((ROOT / "site" / "assets" / name).read_bytes()).hexdigest()[:12]


STYLE_V = asset_version("style.css")
CORPUS_V = asset_version("corpus.css")
APP_V = asset_version("app.js")
SEARCH_V = asset_version("search.js")
SITE = ROOT / "site"
GEO = ROOT / "data" / "natural-earth" / "ne_50m_admin_0_countries.geojson"
REPO = "https://github.com/avvohacker/international-tax-law-corpus"
PAGES = "https://avvohacker.github.io/international-tax-law-corpus"
BRANCH = "main"

# The map palette: one colour per standing, and a pale ground for everything
# outside the table. A status is a fact about the jurisdiction, never a guess
# about a missing one.
FILL = {
    "party": "#0e6b62",
    "signed": "#b5852a",
    "position": "#1e3a8a",
    "none": "#e3ddd0",
}
STATUS_LABEL = {
    "party": "party to the MLI",
    "signed": "signatory, no deposit",
    "position": "position published, no signatory row",
    "none": "no MLI record",
}

# Jurisdictions whose polygon is a pixel or two at world scale. They are drawn
# again as a dot so that the map can be read and clicked; the polygon stays.
MICRO = {
    "Andorra": (1.52, 42.51),
    "Antigua and Barbuda": (-61.80, 17.10),
    "Bahrain": (50.55, 26.07),
    "Barbados": (-59.55, 13.19),
    "Curaçao": (-68.93, 12.17),
    "Guernsey": (-2.59, 49.46),
    "Hong Kong S.A.R.": (114.17, 22.32),
    "Isle of Man": (-4.55, 54.24),
    "Jersey": (-2.13, 49.21),
    "Liechtenstein": (9.55, 47.15),
    "Malta": (14.37, 35.94),
    "Mauritius": (57.60, -20.30),
    "Monaco": (7.42, 43.74),
    "San Marino": (12.46, 43.94),
    "Seychelles": (55.50, -4.60),
    "Singapore": (103.82, 1.35),
}

# The signatories table prints three names the boundaries print differently.
NAME_ALIASES = {
    "korea": "south korea",
    "turkiye": "turkey",
    "viet nam": "vietnam",
}


# --------------------------------------------------------------------------
# Small helpers


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def read_json(path: Path) -> dict:
    return json.loads(read_text(path))


def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def github(path: Path) -> str:
    return f"{REPO}/blob/{BRANCH}/{rel(path)}"


def count(number: int) -> str:
    return f"{number:,}"


def norm_name(value: str) -> str:
    """Fold a printed name to a key both the table and the map can share."""
    value = unicodedata.normalize("NFKD", value)
    value = value.encode("ascii", "ignore").decode("ascii")
    value = re.sub(r"\(.*?\)", "", value)
    value = value.replace("&", " and ")
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def sort_article(number: str) -> tuple:
    """Article numbers sort as numbers, with 12A/12B beside 12."""
    match = re.match(r"(\d+)\s*([A-Za-z]*)", (number or "").strip())
    if not match:
        return (9999, number or "")
    return (int(match.group(1)), match.group(2).upper())


# The search index. A token is folded to ASCII lower-case; the same fold runs in
# the browser, so a query is answered by the same keys the index was built from.
STOPWORDS = frozenset(
    "a an and are as at be been but by can could did do does for from had has "
    "have he her his how i if in into is it its may might more most must no not "
    "of on or our shall should so than that the their them then there these they "
    "this those to was we were what when where which who will with would you your"
    .split()
)
TITLE_WEIGHT = 30
BODY_CAP = 12
PHRASE_BONUS = 30


def fold(value: str) -> str:
    """Fold a printed word to the key shared by the index and the browser."""
    value = unicodedata.normalize("NFKD", value)
    value = "".join(char for char in value if not unicodedata.combining(char))
    value = value.lower()
    return re.sub(r"[^a-z0-9]+", " ", value).strip()


def tokens(value: str) -> list[str]:
    """The indexable words of a text, in order, without the common ones."""
    return [word for word in fold(value).split() if word and word not in STOPWORDS]


def plain_text(markdown: str) -> str:
    """The searchable text of a generated markdown view, without its markings."""
    lines = []
    for line in markdown.splitlines():
        line = line.strip()
        if not line or line.startswith("# "):
            continue
        if line.startswith("*") and line.endswith("*") and "·" in line:
            continue
        line = re.sub(r"^##\s*", "", line)
        line = re.sub(r"^>\s*", "", line)
        line = re.sub(r"^-\s*", "", line)
        line = line.replace("**", "").replace("*", "")
        lines.append(line)
    return " ".join(lines)


def position_text(position: dict) -> str:
    """Everything a position prints that a reader may want to find again."""
    parts = [position.get("country", ""), position.get("title_read", "")]
    for article in sorted(position.get("article_sections", {}), key=sort_article):
        for item in position["article_sections"][article]:
            parts.extend(
                [
                    item.get("mli_article_title", ""),
                    item.get("option_title", ""),
                    item.get("kind", ""),
                    item.get("excerpt", ""),
                ]
            )
            for scope in item.get("scope_lists", []):
                if scope.get("read", False):
                    for row in scope.get("rows", []):
                        parts.extend(
                            [
                                str(row.get("other_jurisdiction", "")),
                                str(row.get("text", "")),
                            ]
                        )
                else:
                    parts.append(scope.get("reason", ""))
    for row in position.get("covered_agreements", []):
        parts.extend(
            [
                row.get("other_jurisdiction", ""),
                row.get("title", ""),
                row.get("instrument", ""),
            ]
        )
    return " ".join(part for part in parts if part)


def nav(root: str, active: str) -> str:
    items = [
        ("index.html", "Overview", "overview"),
        ("model/2017.html", "Model 2017", "2017"),
        ("model/2021.html", "Model 2021", "2021"),
        ("model/diff.html", "2017 → 2021", "diff"),
        ("mli/index.html", "MLI atlas", "mli"),
        ("search.html", "Search", "search"),
    ]
    parts = []
    for href, label, key in items:
        css = ' class="active"' if key == active else ""
        parts.append(f'<a{css} href="{root}{href}">{label}</a>')
    links = "".join(parts)
    return (
        f'<nav class="toc site-toc" aria-label="Site">'
        f'{links}<a href="{REPO}">GitHub</a></nav>'
    )


def page(
    *,
    title: str,
    description: str,
    root: str,
    body: str,
    active: str,
    inner: bool = True,
    kicker: str = "",
    standfirst: str = "",
    byline: str = "",
) -> str:
    """One page, with the masthead the site uses everywhere."""
    masthead = "masthead masthead-inner" if inner else "masthead"
    head = ""
    if kicker:
        head += f'<p class="kicker">{kicker}</p>'
    head += f"<h1>{title}</h1>"
    if standfirst:
        head += f'<p class="standfirst">{standfirst}</p>'
    if byline:
        head += f'<p class="byline">{byline}</p>'
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} — international-tax-law-corpus</title>
<meta name="description" content="{esc(description)}">
<link rel="stylesheet" href="{root}assets/style.css?v={STYLE_V}">
<link rel="stylesheet" href="{root}assets/corpus.css?v={CORPUS_V}">
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="{masthead}">
  <div class="wrap">
    {head}
    {nav(root, active)}
  </div>
</header>
<main id="main">
{body}
</main>
<footer class="footer">
  <div class="wrap footer-inner">
    <p class="footer-name"><strong>international-tax-law-corpus</strong></p>
    <p>UN Model 2017 and 2021 · OECD Multilateral Instrument · text and structure read from the sources, every article anchored to its page.</p>
    <p><a href="{REPO}">Repository</a> · <a href="{REPO}/blob/main/SPEC.md">Specification</a> · <a href="{REPO}/blob/main/LICENSE">Rights</a> · Not legal advice.</p>
    <p>Built from the committed artefacts by <code>tools/build_site.py</code>.</p>
  </div>
</footer>
<script src="{root}assets/app.js?v={APP_V}"></script>
</body>
</html>
"""


def stats(items: list[tuple[str, str, str]], extra: str = "") -> str:
    cells = "".join(
        f'<div class="stat"><p class="stat-number">{number}</p>'
        f'<p class="stat-label">{label}</p>'
        f'<p class="stat-note">{note}</p></div>'
        for number, label, note in items
    )
    return f'<div class="stats{extra}">{cells}</div>'


# --------------------------------------------------------------------------
# The markdown views


LIST_ITEM = re.compile(r"^(\s*)- \*\*(.+?)\*\*\s*(.*)$")


def inline(text: str) -> str:
    """The generated views use bold and italic only; keep it that way."""
    text = html.escape(text, quote=False)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"<em>\1</em>", text)
    return text


def starts_block(line: str) -> bool:
    return (
        line.startswith("# ")
        or line.startswith("## ")
        or line.startswith("> ")
        or bool(LIST_ITEM.match(line))
        or (line.startswith("*") and line.endswith("*") and "·" in line)
    )


def markdown_to_html(text: str, *, offset: int = 1) -> str:
    """Render the small markdown subset `harness/views.py` writes.

    The views are generated from the projection, so the subset is fixed: a
    title, optional section headings, paragraphs, indented points and a note.
    Rendering them here is a second reading of the same structure, not a new
    source of text.
    """
    lines = text.splitlines()
    out: list[str] = []
    stack: list[int] = []
    index = 0

    def close_lists() -> None:
        while stack:
            out.append("</li></ul>")
            stack.pop()

    while index < len(lines):
        line = lines[index].rstrip()
        if not line:
            close_lists()
            index += 1
            continue
        if line.startswith("# "):
            close_lists()
            level = 1 + offset
            out.append(f"<h{level}>{inline(line[2:])}</h{level}>")
            index += 1
            continue
        if line.startswith("## "):
            close_lists()
            level = 2 + offset
            out.append(f"<h{level}>{inline(line[3:])}</h{level}>")
            index += 1
            continue
        if line.startswith("> "):
            close_lists()
            quote: list[str] = []
            while index < len(lines) and lines[index].startswith("> "):
                quote.append(lines[index][2:].strip())
                index += 1
            out.append(f"<blockquote>{inline(' '.join(quote))}</blockquote>")
            continue
        match = LIST_ITEM.match(line)
        if match:
            indent, head, rest = match.groups()
            depth = len(indent.expandtabs(4)) // 2
            if not stack:
                out.append('<ul class="points">')
                stack.append(depth)
            elif depth > stack[-1]:
                out.append('<ul class="points">')
                stack.append(depth)
            elif depth == stack[-1]:
                out.append("</li>")
            else:
                while stack and depth < stack[-1]:
                    out.append("</li></ul>")
                    stack.pop()
                out.append("</li>")
            out.append(f"<li><strong>{inline(head)}</strong> {inline(rest)}")
            index += 1
            continue
        if line.startswith("*") and line.endswith("*") and "·" in line:
            close_lists()
            out.append(f'<p class="article-source">{inline(line.strip("*"))}</p>')
            index += 1
            continue
        close_lists()
        paragraph = [line.strip()]
        index += 1
        while (
            index < len(lines)
            and lines[index].strip()
            and not starts_block(lines[index].strip())
        ):
            paragraph.append(lines[index].strip())
            index += 1
        out.append(f"<p>{inline(' '.join(paragraph))}</p>")
    close_lists()
    return "\n".join(out)


# --------------------------------------------------------------------------
# The Model editions


class Edition:
    def __init__(self, edition: str) -> None:
        base = ROOT / "corpora" / "un-model" / edition
        self.edition = edition
        self.manifest = read_json(base / f"model-{edition}.manifest.json")
        self.nodes = [
            json.loads(line)
            for line in read_text(base / f"model-{edition}.nodes.jsonl").splitlines()
            if line.strip()
        ]
        self.articles = [node for node in self.nodes if node["tag"] == "article"]
        self.articles.sort(key=lambda node: sort_article(node["number"]))
        self.chapters = [node for node in self.nodes if node["tag"] == "chapter"]
        self.preamble = next(
            (node for node in self.nodes if node["tag"] == "preamble"), None
        )
        self.views: dict[str, str] = {}
        self.view_paths: dict[str, Path] = {}
        directory = ROOT / "derived" / "markdown" / "un-model" / edition
        for path in sorted(directory.glob("*.md")):
            key = re.sub(r"\s+", "", path.stem)
            self.views[key] = read_text(path)
            self.view_paths[key] = path
        self.groups = self._grouped()
        missing = [node["number"] for node in self.articles if not self._view(node)]
        if missing:
            raise SystemExit(
                f"un-model {edition}: no markdown view for {', '.join(missing)}"
            )

    def _view(self, node: dict) -> str:
        number = re.sub(r"^Article\s*", "", node["number"], flags=re.I)
        return self.views.get("article-" + re.sub(r"\s+", "", number), "")

    def _grouped(self) -> list[tuple[dict | None, list[dict]]]:
        groups: list[tuple[dict | None, list[dict]]] = []
        current: dict | None = None
        loose: list[dict] = []
        for node in self.nodes:
            if node["tag"] == "chapter":
                if loose:
                    groups.append((None, loose))
                    loose = []
                current = node
                groups.append((current, []))
            elif node["tag"] == "article":
                if current is None:
                    loose.append(node)
                else:
                    groups[-1][1].append(node)
        if loose:
            groups.insert(0, (None, loose))
        return groups

    def title(self) -> str:
        return f"UN Model Double Taxation Convention — {self.edition}"

    def totals(self) -> dict:
        units = self.manifest.get("units", {})
        return {
            "articles": len(self.articles),
            "pages": self.manifest.get("source_pages", 0),
            "notes": units.get("authorialNote", 0),
            "paragraphs": units.get("paragraph", 0),
            "points": units.get("point", 0),
        }


def article_anchor(node: dict) -> str:
    number = re.sub(r"^Article\s*", "", node["number"], flags=re.I)
    return "art-" + re.sub(r"[^A-Za-z0-9]", "", number)


def toc(edition: Edition) -> str:
    """The article index, grouped by the chapters the source prints."""
    rows = []
    if edition.preamble:
        rows.append(
            '<li><a href="#preamble"><span>Preamble</span>'
            '<em>page %s</em></a></li>' % edition.preamble.get("page", "")
        )
    for chapter, articles in edition.groups:
        if not articles:
            continue
        heading = ""
        if chapter:
            heading = (
                f'<p class="toc-chapter">{esc(chapter["number"])} · '
                f'{esc(chapter["title"])}</p>'
            )
        items = "".join(
            f'<li><a href="#{article_anchor(node)}">'
            f'<span>{esc(node["number"])}</span>{esc(node["title"])}'
            f'<em>page {esc(node.get("page", ""))}</em></a></li>'
            for node in articles
        )
        rows.append(f"{heading}<ul class=\"toc-list\">{items}</ul>")
    return '<nav class="article-toc" aria-label="Articles">' + "".join(rows) + "</nav>"


def article_html(
    edition: Edition, node: dict, mli_by_article: dict[str, list[dict]]
) -> str:
    body = markdown_to_html(edition._view(node))
    number = re.sub(r"\s+", "", re.sub(r"^Article\s*", "", node["number"], flags=re.I))
    md = edition.view_paths[f"article-{number}"]
    touched = mli_by_article.get(number, [])
    if touched:
        items = " · ".join(
            f'<a href="../mli/index.html#mli-art-{esc(row["article"])}">'
            f'Article {esc(row["article"])}</a> {esc(row["title"])} '
            f'<em>({esc(MLI_EFFECT.get(row["mode"], row["mode"]))})</em>'
            for row in touched
        )
        mli = f'<p class="article-mli"><span class="eyebrow">MLI</span> {items}</p>'
    else:
        mli = (
            '<p class="article-mli"><span class="eyebrow">MLI</span> '
            "No MLI Article targets this Article in the corpus mapping.</p>"
        )
    source = (
        f'<p class="article-tools">Source page {esc(node.get("page", ""))} · '
        f'<a href="{esc(github(md))}">Markdown view</a> · '
        f'<a href="#top">Back to top</a></p>'
    )
    return (
        f'<article class="article" id="{article_anchor(node)}">'
        f'<div class="article-body">{body}</div>{mli}{source}</article>'
    )


MLI_MODE_LABELS = {
    "none": "No provision replaced",
    "overlay": "Overlay",
    "replace": "Replace",
    "preamble": "Preamble",
    "admin": "Administrative",
    "arbitration_part_vi": "Arbitration (Part VI)",
    "support": "Supporting provision",
}

# What a mapping row does, as a word that reads inside the sentence an Article
# page prints. Kept beside the table's labels so the two surfaces cannot
# describe the same row with different words.
MLI_EFFECT = {
    "none": "no provision replaced",
    "overlay": "overlay",
    "replace": "replace",
    "preamble": "preamble",
    "admin": "administrative",
    "arbitration_part_vi": "arbitration, Part VI",
    "support": "supporting provision",
}


def mli_index(mapping: dict) -> dict[str, list[dict]]:
    """The MLI Articles that target each base-text Article, by its number.

    A mapping row's `targets` is a list of groups ("Article 1 and 4" is one
    group of two), so a target Article is reached from every group that names
    it. This is the inverse of `mapping_table`, kept as one function so the two
    directions cannot disagree about what a row targets.
    """
    index: dict[str, list[dict]] = {}
    for row in mapping["rows"]:
        for group in row.get("targets", []):
            for number in group:
                index.setdefault(str(number), []).append(row)
    return index


def build_edition(edition: Edition, mli_by_article: dict[str, list[dict]]) -> str:
    totals = edition.totals()
    other = "2021" if edition.edition == "2017" else "2017"
    body = [
        '<section class="section" id="top">',
        '<div class="wrap">',
        stats(
            [
                (str(totals["articles"]), "articles", "read as nodes, not as text"),
                (count(totals["pages"]), "source pages", "the whole PDF, not a sample"),
                (str(totals["notes"]), "authorial notes", "anchored where the source prints them"),
                (str(totals["paragraphs"] + totals["points"]), "paragraphs and points", "each one a unit"),
            ]
        ),
        '<div class="intro-grid">',
        '<div>',
        '<p class="eyebrow">The edition</p>',
        f'<h2>{edition.edition} in full</h2>',
        '<p class="lede">Every Article the edition prints, in the order it prints them, '
        'with the alternatives kept as branches and the notes kept beside the paragraph '
        'they belong to. Each Article names the page it starts on; the structure comes '
        'from the source, not from a reading of the layout afterwards.</p>',
        f'<p class="note">SHA-256 of the source PDF: <code class="hash">'
        f'{esc(edition.manifest.get("source_sha256", ""))}</code></p>',
        '</div>',
        '<aside class="callout">',
        '<p class="eyebrow">How to cite</p>',
        f'<p>Cite the Article, then this edition and page. The site anchor is stable: '
        f'<code>{PAGES}/model/{edition.edition}.html#art-1</code>.</p>',
        f'<p><a href="{root_prefix(edition)}model/{other}.html">Read the {other} edition →</a></p>',
        '</aside>',
        '</div>',
        "</div></section>",
        '<section class="section" id="articles">',
        '<div class="wrap article-layout">',
        toc(edition),
        '<div class="article-stack">',
    ]
    if edition.preamble:
        body.append(
            f'<article class="article" id="preamble">'
            f'<div class="article-body">'
            f'{markdown_to_html(edition.views.get("preamble", ""))}'
            f'</div></article>'
        )
    body.extend(
        article_html(edition, node, mli_by_article) for node in edition.articles
    )
    body.extend(["</div>", "</div>", "</section>"])
    return page(
        title=f"UN Model — {edition.edition}",
        description=(
            f"The {edition.edition} UN Model Double Taxation Convention, article by "
            f"article, with every unit anchored to its source page."
        ),
        root="../",
        body="\n".join(body),
        active=edition.edition,
        kicker="UN Model Double Taxation Convention",
        standfirst=(
            f"The {edition.edition} edition, {totals['articles']} articles, read from "
            f"the {count(totals['pages'])}-page source and published with its page."
        ),
        byline=f"{totals['articles']} articles · {count(totals['pages'])} source pages · {totals['notes']} notes",
    )


def root_prefix(edition: Edition) -> str:
    return "../"


def build_diff(editions: dict[str, Edition]) -> str:
    diff = read_json(ROOT / "derived" / "reports" / "diff-un-model-2017-2021.json")
    counts = diff["counts"]
    units = diff["units"]

    def article_row(entry: dict, changed: str) -> str:
        number = re.sub(r"^art_", "", entry["eId"])
        heading = entry.get("heading", "")
        link = f'<a href="2021.html#art-{esc(number)}">{esc(number)}</a>'
        back = (
            f'<a href="2017.html#art-{esc(number)}">{esc(number)}</a>'
            if changed != "added"
            else "—"
        )
        return (
            f"<tr><td>{link}</td><td>{back}</td><td>{esc(heading)}</td>"
            f'<td><span class="badge badge-{esc(changed)}">{esc(changed)}</span></td></tr>'
        )

    rows = []
    for entry in sorted(diff["added"], key=lambda item: sort_article(item["eId"])):
        rows.append(article_row(entry, "added"))
    for entry in sorted(diff["modified"], key=lambda item: sort_article(item["eId"])):
        rows.append(article_row(entry, "modified"))
    unchanged = ", ".join(diff["unchanged"]["articles"])
    body = f"""
<section class="section">
  <div class="wrap">
    {stats([
        (str(counts["articles"]), "articles in 2021", "the 2017 edition prints 33"),
        (str(counts["added"]), "added", "Article 12B, automated digital services"),
        (str(counts["modified"]), "modified", "a unit, note, alternative or heading differs"),
        (str(counts["unchanged"]), "unchanged", esc(unchanged)),
    ])}
    <div class="intro-grid">
      <div>
        <p class="eyebrow">Edition comparison</p>
        <h2>What changed between 2017 and 2021</h2>
        <p class="lede">The comparison is computed from the two AKN documents this
        corpus holds, not by re-reading the PDFs and not from a list typed by hand.
        A change in this page is therefore a change in the Convention, not a change
        in the reading.</p>
        <p class="note">“Modified” means a unit, a note, an alternative branch or a
        heading differs between the two editions. Notes are compared apart from the
        paragraph that carries them.</p>
      </div>
      <aside class="callout">
        <p class="eyebrow">In the units</p>
        <p>{units['added']} added, {units['removed']} removed, {units['changed']} changed,
        {units['retitled']} retitled; {units['notes_added']} notes added,
        {units['notes_removed']} removed, {units['notes_renumbered']} renumbered.</p>
        <p><a href="{github(ROOT / 'derived/reports/diff-un-model-2017-2021.md')}">Read the full diff</a></p>
      </aside>
    </div>
    <div class="table-wrap">
      <table class="catalogue diff-table">
        <caption>Articles, by what the 2021 edition does to them</caption>
        <thead><tr><th>2021</th><th>2017</th><th>Heading</th><th>Change</th></tr></thead>
        <tbody>{''.join(rows)}</tbody>
      </table>
    </div>
  </div>
</section>
"""
    return page(
        title="2017 → 2021",
        description="What the 2021 UN Model changed against 2017, computed from the two AKN documents.",
        root="../",
        body=body,
        active="diff",
        kicker="UN Model · edition diff",
        standfirst="One Article added, 27 modified, six unchanged — read from the corpus, not from the PDFs again.",
        byline=f"{counts['articles']} articles · {units['changed']} units changed · {units['added']} units added",
    )


# --------------------------------------------------------------------------
# The static full-text index


def build_search_index(
    editions: dict[str, Edition], positions: dict[str, dict], mapping: dict
) -> dict:
    """One inverted index over every Article and every published position.

    The document table carries the text a result quotes; the term table carries
    the documents that hold each folded token, with a small weight so that a
    word in a title outranks the same word in a long table. Nothing here is
    computed at query time except the query itself.
    """
    documents: list[dict] = []
    for edition in editions.values():
        for node in edition.articles:
            number = re.sub(
                r"^Article\s*", "", node["number"], flags=re.I
            )
            number = re.sub(r"[^A-Za-z0-9]", "", number)
            documents.append(
                {
                    "id": f"model-{edition.edition}-art-{number}",
                    "type": "article",
                    "title": f"{node['number']} — {node['title']}",
                    "subtitle": (
                        f"Model article · UN Model {edition.edition} · "
                        f"page {node.get('page', '')}"
                    ),
                    "url": (
                        f"model/{edition.edition}.html#{article_anchor(node)}"
                    ),
                    "text": plain_text(edition._view(node)),
                }
            )
    mode_labels = {
        "none": "No provision replaced",
        "overlay": "Overlay",
        "replace": "Replace",
    }
    for row in sorted(mapping["rows"], key=lambda item: sort_article(item["article"])):
        targets = [
            "Article " + " and ".join(target)
            for target in row.get("targets", [])
        ]
        article = str(row["article"])
        documents.append(
            {
                "id": f"mli-convention-art-{article}",
                "type": "mli-article",
                "title": f"MLI Article {article} — {row['title']}",
                "subtitle": (
                    f"MLI Convention article · page {row.get('page', '')}"
                ),
                "url": f"mli/index.html#mli-art-{article}",
                "text": " ".join(
                    [
                        row.get("title", ""),
                        row.get("note", ""),
                        mode_labels.get(row.get("mode", ""), row.get("mode", "")),
                        *targets,
                    ]
                ),
            }
        )
    for slug in sorted(positions):
        position = positions[slug]
        documents.append(
            {
                "id": f"mli-position-{slug}",
                "type": "position",
                "title": position["country"],
                "subtitle": (
                    f"MLI position · {position['n_covered']} covered agreements"
                ),
                "url": f"mli/positions/{slug}.html",
                "text": position_text(position),
            }
        )

    postings: dict[str, dict[int, int]] = {}

    def add(token: str, document: int, weight: int) -> None:
        weights = postings.setdefault(token, {})
        weights[document] = min(60, weights.get(document, 0) + weight)

    for document_index, document in enumerate(documents):
        for token in set(tokens(document["title"])):
            add(token, document_index, TITLE_WEIGHT)
        counts = Counter(tokens(document["text"]))
        for token, occurrences in counts.items():
            add(token, document_index, min(occurrences, BODY_CAP))

    terms = {
        token: [[index, weight] for index, weight in sorted(postings[token].items())]
        for token in sorted(postings)
    }
    return {
        "format": "itl-search-v1",
        "counts": {
            "documents": len(documents),
            "articles": sum(len(edition.articles) for edition in editions.values()),
            "mli_articles": len(mapping["rows"]),
            "positions": len(positions),
        },
        "documents": documents,
        "terms": terms,
    }


def search_documents(
    index: dict, query: str, kind: str | None = None, limit: int = 50
) -> list[dict]:
    """The reference search the browser mirrors.

    Every folded query token must occur in a document (the intersection), the
    weights are summed, and a document that carries the whole phrase without an
    intervening token earns a bonus. The result is deterministic: score, then
    title, then id.
    """
    wanted = list(dict.fromkeys(tokens(query)))
    if not wanted:
        return []
    postings = index["terms"]
    scores: dict[int, int] = {}
    for token in wanted:
        entries = postings.get(token)
        if not entries:
            return []
        for document_index, weight in entries:
            scores[document_index] = scores.get(document_index, 0) + weight
    phrase = " ".join(wanted)
    results = []
    for document_index, score in scores.items():
        document = index["documents"][document_index]
        if kind and kind != "all" and document["type"] != kind:
            continue
        if len(wanted) > 1 and phrase in fold(document["text"]):
            score += PHRASE_BONUS
        results.append((score, document))
    results.sort(key=lambda item: (-item[0], item[1]["title"], item[1]["id"]))
    return [dict(document, score=score) for score, document in results[:limit]]


def build_search_page(index: dict) -> str:
    counts = index["counts"]
    body = f"""
<section class="section" id="top">
  <div class="wrap">
    <form class="search-form" id="search-form" role="search" action="search.html" method="get">
      <label class="sr-only" for="search-q">Search articles and positions</label>
      <input id="search-q" name="q" type="search" autocomplete="off" autofocus
             placeholder="permanent establishment, 12B, Türkiye…">
      <label class="sr-only" for="search-type">Document type</label>
      <select id="search-type" name="type">
        <option value="all">All documents</option>
        <option value="article">Model articles</option>
        <option value="mli-article">MLI Articles</option>
        <option value="position">MLI positions</option>
      </select>
      <button type="submit">Search</button>
    </form>
    <p class="search-hint">{counts['documents']} documents — {counts['articles']} Model
    articles, {counts['mli_articles']} MLI Articles and {counts['positions']} MLI
    positions. The index is built from the committed artefacts and runs in your
    browser; no query is sent anywhere.
    <a href="search-index.json">Download the index</a>.</p>
    <p class="note" id="search-status" role="status">Loading the index…</p>
    <ol class="search-results" id="search-results"></ol>
    <noscript><p class="note">The search runs in this browser and needs
    JavaScript. The full index is <a href="search-index.json">search-index.json</a>.</p></noscript>
    <div class="search-suggestions">
      <p class="eyebrow">Try</p>
      <a href="search.html?q=permanent+establishment&amp;type=article">permanent establishment</a>
      <a href="search.html?q=12B&amp;type=article">12B</a>
      <a href="search.html?q=Türkiye&amp;type=position">Türkiye</a>
      <a href="search.html?q=reservation">reservation</a>
      <a href="search.html?q=digital+services&amp;type=article">digital services</a>
      <a href="search.html?q=Gabon&amp;type=position">Gabon</a>
    </div>
  </div>
</section>
<script src="assets/search.js?v={SEARCH_V}"></script>
"""
    return page(
        title="Search the corpus",
        description=(
            "Full-text search over every UN Model Article, every MLI Convention "
            "Article and every published MLI position, answered in the browser "
            "from a static index."
        ),
        root="",
        body=body,
        active="search",
        kicker="Static full-text index",
        standfirst=(
            "Every Article of the 2017 and 2021 Models, every Article of the MLI "
            "Convention and every published MLI position, searchable without a "
            "server: the index is generated with the atlas and the query never "
            "leaves this page."
        ),
        byline=(
            f"{counts['documents']} documents · {counts['articles']} Model articles · "
            f"{counts['mli_articles']} MLI Articles · {counts['positions']} positions"
        ),
    )


# --------------------------------------------------------------------------
# The MLI


def load_positions() -> dict[str, dict]:
    positions: dict[str, dict] = {}
    for path in sorted((ROOT / "corpora" / "mli" / "positions").glob("*.json")):
        if path.name == "batch-report.json":
            continue
        data = read_json(path)
        positions[data["slug"]] = data
    return positions


def position_stats(position: dict) -> dict:
    sections = sum(len(items) for items in position["article_sections"].values())
    lists = sum(
        1
        for items in position["article_sections"].values()
        for item in items
        if item.get("scope_lists")
    )
    rows = sum(
        len(scope.get("rows", []))
        for items in position["article_sections"].values()
        for item in items
        for scope in item.get("scope_lists", [])
    )
    return {
        "sections": sections,
        "articles": len(position["article_sections"]),
        "lists": lists,
        "rows": rows,
    }


def status_of(row: dict) -> str:
    if row.get("deposit"):
        return "party"
    if row.get("signature"):
        return "signed"
    return "position"


def status_badge(status: str) -> str:
    label = {"party": "Party", "signed": "Signatory", "position": "Position"}[status]
    return f'<span class="badge status-{status}">{label}</span>'


# --------------------------------------------------------------------------
# The map


def project(lon: float, lat: float) -> tuple[float, float]:
    return ((lon + 180.0) / 360.0 * 1000.0, (84.0 - lat) / 140.0 * 420.0)


def ring_path(ring: list[list[float]]) -> str:
    chunks: list[list[tuple[float, float]]] = []
    current: list[tuple[float, float]] = []
    previous: float | None = None
    for point in ring:
        lon, lat = point[0], point[1]
        if previous is not None and abs(lon - previous) > 180:
            if len(current) >= 3:
                chunks.append(current)
            current = []
        current.append(project(lon, lat))
        previous = lon
    if len(current) >= 3:
        chunks.append(current)
    return " ".join(
        "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in chunk) + " Z"
        for chunk in chunks
    )


def feature_path(feature: dict) -> str:
    geometry = feature.get("geometry") or {}
    kind = geometry.get("type")
    coordinates = geometry.get("coordinates") or []
    rings = []
    if kind == "Polygon":
        rings = coordinates
    elif kind == "MultiPolygon":
        rings = [ring for polygon in coordinates for ring in polygon]
    return " ".join(filter(None, (ring_path(ring) for ring in rings)))


def geo_index() -> tuple[list[dict], dict[str, dict]]:
    if not GEO.is_file():
        raise SystemExit(f"missing map data: {rel(GEO)}")
    data = read_json(GEO)
    features = [
        feature
        for feature in data["features"]
        if feature["properties"].get("ADMIN") != "Antarctica"
    ]
    by_name: dict[str, dict] = {}
    for feature in features:
        properties = feature["properties"]
        for key in ("ADMIN", "NAME", "NAME_LONG", "FORMAL_EN"):
            value = properties.get(key)
            if value:
                by_name.setdefault(norm_name(value), feature)
    return features, by_name


def feature_for(name: str, by_name: dict[str, dict]) -> dict | None:
    key = norm_name(name)
    return by_name.get(key) or by_name.get(NAME_ALIASES.get(key, ""))


def map_status(
    rows: list[dict], positions: dict[str, dict], by_name: dict[str, dict]
) -> tuple[dict[str, dict], list[str]]:
    status: dict[str, dict] = {}
    unmatched: list[str] = []
    positions_by_country = {
        norm_name(position["country"]): position for position in positions.values()
    }
    for row in rows:
        feature = feature_for(row["jurisdiction"], by_name)
        if feature is None:
            unmatched.append(row["jurisdiction"])
            continue
        position = positions_by_country.get(norm_name(row["jurisdiction"]))
        status[feature["properties"]["ADMIN"]] = {
            "row": row,
            "status": status_of(row),
            "slug": position["slug"] if position else "",
        }
    for position in positions.values():
        feature = feature_for(position["country"], by_name)
        if feature is None:
            if position["country"] not in unmatched:
                unmatched.append(position["country"])
            continue
        status.setdefault(
            feature["properties"]["ADMIN"],
            {"row": None, "status": "position", "slug": position["slug"]},
        )
    return status, unmatched


def map_title(entry: dict) -> str:
    row = entry.get("row") or {}
    name = row.get("jurisdiction") or ""
    status = entry["status"]
    if status == "party":
        if row.get("entry_into_force"):
            return f"{name} — party; entry into force {row['entry_into_force']}"
        return f"{name} — party; deposit {row.get('deposit', '')}"
    if status == "signed":
        return f"{name} — signatory since {row.get('signature', '')}; no deposit"
    return f"{name} — position published; no signatory row"


def render_map(status: dict[str, dict], unmatched: list[str], root: str) -> str:
    features, _ = geo_index()
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 420" '
        'class="map-svg" role="img" aria-labelledby="map-title map-desc">',
        '<title id="map-title">The Multilateral Instrument, jurisdiction by jurisdiction</title>',
        '<desc id="map-desc">A world map coloured by each jurisdiction’s standing '
        'in the OECD signatories and parties table: party, signatory, or no record.</desc>',
        '<rect width="1000" height="420" fill="#eaf0ef"/>',
    ]
    for lat in (60, 30, 0, -30):
        _, y = project(0, lat)
        parts.append(
            f'<line x1="0" y1="{y:.1f}" x2="1000" y2="{y:.1f}" '
            f'stroke="#dbe4e1" stroke-width="1"/>'
        )
    for feature in sorted(features, key=lambda item: item["properties"]["ADMIN"]):
        properties = feature["properties"]
        name = properties["ADMIN"]
        entry = status.get(name)
        fill = FILL[entry["status"]] if entry else FILL["none"]
        path = feature_path(feature)
        if not path:
            continue
        title = map_title(entry) if entry else f"{name} — no MLI record"
        shape = (
            f'<path d="{path}" fill="{fill}" stroke="#f7f2e7" stroke-width="0.6" '
            f'class="map-country"><title>{esc(title)}</title></path>'
        )
        if entry and entry.get("slug"):
            shape = (
                f'<a href="{root}mli/positions/{esc(entry["slug"])}.html" '
                f'class="map-link">{shape}</a>'
            )
        parts.append(shape)
    for name, (lon, lat) in sorted(MICRO.items()):
        entry = status.get(name)
        if not entry:
            continue
        x, y = project(lon, lat)
        circle = (
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.6" fill="{FILL[entry["status"]]}" '
            f'stroke="#f7f2e7" stroke-width="1" class="map-dot">'
            f'<title>{esc(map_title(entry))}</title></circle>'
        )
        if entry.get("slug"):
            circle = (
                f'<a href="{root}mli/positions/{esc(entry["slug"])}.html" '
                f'class="map-link">{circle}</a>'
            )
        parts.append(circle)
    parts.append("</svg>")
    totals = Counter(entry["status"] for entry in status.values())
    legend = "".join(
        f'<span class="key-row"><i class="swatch" style="background:{FILL[key]}"></i>'
        f'{STATUS_LABEL[key]} — {totals.get(key, 0)}</span>'
        for key in ("party", "signed", "position", "none")
    )
    missing = (
        " Every jurisdiction in the table is drawn."
        if not unmatched
        else " Not drawn: " + ", ".join(unmatched) + "."
    )
    return f"""<figure class="map-figure">
  <div class="map-frame">{''.join(parts)}</div>
  <figcaption>
    <div class="map-key" aria-label="Map legend">{legend}</div>
    <p class="map-caption">Standing as printed in the OECD table of signatories and
    parties. Small jurisdictions are drawn again as dots. Hover a country for its
    dates; click a shaded one for its positions.{esc(missing)}</p>
    <p class="map-caption">Boundaries: Natural Earth 1:50m Admin 0 Countries, public
    domain. No state name is drawn inside the map.</p>
  </figcaption>
</figure>"""


# --------------------------------------------------------------------------
# MLI pages


def position_table(positions: dict[str, dict], signatories: dict[str, dict]) -> str:
    rows = []
    for slug in sorted(positions):
        position = positions[slug]
        stats = position_stats(position)
        row = signatories.get(norm_name(position["country"]))
        status = status_of(row) if row else "position"
        rows.append(
            f'<tr data-search="{esc(position["country"])} {esc(slug)}">'
            f'<td class="title-cell"><a href="positions/{esc(slug)}.html">'
            f'{esc(position["country"])}</a>'
            f'<span class="record-id">{esc(slug)}</span></td>'
            f"<td>{status_badge(status)}</td>"
            f'<td class="num">{count(position["n_covered"])}</td>'
            f'<td class="num">{count(stats["sections"])}</td>'
            f'<td class="num">{count(stats["articles"])}</td>'
            f'<td class="num">{count(position["pages"])}</td></tr>'
        )
    return (
        '<div class="search-row"><label for="positions-filter">Filter positions</label>'
        '<input id="positions-filter" data-filter="positions" data-count="positions-shown" '
        'type="search" placeholder="Jurisdiction or slug" autocomplete="off">'
        '<span class="shown"><strong id="positions-shown">'
        f"{len(positions)}</strong> shown</span></div>"
        '<div class="table-wrap"><table class="catalogue" id="positions">'
        "<caption>One page per published position, with its options, its covered "
        "agreements and the lists its reservations announce.</caption>"
        "<thead><tr><th>Jurisdiction</th><th>Standing</th>"
        "<th>Covered agreements</th><th>Options</th><th>Articles</th><th>Pages</th>"
        "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>"
    )


def signatories_table(rows: list[dict], positions: dict[str, dict]) -> str:
    positions_by_country = {
        norm_name(position["country"]): position for position in positions.values()
    }
    out = []
    for row in rows:
        status = status_of(row)
        position = positions_by_country.get(norm_name(row["jurisdiction"]))
        link = (
            f'<a href="positions/{esc(position["slug"])}.html">Position</a>'
            if position
            else '<span class="muted">—</span>'
        )
        out.append(
            f'<tr data-search="{esc(row["jurisdiction"])} {esc(status)}">'
            f'<td class="num">{esc(row["no"])}</td>'
            f'<td>{esc(row["jurisdiction"])}</td>'
            f"<td>{status_badge(status)}</td>"
            f'<td class="date">{esc(row.get("signature", ""))}</td>'
            f'<td class="date">{esc(row.get("deposit", ""))}</td>'
            f'<td class="date">{esc(row.get("entry_into_force", ""))}</td>'
            f"<td>{link}</td></tr>"
        )
    return (
        '<div class="search-row"><label for="signatories-filter">Filter jurisdictions</label>'
        '<input id="signatories-filter" data-filter="signatories" '
        'data-count="signatories-shown" type="search" placeholder="Jurisdiction" '
        'autocomplete="off"><span class="shown"><strong id="signatories-shown">'
        f"{len(rows)}</strong> shown</span></div>"
        '<div class="table-wrap"><table class="catalogue" id="signatories">'
        "<caption>As printed in the OECD table; a missing date is printed empty, "
        "never inferred.</caption>"
        "<thead><tr><th>#</th><th>Jurisdiction</th><th>Standing</th>"
        "<th>Signature</th><th>Deposit</th><th>Entry into force</th><th></th>"
        "</tr></thead><tbody>" + "".join(out) + "</tbody></table></div>"
    )


def target_links(group: list[str], editions: dict[str, Edition]) -> str:
    """The Articles a mapping row targets, each linked where it is printed."""
    printed = {
        edition: {
            re.sub(r"\s+", "", re.sub(r"^Article\s*", "", node["number"], flags=re.I))
            for node in editions[edition].articles
        }
        for edition in editions
    }
    parts = []
    for number in group:
        anchors = "".join(
            f' · <a href="../model/{edition}.html#art-{esc(number)}">{edition}</a>'
            for edition in ("2021", "2017")
            if number in printed[edition]
        )
        parts.append(f"Article {esc(number)}{anchors}")
    return " and ".join(parts)


def mapping_table(mapping: dict, editions: dict[str, Edition]) -> str:
    rows = []
    for row in mapping["rows"]:
        targets = ", ".join(
            target_links(target, editions) for target in row.get("targets", [])
        ) or "—"
        note = row.get("note", "")
        rows.append(
            f'<tr id="mli-art-{esc(row["article"])}">'
            f'<td class="num">{esc(row["article"])}</td>'
            f'<td class="title-cell"><strong>{esc(row["title"])}</strong>'
            f'<span class="mapping-note">{esc(note)}</span></td>'
            f'<td><span class="badge mode-{esc(row["mode"])}">'
            f'{esc(MLI_MODE_LABELS.get(row["mode"], row["mode"]))}</span></td>'
            f'<td>{targets}</td><td class="num">{esc(row["page"])}</td></tr>'
        )
    return (
        '<div class="table-wrap"><table class="catalogue mapping-table">'
        '<caption>39 Articles, with the titles read from the Convention’s own text. '
        '“Targets” are the base-text Articles a row changes, each linking to the '
        'edition that prints it.</caption>'
        "<thead><tr><th>MLI</th><th>Article</th><th>Effect</th><th>Targets</th>"
        "<th>Page</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>"
    )


def gaps_section(batch: dict, signatories: dict) -> str:
    unread = batch.get("unread", [])
    no_table = batch.get("positions_without_a_covered_agreements_table", [])
    gaps = batch.get("positions_whose_numbering_has_a_gap", [])
    unread_list = batch.get("reservations_announcing_a_list_not_read", [])
    empty = batch.get("reservation_scope_rows_with_an_empty_cell", [])
    doubtful = signatories.get("qa", {}).get(
        "cells_where_the_two_placements_disagree", []
    )
    items = [
        f"<li><strong>{len(unread)} documents unread.</strong> The deposit notices are "
        f"scanned images; this pipeline has no OCR, so they are declared unread with "
        f"reason rather than published as jurisdictions that notified nothing."
        f"<details><summary>Name them</summary><ul class=\"plain\">"
        + "".join(
            f"<li><code>{esc(Path(item['file']).name)}</code> — {esc(item['reason'])}</li>"
            for item in unread
        )
        + "</ul></details></li>",
        f"<li><strong>{len(no_table)} positions without a covered-agreements table.</strong> "
        "Each says why: the document has no such table, or the table could not be read."
        "<details><summary>Name them</summary><ul class=\"plain\">"
        + "".join(
            f"<li><code>{esc(item['slug'])}</code> — {esc(item['reason'])}</li>"
            for item in no_table
        )
        + "</ul></details></li>",
        f"<li><strong>{len(gaps)} table with a gap in its numbering.</strong> "
        + "".join(
            f"<code>{esc(item['slug'])}</code> has no row for "
            f"{esc(', '.join(str(n) for n in item['numbers_with_no_row']))}; the run is "
            "published with the hole, because a renumbered table cannot be checked "
            "against the page it came from."
            for item in gaps
        )
        + "</li>",
        f"<li><strong>{len(unread_list)} announced list not read.</strong> "
        + "".join(
            f"<code>{esc(item['slug'])}</code>, Article {esc(item['article'])}, page "
            f"{esc(item['page'])} — {esc(item['reason'])}."
            for item in unread_list
        )
        + "</li>",
        f"<li><strong>{len(empty)} row with an empty cell.</strong> "
        + "".join(
            f"<code>{esc(item['slug'])}</code>, Article {esc(item['article'])}, row "
            f"{esc(item['no'])}, page {esc(item['page'])}: the cell "
            f"<code>{esc(', '.join(item['fields']))}</code> came back empty and is "
            "published that way."
            for item in empty
        )
        + "</li>",
        f"<li><strong>{len(doubtful)} cells in the signatories table where two "
        "placements disagree.</strong> They are published with their measurements, "
        "not decided silently.<details><summary>Name them</summary><ul class=\"plain\">"
        + "".join(
            f"<li>row {esc(item['no'])}, page {esc(item['page'])}: "
            f"<code>{esc(item['text'])}</code> — {esc(item['decided_by'])}</li>"
            for item in doubtful
        )
        + "</ul></details></li>",
    ]
    return (
        '<section class="section" id="gaps"><div class="wrap">'
        '<p class="eyebrow">Declared</p><h2>What this atlas does not hold</h2>'
        '<p class="lede">A gap is an answer. Every one below is named with the reason '
        "the artefact gives, and none is filled by analogy with a document that does "
        "hold it.</p><ul class=\"gap-list\">" + "".join(items) + "</ul></div></section>"
    )


def build_mli(
    editions: dict[str, Edition],
    positions: dict[str, dict],
    signatories: dict,
    mapping: dict,
    batch: dict,
) -> str:
    rows = signatories["rows"]
    signed = sum(1 for row in rows if status_of(row) == "signed")
    parties = sum(1 for row in rows if status_of(row) == "party")
    scope = batch["reservation_scope_lists"]
    covered = sum(position["n_covered"] for position in positions.values())
    sections = sum(position_stats(position)["sections"] for position in positions.values())
    _, by_name = geo_index()
    status, unmatched = map_status(rows, positions, by_name)
    signatories_by_key = {norm_name(row["jurisdiction"]): row for row in rows}

    body = f"""
<section class="section" id="top">
  <div class="wrap">
    {stats([
        (str(len(rows)), "signatories and parties", f"as of {signatories['status_as_of']['printed']}"),
        (str(parties), "parties", "an instrument deposited"),
        (str(len(positions)), "positions published", "one page each"),
        (str(len(mapping['rows'])), "MLI Articles mapped", "titles read from the Convention"),
    ])}
    <div class="intro-grid">
      <div>
        <p class="eyebrow">The Multilateral Instrument</p>
        <h2>What the MLI does, jurisdiction by jurisdiction</h2>
        <p class="lede">The Convention is one text; its effect is a set of choices.
        This atlas joins the OECD’s table of signatories and parties, the Convention’s
        39 Articles and the 103 published positions, so that a bilateral treaty
        question can be answered from the data rather than from a summary.</p>
        <p class="note">{len(rows)} rows · {parties} parties · {signed} signatories
        without a deposit · {count(covered)} covered-agreement rows held across the
        positions · {count(sections)} reservations, notifications and choices.</p>
      </div>
      <aside class="callout">
        <p class="eyebrow">The scope lists</p>
        <p>{scope['announced']} lists announced, {scope['read']} read,
        {count(scope['rows'])} rows. Six statements print two lists; the reading
        keeps one list per announcement rather than the first alone.</p>
        <p><a href="#gaps">What is missing, and why →</a></p>
      </aside>
    </div>
  </div>
</section>

<section class="section" id="participation">
  <div class="wrap">
    <p class="eyebrow">Participation</p>
    <h2>The map</h2>
    <p class="lede">Colour is standing, not endorsement: a party has deposited its
    instrument, a signatory has not. A jurisdiction with a published position and no
    row in the table would be shown in blue, and there is none.</p>
    {render_map(status, unmatched, '../')}
  </div>
</section>

<section class="section" id="positions">
  <div class="wrap">
    <p class="eyebrow">Positions</p>
    <h2>Every jurisdiction’s choices</h2>
    <p class="lede">Each position is read from the publisher’s own document: the
    reservations, notifications and choices it files, the agreements it lists inside
    a reservation, and the table of covered agreements where the document prints one.</p>
    {position_table(positions, signatories_by_key)}
    <p class="note"><a href="coverage.html">Coverage: which of the
    {len(rows)} rows has a position, and which {len(batch['unread'])} do not →</a></p>
  </div>
</section>

<section class="section" id="mapping">
  <div class="wrap">
    <p class="eyebrow">The Convention</p>
    <h2>What each Article does</h2>
    <p class="lede">A row says whether an Article replaces a provision, overlays it,
    or only defines a term. Targets are the base-text Articles the row changes, by
    the number the Model prints.</p>
    {mapping_table(mapping, editions)}
  </div>
</section>

<section class="section" id="signatories">
  <div class="wrap">
    <p class="eyebrow">The table</p>
    <h2>Signatories and parties</h2>
    <p class="lede">The table this corpus reads, row by row, including the three
    cells where the printed placements disagree — kept, not decided silently.</p>
    {signatories_table(rows, positions)}
  </div>
</section>
"""
    body += gaps_section(batch, signatories)
    return page(
        title="The MLI atlas",
        description=(
            "The OECD Multilateral Instrument: 107 signatories and parties, 39 "
            "Articles mapped, 103 published positions with their reservations and "
            "covered agreements."
        ),
        root="../",
        body=body,
        active="mli",
        kicker="OECD · Multilateral Instrument",
        standfirst=(
            f"{len(rows)} jurisdictions, {len(positions)} positions, "
            f"{len(mapping['rows'])} Articles — joined from the table, the Convention "
            "and the documents the jurisdictions filed."
        ),
        byline=(
            f"status as of {signatories['status_as_of']['printed']} · "
            f"{parties} parties · {count(covered)} covered agreements"
        ),
    )


def build_position(
    position: dict, positions: dict[str, dict], batch: dict, signatories: dict
) -> str:
    slug = position["slug"]
    stats_data = position_stats(position)
    row = next(
        (
            item
            for item in signatories["rows"]
            if norm_name(item["jurisdiction"]) == norm_name(position["country"])
        ),
        None,
    )
    standing = status_of(row) if row else "position"
    standing_text = {
        "party": "a party",
        "signed": "a signatory",
        "position": "a jurisdiction with a published position",
    }[standing]
    companions = [
        other
        for other in positions.values()
        if other.get("base_slug") == slug
    ]
    base = positions.get(position.get("base_slug", ""))
    scope_total = sum(
        len(scope.get("rows", []))
        for items in position["article_sections"].values()
        for item in items
        for scope in item.get("scope_lists", [])
    )
    options = []
    for article in sorted(position["article_sections"], key=sort_article):
        items = position["article_sections"][article]
        title = next(
            (item.get("mli_article_title", "") for item in items if item.get("mli_article_title")),
            "",
        )
        cards = []
        for item in items:
            kind = item.get("kind", "")
            kicker = f"{kind} · page {item.get('page', '')}"
            if item.get("option_title"):
                kicker += f" · {item['option_title']}"
            scope = ""
            for scope_list in item.get("scope_lists", []):
                if not scope_list.get("read", False):
                    scope += (
                        '<div class="scope unread"><p class="scope-head">List announced, '
                        f"not read</p><p>{esc(scope_list.get('reason', 'the artefact gives no reason'))}"
                        f"</p><p class=\"note\">Page {esc(scope_list.get('page', ''))}.</p></div>"
                    )
                    continue
                rows = scope_list.get("rows", [])
                body_rows = "".join(
                    "<tr>"
                    f'<td class="num">{esc(item_row.get("no", ""))}</td>'
                    f'<td>{esc(item_row.get("other_jurisdiction", ""))}</td>'
                    f'<td>{esc(item_row.get("text", ""))}</td>'
                    f'<td class="num">{esc(item_row.get("page", ""))}</td>'
                    "</tr>"
                    for item_row in rows
                )
                scope += (
                    f'<details class="scope" open><summary>{len(rows)} row(s) in the '
                    f"list announced on page {esc(scope_list.get('page', ''))}</summary>"
                    f'<p class="note">Printed headings: '
                    f"{esc(' · '.join(scope_list.get('headings', [])))}</p>"
                    '<div class="table-wrap"><table class="catalogue scope-table">'
                    "<thead><tr><th>#</th><th>Other jurisdiction</th><th>Text</th>"
                    f"<th>Page</th></tr></thead><tbody>{body_rows}</tbody></table></div>"
                    "</details>"
                )
            truncated = (
                '<p class="note">The artefact marks this excerpt as truncated; the '
                "full text is on the page it cites.</p>"
                if item.get("truncated")
                else ""
            )
            cards.append(
                f'<div class="option-card"><p class="option-kicker">{esc(kicker)}</p>'
                f'<p class="option-text">{esc(item.get("excerpt", ""))}</p>{truncated}'
                f"{scope}</div>"
            )
        options.append(
            f'<section class="position-article" id="article-{esc(article)}">'
            f"<h2>Article {esc(article)}"
            + (f" — {esc(title)}" if title else "")
            + "</h2>"
            + "".join(cards)
            + "</section>"
        )

    covered_rows = []
    for item in position.get("covered_agreements", []):
        counterparty = item.get("other_jurisdiction", "")
        title = item.get("title", "")
        cell = esc(counterparty) if counterparty else '<span class="muted">—</span>'
        covered_rows.append(
            f'<tr><td class="num">{esc(item.get("no", ""))}</td>'
            f"<td>{cell}"
            + (f'<span class="record-id">{esc(title)}</span>' if title else "")
            + f'</td><td>{esc(item.get("instrument", ""))}</td>'
            f'<td class="date">{esc(item.get("signature", ""))}</td>'
            f'<td class="date">{esc(item.get("entry_into_force", ""))}</td>'
            f'<td class="num">{esc(item.get("page", ""))}</td></tr>'
        )
    no_table = next(
        (
            item
            for item in batch.get("positions_without_a_covered_agreements_table", [])
            if item["slug"] == slug
        ),
        None,
    )
    if not covered_rows:
        covered = (
            '<p class="note">No covered-agreements table is published for this '
            f"position: {esc(no_table['reason']) if no_table else 'the document prints none'}.</p>"
        )
    else:
        covered = (
            f'<details class="covered"><summary>Covered agreements '
            f"({len(covered_rows)})</summary>"
            '<div class="table-wrap"><table class="catalogue">'
            "<thead><tr><th>#</th><th>Counterparty</th><th>Instrument</th>"
            "<th>Signature</th><th>Entry into force</th><th>Page</th></tr></thead>"
            f"<tbody>{''.join(covered_rows)}</tbody></table></div></details>"
        )

    layout = batch.get("attach_bands", {}).get("layouts", {}).get(slug)
    if layout:
        band = layout.get("row_attach_band_pt") or []
        band_text = (
            f" The printed spans leave the window [{band[0]}, {band[1]}] pt."
            if len(band) == 2
            else ""
        )
        reading = (
            f'<p class="reading-note">Table read with the <strong>{esc(layout.get("reader", "declared"))}'
            f"</strong> rule: a span within {esc(layout.get('row_attach_pt', ''))} pt above a "
            f"number belongs to that row.{esc(band_text)}</p>"
        )
    else:
        reading = ""

    companion_note = ""
    if base:
        companion_note = (
            f'<p class="companion">Companion document to '
            f'<a href="{esc(base["slug"])}.html">{esc(base["country"])}</a>'
            f" ({esc(position.get('companion_suffix', ''))}).</p>"
        )
    elif companions:
        companion_note = (
            '<p class="companion">Companion documents: '
            + ", ".join(
                f'<a href="{esc(other["slug"])}.html">{esc(other["country"])}'
                f" ({esc(other.get('companion_suffix', ''))})</a>"
                for other in sorted(companions, key=lambda item: item["slug"])
            )
            + ".</p>"
        )

    body = f"""
<section class="section" id="top">
  <div class="wrap">
    {stats([
        (count(position["n_covered"]), "covered agreements", "the table the document prints"),
        (count(stats_data["sections"]), "options filed", f"across {stats_data['articles']} Articles"),
        (count(stats_data["lists"]), "scope lists", f"{count(scope_total)} rows"),
        (count(position["pages"]), "pages read", "no OCR, no reflow"),
    ])}
    <div class="intro-grid">
      <div>
        <p class="eyebrow">MLI position · {esc(slug)}</p>
        <h2>{esc(position['country'])}</h2>
        <p class="lede">{esc(position.get('title_read', position['country']))} —
        {standing_text} to the MLI.
        The options below are quoted whole from the document; each names the page it
        comes from.</p>
        {companion_note}
        <p class="note">Source: <code>{esc(position.get('source', ''))}</code> ·
        SHA-256 <code class="hash">{esc(position.get('sha256', ''))}</code></p>
      </div>
      <aside class="callout">
        <p class="eyebrow">Read the artefact</p>
        <p><a href="{github(ROOT / 'corpora/mli/positions' / (slug + '.json'))}">JSON position</a>
        · <a href="{github(ROOT / 'derived/markdown/mli/positions' / (slug + '.md'))}">Markdown view</a></p>
        <p class="note">The source PDF is fetched and hash-verified, never redistributed.</p>
      </aside>
    </div>
  </div>
</section>
<section class="section">
  <div class="wrap">
    <p class="eyebrow">The document</p>
    <h2>Reservations, notifications and choices</h2>
    {reading}
    {''.join(options) if options else '<p class="note">This document files no options.</p>'}
    <h2 class="covered-heading">Covered agreements</h2>
    {covered}
  </div>
</section>
"""
    return page(
        title=f"MLI position — {position['country']}",
        description=(
            f"{position['country']}'s MLI position: {stats_data['sections']} options, "
            f"{position['n_covered']} covered agreements, read from the published document."
        ),
        root="../../",
        body=body,
        active="mli",
        kicker="OECD Multilateral Instrument · position",
        standfirst=f"{stats_data['sections']} options across {stats_data['articles']} Articles · {position['n_covered']} covered agreements · {position['pages']} pages.",
        byline=f"{position['country']} · {slug} · source hash {position.get('sha256', '')[:16]}…",
    )


# --------------------------------------------------------------------------
# The home page


def build_coverage(coverage: dict, signatories: dict) -> str:
    """What the table and the published positions say about each other.

    The join itself is not made here: `derived/mli/coverage.json` carries it,
    computed with the server's name rule, and this page is its view. Rendering
    it again would be a second implementation of the matching, which is the
    one thing the artefact exists to avoid.
    """
    counts = coverage["counts"]
    by_no = {int(row["no"]): row for row in signatories["rows"]}
    methods: dict[str, int] = {}
    body_rows = []
    for row in coverage["rows"]:
        standing = status_of(by_no[row["no"]])
        documents = row["documents"]
        if documents:
            cells = []
            for document in documents:
                methods[document["match"]] = methods.get(document["match"], 0) + 1
                companion = (
                    f' <span class="coverage-tag">{esc(document["companion_suffix"])}'
                    f"</span>"
                    if document["is_companion"]
                    else ""
                )
                cells.append(
                    f'<a href="positions/{esc(document["slug"])}.html">'
                    f'{esc(document["country"])}</a>{companion}'
                    f'<span class="coverage-note">{document["n_covered"]} covered '
                    f'agreements</span>'
                )
            position = "<br>".join(cells)
            matched = ", ".join(
                sorted({document["match"] for document in documents})
            )
        elif row["unread"]:
            position = (
                "No published position — the document is "
                '<a href="#unread">declared unread</a>.'
            )
            matched = "—"
        else:
            position = "No document."
            matched = "—"
        body_rows.append(
            f'<tr class="coverage-row" id="coverage-{row["no"]}">'
            f'<td class="num">{row["no"]}</td>'
            f'<td><strong>{esc(row["jurisdiction"])}</strong></td>'
            f'<td>{esc(standing)}</td><td>{position}</td>'
            f'<td class="num">{esc(matched)}</td></tr>'
        )

    unread_items = []
    for row in coverage["rows"]:
        for entry in row["unread"]:
            unread_items.append(
                f'<li><code>{esc(Path(entry["file"]).name)}</code> — '
                f'{esc(entry["reason"])}'
                f'<span class="coverage-note">row {row["no"]} · '
                f'{esc(row["jurisdiction"])} · SHA-256 '
                f'<code class="hash">{esc(entry["sha256"])}</code></span></li>'
            )

    if coverage["undecidable"] or coverage["unattached_unread"]:
        items = []
        for item in coverage["undecidable"]:
            items.append(
                f'<li><strong>{esc(item["country"])}</strong> '
                f'({esc(item["slug"])}) — {esc(item["verdict"])}: '
                f'{esc(item["method"])}</li>'
            )
        for item in coverage["unattached_unread"]:
            items.append(
                f'<li><code>{esc(Path(item["file"]).name)}</code> — declared '
                f'unread, and its name resolves to no row: {esc(item["reason"])}</li>'
            )
        undecidable = '<ul class="plain">' + "".join(items) + "</ul>"
    else:
        undecidable = (
            '<p class="note">None. Every one of the '
            f'{counts["documents"]} documents matched a row exactly after the '
            "footnote marker was stripped; the class is kept for the day the "
            "data cannot decide, and <code>tests/test_coverage.py</code> holds "
            "it.</p>"
        )

    body = f"""
<section class="section" id="top">
  <div class="wrap">
    {stats([
        (str(counts['rows']), "rows in the table", f"as of {coverage['status_as_of']}"),
        (str(counts['jurisdictions_with_a_position']), "with a published position", "at least one document each"),
        (str(counts['documents']), "position documents", f"{counts['companions']} of them companions"),
        (str(counts['without_a_position']), "without one", f"{counts['unread']} declared unread"),
    ])}
    <div class="intro-grid">
      <div>
        <p class="eyebrow">Coverage</p>
        <h2>The table against the positions</h2>
        <p class="lede">Every row of the OECD table and whether this corpus holds a
        position document for it. The join is the server's own rule, run once and
        published as an artefact; this page renders it rather than matching again.</p>
        <p class="note">{counts['rows']} rows = {counts['jurisdictions_with_a_position']}
        with a position + {counts['without_a_position']} without. The register
        declares {counts['documents'] + counts['unread']} documents: 
        {counts['documents']} published + {counts['unread']} unread. The
        {counts['documents']} published documents cover
        {counts['jurisdictions_with_a_position']} jurisdictions because
        {counts['companions']} are companions of a document already counted.</p>
      </div>
      <aside class="callout">
        <p class="eyebrow">How a name is matched</p>
        <p>The name the document prints, not its filename: exact after the
        footnote marker is stripped, else a unique leading-words match. Several
        candidates and no candidate are different facts. The filename is not
        used — a slug drops accents and parentheses and would report five gaps
        that are not gaps.</p>
      </aside>
    </div>
  </div>
</section>

<section class="section" id="rows">
  <div class="wrap">
    <p class="eyebrow">Every jurisdiction</p>
    <h2>The 107 rows</h2>
    <p class="lede">A published position means a document exists and was read; it
    does not mean its choices are complete. Three jurisdictions carry two
    documents: the base first, the companion after it.</p>
    <div class="table-wrap"><table class="catalogue coverage-table">
      <caption>The table's own spelling, footnote markers included. “Match” is
      the rule's word for how the document's printed name reached the row.</caption>
      <thead><tr><th>#</th><th>Jurisdiction</th><th>Standing</th>
      <th>Position</th><th>Match</th></tr></thead>
      <tbody>{''.join(body_rows)}</tbody></table></div>
    <p class="note">{methods.get('exact', 0)} documents matched exactly after the
    marker was stripped, {methods.get('leading', 0)} by unique leading words,
    {counts['undecidable']} undecidable, {counts['unattached_unread']} unread
    documents whose name reaches no row.</p>
  </div>
</section>

<section class="section" id="unread">
  <div class="wrap">
    <p class="eyebrow">The gaps</p>
    <h2>The {counts['unread']} documents that could not be read</h2>
    <p class="lede">These are the only rows without a position, and the reason is
    the reader's, not the jurisdiction's: a deposit notice with no text layer and
    no OCR in this pipeline. Each carries the hash of the PDF it was declared
    from, so the gap is checkable rather than asserted.</p>
    <ul class="plain">{''.join(unread_items)}</ul>
    <p class="note"><a href="index.html#gaps">The full gap register →</a></p>
  </div>
</section>

<section class="section" id="undecidable">
  <div class="wrap">
    <p class="eyebrow">Refusals</p>
    <h2>Names the rule could not decide</h2>
    <p class="lede">A document whose name matches two rows, or none, is published
    here with the rule's own reason and is never assigned by similarity.</p>
    {undecidable}
  </div>
</section>
"""
    return page(
        title="Coverage — the table and the positions",
        description=(
            "Which of the 107 MLI signatories and parties has a published "
            "position, which seven do not and why, joined with the server's "
            "name-matching rule."
        ),
        root="../",
        body=body,
        active="mli",
        kicker="MLI · coverage",
        standfirst=(
            f"{counts['rows']} rows, {counts['jurisdictions_with_a_position']} "
            f"positions, {counts['without_a_position']} gaps — the join the "
            "atlas otherwise makes a reader do by hand."
        ),
        byline=(
            f"status as of {coverage['status_as_of']} · "
            f"{counts['documents']} documents · generated from "
            "derived/mli/coverage.json"
        ),
    )


def build_home(
    editions: dict[str, Edition],
    positions: dict[str, dict],
    signatories: dict,
    mapping: dict,
    batch: dict,
    diff: dict,
) -> str:
    rows = signatories["rows"]
    parties = sum(1 for row in rows if status_of(row) == "party")
    scope = batch["reservation_scope_lists"]
    covered = sum(position["n_covered"] for position in positions.values())
    sections = sum(position_stats(position)["sections"] for position in positions.values())
    articles = sum(len(edition.articles) for edition in editions.values())
    body = f"""
<section class="section" id="top">
  <div class="wrap">
    <div class="doors">
      <div class="door">
        <p class="eyebrow">For machines</p>
        <p><a href="{REPO}/tree/main/corpora">corpora/</a> — the AKN, JSON and
        reading ledgers, hashed and byte-reproducible — and
        <a href="{REPO}/tree/main/mcp">mcp/</a>, the MCP server that answers
        from them; the contract is <a href="{REPO}/blob/main/SPEC.md">SPEC.md</a>.</p>
      </div>
      <div class="door">
        <p class="eyebrow">For humans</p>
        <p>This atlas, a view generated from the committed artefacts, and the
        <a href="{REPO}/blob/main/docs/guide-maps-and-tables.md">guide for a
        reader with no software background</a>.</p>
      </div>
    </div>
    {stats([
        (str(len(editions)), "Model editions", "2017 and 2021, in full"),
        (str(articles), "articles", "33 + 34, with alternatives as branches"),
        (str(len(positions)), "MLI positions", "one page per jurisdiction"),
        (str(len(rows)), "signatories and parties", f"{parties} have deposited"),
        (str(len(mapping['rows'])), "Articles mapped", "what the MLI does to a treaty"),
        (count(scope['rows']), "scope-list rows", f"{scope['read']} of {scope['announced']} lists read"),
    ], " stats-6")}
    <div class="intro-grid">
      <div>
        <p class="eyebrow">What this is</p>
        <h2>A citable corpus, article by article.</h2>
        <p class="lede">The UN Model Double Taxation Convention of 2017 and 2021,
        and the OECD material on the Multilateral Instrument, read from the official
        PDFs into a structure that can be cited: every Article, paragraph and point
        carries the page it came from, and every count is produced by a command, not
        typed into a page.</p>
        <p>The corpus is closed in scope and byte-reproducible; this page is a view
        of it, rebuilt from the committed artefacts. It is not a commentary on the
        law and it is not legal advice: where the source is silent or unreadable, the
        page says so and names the reason.</p>
      </div>
      <aside class="callout">
        <p class="eyebrow">The rule</p>
        <p><strong>No claim without the bytes.</strong> Every answer that cites a
        provision names the artefact, the page and, where the project has one, the
        hash it was verified against.</p>
        <p><strong>A gap is an answer.</strong> A list a document announces but never
        prints, or a page the reading could not read, is published as a gap with the
        reader’s reason — never filled by analogy.</p>
      </aside>
    </div>
  </div>
</section>

<section class="section" id="read">
  <div class="wrap">
    <p class="eyebrow">Reading room</p>
    <h2>Four ways in</h2>
    <div class="entry-grid">
      <a class="entry-card" href="model/2017.html">
        <span class="index-number">01 · Model</span>
        <strong>The 2017 edition</strong>
        <span>{len(editions['2017'].articles)} articles, {count(editions['2017'].totals()['pages'])} source pages. The text, article by article, with its notes and alternatives.</span>
      </a>
      <a class="entry-card" href="model/2021.html">
        <span class="index-number">02 · Model</span>
        <strong>The 2021 edition</strong>
        <span>{len(editions['2021'].articles)} articles, {count(editions['2021'].totals()['pages'])} source pages. Article 12B arrives; 27 articles change.</span>
      </a>
      <a class="entry-card" href="mli/index.html">
        <span class="index-number">03 · MLI</span>
        <strong>The MLI atlas</strong>
        <span>{len(rows)} jurisdictions, {len(positions)} positions, {len(mapping['rows'])} Articles. Who signed, who deposited, what each position chooses.</span>
      </a>
      <a class="entry-card" href="model/diff.html">
        <span class="index-number">04 · Diff</span>
        <strong>2017 → 2021</strong>
        <span>One Article added, {diff['counts']['modified']} modified, {diff['counts']['unchanged']} unchanged — computed from the corpus, not the PDFs.</span>
      </a>
    </div>
    <form class="search-form home-search" action="search.html" method="get" role="search">
      <label class="sr-only" for="home-search-q">Search articles and positions</label>
      <input id="home-search-q" name="q" type="search" autocomplete="off"
             placeholder="Search the corpus: permanent establishment, 12B, Türkiye…">
      <button type="submit">Search</button>
    </form>
    <p class="search-hint">Full-text search runs in your browser against a static
    index — no server, and no query leaves the page.</p>
  </div>
</section>

<section class="section" id="families">
  <div class="wrap">
    <p class="eyebrow">The families</p>
    <h2>What the corpus holds</h2>
    <div class="table-wrap">
      <table class="catalogue home-table">
        <caption>Counts are computed from the artefacts when this page is built.</caption>
        <thead><tr><th>Family</th><th>What it answers</th><th>Held</th><th>Where</th></tr></thead>
        <tbody>
          <tr><td><strong>UN Model 2017</strong></td><td>What does Article X say, paragraph by paragraph?</td><td class="num">{len(editions['2017'].articles)} articles</td><td><a href="model/2017.html">Read</a></td></tr>
          <tr><td><strong>UN Model 2021</strong></td><td>Same question, with Article 12B and the 2021 changes</td><td class="num">{len(editions['2021'].articles)} articles</td><td><a href="model/2021.html">Read</a></td></tr>
          <tr><td><strong>Signatories and parties</strong></td><td>Is this jurisdiction a party? Since when?</td><td class="num">{len(rows)} rows</td><td><a href="mli/index.html#signatories">Read</a></td></tr>
          <tr><td><strong>Convention mapping</strong></td><td>Does MLI Article X replace or overlay Model Article Y?</td><td class="num">{len(mapping['rows'])} Articles</td><td><a href="mli/index.html#mapping">Read</a></td></tr>
          <tr><td><strong>Country positions</strong></td><td>What did this jurisdiction reserve, notify or choose?</td><td class="num">{len(positions)} positions</td><td><a href="mli/index.html#positions">Read</a></td></tr>
          <tr><td><strong>Reservation scope lists</strong></td><td>Does this treaty fall inside that reservation?</td><td class="num">{count(scope['announced'])} lists</td><td><a href="mli/index.html#gaps">Read</a></td></tr>
          <tr><td><strong>Edition diff</strong></td><td>What changed between 2017 and 2021?</td><td class="num">{diff['counts']['modified']} modified</td><td><a href="model/diff.html">Read</a></td></tr>
        </tbody>
      </table>
    </div>
    <p class="note">{count(covered)} covered-agreement rows and {count(sections)} options
    are held across the positions. The {batch['declared']} documents declared by the
    publisher yield {batch['published']} published positions; the other
    {len(batch['unread'])} are declared unread, with reasons.</p>
  </div>
</section>

<section class="section" id="server">
  <div class="wrap">
    <p class="eyebrow">The query layer</p>
    <h2>The server, in <code>mcp/</code></h2>
    <div class="two-col">
      <div>
        <p>Six tools answer what a plain reading of the same files gets wrong: an
        as-modified verdict with the chain of MLI Articles behind it, an MLI standing
        with the name-match it made, a reservation-scope answer that refuses to close
        a question the data leaves open, and a source list that keeps a check that
        could not run apart from a check that passed.</p>
        <p>It owns no data. It reads this corpus and the bilateral library at the
        commit the pin names, and it refuses when it cannot answer.</p>
      </div>
      <div>
        <p class="eyebrow">Install, with no clone</p>
        <pre class="command">pip install "git+https://github.com/avvohacker/international-tax-law-corpus.git@main#subdirectory=mcp"</pre>
        <p class="note">Then name the two roots — <code>ITL_CORPUS_ROOT</code> and
        <code>ITL_LIBRARY_ROOT</code> — and start <code>itl-mcp</code>. The server’s
        own README names the rule each tool applies and the cases where it refuses.</p>
        <p><a href="{REPO}/blob/main/mcp/README.md">The server’s README →</a></p>
      </div>
    </div>
  </div>
</section>

<section class="section" id="method">
  <div class="wrap">
    <p class="eyebrow">Method</p>
    <h2>How the pages are built</h2>
    <div class="method-grid">
      <div>
        <h3>From the source, not from the output</h3>
        <p>The reading layer records every printed span with its page and position,
        decides each span by a rule in <code>rules/</code>, and projects the kept
        spans into AKN. A round-trip check expands the structure back into the line
        sequence and compares it with what was read. The markdown views and this site
        are renderings of that one structure.</p>
        <h3>Byte-reproducible</h3>
        <p>Same sources and same code produce the same bytes. The anti-drift control
        rebuilds every artefact and compares it with what is committed; this site is
        rebuilt by the Pages workflow before it is uploaded, so the published page
        cannot drift from the records.</p>
      </div>
      <div>
        <h3>Checks that can speak</h3>
        <p>Every invariant in <code>SPEC.md</code> has a test, and a probe that cannot
        see its artefact reports <code>NOT-EVALUATED</code> rather than passing
        quietly. A red check is a finding; the repository says which fact moved.</p>
        <h3>No machine traces</h3>
        <p>No absolute path, user name or host name is committed, in code, documents
        or fixtures. The rule is implemented once and run over the whole tree.</p>
      </div>
    </div>
    <p class="note">This page is generated by <code>tools/build_site.py</code> from
    the committed artefacts. It reads no PDF and no network.</p>
  </div>
</section>
"""
    return page(
        title="International tax law, from the sources.",
        description=(
            "A human view of a citable corpus: the UN Model Double Taxation "
            "Convention 2017 and 2021 and the OECD Multilateral Instrument, generated "
            "from the committed artefacts, with every unit anchored to its source "
            "page and every gap declared."
        ),
        root="",
        body=body,
        active="overview",
        inner=False,
        kicker="A human view of a citable corpus · UN Model & OECD MLI",
        standfirst=(
            "The UN Model Double Taxation Convention of 2017 and 2021, and the OECD "
            "material on the Multilateral Instrument — read from the official PDFs "
            "into a structure that can be cited, article by article and jurisdiction "
            "by jurisdiction."
        ),
        byline=(
            f"2017 and 2021 editions · MLI status as of "
            f"{signatories['status_as_of']['printed']} · a view built from the "
            "committed artefacts"
        ),
    )


# --------------------------------------------------------------------------
# Build


def build(out: Path) -> list[Path]:
    editions = {edition: Edition(edition) for edition in ("2017", "2021")}
    positions = load_positions()
    signatories = read_json(ROOT / "corpora/mli/signatories-and-parties.json")
    mapping = read_json(ROOT / "corpora/mli/mapping.json")
    batch = read_json(ROOT / "corpora/mli/positions/batch-report.json")
    diff = read_json(ROOT / "derived/reports/diff-un-model-2017-2021.json")

    search_index = build_search_index(editions, positions, mapping)
    pages: dict[Path, str] = {
        Path("index.html"): build_home(
            editions, positions, signatories, mapping, batch, diff
        ),
        Path("model/2017.html"): build_edition(
            editions["2017"], mli_index(mapping)
        ),
        Path("model/2021.html"): build_edition(
            editions["2021"], mli_index(mapping)
        ),
        Path("model/diff.html"): build_diff(editions),
        Path("mli/index.html"): build_mli(
            editions, positions, signatories, mapping, batch
        ),
        Path("mli/coverage.html"): build_coverage(
            read_json(ROOT / "derived" / "mli" / "coverage.json"), signatories
        ),
        Path("search.html"): build_search_page(search_index),
        Path("search-index.json"): json.dumps(
            search_index, ensure_ascii=False, separators=(",", ":")
        )
        + "\n",
    }
    for slug in sorted(positions):
        pages[Path("mli/positions") / f"{slug}.html"] = build_position(
            positions[slug], positions, batch, signatories
        )

    written = []
    for relative, text in pages.items():
        path = out / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        written.append(path)
    return written


def generated(out: Path) -> dict[Path, str]:
    """The files this builder owns: pages and the search index, not the assets."""
    return {
        path.relative_to(out): path.read_text(encoding="utf-8")
        for path in out.rglob("*")
        if path.is_file()
        and (path.suffix == ".html" or path.name == "search-index.json")
    }


def check(out: Path) -> int:
    with tempfile.TemporaryDirectory() as temporary:
        fresh = Path(temporary)
        build(fresh)
        expected = generated(fresh)
    if not out.is_dir():
        print(f"{out} does not exist; run without --check first", file=sys.stderr)
        return 1
    actual = generated(out)
    problems = []
    for relative in sorted(set(expected) | set(actual)):
        if relative not in actual:
            problems.append(f"missing: {relative}")
        elif relative not in expected:
            problems.append(f"extra: {relative}")
        elif expected[relative] != actual[relative]:
            problems.append(f"differs: {relative}")
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    print(f"{len(expected)} generated files are byte-identical to a fresh build")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        default=SITE,
        help="directory to write the generated pages into (default: site/)",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="compare the output directory with a fresh build, and write nothing",
    )
    args = parser.parse_args()
    out = args.out if args.out.is_absolute() else ROOT / args.out
    if args.check:
        return check(out)
    written = build(out)
    print(f"wrote {len(written)} files to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
