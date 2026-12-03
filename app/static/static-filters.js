/* Client-side filtering for the static build.
 *
 * GitHub Pages has no backend, so the filters that used to run in SQL over
 * SQLite now read api/items.json and hide rows in place. Inline rows stay put
 * (they are what search engines and no-JS readers see) and keeps the page usable
 * without JavaScript.
 */
(function () {
  "use strict";

  var MS_DAY = 86400000;
  var cache = null;
  var siteRoot = null;

  // Resolved once from this script's own URL, so links built in JS work at any
  // page depth and under a project subpath (user.github.io/repo/) alike.
  function base() {
    if (siteRoot === null) {
      var script = document.currentScript || document.querySelector('script[src$="static-filters.js"]');
      siteRoot = script ? script.src.replace(/static\/static-filters\.js(\?.*)?$/, "") : "./";
    }
    return siteRoot;
  }

  function apiUrl() {
    return base() + "api/items.json";
  }

  function load() {
    if (!cache) {
      cache = fetch(apiUrl())
        .then(function (res) { return res.ok ? res.json() : { items: [] }; })
        .then(function (data) { return data.items || []; })
        .catch(function () { return []; });
    }
    return cache;
  }

  function nowMs() {
    return Date.now();
  }

  function matches(item, filter) {
    if (filter.category && item.category !== filter.category) return false;
    if (filter.state && item.state !== filter.state) return false;
    if (filter.source && item.source_id !== filter.source) return false;
    if (filter.verification && item.verification_status !== filter.verification) return false;
    if (filter.days && item.ts) {
      if (nowMs() - item.ts > filter.days * MS_DAY) return false;
    }
    if (filter.q) {
      var needle = filter.q.toLowerCase();
      if (item.text.indexOf(needle) === -1) return false;
    }
    return true;
  }

  function readFilter(form) {
    var filter = {};
    ["category", "state", "source", "verification", "days", "q"].forEach(function (name) {
      var field = form.querySelector('[name="' + name + '"]');
      filter[name] = field && field.value ? String(field.value).trim() : "";
    });
    return filter;
  }

  // ---- category / list pages: hide non-matching rows ----
  var rowsContainer = document.querySelector(".rows");
  var filterForm = document.querySelector("form.filters");
  if (rowsContainer && filterForm && rowsContainer.querySelector("[data-item]")) {
    var counter = document.querySelector("[data-item-count]");
    var empty = rowsContainer.querySelector(".empty") || document.createElement("p");
    if (!empty.parentNode) {
      empty.className = "empty";
      empty.textContent = "当前筛选条件下没有条目。试试放宽时间范围或清空关键词。";
    }
    var categoryPage = document.body.getAttribute("data-category") || "";

    var apply = function () {
      var filter = readFilter(filterForm);
      if (!filter.category) filter.category = categoryPage;
      load().then(function (items) {
        var visible = 0;
        var allowed = {};
        items.forEach(function (item) {
          if (matches(item, filter)) allowed[item.id] = true;
        });
        rowsContainer.querySelectorAll("[data-item]").forEach(function (row) {
          var id = Number(row.getAttribute("data-id"));
          var ok = allowed[id] === true;
          row.hidden = !ok;
          if (ok) visible++;
        });
        if (counter) counter.textContent = String(visible);
        empty.hidden = visible > 0;
        if (!empty.parentNode) rowsContainer.appendChild(empty);
      });
    };

    filterForm.addEventListener("submit", function (event) {
      event.preventDefault();
      apply();
      if (window.history && window.history.replaceState) {
        var params = new URLSearchParams(new FormData(filterForm)).toString();
        window.history.replaceState(null, "", params ? "?" + params : window.location.pathname);
      }
    });
    filterForm.addEventListener("change", apply);

    // Pre-rendered pages ignore query strings, so incoming ?state=/?days=/?q=
    // links (from the map, chips, or the 州级活跃度 panel) seed the form.
    var incoming = new URLSearchParams(window.location.search);
    var seeded = false;
    ["state", "days", "source", "verification", "q"].forEach(function (name) {
      var value = incoming.get(name);
      var field = filterForm.querySelector('[name="' + name + '"]');
      if (value && field) {
        field.value = value;
        seeded = true;
      }
    });
    if (seeded) apply();
  }

  // ---- search page: render results from the JSON snapshot ----
  var searchForm = document.querySelector('form.filters[action$="/search"], form.filters[action="search"]');
  var searchResults = document.querySelector("[data-search-results]");
  if (searchForm && searchResults) {
    var runSearch = function () {
      var filter = readFilter(searchForm);
      if (!filter.q) {
        searchResults.innerHTML = '<p class="empty">输入关键词开始搜索；也可以直接从上方分类进入。</p>';
        return;
      }
      load().then(function (items) {
        var hits = items.filter(function (item) { return matches(item, filter); });
        hits.sort(function (a, b) { return b.ts - a.ts; });
        if (!hits.length) {
          searchResults.innerHTML = '<p class="empty">没有匹配条目。试试更短的关键词，或把时间范围设为「全部」。</p>';
          return;
        }
        var html = hits.slice(0, 100).map(function (item) {
          var root = base();
          return (
            '<article class="row"><div class="row-head">' +
            '<a class="tag cat-' + item.category + '" href="' + root + "category/" + item.category + '">' + item.category + "</a>" +
            '<a class="row-title" href="' + root + "item/" + item.id + '">' +
            escapeHtml(item.title) + "</a></div>" +
            (item.summary ? '<p class="row-summary">' + escapeHtml(item.summary) + "</p>" : "") +
            '<div class="row-meta"><span class="src">' + escapeHtml(item.source_name) + "</span>" +
            (item.state ? '<span class="chip">' + escapeHtml(item.state) + "</span>" : "") +
            '<a class="row-link" href="' + root + "item/" + item.id + '">详情 →</a></div></article>'
          );
        });
        searchResults.innerHTML = html.join("");
        var countEl = document.querySelector("[data-search-count]");
        if (countEl) countEl.textContent = hits.length + " 条";
      });
    };

    searchForm.addEventListener("submit", function (event) {
      event.preventDefault();
      var params = new URLSearchParams(new FormData(searchForm)).toString();
      if (window.history && window.history.replaceState) {
        window.history.replaceState(null, "", params ? "?" + params : window.location.pathname);
      }
      runSearch();
    });

    var initial = new URLSearchParams(window.location.search);
    var preseeded = false;
    ["q", "days", "category", "state"].forEach(function (name) {
      var value = initial.get(name);
      var field = searchForm.querySelector('[name="' + name + '"]');
      if (value && field) {
        field.value = value;
        preseeded = true;
      }
    });
    if (preseeded) runSearch();
  }

  function escapeHtml(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }
})();
