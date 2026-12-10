#!/usr/bin/env python3
"""Build one page per guide so search engines can find each one.

index.html is the only file to edit. After changing it, run:

    python3 build.py

This writes guides/<id>/index.html for every guide, guides/index.html (a list
of all guides), disclaimer/, find-a-pro/, become-a-pro/, sitemap.xml and robots.txt. Commit them along with index.html.

The guide text is rendered by the app's own JavaScript (run through macOS's
built-in JavaScript engine via osascript), so the pages always match the app.
"""
import html
import json
import os
import re
import shutil
import subprocess
import tempfile
from datetime import date

SITE = 'https://fixit-bench.onrender.com'  # change this if you move to your own domain
HERE = os.path.dirname(os.path.abspath(__file__))

src = open(os.path.join(HERE, 'index.html'), encoding='utf-8').read()
src = src.replace(re.search(r'<meta name="fixit-root" content="[^"]*">', src).group(0),
                  f'<meta name="fixit-root" content="{SITE}">')

# 1. Run the app's script with a tiny fake browser and collect each guide's HTML.
script = src[src.index('<script>') + len('<script>'):src.rindex('</script>')]
tail = 'route();\n}'
assert script.rstrip().endswith(tail), 'expected the script to end with route();'
script = script.rstrip()[:-len(tail)] + '''
__OUT = JSON.stringify({
  guides: G.map(g => ({id: g.id, name: g.name, sum: g.sum, time: g.time, tools: g.tools,
    steps: g.steps, buy: BUY[g.id] ? BUY[g.id].items : [], html: guideHTML(g, {s: [], t: []})})),
  cats: CATS.map(c => ({id: c.id, name: c.name, ids: c.ids})),
  disclaimer: disclaimerHTML(),
  pros: prosHTML(null),
  partner: partnerHTML()
});
}
__OUT;'''
stub = '''
var SITE = %s;
function El(){ this.dataset = {}; this.value = ''; this.innerHTML = ''; this.parentNode = {}; this.style = {}; }
El.prototype.addEventListener = function(){};
El.prototype.querySelector = function(){ return new El(); };
El.prototype.querySelectorAll = function(){ return []; };
El.prototype.focus = function(){}; El.prototype.scrollIntoView = function(){};
var document = { querySelector: function(q){ if (q.indexOf('fixit-root') >= 0) return {content: SITE}; return new El(); },
                 querySelectorAll: function(){ return []; } };
var window = this; window.addEventListener = function(){};
var location = { origin: SITE, hash: '', pathname: '/', search: '', href: SITE + '/', replace: function(){} };
var history = { replaceState: function(){} };
var localStorage = { getItem: function(){ return null; }, setItem: function(){} };
var sessionStorage = localStorage;
var innerWidth = 1200;
function ResizeObserver(){} ResizeObserver.prototype.observe = function(){}; ResizeObserver.prototype.disconnect = function(){};
function requestAnimationFrame(){} function scrollTo(){}
var __OUT;
''' % json.dumps(SITE)
with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False, encoding='utf-8') as f:
    f.write(stub + script)
    js_path = f.name
try:
    out = subprocess.run(['osascript', '-l', 'JavaScript', js_path], capture_output=True, text=True, check=True).stdout
finally:
    os.unlink(js_path)
data = json.loads(out)

# 2. Write the pages.
def page(title, desc, url, main_attrs, main_html, extra_head=''):
    p = src
    p = re.sub(r'<title>.*?</title>', f'<title>{html.escape(title)}</title>', p, count=1)
    p = re.sub(r'<meta name="description" content="[^"]*">',
               f'<meta name="description" content="{html.escape(desc)}">', p, count=1)
    p = re.sub(r'<link rel="canonical" href="[^"]*">', f'<link rel="canonical" href="{url}">', p, count=1)
    og = (f'\n<meta property="og:type" content="article">\n<meta property="og:site_name" content="Fix-It Bench">'
          f'\n<meta property="og:title" content="{html.escape(title)}">\n<meta property="og:description" content="{html.escape(desc)}">'
          f'\n<meta property="og:url" content="{url}">\n<meta name="twitter:card" content="summary">')
    p = p.replace(f'<link rel="canonical" href="{url}">', f'<link rel="canonical" href="{url}">' + og + extra_head, 1)
    p = p.replace('<a href="#" id="home">', '<a href="/" id="home">', 1)
    p = p.replace('<main id="main" aria-live="polite"></main>',
                  f'<main id="main" aria-live="polite" {main_attrs}>{main_html}</main>', 1)
    return p

