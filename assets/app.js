/* SMP Plugins — tiny client-side helpers (search + keyboard). */
(function () {
  "use strict";

  function normalize(value) {
    return (value || "").toLowerCase().normalize("NFKD");
  }

  /* Catalog filter */
  var catalog = document.getElementById("catalog-search");
  if (catalog) {
    var cards = Array.prototype.slice.call(document.querySelectorAll("#catalog-grid .card"));
    var count = document.getElementById("search-count");
    var empty = document.getElementById("catalog-empty");

    var applyCatalog = function () {
      var q = normalize(catalog.value.trim());
      var shown = 0;
      cards.forEach(function (card) {
        var haystack = normalize(card.getAttribute("data-text"));
        var hit = !q || haystack.indexOf(q) !== -1;
        card.hidden = !hit;
        if (hit) shown += 1;
      });
      if (count) count.textContent = shown + " plugin";
      if (empty) empty.hidden = shown !== 0;
    };

    catalog.addEventListener("input", applyCatalog);
    applyCatalog();
  }

  /* Placeholder / changelog table filter */
  var docSearch = document.getElementById("doc-search");
  if (docSearch) {
    var rows = Array.prototype.slice.call(document.querySelectorAll(".doc table tbody tr"));
    var docCount = document.getElementById("doc-count");

    var applyDoc = function () {
      var q = normalize(docSearch.value.trim());
      var shown = 0;
      rows.forEach(function (row) {
        var hit = !q || normalize(row.textContent).indexOf(q) !== -1;
        row.hidden = !hit;
        if (hit) shown += 1;
      });
      if (docCount) docCount.textContent = q ? shown + " hasil" : "";
    };

    docSearch.addEventListener("input", applyDoc);
    applyDoc();
  }

  /* Press "/" to jump to the search box */
  document.addEventListener("keydown", function (event) {
    if (event.key !== "/" || event.metaKey || event.ctrlKey || event.altKey) return;
    var active = document.activeElement;
    var typing = active && /^(input|textarea|select)$/i.test(active.tagName);
    if (typing) return;
    var target = catalog || docSearch;
    if (!target) return;
    event.preventDefault();
    target.focus();
    target.select();
  });
})();
