#!/usr/bin/env python3
"""Builds the public site in _site/ from the records (reports/*/report.toml) and PDFs.

    python3 build.py             for publishing: only reports with publish = true
    python3 build.py --preview   for checking: includes drafts, and opens from disk

Needs Python 3.11 or later and nothing else.
The site is in English. Messages for the maintainers are in Japanese.
"""
import datetime
import html
import json
import os
import pathlib
import re
import shutil
import sys

if sys.version_info < (3, 11):
    sys.exit("Python 3.11以上で実行してください。")
import tomllib

ROOT = pathlib.Path(__file__).resolve().parent
OUT = ROOT / "_site"
TODO = re.compile(r"\[TODO: [^\]]*\]")
MONTHS = ["January", "February", "March", "April", "May", "June",
          "July", "August", "September", "October", "November", "December"]
LANGUAGES = {"ja": "Japanese", "en": "English"}
FIELDS = {"publish", "title", "title_original", "abstract", "product", "label", "keywords", "language",
          "license", "doi", "withdrawn", "authors", "versions"}


# ---------- Reading and checking the records ----------

class Problems(list):
    def add(self, where, text):
        self.append(f"{where}：{text}")


def load(path, problems):
    try:
        return tomllib.loads(path.read_text(encoding="utf-8-sig"))
    except tomllib.TOMLDecodeError as e:
        problems.add(path.relative_to(ROOT), f"書き方に誤りがあります。引用符やかっこの閉じ忘れを確かめてください（{e}）")
    except UnicodeDecodeError:
        problems.add(path.relative_to(ROOT), "文字コードをUTF-8にして保存し直してください")
    return None


def has_todo(value):
    return bool(TODO.search(json.dumps(value, ensure_ascii=False, default=str)))


def read_report(folder, site, products, problems, preview):
    where = f"reports/{folder.name}"
    if not re.fullmatch(re.escape(site["number_prefix"]) + r"\d{3,}", folder.name):
        problems.add(where, f"フォルダ名を {site['number_prefix']}001 の形にしてください")
        return None
    path = folder / "report.toml"
    if not path.is_file():
        problems.add(where, "report.toml がありません")
        return None
    r = load(path, problems)
    if r is None:
        return None

    found, notes = Problems(), []
    if not isinstance(r.get("publish"), bool):
        found.add(where, "publish は true か false にしてください")
    for key in sorted(set(r) - FIELDS):
        found.add(where, f"知らない項目「{key}」があります。つづりを確かめてください")
    for key in ("title", "title_original", "abstract", "product", "label", "language", "license", "doi", "withdrawn"):
        r[key] = r.get(key, "")
        if not isinstance(r[key], str):
            found.add(where, f"{key} は \" \" で囲んだ文にしてください")
            r[key] = str(r[key])
        r[key] = r[key].strip()
    for key in ("title", "abstract"):
        if not r[key]:
            found.add(where, f"{key} が空です")
    if r["product"] not in products:
        found.add(where, f"product「{r['product']}」が products.toml にありません")
    if r["language"] not in LANGUAGES:
        found.add(where, "language は ja か en にしてください")
    if r["doi"] and not re.fullmatch(r"10\.\d{4,9}/\S+", r["doi"]):
        found.add(where, "doi は「10.」から始まる形だけを書いてください")
    if not isinstance(r.get("keywords", []), list) or not all(isinstance(k, str) for k in r.get("keywords", [])):
        found.add(where, "keywords は [\"語1\", \"語2\"] の形にしてください")
        r["keywords"] = []
    r["keywords"] = [k.strip() for k in r.get("keywords", []) if k.strip()]

    authors = r.get("authors")
    if not isinstance(authors, list) or not authors or not all(isinstance(a, dict) and a.get("name") for a in authors):
        found.add(where, "[[authors]] に name を書いてください")
        r["authors"] = [{"name": "Unknown"}]

    versions = r.get("versions")
    if not isinstance(versions, list) or not versions or not all(isinstance(v, dict) for v in versions):
        found.add(where, "[[versions]] がありません")
        problems.extend(found)
        return None
    last_date = ""
    for i, v in enumerate(versions, 1):
        name = f"{where} 第{i}版"
        if v.get("version") != i:
            found.add(name, f"version は上から順に 1、2、3 としてください（{i} のはずです）")
        v["version"] = i
        v["date"] = str(v.get("date", ""))
        if not TODO.search(v["date"]):
            try:
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v["date"]):
                    raise ValueError
                datetime.date.fromisoformat(v["date"])
                if v["date"] < last_date:
                    found.add(name, "日付が前の版より古くなっています")
                last_date = v["date"]
            except ValueError:
                found.add(name, "date は 2027-01-15 の形にしてください")
        v["note"] = str(v.get("note", "")).strip()
        file = str(v.get("file", ""))
        v["source"] = None
        if not file:
            pass  # shown as "not available yet"
        elif not re.fullmatch(r"[^/\\]+\.pdf", file):
            found.add(name, "file には同じフォルダのPDFの名前を書いてください")
        elif file not in os.listdir(folder):
            if r.get("publish") and not r["withdrawn"]:
                found.add(name, f"{file} が見つかりません。大文字と小文字も合わせてください")
            elif not r["withdrawn"]:
                notes.append(f"{where}：{file} はまだありません")
        elif (folder / file).read_bytes()[:5] != b"%PDF-":
            found.add(name, f"{file} はPDFではないようです")
        else:
            v["source"] = folder / file
    listed = {str(v.get("file")) for v in versions} | {"report.toml", ".DS_Store"}
    for extra in sorted(set(os.listdir(folder)) - listed):
        if extra.endswith(".pdf"):  # uploaded before its record is updated: not on the site yet
            notes.append(f"{where}：{extra} は記録にないので、サイトには載りません。載せるには versions に書いてください")
            continue
        found.add(where, f"記録にないファイル「{extra}」があります。消すか、versions に書いてください")
    if r.get("publish") and has_todo({k: v for k, v in r.items() if k != "versions"} | {"d": [v["date"] + v["note"] for v in versions]}):
        found.add(where, "[TODO: …] が残ったまま publish = true になっています")

    problems.extend(found)
    r["number"], r["notes"] = folder.name, notes
    r["license_url"] = "" if r["license"] else site["reports"].get("license_url", "")
    r["license"] = r["license"] or site["reports"]["license"]
    r["draft"] = not r.get("publish")
    r["first"], r["latest"] = versions[0], versions[-1]
    r["year"] = r["first"]["date"][:4] if not TODO.search(r["first"]["date"]) else ""
    r["available"] = bool(r["latest"]["source"]) and not r["withdrawn"]
    return r


