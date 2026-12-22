# Pilot regs viewer (ecfr.jimrooney.com)

Collapsible, searchable copy of the regs pilots use: 14 CFR 1, 43, 61, 68, 91, 119, 141 and 49 CFR 830 (NTSB). Also includes a searchable FAA advisory circulars collection.
Standalone site with no build step and no dependencies.

Tap a paragraph with a chevron to show its subparagraphs or table. **Expand all paragraphs** opens
the entire section. **Collapse all** resets the whole tree. Word searches open matching branches,
and a citation such as `91.213(d)(2)(ii)` opens and highlights that paragraph.

Run the converter tests from the repository root with `python -m unittest scripts.test_update`.

## First-time setup

1. Create a **public** GitHub repo named `ecfr-viewer`, default branch `main`. Don't push yet.
2. Repo Settings > Pages > Build and deployment > Source: **GitHub Actions**.
3. Push these files, including the hidden `.github` folder. That starts the "Update regs and publish" job, which downloads the regs and publishes the site.
4. Same Pages screen > Custom domain: `ecfr.jimrooney.com`.
   With Actions publishing, GitHub uses this setting, not the `site/CNAME` file.
5. At the DNS provider for jimrooney.com, add a CNAME record: name `ecfr`, value `jimrooney.github.io`.
   Leave every existing record alone.
6. Once GitHub shows the DNS check passed, tick **Enforce HTTPS**. Offline use needs HTTPS.

Check: the page header shows a current "eCFR as of" date, and 91.213 opens and matches ecfr.gov.

## Updating

The job runs every Monday and on every push to `main`. To run it now: Actions > Update regs and publish > Run workflow.
If a download fails or a part comes back much smaller than before, the site keeps its previous copy and the job is
marked failed. The viewer shows a warning once its copy is more than 21 days old.

If eCFR refuses GitHub's servers, run it on a PC (Python 3.9+), then commit and push:

    python scripts/update.py

## Changing which parts are included

Edit `PARTS` at the top of `scripts/update.py` and push.

## Advisory circulars

AC 43-12A (Change 1), AC 61-142 (Editorial Update), and AC 120-12A are included
as separately labelled guidance, not regulations. Search by AC number or words,
or expand the FAA Advisory Circulars collection. The viewer saves the extracted
PDF text offline and links to the official PDF and FAA revision/status page.
Some PDFs are scanned; the extraction can contain OCR errors or omit figures.
Always check the original PDF for exact wording or visual material.

Edit `ADVISORIES` in `scripts/advisories.py` to add documents. Refreshing the text
requires Poppler's `pdftotext` on PATH. The existing update command refreshes ACs
when it is available; if download or extraction fails, the previous AC snapshot
is kept (the collection displays its last successful check date). The viewer
itself needs no new dependencies.

## Files

- `site/index.html`: the viewer. Closed paragraphs show the reg's own heading or its first two lines, and 1.1 is shown as a
  glossary. That is display only: the text in `site/data/` is never shortened.
- `site/sw.js`: keeps an offline copy on the device
- `site/data/`: generated, don't edit by hand
- `scripts/update.py`: downloads from the eCFR API and converts the XML
- `scripts/advisories.py`: imports searchable FAA AC PDF text
