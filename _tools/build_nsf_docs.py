"""Build Dave's recurring NSF documents from the CV data.

Usage (from the repo root):
  python3 _tools/build_nsf_docs.py [--out nsf-docs] [--asof YYYY-MM-DD] [--topic REGEX] [--private PRIVATE_YML]

Needs: pip install pyyaml openpyxl python-docx

Reads _data/cv/*.yml plus _data/cv_new/*.yml (Pages CMS adds), including
_data/cv/people.yml. --private is an optional YAML list kept OUTSIDE this public
repo for COA Table 2 (personal or business conflicts): [{name, relationship, email}].
Writes into --out (git-ignored):
  - COA (NSF Collaborators and Other Affiliations) .xlsx in NSF's template
  - Biographical Sketch entry sheet (.docx) to copy into SciENcv
  - Results from Prior NSF Support (.docx), one block per NSF award
  - gaps.json: everything the CV could not supply
"""
import sys, re, json, copy, difflib, datetime, unicodedata, argparse, os
import yaml, openpyxl
from openpyxl.worksheet.datavalidation import DataValidation
from docx import Document
from docx.shared import Pt, RGBColor
from docx.enum.text import WD_COLOR_INDEX

ap = argparse.ArgumentParser()
HERE = os.path.dirname(os.path.abspath(__file__))
ap.add_argument('--repo', default=os.path.dirname(HERE))
ap.add_argument('--out', default='nsf-docs')
ap.add_argument('--private', default='')
ap.add_argument('--coa-template', dest='coa_template', default=os.path.join(HERE, 'templates', 'nsf-coa-template.xlsx'))
ap.add_argument('--asof', default=datetime.date.today().isoformat())
ap.add_argument('--topic', default=r'resilien|critical infrastructure|disaster|geogame|cyber|digital twin')
args = ap.parse_args()
ASOF = datetime.date.fromisoformat(args.asof)
ME = ('schwartz', 'd')
gaps = []
def gap(doc, what, detail=''): gaps.append({'doc': doc, 'gap': what, 'detail': detail})

def load(name):
    out = []
    for folder in ('_data/cv_new', '_data/cv'):          # new items first, like the site
        p = os.path.join(args.repo, folder, name + '.yml')
        if os.path.exists(p):
            d = yaml.safe_load(open(p, encoding='utf-8'))
            if isinstance(d, dict): d = d.get('grants', d)
            if isinstance(d, list): out += d
    return out

pubs = load('publications'); funding = load('funding'); theses = load('theses')
positions = load('positions'); education = load('education'); service = load('service')
people = load('people')
private = yaml.safe_load(open(args.private, encoding='utf-8')) if args.private else []
os.makedirs(args.out, exist_ok=True)
grants_new = load('grants')
funding = [dict(g, title=g.get('title') or '') for g in funding if isinstance(g, dict) and ('title' in g or 'sponsor' in g)]

def fold(s): return ''.join(c for c in unicodedata.normalize('NFKD', s) if not unicodedata.combining(c)).lower()
def key(name):
    """'Tomaszewski, B.' / 'Brković Dodig, M.' -> ('tomaszewski','b')"""
    name = name.strip().strip('.')
    if ',' not in name: return None
    last, first = name.split(',', 1)
    last = re.sub(r'[^a-z]', '', fold(last.split()[-1]))
    first = re.sub(r'[^a-z]', '', fold(first))[:1]
    return (last, first) if last and first else None
def last_year(years):
    """'2022–present' -> ASOF.year; '2015–2026' -> 2026"""
    ys = str(years)
    if 'present' in ys: return ASOF.year
    nums = re.findall(r'(?:19|20)\d\d', ys)
    return int(nums[-1]) if nums else None

registry = {}; alias = {}
for p in people:
    k = key(p['name'])
    if k: registry[k] = p
    for a in p.get('aliases', []):
        if key(a): alias[key(a)] = k