# ---------- Text helpers ----------

def e(value):
    return html.escape(str(value), quote=True)


def t(value):
    """For body text. Marks items that still need to be written."""
    return TODO.sub(lambda m: f'<span class="todo">{m[0]}</span>', e(value))


def linked(text, url):
    return f'<a href="{e(url)}" rel="license">{t(text)}</a>' if url else t(text)


def day(value):
    if TODO.search(value):
        return value
    d = datetime.date.fromisoformat(value)
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def count(n):
    return f"{n} report" + ("" if n == 1 else "s")


def bib_text(value):
    """Escapes the characters that LaTeX treats as commands."""
    return re.sub(r"([&%$#_])", r"\\\1", value)


def author_names(r):
    return ", ".join(a["name"] for a in r["authors"])


def ris_name(name):
    """"Hikaru Kurokawa" becomes "Kurokawa, Hikaru", the form reference managers read."""
    given, _, family = name.rpartition(" ")
    return f"{family}, {given}" if given else family


def size(path):
    n = path.stat().st_size
    return f"{n / 1_000_000:.1f} MB" if n >= 1_000_000 else f"{max(1, round(n / 1000))} KB"


def flow(text):
    """Joins lines: with a space next to Latin text, without one between Japanese characters."""
    text = re.sub(r"[ \t]*\n[ \t]*", "\n", text.strip())
    return re.sub(r"(.?)\n+(?=(.?))", lambda m: m[1] + (" " if m[1].isascii() and m[2].isascii() else ""), text)


def paragraphs(text):
    return "\n".join(f"<p>{t(flow(p))}</p>" for p in re.split(r"\n\s*\n", text) if p.strip())


def json_script(data, attrs='type="application/ld+json"', indent=2):
    text = json.dumps(data, ensure_ascii=False, indent=indent).replace("<", "\\u003c")
    return f"<script {attrs}>\n{text}\n</script>"


