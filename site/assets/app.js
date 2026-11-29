(function () {
  function words(value) {
    return value.split(/[^a-z0-9]+/).filter(Boolean);
  }

  function matches(data, query) {
    if (!query) return true;
    var tokens = query.split(/\s+/).filter(Boolean);
    var haystack = words(data);
    return tokens.every(function (token) {
      if (token.length <= 3) return haystack.indexOf(token) !== -1;
      return haystack.some(function (word) { return word.indexOf(token) === 0; });
    });
  }

  Array.prototype.forEach.call(
    document.querySelectorAll("[data-filter]"),
    function (input) {
      var table = document.getElementById(input.getAttribute("data-filter"));
      if (!table) return;
      var rows = Array.prototype.slice.call(table.querySelectorAll("tbody tr"));
      var counter = document.getElementById(input.getAttribute("data-count"));

      function update() {
        var query = input.value.trim().toLowerCase();
        var visible = 0;
        rows.forEach(function (row) {
          var hit = matches(row.getAttribute("data-search") || "", query);
          row.hidden = !hit;
          if (hit) visible += 1;
        });
        if (counter) counter.textContent = String(visible);
      }

      input.addEventListener("input", update);
      input.addEventListener("keydown", function (event) {
        if (event.key === "Escape") {
          input.value = "";
          update();
        }
      });
    }
  );
})();