# ---------------- COA ----------------
win48 = ASOF.year - 4 + (1 if ASOF.month > 6 else 0)   # 48 months back; CV has years only, so the year before win48 is a boundary case
coauthors = {}
boundary = set()
for e in pubs:
    y = int(str(e.get('year') or 0)[:4] or 0)
    if y < win48 - 1: continue
    authors = e.get('authors') or ''
    for a in re.split(r';', authors):
        k = key(a)
        if not k or k == ME or a.strip().lower() in ('others',): continue
        k = alias.get(k, k)
        if y == win48 - 1:
            boundary.add(a.strip()); continue
        c = coauthors.setdefault(k, {'display': a.strip(), 'year': y, 'titles': []})
        c['year'] = max(c['year'], y); c['titles'].append(e.get('title', '')[:60])
if not all(e.get('authors') for e in pubs):
    gap('COA', 'Some publications have no structured authors list')
gap('COA', 'Publication dates are years only', f'48-month window applied as year >= {win48}. Left out {win48-1} co-authors who might still count if the collaboration was within 48 months: ' + '; '.join(sorted(n for n in boundary if alias.get(key(n), key(n)) not in coauthors)) + '. Add a month to publications to make this exact.')

rows_A, rows_C, unmatched = [], [], []
reg_keys = list(registry)
for k, c in sorted(coauthors.items()):
    p = registry.get(k)
    if not p:
        guess = difflib.get_close_matches(k[0], [r[0] for r in reg_keys if r[1] == k[1]], n=1, cutoff=0.8)
        if guess:
            p = registry[(guess[0], k[1])]
            gap('COA', 'Name spelled differently in people.yml vs publications', f"{p['name']} (people.yml) vs {c['display']} (publication); used the publication spelling")
            p = dict(p, name=c['display'] if ',' in c['display'] else p['name'])
        else:
            unmatched.append(c['display'])
            p = {'name': c['display']}
    nm = p['name']
    rows_A.append(['A:', nm, p.get('affiliation', ''), p.get('department', ''), str(c['year'])])
for k, p in registry.items():
    if p.get('collaborator'):
        la = p.get('collab_last_active', '')
        if la and int(la[:4]) < win48: continue
        rows_C.append(['C:', p['name'], p.get('affiliation', ''), p.get('department', ''), la])
if unmatched:
    gap('COA', 'Co-authors with no affiliation on file', '; '.join(sorted(unmatched)))
gap('COA', 'Project collaborators (C rows) come from people.yml', 'Mark people as collaborator, with collab_last_active once the work ends.')

rows_T = []
for t in theses:
    if 'ph.d' not in t.get('type', '').lower(): continue
    if (last_year(t.get('years')) or 0) < ASOF.year - 4 and 'present' not in str(t.get('years')): continue
    first, *rest = t['student'].split()
    nm = f"{rest[-1]}, {first[0]}." if rest else t['student']
    p = registry.get(key(nm), {})
    rows_T.append(['T:', nm, p.get('affiliation') or t.get('institution', ''), p.get('department', ''), t.get('role', '')])
gap('COA', 'Table 3 role', 'theses.yml lists you as "committee member" for most PhD students; NSF Table 3 asks for thesis advisees. Included all PhD students, as your current COA does.')

rows_B = []; seen_j = set()
for s in service:
    if 'editor' not in s.get('role', '').lower(): continue
    if (last_year(s.get('years')) or 0) < ASOF.year - 2: continue
    journal = s['organization'].split(',')[0]
    if journal in seen_j: continue
    seen_j.add(journal)
    jw = {w for w in re.findall(r'[a-z]{7,}', fold(journal))}
    eds = [p for p in people if p.get('editor_of') and jw & set(re.findall(r'[a-z]{7,}', fold(p['editor_of'])))]
    if not eds: gap('COA', 'Editor names missing', f"{s['role']}, {journal}: CV records your role, not the editor-in-chief or co-editors")
    for p in eds:
        r = ['B:', p['name'], p.get('affiliation', ''), p['editor_of'], str(last_year(s['years']))]
        if r[:2] not in [x[:2] for x in rows_B]: rows_B.append(r)

rows_R = [['R:', p['name'], p.get('relationship', ''), p.get('email', ''), ''] for p in private]
if not private: gap('COA', 'Table 2 (personal/business conflicts) left blank', 'Pass --private with a file kept outside this public repo.')

aff12 = sorted({re.split(r',', p['organization'])[0] for p in positions if (last_year(p.get('years')) or 0) >= ASOF.year - 1 and p.get('group') != 'Industry' or ('present' in str(p.get('years')) and p.get('group') == 'Industry' and 'Advisory' not in p.get('title', ''))})