class Site:
    def __init__(self, config, products, reports, preview):
        self.c, self.products, self.reports, self.preview = config, products, reports, preview
        self.url = (os.environ.get("SITE_URL") or config["url"]).rstrip("/") + "/"
        self.org = {"@type": "Organization", "name": config["team"]["name_full"],
                    "alternateName": config["team"]["name"], "url": config["team"]["url"]}

    def link(self, path, depth):
        """A link inside the site. Previews name index.html so that pages open from disk."""
        base, hash_, query = path, "", ""
        if "?" in base:
            base, query = base.split("?", 1)
            query = "?" + query
        if self.preview and (base == "" or base.endswith("/")):
            base += "index.html"
        return e(("../" * depth + base or "./") + query + hash_)

    def pdf_name(self, r, v=None):
        return f"{r['number']}_v{v['version']}.pdf" if v else f"{r['number']}.pdf"

    def page(self, title, description, body, depth, path, here="", head=""):
        nav = [("", "Reports"), ("about/", "About")]
        items = "\n".join(
            f'      <li><a href="{self.link(p, depth)}"{current}>{n}</a></li>'
            for p, n in nav for current in [' aria-current="page"' if p == here else ""])
        bar = ('<p class="draft-bar" role="note">Preview. Items marked in yellow still need to be written.</p>\n'
               if self.preview and 'class="todo"' in body else "")
        full = title if title == self.c["name"] else f"{title} | {self.c['name']}"
        robots = '  <meta name="robots" content="noindex">\n' if self.preview else ""
        return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{e(full)}</title>
  <meta name="description" content="{e(description)}">
{robots}  <link rel="canonical" href="{e(self.url + path)}">
  <meta property="og:type" content="website">
  <meta property="og:site_name" content="{e(self.c['name'])}">
  <meta property="og:title" content="{e(title)}">
  <meta property="og:description" content="{e(description)}">
  <meta property="og:url" content="{e(self.url + path)}">
  <link rel="icon" href="{self.link('assets/icon.png', depth)}" type="image/png">
  <link rel="alternate" href="{self.link('feed.xml', depth)}" type="application/atom+xml" title="New reports">
  <link rel="stylesheet" href="{self.link('assets/style.css', depth)}">
  <script>document.documentElement.className = "js";</script>
  <script src="{self.link('assets/site.js', depth)}" defer></script>
{head}</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="top">
  <a class="brand" href="{self.link('', depth)}"><img src="{self.link('assets/tsa-logo.png', depth)}" width="112" height="16" alt="TSA"><span>{e(self.c['name'])}</span></a>
  <form class="search js-only" id="search" role="search" action="{self.link('', depth)}">
    <label class="hidden-label" for="q">Search all fields</label>
    <input id="q" name="q" type="search" autocomplete="off" placeholder="Search all fields">
    <button type="submit">Search</button>
  </form>
  <nav aria-label="Pages"><ul>
{items}
      <li><a href="{e(self.c['team']['url'])}">GitHub</a></li>
  </ul></nav>
</header>
{bar}
{body}

<footer class="foot">
  <p>{t(self.c['description'])}</p>
  <p><a href="{self.link('about/', depth)}">About and terms of use</a></p>
</footer>
</body>
</html>
"""

    # ---------- Catalogue ----------

    def index(self):
        def options(values, label=lambda v: v):
            return "".join(f'<option value="{e(v)}">{e(label(v))}</option>' for v in values)
        def select(name, text, values, label=lambda v: v, every="All"):
            return (f'<label for="{name}">{text}</label>\n'
                    f'      <select id="{name}" name="{name}"><option value="">{every}</option>{options(values, label)}</select>')
        rs = self.reports
        products = [k for k in self.products if any(r["product"] == k for r in rs)]
        years = sorted({r["year"] for r in rs if r["year"]})
        authors = sorted({a["name"] for r in rs for a in r["authors"]})
        languages = [k for k in LANGUAGES if any(r["language"] == k for r in rs)]
        words = sorted({k for r in rs for k in r["keywords"] if not TODO.search(k)}, key=str.lower)
        rows = "\n".join(self.row(r) for r in rs)
        empty = "" if rs else '<p class="none">No reports have been published yet.</p>'
        body = f"""<main id="main" class="browse">
  <h1 class="hidden-label">{e(self.c['name'])}</h1>
  <form class="filters js-only" id="filters" aria-labelledby="h-filters">
    <h2 id="h-filters">Filter results</h2>
    <div class="field"><label for="title">Title</label>
      <input id="title" name="title" type="text" autocomplete="off"></div>
    <div class="field">{select('author', 'Author', authors)}</div>
    <div class="field">{select('product', 'Product', products, lambda k: self.products[k]['name'])}</div>
    <fieldset class="field"><legend>Published</legend>
      <div class="range"><label class="hidden-label" for="from">From year</label><select id="from" name="from"><option value="">From</option>{options(years)}</select>
      <span aria-hidden="true">to</span>
      <label class="hidden-label" for="to">To year</label><select id="to" name="to"><option value="">To</option>{options(years)}</select></div></fieldset>
    <div class="field">{select('keyword', 'Keyword', words)}</div>
    <div class="field">{select('language', 'Language of the report', languages, LANGUAGES.get)}</div>
  </form>

  <section class="results" aria-label="Results">
    <div class="bar js-only">
      <button type="button" id="toggle" aria-expanded="false" aria-controls="filters">Filters</button>
      <button type="button" id="clear" disabled>Clear filters</button>
      <details class="menu" id="export"><summary>Export</summary>
        <div><p id="export-count"></p>
          <button type="button" data-export="csv">CSV (spreadsheet)</button>
          <button type="button" data-export="bib">BibTeX</button>
          <button type="button" data-export="ris">RIS (Zotero, EndNote)</button></div></details>
      <span class="gap"></span>
      <label class="inline">Sort by <select id="sort"><option value="">Newest first</option><option value="old">Oldest first</option><option value="number">Report number</option><option value="title">Title</option></select></label>
      <label class="inline" data-many>Items per page <select id="per"><option value="">25</option><option>50</option><option>100</option></select></label>
      <p class="count" id="count" role="status">{len(rs)}</p>
      <span class="pager" data-many><button type="button" data-step="-1" aria-label="Previous page">&#8249;</button><button type="button" data-step="1" aria-label="Next page">&#8250;</button></span>
    </div>
    <ol class="rows" id="rows">
{rows}
    </ol>
    {empty}<p class="none" id="none" hidden>No reports match. Try fewer words or clear a filter.</p>
    <p class="more" id="more" hidden><button type="button" data-step="1">Next page</button></p>
  </section>

  <aside class="facets js-only" id="facets" aria-label="Counts by field" hidden></aside>
