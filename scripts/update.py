#!/usr/bin/env python3
"""Download the chosen CFR parts from ecfr.gov and write them to site/data.

Needs only Python 3.9+. Run from anywhere:  python scripts/update.py
Nothing in site/data changes unless every part downloads and passes its checks.
"""
import gzip, hashlib, html, json, re, sys, time, urllib.error, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

try:
    from . import advisories
except ImportError:  # running as python scripts/update.py
    import advisories

# Edit this list to add or drop parts: (CFR title, part, short name shown in the viewer)
PARTS = [
    (14, "1", "Definitions and abbreviations"),
    (14, "43", "Maintenance and alterations"),
    (14, "61", "Pilot and instructor certification"),
    (14, "68", "BasicMed"),
    (14, "91", "General operating and flight rules"),
    (14, "119", "Air carrier and commercial operator certification"),
    (14, "141", "Pilot schools"),
    (49, "830", "NTSB accident reporting"),
]

API = "https://www.ecfr.gov/api/versioner/v1"
SITE = "https://www.ecfr.gov"
OUT = Path(__file__).resolve().parent.parent / "site" / "data"
KINDS = {"PART": "part", "SUBPART": "subpart", "SUBJGRP": "group", "SECTION": "section", "APPENDIX": "appendix"}


def fetch(url):
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": "ecfr-viewer (+https://ecfr.jimrooney.com)", "Accept-Encoding": "gzip"})
            with urllib.request.urlopen(req, timeout=90) as r:
                body = r.read()
                return gzip.decompress(body) if body[:2] == b"\x1f\x8b" else body
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if attempt == 3 or getattr(e, "code", 0) in (400, 404):
                raise RuntimeError(f"{url}: {e}") from e
            time.sleep(5 * 2 ** attempt)


# ---- paragraph levels: (a) (1) (i) (A) (<i>1</i>) (<i>i</i>) -> 0..5

MARK = re.compile(r"\s*\((<i>)?([a-z]{1,5}|[A-Z]{1,2}|\d{1,3})(?:</i>)?\)\s*")
ROMAN = re.compile(r"^(x{0,3})(ix|iv|v?i{0,3})$")
BEFORE = {"v": "iv", "x": "ix"}


def markers(p):
    """Leading paragraph marks, including '(a) <i>Heading.</i> (1) ...'."""
    pos = 0
    while True:
        m = MARK.match(p, pos)
        if not m:
            h = re.compile(r"<i>[^<]*</i>[\s.\u2014\u2013-]*").match(p, pos) if pos else None
            m = MARK.match(p, h.end()) if h else None
            if not m:
                return
        yield m
        pos = m.end()


def levels(paras):
    flat = [(i, bool(m[1]), m[2]) for i, p in enumerate(paras) for m in markers(p)]
    result, last, lvl = [0] * len(paras), {}, 0
    seen = set()
    for k, (i, it, v) in enumerate(flat):
        if v.isdigit():
            lvl = 4 if it else 1
        elif v.isupper():
            lvl = 3
        elif it:
            lvl = 5
        elif not ROMAN.match(v):
            lvl = 0
        elif len(v) > 1:
            lvl = 2
        elif v == "i":
            # In § 61.129(i) the heading shares a paragraph with (1).
            # Its nested (i), (ii) belong to (1), not to the preceding (h).
            nxt = next((w for _, t, w in flat[k + 1:] if not t and w in ("1", "i", "ii", "j")), None)
            lvl = 0 if last.get(0) == "h" and nxt != "ii" else 2
        else:
            lvl = 2 if last.get(2) == BEFORE.get(v) else 0
        last = {a: b for a, b in last.items() if a < lvl}
        last[lvl] = v
        if i not in seen:
            result[i] = lvl
            seen.add(i)
    return result


# ---- eCFR XML -> small, safe HTML. Unknown tags are dropped but their text is kept.

SIMPLE = {"I": "i", "B": "b", "SU": "sup", "SUP": "sup", "SUB": "sub", "HED": "b",
          "HD1": "h4", "HD2": "h4", "HD3": "h5", "THEAD": "thead", "TBODY": "tbody", "TFOOT": "tfoot", "TR": "tr",
          "CAPTION": "caption", "UL": "ul", "OL": "ol", "LI": "li"}
EMPH = {"51": "sup", "52": "sub", "54": "sub", "03": "i", "04": "b", "7462": "i"}
PARA = re.compile(r"^(P\d?|FP.*|PSPACE)$")
esc = lambda s: html.escape(s or "", quote=False)


def inner(el):
    return esc(el.text) + "".join(conv(c) + esc(c.tail) for c in el)


def conv(el):
    t = el.tag.upper()
    if t == "IMG":
        src = el.get("src", "")
        src = SITE + src if src.startswith("/") else src
        if not src.startswith("https://"):
            return ""
        return f'<img src="{html.escape(src)}" alt="Figure from the regulation" loading="lazy">'
    if t == "BR":
        return "<br>"
    if t == "E":
        tag = EMPH.get(el.get("T", ""), "i")
        return f"<{tag}>{inner(el)}</{tag}>"
    if t == "TABLE":
        return f'<div class="scroll"><table>{inner(el)}</table></div>'
    if t in ("TD", "TH"):
        span = "".join(f' {a}="{int(el.get(a))}"' for a in ("colspan", "rowspan") if (el.get(a) or "").isdigit())
        return f"<{t.lower()}{span}>{inner(el)}</{t.lower()}>"
    if t in ("CITA", "SECAUTH"):
        return f'<p class="cita">{inner(el).strip()}</p>'
    if t in ("NOTE", "EDNOTE", "EFFDNOT", "FTNT", "EXTRACT"):
        return f'<div class="note">{inner(el)}</div>'
    if PARA.match(t):
        return f"<p>{inner(el).strip()}</p>"
    if t == "HEAD":
        return f"<h4>{inner(el).strip()}</h4>"
    if t in SIMPLE:
        return f"<{SIMPLE[t]}>{inner(el)}</{SIMPLE[t]}>"
    return inner(el)


def body(els):
    """Fold only paragraphs with children. A table belongs to the paragraph introducing it."""
    blocks = []
    for el in els:
        h = conv(el)
        text = h[3:-4] if el.tag.upper() == "P" else ""
        starts = [m.start() for m in markers(text)]
        if starts:
            # A heading and its first child can share one XML paragraph.
            for a, b in zip(starts, starts[1:] + [len(text)]):
                blocks.append(("paragraph", text[a:b]))
        else:
            blocks.append(("table" if h.lstrip().startswith('<div class="scroll">') else "other", h))

    depths = levels([s if kind == "paragraph" else "" for kind, s in blocks])
    out, parents = [], []
    for i, (kind, s) in enumerate(blocks):
        if kind == "table":
            out.append(s)
            continue
        depth = depths[i]
        while parents and parents[-1] >= depth:
            out.append("</details>")
            parents.pop()
        if kind != "paragraph":
            out.append(s)
            continue
        cls = f' class="l{depth}"' if depth else ""
        if i+1 < len(blocks) and (depths[i+1] > depth or blocks[i+1][0] == "table"):
            out.append(f"<details><summary{cls}>{s}</summary>")
            parents.append(depth)
        else:
            out.append(f"<p{cls}>{s}</p>")
    return "".join(out) + "</details>" * len(parents)


def official(el, title, part, kind, n):
    raw = el.get("hierarchy_metadata") or ""
    for _ in range(3):
        raw = html.unescape(raw)
    try:
        path = json.loads(raw)["path"].replace("/on/_SUBSTITUTE_DATE_/", "/current/")
        if path.startswith("/current/"):
            return SITE + quote(path)
    except (ValueError, KeyError, TypeError):
        pass
    base = f"{SITE}/current/title-{title}"
    return f"{base}/section-{n}" if kind == "section" else f"{base}/part-{part}"


def clean_head(text, kind):
    text = " ".join(text.split())
    if kind == "section":
        return re.sub(r"^§+\s*[\d.]+[a-z]?(?:\s*[-\u2013\u2014]\s*[\d.]+)?\s*", "", text) or text
    return text


def node(el, title, part):
    kind = KINDS.get(el.get("TYPE", ""), "group")
    n = (el.get("N") or "").replace("§", "").strip()
    head = el.find("HEAD")
    out = {"t": kind, "n": n, "h": clean_head("".join(head.itertext()) if head is not None else n, kind),
           "u": official(el, title, part, kind, n)}
    kids = [c for c in el if re.match(r"^DIV[1-9]$", c.tag) and c.get("TYPE") in KINDS]
    text = body([c for c in el if c is not head and c not in kids])
    if kids:
        out["c"] = [node(c, title, part) for c in kids]
        if text:
            out["c"].append({"t": "note", "n": "", "h": "Authority, source and notes", "u": out["u"], "x": text})
    else:
        out["x"] = text
    return out


def count(nd):
    return (nd["t"] == "section") + sum(count(c) for c in nd.get("c", []))


def parse_part(xml, title, part):
    root = ET.fromstring(xml)
    el = root if root.tag == "DIV5" else root.find(".//DIV5")
    if el is None or el.get("N") != part:
        raise RuntimeError(f"part {part}: unexpected file from eCFR")
    return node(el, title, part)


def write(parsed, dates, note=None):
    """parsed: [(title, part, name, node)]"""
    index_file = OUT / "index.json"
    old = json.loads(index_file.read_text("utf-8")) if index_file.exists() else {"parts": []}
    before = {p["n"]: p["sections"] for p in old["parts"]}
    OUT.mkdir(parents=True, exist_ok=True)
    blobs, entries = {}, []
    for title, part, name, nd in parsed:
        c = count(nd)
        if c < 1 or c < before.get(part, 0) * 0.7:
            raise RuntimeError(f"part {part}: only {c} sections, had {before.get(part, 0)}. Not updating.")
        data = json.dumps(nd, ensure_ascii=False, separators=(",", ":")).encode()
        file = f"{part}-{hashlib.sha256(data).hexdigest()[:10]}.json"
        blobs[file] = data
        entries.append({"title": title, "n": part, "name": name, "h": nd["h"], "u": nd["u"], "file": file, "sections": c})
    # AC refresh is independent of eCFR: a failed PDF or missing pdftotext
    # must not prevent a valid regulation update or remove the previous ACs.
    ac = old.get("advisories")
    try:
        ac, data = advisories.build(fetch)
        blobs[ac["file"]] = data
    except Exception as e:
        print(f"Advisory circulars not refreshed: {e}", file=sys.stderr)
        if ac and (OUT / ac["file"]).is_file():
            blobs[ac["file"]] = (OUT / ac["file"]).read_bytes()
        else:
            ac = None
    for file, data in blobs.items():
        (OUT / file).write_bytes(data)
    index = {"asOf": min(dates.values()), "checked": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "parts": entries}
    if ac:
        index["advisories"] = ac
    if note:
        index["note"] = note
    index_file.write_text(json.dumps(index, ensure_ascii=False, indent=1) + "\n", "utf-8")
    for f in OUT.glob("*.json"):
        if f.name != "index.json" and f.name not in blobs:
            f.unlink()
    for e in entries:
        print(f'part {e["n"]:>4}: {e["sections"]:>4} sections, {len(blobs[e["file"]]) // 1024} KB')
    print("eCFR as of", index["asOf"])


def main():
    titles = {t["number"]: t for t in json.loads(fetch(f"{API}/titles.json"))["titles"]}
    dates = {t: titles[t]["up_to_date_as_of"] for t, _, _ in PARTS}
    parsed = []
    for title, part, name in PARTS:
        xml = fetch(f"{API}/full/{dates[title]}/title-{title}.xml?part={part}")
        parsed.append((title, part, name, parse_part(xml, title, part)))
        time.sleep(1)
    write(parsed, dates)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        sys.exit(f"Update failed, existing data left alone: {e}")
