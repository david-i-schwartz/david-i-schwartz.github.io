#!/usr/bin/env python3
"""Write a BibTeX file of Dave's publications from the site data.

Usage:
  python3 _tools/make_bib.py _data/cv/publications.yml _data/cv/orcid_types.yml OUT.bib
  python3 _tools/make_bib.py ... OUT.bib --only KEYS.txt   (one entry key per line)

The site build runs the first form, so https://david-i-schwartz.github.io/publications.bib
always matches publications.yml. The second form makes a smaller file, such as a
one-time ORCID import of the entries ORCID doesn't have yet.

Items added through the "Add · Publication" form in Pages CMS live in
_data/cv_new/publications.yml (next to the folder holding publications.yml).
This script picks that file up on its own and writes those items first. They
have no number yet, so their BibTeX key is schwartz-<type>-new-<year>-<hash of
the citation>; the key changes to the usual numbered one when Claude folds the
item into publications.yml.

Theses come from _data/cv/education.yml (next to publications.yml): every
degree with a thesis title becomes a @phdthesis (PhD) or @mastersthesis entry,
written last, so the file matches ORCID, which lists both theses. They are
left out of the --only form unless their keys (schwartz-thesis-<year>) are listed.

Each entry's BibTeX type follows its ORCID work type (orcid_type, or the
default for its section in orcid_types.yml), because ORCID's BibTeX import
picks the work type from the entry type: article -> journal article,
inproceedings -> conference paper, incollection -> book chapter, book -> book,
techreport -> report, misc -> other. Talks, games and creative works have no
matching BibTeX type, so they go in as misc and arrive on ORCID as "Other".
"""
import hashlib, re, sys
from pathlib import Path
import yaml

# ORCID work type -> (BibTeX entry type, field that holds the venue)
BIBTYPE = {
    "journal-article": ("article", "journal"),
    "magazine-article": ("article", "journal"),
    "conference-paper": ("inproceedings", "booktitle"),
    "book-chapter": ("incollection", "booktitle"),
    "book": ("book", "publisher"),
    "report": ("techreport", "institution"),
}
DEFAULT = ("misc", "howpublished")

def key_for(p):
    kind = str(p.get("type") or "other").replace("_", "-")
    if p.get("number") not in (None, ""):
        return f"schwartz-{kind}-{p['number']}"
    # A new item from the Add form has no number yet: use a short, stable
    # fingerprint of its citation so the key survives other items being added.
    fp = hashlib.sha1(str(p.get("citation") or p.get("title") or "").encode("utf-8")).hexdigest()[:6]
    return f"schwartz-{kind}-new-{p.get('year') or 'undated'}-{fp}"

def load_new(master_path):
    """Items from the Add form: <data dir>/cv_new/publications.yml, if it exists."""
    path = Path(master_path).resolve().parent.parent / "cv_new" / "publications.yml"
    if not path.exists():
        return []
    items = yaml.safe_load(open(path, encoding="utf-8")) or []
    return [p for p in items if isinstance(p, dict)]

def load_theses(master_path):
    """Degrees with a thesis title in <data dir>/cv/education.yml, as BibTeX entries."""
    path = Path(master_path).resolve().parent / "education.yml"
    if not path.exists():
        return []
    out = []
    for ed in yaml.safe_load(open(path, encoding="utf-8")) or []:
        if not isinstance(ed, dict) or not str(ed.get("thesis") or "").strip():
            continue
        phd = str(ed.get("degree", "")).lower().replace(".", "") in ("phd", "doctorate")
        fields = [("title", esc(ed["thesis"])), ("author", "Schwartz, David Ira")]
        if ed.get("institution"):
            fields.append(("school", esc(ed["institution"])))
        if ed.get("year"):
            fields.append(("year", esc(ed["year"])))
        out.append((f"schwartz-thesis-{ed.get('year') or 'undated'}",
                    "phdthesis" if phd else "mastersthesis", fields))
    return out

def thesis_entry(key, btype, fields):
    lines = [f"@{btype}{{{key},"] + [f"  {k} = {{{v}}}," for k, v in fields]
    lines[-1] = lines[-1].rstrip(",")
    return "\n".join(lines + ["}"])

def esc(s):
    """Make free text safe inside a braced BibTeX field."""
    s = re.sub(r"\s+", " ", str(s)).strip()
    s = s.replace("\\", "").replace("{", "").replace("}", "")
    for ch in "&%#$_":
        s = s.replace(ch, "\\" + ch)
    return s

def authors(s):
    names = [a.strip() for a in str(s).split(";") if a.strip()]
    return " and ".join(esc(n) for n in names)

MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]

