/* Filters, sorts, counts and exports the catalogue, and copies citations.
   Without this script the full list and every page can still be read. */
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };

  // Ignore case, full-width or half-width forms, and katakana or hiragana
  function norm(s) {
    return s.normalize("NFKC").toLowerCase().replace(/[\u30a1-\u30f6]/g, function (c) {
      return String.fromCharCode(c.charCodeAt(0) - 0x60);
    });
  }
  function has(text, typed) {
    return norm(typed).split(/\s+/).every(function (w) { return text.indexOf(w) !== -1; });
  }

  if ($("rows")) catalogue();
  else back();
  copyButtons();

  function catalogue() {
    var list = $("rows"), els = {}, page = 1, found = [], per = 25;
    Array.prototype.forEach.call(list.children, function (el) { els[el.dataset.number] = el; });
    var all = JSON.parse($("data").textContent);
    all.forEach(function (r, i) {
      r.order = i;
      r.el = els[r.number];
      r.titles = norm(r.title + " " + r.original);
      r.text = norm([r.number, r.label, r.title, r.original, r.abstract, r.doi, r.productName, r.languageName]
        .concat(r.keywords, r.authors).join(" "));
    });

    // Every filter is a control on the page. Each test says whether a report passes it.
    var tests = {
      q: function (r, v) { return has(r.text, v); },
      title: function (r, v) { return has(r.titles, v); },
      author: function (r, v) { return r.authors.indexOf(v) !== -1; },
      product: function (r, v) { return r.product === v; },
      from: function (r, v) { return r.year !== "" && r.year >= v; },
      to: function (r, v) { return r.year !== "" && r.year <= v; },
      keyword: function (r, v) { return r.keywords.indexOf(v) !== -1; },
      language: function (r, v) { return r.language === v; }
    };
    var names = Object.keys(tests);
    var sorts = {
      "": function (a, b) { return a.order - b.order; },
      old: function (a, b) { return b.order - a.order; },
      number: function (a, b) { return a.number.localeCompare(b.number, "en", { numeric: true }); },
      title: function (a, b) { return a.title.localeCompare(b.title, "en", { numeric: true }); }
    };
    // Counts on the right. Shown only for fields where there is something to choose between.
    var facets = [
      { name: "Product", keys: ["product"], values: function (r) { return [r.product]; }, label: function (r) { return r.productName; } },
      { name: "Published", keys: ["from", "to"], values: function (r) { return r.year ? [r.year] : []; }, newest: true },
      { name: "Author", keys: ["author"], values: function (r) { return r.authors; } },
      { name: "Keyword", keys: ["keyword"], values: function (r) { return r.keywords; } },
      { name: "Language", keys: ["language"], values: function (r) { return [r.language]; }, label: function (r) { return r.languageName; } }
    ].filter(function (f) {
      var seen = {};
      all.forEach(function (r) { f.values(r).forEach(function (v) { seen[v] = true; }); });
      return Object.keys(seen).length > 1;
    });

    function filtered(except) {
      return all.filter(function (r) {
        return names.every(function (n) {
          var v = $(n).value.trim();
          return !v || except.indexOf(n) !== -1 || tests[n](r, v);
        });
      });
    }

    function drawFacets() {
      var box = $("facets"), focus = document.activeElement && document.activeElement.dataset.facet;
      box.textContent = "";
      facets.forEach(function (f) {
        var counts = {}, labels = {};
        filtered(f.keys).forEach(function (r) {
          f.values(r).forEach(function (v) { counts[v] = (counts[v] || 0) + 1; labels[v] = f.label ? f.label(r) : v; });
        });
        var on = f.keys.length === 2 ? ($("from").value === $("to").value ? $("from").value : "") : $(f.keys[0]).value;
        var values = Object.keys(counts).sort(function (a, b) {
          return f.newest ? b.localeCompare(a) : counts[b] - counts[a] || labels[a].localeCompare(labels[b], "en");
        });
        if (!values.length) return;
        var top = values.slice(0, 6);
        if (on && counts[on] && top.indexOf(on) === -1) top.push(on);
        var h = document.createElement("h2");
        h.textContent = f.name;
        var ul = document.createElement("ul");
        top.forEach(function (v) {
          var li = document.createElement("li"), b = document.createElement("button");
          b.type = "button";
          b.dataset.facet = f.name + "/" + v;
          b.setAttribute("aria-pressed", String(v === on));
          [counts[v], labels[v]].forEach(function (x) {
            var s = document.createElement("span");
            s.textContent = x;
            b.appendChild(s);
          });
          b.addEventListener("click", function () {
            f.keys.forEach(function (k) { $(k).value = v === on ? "" : v; });
            update();
          });
          li.appendChild(b);
          ul.appendChild(li);
          if (b.dataset.facet === focus) setTimeout(function () { b.focus(); }, 0);
        });
        box.appendChild(h);
        box.appendChild(ul);
      });
      box.hidden = !box.children.length;
      $("main").classList.toggle("with-facets", !box.hidden);
    }

    function draw() {
      per = Number($("per").value) || 25;
      found = filtered([]).sort(sorts[$("sort").value] || sorts[""]);
      var pages = Math.max(1, Math.ceil(found.length / per));
      page = Math.min(Math.max(1, page), pages);
      var start = (page - 1) * per, shown = found.slice(start, start + per);
      all.forEach(function (r) { r.el.hidden = true; });
      shown.forEach(function (r) { r.el.hidden = false; list.appendChild(r.el); });

      $("count").textContent = found.length ? (start + 1) + "\u2013" + (start + shown.length) + " of " + found.length : "0 results";
      $("none").hidden = found.length > 0 || !all.length;
      $("more").hidden = page >= pages;
      document.querySelectorAll("[data-many]").forEach(function (el) { el.hidden = all.length <= 25; });
      document.querySelectorAll(".pager [data-step]").forEach(function (b) {
        b.disabled = b.dataset.step === "1" ? page >= pages : page <= 1;
      });
      $("clear").disabled = names.every(function (n) { return !$(n).value.trim(); });
      $("export-count").textContent = found.length === 1 ? "1 report in these results" : found.length + " reports in these results";
      document.querySelectorAll("[data-export]").forEach(function (b) { b.disabled = !found.length; });
      drawFacets();

      // Keep the search in the address so that it can be shared
      var p = new URLSearchParams();
      names.concat("sort", "per").forEach(function (n) { if ($(n).value.trim()) p.set(n, $(n).value.trim()); });
      if (page > 1) p.set("page", page);
      var query = p.toString() ? "?" + p : "";
      try { history.replaceState(null, "", location.pathname + query); } catch (e) { /* opened from disk */ }
      try { sessionStorage.setItem("search", query); } catch (e) { /* storage is off */ }
    }
    function update() { page = 1; draw(); }

    var given = new URLSearchParams(location.search);
    names.concat("sort", "per").forEach(function (n) {
      if (given.has(n)) $(n).value = given.get(n);
      if ($(n).selectedIndex === -1) $(n).value = "";
    });
    page = parseInt(given.get("page"), 10) || 1;

    ["filters", "search"].forEach(function (f) {
      $(f).addEventListener("input", update);
      $(f).addEventListener("submit", function (e) { e.preventDefault(); update(); });
    });
    ["sort", "per"].forEach(function (n) { $(n).addEventListener("change", update); });
    $("clear").addEventListener("click", function () {
      names.forEach(function (n) { $(n).value = ""; });
      update();
      $("q").focus();
    });
    $("toggle").addEventListener("click", function () {
      this.setAttribute("aria-expanded", String($("filters").classList.toggle("open")));
    });
    document.querySelectorAll("[data-step]").forEach(function (b) {
      b.addEventListener("click", function () {
        page += Number(b.dataset.step);
        draw();
        list.scrollIntoView();
      });
    });

    // Export: every report that matches, not only the ones on this page
    var menu = $("export");
    document.addEventListener("click", function (e) { if (!menu.contains(e.target)) menu.open = false; });
    menu.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && menu.open) { menu.open = false; menu.querySelector("summary").focus(); }
    });
    document.querySelectorAll("[data-export]").forEach(function (b) {
      b.addEventListener("click", function () {
        var kind = b.dataset.export;
        if (kind === "csv") save("tsa-reports.csv", "text/csv", csv(found));
        else save("tsa-reports." + kind, "text/plain", found.map(function (r) { return r[kind]; }).join("\n\n") + "\n");
        menu.open = false;
      });
    });

    draw();
  }

  function csv(reports) {
    var columns = [["Report number", "number"], ["Other number", "label"], ["Title", "title"], ["Original title", "original"],
      ["Authors", "authors"], ["Published", "date"], ["Last revised", "revised"], ["Version", "version"],
      ["Product", "productName"], ["Keywords", "keywords"], ["Language", "languageName"], ["Status", "status"],
      ["Terms of use", "license"], ["DOI", "doi"], ["Page", "url"], ["PDF", "pdf"], ["Abstract", "abstract"]];
    var cell = function (v) { return '"' + String(Array.isArray(v) ? v.join("; ") : v).replace(/"/g, '""') + '"'; };
    var lines = [columns.map(function (c) { return cell(c[0]); })].concat(reports.map(function (r) {
      return columns.map(function (c) { return cell(r[c[1]]); });
    }));
    // The mark at the start makes Excel read the file as UTF-8
    return "\ufeff" + lines.map(function (l) { return l.join(","); }).join("\r\n") + "\r\n";
  }

  function save(name, type, text) {
    var a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([text], { type: type + ";charset=utf-8" }));
    a.download = name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
  }

  // On a report page, "Reports" leads back to the search it was opened from
  function back() {
    var link = $("back");
    try { if (link) link.href += sessionStorage.getItem("search") || ""; } catch (e) { /* storage is off */ }
  }

  function copyButtons() {
    document.querySelectorAll("[data-copy]").forEach(function (button) {
      var label = button.textContent;
      if (!navigator.clipboard) { button.hidden = true; return; }
      button.addEventListener("click", function () {
        navigator.clipboard.writeText($(button.dataset.copy).textContent).then(function () {
          button.textContent = "Copied";
        }, function () {
          button.textContent = "Could not copy";
        }).then(function () { setTimeout(function () { button.textContent = label; }, 2000); });
      });
    });
  }
})();