wb = openpyxl.load_workbook(args.coa_template)
ws = wb.active
def find(label):
    for r in range(1, ws.max_row + 1):
        v = ws.cell(r, 1).value
        if v is not None and str(v).strip() == label: return r
def table_rows(num):
    start = find(num) + 1; end = start
    while end <= ws.max_row and ws.cell(end, 1).value and str(ws.cell(end, 1).value).strip()[:1].isalpha() and str(ws.cell(end, 1).value).strip().endswith(':'):
        end += 1
    return start, end   # [start, end)
def put(num, rows):
    start, end = table_rows(num)
    style = [copy.copy(ws.cell(start, c)._style) for c in range(1, 6)]
    n_old = end - start
    if len(rows) > n_old: ws.insert_rows(end, len(rows) - n_old)
    elif len(rows) < n_old: ws.delete_rows(start + len(rows), n_old - len(rows))
    for i, row in enumerate(rows):
        for c, v in enumerate(row, 1):
            cell = ws.cell(start + i, c); cell.value = v or None; cell._style = copy.copy(style[c - 1])
    return start, start + len(rows) - 1
ws.data_validations.dataValidation = []
spans = {}
for num, rows in (('5', rows_B), ('4', rows_A + sorted(rows_C, key=lambda r: r[1])), ('3', rows_T), ('2', rows_R)):  # bottom-up
    if num == '4': rows = sorted(rows, key=lambda r: (fold(r[1]), r[0]))
    spans[num] = put(num, rows)
# Table 1 sits on the row after its header
t1 = find('1') + 1
for i, org in enumerate(sorted(aff12, key=lambda o: 'Rochester' not in o)):
    ws.cell(t1 + i, 2).value = 'Schwartz, David I.' if i == 0 else None; ws.cell(t1 + i, 3).value = org
# recompute spans after insertions (rows moved)
for num, codes in (('2', '"R:"'), ('3', '"G:,T:"'), ('4', '"A:,C:"'), ('5', '"B:,E:"')):
    s, e = table_rows(num)
    if e > s:
        dv = DataValidation(type='list', formula1=codes, allow_blank=True); dv.add(f'A{s}:A{e-1}'); ws.add_data_validation(dv)
coa_path = os.path.join(args.out, 'COA - Schwartz.xlsx')
wb.save(coa_path)

# ---------------- Biographical Sketch (SciENcv entry sheet) ----------------
GAPHL = WD_COLOR_INDEX.YELLOW
def para(doc, text='', bold=False, size=None, style=None):
    p = doc.add_paragraph(style=style); r = p.add_run(text); r.bold = bold
    if size: r.font.size = Pt(size)
    return p
def gaprun(p, text):
    r = p.add_run(f' [{text}]'); r.font.highlight_color = GAPHL; r.italic = True
def fmt_pub(e):
    a = (e.get('authors') or '').replace(';', ',')
    s = f"{a}. {e.get('title','').rstrip('.')}. {e.get('venue') or ''}. {e.get('year')}"
    if e.get('doi'): s += f'. DOI: {e["doi"]}'
    elif e.get('link'): s += f'. Available from: {e["link"]}'
    return re.sub(r'\.\s*\.', '.', s.replace(' . ', ' ')) + '.'

doc = Document()
doc.styles['Normal'].font.name = 'Calibri'; doc.styles['Normal'].font.size = Pt(11)
para(doc, 'NSF Biographical Sketch: SciENcv entry sheet (built from CV data)', True, 14)
p = para(doc, f'Built {ASOF.isoformat()} from _data/cv. NSF requires the biosketch to be made in SciENcv; copy each block into SciENcv. Yellow notes mark what the CV does not hold.')
para(doc, 'Identifying Information', True, 12)
cur = [x for x in positions if 'present' in str(x.get('years')) and 'Rochester Institute' in x.get('organization', '')]
dir_active = any(x['title'] == 'Director' and 'present' in str(x['years']) and 'Interactive Games' in x.get('unit', '') for x in positions)
title = ('Director and ' if dir_active else '') + next((x['title'] for x in cur if x.get('group') == 'Faculty'), '')
p = para(doc, 'Name: Schwartz, David I');
settings = yaml.safe_load(open(os.path.join(args.repo, '_data', 'settings.yml'), encoding='utf-8')) or {}
p = para(doc, 'ORCID iD: ' + (f"https://orcid.org/{settings['orcid']}" if settings.get('orcid') else ''))
if not settings.get('orcid'): gaprun(p, 'add orcid to _data/settings.yml')
p = para(doc, f'Position title: {title}')
para(doc, 'Primary organization and location: Rochester Institute of Technology, Rochester, New York, United States')
para(doc, 'Professional Preparation', True, 12)
t = doc.add_table(rows=1, cols=4); t.style = 'Table Grid'
for i, h in enumerate(['Organization and location', 'Degree', 'Receipt date', 'Field of study']): t.rows[0].cells[i].text = h
for ed in education:
    r = t.add_row().cells
    loc = ed.get('location', '').replace(', NY', ', New York, United States')
    r[0].text = f"{ed['institution']}, {loc}"; r[1].text = f"{ed['degree']}, {ed['field']}"
    r[2].text = f"{ed['year']} (month needed)"; r[3].text = ed['field']