def detail_fields(p, btype):
    """Extra BibTeX fields from an entry's `details` block (see _tools/cv-details.md).

    The CV page never prints `details`; the export uses what BibTeX has a field for.
    A month is written as a bare BibTeX macro (jun), so its value starts with "@month:".
    """
    d = p.get("details")
    if not isinstance(d, dict):
        return []
    out = []
    eds = [str(e).strip() for e in (d.get("editors") or []) if str(e).strip() and str(e).strip() != "et al."]
    if eds and btype in ("incollection", "inproceedings", "book"):
        out.append(("editor", " and ".join(esc(e) for e in eds)))
    for src, dst in (("volume", "volume"), ("issue", "number"), ("series", "series")):
        if d.get(src) and btype in ("article", "inproceedings", "incollection", "book"):
            out.append((dst, esc(d[src])))
    if d.get("pages"):
        out.append(("pages", esc(str(d["pages"]).replace("–", "-").replace("-", "--"))))
    if d.get("publisher") and btype != "book":
        out.append(("publisher", esc(d["publisher"])))
    place = d.get("publisher_city") if btype in ("article", "incollection", "inproceedings", "book") else None
    place = place or d.get("city")
    if place:
        out.append(("address", esc(place)))
    when = str(d.get("session_date") or d.get("event_start") or d.get("published") or "")
    m = re.match(r"^(\d{4})-(\d{2})", when)
    if m and m.group(1) == str(p.get("year"))[:4]:
        out.append(("month", "@month:" + MONTHS[int(m.group(2)) - 1]))
    if d.get("isbn"):
        out.append(("isbn", esc(d["isbn"])))
    return out

def fmt(k, v):
    if v.startswith("@month:"):
        return f"  {k} = {v[7:]},"
    return f"  {k} = {{{v}}},"

def entry(p, types):
    otype = p.get("orcid_type") or types.get(p.get("type"), "")
    btype, vfield = BIBTYPE.get(otype, DEFAULT)
    fields = []
    title = p.get("title")
    note = None
    if not title:  # a new entry nobody has split yet: fall back to the citation
        title = p.get("citation", "")
        note = "no title field in publications.yml; citation used as title"
    fields.append(("title", esc(title)))
    if p.get("authors"):
        fields.append(("author", authors(p["authors"])))
    if p.get("venue"):
        fields.append((vfield, esc(p["venue"])))
    if p.get("year"):
        fields.append(("year", esc(p["year"])))
    fields += detail_fields(p, btype)
    doi = str(p.get("doi") or "").strip()
    if doi:
        fields.append(("doi", doi.replace("{", "").replace("}", "")))
    link = str(p.get("link") or "").strip()
    if link.startswith(("http://", "https://")) and "doi.org/" not in link:
        fields.append(("url", link.replace("{", "").replace("}", "")))
    lines = [f"@{btype}{{{key_for(p)},"]
    if note:
        lines.insert(0, f"% {note}")
    lines += [fmt(k, v) for k, v in fields]
    lines[-1] = lines[-1].rstrip(",")
    lines.append("}")
    return "\n".join(lines)

def main(argv):
    if len(argv) not in (4, 6) or (len(argv) == 6 and argv[4] != "--only"):
        sys.exit(__doc__)
    pubs = load_new(argv[1]) + (yaml.safe_load(open(argv[1], encoding="utf-8")) or [])
    theses = load_theses(argv[1])
    types = yaml.safe_load(open(argv[2], encoding="utf-8")) or {}
    only = None
    if len(argv) == 6:
        only = [l.strip() for l in open(argv[5], encoding="utf-8") if l.strip() and not l.startswith("#")]
        known = {key_for(p) for p in pubs} | {t[0] for t in theses}
        missing = [k for k in only if k not in known]
        if missing:
            sys.exit(f"unknown keys: {missing}")
    chosen = [p for p in pubs if only is None or key_for(p) in only]
    if only is not None:  # keep the order of the keys file
        chosen.sort(key=lambda p: only.index(key_for(p)))
    theses = [t for t in theses if only is None or t[0] in only]
    head = ("% Publications of David I. Schwartz (ORCID 0000-0002-1675-9535)\n"
            "% Generated from _data/cv/publications.yml, _data/cv_new/publications.yml, and the thesis titles in\n"
            "% _data/cv/education.yml; edit those, not this file.\n\n")
    with open(argv[3], "w", encoding="utf-8") as f:
        parts = [entry(p, types) for p in chosen] + [thesis_entry(*t) for t in theses]
        f.write(head + "\n\n".join(parts) + "\n")
    print(f"{len(parts)} entries ({len(theses)} theses) -> {argv[3]}")

if __name__ == "__main__":
    main(sys.argv)