</main>
{json_script([self.data(r) for r in rs], 'type="application/json" id="data"', None)}"""
        head = json_script({"@context": "https://schema.org", "@type": "WebSite", "name": self.c["name"],
                            "inLanguage": "en", "url": self.url, "publisher": self.org}) + "\n"
        return self.page(self.c["name"], self.c["description"], body, 0, "", here="", head=head)

    def data(self, r):
        """What site.js needs to filter, count and export one report."""
        page_url = self.url + r["number"] + "/"
        return {"number": r["number"], "label": r["label"], "title": r["title"], "original": r["title_original"],
                "authors": [a["name"] for a in r["authors"]], "date": r["first"]["date"], "revised": r["latest"]["date"],
                "version": r["latest"]["version"], "year": r["year"], "product": r["product"],
                "productName": self.products[r["product"]]["name"],
                "keywords": [k for k in r["keywords"] if not TODO.search(k)],
                "language": r["language"], "languageName": LANGUAGES.get(r["language"], ""), "license": r["license"],
                "doi": r["doi"], "status": self.state(r), "url": page_url,
                "pdf": page_url + self.pdf_name(r) if r["available"] else "", "abstract": flow(r["abstract"]),
                "bib": self.cite(r)[1], "ris": self.ris(r)}

    def state(self, r):
        return "Withdrawn" if r["withdrawn"] else "Draft" if r["draft"] else ""

    def row(self, r):
        state = self.state(r)
        tag = f' <span class="state">{state}</span>' if state else ""
        label = f' ({e(r["label"])})' if r["label"] else ""
        path = r["number"] + "/"
        if r["available"]:
            file = (f'<a href="{e(path + self.pdf_name(r))}" aria-label="PDF of {e(r["number"])}">PDF</a> '
                    f'<span>{size(r["latest"]["source"])}</span>')
        else:
            file = "<span>Withdrawn</span>" if r["withdrawn"] else "<span>PDF not available yet</span>"
        return f"""      <li class="row" data-number="{e(r['number'])}">
        <div class="row-main">
          <h2><a href="{self.link(path, 0)}">{t(r['title'])}</a>{tag}</h2>
          <ul class="row-meta"><li class="no">{e(r['number'])}{label}</li><li>{e(author_names(r))}</li><li>{t(day(r['first']['date']))}</li><li>{e(self.products[r['product']]['name'])}</li><li>Language: {LANGUAGES.get(r['language'], '')}</li></ul>
          <p class="row-text">{t(flow(r['abstract']))}</p>
        </div>
        <p class="row-file">{file}</p>
      </li>"""

    # ---------- One report ----------

    def cite(self, r):
        v = r["latest"]
        where = f"https://doi.org/{r['doi']}" if r["doi"] else self.url + r["number"] + "/"
        year = v["date"][:4] if r["year"] else "[TODO: year]"
        language = LANGUAGES.get(r["language"], "")
        inside = "" if r["language"] == "en" else f" (in {language})"
        text = (f"{author_names(r)} ({year}). {r['title']}{inside}. Technical Report {r['number']}, "
                f"Version {v['version']}. {self.c['team']['name_full']}. {where}")
        names = " and ".join("{" + a["name"] + "}" if " and " in a["name"] else a["name"] for a in r["authors"])
        lines = [("author", bib_text(names)), ("title", "{" + bib_text(r["title"]) + "}"),
                 ("institution", bib_text(self.c["team"]["name_full"])),
                 ("type", "Technical Report"), ("number", r["number"]), ("year", year),
                 ("note", f"Version {v['version']}{inside}"), ("language", language.lower()),
                 ("doi", r["doi"]), ("url", self.url + r["number"] + "/")]
        bib = "@techreport{" + r["number"] + ",\n" + ",\n".join(f"  {k} = {{{x}}}" for k, x in lines if x) + "\n}"
        return text, bib

    def ris(self, r):
        v = r["latest"]
        lines = [("TY", "RPRT"), *(("AU", ris_name(a["name"])) for a in r["authors"]), ("TI", r["title"]),
                 ("PY", v["date"][:4] if r["year"] else ""), ("DA", v["date"].replace("-", "/") if r["year"] else ""),
                 ("PB", self.c["team"]["name_full"]), ("SN", r["number"]), ("ET", str(v["version"])), ("M3", "Technical Report"),
                 *(("KW", k) for k in r["keywords"]), ("LA", LANGUAGES.get(r["language"], "")), ("AB", flow(r["abstract"])),
                 ("DO", r["doi"]), ("UR", self.url + r["number"] + "/")]
        return "\n".join(f"{k}  - {x}" for k, x in lines if x) + "\nER  - "

    def report(self, r):
        product = self.products[r["product"]]
        link = lambda p: self.link(p, 1)
        cite, bib = self.cite(r)
        page_url = self.url + r["number"] + "/"
        latest = r["latest"]

        n = r["number"]
        if r["withdrawn"]:
            action = f'<p class="notice"><strong>This report has been withdrawn.</strong> {t(r["withdrawn"])}</p>'
        elif r["available"]:
            action = (f'<p><a class="button" href="{self.pdf_name(r)}">Open PDF</a></p>'
                      f'<p class="small">Version {latest["version"]}, {size(latest["source"])}, in {LANGUAGES.get(r["language"], "")}</p>')
        else:
            action = '<p class="notice">The PDF is not available yet.</p>'

        rows = [("Report number", e(n))]
        if r["label"]:
            rows.append(("Other number", e(r["label"])))
        if r["title_original"]:
            rows.append(("Original title", f'<span lang="{e(r["language"])}">{t(r["title_original"])}</span>'))
        rows.append(("Authors" if len(r["authors"]) > 1 else "Author", "<br>".join(e(a["name"]) + (f", {e(a['affiliation'])}" if a.get("affiliation") else "") for a in r["authors"])))
        rows.append(("Published", t(day(r["first"]["date"]))))
        if len(r["versions"]) > 1:
            rows.append(("Last revised", t(day(latest["date"]))))
        rows.append(("Product", f'<a href="{link("?product=" + r["product"])}">{e(product["name"])}</a>'))
        if r["keywords"]:
            rows.append(("Keywords", ", ".join(
                t(k) if TODO.search(k) else f'<a href="{link("?keyword=" + _quote(k))}">{e(k)}</a>' for k in r["keywords"])))
        rows.append(("Language", LANGUAGES.get(r["language"], "")))
        if r["doi"]:
            rows.append(("DOI", f'<a href="https://doi.org/{e(r["doi"])}">{e(r["doi"])}</a>'))
        rows.append(("Terms of use", linked(r["license"], r["license_url"])))
        meta = "\n".join(f"    <div><dt>{k}</dt><dd>{v}</dd></div>" for k, v in rows)

        history = []
        for v in reversed(r["versions"]):
            has = v["source"] and not r["withdrawn"]
            pdf = f'<a href="{self.pdf_name(r, v)}">PDF ({size(v["source"])})</a>' if has else "Withdrawn" if r["withdrawn"] else "Not available yet"
            history.append(f"      <tr><th scope=\"row\">{v['version']}</th><td>{t(day(v['date']))}</td><td>{t(v['note'])}</td><td>{pdf}</td></tr>")

        related = [x for x in self.reports if x["product"] == r["product"] and x is not r][:5]
        more = "\n".join(f'      <li><a href="{link(x["number"] + "/")}">{t(x["title"])}</a> <span>{e(x["number"])}</span></li>' for x in related)
        more = f"""
  <section aria-labelledby="h-more"><h2 id="h-more">More reports on {e(product['name'])}</h2>
  <ul class="related">
{more}
  </ul></section>""" if related else ""

        state = f' <span class="state">{self.state(r)}</span>' if self.state(r) else ""
        body = f"""<nav class="crumb" aria-label="Breadcrumb"><a href="{link('')}" id="back">Reports</a> <span aria-hidden="true">/</span> {e(n)}</nav>