out_dir = os.path.join(HERE, 'guides')
if os.path.isdir(out_dir):
    shutil.rmtree(out_dir)
os.makedirs(out_dir)

urls = [SITE + '/', SITE + '/guides/']
for g in data['guides']:
    url = f"{SITE}/guides/{g['id']}/"
    howto = {
        '@context': 'https://schema.org', '@type': 'HowTo', 'name': g['name'], 'description': g['sum'],
        'tool': [{'@type': 'HowToTool', 'name': t} for t in g['tools']],
        'supply': [{'@type': 'HowToSupply', 'name': b} for b in g['buy']],
        'step': [{'@type': 'HowToStep', 'position': i + 1, 'name': s['t'], 'text': s['d']} for i, s in enumerate(g['steps'])],
    }
    ld = '\n<script type="application/ld+json">' + json.dumps(howto, ensure_ascii=False).replace('</', '<\\/') + '</script>'
    title = f"How to {g['name'][0].lower() + g['name'][1:]}: step-by-step guide | Fix-It Bench"
    d = os.path.join(out_dir, g['id'])
    os.makedirs(d)
    with open(os.path.join(d, 'index.html'), 'w', encoding='utf-8') as f:
        f.write(page(title, g['sum'], url, f'data-guide="{g["id"]}"', g['html'], ld))
    urls.append(url)

byid = {g['id']: g for g in data['guides']}
lst = ['<div class="allg"><h1>All home repair guides</h1><p class="lead">Every Fix-It Bench guide, by category. '
       'Or <a href="/">describe your problem</a> and we’ll find the right one.</p>']
for c in data['cats']:
    lst.append(f'<h2>{html.escape(c["name"])}</h2><div class="hits">')
    for i in c['ids']:
        g = byid[i]
        lst.append(f'<a class="hit" href="/guides/{i}/" style="text-decoration:none;color:inherit"><span><b>{html.escape(g["name"])}</b>'
                   f'<small>{html.escape(g["sum"])}</small></span><span class="go">Show me how ›</span></a>')
    lst.append('</div>')
lst.append('</div>')
with open(os.path.join(out_dir, 'index.html'), 'w', encoding='utf-8') as f:
    f.write(page('All home repair guides | Fix-It Bench',
                 'Every Fix-It Bench guide in one place: plumbing, electrical, walls and cabinets, painting, shelves, home upkeep and measuring.',
                 SITE + '/guides/', 'data-static="1"', ''.join(lst)))

for slug, view, title, desc, body in [
    ('disclaimer', 'disclaimer', 'Safety and liability disclaimer | Fix-It Bench',
     'Read before starting any job: Fix-It Bench guides are general information, not professional advice.', data['disclaimer']),
    ('find-a-pro', 'pros', 'Find a pro near you | Fix-It Bench',
     'Enter your ZIP code to find plumbers, electricians, handymen and other local pros.', data['pros']),
    ('become-a-pro', 'partner', 'Become a pro with us | Fix-It Bench',
     'Plumbers, electricians, handymen and other pros: join the Fix-It Bench network and get matched with homeowners near you.', data['partner'])]:
    d = os.path.join(HERE, slug)
    if os.path.isdir(d):
        shutil.rmtree(d)
    os.makedirs(d)
    with open(os.path.join(d, 'index.html'), 'w', encoding='utf-8') as f:
        f.write(page(title, desc, f'{SITE}/{slug}/', f'data-view="{view}"', body))
    urls.append(f'{SITE}/{slug}/')

today = date.today().isoformat()
with open(os.path.join(HERE, 'sitemap.xml'), 'w', encoding='utf-8') as f:
    f.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n')
    for u in urls:
        f.write(f'  <url><loc>{u}</loc><lastmod>{today}</lastmod></url>\n')
    f.write('</urlset>\n')
with open(os.path.join(HERE, 'robots.txt'), 'w', encoding='utf-8') as f:
    f.write(f'User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n')

print(f'Built {len(data["guides"])} guide pages, guides/index.html, sitemap.xml and robots.txt')
