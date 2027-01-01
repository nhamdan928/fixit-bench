#!/usr/bin/env python3
"""Build one page per guide so search engines can find each one.

index.html is the only file to edit. After changing it, run:

    python3 build.py

This writes guides/<id>/index.html for every guide, guides/index.html (a list
of all guides), disclaimer/, find-a-pro/, become-a-pro/, pricing/, feedback/, glossary/ (its photos folder is kept), sitemap.xml and robots.txt. Commit them along with index.html.

The guide text is rendered by the app's own JavaScript (run through macOS's
built-in JavaScript engine via osascript), so the pages always match the app.
"""
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import tempfile
from datetime import date

SITE = 'https://fixitbench.org'
HERE = os.path.dirname(os.path.abspath(__file__))

src = open(os.path.join(HERE, 'index.html'), encoding='utf-8').read()
src = src.replace(re.search(r'<meta name="fixit-root" content="[^"]*">', src).group(0),
                  f'<meta name="fixit-root" content="{SITE}">')
page_src = re.sub(r'\n?<!--og-->.*?<!--/og-->', '', src, flags=re.S)

# 1. Run the app's script with a tiny fake browser and collect each guide's HTML.
script = src[src.index('<script>') + len('<script>'):src.rindex('</script>')]
tail = 'route();\n}'
assert script.rstrip().endswith(tail), 'expected the script to end with route();'
script = script.rstrip()[:-len(tail)] + '''
__OUT = JSON.stringify({
  guides: G.map(g => ({id: g.id, name: g.name, sum: g.sum, time: g.time, tools: g.tools,
    steps: g.steps, buy: BUY[g.id] ? BUY[g.id].items : [], faq: FAQ[g.id] || [], art: ART[g.id] || '',
    lvl: g.lvl, html: guideHTML(g, {s: [], t: []})})),
  cats: CATS.map(c => ({id: c.id, name: c.name, ids: c.ids})),
  disclaimer: disclaimerHTML(),
  pros: prosHTML(null),
  partner: partnerHTML(),
  privacy: privacyHTML(),
  terms: termsHTML(),
  pricing: pricingHTML(), paywall: PAYWALL,
  feedback: feedbackHTML(),
  glossary: glossaryHTML(), gl: GL.map(e => ({id: e.id, n: e.n, d: e.d}))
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
                 querySelectorAll: function(){ return []; }, addEventListener: function(){} };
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
def how(name):
    return 'How to ' + name[0].lower() + name[1:]

def page(title, desc, url, main_attrs, main_html, extra_head='', image='site'):
    p = page_src
    p = re.sub(r'<title>.*?</title>', f'<title>{html.escape(title)}</title>', p, count=1)
    p = re.sub(r'<meta name="description" content="[^"]*">',
               f'<meta name="description" content="{html.escape(desc)}">', p, count=1)
    p = re.sub(r'<link rel="canonical" href="[^"]*">', f'<link rel="canonical" href="{url}">', p, count=1)
    og = (f'\n<meta property="og:type" content="article">\n<meta property="og:site_name" content="Fix-It Bench">'
          f'\n<meta property="og:title" content="{html.escape(title)}">\n<meta property="og:description" content="{html.escape(desc)}">'
          f'\n<meta property="og:url" content="{url}">\n<meta property="og:image" content="{SITE}/previews/{image}.png">'
          f'\n<meta property="og:image:width" content="1200">\n<meta property="og:image:height" content="630">'
          f'\n<meta property="og:image:alt" content="{html.escape(title.split(" | ")[0])}">'
          f'\n<meta name="twitter:card" content="summary_large_image">')
    p = p.replace(f'<link rel="canonical" href="{url}">', f'<link rel="canonical" href="{url}">' + og + extra_head, 1)
    p = p.replace('<a href="#" id="home">', '<a href="/" id="home">', 1)
    p = p.replace('<main id="main" aria-live="polite"></main>',
                  f'<main id="main" aria-live="polite" {main_attrs}>{main_html}</main>', 1)
    return p

out_dir = os.path.join(HERE, 'guides')
# Write over the pages in place. Deleting and recreating the folders makes iCloud's Desktop sync rename them ("toilet 2").
os.makedirs(out_dir, exist_ok=True)
for name in set(os.listdir(out_dir)) - {g['id'] for g in data['guides']} - {'index.html', 'catalog.json'}:
    if os.path.isdir(os.path.join(out_dir, name)):  # a guide that no longer exists, or a sync copy
        shutil.rmtree(os.path.join(out_dir, name))

urls = [SITE + '/', SITE + '/guides/']
for g in data['guides']:
    url = f"{SITE}/guides/{g['id']}/"
    g['how'] = how(g['name'])
    howto = {
        '@context': 'https://schema.org', '@type': 'HowTo', 'name': g['how'], 'description': g['sum'],
        'image': f"{SITE}/previews/{g['id']}.png",
        'tool': [{'@type': 'HowToTool', 'name': t} for t in g['tools']],
        'supply': [{'@type': 'HowToSupply', 'name': b} for b in g['buy']],
        'step': [{'@type': 'HowToStep', 'position': i + 1, 'name': s['t'], 'text': s['d']} for i, s in enumerate(g['steps'])],
    }
    ld = '\n<script type="application/ld+json">' + json.dumps(howto, ensure_ascii=False).replace('</', '<\\/') + '</script>'
    if g['faq']:
        faq = {'@context': 'https://schema.org', '@type': 'FAQPage', 'mainEntity': [
            {'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in g['faq']]}
        ld += '\n<script type="application/ld+json">' + json.dumps(faq, ensure_ascii=False).replace('</', '<\\/') + '</script>'
    title = f"{g['how']}: step-by-step guide | Fix-It Bench"
    d = os.path.join(out_dir, g['id'])
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, 'index.html'), 'w', encoding='utf-8') as f:
        f.write(page(title, g['sum'], url, f'data-guide="{g["id"]}"', g['html'], ld, g['id']))
    urls.append(url)

byid = {g['id']: g for g in data['guides']}
lst = ['<div class="allg"><h1>All home repair guides</h1><p class="lead">Every Fix-It Bench guide, by category. '
       'Or <a href="/">describe your problem</a> and we’ll find the right one.</p>']
for c in data['cats']:
    lst.append(f'<h2>{html.escape(c["name"])}</h2><div class="hits">')
    for i in c['ids']:
        g = byid[i]
        lst.append(f'<a class="hit" href="/guides/{i}/" style="text-decoration:none;color:inherit"><span><b>{html.escape(how(g["name"]))}</b>'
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
     'Plumbers, electricians, handymen and other pros: join the Fix-It Bench network and get matched with homeowners near you.', data['partner']),
    ('privacy', 'privacy', 'Privacy policy | Fix-It Bench',
     'What information Fix-It Bench collects, how it is used, and your choices.', data['privacy']),
    ('terms', 'terms', 'Terms of use | Fix-It Bench',
     'The terms for using Fix-It Bench, its guides and its pro network.', data['terms']),
    ('pricing', 'pricing', ('Pricing and membership plans' if data['paywall'] else 'Pricing: free for everyone') + ' | Fix-It Bench',
     'Read 2 repair guides free every month. Plans: $1 for one guide for a week, $4 a month or $30 a year for every guide.' if data['paywall'] else
     'Fix-It Bench is free: every repair guide, step drawing and checklist, with no account needed.', data['pricing']),
    ('feedback', 'feedback', 'Send us feedback | Fix-It Bench',
     'Tell us what works, what doesn’t, or what you’d like to see on Fix-It Bench.', data['feedback'])]:
    d = os.path.join(HERE, slug)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, 'index.html'), 'w', encoding='utf-8') as f:
        f.write(page(title, desc, f'{SITE}/{slug}/', f'data-view="{view}"', body))
    if slug != 'pricing' or data['paywall']:  # nothing links to pricing while the paywall is off
        urls.append(f'{SITE}/{slug}/')

# Glossary page. glossary/photos/ holds the pictures, so only the page itself is rewritten.
d = os.path.join(HERE, 'glossary')
os.makedirs(d, exist_ok=True)
gl_ld = {'@context': 'https://schema.org', '@type': 'DefinedTermSet', 'name': 'Home repair glossary', 'url': f'{SITE}/glossary/',
         'hasDefinedTerm': [{'@type': 'DefinedTerm', 'name': e['n'], 'description': e['d'], 'url': f"{SITE}/glossary/#t-{e['id']}"} for e in data['gl']]}
with open(os.path.join(d, 'index.html'), 'w', encoding='utf-8') as f:
    f.write(page('Home repair glossary and basic skills for beginners | Fix-It Bench',
                 'Simple how-tos for beginners, like drilling a hole or choosing a light bulb, plus plain-English meanings of home repair tools, parts and words.',
                 f'{SITE}/glossary/', 'data-view="glossary"', data['glossary'],
                 '\n<script type="application/ld+json">' + json.dumps(gl_ld, ensure_ascii=False).replace('</', '<\\/') + '</script>'))
urls.append(f'{SITE}/glossary/')

# 4. Page not found: Render serves /404.html for any address that doesn't exist.
POPULAR = ['toilet', 'faucet', 'drywall', 'breaker', 'toiletclog', 'smallholes', 'smoke', 'tvmount']
nf = ['<div class="doc nf"><h1>We can’t find that page</h1><p class="lead">The link may be old or mistyped. '
      'Tell us what needs fixing, or try one of our most popular guides.</p>'
      '<form class="nfsearch" action="/" method="get" role="search"><label class="askbox" for="nfq">'
      '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="10" cy="10" r="6.5"/><path d="M15 15l6 6"/></svg>'
      '<input id="nfq" name="q" type="search" autocomplete="off" placeholder="Describe what needs fixing" aria-label="Describe what needs fixing"></label>'
      '<button type="submit" class="findpro">Search ›</button></form><h2>Popular guides</h2><div class="hits">']
for i in POPULAR:
    g = byid[i]
    nf.append(f'<a class="hit" href="/guides/{i}/" style="text-decoration:none;color:inherit"><span><b>{html.escape(how(g["name"]))}</b>'
              f'<small>{html.escape(g["sum"])}</small></span><span class="go">Show me how ›</span></a>')
nf.append('</div><p class="nflinks"><a href="/">Go to the home page ›</a> <a href="/guides/">Browse all guides ›</a></p></div>')
with open(os.path.join(HERE, '404.html'), 'w', encoding='utf-8') as f:
    f.write(page('Page not found | Fix-It Bench', 'This page doesn’t exist. Search Fix-It Bench’s step-by-step home repair guides instead.',
                 SITE + '/404.html', 'data-static="1"', ''.join(nf), '\n<meta name="robots" content="noindex">'))

# 3. Preview images (1200x630) for link previews, drawn with headless Chrome.
#    An image is only redrawn when its text or drawing changes.
CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
css_root = re.search(r':root\{color-scheme[^}]*\}', src).group(0)
css_root = re.sub(r'light-dark\(([^,]+),[^)]+\)', r'\1', css_root).replace('color-scheme:light dark;', '')
css_svg = '\n'.join(re.findall(r'^svg [^\n]*$', src, re.M))
PLAN = ('<rect class="w" x="40" y="24" width="240" height="180"/><path class="k" d="M40 24h240v180H40z"/>'
        '<path class="k" d="M40 204h60M140 204h140" /><path class="kt" d="M100 204a40 40 0 0 1 40-40"/>'
        '<rect class="y" x="120" y="20" width="80" height="8"/><text x="130" y="60">12 ft</text><text x="230" y="120">11 ft</text>')

def card_html(title, sub, art):
    return f'''<!DOCTYPE html><html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Source+Sans+3:wght@400;600;700&family=Source+Serif+4:opsz,wght@8..60,500..700&display=swap" rel="stylesheet">
