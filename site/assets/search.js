/* Static full-text search over the generated search-index.json.
   The fold and the ranking mirror tools/build_site.py::search_documents. */
(function () {
  "use strict";

  var STOPWORDS = new Set(
    (
      "a an and are as at be been but by can could did do does for from had has " +
      "have he her his how i if in into is it its may might more most must no not " +
      "of on or our shall should so than that the their them then there these they " +
      "this those to was we were what when where which who will with would you your"
    ).split(" ")
  );
  var PHRASE_BONUS = 30;
  var MAX_RESULTS = 200;

  function fold(value) {
    return value
      .normalize("NFKD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, " ")
      .trim();
  }

  function tokens(value) {
    var folded = fold(value);
    return folded ? folded.split(/\s+/) : [];
  }

  function queryTokens(value) {
    var seen = Object.create(null);
    return tokens(value).filter(function (token) {
      if (STOPWORDS.has(token) || seen[token]) return false;
      seen[token] = true;
      return true;
    });
  }

  function search(index, query, kind, limit) {
    var wanted = queryTokens(query);
    if (!wanted.length) return [];

    var scores = new Map();
    for (var w = 0; w < wanted.length; w++) {
      var entries = index.terms[wanted[w]];
      if (!entries) return [];
      for (var e = 0; e < entries.length; e++) {
        var documentIndex = entries[e][0];
        var weight = entries[e][1];
        scores.set(documentIndex, (scores.get(documentIndex) || 0) + weight);
      }
    }

    var phrase = wanted.join(" ");
    var results = [];
    scores.forEach(function (score, documentIndex) {
      var document = index.documents[documentIndex];
      if (kind && kind !== "all" && document.type !== kind) return;
      if (wanted.length > 1 && fold(document.text).indexOf(phrase) !== -1) {
        score += PHRASE_BONUS;
      }
      results.push({ doc: document, score: score });
    });
    results.sort(function (a, b) {
      if (b.score !== a.score) return b.score - a.score;
      if (a.doc.title !== b.doc.title) return a.doc.title < b.doc.title ? -1 : 1;
      if (a.doc.id !== b.doc.id) return a.doc.id < b.doc.id ? -1 : 1;
      return 0;
    });
    return results.slice(0, limit || MAX_RESULTS);
  }

  function foldWithMap(text) {
    var folded = "";
    var map = [];
    for (var i = 0; i < text.length; i++) {
      var piece = text
        .charAt(i)
        .normalize("NFKD")
        .replace(/[\u0300-\u036f]/g, "")
        .toLowerCase();
      for (var j = 0; j < piece.length; j++) {
        var character = piece.charAt(j);
        folded += /[a-z0-9]/.test(character) ? character : " ";
        map.push(i);
      }
    }
    return { folded: folded, map: map };
  }

  function matchRanges(folded, wanted) {
    var pattern = wanted.join("|");
    var expression = new RegExp(
      "(^|[^a-z0-9])(" + pattern + ")(?=[^a-z0-9]|$)",
      "g"
    );
    var ranges = [];
    var match;
    while ((match = expression.exec(folded)) !== null) {
      var start = match.index + match[1].length;
      ranges.push([start, start + match[2].length]);
      if (match.index === expression.lastIndex) expression.lastIndex += 1;
    }
    return ranges;
  }

  function mergeRanges(ranges) {
    var sorted = ranges
      .slice()
      .sort(function (a, b) {
        return a[0] - b[0] || a[1] - b[1];
      });
    var merged = [];
    sorted.forEach(function (range) {
      var last = merged[merged.length - 1];
      if (last && range[0] <= last[1]) {
        if (range[1] > last[1]) last[1] = range[1];
      } else {
        merged.push([range[0], range[1]]);
      }
    });
    return merged;
  }

  function snippetNode(text, wanted) {
    var folded = foldWithMap(text);
    var ranges = matchRanges(folded.folded, wanted);
    if (!ranges.length) {
      return document.createTextNode(
        text.slice(0, 260) + (text.length > 260 ? "…" : "")
      );
    }
    var first = ranges[0];
    var start = Math.max(0, folded.map[first[0]] - 90);
    var end = Math.min(text.length, folded.map[first[1] - 1] + 190);
    var piece = text.slice(start, end);
    var marks = [];
    ranges.forEach(function (range) {
      var from = folded.map[range[0]];
      var to = folded.map[range[1] - 1] + 1;
      if (to > start && from < end) {
        marks.push([Math.max(from, start) - start, Math.min(to, end) - start]);
      }
    });
    marks = mergeRanges(marks);

    var fragment = document.createDocumentFragment();
    if (start > 0) fragment.appendChild(document.createTextNode("… "));
    var cursor = 0;
    marks.forEach(function (markRange) {
      if (markRange[0] > cursor) {
        fragment.appendChild(
          document.createTextNode(piece.slice(cursor, markRange[0]))
        );
      }
      var mark = document.createElement("mark");
      mark.textContent = piece.slice(markRange[0], markRange[1]);
      fragment.appendChild(mark);
      cursor = markRange[1];
    });
    if (cursor < piece.length) {
      fragment.appendChild(document.createTextNode(piece.slice(cursor)));
    }
    if (end < text.length) fragment.appendChild(document.createTextNode(" …"));
    return fragment;
  }

  function render(results, query, list, status) {
    list.textContent = "";
    if (!results.length) {
      status.textContent =
        "No document carries every word of “" +
        query +
        "”. Try fewer words, or an article number such as 12B.";
      return;
    }
    status.textContent =
      results.length +
      (results.length === 1 ? " result" : " results") +
      " for “" +
      query +
      "”";
    var wanted = queryTokens(query);
    results.forEach(function (result) {
      var doc = result.doc;
      var item = document.createElement("li");
      item.className = "search-result";

      var meta = document.createElement("p");
      meta.className = "eyebrow";
      meta.textContent = doc.subtitle;

      var heading = document.createElement("h2");
      var link = document.createElement("a");
      link.href = doc.url;
      link.textContent = doc.title;
      heading.appendChild(link);

      var excerpt = document.createElement("p");
      excerpt.className = "search-snippet";
      excerpt.appendChild(snippetNode(doc.text, wanted));

      item.appendChild(meta);
      item.appendChild(heading);
      item.appendChild(excerpt);
      list.appendChild(item);
    });
  }

  function init() {
    var form = document.getElementById("search-form");
    if (!form) return;
    var input = document.getElementById("search-q");
    var select = document.getElementById("search-type");
    var status = document.getElementById("search-status");
    var list = document.getElementById("search-results");
    var indexPromise = null;

    function loadIndex() {
      if (!indexPromise) {
        indexPromise = fetch("search-index.json").then(function (response) {
          if (!response.ok) throw new Error("HTTP " + response.status);
          return response.json();
        });
      }
      return indexPromise;
    }

    function run(query, kind) {
      query = query.trim();
      if (query.length < 2) {
        list.textContent = "";
        status.textContent =
          "Type at least two characters — a word, an article number, a jurisdiction.";
        return;
      }
      list.textContent = "";
      status.textContent = "Searching…";
      loadIndex()
        .then(function (index) {
          render(search(index, query, kind), query, list, status);
        })
        .catch(function () {
          status.textContent =
            "The index could not be loaded. Open the atlas from a web server " +
            "(GitHub Pages or a local server); the file is search-index.json " +
            "next to this page.";
        });
    }

    function syncUrl(query, kind) {
      if (!window.history || !window.history.replaceState) return;
      var suffix = query
        ? "?q=" +
          encodeURIComponent(query) +
          "&type=" +
          encodeURIComponent(kind)
        : window.location.pathname;
      window.history.replaceState(null, "", suffix);
    }

    var params = new URLSearchParams(window.location.search);
    var initialQuery = params.get("q") || "";
    var initialKind = params.get("type") || "all";
    var kinds = ["all", "article", "mli-article", "position"];
    input.value = initialQuery;
    select.value = kinds.indexOf(initialKind) === -1 ? "all" : initialKind;
    if (initialQuery.trim().length >= 2) {
      run(initialQuery, select.value);
    } else {
      status.textContent =
        "Type at least two characters — a word, an article number, a jurisdiction.";
    }

    form.addEventListener("submit", function (event) {
      event.preventDefault();
      var query = input.value.trim();
      var kind = select.value;
      syncUrl(query, kind);
      run(query, kind);
    });

    var timer = null;
    input.addEventListener("input", function () {
      window.clearTimeout(timer);
      timer = window.setTimeout(function () {
        if (input.value.trim().length >= 2) {
          run(input.value.trim(), select.value);
        } else {
          list.textContent = "";
          status.textContent =
            "Type at least two characters — a word, an article number, a jurisdiction.";
        }
      }, 180);
    });

    select.addEventListener("change", function () {
      if (input.value.trim().length >= 2) {
        syncUrl(input.value.trim(), select.value);
        run(input.value.trim(), select.value);
      }
    });

    input.addEventListener("keydown", function (event) {
      if (event.key !== "Escape") return;
      input.value = "";
      list.textContent = "";
      status.textContent =
        "Type at least two characters — a word, an article number, a jurisdiction.";
      syncUrl("", select.value);
    });
  }

  // The engine is a browser asset first; this export exists so that
  // `tests/test_site.py` can run it under Node over the generated index and
  // compare its answers with the reference `search_documents`.
  if (typeof module === "object" && module.exports) {
    module.exports = { fold: fold, queryTokens: queryTokens, search: search };
    return;
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
