"""Live-site check: python3 _tools/check_live.py https://david-i-schwartz.github.io/
Run after a deploy. Fetches every page the site should have and fails if one is missing or empty.

The list comes from the repository itself, so a new page is checked without anyone adding it here:
  - the home page
  - each file in pages/ at /<file name>/ (or its own permalink)
  - each file in _projects/ at /projects/<file name>/ (or its own permalink)
  - each post in _posts/ at /blog/YYYY/MM/<title>/
Files marked "published: false" are skipped. GitHub Pages can take a minute to show a new deploy,
so a missing page is retried for up to five minutes (LIVE_WAIT seconds) before the check fails.
Pattern Library P-022."""
import os, re, sys, time, urllib.error, urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else 'https://david-i-schwartz.github.io/').rstrip('/') + '/'
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WAIT, STEP = int(os.environ.get('LIVE_WAIT', 300)), 20


def front_matter(path):
    text = open(path, encoding='utf-8').read()
    m = re.match(r'---\s*\n(.*?)\n---', text, re.S)
    fm = {}
    for line in (m.group(1).splitlines() if m else []):
        k = re.match(r'([A-Za-z_]+):\s*(.*)$', line)
        if k:
            fm[k.group(1)] = k.group(2).strip().strip('"\'')
    return fm


def expected():
    urls = ['']
    for folder, pattern in (('pages', '{name}/'), ('_projects', 'projects/{name}/'), ('_posts', 'blog/{y}/{m}/{name}/')):
        d = os.path.join(ROOT, folder)
        for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if not f.endswith(('.md', '.markdown', '.html')):
                continue
            fm = front_matter(os.path.join(d, f))
            if fm.get('published', '').lower() == 'false':
                continue
            name = os.path.splitext(f)[0]
            if folder == '_posts':
                m = re.match(r'(\d{4})-(\d{2})-\d{2}-(.+)$', name)
                if not m:
                    continue
                url = pattern.format(y=m.group(1), m=m.group(2), name=m.group(3))
            else:
                url = pattern.format(name=name)
            link = fm.get('permalink', '')
            if link and ':' not in link:
                url = link.lstrip('/')
            urls.append(url)
    return urls


def fetch(url):
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'live-site-check'})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, len(r.read())
    except urllib.error.HTTPError as e:
        return e.code, 0
    except Exception as e:
        return e.__class__.__name__, 0


todo = expected()
print(f'Checking {len(todo)} pages on {BASE}')
deadline = time.time() + WAIT
while True:
    missing = []
    for path in todo:
        status, size = fetch(BASE + path)
        if status != 200 or size == 0:
            missing.append(f'/{path} ({status})')
    if not missing or time.time() > deadline:
        break
    print(f'{len(missing)} not there yet, trying again in {STEP}s: ' + ', '.join(missing[:5]))
    time.sleep(STEP)
    todo = [m.split(' (')[0].lstrip('/') for m in missing]
if missing:
    print('MISSING on the live site: ' + ', '.join(missing))
    sys.exit(1)
print('Every page is live.')