<style>{css_root}
html,body{{margin:0;width:1200px;height:630px;overflow:hidden;background:var(--bg);color:var(--ink);font-family:var(--sans)}}
.band{{height:110px;display:flex;align-items:center;justify-content:center;border-bottom:2px solid var(--ink);box-sizing:border-box}}
.logo{{font:600 46px var(--serif);letter-spacing:-.01em}}
.body{{display:flex;gap:44px;padding:40px 56px;height:520px;box-sizing:border-box;align-items:center}}
.fig{{flex:0 0 520px;height:370px;background:var(--panel);border-radius:4px;overflow:hidden}}
.fig svg{{width:100%;height:100%}}
.txt{{flex:1}}
h1{{margin:0;font:600 58px/1.06 var(--serif);letter-spacing:-.01em}}
p{{margin:22px 0 0;font-size:26px;color:var(--mut);font-weight:600}}
{css_svg}
</style></head><body><div class="band"><div class="logo">Fix-It Bench</div></div>
<div class="body"><div class="fig"><svg viewBox="0 0 320 228" preserveAspectRatio="xMidYMid meet">{art}</svg></div>
<div class="txt"><h1>{html.escape(title)}</h1><p>{html.escape(sub)}</p></div></div></body></html>'''

cards = {'site': card_html('Step-by-step home repair guides', 'Describe what’s wrong and get the right guide.',
                           byid['faucet']['art'])}
for g in data['guides']:
    cards[g['id']] = card_html(how(g['name']), ' · '.join(x for x in ['Step-by-step guide', g['time'], g['lvl']] if x), g['art'] or PLAN)

prev_dir = os.path.join(HERE, 'previews')
os.makedirs(prev_dir, exist_ok=True)
man_path = os.path.join(prev_dir, 'manifest.json')
manifest = json.load(open(man_path)) if os.path.exists(man_path) else {}
drawn = 0
if not os.path.exists(CHROME):
    print('Google Chrome not found: preview images were not updated')
else:
    tmp = tempfile.mkdtemp()
    try:
        for key, doc in cards.items():
            h = hashlib.sha256(doc.encode()).hexdigest()
            png = os.path.join(prev_dir, key + '.png')
            if manifest.get(key) == h and os.path.exists(png):
                continue
            hp = os.path.join(tmp, key + '.html')
            open(hp, 'w', encoding='utf-8').write(doc)
            subprocess.run([CHROME, '--headless=new', '--disable-gpu', '--hide-scrollbars', '--force-device-scale-factor=1',
                            '--window-size=1200,630', '--virtual-time-budget=4000', f'--screenshot={png}', 'file://' + hp],
                           capture_output=True, check=True, timeout=60)
            manifest[key] = h
            drawn += 1
    finally:
        shutil.rmtree(tmp)
    for f in os.listdir(prev_dir):
        if f.endswith('.png') and f[:-4] not in cards:
            os.remove(os.path.join(prev_dir, f))
    manifest = {k: v for k, v in manifest.items() if k in cards}
    json.dump(manifest, open(man_path, 'w'), indent=0, sort_keys=True)
print(f'Preview images: {drawn} drawn, {len(cards) - drawn} unchanged')

# Guide list for Fix-it Faisal's photo check (read by the diagnose function on the server).
cat_of = {}
for c in data['cats']:
    if c['id'] == 'all':
        continue
    for i in c['ids']:
        cat_of.setdefault(i, c['name'])
with open(os.path.join(out_dir, 'catalog.json'), 'w', encoding='utf-8') as f:
    json.dump([{'id': g['id'], 'name': g['name'], 'cat': cat_of.get(g['id'], ''), 'sum': g['sum'],
                'steps': [st['t'] for st in g['steps']]} for g in data['guides']], f, ensure_ascii=False, separators=(',', ':'))

today = date.today().isoformat()
with open(os.path.join(HERE, 'sitemap.xml'), 'w', encoding='utf-8') as f:
    f.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n')
    for u in urls:
        f.write(f'  <url><loc>{u}</loc><lastmod>{today}</lastmod></url>\n')
    f.write('</urlset>\n')
with open(os.path.join(HERE, 'robots.txt'), 'w', encoding='utf-8') as f:
    f.write(f'User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n')

print(f'Built {len(data["guides"])} guide pages, guides/index.html, sitemap.xml and robots.txt')