<main id="main" class="record">
  <header class="record-head">
    <h1>{t(r['title'])}{state}</h1>
    <ul class="row-meta"><li class="no">{e(n)}{f" ({e(r['label'])})" if r['label'] else ''}</li><li>{e(author_names(r))}</li><li>{t(day(r['first']['date']))}</li><li>Language: {LANGUAGES.get(r['language'], '')}</li></ul>
  </header>

  <aside class="record-side">
    <section aria-labelledby="h-file"><h2 id="h-file">Document</h2>
    {action}</section>
    <section aria-labelledby="h-export"><h2 id="h-export">Export citation</h2>
    <p class="links"><a href="{e(n)}.bib" download>BibTeX</a> <a href="{e(n)}.ris" download>RIS (Zotero, EndNote)</a></p></section>
  </aside>

  <div class="record-body">
  <section aria-labelledby="h-abstract"><h2 id="h-abstract">Abstract</h2>
  <div class="text">{paragraphs(r['abstract'])}</div></section>

  <section aria-labelledby="h-meta"><h2 id="h-meta">Details</h2>
  <dl class="meta">
{meta}
  </dl></section>

  <section aria-labelledby="h-versions"><h2 id="h-versions">Versions</h2>
  <table>
    <thead><tr><th scope="col">Version</th><th scope="col">Date</th><th scope="col">Changes</th><th scope="col">File</th></tr></thead>
    <tbody>
{chr(10).join(history)}
    </tbody>
  </table></section>

  <section aria-labelledby="h-cite"><h2 id="h-cite">Citation</h2>
  <p class="cite" id="cite-text">{t(cite)}</p>
  <p class="links js-only"><button type="button" data-copy="cite-text">Copy citation</button> <button type="button" data-copy="cite-bib">Copy BibTeX</button></p>
  <pre id="cite-bib" hidden>{e(bib)}</pre></section>

  <section aria-labelledby="h-product"><h2 id="h-product">About {e(product['name'])}</h2>
  <p class="text">{t(product['about'])} <a href="{e(product['url'])}">{e(product['name'])} website</a></p></section>{more}
  </div>
