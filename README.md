# Tamarky Space Agency Technical Reports

The source of the site that publishes technical reports by Tamarky Space Agency (TSA).

## Adding a report

1. Copy `template/report.toml`, fill it in and set `publish = true`.
2. Put it in a folder named with the next number (for example `TSA-TR-004`), together with the PDF (`v1.pdf`).
3. Upload that folder to `reports`. The site updates by itself.

No page has to be edited. If a record has a mistake, publishing stops, the site stays as it was, and the Actions page shows the reason.

## Trial entry

`TSA-TR-000` is a trial entry for checking the pages, not a real report. Delete its folder before making this repository public.

## Rules

- A published number is never reused or deleted. To withdraw a report, give the reason in `withdrawn`.
- A revision adds a version. The PDFs of earlier versions stay.
- While this repository is private, nothing is published. Once it is public, every file here can be seen by anyone, even with `publish = false`. Do not upload unpublished PDFs or source files.

## Checking on your own computer

With Python 3.11 or later, run `python3 build.py --preview` and open `_site/index.html`. Drafts are shown too.

## Files

- `reports/`: records and PDFs
- `template/`: a blank record
- `products.toml`: the products
- `site.toml`: site name, team, contact and terms of use
- `build.py`, `assets/`, `.github/`: what builds the site
