#!/usr/bin/env python3
"""📰 بيضيف عدد من «نشرة سوق العطور» لتبويب «دراسة السوق»، مشفّر.

المستودع علني، فمفيش أي عدد بيترفع مكشوف. الكود السري عمره ما يتكتب هنا ولا في أي commit.

    pip install cryptography
    MARKET_KEY=... python3 market/add.py report.json          # يضيف عدد (أو يبدّل نفس الرقم)
    MARKET_KEY=... python3 market/add.py --guide page.html    # يحدّث الدراسة الكاملة
    MARKET_KEY=... python3 market/add.py --list               # آخر الأعداد
"""
import base64, json, os, re, sys
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

D = Path(__file__).resolve().parent
KEEP = 12   # الأعداد اللي تفاصيلها بتفضل في الفهرس
KINDS = ('واتساب', 'موقع', 'بيانات', 'نزول', 'قرار')

def b64d(s): return base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))
KEY = b64d(os.environ.get('MARKET_KEY', '').strip())
if len(KEY) != 32: sys.exit('MARKET_KEY ناقص أو غلط')

def put(name, obj):
    iv = os.urandom(12)
    raw = json.dumps(obj, ensure_ascii=False, separators=(',', ':')).encode()
    (D / name).write_text(base64.b64encode(iv + AESGCM(KEY).encrypt(iv, raw, name.encode())).decode())

def get(name):
    b = base64.b64decode((D / name).read_text())
    return json.loads(AESGCM(KEY).decrypt(b[:12], b[12:], name.encode()))

def check(r):
    bad = []
    for k in ('issue', 'date', 'title', 'question', 'headline', 'numbers', 'sections', 'decisions', 'gaps', 'sources'):
        if not r.get(k): bad.append(f'{k} ناقص')
    if r.get('demo'): bad.append('لسه فيه demo')
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', str(r.get('date'))): bad.append('التاريخ لازم YYYY-MM-DD')
    if not isinstance(r.get('issue'), int): bad.append('issue لازم رقم')
    if not isinstance(r.get('actions'), list): bad.append('actions ناقصة (لو مفيش حاجة اكتب [])')
    for i, a in enumerate(r.get('actions') or [], 1):
        w = f'actions {i}: '
        if a.get('kind') not in KINDS: bad.append(w + 'kind لازم يكون من: ' + '، '.join(KINDS))
        if not a.get('title') or not a.get('why'): bad.append(w + 'title أو why ناقص')
        if a.get('kind') == 'واتساب' and not (re.fullmatch(r'01[0125]\d{8}', str(a.get('phone', ''))) and a.get('text')): bad.append(w + 'محتاج phone (01xxxxxxxxx) و text')
        if a.get('url') and not a['url'].startswith('https://'): bad.append(w + 'url لازم يبدأ بـ https://')
        if a.get('kind') == 'موقع' and not a.get('url'): bad.append(w + 'محتاج url')
    if not isinstance(r.get('videos'), list): bad.append('videos ناقصة (لو مفيش اكتب [])')
    for i, v in enumerate(r.get('videos') or [], 1):
        if not v.get('title') or not v.get('why') or not str(v.get('url', '')).startswith('https://'): bad.append(f'videos {i}: محتاج title و why و url يبدأ بـ https://')
    if bad: sys.exit('❌ العدد ما اتضافش:\n- ' + '\n- '.join(bad))

def main():
    a = sys.argv[1:]
    idx = get('index.enc') if (D / 'index.enc').exists() else {'issues': []}
    if a == ['--list']:
        for x in idx['issues']: print(x['issue'], x['date'], x['title'])
        return
    if len(a) == 2 and a[0] == '--guide':
        put('guide.enc', {'html': Path(a[1]).read_text(encoding='utf-8')}); print('✅ guide.enc'); return
    if len(a) != 1: sys.exit(__doc__)
    r = json.loads(Path(a[0]).read_text(encoding='utf-8')); check(r)
    n = r['issue']; name = f'{n:02d}.enc'; put(name, r)
    row = {k: r[k] for k in ('issue', 'date', 'title', 'question', 'headline', 'numbers', 'decisions', 'actions', 'gaps', 'videos')}
    rows = sorted([x for x in idx['issues'] if x['issue'] != n] + [row], key=lambda x: -x['issue'])
    idx['issues'] = rows[:KEEP] + [{k: x[k] for k in ('issue', 'date', 'title', 'question')} for x in rows[KEEP:]]
    put('index.enc', idx); print(f'✅ {name} و index.enc — {len(rows)} عدد')

main()