</main>"""
        summary = flow(r["abstract"])
        summary = summary if len(summary) <= 200 else summary[:199].rsplit(" ", 1)[0] + "…"
        return self.page(r["title"], summary, body, 1, r["number"] + "/", here="-", head=self.report_head(r, page_url))

    def report_head(self, r, page_url):
        """Bibliographic data for search engines and reference managers."""
        if r["draft"]:
            return ""
        tags = [("citation_title", r["title"])]
        tags += [("citation_author", a["name"]) for a in r["authors"]]
        tags += [("citation_publication_date", r["first"]["date"].replace("-", "/")),
                 ("citation_technical_report_institution", self.c["team"]["name_full"]),
                 ("citation_technical_report_number", r["number"]),
                 ("citation_language", r["language"]),
                 ("citation_abstract_html_url", page_url)]
        if r["available"]:
            tags.append(("citation_pdf_url", page_url + self.pdf_name(r)))
        if r["doi"]:
            tags.append(("citation_doi", r["doi"]))
        tags += [("citation_keywords", k) for k in r["keywords"]]
        tags += [("DC.title", r["title"]), ("DC.identifier", r["number"]), ("DC.date", r["first"]["date"]),
                 ("DC.publisher", self.c["team"]["name_full"]), ("DC.language", r["language"])]
        tags += [("DC.creator", a["name"]) for a in r["authors"]]
        return "".join(f'  <meta name="{k}" content="{e(v)}">\n' for k, v in tags) + json_script(self.record(r, True)) + "\n"

    def record(self, r, context=False):
        page_url = self.url + r["number"] + "/"
        product = self.products[r["product"]]
        d = {"@context": "https://schema.org"} if context else {}
        d |= {"@type": "Report", "@id": page_url, "url": page_url, "reportNumber": r["number"], "name": r["title"],
              "abstract": flow(r["abstract"]), "inLanguage": r["language"],
              "author": [{"@type": "Person", "name": a["name"]} for a in r["authors"]],
              "publisher": self.org, "datePublished": r["first"]["date"], "dateModified": r["latest"]["date"],
              "version": str(r["latest"]["version"]), "keywords": r["keywords"], "license": r["license_url"] or r["license"],
              "isAccessibleForFree": True,
              "about": {"@type": "Thing", "name": product["name"], "url": product["url"]}}
        if r["title_original"] or r["label"]:
            d["alternateName"] = [x for x in (r["title_original"], r["label"]) if x]
        if r["doi"]:
            d["sameAs"] = "https://doi.org/" + r["doi"]
        if r["available"]:
            d["encoding"] = {"@type": "MediaObject", "encodingFormat": "application/pdf", "contentUrl": page_url + self.pdf_name(r)}
        if r["withdrawn"]:
            d["creativeWorkStatus"] = "Withdrawn: " + r["withdrawn"]
        return d

    # ---------- Other pages ----------

    def about(self):
        team = self.c["team"]
        used = [k for k in self.products if any(r["product"] == k for r in self.reports)] or list(self.products)
        products = "\n".join(
            f'    <div><dt><a href="{self.link("?product=" + k, 1)}">{e(self.products[k]["name"])}</a></dt>'
            f'<dd>{e(self.products[k]["name_full"]) + "<br>" if self.products[k].get("name_full") else ""}{t(self.products[k]["about"])}</dd></div>' for k in used)
        prefix = self.c["number_prefix"]
        contact = team["contact"]
        contact = (f'<a href="{e(contact)}">{e(contact.removeprefix("https://"))}</a>' if contact.startswith("https://") else t(contact))
        body = f"""<main id="main" class="plain">
  <h1>About</h1>
  <p>These reports explain the theory and methods actually used in our products. They are written for people who use the products or are considering them, and they assume expert knowledge. Every report is free to read.</p>
  <p>The pages of this site are in English. Each report shows the language it is written in.</p>