gap('Biosketch', 'Degree dates are years only', 'SciENcv asks MM/YYYY (your current biosketch shows start and end months).')
para(doc, 'Appointments and Positions', True, 12)
appts = [x for x in positions if x.get('group') in ('Faculty', 'Administration', 'Government', 'Industry') and 'Advisory' not in x.get('title', '')]
def start(x):
    m = re.findall(r'(?:19|20)\d\d', str(x['years'])); return int(m[0]) if m else 0
for x in sorted(appts, key=lambda x: (-(last_year(x['years']) or 0), -start(x))):
    org = ', '.join(v for v in (x.get('organization'), x.get('unit')) if v)
    loc = x.get('location') or ''
    p = para(doc, f"{x['years'].replace('–', ' - ')}  {x['title']}, {org}{', ' + loc + ', United States' if loc else ''}")
    if not loc: gaprun(p, 'location missing in positions.yml')
para(doc, 'Products', True, 12)
topic = re.compile(args.topic, re.I)
eligible = [e for e in pubs if e.get('type') in ('journal', 'conference_paper', 'book_or_chapter', 'game_or_simulation', 'peer_reviewed_abstract_or_talk', 'sponsor_reviewed_report')]
rank = {'journal': 0, 'book_or_chapter': 1, 'conference_paper': 2, 'game_or_simulation': 3, 'sponsor_reviewed_report': 4, 'peer_reviewed_abstract_or_talk': 5}
srt = lambda e: (rank[e['type']], -int(str(e['year'])[:4]))
related = sorted([e for e in eligible if topic.search(f"{e.get('title','')} {e.get('venue','')} {e.get('citation','')}")], key=srt)[:5]
other = sorted([e for e in eligible if e not in related and e['type'] in ('journal', 'conference_paper', 'book_or_chapter') and (e.get('doi') or e.get('link'))], key=lambda e: -int(str(e['year'])[:4]))[:5]
p = para(doc, 'Products Most Closely Related to the Proposed Project', True)
gaprun(p, f'auto-picked with topic filter /{args.topic}/, journals first, newest first. You choose these per proposal; pass a different --topic or name items')
for i, e in enumerate(related, 1): para(doc, f'{i}. {fmt_pub(e)}')
para(doc, 'Other Significant Products, Whether or Not Related to the Proposed Project', True)
for i, e in enumerate(other, 1): para(doc, f'{i}. {fmt_pub(e)}')
gap('Biosketch', 'No way to mark products per proposal', 'Picks are rule-based; add optional tags (topics) to publications.yml, or name 10 entries per proposal.')
gap('Biosketch', 'SciENcv pulls products from My NCBI/ORCID', 'Fastest path: CV -> ORCID (via _tools/make_bib.py BibTeX) -> SciENcv citations, then choose the 10.')
para(doc, 'Synergistic Activities (separate one-page NSF document since May 20, 2024)', True, 12)
p = para(doc, '');  gaprun(p, 'not in CV data yet; write it separately (up to five items)')
gap('Synergistic Activities', 'Not in the CV data', 'Now a separate document; up to five items.')
bio_path = os.path.join(args.out, 'Biosketch - SciENcv entry sheet.docx')
doc.save(bio_path)

