"""Import the searchable text of selected official FAA advisory circular PDFs.

Poppler's pdftotext is needed when refreshing the snapshots, not when using
the viewer. PDFs remain the definitive layout and source; scanned text can
contain OCR errors.
"""
import hashlib
import html
import json
import re
import shutil
import subprocess
from datetime import datetime, timezone

FAA = "https://www.faa.gov/documentLibrary/media/Advisory_Circular/"
# Number, short display title, official document page, PDF filename.
ADVISORIES = [
    ("43-12A", "Preventive Maintenance (Change 1)",
     "https://www.faa.gov/regulations_policies/advisory_circulars/index.cfm/go/document.information/documentID/1028826",
     "AC_43-12A_CHG_1.pdf"),
    ("61-142", "Sharing Aircraft Operating Expenses (Editorial Update)",
     "https://www.faa.gov/regulations_policies/advisory_circulars/index.cfm/go/document.information/documentID/1037214",
     "AC_61-142_Ed_Upd.pdf"),
    ("120-12A", "Private Carriage Versus Common Carriage of Persons or Property",
     "https://www.faa.gov/regulations_policies/advisory_circulars/index.cfm/go/document.information/documentID/22647",
     "AC%20120-12A.pdf"),
]


def parse_pages(text, pdf_url):
    """Keep the PDF page boundaries and paragraph order, escaping all text."""
    pages = text.split("\f")
    if pages and not pages[-1].strip():
        pages.pop()  # pdftotext emits a final page separator
    out = []
    for i, page in enumerate(pages, 1):
        blocks = []
        for block in re.split(r"\n\s*\n", page.strip()):
            paragraph = " ".join(block.split())
            if paragraph:
                blocks.append(f"<p>{html.escape(paragraph, quote=False)}</p>")
        if not blocks:
            blocks.append("<p>No extractable text on this PDF page.</p>")
        link = html.escape(f"{pdf_url}#page={i}", quote=True)
        out.append(f'<details><summary>PDF page {i}</summary>'
                   f'<p class="off"><a href="{link}" target="_blank" rel="noopener">View original PDF page {i} on faa.gov</a></p>'
                   + "".join(blocks) + "</details>")
    if sum(len(p.strip()) for p in pages) < 1000:
        raise ValueError("too little extractable PDF text")
    return "".join(out)


def build(fetch):
    if not shutil.which("pdftotext"):
        raise RuntimeError("pdftotext (Poppler) is not installed")
    docs = []
    for number, title, info, filename in ADVISORIES:
        url = FAA + filename
        pdf = fetch(url)
        if not pdf.startswith(b"%PDF-"):
            raise ValueError(f"AC {number}: response is not a PDF")
        raw = subprocess.run(["pdftotext", "-layout", "-enc", "UTF-8", "-", "-"],
                             input=pdf, capture_output=True, check=True, timeout=120).stdout
        docs.append({"t": "advisory", "n": number, "h": title, "u": url,
                     "info": info, "x": parse_pages(raw.decode("utf-8"), url)})
    root = {"t": "part", "n": "ac", "h": "FAA Advisory Circulars",
            "u": "https://www.faa.gov/regulations_policies/advisory_circulars", "c": docs}
    data = json.dumps(root, ensure_ascii=False, separators=(",", ":")).encode()
    file = f"ac-{hashlib.sha256(data).hexdigest()[:10]}.json"
    entry = {"n": "ac", "name": "FAA Advisory Circulars", "file": file,
             "documents": len(docs), "checked": datetime.now(timezone.utc).strftime("%Y-%m-%d")}
    return entry, data