<section aria-labelledby="h-team"><h2 id="h-team">Team</h2>
  <p>{t(team['about'])}</p>
  <p>Contact: {contact}</p></section>

<section aria-labelledby="h-products"><h2 id="h-products">Products</h2>
  <dl class="meta">
{products}
  </dl></section>

<section aria-labelledby="h-number"><h2 id="h-number">Report numbers and addresses</h2>
  <p>Reports are numbered in order from <span class="number">{e(prefix)}001</span>. A report keeps its number and address, and numbers are never reused.</p>
  <p>A revised report keeps its number and gets a new version. Earlier versions stay available. If a report is withdrawn, its page stays and gives the reason.</p></section>

<section aria-labelledby="h-license"><h2 id="h-license">Terms of use</h2>
  <p>Reports: {linked(self.c['reports']['license'], self.c['reports'].get('license_url', ''))}. If a report's own page gives different terms, those apply.</p>
  <p>{t(self.c['reports'].get('license_scope', ''))}</p></section>

<section aria-labelledby="h-data"><h2 id="h-data">Data</h2>
  <p>Details of every report are available as <a href="{self.link('reports.json', 1)}">JSON</a>, and new reports as an <a href="{self.link('feed.xml', 1)}">Atom feed</a>.</p>
  <p>This site uses no analytics or advertising.</p></section>
