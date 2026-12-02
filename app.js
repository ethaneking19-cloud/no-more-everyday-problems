/**
 * Small progressive enhancements: guide filtering, footer year.
 * Everything works without JavaScript; this only makes browsing faster.
 */
(function () {
  var yearTarget = document.querySelector("[data-year]");
  if (yearTarget) yearTarget.textContent = new Date().getFullYear();

  var grid = document.querySelector("[data-guide-grid]");
  if (!grid) return;

  var cards = Array.prototype.slice.call(grid.querySelectorAll(".guide-card"));
  var search = document.querySelector("[data-guide-search]");
  var chips = Array.prototype.slice.call(document.querySelectorAll("[data-filter]"));
  var empty = document.querySelector("[data-no-results]");
  var activeCategory = "all";

  function apply() {
    var term = (search && search.value ? search.value : "").trim().toLowerCase();
    var visible = 0;

    cards.forEach(function (card) {
      var category = card.getAttribute("data-category") || "all";
      var haystack = card.getAttribute("data-search") || "";
      var matchesCategory = activeCategory === "all" || category === activeCategory;
      var matchesTerm = !term || haystack.indexOf(term) !== -1;
      var show = matchesCategory && matchesTerm;
      card.hidden = !show;
      if (show) visible += 1;
    });

    if (empty) empty.hidden = visible !== 0;
  }

  function setCategory(value) {
    activeCategory = value || "all";
    chips.forEach(function (chip) {
      chip.classList.toggle("is-active", chip.getAttribute("data-filter") === activeCategory);
    });
    apply();
  }

  chips.forEach(function (chip) {
    chip.addEventListener("click", function () {
      setCategory(chip.getAttribute("data-filter"));
    });
  });

  if (search) {
    search.addEventListener("input", apply);
    search.addEventListener("search", apply);
  }

  // Category links in the header arrive as ?cat=home#guides
  var params = new URLSearchParams(window.location.search);
  var initial = params.get("cat");
  if (initial && ["home", "tech", "car"].indexOf(initial) !== -1) {
    setCategory(initial);
  } else {
    apply();
  }
})();