# ---------------- Results from Prior NSF Support ----------------
doc = Document(); doc.styles['Normal'].font.name = 'Calibri'; doc.styles['Normal'].font.size = Pt(11)
para(doc, 'Results from Prior NSF Support / Products of NSF research (built from CV data)', True, 14)
para(doc, 'NSF asks for this in the Project Description when a PI or co-PI had NSF funding in the past five years: award number, amount and period; title; results under the headings Intellectual Merit and Broader Impacts; publications from the award; and evidence of research products and their availability. Yellow notes mark what the CV does not hold.')
nsf = [g for g in funding if re.search(r'\bNSF\b', g.get('sponsor', ''))]
seen = set(); old = []
cut = f"{ASOF.year - 5}-{ASOF.month:02d}"
for g in nsf:
    k = (g['title'], g['years'])
    if k in seen: continue
    seen.add(k)
    x = {**g, 'title_nsf': g.get('nsf_title')}
    y0 = start(g)
    if y0 < ASOF.year - 12 and not g.get('award_number'): old.append(g['title'] or g['notes']); continue
    para(doc, x.get('title_nsf') or g['title'], True, 12)
    p = para(doc, f"Award {x.get('award_number', '')}".strip() + ', ' if x.get('award_number') else '')
    if not x.get('award_number'): gaprun(p, 'award number not in CV')
    amt_n = re.sub(r'[^0-9]', '', str(x.get('amount') or ''))
    amt = f"${int(amt_n):,}" if amt_n else f"${g['amount_k']}K (CV, rounded)"
    per = f"{x['start']} to {x['end']}" if x.get('start') else f"start {g['years']}"
    p.add_run(f"{amt}, {per}. Role: {g['role']}.")
    if not x.get('start'): gaprun(p, 'exact dates not in CV')
    end = str(x.get('end', ''))
    elig = g['role'] in ('PI', 'Co-PI')
    if not end: when = 'unknown (no end date in CV)'
    else: when = 'yes' if end >= cut else 'no, it ended before ' + cut
    para(doc, f"Within the past five years? {when}. Required in Results from Prior NSF Support? " + ('yes' if elig and when == 'yes' else 'no' if (not elig or when.startswith('no')) else 'check') + (f" (your role is {g['role']}; NSF asks only about awards where a PI or co-PI on the new proposal was PI or co-PI)" if not elig else '') + '.')
    for h, f in (('Intellectual Merit', 'intellectual_merit'), ('Broader Impacts', 'broader_impacts')):
        p = para(doc, h + ': ', True)
        if x.get(f): p.add_run(x[f]).bold = False
        else: gaprun(p, 'summary text not in CV')
    p = para(doc, 'Publications resulting from this award:', True)
    num = re.sub(r'\D', '', str(g.get('award_number', '')))
    hits = list({e.get('title', '').lower(): e for e in pubs if num and re.sub(r'\D', '', str(e.get('grant', ''))) == num}.values())
    for e in hits: para(doc, fmt_pub(e), style='List Bullet')
    if not hits: gaprun(para(doc, ''), 'no publications carry this award number in their grant field')
    p = para(doc, 'Research products and availability:', True)
    for pr in x.get('products', []): para(doc, pr, style='List Bullet')
    if not x.get('products'): gaprun(p, 'none recorded')
if old: para(doc, 'Left out as too old to matter: ' + '; '.join(old) + '.')
gap('Prior NSF Support', 'Fill award_number, start, end, amount, intellectual_merit, broader_impacts, and products on NSF grants in funding.yml; set grant on their publications', '')
prior_path = os.path.join(args.out, 'Prior NSF Support.docx')
doc.save(prior_path)

json.dump({'asof': ASOF.isoformat(), 'counts': {'A': len(rows_A), 'C': len(rows_C), 'T': len(rows_T), 'B': len(rows_B), 'R': len(rows_R),
           'related': len(related), 'other': len(other), 'nsf_grants': len(seen)}, 'affiliations_12mo': aff12, 'gaps': gaps},
          open(os.path.join(args.out, 'gaps.json'), 'w'), indent=1, ensure_ascii=False)
print(json.dumps({'A': len(rows_A), 'C': len(rows_C), 'T': len(rows_T), 'B': len(rows_B), 'R': len(rows_R), 'aff': aff12}))
for g in gaps: print('-', g['doc'], '|', g['gap'], '|', g['detail'][:300])
