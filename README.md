# Tamarky Space Agency Technical Reports

The source of the site that publishes technical reports by Tamarky Space Agency (TSA).

## Adding a report

Everything can be done in the browser, on GitHub.

1. In `reports`, create `TSA-TR-004/report.toml` (use the next number). Copy the text from an earlier report's `report.toml`, change it, and set `publish = false`.
2. Upload the PDF to the same folder as `v1.pdf`.
3. Check that the run on the Actions page passed, then set `publish = true`. The site updates by itself.

A blank record is in `template/report.toml`.

No page has to be edited. If a record has a mistake, publishing stops, the site stays as it was, and the Actions page shows the reason.

## Rules

- A published number is never reused or deleted. To withdraw a report, give the reason in `withdrawn`.
- A revision adds a version. The PDFs of earlier versions stay.
- While this repository is private, nothing is published. Once it is public, every file here can be seen by anyone, even with `publish = false`. Do not upload unpublished PDFs or source files.

## Terms of use

The reports (the PDFs) are under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), unless a report's record says otherwise. This does not cover the TSA name and logo, or the design and code of this site.

## Checking on your own computer

With Python 3.11 or later, run `python3 build.py --preview` and open `_site/index.html`. Drafts are shown too.

## Files

- `reports/`: records and PDFs
- `template/`: a blank record
- `products.toml`: the products
- `site.toml`: site name, team, contact and terms of use
- `build.py`, `assets/`, `.github/`: what builds the site