</main>"""
        return self.page("About", f"Who runs {self.c['name']}, how reports are numbered, and the terms of use.", body, 1, "about/", here="about/")

    def not_found(self):
        prefix = self.c["number_prefix"]
        base = "/" + "/".join(self.url.split("/")[3:])
        css = (ROOT / "assets/style.css").read_text(encoding="utf-8")
        return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="robots" content="noindex">
  <title>Page not found | {e(self.c['name'])}</title>
  <style>{css}</style>
  <script>
    // Sends report numbers typed in lower case to the right page
    (function () {{
      var m = location.pathname.match(/\\/({re.escape(prefix).replace(chr(92) + '-', '-')}\\d+)\\/?$/i);
      if (m && m[1] !== m[1].toUpperCase()) location.replace({json.dumps(base)} + m[1].toUpperCase() + "/");
    }})();
  </script>
</head>
<body>
<header class="top"><a class="brand" href="{e(base)}"><img src="{e(base)}assets/tsa-logo.png" width="112" height="16" alt="TSA"><span>{e(self.c['name'])}</span></a></header>
<main class="plain">
  <h1>Page not found</h1>
  <p>Please check the address or the report number. Numbers look like <span class="number">{e(prefix)}001</span>.</p>
  <p><a href="{e(base)}">Browse all reports</a></p>
</main>
</body>
</html>
"""

    def feed(self):
        items = sorted((r for r in self.reports if not r["draft"]), key=lambda r: (r["latest"]["date"], r["number"]), reverse=True)[:50]
        updated = items[0]["latest"]["date"] if items else "2026-01-01"
        entries = "".join(f"""  <entry>
    <id>{e(self.url + r['number'])}/</id>
    <title>{e(r['number'] + ' ' + r['title'])}</title>
    <link href="{e(self.url + r['number'])}/"/>
    <published>{r['first']['date']}T00:00:00+09:00</published>
    <updated>{r['latest']['date']}T00:00:00+09:00</updated>
{''.join(f'    <author><name>{e(a["name"])}</name></author>{chr(10)}' for a in r['authors'])}    <summary>{e(flow(r['abstract']))}</summary>
  </entry>
""" for r in items)
        return f"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xml:lang="en">
  <id>{e(self.url)}</id>
  <title>{e(self.c['name'])}</title>
  <link href="{e(self.url)}"/>
  <link rel="self" href="{e(self.url)}feed.xml"/>
  <author><name>{e(self.c['team']['name_full'])}</name></author>
  <updated>{updated}T00:00:00+09:00</updated>
{entries}</feed>
"""

    def sitemap(self):
        urls = "".join(f"  <url><loc>{e(self.url + r['number'])}/</loc><lastmod>{r['latest']['date']}</lastmod></url>\n"
                       for r in self.reports if not r["draft"])
        return ('<?xml version="1.0" encoding="utf-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                f"  <url><loc>{e(self.url)}</loc></url>\n  <url><loc>{e(self.url)}about/</loc></url>\n{urls}</urlset>\n")

    def write(self):
        files = {"index.html": self.index(), "about/index.html": self.about(), "404.html": self.not_found(),
                 "feed.xml": self.feed(), "sitemap.xml": self.sitemap(),
                 "reports.json": json.dumps([self.record(r) for r in self.reports if not r["draft"]], ensure_ascii=False, indent=2) + "\n"}
        for r in self.reports:
            files[f"{r['number']}/index.html"] = self.report(r)
            files[f"{r['number']}/{r['number']}.bib"] = self.cite(r)[1] + "\n"
            files[f"{r['number']}/{r['number']}.ris"] = self.ris(r) + "\n"
        if OUT.exists():
            shutil.rmtree(OUT)
        shutil.copytree(ROOT / "assets", OUT / "assets")
        for name, text in files.items():
            (OUT / name).parent.mkdir(parents=True, exist_ok=True)
            (OUT / name).write_text(text, encoding="utf-8")
        for r in self.reports:
            if r["withdrawn"]:
                continue
            for v in r["versions"]:
                if v["source"]:
                    shutil.copyfile(v["source"], OUT / r["number"] / self.pdf_name(r, v))
            if r["available"]:
                shutil.copyfile(r["latest"]["source"], OUT / r["number"] / self.pdf_name(r))


def _quote(text):
    from urllib.parse import quote
    return quote(text, safe="")


def main():
    preview = "--preview" in sys.argv[1:]
    problems = Problems()
    config = load(ROOT / "site.toml", problems)
    products = load(ROOT / "products.toml", problems)
    reports = []
    if config and products:
        for name, p in products.items():
            for key in ("name", "url", "about"):
                if not isinstance(p, dict) or not p.get(key):
                    problems.add("products.toml", f"[{name}] に {key} を書いてください")
        if not preview and has_todo(config):
            problems.add("site.toml", "[TODO: …] が残っています：" + "、".join(sorted(set(TODO.findall(json.dumps(config, ensure_ascii=False))))))
        if not preview and has_todo(products):
            problems.add("products.toml", "[TODO: …] が残っています")
        for folder in sorted((ROOT / "reports").iterdir()):
            if folder.is_dir():
                r = read_report(folder, config, products, problems, preview)
                if r:
                    reports.append(r)
            elif folder.name not in (".DS_Store", ".gitkeep"):
                problems.add("reports", f"「{folder.name}」は報告書のフォルダに入れてください")

    lines = []
    if problems:
        lines += ["## 公開を止めました", "", "次の点を直してください。公開中のサイトは変わっていません。", ""] + [f"- {p}" for p in problems]
    else:
        shown = [r for r in reports if preview or not r["draft"]]
        # Newest first; for the same date, the higher number first
        shown.sort(key=lambda r: (r["first"]["date"] if r["year"] else "9999", r["number"]), reverse=True)
        Site(config, products, shown, preview).write()
        drafts = [r["number"] for r in reports if r["draft"]]
        following = max([int(r["number"].rsplit("-", 1)[1]) for r in reports], default=0) + 1
        lines += ["## サイトを作りました", "", f"- 載せた報告書：{len(shown)}件",
                  f"- 下書き：{'、'.join(drafts) if drafts else 'なし'}",
                  f"- 次の報告書番号：{config['number_prefix']}{following:03d}"]
        lines += [f"- 確認：{n}" for r in reports for n in r["notes"]]
    text = "\n".join(lines)
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(text + "\n")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
