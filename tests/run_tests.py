#!/usr/bin/env python3
"""
🧪 اختبارات تطبيق «طيب المسلم» — ببيانات وهمية بتتعمل جوّه الاختبار نفسه.
   مفيش أي بيانات حقيقية في المستودع، ومفيش أي اتصال بالسحابة الحقيقية:
   Firebase بيتبدّل بـ«سحابة وهمية» في الذاكرة.

التشغيل (أول مرة بس):
    pip install playwright
    python -m playwright install chromium
وبعدين:
    python tests/run_tests.py
    CHROME=/usr/bin/google-chrome python tests/run_tests.py    # لو عايز متصفح معيّن
    python tests/run_tests.py path/to/index.html               # لو عايز تختبر ملف تاني

النتيجة: سطر PASS/FAIL لكل اختبار، وفي الآخر «N/M passed». لو فيه FAIL الأمر بيخرج بكود 1.
"""
import asyncio, json, os, sys
from pathlib import Path
from playwright.async_api import async_playwright

APP = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / 'index.html'
CHROME = os.environ.get('CHROME') or None

# ═══════════════ ☁️ Firebase وهمي (compat): Firestore في الذاكرة + تسجيل دخول بباسورد «good» ═══════════════
# window.__MODE='denied' → الحساب مش مسموح له | window.__LAT=ms → السيرفر بطيء | الجلسة بتفضل بعد إعادة التحميل زي Firebase
FAKE_FIREBASE = r'''
(function(){
  var MODE = (window.__MODE = window.__MODE || 'allowed');
  // السحابة الوهمية بتفضل موجودة بعد إعادة تحميل الصفحة (زي السحابة الحقيقية)
  try{ var kept = sessionStorage.getItem('__fakeCloud'); if(kept) window.__STORE = JSON.parse(kept); }catch(e){}
  var STORE = (window.__STORE = window.__STORE || {});
  window.addEventListener('pagehide', function(){ try{ sessionStorage.setItem('__fakeCloud', JSON.stringify(STORE)); }catch(e){} });
  var user = window.__USER || (function(){ try{ return JSON.parse(sessionStorage.getItem('__fakeUser') || 'null'); }catch(e){ return null; } })(), listeners = [];
  function denied(){ var e = new Error('Missing or insufficient permissions.'); e.code = 'permission-denied'; return e; }
  function snapOf(path){ var id = path.split('/').pop(); return { id:id, exists:(path in STORE), metadata:{hasPendingWrites:false}, data:function(){ return STORE[path]; } }; }
  function docRef(path){
    return {
      path: path,
      get: function(){ var L = window.__LAT || 0; return new Promise(function(res, rej){ setTimeout(function(){ if(MODE === 'denied') rej(denied()); else res(snapOf(path)); }, L); }); },
      onSnapshot: function(cb, err){ setTimeout(function(){ if(MODE === 'denied'){ err && err(denied()); return; } cb(snapOf(path)); }, 20); return function(){}; },
      set: function(d){ if(MODE === 'denied') return Promise.reject(denied()); STORE[path] = JSON.parse(JSON.stringify(d)); return Promise.resolve(); },
      delete: function(){ if(MODE === 'denied') return Promise.reject(denied()); delete STORE[path]; return Promise.resolve(); },
      collection: function(n){ return col(path + '/' + n); }
    };
  }
  function col(path){
    return {
      doc: function(id){ return docRef(path + '/' + id); },
      orderBy: function(){ return this; }, limit: function(){ return this; },
      get: function(){
        if(MODE === 'denied') return Promise.reject(denied());
        var docs = Object.keys(STORE).filter(function(k){ return k.indexOf(path + '/') === 0 && k.slice(path.length + 1).indexOf('/') < 0; }).sort().map(snapOf);
        return Promise.resolve({ docs: docs, forEach: function(f){ docs.forEach(f); } });
      }
    };
  }
  var fs = { collection: col, runTransaction: function(fn){
    if(MODE === 'denied') return Promise.reject(denied());
    return fn({ get: function(ref){ return ref.get(); }, set: function(ref, d){ STORE[ref.path] = JSON.parse(JSON.stringify(d)); } });
  } };
  var auth = {
    currentUser: user,
    onAuthStateChanged: function(cb){ listeners.push(cb); setTimeout(function(){ cb(user); }, 30); return function(){}; },
    signInWithEmailAndPassword: function(e, p){
      if(p !== 'good'){ var er = new Error('bad'); er.code = 'auth/invalid-credential'; return Promise.reject(er); }
      user = { email:e, uid:'UID_TEST_123' }; auth.currentUser = user;
      try{ sessionStorage.setItem('__fakeUser', JSON.stringify(user)); }catch(_){}
      listeners.forEach(function(l){ l(user); }); return Promise.resolve({ user:user });
    },
    signOut: function(){ user = null; auth.currentUser = null; try{ sessionStorage.removeItem('__fakeUser'); }catch(_){} listeners.forEach(function(l){ l(null); }); return Promise.resolve(); },
    sendPasswordResetEmail: function(){ return Promise.resolve(); }
  };
  var f = { apps: [], initializeApp: function(){ f.apps.push({}); return {}; }, auth: function(){ return auth; } };
  f.firestore = function(){ return fs; };
  f.firestore.FieldValue = { serverTimestamp: function(){ return { toMillis: function(){ return Date.now(); } }; } };
  window.firebase = f;
})();
'''
NO_CHARTS = "window.Chart = function(){ this.destroy = function(){}; };"   # مكتبة الرسوم من الإنترنت مش لازمة للاختبار

# ═══════════════ 🌱 بيانات وهمية — بتتعمل بدوال التطبيق نفسه (زي ما المستخدم بيضيفها) ═══════════════
SEED = r"""() => {
  const setv = (id, v) => { document.getElementById(id).value = v; };
  // زيوت وهمية
  [['زيت تجربة 1', 900, 1800, 'رجالي'], ['زيت تجربة 2', 700, 2400, 'حريمي'], ['زيت تجربة 3', 800, 1500, 'يونيسكس'], ['زيت تجربة 4', 600, 3000, 'رجالي']]
    .forEach(([n, g, kg, gen]) => { setv('newOilName', n); setv('newOilGrams', g); setv('newOilPriceKg', kg); setv('newOilGender', gen); addOil(); });
  // عبوات تعتيق
  [['لتر', 3, 60], ['300 مل', 4, 25], ['200 مل', 4, 20], ['100 مل', 4, 12]]
    .forEach(([t, c, p]) => { setv('newContainerName', t); setv('newContainerCount', c); setv('newContainerPrice', p); addContainer(); });
  // مساهمين وهميين
  [['شريك تجربة 1', 10000], ['شريك تجربة 2', 6000], ['شريك تجربة 3', 4000]]
    .forEach(([n, c]) => { setv('newPartnerName', n); setv('newPartnerContribution', c); addPartnerA(); });
  // 3 شهور عمليات (خلط، تعبئة، تعتيق، مبيعات) بدالة «بيانات تجربة» اللي في التطبيق
  setv('testDataConfirmInput', 'تجربة');
  generateTestData();
  // مصروفين (من تبويب المشتريات والمصروفات)
  [['2026-11-10', 'إعلانات', 'مصروف تجربة', 350], ['2026-11-20', 'أخرى', 'مصروف تجربة 2', 120]]
    .forEach(([d, c, t, a]) => { setv('purchaseKind', 'expense'); setv('purchaseDate', d); setv('purchaseCategory', c); setv('purchaseDesc', t); setv('purchaseAmount', a); addPurchase(); });
  return { sales: DATA.sales.length, dists: DATA.shareholders.distributions.length, oils: Object.keys(DATA.oils).length };
}"""

results = []
def check(name, cond, detail=''):
    results.append(bool(cond))
    print(('PASS ' if cond else 'FAIL ') + name + ('' if cond else f'  —  {detail}'), flush=True)

GATE = "getComputedStyle(document.getElementById('authGate')).display !== 'none'"
def view(v): return f"(!!document.getElementById('{v}') && getComputedStyle(document.getElementById('{v}')).display !== 'none' && {GATE})"

async def open_app(browser, store=None, init='', mode='allowed', ctx_opts=None, before_goto=None, query=''):
    ctx = await browser.new_context(**(ctx_opts or {}))
    page = await ctx.new_page()
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('dialog', lambda d: asyncio.ensure_future(d.accept()))
    async def route(r):
        u = r.request.url
        if u.startswith(('file://', 'blob:')): return await r.continue_()
        if 'firebase-app-compat' in u: return await r.fulfill(status=200, content_type='application/javascript', body=FAKE_FIREBASE)
        if u.endswith('-compat.js'): return await r.fulfill(status=200, content_type='application/javascript', body='')
        return await r.abort()   # مفيش أي اتصال بره
    await page.route('**/*', route)
    # window.__uiAuto: النوافذ (تأكيد / إدخال) بترد لوحدها في الاختبار — زي ما المتصفح كان بيرد على الحوارات القديمة
    await page.add_init_script(f"window.__MODE = {json.dumps(mode)}; window.__STORE = {json.dumps(store or {})}; window.__uiAuto = {{answer: '1'}};" + NO_CHARTS + init)
    if before_goto: await before_goto(page)
    await page.goto(APP.as_uri() + query)
    await page.wait_for_timeout(900)
    return ctx, page, errors

async def login(page, pw='good'):
    await page.fill('#authEmail', 'test@example.com'); await page.fill('#authPassword', pw)
    await page.click('#authLoginBtn'); await page.wait_for_timeout(1300)

async def seeded(browser, **kw):
    """تطبيق متسجل دخول فيه بيانات وهمية ومتزامن مع السحابة الوهمية (الرمز X)"""
    store = {'tayyib_sync/_config': {'activeCode': 'X'}}
    ctx, page, errs = await open_app(browser, store=store, **kw)
    await login(page)
    info = await page.evaluate(SEED)
    await page.wait_for_timeout(2500)   # الرفع التلقائي
    return ctx, page, errs, info

# ═════════════════════════════════════ الاختبارات ═════════════════════════════════════
async def t_auth(b):
    ctx, page, errs = await open_app(b)
    check('🔐 أول فتح: شاشة تسجيل الدخول ظاهرة', await page.evaluate(view('authLogin')))
    await login(page, 'wrong')
    check('🔐 باسورد غلط → رسالة خطأ والتطبيق مقفول', await page.evaluate(view('authLogin')) and (await page.evaluate("document.getElementById('authLoginMsg').textContent")).strip() != '')
    await login(page)
    check('🔐 باسورد صح → التطبيق اتفتح', not await page.evaluate(GATE))
    check('🔐 من غير أخطاء', not errs, errs)
    await ctx.close()
    ctx, page, errs = await open_app(b, mode='denied')
    await login(page)
    check('🔐 حساب مش مسموح له → شاشة «مش مسموح» ومفيش بيانات اتحمّلت', await page.evaluate(view('authDenied')) and await page.evaluate("DATA.sales.length === 0"))
    await ctx.close()

async def t_seed_and_tabs(b):
    ctx, page, errs, info = await seeded(b)
    check(f'🌱 بيانات وهمية اتعملت ({info["sales"]} بيعة، {info["dists"]} توزيع ربح، {info["oils"]} زيوت)', info['sales'] > 0 and info['dists'] > 0, info)
    for t in ['dashboard', 'sale', 'inventory', 'log', 'aging', 'debts', 'shareholders', 'cash', 'customers', 'purchases', 'analysis', 'sync', 'calc', 'market']:
        await page.click(f'.tabBtn[data-tab="{t}"]'); await page.wait_for_timeout(120)
    check('🗂 كل التبويبات بتفتح بالبيانات من غير أخطاء', not errs, errs)
    st = await page.evaluate("document.getElementById('syncStatus').innerText")
    check('☁️ البيانات اترفعت للسحابة الوهمية', 'متزامن' in st, st)
    await ctx.close()

async def t_money(b):
    ctx, page, errs, info = await seeded(b)
    r = await page.evaluate("""() => {
      const sh = DATA.shareholders, sp = computeSectionSplit();
      let worst = 0;
      sh.distributions.forEach(d => { const s = d.entries.reduce((t, e) => t + (Number(e.amount)||0), 0); worst = Math.max(worst, Math.abs(s - d.totalProfit)); });
      return { sum: sp.aPct + sp.bPct, worst };
    }""")
    check('💰 نسبة القسمين مجموعها 100%', abs(r['sum'] - 100) < 1e-9, r)
    check('💰 كل توزيع ربح: مجموع اللي اتوزع = الربح بالظبط', r['worst'] < 1e-6, r)

    # توزيع 1000 من غير «حساب لله» → حسب المساهمات
    r = await page.evaluate("""() => {
      const sh = DATA.shareholders, A = sh.sectionA.filter(p => p._linkedTo !== 'owner');
      const before = Object.fromEntries(A.map(p => [p.id, Number(p.earned)||0])); before.owner = Number(sh.sectionB.owner.earned)||0;
      const sp = computeSectionSplit(); const T = A.reduce((t, p) => t + Math.max(Number(p.contribution)||0, 0), 0);
      distributeProfit(1000, todayLocal(), 'test', 'T1');
      let total = 0, bad = 0;
      A.forEach(p => { const got = (Number(p.earned)||0) - before[p.id]; total += got; const exp = 1000 * sp.aPct / 100 * Math.max(Number(p.contribution)||0, 0) / T; if(Math.abs(got - exp) > 1e-6) bad++; });
      total += (Number(sh.sectionB.owner.earned)||0) - before.owner;
      return { total, bad };
    }""")
    check('💰 توزيع 1000: كل مساهم ياخد حسب مساهمته، والمجموع 1000', abs(r['total'] - 1000) < 1e-6 and r['bad'] == 0, r)

    # «حساب لله» على المساهم التالت
    await page.click('.tabBtn[data-tab="shareholders"]'); await page.wait_for_timeout(300)
    pid = await page.evaluate("DATA.shareholders.sectionA.find(p => p.name === 'شريك تجربة 3').id")
    await page.select_option('#charityPartnerSel', pid, force=True)
    await page.evaluate("activateCharity()"); await page.wait_for_timeout(300)
    r = await page.evaluate("""(pid) => {
      const sh = DATA.shareholders, A = sh.sectionA.filter(p => p._linkedTo !== 'owner');
      const before = Object.fromEntries(A.map(p => [p.id, Number(p.earned)||0])); before.owner = Number(sh.sectionB.owner.earned)||0;
      const sp = computeSectionSplit(); const T = A.reduce((t, p) => t + Math.max(Number(p.contribution)||0, 0), 0);
      distributeProfit(1000, todayLocal(), 'test', 'T2');
      const d = sh.distributions.find(x => x.sourceId === 'T2');
      const got = id => (id === 'owner' ? Number(sh.sectionB.owner.earned)||0 : Number(A.find(p => p.id === id).earned)||0) - before[id];
      const c = Math.max(Number(A.find(p => p.id === pid).contribution)||0, 0);
      const expCharity = 1000 * ((sp.aPct - 10) / 100 * c / T + 0.10 + sp.bPct / 100 / 2);
      let total = got('owner'); A.forEach(p => total += got(p.id));
      const gaveSum = Object.values(d.charity.gave).reduce((t, x) => t + x, 0);
      return { active: !!d.charity, total, charity: got(pid), expCharity, owner: got('owner'), expOwner: 1000 * sp.bPct / 100 / 2, gaveSum, recv: d.charity.fixedAmount + d.charity.bAmount };
    }""", pid)
    check('🤲 حساب لله: 10% ثابتة + نص القسم التاني + نصيبه كمساهم', r['active'] and abs(r['charity'] - r['expCharity']) < 1e-6, r)
    check('🤲 حساب لله: حصة صاحب المشروع بقت النص، والمجموع لسه 1000', abs(r['owner'] - r['expOwner']) < 1e-6 and abs(r['total'] - 1000) < 1e-6, r)
    check('🤲 مجموع اللي اتنازل عنه كل مساهم = اللي وصل لحساب لله', abs(r['gaveSum'] - r['recv']) < 1e-6, r)

    # كشف الحساب: من البداية لحد النهارده
    r = await page.evaluate("""() => {
      const sh = DATA.shareholders, from = '2000-01-01', to = todayLocal();
      const ids = ['owner'].concat(sh.sectionA.filter(p => p._linkedTo !== 'owner').map(p => p.id));
      let netSum = 0, proj = 0, capBad = [], htmlOk = true;
      ids.forEach(id => {
        const S = buildStatementData(id, from, to); if(!S){ htmlOk = false; return; }
        netSum += S.net; proj = S.R.projSales + S.R.projExp;
        if(S.cap){ const c = S.cap; const moves = c.carried + c.added + c.withdrawn + c.other; if(Math.abs(c.opening + moves - c.closing) > 1e-6) capBad.push(id); }
        try{ if(!statementHTML(S)) htmlOk = false; }catch(e){ htmlOk = false; }
      });
      return { netSum, proj, capBad, htmlOk, n: ids.length };
    }""")
    check(f'📄 كشف حساب {r["n"]} أشخاص: مجموع أرباحهم = ربح المشروع كله', abs(r['netSum'] - r['proj']) < 1e-6 and r['htmlOk'], r)
    check('📄 كشف الحساب: رأس مال البداية + الحركات = رأس مال النهاية', not r['capBad'], r)
    check('💰 من غير أخطاء', not errs, errs)
    await ctx.close()

def _close(a, b, tol=1e-6):
    """مقارنة بيانات مع سماحية صغيرة في الكسور"""
    if isinstance(a, bool) or isinstance(b, bool): return a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)): return abs(a - b) <= tol
    if type(a) != type(b): return False
    if isinstance(a, dict): return set(a) == set(b) and all(_close(a[k], b[k], tol) for k in a)
    if isinstance(a, list): return len(a) == len(b) and all(_close(x, y, tol) for x, y in zip(a, b))
    return a == b

async def t_ship(b):
    """🚚 «ما دفعه العميل للشحن» بيدخل الربح مرة واحدة بس + تصحيح البيعات اللي اتسجلت قبل التصليح"""
    ctx, page, errs, info = await seeded(b)
    r = await page.evaluate("""() => {
      DATA.readyPerfumes.push({ id:'rpS', oilName:'زيت تجربة 1', percent:20, bottleName:'30 مل', ml:30, oilGrams:0, alcoholMl:0, useSticker:false, unitCost:60, count:10, remaining:10, dateMade:todayLocal() });
      if(!DATA.customers.length) DATA.customers.push({ id:'cS1', name:'عميل تجربة', phone:'01000000000' });
      saveData(DATA); populateSelects();
      const set = (id, v) => { const e = document.getElementById(id); e.value = v; e.dispatchEvent(new Event('input', {bubbles:true})); e.dispatchEvent(new Event('change', {bubbles:true})); };
      setSaleMode('ready'); set('readyPerfumeSaleSelect', 'rpS'); set('saleQty', 1); set('salePrice', 300);
      set('customerSelect', DATA.customers[0].id); set('saleStatus', 'منتهي'); set('shippingCostTotal', 70); set('shippingPaidByCustomer', 50);
      const c = computeReadySale();
      const sh = DATA.shareholders, earned = () => sh.sectionA.reduce((t, p) => t + (Number(p.earned)||0), 0) + (Number(sh.sectionB.owner.earned)||0) + (Number(sh.sectionB.investor.earned)||0);
      const e0 = earned();
      window._pendingSale = null; previewSale(); confirmSale();
      const s = DATA.sales[DATA.sales.length - 1];
      return { profit: c.profit, total: c.totalSalePrice, cost: c.totalCost, saved: s.profit, mark: s.shipCalc, dist: earned() - e0, sid: s.id };
    }""")
    check('🚚 الشحن: الربح = 300 + 50 (دفعهم العميل للشحن) − 60 − 70 (الشحن كامل) = 220', abs(r['profit'] - 220) < 1e-9 and abs(r['saved'] - 220) < 1e-9 and abs(r['total'] - 350) < 1e-9 and abs(r['cost'] - 130) < 1e-9, r)
    check('🚚 الشحن: اللي اتوزع على المساهمين = الربح بالظبط', abs(r['dist'] - 220) < 1e-6 and r['mark'] == 2, r)
    # بيعة «قديمة»: نرجّعها للحساب الغلط زي ما كانت بتتسجل قبل التصليح (الربح زيادة 50 ومتوزع كده)، وبعدين نصححها
    before = await page.evaluate("JSON.stringify({ sh: DATA.shareholders, ev: (DATA.paymentEvents||[]).filter(e => e.saleId === '%s') })" % r['sid'])
    r2 = await page.evaluate("""(sid) => {
      const s = DATA.sales.find(x => x.id === sid), k = (s.profit + 50) / s.profit;
      _scaleSaleDistributions(sid, k); (DATA.paymentEvents || []).forEach(e => { if(e.saleId === sid) e.profitShare *= k; });
      s.cost -= 50; s.profit += 50; if(s.rev) s.rev.unitCost -= 50; delete s.shipCalc;
      saveData(DATA); showTab('log');
      const ban = document.getElementById('shipFixBanner');
      return { flagged: shipDoubleSales().length, banner: ban && !ban.hidden ? ban.innerText : '' };
    }""", r['sid'])
    check('🚚 البيعة اللي اتسجلت بالحساب القديم بتظهر بتنبيه في سجل المبيعات', r2['flagged'] == 1 and '50' in r2['banner'], r2)
    await page.evaluate("void fixShipDoubleAll()"); await page.wait_for_timeout(700)
    after = await page.evaluate("JSON.stringify({ sh: DATA.shareholders, ev: (DATA.paymentEvents||[]).filter(e => e.saleId === '%s') })" % r['sid'])
    r3 = await page.evaluate("(sid) => { const s = DATA.sales.find(x => x.id === sid); return { profit: s.profit, cost: s.cost, mark: s.shipCalc, left: shipDoubleSales().length, banner: !document.getElementById('shipFixBanner').hidden }; }", r['sid'])
    check('🚚 «صحّح الحساب»: الربح رجع 220، وأرصدة المساهمين وكشوفهم رجعت زي التسجيل الصح بالظبط', abs(r3['profit'] - 220) < 1e-9 and abs(r3['cost'] - 130) < 1e-9 and r3['mark'] == 2 and r3['left'] == 0 and not r3['banner'] and _close(json.loads(after), json.loads(before)), r3)
    check('🚚 من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_fast_open(b):
    store = {'tayyib_sync/_config': {'activeCode': 'X'}}
    ctx, page, errs = await open_app(b, store=store)
    await login(page)
    await page.evaluate(SEED); await page.wait_for_timeout(2500)
    snap = await page.evaluate("JSON.stringify(window.__STORE)")
    await ctx.close()
    known = """window.__USER = {email:'test@example.com', uid:'UID_TEST_123'};
      try{ localStorage.setItem('tayyib_auth_ok_v1', JSON.stringify({uid:'UID_TEST_123', email:'test@example.com', at:Date.now()}));
           localStorage.setItem('tayyib_last_active', String(Date.now())); localStorage.setItem('tayyib_sync_code', 'X'); }catch(e){}"""
    ctx, page, errs = await open_app(b, store=json.loads(snap), init=known + "window.__LAT = 3000;")
    check('⚡ جهاز معروف: التطبيق بيفتح على طول (والسيرفر بياخد 3 ثواني)', not await page.evaluate(GATE))
    st = ''
    for _ in range(30):
        await page.wait_for_timeout(500)
        st = await page.evaluate("document.getElementById('syncStatus').innerText")
        if 'متزامن' in st: break
    check('⚡ المزامنة بتكمل في الخلفية', 'متزامن' in st and await page.evaluate("DATA.sales.length > 0"), st)
    check('⚡ من غير أخطاء', not errs, errs)
    await ctx.close()
    ctx, page, errs = await open_app(b, store=json.loads(snap), init=known, mode='denied')
    await page.wait_for_timeout(600)
    check('⚡ جهاز معروف بس الصلاحية اتشالت → بيتقفل فوراً', await page.evaluate(view('authDenied')) and await page.evaluate("localStorage.getItem('tayyib_auth_ok_v1') === null"))
    await ctx.close()

async def t_compression(b):
    ctx, page, errs, info = await seeded(b)
    doc = await page.evaluate("window.__STORE['tayyib_sync/X']")
    check('🗜 مستند السحابة مضغوط (jsonz)', isinstance(doc.get('jsonz'), str) and doc.get('enc') == 'gzip-b64', list(doc))
    same = await page.evaluate("(async () => { const d = window.__STORE['tayyib_sync/X']; return (await gunzipFromB64(d.jsonz)) === JSON.stringify(DATA); })()")
    check('🗜 فك الضغط بيرجّع نفس البيانات بالظبط', same)
    check('🗜 json العادي لسه بيتكتب للنسخ القديمة (طول ما الحجم صغير)', isinstance(doc.get('json'), str))
    big = await page.evaluate("""(async () => { const p = await cloudPayload('{"a":"' + 'ب'.repeat(400000) + '"}'); return { plain: 'json' in p, z: typeof p.jsonz === 'string' }; })()""")
    check('🗜 بيانات كبيرة (أكتر من 600 ك.ب) → مضغوطة بس', big == {'plain': False, 'z': True}, big)
    for i in range(34):
        await page.evaluate(f"saveCloudHistory(syncDocRef(), JSON.stringify(DATA), {i}, 'اختبار', true)")
        await page.wait_for_timeout(15)
    await page.wait_for_timeout(400)
    n = await page.evaluate("Object.keys(window.__STORE).filter(k => k.startsWith('tayyib_sync/X/history/')).length")
    check('🧾 سجل السحابة بيحتفظ بآخر 30 نسخة بس', n == 30, n)
    # جهاز جديد: المستند مضغوط بس
    z = doc['jsonz']; sales = await page.evaluate("DATA.sales.length")
    await ctx.close()
    ctx, page, errs = await open_app(b, store={'tayyib_sync/_config': {'activeCode': 'Z'}, 'tayyib_sync/Z': {'jsonz': z, 'enc': 'gzip-b64', 'rev': 5}})
    await login(page); await page.wait_for_timeout(800)
    check('🗜 جهاز جديد بيقرا مستند مضغوط بس', await page.evaluate("DATA.sales.length") == sales)
    check('🗜 من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_dates(b):
    async def clock(pg): await pg.clock.install(time="2026-12-05T00:30:00+02:00")
    ctx, page, errs = await open_app(b, ctx_opts={'timezone_id': 'Africa/Cairo'}, before_goto=clock)
    await login(page)
    r = await page.evaluate("({ local: todayLocal(), utc: new Date().toISOString().slice(0,10), sale: document.getElementById('saleDate').value, m0: _stmtMonthRange(0), m1: _stmtMonthRange(-1) })")
    check('📅 12:30 بالليل في القاهرة → النهارده 5 ديسمبر (مش 4 زي جرينتش)', r['local'] == '2026-12-05' and r['utc'] == '2026-12-04' and r['sale'] == '2026-12-05', r)
    check('📅 فترات كشف الحساب بتوقيت مصر', r['m0'] == {'from': '2026-12-01', 'to': '2026-12-05'} and r['m1'] == {'from': '2026-11-01', 'to': '2026-11-30'}, r)
    await ctx.close()

async def t_danger(b):
    ctx, page, errs, info = await seeded(b)
    check('⚠️ زرار «إعادة ضبط» مش في الهيدر', await page.evaluate("!document.querySelector('header [onclick=\"resetData()\"]')"))
    await page.click('.tabBtn[data-tab="sync"]'); await page.wait_for_timeout(200)
    check('⚠️ مقفول لحد ما تكتب «امسح»', await page.evaluate("document.getElementById('resetBtn').disabled"))
    await page.fill('#resetConfirmInput', 'امسحي')
    check('⚠️ كلمة غلط → يفضل مقفول', await page.evaluate("document.getElementById('resetBtn').disabled"))
    check('⚠️ «بيانات تجربة» برّه تبويب التحليل ومقفولة لحد ما تكتب «تجربة»', await page.evaluate("!document.querySelector('#tab-analysis [onclick=\"generateTestData()\"]') && document.getElementById('testDataBtn').disabled"))
    await page.fill('#resetConfirmInput', 'امسح'); await page.click('#resetBtn'); await page.wait_for_timeout(500)
    check('⚠️ بعد «امسح» → إعادة الضبط اشتغلت', await page.evaluate("DATA.sales.length") == 0)
    await ctx.close()

async def t_lock(b):
    idle = "try{ var s = sessionStorage.getItem('__setIdle'); if(s){ localStorage.setItem('tayyib_last_active', s); sessionStorage.removeItem('__setIdle'); } }catch(e){}"
    ctx, page, errs = await open_app(b, store={'tayyib_sync/_config': {'activeCode': 'X'}}, init=idle)
    await login(page)
    check('🔒 بصمة الباسورد اتحفظت (من غير الباسورد نفسه)', await page.evaluate("(() => { const s = JSON.parse(localStorage.getItem('tayyib_lock_v1') || 'null'); return !!(s && s.hash && s.salt) && !JSON.stringify(s).includes('good'); })()"))
    await page.evaluate("lockApp('', true)"); await page.wait_for_timeout(200)
    check('🔒 «اقفل دلوقتي» → شاشة القفل', await page.evaluate(view('authLockedView')))
    await page.fill('#lockPassword', 'bad'); await page.click('#lockBtn'); await page.wait_for_timeout(700)
    check('🔒 باسورد غلط → يفضل مقفول', await page.evaluate(view('authLockedView')))
    await page.fill('#lockPassword', 'good'); await page.click('#lockBtn'); await page.wait_for_timeout(700)
    check('🔒 باسورد صح → يفتح', not await page.evaluate(GATE))
    await page.evaluate("sessionStorage.setItem('__setIdle', String(Date.now() - 31 * 60000))")
    await page.reload(); await page.wait_for_timeout(1100)
    check('🔒 فتحته بعد 31 دقيقة من غير استخدام → مقفول', await page.evaluate(view('authLockedView')))
    await page.evaluate("firebase.auth = undefined")   # كأن مفيش نت
    await page.fill('#lockPassword', 'good'); await page.click('#lockBtn'); await page.wait_for_timeout(700)
    check('🔒 الفتح بيشتغل من غير نت (بالبصمة اللي على الجهاز)', not await page.evaluate(GATE))
    check('🔒 من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_wipe(b):
    ctx, page, errs = await open_app(b, store={'tayyib_sync/_config': {'activeCode': 'X'}}, init="try{ localStorage.setItem('other_app_key', 'keep'); }catch(e){}")
    await login(page)
    await page.evaluate(SEED); await page.wait_for_timeout(2500)
    await page.evaluate("authLogoutAndWipe()"); await page.wait_for_timeout(1500)
    r = await page.evaluate("({ keys: Object.keys(localStorage), sales: (JSON.parse(localStorage.getItem('tayyib_inventory_app_v2') || '{}').sales || []).length })")
    check('🧹 «خروج ومسح الجهاز»: بيانات التطبيق اتمسحت', r['sales'] == 0 and not any(k.startswith('tayyib') and k not in ('tayyib_inventory_app_v2', 'tayyib_local_meta') for k in r['keys']), r)
    check('🧹 مفاتيح التطبيقات التانية على نفس الموقع ما اتلمستش', 'other_app_key' in r['keys'], r)
    check('🧹 رجع لشاشة الدخول، والسحابة لسه فيها البيانات', await page.evaluate(view('authLogin')) and await page.evaluate("'tayyib_sync/X' in window.__STORE"))
    await ctx.close()


async def t_space(b):
    # 🆕 النسخة الجديدة (?new=1): كل حاجة صفر، نفس الأنظمة، ومنفصلة تماماً عن الأساسية
    ctx, page, errs, info = await seeded(b)
    MAIN = "({ ls: localStorage.getItem('tayyib_inventory_app_v2'), cloud: JSON.stringify(window.__STORE['tayyib_sync/X'].jsonz), calc: JSON.stringify(window.__STORE['perfume_calc/main-data'] || null) })"
    await page.evaluate("window.__STORE['perfume_calc/main-data'] = { rollOns:[{ name:'أصلي', oil:'زيت تجربة 1', size:'6 مل' }], sprays:[], stands:[] }")
    before = await page.evaluate(MAIN)
    check('🆕 الأساسية: من غير علامة «نسخة جديدة»', await page.evaluate("getComputedStyle(document.querySelector('.space-tag')).display === 'none' && !DATA._space"))
    await page.evaluate('switchSpace()'); await page.wait_for_timeout(2500)
    r = await page.evaluate("""() => { const nums = []; const walk = (o, k) => { if(typeof o === 'number'){ if(o) nums.push(k + '=' + o); } else if(o && typeof o === 'object') Object.entries(o).forEach(([a, v]) => walk(v, k + '.' + a)); };
      ['bottles','oils','materials','equipment','supplies','baliTypes','bali','agingTypes','shareholders','capitalData','woodBalance','stickerBalance'].forEach(k => walk(DATA[k], k));
      return { url:location.search, title:document.title, tag:getComputedStyle(document.querySelector('.space-tag')).display, man:document.querySelector('link[rel=manifest]').getAttribute('href'), gate:getComputedStyle(document.getElementById('authGate')).display,
        nums, lists:['sales','customers','expenses','cashAdjustments','debts','paymentEvents','plannedPurchases','baliMixes','baliBatches','standBatches','readyPerfumes','agingUnits','adCampaigns'].map(k => (DATA[k] || []).length),
        cap:computeTotalCapital(), acc:DATA.shareholders.sectionA.map(p => p.name), stands:Object.keys(DATA.standTypes).length, ch:!!charityActiveFor(todayLocal()), cloud:Object.keys(window.__STORE), code:syncCode, calc:document.getElementById('calcHost').shadowRoot.textContent.includes('أصلي') }; }""")
    check('🆕 بتفتح بنفس الدخول، وعنوانها وأيقونتها مختلفين', r['url'] == '?new=1' and 'نسخة جديدة' in r['title'] and r['tag'] != 'none' and r['man'] == 'manifest-new.webmanifest' and r['gate'] == 'none', r)
    check('🆕 كل الأرقام صفر، ومفيش أي عمليات أو عملاء', r['nums'] == ['shareholders.charity.fixedPct=10'] and not any(r['lists']) and r['cap'] == 0, (r['nums'], r['lists'], r['cap']))
    check('🆕 الأنظمة موجودة: أنواع الاستندات، وحساب لله مفعّل', r['stands'] == 5 and r['ch'] and r['acc'] == ['مازن', 'العزيز'], r)
    check('🆕 مستند منفصل في السحابة، والحاسبة فاضية', 'tayyib_sync/_space_new' in r['cloud'] and not r['calc'], r)
    await page.evaluate("() => { for(const t of document.querySelectorAll('.tabBtn')) t.click(); }")
    a = await page.evaluate("""() => { const P = n => DATA.shareholders.sectionA.find(p => p.name === n), e = () => [P('العزيز').earned, DATA.shareholders.sectionB.owner.earned, (P('شريك') || {}).earned || 0];
      document.getElementById('newPartnerName').value = 'شريك'; document.getElementById('newPartnerContribution').value = '1000'; addPartnerA();
      DATA.cashAdjustments.push({ id:'c1', date:todayLocal(), amount:1000, type:'in', description:'x' });
      const sp = computeSectionSplit(); distributeProfit(1000, todayLocal(), 'sale', 't1'); const out = { sp, e:e() }; reverseDistribution('sale', 't1'); out.back = e(); saveData(DATA); return out; }""")
    b2 = a['sp']['bPct'] * 10
    check('🆕 التوزيع بنفس القاعدة: 10% + نص القسم الثاني لله، والباقي للشريك، والمجموع = الربح', abs(a['e'][0] - (100 + b2 / 2)) < .01 and abs(a['e'][1] - b2 / 2) < .01 and abs(sum(a['e']) - 1000) < .01 and all(abs(x) < 1e-6 for x in a['back']), a)
    await page.wait_for_timeout(2500)
    after = await page.evaluate(MAIN); doc = await page.evaluate("window.__STORE['tayyib_sync/_space_new']")
    check('🆕 شغل النسخة الجديدة ما غيّرش ولا حرف في الأساسية (الجهاز والسحابة والحاسبة)', after['ls'] == before['ls'] and after['cloud'] == before['cloud'] and 'أصلي' in after['calc'], [before[k] == after[k] for k in ('ls', 'cloud', 'calc')])
    await page.reload(); await page.wait_for_timeout(1500)
    check('🆕 بعد إعادة الفتح بياناتها محفوظة والمقاسات لسه صفر', await page.evaluate("DATA.shareholders.sectionA.length === 3 && DATA.shareholders.sectionA.filter(p => p._linkedTo === 'owner').length === 1 && DATA.baliTypes['15 مل'] === 0 && DATA._space === 'new'"))
    await page.evaluate('switchSpace()'); await page.wait_for_timeout(1800)
    check('🆕 الرجوع للأساسية: كل بياناتها زي ما هي', await page.evaluate("DATA.sales.length") == info['sales'] and not await page.evaluate("DATA._space || DATA.shareholders.sectionA.some(p => p.name === 'شريك')"))
    check('🆕 الأساسية مستحيل تكتب في مكان الجديدة', await page.evaluate("(() => { const c = syncCode; syncCode = SPACE_DOC; const r = syncDocRef(); syncCode = c; return r === null; })()"))
    await page.evaluate("authLogoutAndWipe()"); await page.wait_for_timeout(1500)
    check('🆕 مسح الأساسية من الجهاز ما بيرجّعش بيانات الجديدة مكانها', await page.evaluate("DATA.sales.length === 0 && !DATA._space && !DATA.shareholders.sectionA.some(p => p.name === 'شريك') && !!localStorage.getItem('tayyib@new:tayyib_inventory_app_v2')"))
    check('🆕 من غير أخطاء', not errs, errs)
    await ctx.close()
    # جهاز تاني بيفتح النسخة الجديدة لأول مرة: بياخد بيانات السحابة من غير أسئلة ولا حسابات مكررة
    ctx, page, errs = await open_app(b, store={'tayyib_sync/_config': {'activeCode': 'X'}, 'tayyib_sync/_space_new': doc}, query='?new=1')
    await login(page); await page.wait_for_timeout(1800)
    check('🆕 جهاز تاني بياخد بيانات النسخة الجديدة من السحابة', await page.evaluate("DATA.shareholders.sectionA.map(p => p.name).join() === 'مازن,العزيز,شريك' && DATA.cashAdjustments.length === 1 && !('tayyib_sync/X' in window.__STORE)") and not errs, errs)
    await ctx.close()


async def t_card_search(b):
    # 🔍 خانة بحث جوه كل كارت فيه قايمة
    ctx, page, errs, info = await seeded(b)
    go = lambda t: page.evaluate(f"showTab('{t}')")
    miss = []
    for t in await page.evaluate("[...document.querySelectorAll('.tabBtn')].map(b => b.dataset.tab)"):
        await go(t); await page.wait_for_timeout(200)
        miss += await page.evaluate("""t => ['sale','calc','debts'].includes(t) ? [] : [...document.querySelectorAll('#tab-' + t + ' .card.cc')].filter(c => { const n = [...c.querySelectorAll('tr')].filter(r => r.cells.length > 1 && r.querySelector('td')).length;
          return n > 1 && !c.querySelector(':scope > .cs-box') && !c.querySelector('#customerSearch, #salesSearch'); }).map(c => t + ':' + c.querySelector('h2').textContent)""", t)
    check('🔍 كل كارت فيه قايمة جواه خانة بحث', not miss, miss)
    await go('inventory'); await page.wait_for_timeout(200)
    BOX = "[...document.querySelectorAll('#tab-inventory .card')].find(c => c.querySelector('#oilsTable'))"
    VIS = "[...document.querySelectorAll('#oilsTable tr')].filter(r => r.querySelector('td') && r.getClientRects().length).length"
    SET = "q => { const i = " + BOX + ".querySelector('.cs-box input'); i.value = q; i.dispatchEvent(new Event('input')); }"
    data = await page.evaluate("JSON.stringify(DATA)"); allv = await page.evaluate(VIS)
    await page.evaluate(SET, 'تجربة ٢')
    r = await page.evaluate("({ v:" + VIS + ", n:" + BOX + ".querySelector('.cs-n').textContent, other:document.querySelectorAll('#bottlesTable .cs-hide').length, heads:[...document.querySelectorAll('#oilsTable tr')].filter(r => !r.querySelector('td') && r.cells.length === 1 && r.getClientRects().length).length })")
    check('🔍 البحث بيصفّي الكارت ده بس، بالأرقام العربي، وعناوين الفئات الفاضية بتختفي', r == {'v': 1, 'n': '1 من 4', 'other': 0, 'heads': 1}, r)
    await page.evaluate("renderInventory()"); await page.wait_for_timeout(200)
    check('🔍 بعد إعادة رسم الجدول البحث لسه شغال', await page.evaluate(VIS) == 1)
    await page.evaluate(SET, 'مش موجود خالص')
    check('🔍 مفيش نتيجة: رسالة واضحة', await page.evaluate(VIS) == 0 and 'مفيش نتيجة' in await page.evaluate(BOX + ".querySelector('.cs-n').textContent"))
    await page.evaluate("showTab('cash'); showTab('inventory')"); await page.wait_for_timeout(200)
    check('🔍 الانتقال لتبويب تاني بيمسح البحث ويرجّع كل الصفوف، والبيانات ما اتغيّرتش', await page.evaluate(VIS) == allv and await page.evaluate("!document.querySelector('.cs-hide')") and await page.evaluate("JSON.stringify(DATA)") == data)
    # الرئيسية: طلب في قسم مقفول بيظهر في البحث، والقسم بيرجع مقفول
    await page.evaluate("""() => { const mk = (n, o) => { const s = JSON.parse(JSON.stringify(DATA.sales[0])); return Object.assign(s, { id:n, customer:n, customerId:null, status:'تجهيز', orderStatus:o, date:todayLocal(), isShareholder:false }); };
      DATA.sales.push(mk('منى سالم', 'لم يتم التأكيد'), mk('أحمد فؤاد', 'لم يتم التأكيد'), mk('كريم', 'تم التأكيد')); LS.setItem(DL_UNCONF_KEY, '1'); showTab('dashboard'); renderDashboard(); }"""); await page.wait_for_timeout(300)
    r = await page.evaluate("""async () => { const c = document.getElementById('dashDeliveryCard'), i = c.querySelector('.cs-box input'), w = () => new Promise(r => setTimeout(r, 150)), vis = () => [...c.querySelectorAll('.dl-list > *')].filter(x => x.getClientRects().length).map(x => x.textContent).join('|');
      const o = [document.getElementById('dlUnconfBox').open]; i.value = 'احمد'; i.dispatchEvent(new Event('input')); await w(); const t = vis(); o.push(document.getElementById('dlUnconfBox').open, t.includes('أحمد فؤاد'), t.includes('منى'), t.includes('كريم'));
      i.value = ''; i.dispatchEvent(new Event('input')); await w(); o.push(document.getElementById('dlUnconfBox').open, LS.getItem(DL_UNCONF_KEY)); return o; }""")
    check('🔍 مواعيد التسليم: بيلاقي الطلب في القسم المقفول (أ = ا) وبيرجّعه مقفول بعد البحث', r == [False, True, True, False, False, False, '1'], r)
    check('🔍 من غير أخطاء', not errs, errs)
    await ctx.close()
    # 📱 الموبايل: الصفوف بتبقى كروت، ولازم تختفي برضه في كل الجداول
    ctx, page, errs, info = await seeded(b, ctx_opts={'viewport': {'width': 390, 'height': 844}})
    bad = []
    for t in ['dashboard', 'inventory', 'aging', 'purchases', 'cash', 'shareholders', 'analysis', 'sync']:
        await page.evaluate(f"showTab('{t}')"); await page.wait_for_timeout(250)
        bad += await page.evaluate('''t => { const out = []; document.querySelectorAll('#tab-' + t + ' .cs-box').forEach(x => { const c = x.parentElement, i = x.querySelector('input'); uiOpenCard(c); i.value = 'كلمة مش موجودة'; i.dispatchEvent(new Event('input'));
          const v = [...c.querySelectorAll('.cs-hide')].filter(e => e.getClientRects().length).length, h = c.querySelectorAll('.cs-hide').length; if(v || !h) out.push([t, c.querySelector('h2').textContent, v, h]); }); return out; }''', t)
    check('🔍 موبايل: الصفوف المخفية مختفية فعلاً في كل الكروت', not bad, bad)
    await page.evaluate("showTab('inventory')"); await page.wait_for_timeout(250)
    await page.evaluate(SET, 'تجربة 2')
    check('🔍 موبايل: زيت واحد بس ظاهر، ومن غير زيادة عرض', await page.evaluate(VIS) == 1 and await page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1') and not errs, errs)
    await ctx.close()


async def t_ui(b):
    # 📱 موبايل 390: التنقل + آخر تبويب + الوضع الليلي + النوافذ + التراجع + ملاحظة البيعة
    ctx, page, errs, info = await seeded(b, ctx_opts={'viewport': {'width': 390, 'height': 844}})
    await page.evaluate("showTab('log')"); await page.wait_for_timeout(300)
    check('🧭 موبايل: شريط المجموعات تحت و«البيع» متعلّم', await page.evaluate("getComputedStyle(document.getElementById('groupBar')).display !== 'none' && document.querySelector('#groupBar [data-group=\"sales\"]').classList.contains('active')"))
    check('🧭 سجل المبيعات على الموبايل كروت', await page.evaluate("document.querySelectorAll('#salesTable .sale-card').length") > 0)
    await page.click('#groupBar [data-group="money"]'); await page.wait_for_timeout(300)
    check('🧭 الضغط على «الفلوس» بيفتح السيولة', await page.evaluate("currentTab()") == 'cash')
    await page.evaluate("showTab('shareholders')")
    # 🌙 على الموبايل زرار الوضع الليلي جوه قايمة الحساب (الصف اللي فوق بقى صف واحد)
    await page.click('#hdrAccountBtn'); await page.wait_for_timeout(200)
    await page.click('#menuThemeBtn'); await page.wait_for_timeout(200)
    await page.reload(); await page.wait_for_timeout(1500)
    check('🧭 بعد إعادة الفتح: نفس آخر تبويب', await page.evaluate("currentTab()") == 'shareholders')
    check('🌙 الوضع الليلي بيتحفظ', await page.evaluate("document.documentElement.dataset.theme") == 'dark')
    # 🪟 خانة المبلغ فيها تحقق
    await page.evaluate("delete window.__uiAuto; void (window.__p = uiPrompt('اكتب المبلغ:', '', { type:'amount' }).then(v => { window.__pv = v; }))")   # void: ما نستناش النافذة
    await page.wait_for_timeout(200)
    await page.fill('.ui-dialog input', 'abc'); await page.click('.ui-dialog button[type="submit"]'); await page.wait_for_timeout(150)
    err = await page.evaluate("document.querySelector('.ui-dialog .ui-err').textContent")
    check('🪟 حروف في خانة المبلغ → رسالة «اكتب رقم صحيح» والنافذة مفتوحة', 'رقم' in err and await page.evaluate("!!document.querySelector('.ui-dialog')"), err)
    await page.fill('.ui-dialog input', '١٥٠'); await page.click('.ui-dialog button[type="submit"]'); await page.wait_for_timeout(150)
    check('🪟 الأرقام العربي بتتقبل (١٥٠ → 150)', await page.evaluate("window.__pv") == '150')
    # ↩ المسح بتراجع
    n0 = await page.evaluate("DATA.customers.length")
    await page.evaluate("showTab('customers'); void removeCustomer(DATA.customers[0].id)"); await page.wait_for_timeout(300)
    n1 = await page.evaluate("DATA.customers.length")
    await page.click('.ui-toast button:not(.x)'); await page.wait_for_timeout(300)
    n2 = await page.evaluate("DATA.customers.length")
    check('↩ مسح عميل بيحصل على طول، و«تراجع» بيرجّعه', n1 == n0 - 1 and n2 == n0, (n0, n1, n2))
    # 📝 ملاحظة البيعة: بتتعدل وبتظهر وبيتبحث فيها
    sid = await page.evaluate("DATA.sales.find(s => s.orderStatus !== 'ملغي').id")
    await page.evaluate(f"window.__uiAuto = {{answer:'1'}}; openSaleEdit('{sid}'); document.getElementById('saleEditNotes').value = 'ملاحظة تجربة للبحث'; void saveSaleEdit()")
    await page.wait_for_timeout(400)
    check('📝 ملاحظة البيعة بتتحفظ من نافذة التعديل', await page.evaluate(f"DATA.sales.find(s => s.id === '{sid}').notes") == 'ملاحظة تجربة للبحث')
    await page.evaluate("showTab('log')"); await page.fill('#salesSearch', 'تجربة للبحث'); await page.evaluate("renderSalesLog()"); await page.wait_for_timeout(200)
    check('📝 البحث بيلاقي البيعة بالملاحظة، والملاحظة ظاهرة في الكارت', await page.evaluate("document.querySelectorAll('#salesTable .sale-card').length === 1 && document.querySelector('#salesTable .sc-note').textContent.includes('تجربة للبحث')"))
    check('📱 من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_chrome(b):
    """📏 الموبايل: الهيدر والتبويبات صف واحد، وبيختفي وانت نازل ويرجع وانت طالع"""
    ctx, page, errs, info = await seeded(b, ctx_opts={'viewport': {'width': 390, 'height': 844}})
    await page.evaluate("showTab('log')"); await page.wait_for_timeout(300)
    r = await page.evaluate("""() => { const h = document.querySelector('header').getBoundingClientRect(), n = document.getElementById('tabNav').getBoundingClientRect(), a = document.getElementById('hdrAccountBtn').getBoundingClientRect();
      const act = document.querySelector('#tabNav .tabBtn.active').getBoundingClientRect();
      return { hh: h.height, nTop: n.top, nBottom: n.bottom, accVisible: a.width > 0 && a.top >= 0 && a.bottom <= h.bottom + 1, overlap: !(act.right <= a.left || act.left >= a.right) }; }""")
    check('📏 الصف اللي فوق صف واحد (≤ 56px) والتبويبات جواه', r['hh'] <= 56 and r['nTop'] >= 0 and r['nBottom'] <= 60, r)
    check('📏 زرار الحساب ظاهر ومش راكب على التبويبات', r['accVisible'] and not r['overlap'], r)
    for _ in range(6): await page.mouse.wheel(0, 250); await page.wait_for_timeout(60)
    await page.wait_for_timeout(350)
    down = await page.evaluate("({ hidden: document.body.classList.contains('chrome-hidden'), top: document.querySelector('header').getBoundingClientRect().bottom })")
    check('📏 وانت نازل: الصف بيختفي (الشاشة كلها للمحتوى)', down['hidden'] and down['top'] <= 1, down)
    for _ in range(2): await page.mouse.wheel(0, -150); await page.wait_for_timeout(60)
    await page.wait_for_timeout(350)
    up = await page.evaluate("({ hidden: document.body.classList.contains('chrome-hidden'), bottom: document.querySelector('header').getBoundingClientRect().bottom })")
    check('📏 أول ما تطلع لفوق: الصف بيرجع', not up['hidden'] and up['bottom'] > 40, up)
    await page.set_viewport_size({'width': 1280, 'height': 860}); await page.wait_for_timeout(300)
    for _ in range(6): await page.mouse.wheel(0, 250); await page.wait_for_timeout(60)
    await page.wait_for_timeout(300)
    check('🖥 على الكمبيوتر الهيدر ثابت مش بيختفي', not await page.evaluate("document.body.classList.contains('chrome-hidden')"))
    check('📏 من غير أخطاء', not errs, errs)
    await ctx.close()

SALE_SET = """window.__set = (id, v) => { const e = document.getElementById(id); if(!e) return; if(e.type === 'checkbox') e.checked = !!v; else e.value = v;
  e.dispatchEvent(new Event('input', {bubbles:true})); e.dispatchEvent(new Event('change', {bubbles:true})); };"""

async def t_sale(b):
    """🛒 تسجيل البيع: حساب تلقائي، زرار تأكيد واحد، صفحة أقصر، بيفتكر آخر اختيارات، «بيعة تانية لنفس العميل»"""
    ctx, page, errs, info = await seeded(b, ctx_opts={'viewport': {'width': 390, 'height': 844}})
    await page.evaluate(SALE_SET + """
      DATA.readyPerfumes.push({ id:'rpS2', oilName:'زيت تجربة 2', percent:20, bottleName:'30 مل', ml:30, oilGrams:0, alcoholMl:0, useSticker:false, unitCost:60, count:20, remaining:20, dateMade:todayLocal() });
      if(DATA.customers.length < 2){ DATA.customers.push({ id:'cT1', name:'عميل تجربة أ', phone:'01000000001' }, { id:'cT2', name:'عميل تجربة ب', phone:'01000000002' }); }
      if(!(DATA.saleSources || []).length) DATA.saleSources = ['إعلانات فيسبوك', 'صديق', 'واتساب'];   // البيانات الوهمية الجديدة مفيهاش قايمة مصادر لحد إعادة الفتح
      saveData(DATA); populateSelects(); showTab('sale'); setSaleMode('ready');
      __set('readyPerfumeSaleSelect', 'rpS2'); __set('customerSelect', DATA.customers[1].id); __set('saleQty', 1); __set('salePrice', '');""")
    await page.wait_for_timeout(450)
    r = await page.evaluate("({ hint: document.getElementById('saleLiveSummary').innerText, dis: document.getElementById('confirmBtn').disabled })")
    check('🛒 السعر فاضي: «اكتب سعر البيع» وزرار التأكيد مقفول (عشان ما تتسجلش بيعة بصفر بالغلط)', 'سعر' in r['hint'] and r['dis'], r)
    await page.evaluate("__set('salePrice', 300)"); await page.wait_for_timeout(450)
    r = await page.evaluate("({ txt: document.getElementById('saleLiveSummary').innerText, dis: document.getElementById('confirmBtn').disabled, calc: getComputedStyle(document.getElementById('previewCalcBtn')).display })")
    check('🛒 الإجمالي والربح بيتحسبوا لوحدهم (300 / 240) وزرار «احسب» اختفى', '300' in r['txt'] and '240' in r['txt'] and not r['dis'] and r['calc'] == 'none', r)
    # البيعة المجانية: صفر مكتوب = مسموح
    await page.evaluate("__set('salePrice', 0)"); await page.wait_for_timeout(450)
    check('🛒 لو كتبت 0 (بيعة مجانية) التأكيد بيتفتح', not await page.evaluate("document.getElementById('confirmBtn').disabled"))
    # حساب قديم متخزن + غيّرت السعر من غير «احسب» → اللي يتسجل هو السعر الجديد
    src2 = await page.evaluate("Array.from(document.getElementById('saleSource').options).map(o => o.value).filter(v => v && v !== document.getElementById('saleSource').value)[0]")
    await page.evaluate("(src) => { __set('salePrice', 300); previewSale(); __set('salePrice', 350); __set('saleSource', src); }", src2)
    await page.wait_for_timeout(450)
    n0 = await page.evaluate("DATA.sales.length")
    await page.click('#confirmBtn'); await page.wait_for_timeout(600)
    r = await page.evaluate("(() => { const s = DATA.sales[DATA.sales.length - 1]; return { n: DATA.sales.length, price: s.salePrice, src: s.source, cust: s.customer, mode: saleMode, srcNow: document.getElementById('saleSource').value, rp: document.getElementById('readyPerfumeSaleSelect').value, price2: document.getElementById('salePrice').value }; })()")
    check('🛒 «تأكيد» بيسجّل بالسعر اللي في الخانة دلوقتي (350) مش حساب قديم', r['n'] == n0 + 1 and abs(r['price'] - 350) < 1e-9, r)
    check('🛒 بعد التأكيد: نوع البيعة والمصدر والصنف فضلوا زي ما هما، والسعر اتمسح', r['mode'] == 'ready' and r['src'] == src2 and r['srcNow'] == src2 and r['rp'] == 'rpS2' and r['price2'] == '', (r, src2))
    cust_name = r['cust']
    btn = await page.evaluate("Array.from(document.querySelectorAll('#uiToasts button')).map(x => x.textContent).join('|')")
    check('🛒 رسالة النجاح فيها «＋ بيعة تانية لنفس العميل»', 'بيعة تانية لنفس العميل' in btn, btn)
    await page.evaluate("(() => { const b = Array.from(document.querySelectorAll('#uiToasts button')).find(x => x.textContent.includes('بيعة تانية')); b.click(); })()")
    await page.wait_for_timeout(300)
    r = await page.evaluate("(() => { const s = document.getElementById('customerSelect'); return { name: s.options[s.selectedIndex] ? s.options[s.selectedIndex].textContent : '', tab: currentTab() }; })()")
    check('🛒 «بيعة تانية لنفس العميل» بيرجّع نفس العميل', r['name'] == cust_name and r['tab'] == 'sale', (r, cust_name))
    # الملاحظة بزرار، والسلة والعربون/الشحن مقفولين لحد ما تحتاجهم
    r = await page.evaluate("""(() => { const secs = Array.from(document.querySelectorAll('#tab-sale .sale-section'));
      const lab = m => secs.find(x => (x.querySelector('.sale-section-label') || {}).textContent.trim().startsWith(m));
      const notesField = document.getElementById('saleNotes').closest('.field');
      return { cart: lab('⑤').classList.contains('collapsed'), ship: lab('⑥').classList.contains('collapsed'), notesHidden: getComputedStyle(notesField).display === 'none', toggle: !!document.getElementById('saleNotesToggle') }; })()""")
    check('🛒 السلة والعربون/الشحن مقفولين، والملاحظة ورا زرار «📝 إضافة ملاحظة»', r['cart'] and r['ship'] and r['notesHidden'] and r['toggle'], r)
    await page.click('#saleNotesToggle'); await page.wait_for_timeout(150)
    check('🛒 زرار الملاحظة بيفتح الخانة', await page.evaluate("getComputedStyle(document.getElementById('saleNotes').closest('.field')).display !== 'none'"))
    # السلة: «تأكيد» بيعرض إجمالي السلة (والشحن مرة واحدة)
    await page.evaluate("__set('salePrice', 300); addCurrentLineToCart(); __set('saleQty', 2); __set('salePrice', 500); addCurrentLineToCart(); __set('shippingCostTotal', 70)")
    await page.wait_for_timeout(450)
    r = await page.evaluate("({ txt: document.getElementById('saleLiveSummary').innerText, dis: document.getElementById('confirmBtn').disabled })")
    check('🧺 السلة: الشريط بيعرض إجمالي السلة 800 وربحها 550 (800 − 180 − الشحن 70)', '800' in r['txt'] and '550' in r['txt'] and not r['dis'], r)
    n0 = await page.evaluate("DATA.sales.length")
    await page.click('#confirmBtn'); await page.wait_for_timeout(600)
    r = await page.evaluate("(() => { const s = DATA.sales[DATA.sales.length - 1]; return { n: DATA.sales.length, mode: s.mode, price: s.salePrice, profit: s.profit, cart: SALE_CART.length }; })()")
    check('🧺 السلة اتسجلت بيعة واحدة صح', r['n'] == n0 + 1 and r['mode'] == 'multi' and abs(r['price'] - 800) < 1e-9 and abs(r['profit'] - 550) < 1e-9 and r['cart'] == 0, r)
    # لو فيه غلطة (مفيش عميل): الرسالة بتظهر والبيعة ما بتتسجلش
    await page.evaluate("__set('salePrice', 200); document.getElementById('customerSelect').value = ''; window.__uiAlerts = [];")
    await page.wait_for_timeout(450)
    n0 = await page.evaluate("DATA.sales.length")
    await page.evaluate("saleConfirmNow()"); await page.wait_for_timeout(300)
    r = await page.evaluate("({ n: DATA.sales.length, alerts: (window.__uiAlerts || []).join(' | ') })")
    check('🛒 من غير عميل: رسالة «اختر العميل» ومفيش بيعة اتسجلت', r['n'] == n0 and 'العميل' in r['alerts'], r)
    # بعد إعادة الفتح: آخر اختيارات
    await page.reload(); await page.wait_for_timeout(1800)
    r = await page.evaluate("({ mode: saleMode, src: document.getElementById('saleSource').value })")
    check('🛒 بعد إعادة الفتح: نوع البيعة والمصدر زي آخر بيعة', r['mode'] == 'ready' and r['src'] == src2, (r, src2))
    h = await page.evaluate("showTab('sale'), document.getElementById('tab-sale').scrollHeight")
    check(f'🛒 صفحة تسجيل البيع على الموبايل أقصر ({h}px)', h < 2400, h)
    check('🛒 من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_link(b):
    """🔗 البيعة مربوطة بالعميل برقم ثابت: تغيير الاسم ما بيضيّعش رقمه ولا عنوانه ولا ديونه"""
    ctx, page, errs, info = await seeded(b, ctx_opts={'viewport': {'width': 390, 'height': 844}})
    js_ok = """() => {
      const cnt = {}; DATA.customers.forEach(c => { cnt[c.name] = (cnt[c.name] || 0) + 1; });
      const sales = DATA.sales.filter(s => !s.isShareholder && cnt[s.customer] === 1);
      const bad = sales.filter(s => { const c = DATA.customers.find(x => x.id === s.customerId); return !c || c.name !== s.customer; }).length;
      const debts = (DATA.debts || []).filter(d => cnt[d.customerName] === 1);
      const badD = debts.filter(d => { const c = DATA.customers.find(x => x.id === d.customerId); return !c || c.name !== d.customerName; }).length;
      return { sales: sales.length, bad, debts: debts.length, badD };
    }"""
    r = await page.evaluate(js_ok)
    check('🔗 البيعات الجديدة بتتسجل برقم العميل', r['sales'] > 0 and r['bad'] == 0, r)
    # بيانات قديمة: نشيل الأرقام ونعيد الفتح → الترحيل بيربطها بالاسم
    await page.evaluate("DATA.sales.forEach(s => delete s.customerId); (DATA.debts || []).forEach(d => { d.customerId = null; }); saveData(DATA);")
    await page.wait_for_timeout(300); await page.reload(); await page.wait_for_timeout(1800)
    r = await page.evaluate(js_ok)
    check('🔗 البيعات والديون القديمة بتتربط برقم العميل لوحدها (بالاسم لو مش متكرر)', r['sales'] > 0 and r['bad'] == 0 and r['badD'] == 0, r)
    # عميل عليه بيعات: نديله رقم وعنوان، وبعدين نغيّر اسمه من فورم العملاء
    cid = await page.evaluate("""() => { const cnt = {}; DATA.sales.forEach(s => { if(s.customerId) cnt[s.customerId] = (cnt[s.customerId] || 0) + 1; });
      const id = Object.keys(cnt).sort((a, b) => cnt[b] - cnt[a])[0]; const c = DATA.customers.find(x => x.id === id);
      c.phone = '01011112222'; c.area = 'منطقة تجربة'; c.street = 'شارع تجربة'; saveData(DATA); return id; }""")
    # بيعة بدفع جزئي → دين عليه (عشان نتأكد إن الدين بيمشي معاه)
    await page.evaluate(SALE_SET + f"""
      DATA.readyPerfumes.push({{ id:'rpL', oilName:'زيت تجربة 3', percent:20, bottleName:'30 مل', ml:30, oilGrams:0, alcoholMl:0, useSticker:false, unitCost:60, count:10, remaining:10, dateMade:todayLocal() }});
      populateSelects(); showTab('sale'); setSaleMode('ready');
      __set('readyPerfumeSaleSelect', 'rpL'); __set('customerSelect', '{cid}'); __set('saleQty', 1); __set('salePrice', 300);
      __set('partialPaymentToggle', true); __set('paidNowAmount', 100); saleConfirmNow();""")
    await page.wait_for_timeout(400)
    r = await page.evaluate(f"(() => {{ const d = (DATA.debts || []).filter(x => x.customerId === '{cid}'); return {{ n: d.length, rem: d.reduce((t, x) => t + (Number(x.remaining) || 0), 0) }}; }})()")
    check('🔗 الدين الجديد متسجل برقم العميل', r['n'] >= 1 and r['rem'] >= 200 - 1e-9, r)
    await page.evaluate(f"showTab('customers'); editCustomer('{cid}'); document.getElementById('customerFormName').value = 'اسم جديد تجربة'; saveCustomer();")
    await page.wait_for_timeout(300)
    r = await page.evaluate(f"""() => {{ const mine = DATA.sales.filter(s => s.customerId === '{cid}');
      const s = mine.find(x => x.orderStatus !== 'ملغي') || mine[0];
      return {{ n: mine.length, allNew: mine.every(x => x.customer === 'اسم جديد تجربة'), debts: (DATA.debts || []).filter(d => d.customerId === '{cid}').every(d => d.customerName === 'اسم جديد تجربة'),
        order: s ? buildOrderInfoText(s) : '' }}; }}""")
    check('🔗 تغيير اسم العميل: كل بيعاته وديونه أخدت الاسم الجديد', r['n'] > 0 and r['allNew'] and r['debts'], {k: v for k, v in r.items() if k != 'order'})
    dsum = await page.evaluate(f"(() => {{ const c = DATA.customers.find(x => x.id === '{cid}'); return (DATA.debts || []).filter(d => !d.settled && d.customerName === c.name).reduce((t, d) => t + (Number(d.remaining) || 0), 0); }})()")
    check('🔗 ديون العميل لسه ظاهرة باسمه الجديد في تبويب الديون', dsum >= 200 - 1e-9, dsum)
    check('🔗 بعد تغيير الاسم: «نسخ الطلب» لسه فيه رقمه وعنوانه', '01011112222' in r['order'] and 'شارع تجربة' in r['order'], r['order'][:300])
    sid = await page.evaluate(f"DATA.sales.find(s => s.customerId === '{cid}' && s.orderStatus !== 'ملغي').id")
    await page.evaluate(f"showTab('log'); openSaleEdit('{sid}')")
    check('🔗 نافذة تعديل البيعة بتختار نفس العميل بعد تغيير اسمه', await page.evaluate("document.getElementById('saleEditCustomer').value") == cid)
    await page.evaluate("closeSaleEdit()")
    # تغيير الاسم من التعديل السريع في الجدول
    await page.evaluate(f"showTab('customers'); inlineEditCustomer('{cid}')"); await page.wait_for_timeout(200)
    await page.evaluate(f"(() => {{ const row = document.getElementById('inline-row-{cid}'); row.querySelector('[data-field=\"name\"]').value = 'اسم تاني تجربة'; saveInlineEdit('{cid}'); }})()")
    await page.wait_for_timeout(200)
    r = await page.evaluate(f"DATA.sales.filter(s => s.customerId === '{cid}').every(x => x.customer === 'اسم تاني تجربة')")
    check('🔗 التعديل السريع للاسم بيوصل لكل البيعات', r)
    # عميلين بقوا بنفس الاسم: البيعة القديمة (من غير رقم) بتفضل للعميل بتاعها
    r = await page.evaluate(f"""() => {{
      const B = DATA.customers.find(c => c.id !== '{cid}' && DATA.customers.filter(x => x.name === c.name).length === 1);
      const base = DATA.sales.find(s => s.customerId === '{cid}');
      const legacy = Object.assign({{}}, base, {{ id: 'legacyT1', customer: B.name, items: null }}); delete legacy.customerId; legacy.salePrice = 0; legacy.profit = 0; legacy.cost = 0; legacy.orderStatus = 'ملغي';
      DATA.sales.push(legacy);
      const A = DATA.customers.find(c => c.id === '{cid}'); const old = A.name; A.name = B.name; propagateCustomerRename(A, old);
      const L = DATA.sales.find(s => s.id === 'legacyT1');
      return {{ legacyTo: L.customerId === B.id, aKeeps: DATA.sales.filter(s => s.customerId === '{cid}' && s.id !== 'legacyT1').every(s => s.customer === B.name), copyOk: (saleCustomerOf(L) || {{}}).id === B.id }};
    }}""")
    check('🔗 لو عميلين بقوا بنفس الاسم: البيعة القديمة بتفضل لصاحبها', r['legacyTo'] and r['aKeeps'] and r['copyOk'], r)
    # تعديل البيعة لعميل تاني: البيعة ودينها بيتنقلوا له
    r = await page.evaluate(f"""() => {{
      const s = DATA.sales.filter(x => x.customerId === '{cid}' && x.isPartialPayment && x.orderStatus !== 'ملغي').pop();
      const other = DATA.customers.find(c => c.id !== '{cid}' && c.name !== DATA.customers.find(x => x.id === '{cid}').name);
      window.__uiAuto = {{ answer:'1' }}; openSaleEdit(s.id); document.getElementById('saleEditCustomer').value = other.id; void saveSaleEdit();
      return {{ sid: s.id, oid: other.id, oname: other.name }};
    }}""")
    await page.wait_for_timeout(400)
    r2 = await page.evaluate(f"(() => {{ const s = DATA.sales.find(x => x.id === '{r['sid']}'); const d = (DATA.debts || []).find(x => x.saleId === s.id); return {{ sc: s.customerId, sn: s.customer, dc: d && d.customerId, dn: d && d.customerName }}; }})()")
    check('🔗 تعديل البيعة لعميل تاني: البيعة ودينها اتنقلوا له', r2['sc'] == r['oid'] and r2['sn'] == r['oname'] and r2['dc'] == r['oid'] and r2['dn'] == r['oname'], (r, r2))
    check('🔗 من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_readable(b):
    """📖 الواجهة السهلة: الجداول، الأقسام اللي بتتقفل، وقايمة ⋯"""
    ctx, page, errs, info = await seeded(b, ctx_opts=dict(viewport={'width':390,'height':844}, is_mobile=True, has_touch=True))
    await page.evaluate("showTab('inventory')"); await page.wait_for_timeout(300)
    r = await page.evaluate("""() => {
      const t = document.getElementById('oilsTable');
      const labels = Array.from(t.querySelectorAll('td[data-label]')).map(td => td.dataset.label);
      return { groups: t.querySelectorAll('tr.tbl-group').length, heads: t.querySelectorAll('tr.tbl-head').length, bad: labels.filter(l => /زيت —|جنيه[)]/.test(l)).length, n: labels.length };
    }""")
    check('📖 جدول الزيوت: عناوين الفئات بقت عناوين مش أسماء خانات', r['groups'] >= 1 and r['heads'] >= 1 and r['bad'] == 0 and r['n'] > 0, r)
    r = await page.evaluate("""() => {
      const c = Array.from(document.querySelectorAll('#tab-inventory .card.cc')).find(x => x.querySelector('#equipmentTable'));
      const closed0 = c.classList.contains('cc-closed');
      c.querySelector(':scope > h2').click();
      const open1 = !c.classList.contains('cc-closed');
      const saved = JSON.parse(localStorage.getItem('tayyib_ui_cards') || '{}')[c.dataset.ccKey];
      c.querySelector(':scope > h2').click();
      document.getElementById('equipmentTable').scrollIntoView();
      return { closed0, open1, saved, openAgain: !c.classList.contains('cc-closed') };
    }""")
    check('📂 قسم المعدات مقفول أول مرة، وبيتفتح من عنوانه، والاختيار بيتحفظ', r['closed0'] and r['open1'] and r['saved'] == 1, r)
    check('📂 لو الكود راح لحاجة جوه قسم مقفول، القسم بيتفتح لوحده', r['openAgain'], r)
    await page.evaluate("showTab('shareholders')"); await page.wait_for_timeout(300)
    r = await page.evaluate("""() => {
      const td = document.querySelector('#sectionATable td:has(.act-more)');
      if(!td) return null;
      const vis = Array.from(td.querySelectorAll(':scope > .btn')).filter(x => getComputedStyle(x).display !== 'none');
      return { visible: vis.length, hidden: td.querySelectorAll('.act-hide').length, delHidden: !!td.querySelector('.btn.danger.act-hide') };
    }""")
    check('⋯ سطر المساهم: 3 زراير ظاهرة بس، و«حذف» جوه القايمة', r and r['visible'] == 3 and r['hidden'] >= 2 and r['delHidden'], r)
    check('📖 من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_compact(b):
    """📐 مساحة أقل: هيدر أقصر، قايمة بتتصغّر، وتسجيل البيع مضغوط"""
    ctx, page, errs, info = await seeded(b, ctx_opts=dict(viewport={'width':1366,'height':860}))
    await page.evaluate("showTab('sale')"); await page.wait_for_timeout(200)
    r = await page.evaluate("({ h: document.querySelector('header').getBoundingClientRect().height, side: document.getElementById('tabNav').getBoundingClientRect().width, inp: document.getElementById('saleDate').getBoundingClientRect().height, conf: document.getElementById('confirmBtn').getBoundingClientRect().bottom })")
    check('📐 الكمبيوتر: الهيدر ≤ 46px والقايمة ≤ 200px وخانات البيع ≤ 34px', r['h'] <= 46 and r['side'] <= 200 and r['inp'] <= 34, r)
    check('📐 الكمبيوتر: زرار «تأكيد البيع» باين في أول شاشة من غير نزول', r['conf'] <= 860, r)
    r = await page.evaluate("""() => { const R = el => el.getBoundingClientRect(); const secs = Array.from(document.querySelectorAll('#tab-sale > .card > .sale-section')).filter(x => x.offsetParent);
      const [a, b, c, d] = secs.map(R); return { n: secs.length, row1: Math.abs(a.top - b.top) < 2 && a.left > b.left, row2: Math.abs(c.top - d.top) < 2 && c.left > d.left }; }""")
    check('📐 تسجيل البيع على الكمبيوتر: ① جنب ②، و③ جنب ④', r['row1'] and r['row2'], r)
    await page.click('#navMiniBtn'); await page.wait_for_timeout(200)
    r = await page.evaluate("({ w: document.getElementById('tabNav').getBoundingClientRect().width, saved: localStorage.getItem('tayyib_nav_mini') })")
    check('📐 «تصغير القايمة» بيخليها أيقونات بس وبيتحفظ', r['w'] <= 60 and r['saved'] == '1', r)
    check('📐 من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_purch_cust(b):
    """🛒 المشتريات (الترتيب + السعر التلقائي) و🏙 محافظة العميل"""
    ctx, page, errs, info = await seeded(b)
    await page.evaluate("showTab('purchases')"); await page.wait_for_timeout(200)
    r = await page.evaluate("""() => { const cards = Array.from(document.querySelectorAll('#tab-purchases > .card'));
      const t = c => (c.querySelector('h2')||{}).textContent || '';
      return { first: t(cards[0]), plannedIdx: cards.findIndex(c => t(c).includes('قائمة الشراء')) }; }""")
    check('🛒 «تسجيل عملية شراء» أول حاجة في المشتريات، والقايمة المخططة بعدها', 'تسجيل عملية شراء' in r['first'] and r['plannedIdx'] == 1, r)
    r = await page.evaluate("""async () => {
      const name = Object.keys(DATA.oils)[0]; const o = DATA.oils[name];
      o.pricePerGram = 2; const g0 = o.remainingGrams;
      const ck = document.getElementById('plannedLinkStock'); ck.checked = true; togglePlannedStockFields();
      document.getElementById('plannedInvType').value = 'oil'; populatePlannedItems();
      document.getElementById('plannedInvItem').value = name;
      const q = document.getElementById('plannedQty'); q.value = '100'; q.dispatchEvent(new Event('input'));
      const auto = document.getElementById('plannedAutoPrice').value;
      document.getElementById('plannedAmount').value = '150';
      addPlannedPurchase();
      const it = DATA.plannedPurchases[DATA.plannedPurchases.length - 1];
      const keepsManual = it.expectedAmount === 150 && plannedAutoExpected(it) === 200;
      const tableAuto = document.getElementById('plannedPurchasesTable').textContent.includes('200');
      window.__uiAuto = { answer: '300' };   // السعر الفعلي، والكمية بتاخد نفس الإجابة → 300 جم
      await markPlannedPurchaseDone(it.id);
      await new Promise(r => setTimeout(r, 50));
      return { auto, keepsManual, tableAuto, grams: o.remainingGrams - g0, price: o.pricePerGram, g0, gone: !DATA.plannedPurchases.find(x => x.id === it.id) };
    }""")
    exp_price = (r['g0'] * 2 + 300) / (r['g0'] + 300) if r['g0'] >= 0 else 1
    check('🤖 السعر المتوقع التلقائي = آخر سعر في المخزون × الكمية (2 × 100 = 200)، وخانة المتوقع اليدوي لسه موجودة', '200' in r['auto'] and r['keepsManual'] and r['tableAuto'], r)
    check('🤖 «تم الشراء» بالسعر الفعلي: الكمية اتضافت للمخزون وسعره اتعدّل بالمتوسط المرجّح', r['gone'] and abs(r['grams'] - 300) < 1e-9 and abs(r['price'] - exp_price) < 1e-9, r)
    await page.evaluate("showTab('customers')"); await page.wait_for_timeout(200)
    r = await page.evaluate("""() => {
      const labels = Array.from(document.querySelectorAll('#tab-customers .card .field > label')).map(l => l.textContent.trim());
      document.getElementById('customerFormName').value = 'عميل المحافظة';
      setCustomerGov('الجيزة');
      saveCustomer();
      const c = DATA.customers.find(x => x.name === 'عميل المحافظة');
      document.getElementById('customerSearch').value = 'الجيزة'; renderCustomers();
      const found = document.getElementById('customersTable').textContent.includes('عميل المحافظة');
      document.getElementById('customerSearch').value = ''; renderCustomers();
      const s = DATA.sales[0]; const old = s.customer; const oldCid = s.customerId;
      s.customer = c.name; s.customerId = c.id; c.area = 'الدقي'; c.street = 'التحرير';
      const txt = buildOrderInfoText(s);
      s.customer = old; s.customerId = oldCid;
      return { order: labels.includes('المحافظة') && (labels[labels.indexOf('المحافظة') + 1] || '').startsWith('العنوان'), gov: c.governorate, found, addr: txt.split('\\n').find(l => l.startsWith('📍')) };
    }""")
    check('🏙 خانة «المحافظة» قبل «العنوان» وبتتحفظ وبيتبحث فيها', r['order'] and r['gov'] == 'الجيزة' and r['found'], r)
    check('🏙 العنوان في نسخ الطلبية بيبدأ بالمحافظة', r['addr'] == '📍 العنوان: الجيزة — الدقي — التحرير', r)
    await page.evaluate("showTab('log')"); await page.wait_for_timeout(300)
    r = await page.evaluate("""async () => {
      const raw = Array.from(document.querySelectorAll('select')).filter(s => !s.classList.contains('combo-src') && !s.multiple).length;
      const d = document.createElement('div'); d.innerHTML = '<select id="__t"><option>زيت عود ملكي</option><option>مسك الطهارة</option><option>عنبر أسود</option></select>';
      document.querySelector('#tab-log .card').appendChild(d);
      await new Promise(r => setTimeout(r, 30));
      const sel = document.getElementById('__t'), inp = sel._combo && sel._combo.inp;
      if(!inp) return { raw, dyn:false };
      inp.focus(); inp.value = 'طهاره'; inp.dispatchEvent(new Event('input'));
      const hits = Array.from(sel._combo.list.querySelectorAll('.combo-item')).map(x => x.textContent);
      let changed = 0; sel.addEventListener('change', () => changed++);
      inp.dispatchEvent(new KeyboardEvent('keydown', { key:'Enter' }));
      const picked = sel.value;
      sel.value = 'عنبر أسود'; const shown = inp.value;
      d.remove();
      return { raw, dyn:true, hits, picked, changed, shown };
    }""")
    check('🔍 كل القوائم المنسدلة بقت بالبحث (حتى اللي بتتعمل بعدين)', r['raw'] == 0 and r['dyn'], r)
    check('🔍 البحث بكلمة من نص الاسم (مش أول حرف) والاختيار بـ Enter بيغيّر القايمة الأصلية', r['hits'] == ['مسك الطهارة'] and r['picked'] == 'مسك الطهارة' and r['changed'] == 1 and r['shown'] == 'عنبر أسود', r)
    r = await page.evaluate("""async () => {
      DATA.woodBalance = 1000; const cash0 = computeCash().balance, exp0 = DATA.expenses.length, n0 = (DATA.woodBalanceLog||[]).length;
      window.__uiAuto = { answer: '750' }; await editWoodBalance();
      const last = DATA.woodBalanceLog[DATA.woodBalanceLog.length - 1];
      showTab('purchases'); renderPurchases();
      return { bal: DATA.woodBalance, logged: DATA.woodBalanceLog.length === n0 + 1 && last.type === 'adjust' && last.amount === -250 && last.balanceAfter === 750,
               cashSame: Math.abs(computeCash().balance - cash0) < 1e-9 && DATA.expenses.length === exp0,
               shown: document.getElementById('woodBalanceValue').textContent.includes('750') && document.getElementById('woodBalanceTable').textContent.includes('تعديل يدوي') };
    }""")
    check('🪵 تعديل رصيد مورد الخشب: الرصيد اتغيّر واتسجل في الحركات من غير ما يلمس السيولة', r['bal'] == 750 and r['logged'] and r['cashSame'] and r['shown'], r)
    r = await page.evaluate("""() => {
      const keep = DATA.expenses; DATA.expenses = [
        { id:'pe1', date:'2026-12-01', category:'تسويق', description:'إعلان', amount:100, affectsProfit:true, affectsInventory:false },
        { id:'pe2', date:'2026-12-01', category:'زيت', description:'شراء زيت', amount:250, affectsProfit:false, affectsInventory:true },
        { id:'pe3', date:'2026-12-03', category:'نقل وشحن', description:'مشوار', amount:40, affectsProfit:true, affectsInventory:false } ];
      showTab('purchases'); renderPurchases();
      const days = Array.from(document.querySelectorAll('#purchasesTable .purch-day'));
      const res = { dates: days.map(d => d.dataset.date), heads: days.map(d => d.querySelector('.dayHeader').textContent.replace(/\\s+/g,' ')),
        rowsDay1: days[1] ? days[1].querySelectorAll('tr, .sale-card').length : 0,
        total: document.getElementById('purchasesTotal').textContent, count: document.getElementById('purchasesCount').textContent,
        ndays: document.getElementById('purchasesDays').textContent, t: purchasesDayTotals(DATA.expenses.filter(e => e.date === '2026-12-01')) };
      DATA.expenses = keep; renderPurchases(); return res;
    }""")
    t = r['t']
    check('📅 سجل المشتريات متقسّم على الأيام (الأحدث فوق) وكل يوم فيه عملياته', r['dates'] == ['2026-12-03', '2026-12-01'] and r['rowsDay1'] >= 2 and r['ndays'] == '2' and r['count'] == '3', r)
    check('📅 إجماليات اليوم: 350 = مخزون 250 + مصروفات 100، ويخصم من الربح 100، والإجمالي الكلي 390', t['total'] == 350 and t['stock'] == 250 and t['expense'] == 100 and t['profit'] == 100 and t['capital'] == 250 and '350' in r['heads'][1] and '390' in r['total'], r)
    check('🛒 من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_street(b):
    """🛣 البضاعة اللي عند العملاء: بيعة بعربون ما بتعملش عجز، وتقفيلها ما بيغيّرش العجز"""
    ctx, page, errs, info = await seeded(b)
    # العجز (شامل الأرباح اللي لسه ما اترحّلتش) = كل حقوق المساهمين − رأس المال
    GAP = """(() => { const sh = DATA.shareholders, o = sh.sectionB.owner;
      const claims = sh.sectionA.reduce((t, p) => t + Math.max(Number(p.contribution)||0, 0) + (Number(p.earned)||0), 0) + (Number(o.parked)||0) + (Number(o.earned)||0);
      return claims - computeTotalCapital(); })()"""
    await page.evaluate("""() => {
      DATA.readyPerfumes.push({ id:'rpSt', oilName:'زيت تجربة 3', percent:20, bottleName:'30 مل', ml:30, oilGrams:0, alcoholMl:0, useSticker:false, unitCost:60, count:10, remaining:10, dateMade:todayLocal() });
      if(!DATA.customers.length) DATA.customers.push({ id:'cSt', name:'عميل الشارع', phone:'01000000009' });
      saveData(DATA); populateSelects(); }""")
    g0 = await page.evaluate(GAP)
    r = await page.evaluate("() => {" + SALE_SET + """
      showTab('sale'); setSaleMode('ready');
      __set('readyPerfumeSaleSelect', 'rpSt'); __set('customerSelect', DATA.customers[0].id); __set('saleQty', 1); __set('salePrice', 500); __set('saleStatus', 'تجهيز');
      setFancyCheck('depositToggle', 'depositWrap', true); toggleDepositField(); __set('depositAmount', 100);
      const st0 = computeStreetMoney();
      window._pendingSale = null; previewSale(); confirmSale();
      const s = DATA.sales[DATA.sales.length - 1], st = computeStreetMoney(), o = st.orders.find(x => x.sale.id === s.id);
      return { sid: s.id, status: s.status, dep: s.deposit, street: st.street - st0.street, cap: st.capital - st0.capital, o: o ? { due: o.due, capital: o.capital, stock: o.stock } : null };
    }""")
    check('🛣 بيعة 500 بعربون 100 (تكلفة 60): هيتحصّل 400، وفي رأس المال 60 − 100 = −40', r['status'] == 'تجهيز' and r['o'] and abs(r['o']['due'] - 400) < 1e-6 and abs(r['o']['capital'] + 40) < 1e-6 and abs(r['street'] - 400) < 1e-6 and abs(r['cap'] + 40) < 1e-6, r)
    g1 = await page.evaluate(GAP)
    check('🛣 تسجيل بيعة بعربون ما بيزوّدش العجز', abs(g1 - g0) < 1e-6, (g0, g1))
    await page.evaluate("showTab('cash')"); await page.wait_for_timeout(300)
    txt = await page.evaluate("document.getElementById('streetMoneyBox').innerText")
    check('🛣 كارت «فلوس في الشارع» في السيولة فيه الطلب والـ 400', '400' in txt and 'تجهيز' in txt, txt[:300])
    await page.evaluate("(sid) => collectSaleQuick(sid)", r['sid']); await page.wait_for_timeout(500)
    r2 = await page.evaluate("(sid) => { const s = DATA.sales.find(x => x.id === sid); return { status: s.status, open: computeStreetMoney().orders.some(o => o.sale.id === sid) }; }", r['sid'])
    g2 = await page.evaluate(GAP)
    check('🛣 تقفيل الطلب: خرج من الشارع، والربح اتوزع والعجز زي ما هو', r2['status'] == 'منتهي' and not r2['open'] and abs(g2 - g0) < 1e-6, (r2, g0, g2))
    r3 = await page.evaluate("""() => {
      const a = saleStockCost({ mode:'scratch', cost:310, componentFlags:{ oil:false, alc:false, bottle:false } });
      const c = saleStockCost({ mode:'bali', cost:500, shippingTotal:70 });
      const m = saleStockCost({ mode:'multi', cost:400, shippingTotal:50, items:[{ mode:'scratch', cost:100, componentFlags:{ oil:false } }, { mode:'bali', cost:250 }] });
      const old = localDateStr(new Date(Date.now() - 40*86400000)), old0 = computeStreetMoney().oldCount;
      DATA.sales.push({ id:'oldSt', date: old, customer:'عميل قديم', mode:'bali', cost:50, salePrice:90, profit:40, status:'تحصيل', deposit:0, orderStatus:'تم التأكيد' });
      const st = computeStreetMoney(); DATA.sales = DATA.sales.filter(s => s.id !== 'oldSt');
      return { a, c, m, old: st.oldCount - old0 };
    }""")
    check('🛣 البضاعة اللي ما اتخصمتش من المخزون والشحن ما بيتحسبوش، والطلب اللي عدّى 30 يوم بينبّه', r3['a'] == 0 and abs(r3['c'] - 430) < 1e-9 and abs(r3['m'] - 250) < 1e-9 and r3['old'] == 1, r3)
    await page.evaluate("showTab('dashboard')"); await page.wait_for_timeout(300)
    check('🛣 من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_deposit_pending(b):
    """⏳ العربون بيدخل الخزنة بس لما الطلب «تم التأكيد»"""
    ctx, page, errs, info = await seeded(b)
    await page.evaluate("""() => {
      DATA.readyPerfumes.push({ id:'rpDp', oilName:'زيت تجربة 2', percent:20, bottleName:'30 مل', ml:30, oilGrams:0, alcoholMl:0, useSticker:false, unitCost:60, count:10, remaining:10, dateMade:todayLocal() });
      if(!DATA.customers.length) DATA.customers.push({ id:'cDp', name:'عميل العربون', phone:'01000000007' });
      saveData(DATA); populateSelects();
      // نوافذ الأسئلة بإجابات جاهزة بالترتيب
      window.__answers = [];
      window.uiPrompt = async () => window.__answers.length ? window.__answers.shift() : todayLocal();
      window.uiDialog = async () => window.__answers.length ? window.__answers.shift() : null;
      window.uiConfirm = async () => true;
      window.__newSale = (ord, status, dep) => {""" + SALE_SET + """
        showTab('sale'); setSaleMode('ready');
        __set('readyPerfumeSaleSelect', 'rpDp'); __set('customerSelect', DATA.customers[0].id); __set('saleQty', 1); __set('salePrice', 500); __set('saleStatus', status);
        __set('orderStatus', ord);
        setFancyCheck('depositToggle', 'depositWrap', true); toggleDepositField(); __set('depositAmount', dep);
        window._pendingSale = null; previewSale(); confirmSale();
        return DATA.sales[DATA.sales.length - 1].id;
      };
      window.__depEv = sid => (DATA.paymentEvents || []).filter(e => e.saleId === sid && e.isDeposit);
      window.__evSum = sid => (DATA.paymentEvents || []).filter(e => e.saleId === sid).reduce((t, e) => t + (Number(e.amount)||0), 0);
    }""")
    r = await page.evaluate("""() => {
      const c0 = computeCash();
      const sid = __newSale('لم يتم التأكيد', 'تجهيز', 100);
      const c1 = computeCash(), o = computeStreetMoney().orders.find(x => x.sale.id === sid);
      return { sid, cash: c1.balance - c0.balance, pend: c1.pendingDeposits - c0.pendingDeposits, ev: __depEv(sid).length, due: o.due, inCash: o.inCash, c0: c0.balance };
    }""")
    check('⏳ طلب «لم يتم التأكيد» بعربون 100: الخزنة ما اتحركتش، والـ 100 ظاهرين «معلّقين»، ومفيش حدث في التقويم', abs(r['cash']) < 1e-6 and abs(r['pend'] - 100) < 1e-6 and r['ev'] == 0 and abs(r['due'] - 400) < 1e-6 and abs(r['inCash']) < 1e-6, r)
    sid, c0 = r['sid'], r['c0']
    r = await page.evaluate("""async (sid) => { await updateOrderStatus(sid, 'تم التأكيد'); const e = __depEv(sid);
      return { cash: computeCash().balance, ev: e.length, date: e[0] && e[0].date, today: todayLocal(), pend: pendingDepositAmount(DATA.sales.find(s => s.id === sid)) }; }""", sid)
    check('✅ الطلب اتأكد: العربون دخل الخزنة (+100) بتاريخ النهارده', abs(r['cash'] - c0 - 100) < 1e-6 and r['ev'] == 1 and r['date'] == r['today'] and r['pend'] == 0, r)
    r = await page.evaluate("""async (sid) => { window.__answers = [todayLocal()]; await updateOrderStatus(sid, 'طلب التأجيل');
      return { cash: computeCash().balance, ev: __depEv(sid).length }; }""", sid)
    check('⏳ الطلب بقى «طلب التأجيل»: العربون طلع من الخزنة تاني ورجع معلّق', abs(r['cash'] - c0) < 1e-6 and r['ev'] == 0, r)
    r = await page.evaluate("""async (sid) => { window.__answers = ['العميل غيّر رأيه', { mode:'2' }, '30']; await cancelOrReturnSale(sid);
      const s = DATA.sales.find(x => x.id === sid);
      return { cash: computeCash().balance, out: (DATA.cashAdjustments || []).filter(a => a.saleId === sid).length, ev: __depEv(sid).map(e => e.amount), ord: s.orderStatus, kept: s.depositKept }; }""", sid)
    check('❌ إلغاء طلب عربونه معلّق (اترد 70 واتخصم 30 شحن): الخزنة زادت 30 بس، ومفيش «خروج» اتسجل', abs(r['cash'] - c0 - 30) < 1e-6 and r['out'] == 0 and r['ev'] == [30] and r['ord'] == 'ملغي', r)
    r = await page.evaluate("""async () => { const c0 = computeCash().balance; const sid = __newSale('تم التأكيد', 'تجهيز', 100); const c1 = computeCash().balance;
      window.__answers = ['سبب', { mode:'1' }]; await cancelOrReturnSale(sid); const c2 = computeCash().balance;
      return { inAtOnce: c1 - c0, afterRefund: c2 - c0 }; }""")
    check('✅ طلب «تم التأكيد» من الأول: العربون بيدخل فوراً زي الأول، والاسترداد الكامل بيرجّع الخزنة زي ما كانت', abs(r['inAtOnce'] - 100) < 1e-6 and abs(r['afterRefund']) < 1e-6, r)
    r = await page.evaluate("""async () => { const c0 = computeCash().balance; const sid = __newSale('لم يتم التأكيد', 'منتهي', 100);
      const a = { cash: computeCash().balance - c0, ev: __evSum(sid) };
      await updateOrderStatus(sid, 'تم التأكيد');
      return { a, b: { cash: computeCash().balance - c0, ev: __evSum(sid), dep: __depEv(sid).length } }; }""")
    check('📦 بيعة «منتهي» لسه متأكدتش: الـ 500 كلهم في الخزنة والتقويم، والتأكيد بعدها ما بيكررش العربون', abs(r['a']['cash'] - 500) < 1e-6 and abs(r['a']['ev'] - 500) < 1e-6 and abs(r['b']['cash'] - 500) < 1e-6 and abs(r['b']['ev'] - 500) < 1e-6, r)
    r = await page.evaluate("""async () => { const c0 = computeCash().balance; const sid = __newSale('لم يتم التأكيد', 'تجهيز', 100); const c1 = computeCash().balance;
      openSaleEdit(sid); document.getElementById('saleEditOrder').value = 'تم التأكيد'; await saveSaleEdit();
      const e = __depEv(sid);
      return { before: c1 - c0, after: computeCash().balance - c0, ev: e.length, date: e[0] && e[0].date, today: todayLocal() }; }""")
    check('✏️ التأكيد من نافذة «تعديل البيعة» كمان بيدخّل العربون الخزنة بتاريخ النهارده', abs(r['before']) < 1e-6 and abs(r['after'] - 100) < 1e-6 and r['ev'] == 1 and r['date'] == r['today'], r)
    r = await page.evaluate("""() => {
      const d = JSON.parse(JSON.stringify(DATA));
      d.sales.push({ id:'oldDp', date: todayLocal(), customer:'قديم', mode:'bali', cost:50, salePrice:200, profit:150, status:'تجهيز', deposit:80, orderStatus:'لم يتم التأكيد' });
      d.paymentEvents.push({ id:'evOld', saleId:'oldDp', date: todayLocal(), amount:80, profitShare:60, isDeposit:true });
      const m = migrate(d) || d;
      return (m.paymentEvents || []).filter(e => e.saleId === 'oldDp').length;
    }""")
    check('🔧 الداتا القديمة: عربون طلب متأكدش بيتشال من التقويم ويبقى معلّق', r == 0, r)
    await page.evaluate("showTab('cash')"); await page.wait_for_timeout(300)
    check('⏳ من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_sticker_supplier(b):
    """🏷️ حساب مورد الاستيكرات: عربون مقدم بيخرج من الكاش، والاستلام بيتخصم من الرصيد ويدخل المخزون"""
    ctx, page, errs, info = await seeded(b)
    r = await page.evaluate("""() => {
      showTab('purchases'); renderPurchases();
      const cap0 = computeTotalCapital(), cash0 = computeCash().balance, bal0 = Number(DATA.stickerBalance)||0;
      document.getElementById('stickerDepositDate').value = todayLocal();
      document.getElementById('stickerDepositAmount').value = 500; addStickerDeposit();
      const exp = DATA.expenses[DATA.expenses.length - 1];
      return { bal: DATA.stickerBalance - bal0, cash: computeCash().balance - cash0, cap: computeTotalCapital() - cap0,
               exp: { cat: exp.category, profit: exp.affectsProfit, flag: exp._stickerDeposit },
               opts: stickerReceiveOptions().map(o => o.label),
               shown: document.getElementById('stickerBalanceValue').textContent.includes('500') && document.getElementById('stickerBalanceTable').textContent.includes('عربون') };
    }""")
    check('🏷️ عربون 500 لمورد الاستيكرات: الكاش نقص 500، والرصيد عند المورد زاد 500، ورأس المال زي ما هو، ومش بيقلل الربح', abs(r['bal'] - 500) < 1e-6 and abs(r['cash'] + 500) < 1e-6 and abs(r['cap']) < 1e-6 and r['exp']['profit'] is False and r['exp']['flag'] and r['shown'], r)
    check('🏷️ قايمة الاستلام فيها استيكر الزجاجات واستيكرات الاستند', 'استيكر الزجاجات' in r['opts'] and any('استيكر استند' in o for o in r['opts']), r['opts'])
    r = await page.evaluate("""() => {
      const st = DATA.materials.sticker, n0 = Number(st.remaining)||0, cap0 = computeTotalCapital(), cash0 = computeCash().balance, bal0 = DATA.stickerBalance;
      document.getElementById('stickerConsumeItem').value = 'material|استيكر';
      document.getElementById('stickerConsumeQty').value = 1000; document.getElementById('stickerConsumePrice').value = 0.3;
      addStickerConsume();
      const last = DATA.stickerBalanceLog[DATA.stickerBalanceLog.length - 1];
      return { added: st.remaining - n0, bal: DATA.stickerBalance - bal0, cash: computeCash().balance - cash0, cap: computeTotalCapital() - cap0, type: last.type, amt: last.amount };
    }""")
    check('📦 استلام 1000 استيكر × 0.3: دخلوا المخزون، واتخصم 300 من رصيد المورد، والكاش ورأس المال ما اتحركوش', abs(r['added'] - 1000) < 1e-6 and abs(r['bal'] + 300) < 1e-6 and abs(r['cash']) < 1e-6 and abs(r['cap']) < 1e-6 and r['type'] == 'consume' and abs(r['amt'] - 300) < 1e-6, r)
    r = await page.evaluate("""() => {
      const key = stickerReceiveOptions().find(o => o.type === 'supply').key, item = key.split('|')[1], sp = DATA.supplies[item];
      sp.price = 2; const n0 = Number(sp.count)||0, bal0 = DATA.stickerBalance;
      document.getElementById('stickerConsumeItem').value = key;
      document.getElementById('stickerConsumeQty').value = 50; document.getElementById('stickerConsumePrice').value = '';
      addStickerConsume();
      return { added: sp.count - n0, bal: DATA.stickerBalance - bal0 };
    }""")
    check('📦 استلام من غير سعر بيستخدم سعر المخزون الحالي (50 × 2 = 100)', abs(r['added'] - 50) < 1e-6 and abs(r['bal'] + 100) < 1e-6, r)
    r = await page.evaluate("""async () => {
      const cash0 = computeCash().balance, exp0 = DATA.expenses.length;
      window.__uiAuto = { answer: '150' }; await editStickerBalance();
      const last = DATA.stickerBalanceLog[DATA.stickerBalanceLog.length - 1];
      return { bal: DATA.stickerBalance, type: last.type, cashSame: Math.abs(computeCash().balance - cash0) < 1e-9 && DATA.expenses.length === exp0 };
    }""")
    check('✏️ تعديل رصيد مورد الاستيكرات يدوي من غير ما يلمس السيولة', abs(r['bal'] - 150) < 1e-6 and r['type'] == 'adjust' and r['cashSame'], r)
    r = await page.evaluate("""() => { const d = JSON.parse(JSON.stringify(DATA)); delete d.stickerBalance; delete d.stickerBalanceLog; const m = migrate(d) || d;
      return { bal: m.stickerBalance, log: Array.isArray(m.stickerBalanceLog) }; }""")
    check('🔧 الداتا القديمة: رصيد مورد الاستيكرات بيبدأ بصفر', r['bal'] == 0 and r['log'], r)
    await page.evaluate("showTab('dashboard')"); await page.wait_for_timeout(300)
    check('🏷️ من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_bali_no_sticker(b):
    """📦 بيع البلي الجاهز من غير اختيار استيكر — ومفيش استيكر بيتخصم"""
    ctx, page, errs, info = await seeded(b)
    r = await page.evaluate("() => {" + SALE_SET + """
      DATA.baliBatches.push({ id:'bbNs', type:'4.5 مل', oilName:'زيت تجربة 1', count:10, remaining:10, costPerUnit:12, dateMade:todayLocal() });
      if(!DATA.customers.length) DATA.customers.push({ id:'cNs', name:'عميل البلي', phone:'01000000006' });
      saveData(DATA); populateSelects();
      showTab('sale'); setSaleMode('bali');
      const sel = document.getElementById('baliBaliTypeSelect'), opt = [...sel.options].find(o => o.value) ;
      __set('baliBaliTypeSelect', opt.value); __set('customerSelect', DATA.customers[0].id); __set('baliSaleQty', 2); __set('salePrice', 100);
      const box = document.getElementById('baliSaleFields');
      const st0 = DATA.materials.sticker.remaining, c = computeBaliSale();
      window._pendingSale = null; previewSale(); const prev = (document.getElementById('saleResult')||{innerText:''}).innerText; confirmSale();
      return { noCheck: !document.getElementById('incBaliSticker') && !box.innerText.includes('استيكر'),
               cost: c.stickerCost, use: c.useSticker, stick: DATA.materials.sticker.remaining - st0, prevNoSticker: !prev.includes('الاستيكر'),
               mode: DATA.sales[DATA.sales.length - 1].mode };
    }""")
    check('📦 فورم «من بلي جاهز» مفيهوش اختيار استيكر', r['noCheck'], r)
    check('📦 بيعة بلي جاهز: تكلفة الاستيكر صفر ومخزون الاستيكر ما اتخصمش', r['cost'] == 0 and r['use'] is False and abs(r['stick']) < 1e-9 and r['mode'] == 'bali', r)
    check('📦 من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_planned_merge(b):
    """🔁 قايمة الشراء المخطط لها: الصنف المكرر بيتجمع في نفس الخانة"""
    ctx, page, errs, info = await seeded(b)
    r = await page.evaluate("""() => {
      showTab('purchases'); DATA.plannedPurchases = []; renderPlannedPurchases();
      const oil = Object.keys(DATA.oils)[0];
      const addLinked = (qty, amt) => {
        setFancyCheck('plannedLinkStock', 'plannedLinkStockWrap', true); togglePlannedStockFields();
        document.getElementById('plannedInvType').value = 'oil'; populatePlannedItems();
        document.getElementById('plannedInvItem').value = oil;
        document.getElementById('plannedDesc').value = ''; document.getElementById('plannedQty').value = qty; document.getElementById('plannedAmount').value = amt;
        addPlannedPurchase();
      };
      const addFree = (desc, amt) => {
        setFancyCheck('plannedLinkStock', 'plannedLinkStockWrap', false); togglePlannedStockFields();
        document.getElementById('plannedDesc').value = desc; document.getElementById('plannedAmount').value = amt;
        addPlannedPurchase();
      };
      addLinked(100, 300); addLinked(50, 150);
      addFree('شنطة هدايا', 40); addFree('  شنطه   هدايا ', 60); addFree('شريط ستان', 10);
      const L = DATA.plannedPurchases;
      const lk = L.find(p => p.linked), fr = L.find(p => !p.linked && p.desc.includes('شنط'));
      return { n: L.length, lkQty: lk.expectedQty, lkAmt: lk.expectedAmount, lkCnt: lk.mergedCount, frAmt: fr.expectedAmount, frCnt: fr.mergedCount,
               shown: document.getElementById('plannedPurchasesTable').innerText.includes('×2') };
    }""")
    check('🔁 نفس صنف المخزون اتسجل مرتين: اتجمع في خانة واحدة (الكمية 150 والمبلغ 450)', r['lkQty'] == 150 and r['lkAmt'] == 450 and r['lkCnt'] == 2, r)
    check('🔁 نفس الوصف الحر (حتى بفرق مسافات/تاء مربوطة) اتجمع، والمختلف فضل لوحده', r['n'] == 3 and r['frAmt'] == 100 and r['frCnt'] == 2 and r['shown'], r)
    r = await page.evaluate("""() => {
      const d = JSON.parse(JSON.stringify(DATA));
      d.plannedPurchases = [ { id:'a', desc:'علب', expectedAmount:20, dateAdded:'2026-01-01', linked:false },
                             { id:'b', desc:'كحول', expectedAmount:5, dateAdded:'2026-01-02', linked:false },
                             { id:'c', desc:'علب', expectedAmount:30, dateAdded:'2026-01-03', linked:false } ];
      const m = migrate(d) || d;
      return m.plannedPurchases.map(p => [p.id, p.expectedAmount, p.lastAdded || '']);
    }""")
    check('🔧 التكرار القديم في القايمة بيتجمع لوحده وهو بيفتح', r == [['a', 50, '2026-01-03'], ['b', 5, '']], r)
    check('🔁 من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_delivery(b):
    """⏱ مدة التسليم: الميعاد = تاريخ الطلب + الأيام، الألوان، تنبيه التأخير، و🚚 التسليم لشركة الشحن"""
    ctx, page, errs, info = await seeded(b, ctx_opts={'viewport': {'width': 390, 'height': 844}})
    await page.evaluate("""() => {
      DATA.readyPerfumes.push({ id:'rpDl', oilName:'زيت تجربة 1', percent:20, bottleName:'30 مل', ml:30, oilGrams:0, alcoholMl:0, useSticker:false, unitCost:60, count:10, remaining:10, dateMade:todayLocal() });
      if(!DATA.customers.length) DATA.customers.push({ id:'cDl', name:'عميل التسليم', phone:'01000000008' });
      Object.assign(DATA.customers[0], { governorate:'الجيزة', area:'الدقي', street:'شارع التحرير 12' });
      // الطلبات المفتوحة بتاعة «بيانات تجربة» تتقفل عشان الكارت يبقى فيه طلبنا بس
      DATA.sales.forEach(s => { if(s.status === 'تجهيز' || s.status === 'تسليم') s.status = 'منتهي'; });
      saveData(DATA); populateSelects(); }""")
    r = await page.evaluate("() => {" + SALE_SET + """
      showTab('sale'); setSaleMode('ready');
      __set('readyPerfumeSaleSelect', 'rpDl'); __set('customerSelect', DATA.customers[0].id); __set('saleQty', 1); __set('salePrice', 300); __set('saleStatus', 'تجهيز');
      __set('saleDate', todayLocal()); __set('saleDeliveryDays', 5);
      const hint = document.getElementById('saleDeliveryHint').textContent;
      window._pendingSale = null; previewSale(); confirmSale();
      const s = DATA.sales[DATA.sales.length - 1];
      return { sid: s.id, days: s.deliveryDays, hint, kept: document.getElementById('saleDeliveryDays').value };
    }""")
    check('⏱ البيعة اتسجلت بمدة 5 أيام، والتلميح بيقول «يتسلّم لحد»', r['days'] == 5 and 'يتسلّم لحد' in r['hint'], r)
    sid = r['sid']
    money0 = await page.evaluate("JSON.stringify([computeCash().balance, DATA.shareholders])")
    STATE = """(sid) => { showTab('dashboard'); renderDashboard(); const s = DATA.sales.find(x => x.id === sid), i = saleDeliveryInfo(s);
      const box = document.getElementById('dashDeliveryBox'), row = box.querySelector('.dl-row');
      return { left: i ? i.left : null, tone: i ? i.tone : null, row: row ? row.className : '', alarm: !!box.querySelector('.dl-alarm'),
               badge: [...document.querySelectorAll('[data-badge="delivery"]')].some(b => !b.hidden), text: box.innerText,
               before: !!document.getElementById('dashDeliveryCard').nextElementSibling.querySelector('#dashCalendarGrid') }; }"""
    s1 = await page.evaluate(STATE, sid)
    check('⏱ الكارت قبل التقويم الشهري، و5 أيام = أخضر', s1['before'] and s1['left'] == 5 and 'dl-green' in s1['row'] and not s1['alarm'], s1)
    mon = await page.evaluate("""(sid) => { const r = [...document.querySelectorAll('#dashDeliveryBox .dl-row')].find(x => x.innerHTML.includes(sid)); const t = r.querySelector('.dl-tot'), m = r.querySelector('.dl-rem');
        return { t: t.textContent, m: m.textContent, tc: getComputedStyle(t).color, mc: getComputedStyle(m).color, fs: parseFloat(getComputedStyle(t).fontSize) }; }""", sid)
    check('💰 الإجمالي بالأحمر (300 — الشحن تكلفة مش على العميل) والمتبقي جنبه بالأخضر بخط صغير', '300' in mon['t'] and 'المتبقي' in mon['m'] and mon['tc'] != mon['mc'] and mon['fs'] <= 12.5, mon)
    check('📍 عنوان العميل ظاهر في كارت الطلب', 'الجيزة — الدقي — شارع التحرير 12' in s1['text'], s1['text'][:300])
    z = await page.evaluate("""() => ({ cai: shipZoneOfGov('القاهره').days, alx: shipZoneOfGov('اسكندرية').days, giza: shipZoneOfGov('الجيزة').days,
        qal: shipZoneOfGov('القليوبية').days, asw: shipZoneOfGov('أسوان').days, mat: shipZoneOfGov('مطروح').days, none: shipZoneOfGov('مش محافظة'),
        all: EG_GOVERNORATES.every(g => shipZoneOfGov(g)), wd: dlAddWorkDays('2026-12-10', 2), back: dlSubWorkDays('2026-12-12', 1),
        grp: (govOptionsHtml('').match(/<optgroup/g) || []).length })""")
    check('🚚 مدة الشحن بالمحافظة: القاهرة 0، إسكندرية 1، الجيزة والقليوبية 2، الصعيد ومطروح 4، وكل المحافظات ليها مدة',
          z['cai'] == 0 and z['alx'] == 1 and z['giza'] == 2 and z['qal'] == 2 and z['asw'] == 4 and z['mat'] == 4 and z['none'] is None and z['all'], z)
    check('🚚 أيام العمل بتنط الجمعة (الخميس + يومين = الأحد)، وقايمة المحافظات متقسّمة 4 مجموعات', z['wd'] == '2026-12-13' and z['back'] == '2026-12-10' and z['grp'] == 4, z)
    prep = await page.evaluate("""() => {
      const base = { date: todayLocal(), customer: 'تجربة خامات', status: 'تجهيز', orderStatus: 'تم التأكيد', salePrice: 0, history: [] };
      const a = { ...base, id: 'pA', mode: 'scratch', qty: 2, rev: { mode: 'scratch', qty: 2, oilName: 'عود', oilGrams: 6, fixGrams: 1.5, alcoholMl: 20, bottleName: '30 مل' } };
      const b = { ...base, id: 'pB', mode: 'multi', items: [
        { mode: 'scratch', qty: 1, rev: { mode: 'scratch', qty: 1, oilName: 'مسك', oilGrams: 10, fixGrams: 2, alcoholMl: 35, bottleName: '50 مل' } },
        { mode: 'scratch', qty: 3, rev: { mode: 'scratch', qty: 3, oilName: 'عود', oilGrams: 6, fixGrams: 0, alcoholMl: 20, bottleName: '30 مل' } },
        { mode: 'bali', qty: 4, rev: { mode: 'bali', qty: 4, baliType: 'بلي 3 مل' } } ] };
      const c = { ...base, id: 'pC', mode: 'scratch', qty: 5, status: 'تسليم', rev: { mode: 'scratch', qty: 5, oilName: 'عود', oilGrams: 100, fixGrams: 9, bottleName: '30 مل' } };
      const N = dlPrepNeeds([a, b]);
      DATA.sales.push(a, b, c); renderDashboard();
      const html = document.getElementById('dashDeliveryBox').innerText;
      DATA.sales = DATA.sales.filter(s => !['pA', 'pB', 'pC'].includes(s.id)); renderDashboard();
      return { oud: N.oils['عود'], musk: N.oils['مسك'], fix: N.fix, b30: N.bottles['30 مل'], b50: N.bottles['50 مل'], bali: N.bali['بلي 3 مل'], html }; }""")
    check('🧪 خامات التجهيز: زيت لكل نوع، مثبت، وعبوات لكل مقاس (من غير «تسليم»)',
          prep['oud'] == 30 and prep['musk'] == 10 and prep['fix'] == 5 and prep['b30'] == 5 and prep['b50'] == 1 and prep['bali'] == 4
          and 'زيت 40 جم' in prep['html'] and 'مثبت 5 جم' in prep['html'] and 'زجاجات 6' in prep['html'], prep)
    check('🫙 البلي لوحده: العبوات بالتفصيل، والزيت والمثبت من الحجم (12 مل × 0.95 = 11.4 جم → زيت 7.6 + مثبت 3.8)',
          'عبوات بلي 3 مل: 4' in prep['html'] and 'زيت 7.6 جم' in prep['html'] and 'مثبت 3.8 جم' in prep['html'] and '🧴 عطور الكحول' in prep['html'], prep['html'][prep['html'].find('🧪'):prep['html'].find('🧪')+700])
    st = await page.evaluate("""() => { showTab('dashboard'); renderDashboard(); const box = document.querySelector('#dashDeliveryBox .dl-prep');
      const cells = box ? [...box.querySelectorAll('.dl-stats:not(.dl-money-st) .dl-st')] : [];   // v59: خانات الحالات بس (مش أرقام المؤكد)
      return { inBox: cells.length >= 3, red: !!box.querySelector('.dl-st.dl-red'), yel: !!box.querySelector('.dl-st.dl-yellow'), rest: !!box.querySelector('.dl-st.dl-green'),
               noChips: !document.querySelector('#dashDeliveryBox .dl-sum'), h: Math.max(...cells.map(c => c.getBoundingClientRect().height)) }; }""")
    check('📊 إجمالي الأحمر والأصفر والباقي بقوا خانات صغيرة جوه مربع الكميات', st['inBox'] and st['red'] and st['yel'] and st['rest'] and st['noChips'] and st['h'] < 40, st)
    bm = await page.evaluate("() => { const B = dlBaliMix({'4.5 مل': 2, '2.5 مل': 2, '6 مل': 1}); return { ml: B.ml, oil: Math.round(B.oil * 1000) / 1000, fix: Math.round(B.fix * 1000) / 1000, k: dlMlOf('4.5 مل') }; }")
    check('🫙 مقاسات بكسور (4.5 و2.5): 20 مل → زيت 12.667 + مثبت 6.333 (المثبت = نص الزيت)', bm['k'] == 4.5 and bm['ml'] == 20 and bm['oil'] == 12.667 and bm['fix'] == 6.333, bm)
    check('🚚 مدة الشحن («48 ساعة») جنب الوقت المتبقي + «اشحن لحد»', '48 ساعة' in s1['text'] and 'اشحن' in s1['text'], s1['text'][:300])
    hgt = await page.evaluate("() => document.querySelector('#dashDeliveryBox .dl-row').getBoundingClientRect().height")
    check('📐 كارت الطلب صغير (أقل من 130px على الموبايل — v59: سطر «صافي الربح» ممكن ينزل تحت)', hgt < 130, hgt)
    async def shift(d):   # تاريخ الطلب يرجع لورا d يوم
        await page.evaluate("([sid, d]) => { const s = DATA.sales.find(x => x.id === sid); s.date = dlAddDays(todayLocal(), -d); }", [sid, d])
        return await page.evaluate(STATE, sid)
    tones = {}
    for back, want in ((1, 'green'), (2, 'yellow'), (3, 'yellow'), (4, 'red'), (5, 'red')):
        st = await shift(back); tones[5 - back] = (st['tone'], 'dl-' + want in st['row'])
    check('⏱ الألوان: 4 أخضر، 3 و2 أصفر، 1 والنهارده أحمر', all(v[1] for v in tones.values()) and tones[4][0] == 'green' and tones[2][0] == 'yellow' and tones[1][0] == 'red' and tones[0][0] == 'red', tones)
    s2 = await shift(7)
    check('⏱ عدّى الميعاد بيومين: تنبيه أحمر فوق + علامة على «الرئيسية» + «متأخر يومين»', s2['left'] == -2 and s2['alarm'] and s2['badge'] and 'dl-over' in s2['row'] and 'متأخر يومين' in s2['text'], s2)
    # 🚚 سلّمته للشحن (الرد التلقائي في الاختبار: أول خانة = 1 يوم)
    await page.evaluate("(sid) => saleShipDialog(sid)", sid); await page.wait_for_timeout(300)
    sh = await page.evaluate("(sid) => { const s = DATA.sales.find(x => x.id === sid); renderSalesLog(); return { st: s.status, c: s.courier, h: s.history[s.history.length - 1], txt: document.getElementById('dashDeliveryBox').innerText, log: document.body.innerText.includes('مع الشحن') }; }", sid)
    check('🚚 التسليم للشحن: المدة اتسجلت، و«تجهيز» بقت «تسليم» لوحدها، والكارت بيقول متوقع يوصل', sh['st'] == 'تسليم' and sh['c'] and sh['c']['days'] == 1 and sh['h'].get('viaCourier') and 'يوصل' in sh['txt'] and sh['log'], sh)
    await page.evaluate("(sid) => _saleShipUndo(sid)", sid); await page.wait_for_timeout(200)
    un = await page.evaluate("(sid) => { const s = DATA.sales.find(x => x.id === sid); return { st: s.status, c: s.courier || null, n: s.history.length }; }", sid)
    check('🚚 «لسه ما اتسلّمش» بيرجّع «تجهيز» ويشيل بيانات الشحن', un['st'] == 'تجهيز' and un['c'] is None, un)
    money1 = await page.evaluate("JSON.stringify([computeCash().balance, DATA.shareholders])")
    check('🚚 المدة والشحن ما بيلمسوش الكاش ولا حسابات المساهمين', money0 == money1)
    txt = await page.evaluate("(sid) => buildOrderInfoText(DATA.sales.find(x => x.id === sid))", sid)
    check('📋 «نسخ الطلب» فيه ميعاد التسليم', 'ميعاد التسليم' in txt, txt[-200:])
    # ✏️ زرار التعديل في كارت التسليم بيفتح نافذة فوق الرئيسية (من غير ما يطلّعك لفوق)
    mo = await page.evaluate("""async (sid) => { showTab('dashboard'); renderDashboard(); window.scrollTo(0, 400); await new Promise(r => setTimeout(r, 50));
      const y0 = window.scrollY; const btn = [...document.querySelectorAll('#dashDeliveryBox .dl-row')].find(r => r.innerHTML.includes(sid)).querySelector('[aria-label="تعديل البيعة"]');
      btn.click(); await new Promise(r => setTimeout(r, 120));
      const ov = document.getElementById('saleEditModal'), card = document.getElementById('saleEditCard'), b = card.getBoundingClientRect();
      const res = { open: !!ov && !ov.hidden, inView: b.top >= -1 && b.bottom <= innerHeight + 1, y: window.scrollY === y0, tab: document.getElementById('tab-dashboard').classList.contains('active'), id: document.getElementById('saleEditId').value === sid,
                    info: document.getElementById('saleEditCustInfo').textContent };
      // 👤 تعديل بيانات العميل من جوه النافذة
      const _auto = window.__uiAuto; window.__uiAuto = { answer: 'عميل اتعدّل' }; await saleEditCustomerDialog(); window.__uiAuto = _auto;
      const s = DATA.sales.find(x => x.id === sid), c = saleCustomerOf(s);
      res.renamed = s.customer === 'عميل اتعدّل' && c && c.name === 'عميل اتعدّل' && c.governorate === 'الجيزة';
      res.optRenamed = [...document.getElementById('saleEditCustomer').options].some(o => o.textContent === 'عميل اتعدّل');
      res.stillOpen = !ov.hidden;
      closeSaleEdit(); res.closed = ov.hidden && !document.documentElement.classList.contains('se-open');
      // نفس الكلام من سجل المبيعات
      showTab('log'); renderSalesLog(); window.scrollTo(0, 600); await new Promise(r => setTimeout(r, 50)); const y1 = window.scrollY;
      openSaleEdit(sid); await new Promise(r => setTimeout(r, 80));
      res.logOpen = !ov.hidden && window.scrollY === y1 && document.getElementById('saleEditCard').getBoundingClientRect().top >= -1;
      closeSaleEdit(); showTab('dashboard');
      return res; }""", sid)
    check('✏️ زرار التعديل في كارت التسليم بيفتح نافذة فوق الصفحة من غير ما يطلع لفوق', mo['open'] and mo['inView'] and mo['y'] and mo['tab'] and mo['id'] and '📍' in mo['info'], mo)
    check('👤 «تعديل بيانات العميل» من جوه النافذة: الاسم الجديد وصل للبيعة والقايمة، والمحافظة ما اتمسحتش، والنافذة لسه مفتوحة', mo['renamed'] and mo['optRenamed'] and mo['stillOpen'] and mo['closed'], mo)
    check('✏️ «تعديل» في سجل المبيعات بقى نافذة في مكانك (من غير ما يطلع لأول الصفحة)', mo['logOpen'], mo)
    # 👤 اختيار المحافظة بالماوس في نافذة العميل (القايمة كانت بتفتح ورا النافذة)
    await page.evaluate("(sid) => { window._autoBak = window.__uiAuto; window.__uiAuto = null; showTab('dashboard'); openSaleEdit(sid); saleEditCustomerDialog(); }", sid)
    await page.wait_for_timeout(300)
    gsel = page.locator('.ui-overlay .ui-field').nth(2).locator('input.combo-input')
    await gsel.click(); await page.wait_for_timeout(150)
    await page.locator('.combo-list .combo-item', has_text='أسوان').first.click(); await page.wait_for_timeout(150)
    await page.locator('.ui-overlay button[type="submit"]').click(); await page.wait_for_timeout(300)
    # وقايمة العميل جوه نافذة البيعة نفسها
    await page.locator('#saleEditCard input.combo-input').first.click(); await page.wait_for_timeout(150)
    top = await page.evaluate("""() => { const l = [...document.querySelectorAll('.combo-list')].find(x => x.style.display === 'block'); if(!l) return null;
        const r = l.getBoundingClientRect(); const el = document.elementFromPoint(r.left + r.width / 2, r.top + 10); return !!(el && l.contains(el)); }""")
    gv = await page.evaluate("(sid) => { const c = saleCustomerOf(DATA.sales.find(x => x.id === sid)); closeSaleEdit(); document.querySelectorAll('.combo-list').forEach(l => l.style.display = 'none'); window.__uiAuto = window._autoBak; return c ? c.governorate : null; }", sid)
    check('👤 المحافظة بتتغيّر بالماوس من نافذة العميل، وقوايم نافذة البيعة بتظهر فوقها', gv == 'أسوان' and top is True, {'gov': gv, 'listOnTop': top})
    # تعديل البيعة: المدة بتتغيّر وبتتشال
    ed = await page.evaluate("""async (sid) => { openSaleEdit(sid); const a = document.getElementById('saleEditDeliveryDays').value;
      document.getElementById('saleEditDeliveryDays').value = '10'; await saveSaleEdit(); const b = DATA.sales.find(x => x.id === sid).deliveryDays;
      openSaleEdit(sid); document.getElementById('saleEditDeliveryDays').value = ''; await saveSaleEdit();
      return { a, b, c: DATA.sales.find(x => x.id === sid).deliveryDays ?? null }; }""", sid)
    check('✏️ تعديل البيعة: المدة ظاهرة، وبتتغيّر، والفاضي بيشيل العدّاد', ed['a'] == '5' and ed['b'] == 10 and ed['c'] is None, ed)
    await page.evaluate("(sid) => { DATA.sales.find(x => x.id === sid).deliveryDays = 3; }", sid)
    await page.evaluate("(sid) => updateSaleStatus(sid, 'تحصيل')", sid); await page.wait_for_timeout(300)
    s3 = await page.evaluate(STATE, sid)
    check('⏱ لما العميل يستلم («تحصيل») الطلب بيخرج من الكارت والتنبيه بيروح', not s3['row'] and not s3['alarm'] and not s3['badge'], s3)
    check('⏱ من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_mix_recipe(b):
    """🧪 وصفة المكس: كام زيت، كام من التعتيق، وكام كحول تضيفه — والميزان يقف عند كام"""
    ctx, page, errs, info = await seeded(b, ctx_opts={'viewport': {'width': 390, 'height': 844}})
    r = await page.evaluate("""() => {
      const oilName = Object.keys(DATA.oils)[0];
      DATA.oils[oilName].remainingGrams = 500;
      const u = DATA.agingUnits.find(x => x.status === 'available') || DATA.agingUnits[0];
      Object.assign(u, { status: 'aging', oil: 'عود مضاوي', percent: 35, totalMl: 300, remainingMl: 300, totalCost: 300, dateFilled: todayLocal() });
      saveData(DATA); populateSelects();
      showTab('sale'); setSaleMode('scratch');
      const bottle = Object.keys(DATA.bottles).find(n => sizeToMl(n) === 100) || Object.keys(DATA.bottles)[0];
      document.getElementById('bottleSelect').value = bottle; document.getElementById('bottleSelect').dispatchEvent(new Event('change', { bubbles: true }));
      const ml = getActualMl(bottle, 'scratchActualMl');
      document.getElementById('oilPercent').value = 40;
      const fx = document.getElementById('useFixative'); if(fx && fx.checked){ fx.checked = false; fx.dispatchEvent(new Event('change', { bubbles: true })); }
      const um = document.getElementById('useMix'); um.checked = true; toggleMixMode();
      _mixComponents = [ { source: 'oil', name: oilName, percent: 50 }, { source: 'aged', name: u.id, percent: 50 } ];
      renderMixComponents(); updateMixTotalPercentMsg();
      const box = document.querySelector('#mixTotalPercentMsg .mix-recipe');
      // نفس المثال بالأرقام: 100 مل، 40%، نص زيت خام ونص تعتيق 35%
      const ex = document.createElement('div');
      ex.innerHTML = mixRecipeHtml({ ml: 100, pct: 40, fixG: 0, parts: [ { kind: 'oil', name: 'بكرات روج', takeG: 20 },
        { kind: 'aged', name: 'عود مضاوي', note: 'من التعتيق 300 مل — تركيز 35%', takeG: (20 / 0.35) * (0.35 + 0.8 * 0.65), oilEqG: 20, alcVolMl: (20 / 0.35) * 0.65 } ] });
      const c = computeScratchSale();
      return { ml, live: box ? box.innerText : '', ex: ex.innerText, alc: c.alcoholMl, steps: box ? box.querySelectorAll('.mr-s').length : 0 };
    }""")
    ex = r['ex']
    check('🧪 الوصفة بالمثال: زيت خام 20 جم، تعتيق 49.71 جم، كحول تضيفه 22.86 مل (≈ 18.29 جم)، والوزن النهائي 88 جم',
          '20 جم' in ex and '49.71' in ex and '22.86' in ex and '18.29' in ex and '88 جم' in ex and 'كحول تضيفه' in ex, ex)
    check('🧪 الوصفة بتشرح ليه الكحول أقل (37.14 مل جايين جاهزين مع التعتيق) وبتوري الميزان بعد كل خطوة', '37.14' in ex and '⚖️ الميزان 20' in ex and '⚖️ الميزان 69.71' in ex and '⚖️ الميزان 88' in ex, ex)
    check('🧪 الوصفة بتظهر في فورم البيع تحت المكس (3 خطوات: زيت، تعتيق، كحول)، والكحول نفس رقم الحسبة', r['steps'] == 3 and 'كحول تضيفه' in r['live'] and fmt_num(r['alc']) in r['live'], r)
    check('🧪 من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_bali_stand_grid(b):
    """🧮 «استندات بالعدد»: تكتب عدد كل استند (بيبدأ صفر دايماً) والبلي والإطارات بتتخصم وتتسجل بيعة واحدة"""
    ctx, page, errs, info = await seeded(b, ctx_opts={'viewport': {'width': 390, 'height': 844}})
    r = await page.evaluate("async () => {" + SALE_SET + """
      window.__uiAuto = { answer: '1' };
      DATA.baliBatches = DATA.baliBatches.filter(x => !['2.5 مل', '4.5 مل'].includes(x.type));
      DATA.baliBatches.push({ id:'g25', type:'2.5 مل', oilName:'زيت تجربة', remaining:100, costPerUnit:6, dateMade:'2026-01-01' });
      DATA.baliBatches.push({ id:'g45', type:'4.5 مل', oilName:'زيت تجربة', remaining:60, costPerUnit:10, dateMade:'2026-01-01' });
      const T25 = 'استند 25 بلية وسط (2.5 مل)', T10 = 'استند 10 بليات وسط (2.5 مل)', TK = 'استند 25 بلية كبيرة (4.5 مل)';
      const sup = n => DATA.supplies[n] || (DATA.supplies[n] = { count:0, price:0 });
      [T25, T10, TK].forEach(t => { const d = DATA.standTypes[t]; [d.frameSupply, d.packingSupply, d.extraSupply].filter(Boolean).forEach(n => { sup(n).count = 50; sup(n).price = 3; }); });
      if(!DATA.customers.length) DATA.customers.push({ id:'cG', name:'عميل الاستندات', phone:'01000000009' });
      saveData(DATA); populateSelects();
      showTab('sale'); setSaleMode('bali'); setBaliEntry('grid');
      const row = t => document.querySelector(`#baliStandGrid .bsg-row[data-type="${CSS.escape(t)}"]`);
      const setRow = (t, q, p) => { const r = row(t); const qi = r.querySelector('.bsg-q'), pi = r.querySelector('.bsg-p');
        qi.value = q; qi.dispatchEvent(new Event('input', {bubbles:true})); if(p != null){ pi.value = p; pi.dispatchEvent(new Event('input', {bubbles:true})); } };
      const out = {};
      out.shown = getComputedStyle(document.getElementById('baliStandGridWrap')).display !== 'none' && getComputedStyle(document.getElementById('baliNormalWrap')).display === 'none';
      out.rows = document.querySelectorAll('#baliStandGrid .bsg-row').length;
      out.zeros = [...document.querySelectorAll('#baliStandGrid .bsg-q')].every(i => i.value === '0');
      out.avail25 = row(T25).querySelector('.bsg-meta').textContent;
      __set('customerSelect', DATA.customers[0].id);
      setRow(T25, 2, 450); setRow(T10, 1, 200); setRow(TK, 1, 750);
      out.price = document.getElementById('salePrice').value; out.ro = document.getElementById('salePrice').readOnly;
      const f25 = DATA.standTypes[T25].frameSupply, f10 = DATA.standTypes[T10].frameSupply, fk = DATA.standTypes[TK].frameSupply, pk = DATA.standTypes[T25].packingSupply;
      const before = { n: DATA.sales.length, f25: sup(f25).count, f10: sup(f10).count, fk: sup(fk).count, pk: sup(pk).count };
      const g0 = getBaliGrouped();
      out.b25_0 = g0['2.5 مل'].totalCount; out.b45_0 = g0['4.5 مل'].totalCount;
      saleLiveUpdate();
      out.btnOn = !document.getElementById('confirmBtn').disabled;
      saleConfirmNow();
      await new Promise(r => setTimeout(r, 400));
      const s = DATA.sales[DATA.sales.length - 1], g1 = getBaliGrouped();
      out.newSale = DATA.sales.length === before.n + 1;
      out.mode = s.mode; out.items = (s.items || []).length; out.oil = s.oil; out.salePrice = s.salePrice;
      out.labels = (s.items || []).map(i => i.label);
      out.b25 = out.b25_0 - g1['2.5 مل'].totalCount; out.b45 = out.b45_0 - g1['4.5 مل'].totalCount;
      out.f25 = before.f25 - sup(f25).count; out.f10 = before.f10 - sup(f10).count; out.fk = before.fk - sup(fk).count; out.pk = before.pk - sup(pk).count;
      out.prices = DATA.standSalePrices;
      out.zerosAfter = [...document.querySelectorAll('#baliStandGrid .bsg-q')].every(i => i.value === '0');
      out.priceKept = row(T25).querySelector('.bsg-p').value;
      // اختيار الطريقة تاني: الأعداد ترجع صفر حتى لو كنت كاتب حاجة
      setRow(T25, 3); setBaliEntry('normal'); out.normalBack = getComputedStyle(document.getElementById('baliNormalWrap')).display !== 'none' && !document.getElementById('salePrice').readOnly;
      setBaliEntry('grid'); out.zerosReopen = row(T25).querySelector('.bsg-q').value === '0';
      // ➕ للسلة: كل نوع صنف لوحده
      setRow(T10, 2); setRow(TK, 1); addCurrentLineToCart();
      out.cart = SALE_CART.length; out.cartZero = row(T10).querySelector('.bsg-q').value === '0';
      SALE_CART = []; renderSaleCart();
      return out; }""")
    check('🧮 زرار «استندات بالعدد» بيظهر جدول فيه كل أنواع الاستندات والأعداد كلها صفر', r['shown'] and r['rows'] >= 5 and r['zeros'], r)
    check('🧮 المتاح محسوب من البلي والإطارات (100 بلية ÷ 25 = 4 استند)', 'متاح 4' in r['avail25'].replace('\n', ' '), r['avail25'])
    check('🧮 السعر الإجمالي بيتحسب لوحده من العدد × سعر الاستند ومقفول', r['price'] == '1850' and r['ro'] and r['btnOn'], r)
    check('🧮 التأكيد بيسجّل بيعة واحدة مجمّعة فيها صنف لكل نوع استند', r['newSale'] and r['mode'] == 'multi' and r['items'] == 3 and abs(r['salePrice'] - 1850) < 1e-6 and '3 أصناف' in r['oil'], r)
    check('🧮 البلي اتخصم صح (2×25 + 10 = 60 بلية 2.5، و25 بلية 4.5)', r['b25'] == 60 and r['b45'] == 25, r)
    check('🧮 الإطارات والتغليف اتخصموا بعدد الاستندات', r['f25'] == 2 and r['f10'] == 1 and r['fk'] == 1 and r['pk'] >= 2, r)
    check('🧮 بعد التأكيد الأعداد رجعت صفر وسعر كل استند متفتكر', r['zerosAfter'] and r['priceKept'] == '450' and r['prices'].get('استند 25 بلية وسط (2.5 مل)') == 450, r)
    check('🧮 الرجوع للطريقة العادية بيفك قفل السعر، واختيار «بالعدد» تاني بيبدأ من صفر', r['normalBack'] and r['zerosReopen'], r)
    check('🧮 «➕ أضف للسلة» بيضيف كل نوع استند صنف لوحده والأعداد بترجع صفر', r['cart'] == 2 and r['cartZero'], r)
    check('🧮 من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_confirm_delivery(b):
    """⏱ الطلب اللي لسه ما اتأكدش مالوش مدة تسليم — ولما يتأكد بتفتح نافذة المدة والعدّ من يوم التأكيد"""
    ctx, page, errs, info = await seeded(b, ctx_opts={'viewport': {'width': 390, 'height': 844}})
    r = await page.evaluate("async () => {" + SALE_SET + """
      window.__uiAuto = { answer: '1' };
      DATA.readyPerfumes.push({ id:'rpCd', oilName:'زيت تجربة 1', percent:20, bottleName:'30 مل', ml:30, oilGrams:0, alcoholMl:0, useSticker:false, unitCost:60, count:10, remaining:10, dateMade:todayLocal() });
      if(!DATA.customers.length) DATA.customers.push({ id:'cCd', name:'عميل التأكيد', phone:'01000000010' });
      saveData(DATA); populateSelects();
      showTab('sale'); setSaleMode('ready');
      __set('readyPerfumeSaleSelect', 'rpCd'); __set('customerSelect', DATA.customers[0].id); __set('saleQty', 1); __set('salePrice', 300); __set('saleStatus', 'تجهيز');
      const out = {};
      __set('orderStatus', 'لم يتم التأكيد'); __set('saleDeliveryDays', 5); saleLiveUpdate();
      out.hidden = getComputedStyle(document.getElementById('saleDeliveryRow')).display === 'none';
      __set('orderStatus', 'تم التأكيد'); saleLiveUpdate();
      out.shownConf = getComputedStyle(document.getElementById('saleDeliveryRow')).display !== 'none';
      __set('orderStatus', 'لم يتم التأكيد'); saleLiveUpdate();
      saleConfirmNow(); await new Promise(r => setTimeout(r, 300));
      const s = DATA.sales[DATA.sales.length - 1];
      out.unconf = s.orderStatus === 'لم يتم التأكيد'; out.noDays = s.deliveryDays === undefined; out.noInfo = saleDeliveryInfo(s) === null && !saleNeedsDelivery(s);
      // نرجّع تاريخ الطلب 3 أيام لورا — العدّ لازم يبدأ من يوم التأكيد مش من تاريخ الطلب
      s.date = dlAddDays(todayLocal(), -3);
      window.__uiAuto = { answer: '4' };
      await updateOrderStatus(s.id, 'تم التأكيد');
      out.days = s.deliveryDays; out.from = s.deliveryFrom === todayLocal();
      const i = saleDeliveryInfo(s); out.due = i && i.due === dlAddDays(todayLocal(), 4); out.left = i && i.left;
      // رجع «طلب التأجيل» → العدّاد يتشال
      window.__uiAuto = { answer: todayLocal() };
      await updateOrderStatus(s.id, 'طلب التأجيل');
      out.cleared = s.deliveryDays === undefined && s.deliveryFrom === undefined;
      // من نافذة التعديل: لو المدة فاضية بيسأل
      window.__uiAuto = { answer: '1' };
      openSaleEdit(s.id);
      out.editHidden = getComputedStyle(document.getElementById('saleEditDeliveryRow')).display === 'none';
      const o = document.getElementById('saleEditOrder'); o.value = 'تم التأكيد'; saleEditOrderChanged();
      out.editShown = getComputedStyle(document.getElementById('saleEditDeliveryRow')).display !== 'none';
      document.getElementById('saleEditDeliveryDays').value = '';
      window.__uiAuto = { answer: '6' };
      await saveSaleEdit();
      out.editDays = s.deliveryDays; out.editFrom = s.deliveryFrom === todayLocal();
      // إلغاء النافذة = من غير عدّاد
      window.__uiAuto = { answer: todayLocal() }; await updateOrderStatus(s.id, 'لم يتم التأكيد');
      window.__uiAuto = { answer: '1', cancel: true }; await updateOrderStatus(s.id, 'تم التأكيد');
      out.cancelNo = s.orderStatus === 'تم التأكيد' && s.deliveryDays === undefined;
      window.__uiAuto = { answer: '1' };
      return out; }""")
    check('⏱ خانة مدة التسليم مستخبية في فورم البيع لو الطلب «لم يتم التأكيد» وبتظهر لو «تم التأكيد»', r['hidden'] and r['shownConf'], r)
    check('⏱ الطلب غير المؤكد بيتسجل من غير مدة تسليم ومن غير عدّاد', r['unconf'] and r['noDays'] and r['noInfo'], r)
    check('⏱ تحويله «تم التأكيد» بيفتح نافذة المدة والعدّ من النهارده (مش من تاريخ الطلب)', r['days'] == 4 and r['from'] and r['due'] and r['left'] == 4, r)
    check('⏱ الطلب اللي رجع غير مؤكد العدّاد بتاعه بيتشال', r['cleared'], r)
    check('⏱ نافذة التعديل: الخانة للمؤكد بس، والتأكيد من غير مدة بيسأل عليها', r['editHidden'] and r['editShown'] and r['editDays'] == 6 and r['editFrom'], r)
    check('⏱ إلغاء نافذة المدة = طلب مؤكد من غير عدّاد', r['cancelNo'], r)
    check('⏱ من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_sale_sections_remember(b):
    """📂 السلة والعربون/الشحن بيفتكروا آخر حالة (مفتوح/مقفول) — بعد البيعة وبعد ما تقفل التطبيق وتفتحه"""
    ctx, page, errs, info = await seeded(b, ctx_opts={'viewport': {'width': 390, 'height': 844}})
    ST = """(() => { const secs = Array.from(document.querySelectorAll('#tab-sale .sale-section'));
      const lab = m => secs.find(x => (x.querySelector('.sale-section-label') || {}).textContent.trim().startsWith(m));
      return { cart: !lab('⑤').classList.contains('collapsed'), ship: !lab('⑥').classList.contains('collapsed') }; })()"""
    SALE = "async () => {" + SALE_SET + """
      window.__uiAuto = { answer: '1' };
      if(!DATA.readyPerfumes.find(x => x.id === 'rpSs')) DATA.readyPerfumes.push({ id:'rpSs', oilName:'زيت تجربة 1', percent:20, bottleName:'30 مل', ml:30, oilGrams:0, alcoholMl:0, useSticker:false, unitCost:60, count:10, remaining:10, dateMade:todayLocal() });
      if(!DATA.customers.length) DATA.customers.push({ id:'cSs', name:'عميل الأقسام', phone:'01000000011' });
      saveData(DATA); populateSelects(); showTab('sale'); setSaleMode('ready');
      __set('readyPerfumeSaleSelect', 'rpSs'); __set('customerSelect', DATA.customers[0].id); __set('saleQty', 1); __set('salePrice', 300);
      const n = DATA.sales.length; saleConfirmNow(); await new Promise(r => setTimeout(r, 300)); return DATA.sales.length === n + 1; }"""
    await page.evaluate("showTab('sale')"); await page.wait_for_timeout(200)
    r0 = await page.evaluate(ST)
    for m in ['⑤', '⑥']:
        await page.evaluate(f"""(() => {{ const l = Array.from(document.querySelectorAll('#tab-sale .sale-section-label')).find(x => x.textContent.trim().startsWith('{m}')); l.scrollIntoView(); l.click(); }})()""")
        await page.wait_for_timeout(120)
    r1 = await page.evaluate(ST)
    ok1 = await page.evaluate(SALE)
    r2 = await page.evaluate(ST)
    check('📂 أول مرة مقفولين، ولو فتحتهم بيفضلوا مفتوحين بعد تسجيل البيعة', (not r0['cart']) and (not r0['ship']) and r1['cart'] and r1['ship'] and ok1 and r2['cart'] and r2['ship'], (r0, r1, ok1, r2))
    await page.reload(); await page.wait_for_timeout(1500)
    await page.evaluate("showTab('sale')"); await page.wait_for_timeout(200)
    r3 = await page.evaluate(ST)
    check('📂 بعد ما تقفل التطبيق وتفتحه بيفضلوا على آخر حالة (مفتوحين)', r3['cart'] and r3['ship'], r3)
    await page.evaluate("""(() => { const l = Array.from(document.querySelectorAll('#tab-sale .sale-section-label')).find(x => x.textContent.trim().startsWith('⑥')); l.click(); })()""")
    await page.wait_for_timeout(120)
    ok2 = await page.evaluate(SALE)
    r4 = await page.evaluate(ST)
    check('📂 لو قفلت العربون/الشحن بيفضل مقفول بعد البيعة، والسلة لسه مفتوحة', ok2 and r4['cart'] and not r4['ship'], (ok2, r4))
    check('📂 من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_customer_address(b):
    """🏠 المنطقة والشارع بقوا خانة واحدة «العنوان» نص حر — والبيانات القديمة بتتدمج"""
    ctx, page, errs, info = await seeded(b)
    r = await page.evaluate("""() => {
      const out = {};
      // الداتا القديمة: منطقة وشارع منفصلين → «المنطقة — الشارع»
      const d = JSON.parse(JSON.stringify(DATA));
      d.customers.push({ id:'cOld', name:'عميل قديم', area:'مدينة نصر', street:'عباس العقاد 12', governorate:'القاهرة' });
      d.customers.push({ id:'cOld2', name:'عميل منطقة بس', area:'الدقي', street:'' });
      d.areaOrder = ['مدينة نصر']; d.streetOrder = ['x'];
      const m = migrate(d) || d;
      const o1 = m.customers.find(c => c.id === 'cOld'), o2 = m.customers.find(c => c.id === 'cOld2');
      out.mig = o1.address === 'مدينة نصر — عباس العقاد 12' && !('area' in o1) && !('street' in o1) && o2.address === 'الدقي' && !m.areaOrder && !m.streetOrder;
      // الفورم: خانة نص حر واحدة (مفيش قوايم منسدلة للمنطقة والشارع)
      showTab('customers');
      const inp = document.getElementById('customerFormAddress');
      out.input = !!inp && inp.tagName === 'INPUT' && inp.type === 'text' && !document.getElementById('customerFormArea') && !document.getElementById('customerFormStreet');
      document.getElementById('customerFormName').value = 'عميل العنوان';
      document.getElementById('customerFormPhone').value = '01000000012';
      setCustomerGov('الجيزة');
      inp.value = '  فيصل — شارع العشرين، عمارة 5 الدور التالت  ';
      saveCustomer();
      const c = DATA.customers.find(x => x.name === 'عميل العنوان');
      out.saved = c && c.address === 'فيصل — شارع العشرين، عمارة 5 الدور التالت' && !('area' in c) && !('street' in c);
      out.full = custFullAddress(c) === 'الجيزة — فيصل — شارع العشرين، عمارة 5 الدور التالت';
      out.table = document.getElementById('customersTable').textContent.includes('شارع العشرين') && document.getElementById('customersTable').querySelector('tr').textContent.includes('العنوان');
      // البحث بالعنوان
      document.getElementById('customerSearch').value = 'العشرين'; renderCustomers();
      out.search = document.getElementById('customersTable').textContent.includes('عميل العنوان');
      document.getElementById('customerSearch').value = ''; renderCustomers();
      // التعديل من الفورم بيرجّع العنوان في الخانة
      editCustomer(c.id); out.editFill = document.getElementById('customerFormAddress').value === c.address;
      document.getElementById('customerFormAddress').value = 'الهرم'; saveCustomer();
      out.edited = c.address === 'الهرم';
      // التعديل في السطر
      inlineEditCustomer(c.id);
      const row = document.getElementById('inline-row-' + c.id), ai = row && row.querySelector('[data-field="address"]');
      out.inlineInput = !!ai && ai.tagName === 'INPUT' && !row.querySelector('select[data-field="area"]');
      ai.value = 'المهندسين — شارع شهاب'; saveInlineEdit(c.id);
      out.inlineSaved = c.address === 'المهندسين — شارع شهاب';
      // ترتيب «المحافظة ثم العنوان» شغال من غير أخطاء
      setCustomerSort('area'); setCustomerSort('date');
      return out; }""")
    check('🏠 البيانات القديمة: المنطقة والشارع اتدمجوا في «العنوان» (المنطقة — الشارع)', r['mig'], r)
    check('🏠 فورم العميل فيه خانة «العنوان» نص حر بدل قايمتي المنطقة والشارع', r['input'], r)
    check('🏠 العنوان بيتحفظ وبيظهر في الجدول ومع المحافظة', r['saved'] and r['full'] and r['table'], r)
    check('🏠 البحث بالعنوان، والتعديل من الفورم ومن السطر', r['search'] and r['editFill'] and r['edited'] and r['inlineInput'] and r['inlineSaved'], r)
    check('🏠 من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_dash_unconfirmed(b):
    """⏳ الطلبات اللي لسه ما اتأكدتش ظاهرة في «مواعيد التسليم» في مجموعة لوحدها — و✅ بيأكدها"""
    ctx, page, errs, info = await seeded(b, ctx_opts={'viewport': {'width': 390, 'height': 844}})
    r = await page.evaluate("""async () => {
      window.__uiAuto = { answer: '3' };
      DATA.sales.forEach(s => { if(s.status === 'تجهيز' || s.status === 'تسليم') s.status = 'منتهي'; });
      if(!DATA.customers.length) DATA.customers.push({ id:'cU', name:'عميل التأكيد', phone:'01000000013' });
      const c = DATA.customers[0], t = todayLocal();
      const mk = (id, ord, extra) => Object.assign({ id, date: dlAddDays(t, -2), customer: c.name, customerId: c.id, mode:'ready', oil:'زيت تجربة', bottle:'30 مل', qty:1,
        cost:60, salePrice:300, profit:240, status:'تجهيز', source:'واتساب', orderStatus: ord, history:[], items:null }, extra || {});
      DATA.sales.push(mk('uNew', 'لم يتم التأكيد'));
      DATA.sales.push(mk('uPost', 'طلب التأجيل', { followUpDate: t }));
      DATA.sales.push(mk('uCan', 'ملغي'));
      DATA.sales.push(mk('uConf', 'تم التأكيد', { deliveryDays: 5 }));
      saveData(DATA); showTab('dashboard'); renderDeliveryDeadlines();
      const box = document.getElementById('dlUnconfBox'), pbox = document.getElementById('dlPostBox'), out = {};
      out.box = !!box && box.open;
      out.n = box ? box.querySelectorAll('.dl-row').length : 0;
      out.sum = box ? box.querySelector('summary').textContent : '';
      out.pn = pbox ? pbox.querySelectorAll('.dl-row').length : 0;
      out.psum = pbox ? pbox.querySelector('summary').textContent : '';
      out.firstDue = pbox ? pbox.querySelector('.dl-row').classList.contains('dl-fu-due') : false;
      out.notInMain = !Array.from(document.querySelectorAll('#dashDeliveryBox > .dl-list .dl-cust')).some(() => false) && document.querySelectorAll('#dashDeliveryBox > .dl-list .dl-row').length === 1;
      // الطي بيتفتكر
      box.open = false; dlUnconfToggle(box); renderDeliveryDeadlines();
      out.keptClosed = !document.getElementById('dlUnconfBox').open;
      // ✅ تأكيد من الرئيسية → بيسأل على المدة ويطلع من المجموعة
      await dlConfirmFromDash('uNew');
      const s = DATA.sales.find(x => x.id === 'uNew');
      out.conf = s.orderStatus === 'تم التأكيد' && s.deliveryDays === 3;
      out.left = document.getElementById('dlUnconfBox') ? document.getElementById('dlUnconfBox').querySelectorAll('.dl-row').length : 0;
      out.postLeft = document.getElementById('dlPostBox') ? document.getElementById('dlPostBox').querySelectorAll('.dl-row').length : 0;
      out.mainNow = document.querySelectorAll('#dashDeliveryBox > .dl-list .dl-row').length;
      return out; }""")
    check('⏳ مجموعة «طلبات لسه ما اتأكدتش» ظاهرة ومفتوحة فيها غير المؤكد بس (من غير التأجيل والملغي)', r['box'] and r['n'] == 1 and 'طلب لسه ما اتأكدش' in r['sum'], r)
    check('🔁 التأجيل في قسم لوحده «طلب مؤجل» ومتابعته النهارده متعلّمة، والطلبات دي مش جوه قايمة العدّاد', r['pn'] == 1 and 'مؤجل' in r['psum'] and r['firstDue'] and r['notInMain'], r)
    check('⏳ لو قفلت المجموعة بتفضل مقفولة', r['keptClosed'], r)
    check('⏳ ✅ من الرئيسية بيأكد الطلب ويسأل على المدة وينقله لقايمة العدّاد', r['conf'] and r['left'] == 0 and r['postLeft'] == 1 and r['mainNow'] == 2, r)
    check('⏳ من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_cancel_postponed(b):
    """❌ زرار «إلغاء الطلب» في مواعيد التسليم + 🔁 المؤجل والملغي مش بيتحسبوا في الربح ولا الحسبة الشهرية"""
    ctx, page, errs, info = await seeded(b, ctx_opts={'viewport': {'width': 390, 'height': 844}})
    r = await page.evaluate("""async () => {
      window.__uiAuto = { answer: 'العميل غيّر رأيه' };
      DATA.sales.forEach(s => { if(s.status === 'تجهيز' || s.status === 'تسليم') s.status = 'منتهي'; });
      if(!DATA.customers.length) DATA.customers.push({ id:'cU', name:'عميل الإلغاء', phone:'01000000014' });
      const c = DATA.customers[0], t = todayLocal();
      const mk = (id, ord, extra) => Object.assign({ id, date: t, customer: c.name, customerId: c.id, mode:'ready', oil:'زيت تجربة', bottle:'30 مل', qty:1,
        cost:60, salePrice:300, profit:240, status:'تجهيز', source:'واتساب', orderStatus: ord, history:[], items:null, rev:{ mode:'ready', qty:1 } }, extra || {});
      const out = {};
      const base = { day: getDaySalesSummary(t).totalProfit, dayRev: getDaySalesSummary(t).totalRevenue };
      DATA.sales.push(mk('cConf', 'تم التأكيد', { deliveryDays: 5 }));
      DATA.sales.push(mk('cPost', 'طلب التأجيل', { followUpDate: dlAddDays(t, 3), salePrice: 500, profit: 400 }));
      saveData(DATA); showTab('dashboard'); renderDashboard();
      // 📊 المؤجل مش في ربح اليوم / الشهر / التحليل / إجماليات السجل
      const d1 = getDaySalesSummary(t);
      out.dayProfit = d1.totalProfit - base.day; out.dayRev = d1.totalRevenue - base.dayRev;
      out.dayHasPost = d1.sales.some(s => s.id === 'cPost');
      out.kpiNote = (document.getElementById('dashCards') || {}).textContent || '';
      { const x = DATA.sales.find(s => s.id === 'cConf'); x.status = 'تحصيل'; const d = getDaySalesSummary(t); out.dlvProfit = d.totalProfit - base.day; out.dlvRev = d.totalRevenue - base.dayRev; out.countsDlv = saleCountsInProfit(x); x.status = 'تجهيز'; }
      out.counts = !saleCountsInProfit(DATA.sales.find(s => s.id === 'cConf')) && !saleCountsInProfit(DATA.sales.find(s => s.id === 'cPost'));
      showTab('sales'); renderSalesLog();
      out.logProfit = document.getElementById('totalProfit').textContent;
      out.logNote = (document.getElementById('totalPostNote') || {}).textContent || '';
      showTab('dashboard'); renderDeliveryDeadlines();
      // ❌ موجود في صف العدّاد وفي صف المؤجل
      const main = document.querySelector('#dashDeliveryBox > .dl-list .dl-row');
      out.mainBtn = !!(main && main.querySelector('.dl-ib.bad'));
      const pbox = document.getElementById('dlPostBox');
      out.postBtn = !!(pbox && pbox.querySelector('.dl-ib.bad'));
      out.postFu = !!(pbox && pbox.querySelector('[onclick^="dlPostponeFollowUp"]'));
      // 📅 تغيير ميعاد المتابعة
      window.__uiAuto = { answer: dlAddDays(t, 7) };
      await dlPostponeFollowUp('cPost');
      out.fu = DATA.sales.find(s => s.id === 'cPost').followUpDate === dlAddDays(t, 7);
      // ❌ إلغاء من الرئيسية
      window.__uiAuto = { answer: 'العميل غيّر رأيه' };
      await dlCancelFromDash('cConf');
      const sc = DATA.sales.find(s => s.id === 'cConf');
      out.cancelled = sc.orderStatus === 'ملغي' && sc.profit === 0 && sc.salePrice === 0 && sc.cancelReason === 'العميل غيّر رأيه';
      out.goneFromMain = !document.querySelectorAll('#dashDeliveryBox > .dl-list .dl-row').length;
      await dlCancelFromDash('cPost');
      out.postCancelled = DATA.sales.find(s => s.id === 'cPost').orderStatus === 'ملغي' && !document.getElementById('dlPostBox');
      const d2 = getDaySalesSummary(t);
      out.dayAfter = d2.totalProfit - base.day;
      // «لأ» في التأكيد = مفيش إلغاء
      DATA.sales.push(mk('cKeep', 'تم التأكيد', { deliveryDays: 2 })); saveData(DATA);
      window.__uiAuto = { answer: 'x', cancel: true };
      await dlCancelFromDash('cKeep');
      out.kept = DATA.sales.find(s => s.id === 'cKeep').orderStatus === 'تم التأكيد';
      window.__uiAuto = { answer: '3' };
      return out; }""")
    check('📊 المؤجل والمؤكد اللي لسه بيتجهّز مش داخلين في ربح/مبيعات اليوم (التقويم)، والمؤكد بيدخل لما يتسلّم (240 / 300)', abs(r['dayProfit']) < 1e-6 and abs(r['dayRev']) < 1e-6 and abs(r['dlvProfit'] - 240) < 1e-6 and abs(r['dlvRev'] - 300) < 1e-6 and r['countsDlv'] and not r['dayHasPost'] and r['counts'], r)
    check('📊 كارت «ربح مبيعات الشهر» بيقول إن فيه مؤجل مش محسوب، وإجمالي السجل من غير المؤجل', 'مش محسوب' in r['kpiNote'] and 'مؤجل' in r['logNote'], {k: r[k] for k in ('logProfit', 'logNote')})
    check('❌ زرار الإلغاء موجود في صف العدّاد وفي صف المؤجل، و📅 ميعاد المتابعة بيتغيّر', r['mainBtn'] and r['postBtn'] and r['postFu'] and r['fu'], r)
    check('❌ الإلغاء من الرئيسية: الطلب بقى «ملغي» بسعر وربح صفر وسبب، واختفى من القايمة (والمؤجل كمان)', r['cancelled'] and r['goneFromMain'] and r['postCancelled'] and abs(r['dayAfter']) < 1e-6, r)
    check('❌ «لأ، سيبه» = الطلب فضل زي ما هو', r['kept'], r)
    check('❌ من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_month_net(b):
    """🧮 كارت «صافي ربح مبيعات الشهر» = ربح المبيعات اللي العميل استلمها − المصروفات اللي بتخصم من الربح (زي تحليل النتائج)"""
    ctx, page, errs, info = await seeded(b, ctx_opts={'viewport': {'width': 1280, 'height': 900}})
    r = await page.evaluate("""() => {
      const t = todayLocal(), m = t.slice(0, 7), prev = dlAddDays(m + '-01', -1);
      DATA.sales = DATA.sales.filter(s => String(s.date).slice(0, 7) !== m); DATA.expenses = DATA.expenses.filter(e => String(e.date).slice(0, 7) !== m);
      const card = l => [...document.querySelectorAll('#dashCards .kpi')].find(k => k.querySelector('.kpi-l').textContent.trim().endsWith(l));
      const read = () => { renderDashboard(); const k = card('صافي ربح مبيعات الشهر'); return { v: k.querySelector('.kpi-v').textContent, s: k.querySelector('.kpi-s').textContent, bad: k.classList.contains('bad') }; };
      const cash = () => computeCash().balance;
      const sale = (id, ord, profit, date, st) => DATA.sales.push({ id, date: date || t, customer:'عميل', mode:'ready', oil:'زيت', bottle:'30 مل', qty:1, cost:100, salePrice:100 + profit, profit, status: st || 'منتهي', orderStatus:ord, history:[] });
      const exp = (id, amount, ap, date) => DATA.expenses.push({ id, date: date || t, category:'تسويق', description:'', amount, affectsProfit:ap, affectsInventory:false });
      const out = {};
      sale('n1', 'تم التأكيد', 1000); sale('n2', 'لم يتم التأكيد', 5000); sale('n3', 'ملغي', 7000); sale('n4', 'تم التأكيد', 9000, prev); sale('n5', 'تم التأكيد', 2500, t, 'تجهيز');
      out.none = read();
      exp('e1', 300, true); exp('e2', 4000, false); exp('e3', 800, true, prev);
      const c0 = cash(); out.net = read(); out.cashSame = cash() === c0;
      document.getElementById('analysisFrom').value = m + '-01'; document.getElementById('analysisTo').value = t; runAnalysis();
      out.analysis = document.getElementById('analysisSummaryTable').rows[9].cells[1].textContent;
      out.gross = card('💚 ربح مبيعات الشهر').querySelector('.kpi-v').textContent;
      exp('e4', 900, true); out.neg = read();
      out.want = { none: fmt(1000), net: fmt(700), neg: fmt(-200), exp: fmt(300) };
      return out; }""")
    w = r['want']
    check('🧮 صافي ربح الشهر = ربح اللي اتسلّم − مصروفات الشهر اللي بتخصم من الربح (1000 − 300 = 700)', r['net']['v'].startswith(w['net'] + ' ') and w['exp'] in r['net']['s'] and r['gross'].startswith(w['none'] + ' '), r)
    check('🧮 نفس رقم «الربح الصافي» في تحليل النتائج، والكاش ما اتحركش', r['analysis'].startswith(w['net'] + ' ') and r['cashSame'], r)
    check('🧮 من غير مصروفات = نفس الربح، والسالب بيبقى أحمر', r['none']['v'].startswith(w['none'] + ' ') and 'مفيش مصروفات' in r['none']['s'] and r['neg']['bad'] and r['neg']['v'].startswith(w['neg'] + ' '), r)
    check('🧮 من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_profit_on_delivery(b):
    """📦 البيعة المؤكدة بتتحسب في «مواعيد التسليم» بس، وبتدخل الربح أول ما العميل يستلم — في الرئيسية والتقويم والتحليل والسجل، والخزنة على قاعدتها القديمة"""
    ctx, page, errs, info = await seeded(b, ctx_opts={'viewport': {'width': 1280, 'height': 900}})
    r = await page.evaluate("""() => {
      const t = todayLocal(), m = t.slice(0, 7), out = {};
      DATA.sales = []; DATA.expenses = DATA.expenses.filter(e => String(e.date).slice(0, 7) !== m);
      const s = { id:'pd1', date:t, customer:'عميل الاستلام', mode:'ready', oil:'زيت', bottle:'30 مل', qty:1, cost:600, salePrice:1000, profit:400, status:'تجهيز', orderStatus:'تم التأكيد', deliveryDays:3, history:[], items:null };
      DATA.sales.push(s);
      const card = l => [...document.querySelectorAll('#dashCards .kpi')].find(k => k.querySelector('.kpi-l').textContent.trim().endsWith(l));
      const num = x => Number(String(x).replace(/[^0-9.-]/g, ''));
      const mini = l => [...document.querySelectorAll('#dashCards .kpi-mini')].find(k => k.querySelector('span').textContent.endsWith(l)).querySelector('b').textContent;
      const snap = () => {
        renderDashboard(); renderDeliveryDeadlines(); renderSalesLog();
        document.getElementById('analysisFrom').value = m + '-01'; document.getElementById('analysisTo').value = t; runAnalysis();
        const d = getDaySalesSummary(t), pipe = [...document.getElementById('analysisPipelineTable').rows].map(x => x.textContent);
        return { month: num(card('💚 ربح مبيعات الشهر').querySelector('.kpi-v').textContent), net: num(card('صافي ربح مبيعات الشهر').querySelector('.kpi-v').textContent),
          week: num(mini('ربح آخر 7 أيام')), weekSales: num(mini('مبيعات آخر 7 أيام')),
          note: card('💚 ربح مبيعات الشهر').querySelector('.kpi-s').textContent, day: d.totalProfit, dayRev: d.totalRevenue, an: num(document.getElementById('analysisSummaryTable').rows[9].cells[1].textContent),
          log: num(document.getElementById('totalProfit').textContent), logNote: document.getElementById('totalPostNote').textContent, dl: !!document.querySelector('#dashDeliveryBox > .dl-list .dl-row'), dlTxt: (document.querySelector('#dashDeliveryBox > .dl-prep') || {}).textContent || '',
          pipe: pipe.some(x => x.includes(s.status) && x.includes(sfmt(1000))), cash: computeCash().balance }; };
      out.prep = snap(); s.status = 'تسليم'; out.ship = snap(); s.status = 'تحصيل'; out.got = snap(); s.status = 'منتهي'; out.done = snap(); s.status = 'تسليم'; out.back = snap();
      return out; }""")
    keys = ('month', 'net', 'week', 'day', 'an', 'log')
    check('📦 «تجهيز» و«تسليم»: صفر في كل الأرقام (الشهر، الصافي، الأسبوع، التقويم، التحليل، السجل)', all(r[k][x] == 0 for k in ('prep', 'ship', 'back') for x in keys + ('weekSales', 'dayRev')), r)
    check('📦 وموجودة في «مواعيد التسليم» بربحها 400، والكارت والسجل بيقولوا «مؤكد لسه ما اتسلّمش»', all(r[k]['dl'] and '400' in r[k]['dlTxt'] and 'لسه ما اتسلّمش' in r[k]['note'] and 'لسه ما اتسلّمش' in r[k]['logNote'] for k in ('prep', 'ship')), r)
    check('📦 أول ما العميل يستلم («تحصيل» ثم «منتهي»): 400 ربح و1000 مبيعات في كل الأماكن، وخرجت من مواعيد التسليم', all(r[k][x] == 400 for k in ('got', 'done') for x in keys) and all(r[k]['weekSales'] == 1000 and r[k]['dayRev'] == 1000 and not r[k]['dl'] and 'لسه ما اتسلّمش' not in r[k]['note'] + r[k]['logNote'] for k in ('got', 'done')), r)
    check('📦 «خط البيع والتحصيل» في التحليل لسه بيعرض كل المراحل، والخزنة على قاعدتها القديمة (الـ 1000 بتدخل عند «منتهي» بس)', all(r[k]['pipe'] for k in ('prep', 'ship', 'got', 'done')) and all(abs(r[k]['cash'] - r['prep']['cash']) < 1e-6 for k in ('ship', 'got', 'back')) and abs(r['done']['cash'] - r['prep']['cash'] - 1000) < 1e-6, r)
    check('📦 من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_dl_copy(b):
    """📋 زرار «نسخ الطلبية» في كل صف في «مواعيد التسليم» بينسخ نفس نص «📋 نسخ» اللي في السجل"""
    ctx, page, errs, info = await seeded(b, ctx_opts={'viewport': {'width': 390, 'height': 844}})
    r = await page.evaluate("""async () => {
      DATA.sales.forEach(s => { if(s.status === 'تجهيز' || s.status === 'تسليم') s.status = 'منتهي'; });
      if(!DATA.customers.length) DATA.customers.push({ id:'cC', name:'عميل النسخ', phone:'01000000015' });
      const c = DATA.customers[0], t = todayLocal();
      const mk = (id, ord, extra) => Object.assign({ id, date: t, customer: c.name, customerId: c.id, mode:'ready', oil:'زيت النسخ', bottle:'30 مل', qty:1,
        cost:60, salePrice:300, profit:240, status:'تجهيز', source:'واتساب', orderStatus: ord, history:[], items:null }, extra || {});
      DATA.sales.push(mk('kConf', 'تم التأكيد', { deliveryDays: 4 }));
      DATA.sales.push(mk('kNoDl', 'تم التأكيد'));
      DATA.sales.push(mk('kNew', 'لم يتم التأكيد'));
      DATA.sales.push(mk('kPost', 'طلب التأجيل', { followUpDate: t }));
      saveData(DATA); showTab('dashboard'); renderDeliveryDeadlines();
      const box = document.getElementById('dashDeliveryBox'), out = {};
      const rows = Array.from(box.querySelectorAll('.dl-row'));
      out.rows = rows.length;
      out.withCopy = rows.filter(r => r.querySelector('[onclick^="copyOrderInfo"]')).length;
      window.__copied = '';
      try{ navigator.clipboard.writeText = async (x) => { window.__copied = x; }; }catch(e){}
      document.execCommand = () => { window.__copied = document.activeElement && document.activeElement.value || ''; return true; };
      box.querySelector('#dlPostBox [onclick^="copyOrderInfo"]').click();
      await new Promise(r => setTimeout(r, 100));
      out.text = window.__copied;
      out.same = window.__copied === buildOrderInfoText(DATA.sales.find(s => s.id === 'kPost'));
      out.maxH = Math.max(...rows.map(r => r.getBoundingClientRect().height));
      return out; }""")
    check('📋 زرار النسخ موجود في كل صف في «مواعيد التسليم» (العدّاد، من غير مدة، غير المؤكد، المؤجل)', r['rows'] >= 4 and r['withCopy'] == r['rows'], r)
    check('📋 الزرار بينسخ نفس نص «معلومات الطلبية» بتاع السجل', r['same'] and 'زيت النسخ' in r['text'], r['text'][:120])
    check('📋 الصف ما كبرش (أقل من 140px على الموبايل)', r['maxH'] < 140, r['maxH'])
    check('📋 من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_dl_profit(b):
    """📈 صافي ربح كل طلب جوه صفه في «مواعيد التسليم»، وفوق المؤكد ملخص أرقام زي غير المؤكد — عرض بس من غير ما الكاش يتحرك"""
    ctx, page, errs, info = await seeded(b, ctx_opts={'viewport': {'width': 390, 'height': 844}})
    r = await page.evaluate("""async () => {
      DATA.sales.forEach(s => { if(s.status === 'تجهيز' || s.status === 'تسليم') s.status = 'منتهي'; });
      if(!DATA.customers.length) DATA.customers.push({ id:'cP', name:'عميل الربح', phone:'01000000017' });
      const c = DATA.customers[0], t = todayLocal(), out = {}, cash0 = computeCash().balance;
      const mk = (id, ord, extra) => Object.assign({ id, date: t, customer: c.name, customerId: c.id, mode:'ready', oil:'زيت الربح', bottle:'30 مل', qty:1,
        cost:60, salePrice:300, profit:240, status:'تجهيز', source:'واتساب', orderStatus: ord, history:[], items:null }, extra || {});
      DATA.sales.push(mk('pr1', 'تم التأكيد', { deliveryDays: 4 }));
      DATA.sales.push(mk('pr2', 'تم التأكيد', { deliveryDays: 2, salePrice: 200, profit: -15, status: 'تسليم' }));
      DATA.sales.push(mk('pr3', 'تم التأكيد', { salePrice: 150, profit: 95 }));
      DATA.sales.push(mk('pr4', 'لم يتم التأكيد', { profit: 77 }));
      saveData(DATA); showTab('dashboard'); renderDeliveryDeadlines();
      const box = document.getElementById('dashDeliveryBox');
      const rowOf = id => Array.from(box.querySelectorAll('.dl-row')).find(r => r.innerHTML.includes("'" + id + "'"));
      const pt = id => { const e = rowOf(id) && rowOf(id).querySelector('.dl-prof'); return e ? e.textContent : ''; };
      out.p1 = pt('pr1'); out.p2 = pt('pr2'); out.p3 = pt('pr3'); out.p4 = pt('pr4');
      out.negCls = !!(rowOf('pr2') && rowOf('pr2').querySelector('.dl-prof.neg'));
      const main = box.querySelector(':scope > .dl-prep');
      out.mainTxt = main ? main.textContent : '';
      out.moneyFirst = !!(main && main.querySelector('.dl-prep-sec') && main.querySelector('.dl-prep-sec').textContent.includes('أرقام الطلبات المؤكدة'));
      out.cashSame = Math.abs(computeCash().balance - cash0) < 1e-6;
      out.maxH = Math.max(...Array.from(box.querySelectorAll('.dl-row')).map(r => r.getBoundingClientRect().height));
      return out; }""")
    check('📈 صافي الربح جوه كل صف مؤكد (240 / −15 / 95)، والسالب متعلّم', 'صافي الربح' in r['p1'] and '240' in r['p1'] and '15' in r['p2'] and r['negCls'] and '95' in r['p3'], r)
    check('📈 غير المؤكد مكتوب «ربح متوقع» مش «صافي الربح»', 'ربح متوقع' in r['p4'] and '77' in r['p4'], r['p4'])
    check('📊 فوق المؤكد «أرقام الطلبات المؤكدة»: 3 طلبات، مبيعات 650، صافي ربح 320 (وغير المؤكد مش داخل)',
          r['moneyFirst'] and '650' in r['mainTxt'] and '320' in r['mainTxt'] and 'صافي الربح' in r['mainTxt'] and 'المتبقي على العملاء' in r['mainTxt'], r['mainTxt'][:250])
    check('📈 الكاش ما اتحركش، والصف ما كبرش (أقل من 140px على الموبايل)', r['cashSame'] and r['maxH'] < 140, r)
    sr = await page.evaluate("""() => {
      const t = todayLocal(), cash0 = computeCash().balance;
      DATA.paymentEvents = DATA.paymentEvents || [];
      DATA.sales.find(s => s.id === 'pr1').courier = { date: t, days: 2, company: 'بوسطة' };
      DATA.sales.find(s => s.id === 'pr2').courier = { date: t, days: 1, company: 'بوسطة' };
      DATA.paymentEvents.push({ id: 'pe1', saleId: 'pr2', amount: 50, date: t });
      showTab('dashboard'); renderDeliveryDeadlines();
      const c = document.querySelector('#dashDeliveryBox .dl-st.dl-ship .dl-ship-rem');
      const out = { txt: c ? c.textContent : '', cell: c ? c.closest('.dl-st').textContent : '' };
      DATA.paymentEvents = DATA.paymentEvents.filter(e => e.id !== 'pe1');
      return out; }""")
    check('🚚 خانة «مع الشحن» فيها إجمالي المتبقي (300 + 200 − 50 = 450) وعدد الطلبات 2', '450' in sr['txt'] and '2' in sr['cell'], sr)
    check('📈 من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_unconfirmed_out(b):
    """⏳ «لم يتم التأكيد» برّه ربح ومبيعات الشهر، وفوق قايمته ملخص (المبيعات، الربح، المتبقي، البلي…) — والكاش ما اتلمسش"""
    ctx, page, errs, info = await seeded(b, ctx_opts={'viewport': {'width': 390, 'height': 844}})
    r = await page.evaluate("""async () => {
      DATA.sales.forEach(s => { if(s.status === 'تجهيز' || s.status === 'تسليم') s.status = 'منتهي'; });
      if(!DATA.customers.length) DATA.customers.push({ id:'cQ', name:'عميل غير مؤكد', phone:'01000000016' });
      const c = DATA.customers[0], t = todayLocal(), out = {};
      const d0 = getDaySalesSummary(t), cash0 = computeCash().balance;
      const mk = (id, ord, extra) => Object.assign({ id, date: t, customer: c.name, customerId: c.id, mode:'bali', oil:'زيت تجربة', bottle:'4.5 مل', qty:10,
        cost:100, salePrice:350, profit:250, status:'تجهيز', source:'واتساب', orderStatus: ord, history:[], items:null }, extra || {});
      DATA.sales.push(mk('qNew', 'لم يتم التأكيد'));
      DATA.sales.push(mk('qNew2', 'لم يتم التأكيد', { mode:'ready', bottle:'30 مل', qty:1, salePrice:150, profit:90, status:'تسليم' }));
      DATA.sales.push(mk('qConf', 'تم التأكيد', { deliveryDays: 4, salePrice:200, profit:120, mode:'ready', bottle:'30 مل', qty:1 }));
      DATA.sales.push(mk('qDone', 'تم التأكيد', { status:'تحصيل', salePrice:200, profit:120, mode:'ready', bottle:'30 مل', qty:1 }));
      saveData(DATA); showTab('dashboard'); renderDashboard();
      const d1 = getDaySalesSummary(t);
      out.dProf = d1.totalProfit - d0.totalProfit; out.dRev = d1.totalRevenue - d0.totalRevenue;
      out.cashSame = Math.abs(computeCash().balance - cash0) < 1e-6;
      out.kpi = (document.getElementById('dashCards') || {}).textContent || '';
      showTab('sales'); renderSalesLog();
      out.logNote = (document.getElementById('totalPostNote') || {}).textContent || '';
      showTab('dashboard'); renderDeliveryDeadlines();
      const box = document.getElementById('dlUnconfBox');
      const sum = box && box.querySelector('.dl-grp-sum');
      out.sumTxt = sum ? sum.textContent : '';
      out.sumBeforeList = !!(sum && sum.nextElementSibling && sum.nextElementSibling.classList.contains('dl-list'));
      out.mainPrep = (document.querySelector('#dashDeliveryBox > .dl-prep') || {}).textContent || '';
      return out; }""")
    check('⏳ «لم يتم التأكيد» مش داخل في ربح/مبيعات اليوم والشهر — المؤكد اللي اتسلّم بس (120 / 200)، والكاش ما اتحركش', abs(r['dProf'] - 120) < 1e-6 and abs(r['dRev'] - 200) < 1e-6 and r['cashSame'], r)
    check('⏳ كارت الشهر وإجمالي السجل بيقولوا إن فيه غير مؤكد مش محسوب', 'غير مؤكد' in r['kpi'] and 'غير مؤكد' in r['logNote'], r['logNote'])
    check('📊 فوق قايمة «لسه ما اتأكدتش» ملخص: إجمالي المبيعات 500 والربح 340 وطلبين', r['sumBeforeList'] and '500' in r['sumTxt'] and '340' in r['sumTxt'] and 'إجمالي المبيعات' in r['sumTxt'] and 'الربح المتوقع' in r['sumTxt'], r['sumTxt'][:200])
    check('🍶 الملخص فيه البلي (10 عبوات 4.5 مل) للي في «تجهيز» بس، وكارت تجهيز المؤكد ما دخلوش', 'البلي' in r['sumTxt'] and '4.5 مل: 10' in r['sumTxt'] and '4.5 مل: 10' not in r['mainPrep'], r)
    check('⏳ من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_dl_finish(b):
    """✔ «الطلب خلص» من مواعيد التسليم + سعر الشحن الفعلي لو الطلب مع شركة شحن"""
    ctx, page, errs, info = await seeded(b, ctx_opts={'viewport': {'width': 390, 'height': 844}})
    r = await page.evaluate("""async () => {
      DATA.sales.forEach(s => { if(s.status === 'تجهيز' || s.status === 'تسليم') s.status = 'منتهي'; });
      if(!DATA.customers.length) DATA.customers.push({ id:'cF', name:'عميل الإنهاء', phone:'01000000017' });
      const c = DATA.customers[0], t = todayLocal(), out = {};
      const mk = (id, extra) => Object.assign({ id, date: t, customer: c.name, customerId: c.id, mode:'ready', oil:'زيت الإنهاء', bottle:'30 مل', qty:1,
        cost:160, salePrice:400, profit:240, shippingTotal:60, shippingPaid:0, shippingNet:60, status:'تجهيز', source:'واتساب', orderStatus:'تم التأكيد', deliveryDays:3, history:[], items:null }, extra || {});
      DATA.sales.push(mk('fShip', { status:'تسليم', courier:{ date: t, days: 2, company:'بوسطة' } }));
      DATA.sales.push(mk('fHand', { shippingTotal:0, shippingNet:0, cost:100, profit:300 }));
      DATA.sales.push(mk('fKeep'));
      DATA.sales.push(mk('fSame', { status:'تسليم', courier:{ date: t, days: 2 } }));
      saveData(DATA); showTab('dashboard'); renderDeliveryDeadlines();
      const rows = Array.from(document.querySelectorAll('#dashDeliveryBox > .dl-list .dl-row'));
      out.rows = rows.length; out.withFinish = rows.filter(r => r.querySelector('[onclick^="dlFinishFromDash"]')).length;
      out.maxH = Math.max(...rows.map(r => r.getBoundingClientRect().height));
      const cash0 = computeCash().balance;
      window.__uiAuto = { fields: { ship: '75' } };
      await dlFinishFromDash('fShip');
      const a = DATA.sales.find(s => s.id === 'fShip');
      out.ship = { st: a.status, ship: a.shippingTotal, net: a.shippingNet, cost: a.cost, profit: a.profit, dist: !!a.profitDistributed, act: a.courier.actualCost,
        hist: (a.history || []).some(h => h.status === 'سعر الشحن الفعلي'), fin: (a.history || []).some(h => h.newStatus === 'منتهي') };
      out.cashIn = computeCash().balance - cash0;
      window.__uiAuto = { fields: { ship: '60' } };
      await dlFinishFromDash('fSame');
      const sm = DATA.sales.find(s => s.id === 'fSame');
      out.same = sm.status === 'منتهي' && sm.profit === 240 && sm.cost === 160 && !(sm.history || []).some(h => h.status === 'سعر الشحن الفعلي');
      window.__uiAuto = {};
      await dlFinishFromDash('fHand');
      const h = DATA.sales.find(s => s.id === 'fHand');
      out.hand = h.status === 'منتهي' && h.profit === 300 && h.shippingTotal === 0;
      window.__uiAuto = { cancel: true };
      await dlFinishFromDash('fKeep');
      out.kept = DATA.sales.find(s => s.id === 'fKeep').status === 'تجهيز';
      out.left = document.querySelectorAll('#dashDeliveryBox > .dl-list .dl-row').length;
      window.__uiAuto = { answer: '3' };
      return out; }""")
    check('✔ زرار «الطلب خلص» موجود في صفوف الطلبات المؤكدة، والصف ما كبرش', r['rows'] == 4 and r['withFinish'] == 4 and r['maxH'] < 140, r)
    s = r['ship']
    check('🚚 مع شركة شحن: سعر الشحن الفعلي 75 بدل 60 → التكلفة 175 والربح 225 والطلب منتهي واتوزّع', s['st'] == 'منتهي' and s['ship'] == 75 and s['net'] == 75 and abs(s['cost'] - 175) < 1e-6 and abs(s['profit'] - 225) < 1e-6 and s['dist'] and s['act'] == 75 and s['hist'] and s['fin'], s)
    check('💵 الخزنة دخلها سعر البيع زي «منتهي» العادي (400)', abs(r['cashIn'] - 400) < 1e-6, r['cashIn'])
    check('✔ نفس سعر الشحن = الربح ما اتغيّرش، ومن غير شحن = مفيش خانة شحن والربح زي ما هو', r['same'] and r['hand'], r)
    check('✔ «لأ» = الطلب فضل «تجهيز» وهو لوحده اللي فاضل في القايمة', r['kept'] and r['left'] == 1, r)
    check('✔ من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_customer_followup(b):
    """📞 متابعة العملاء: بيظهروا في الرئيسية بعد آخر بيعة بعدد أيام (التلقائي 45)، و✓ و✕ و🗑 والمربع بيعدّل المدة"""
    ctx, page, errs, info = await seeded(b, ctx_opts={'viewport': {'width': 390, 'height': 844}})
    r = await page.evaluate("async () => {" + SALE_SET + """
      window.__uiAuto = { answer: '1' };
      const out = {};
      // الداتا القديمة: «آخر تواصل / كل كام يوم / التواصل القادم» بتتشال، والمدة بتتنقل
      const d = JSON.parse(JSON.stringify(DATA));
      d.customers.push({ id:'cOldF', name:'قديم', lastContact:'2026-10-01', contactDays:14, nextContact:'2026-10-15' });
      const m = migrate(d) || d, o = m.customers.find(c => c.id === 'cOldF');
      out.mig = o.followEvery === 14 && o.followLast === '2026-10-01' && !('lastContact' in o) && !('nextContact' in o) && !('contactDays' in o);
      showTab('customers');
      out.formGone = !document.getElementById('customerFormLastContact') && !document.getElementById('customerFormNextContact') && !document.getElementById('customerFormContactDays');
      out.tableCol = document.getElementById('customersTable').querySelector('tr').textContent.includes('المتابعة') && !document.getElementById('customersTable').querySelector('tr').textContent.includes('آخر تواصل');
      // عملاء: A آخر بيعة من 50 يوم (تلقائي 45 → يظهر) · B من 20 يوم (مش هيظهر) · C من 10 أيام بس مدته 7 (يظهر)
      const t = todayLocal();
      DATA.sales = DATA.sales.filter(s => s.isShareholder);
      DATA.customers = [
        { id:'fA', name:'عميل أ', phone:'01000000021', status:'كاش' },
        { id:'fB', name:'عميل ب', phone:'01000000022', status:'كاش' },
        { id:'fC', name:'عميل ج', phone:'01000000023', status:'كاش', followEvery: 7 },
        { id:'fD', name:'عميل د', phone:'01000000024', status:'كاش' } ];
      const mk = (cid, ago, ord) => ({ id: 's' + cid + ago, date: dlAddDays(t, -ago), customer: DATA.customers.find(c => c.id === cid).name, customerId: cid, mode:'ready', oil:'x', bottle:'y', qty:1, cost:10, salePrice:50, profit:40, status:'منتهي', source:'واتساب', orderStatus: ord || 'تم التأكيد', history:[] });
      DATA.sales.push(mk('fA', 50), mk('fB', 20), mk('fC', 10), mk('fD', 3, 'ملغي'), mk('fD', 60));
      saveData(DATA); showTab('dashboard'); renderFollowUps();
      const names = () => Array.from(document.querySelectorAll('#dashFollowUpBox .fu-row')).map(r => r.dataset.cid);
      out.shown = names().join(',');
      out.box = document.querySelector('#dashFollowUpBox .fu-row[data-cid="fA"] .fu-every input').value;
      // ✓ اتواصلت → يختفي ويرجع بعد المدة من النهارده
      custFollowDone('fA');
      const A = DATA.customers.find(c => c.id === 'fA');
      out.done = A.followLast === t && !names().includes('fA') && custFollowInfo(A).due === dlAddDays(t, 45);
      // ✕ → يختفي 5 أيام
      custFollowSnooze('fC');
      const C = DATA.customers.find(c => c.id === 'fC');
      out.snooze = C.followSnooze === dlAddDays(t, 5) && !names().includes('fC') && custFollowInfo(C, null, dlAddDays(t, 5)).show === true;
      // المربع: تعديل المدة من الرئيسية (B: 20 يوم من آخر بيعة → يظهر لو المدة 15)
      DATA.customers.find(c => c.id === 'fB'); custFollowSetEvery('fB', '15');
      out.every = DATA.customers.find(c => c.id === 'fB').followEvery === 15 && names().includes('fB');
      // 🗑 → تأكيد ووقف
      await custFollowOff('fD');
      out.off = DATA.customers.find(c => c.id === 'fD').followOff === true && !names().includes('fD');
      // بيعة جديدة فيها رقم في خانة «كلّمه تاني بعد» → المدة بتتحفظ والمتوقف بيرجع
      DATA.readyPerfumes.push({ id:'rpF', oilName:'زيت تجربة 1', percent:20, bottleName:'30 مل', ml:30, oilGrams:0, alcoholMl:0, useSticker:false, unitCost:60, count:10, remaining:10, dateMade:t });
      saveData(DATA); populateSelects(); showTab('sale'); setSaleMode('ready');
      __set('customerSelect', 'fD');
      out.prefillOff = document.getElementById('saleFollowDays').value === '' && document.getElementById('saleFollowDays').placeholder.includes('متوقفة');
      __set('saleDate', t); __set('readyPerfumeSaleSelect', 'rpF'); __set('saleQty', 1); __set('salePrice', 300); __set('saleFollowDays', 30);
      saleConfirmNow(); await new Promise(r => setTimeout(r, 300));
      const D = DATA.customers.find(c => c.id === 'fD');
      out.saleSet = D.followEvery === 30 && !D.followOff && custFollowInfo(D).due === dlAddDays(t, 30);
      __set('customerSelect', 'fC');
      out.prefill = document.getElementById('saleFollowDays').value === '7';
      // 🧹 مسح مصادر البيعات قبل ديسمبر
      DATA.sales.push(Object.assign(mk('fA', 1), { id:'sOldSrc', date:'2026-11-20', source:'إعلانات فيسبوك' }), Object.assign(mk('fA', 1), { id:'sNewSrc', date:'2026-12-02', source:'واتساب' }));
      saveData(DATA); showTab('log');
      const cash0 = JSON.stringify(DATA.paymentEvents || []);
      await wipeOldSaleSources();
      const so = DATA.sales.find(x => x.id === 'sOldSrc'), sn = DATA.sales.find(x => x.id === 'sNewSrc');
      out.wipe = so.source === 'غير محدد' && sn.source === 'واتساب' && so.salePrice === 50 && JSON.stringify(DATA.paymentEvents || []) === cash0 && !!document.getElementById('srcWipeBar');
      return out; }""")
    check('📞 الداتا القديمة: «آخر تواصل/التواصل القادم» اتشالوا والمدة اتنقلت، والفورم والجدول من غيرهم', r['mig'] and r['formGone'] and r['tableCol'], r)
    check('📞 الرئيسية: العميل بيظهر بعد 45 يوم (تلقائي) أو مدته هو، والملغي مش محسوب', r['shown'] == 'fA,fD,fC' or set(r['shown'].split(',')) == {'fA', 'fC', 'fD'}, r)
    check('📞 مربع المدة جوه كارت العميل بيعرض 45 وبيتعدّل من الرئيسية', r['box'] == '45' and r['every'], r)
    check('📞 ✓ اتواصلت: بيختفي ويرجع بعد المدة من النهارده — ✕: بيرجع بعد 5 أيام', r['done'] and r['snooze'], r)
    check('📞 🗑 بيوقّف التواصل بعد التأكيد', r['off'], r)
    check('📞 خانة «كلّمه تاني بعد» في البيعة: بتتملى من العميل، وبتحفظ المدة وترجّع المتوقف', r['prefillOff'] and r['saleSet'] and r['prefill'], r)
    check('🧹 زرار مسح المصادر: قبل ديسمبر بقت «غير محدد» واللي بعده زي ما هي والفلوس ما اتغيّرتش', r['wipe'], r)
    check('📞 من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_ship_by_gov(b):
    """🚚 سعر الشحن بيتحسب لوحده من محافظة العميل (نفس الرقم في التكلفة واللي دفعه العميل) — والأسعار بتتعدّل"""
    ctx, page, errs, info = await seeded(b, ctx_opts={'viewport': {'width': 390, 'height': 844}})
    r = await page.evaluate("async () => {" + SALE_SET + """
      window.__uiAuto = { answer: '1' };
      const t = todayLocal(), out = {};
      const exp = { 'القاهرة':0, 'الجيزة':75, 'الإسكندرية':90, 'البحيرة':90, 'القليوبية':90, 'الدقهلية':90, 'السويس':90, 'الفيوم':100, 'أسيوط':100, 'سوهاج':120, 'أسوان':120, 'البحر الأحمر':120, 'الوادي الجديد':120, 'مطروح':130, 'شمال سيناء':130, 'جنوب سيناء':130 };
      out.bad = Object.entries(exp).filter(([g, p]) => { const x = shipPriceOfGov(g); return !x || x.price !== p; }).map(([g]) => g);
      out.allGovs = EG_GOVERNORATES.filter(g => !shipPriceOfGov(g));
      out.aliases = shipPriceOfGov('اسكندرية').price === 90 && shipPriceOfGov('القاهره').price === 0;
      DATA.customers.push({ id:'sgG', name:'عميل الجيزة', phone:'01000000031', governorate:'الجيزة', status:'كاش' });
      DATA.customers.push({ id:'sgC', name:'عميل القاهرة', phone:'01000000032', governorate:'القاهرة', status:'كاش' });
      DATA.customers.push({ id:'sgN', name:'عميل بلا محافظة', phone:'01000000033', governorate:'', status:'كاش' });
      DATA.readyPerfumes.push({ id:'rpSg', oilName:'زيت تجربة 1', percent:20, bottleName:'30 مل', ml:30, oilGrams:0, alcoholMl:0, useSticker:false, unitCost:60, count:10, remaining:10, dateMade:t });
      saveData(DATA); populateSelects(); showTab('sale'); setSaleMode('ready');
      const v = () => [document.getElementById('shippingCostTotal').value, document.getElementById('shippingPaidByCustomer').value].join('|');
      __set('customerSelect', 'sgG'); out.giza = v(); out.noPaidField = !document.querySelector('#shippingPaidByCustomer:not([type=hidden])') && !document.getElementById('shippingNetDisplay'); out.hint = document.getElementById('shipAutoHint').textContent;
      __set('customerSelect', 'sgC'); out.cairo = v();
      __set('customerSelect', 'sgG'); __set('customerSelect', 'sgN'); out.none = v(); out.noneHint = document.getElementById('shipAutoHint').textContent;
      // تقدر تغيّره بإيدك بعد ما يتكتب، والبيعة بتتسجل بيه
      __set('customerSelect', 'sgG'); __set('shippingCostTotal', 80);
      __set('saleDate', t); __set('readyPerfumeSaleSelect', 'rpSg'); __set('saleQty', 1); __set('salePrice', 300);
      saleConfirmNow(); await new Promise(r => setTimeout(r, 300));
      const s = DATA.sales[DATA.sales.length - 1];
      out.sale = [s.shippingTotal, s.shippingPaid, s.salePrice, s.profit];
      await new Promise(r => setTimeout(r, 50));
      out.afterSale = (document.getElementById('customerSelect').value === 'sgG') ? v() : 'n/a';
      // تعديل الأسعار من جوه التطبيق
      window.__uiAuto = { answer: '15' };   // أول خانة (القاهرة) = 15 والباقي زي ما هو
      await editShipPrices();
      out.edited = shipPrices().cairo === 15 && shipPrices().giza === 75;
      __set('customerSelect', 'sgC'); out.cairo2 = v();
      return out; }""")
    check('🚚 كل محافظة ليها سعرها: القاهرة 0، الجيزة 75، إسكندرية والبحيرة والدلتا 90، شمال الصعيد وأسيوط 100، جنوب الصعيد 120، الساحل وسيناء 130', not r['bad'] and not r['allGovs'] and r['aliases'], r)
    check('🚚 خانة «ما دفعه العميل للشحن» اتشالت، واختيار العميل بيكتب السعر في «تكلفة الشحن عليك» بس، والقاهرة 0', r['noPaidField'] and r['giza'] == '75|0' and r['cairo'] == '0|0' and 'الجيزة' in r['hint'], r)
    check('🚚 عميل من غير محافظة: الشحن ما بيتغيّرش وفيه تنبيه', r['none'] == '0|0' and 'محافظة' in r['noneHint'], r)
    check('🚚 تقدر تغيّر الرقم بإيدك والبيعة بتتسجل بيه كتكلفة (السعر 300 والربح نقص بالشحن)', r['sale'][0] == 80 and r['sale'][1] == 0 and r['sale'][2] == 300 and abs(r['sale'][3] - (300 - 60 - 80)) < 1e-9, r)
    check('🚚 تعديل أسعار الشحن من جوه التطبيق بيتحفظ ويتطبّق', r['edited'] and r['cairo2'] == '15|0', r)
    check('🚚 من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_sale_ads(b):
    """📣 الإعلان اللي جاب البيعة (حملة ← مجموعة ← إعلان) + نافذة تعديل البيعة المقسّمة"""
    ctx, page, errs, info = await seeded(b, ctx_opts={'viewport': {'width': 390, 'height': 844}})
    sid = await page.evaluate("(() => { const s = DATA.sales.find(x => x.orderStatus !== 'ملغي' && !x.isShareholder); return s ? s.id : null; })()")
    r = await page.evaluate("""async (sid) => {
      window.__uiAuto = { answer: '1' }; showTab('log'); openSaleEdit(sid);
      const card = document.getElementById('saleEditCard');
      const out = { secs: card.querySelectorAll('.se-sec').length, foot: !!card.querySelector('.se-foot'), chips: card.querySelectorAll('.se-chip').length,
        fuHidden: getComputedStyle(document.getElementById('saleEditFollowUpRow')).display === 'none',
        setDisabled: document.getElementById('saleEditAdSet').disabled, adDisabled: document.getElementById('saleEditAd').disabled };
      const pick = async (lvl, id, name) => { window.__uiAuto = { answer: name }; const el = document.getElementById(id); el.value = '__new__'; await adPickerChange(lvl, AD_PICK_EDIT); return el.value; };
      out.c = await pick('c', 'saleEditAdCampaign', 'حملة تجربة');
      out.setOn = !document.getElementById('saleEditAdSet').disabled;
      out.s = await pick('s', 'saleEditAdSet', 'مجموعة تجربة');
      out.a = await pick('a', 'saleEditAd', 'إعلان تجربة');
      window.__uiAuto = { answer: '1' };
      await saveSaleEdit();
      const s = DATA.sales.find(x => x.id === sid);
      out.saved = { c: s.adCampaignId === out.c, s: s.adSetId === out.s, a: s.adId === out.a, label: saleAdLabel(s) };
      out.hist = (s.history || []).slice(-1)[0].detail || '';
      openSaleEdit(sid);
      out.reopen = [document.getElementById('saleEditAdCampaign').value, document.getElementById('saleEditAdSet').value, document.getElementById('saleEditAd').value].join('|') === [out.c, out.s, out.a].join('|');
      closeSaleEdit();
      return out; }""", sid)
    check('✏️ نافذة التعديل متقسّمة أقسام (عميل، إعلان، فلوس، طلب، ملاحظات، منتج) وزرار الحفظ ثابت تحت وفيه ملخص فوق', r['secs'] >= 6 and r['foot'] and r['chips'] >= 4, r)
    check('📣 المجموعة والإعلان مقفولين لحد ما تختار الحملة، وميعاد التواصل مستخبي لو الطلب مش «طلب التأجيل»', r['setDisabled'] and r['adDisabled'] and r['fuHidden'] and r['setOn'], r)
    check('📣 «➕ جديد» بيضيف الحملة والمجموعة والإعلان ويختارهم، والحفظ بيربطهم بالبيعة', all(r['saved'][k] for k in 'csa') and r['saved']['label'] == 'حملة تجربة › مجموعة تجربة › إعلان تجربة', r)
    check('📣 التعديل اتسجل في سجل البيعة، ولما تفتح النافذة تاني الاختيارات موجودة', 'الإعلان' in r['hist'] and r['reopen'], r)
    r2 = await page.evaluate("""async (sid) => {
      const s = DATA.sales.find(x => x.id === sid);
      window.__uiAuto = { answer: 'إعلان معدّل' }; await adManagerRename('a', s.adCampaignId, s.adSetId, s.adId);
      const short = saleAdLabel(s, true);
      showTab('log'); document.getElementById('salesSearch').value = 'معدّل'; renderSalesLog();
      const cnt = Number(document.getElementById('totalCount').textContent);
      const shown = document.getElementById('tab-log').innerText.includes('إعلان معدّل');
      document.getElementById('salesSearch').value = ''; renderSalesLog();
      showTab('customers'); renderEditableLists();
      const mgr = document.getElementById('adManagerList').textContent;
      window.__uiAuto = { answer: '1' };
      openSaleEdit(sid); document.getElementById('saleEditOrder').value = 'طلب التأجيل'; saleEditOrderChanged();
      const fuShown = getComputedStyle(document.getElementById('saleEditFollowUpRow')).display !== 'none';
      document.getElementById('saleEditFollowUp').value = '2030-01-15'; await saveSaleEdit();
      const fu = DATA.sales.find(x => x.id === sid).followUpDate;
      await adManagerDelete('c', s.adCampaignId, '', '');
      return { short, cnt, shown, mgr, fuShown, fu, gone: !s.adCampaignId && !s.adSetId && !s.adId && DATA.adCampaigns.length === 0 }; }""", sid)
    check('📣 تغيير اسم الإعلان بيوصل للبيعة، والبحث في سجل المبيعات بيلاقيها باسم الإعلان', r2['short'] == 'إعلان معدّل' and r2['cnt'] == 1 and r2['shown'], r2)
    check('📣 قوائم الإعلانات في تبويب العملاء بتعرض الشجرة وعدد الطلبات', 'حملة تجربة' in r2['mgr'] and 'إعلان معدّل' in r2['mgr'] and '1 طلب' in r2['mgr'], r2['mgr'][:300])
    check('📞 «طلب التأجيل» بيظهر خانة ميعاد التواصل، والميعاد بيتحفظ', r2['fuShown'] and r2['fu'] == '2030-01-15', r2)
    check('🗑 مسح الحملة بيفك ربط البيعات من غير ما يمسحها', r2['gone'], r2)
    # تسجيل بيعة جديدة بإعلان
    r3 = await page.evaluate(SALE_SET + """
      DATA.readyPerfumes.push({ id:'rpAd', oilName:'زيت تجربة إعلان', percent:20, bottleName:'30 مل', ml:30, oilGrams:0, alcoholMl:0, useSticker:false, unitCost:60, count:20, remaining:20, dateMade:todayLocal() });
      const cid = adAddItem('c', 'حملة البيع'); const ssid = adAddItem('s', 'مجموعة البيع', cid); const aid = adAddItem('a', 'إعلان البيع', cid, ssid);
      saveData(DATA); populateSelects(); showTab('sale'); setSaleMode('ready');
      __set('readyPerfumeSaleSelect', 'rpAd'); __set('customerSelect', DATA.customers[0].id); __set('saleQty', 1); __set('salePrice', 200);
      __set('saleAdCampaign', cid); __set('saleAdSet', ssid); __set('saleAd', aid);
      const n0 = DATA.sales.length;
      ({ n0, cid, ssid, aid })""")
    await page.wait_for_timeout(450)
    await page.click('#confirmBtn'); await page.wait_for_timeout(600)
    r4 = await page.evaluate("(() => { const s = DATA.sales[DATA.sales.length - 1]; return { n: DATA.sales.length, c: s.adCampaignId, s: s.adSetId, a: s.adId, keep: document.getElementById('saleAd').value }; })()")
    check('🛒 «تسجيل بيعة» فيه التلات قوائم، والبيعة الجديدة بتتسجل بالإعلان (وبيفتكر آخر إعلان زي المصدر)',
          r4['n'] == r3['n0'] + 1 and r4['c'] == r3['cid'] and r4['s'] == r3['ssid'] and r4['a'] == r3['aid'] and r4['keep'] == r3['aid'], (r3, r4))
    check('📣 من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_bali_mix_auto(b):
    """🧮 خلط المثبت مع الزيت: اكتب أي خانة والباقي بيتحسب لوحده"""
    ctx, page, errs, info = await seeded(b)
    r = await page.evaluate("""() => {
      const oilName = Object.keys(DATA.oils)[0];
      DATA.oils[oilName].remainingGrams = 1000; DATA.oils[oilName].pricePerGram = 2;
      DATA.materials.fixative.remaining = 1000; DATA.materials.fixative.pricePerGram = 1;
      DATA.baliMixes = DATA.baliMixes.filter(m => m.oilName !== oilName);
      saveData(DATA); showTab('baliMaking'); renderBaliMaking();
      const $ = id => document.getElementById(id);
      const typ = (id, v) => { $(id).value = v; $(id).dispatchEvent(new Event('input', { bubbles: true })); };
      $('baliMixOil').value = oilName; $('baliMixOil').dispatchEvent(new Event('change', { bubbles: true }));
      const out = { pct0: $('baliMixFixPercent').defaultValue };   // «بيانات تجربة» بتسيب 5% في الخانة
      typ('baliMixFixPercent', 50); typ('baliMixOilGrams', 100);
      out.a = [$('baliMixFixGrams').value, $('baliMixTotalGrams').value, $('baliMixCalc').innerText];
      typ('baliMixTotalGrams', 300);
      out.b = [$('baliMixOilGrams').value, $('baliMixFixGrams').value];
      typ('baliMixFixGrams', 40);
      out.c = [$('baliMixOilGrams').value, $('baliMixTotalGrams').value];
      typ('baliMixFixPercent', 25);
      out.c2 = [$('baliMixOilGrams').value, $('baliMixTotalGrams').value];
      typ('baliMixFixPercent', 50);
      $('baliMixFromSize').value = '4.5 مل'; typ('baliMixFromCount', 20);   // 20 × 4.5 × 0.95 = 85.5 جم
      out.d = [$('baliMixOilGrams').value, $('baliMixFixGrams').value, $('baliMixTotalGrams').value];
      const o0 = DATA.oils[oilName].remainingGrams, f0 = DATA.materials.fixative.remaining;
      confirmBaliMix();
      const m = DATA.baliMixes.find(x => x.oilName === oilName);
      out.e = { oilUsed: o0 - DATA.oils[oilName].remainingGrams, fixUsed: f0 - DATA.materials.fixative.remaining, mix: m && m.totalGrams,
                cost: m && m.costTotal, pctKept: $('baliMixFixPercent').value, cleared: !$('baliMixOilGrams').value && !$('baliMixTotalGrams').value };
      return out; }""")
    check('🧮 نسبة المثبت بتبدأ 50%، والزيت 100 جم ← مثبت 50 وإجمالي 150 وتكلفة 250 (سعر الجرام 1.67)',
          r['pct0'] == '50' and r['a'][0] == '50' and r['a'][1] == '150' and '250' in r['a'][2] and '1.67' in r['a'][2], r)
    check('🧮 الإجمالي 300 ← زيت 200 ومثبت 100، والمثبت 40 ← زيت 80 وإجمالي 120، وتغيير النسبة بيعيد الحساب (25% ← زيت 160)',
          r['b'] == ['200', '100'] and r['c'] == ['80', '120'] and r['c2'] == ['160', '200'], r)
    check('🧮 من عدد البلي: 20 × 4.5 مل × 0.95 = 85.5 جم ← زيت 57 ومثبت 28.5', r['d'] == ['57', '28.5', '85.5'], r)
    e = r['e']
    check('🧮 «تنفيذ الخلط» بيخصم الكميات المحسوبة (57 زيت + 28.5 مثبت)، والنسبة بتفضل والكميات بتتمسح',
          abs(e['oilUsed'] - 57) < 1e-6 and abs(e['fixUsed'] - 28.5) < 1e-6 and abs(e['mix'] - 85.5) < 1e-6 and abs(e['cost'] - 142.5) < 1e-6 and e['pctKept'] == '50' and e['cleared'], e)
    check('🧮 من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_oil_strength(b):
    """🔥🍃 قوة الزيت: اختيار تقيل/خفيف جنب كل زيت، ونسبة المثبت بتتكتب لوحدها في الخلط"""
    ctx, page, errs, info = await seeded(b)
    r = await page.evaluate("""() => {
      const names = Object.keys(DATA.oils).sort(), heavy = names[0], light = names[1], none = names[2];
      showTab('inventory'); renderInventory();
      const out = { defaults: [document.getElementById('strengthFixHeavy').value, document.getElementById('strengthFixLight').value],
                    selects: document.querySelectorAll('#oilsTable select.oil-strength').length, oils: names.length };
      setOilStrength(heavy, 'تقيل'); setOilStrength(light, 'خفيف');
      out.saved = [DATA.oils[heavy].strength, DATA.oils[light].strength, DATA.oils[none].strength || ''];
      showTab('baliMaking'); renderBaliMaking();
      const $ = id => document.getElementById(id);
      const pick = n => { $('baliMixOil').value = n; $('baliMixOil').dispatchEvent(new Event('change', { bubbles: true })); return $('baliMixFixPercent').value; };
      $('baliMixFixPercent').value = 50;
      out.pHeavy = pick(heavy); out.pLight = pick(light); out.pNone = pick(none);
      setStrengthFix('تقيل', 70); out.pHeavy70 = pick(heavy);
      out.optLabel = Array.from($('baliMixOil').options).find(o => o.value === heavy).text;
      setOilStrength(heavy, ''); out.cleared = DATA.oils[heavy].strength === undefined;
      return out; }""")
    check('🔥🍃 جدول الزيوت فيه اختيار القوة لكل زيت، والنسب الافتراضية 75% و45%', r['defaults'] == ['75', '45'] and r['selects'] == r['oils'], r)
    check('🔥🍃 الاختيار بيتحفظ في الزيت (تقيل / خفيف / فاضي)', r['saved'] == ['تقيل', 'خفيف', ''], r)
    check('🔥🍃 في الخلط: التقيل ← 75، الخفيف ← 45، وغير المحدد بيسيب النسبة زي ما هي', r['pHeavy'] == '75' and r['pLight'] == '45' and r['pNone'] == '45', r)
    check('🔥🍃 تغيير نسبة «تقيل» لـ 70 بيتطبق، واسم الزيت في القايمة عليه 🔥', r['pHeavy70'] == '70' and '🔥' in r['optLabel'] and r['cleared'], r)
    r = await page.evaluate("() => { const d = JSON.parse(JSON.stringify(DATA)); d.oilStrengthFix = { 'تقيل': 80, 'خفيف': 40 }; delete d._strengthFix7545; const m = migrate(d) || d; const d2 = JSON.parse(JSON.stringify(DATA)); d2.oilStrengthFix = { 'تقيل': 70, 'خفيف': 50 }; delete d2._strengthFix7545; const m2 = migrate(d2) || d2; return [m.oilStrengthFix, m2.oilStrengthFix]; }")
    check('🔥🍃 البيانات اللي على 80 / 40 القديمة بتتحدّث لـ 75 / 45، واللي اتعدّلت بإيد صاحبها بتفضل زي ما هي', r[0] == {'تقيل': 75, 'خفيف': 45} and r[1] == {'تقيل': 70, 'خفيف': 50}, r)
    check('🔥🍃 من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_oil_stickers(b):
    """🏷️ الاستيكر لكل زيت: خانة عدد جنب كل زيت، سعر واحد فوق الزيوت، والتصنيع بيخصم العدد + 5% هالك بيقلل الربح من غير ما يلمس الكاش"""
    ctx, page, errs, info = await seeded(b)
    r = await page.evaluate("""() => {
      const oil = Object.keys(DATA.oils).sort()[0];
      showTab('inventory'); renderInventory();
      const $ = id => document.getElementById(id);
      const out = { cols: document.querySelectorAll('#oilsTable input.oil-stickers').length, oils: Object.keys(DATA.oils).length };
      setStickerPrice(0.5); out.price = $('oilStickerPrice').value;
      invSet('oil', oil, 'stickers', 100); out.set = DATA.oils[oil].stickers;
      DATA.baliMixes.push({ id:'mxSt', oilName: oil, fixPercent: 50, totalGrams: 200, remainingGrams: 200, costTotal: 400 });
      DATA.bali['2.5 مل'] = DATA.bali['2.5 مل'] || { count: 0, price: 2 }; DATA.bali['2.5 مل'].count = 100;
      saveData(DATA); showTab('baliMaking'); renderBaliMaking();
      const cash0 = computeCash().balance, exp0 = DATA.expenses.length, gen0 = DATA.materials.sticker.remaining;
      $('baliFillMixSelect').value = 'mxSt'; $('baliFillGramsUsed').value = 95; $('baliFillType').value = '2.5 مل'; $('baliFillCount').value = 40;
      $('baliFillUseSticker').checked = true; $('baliFillDate').value = todayLocal();
      confirmBaliFill();
      const e = DATA.expenses.slice(exp0).find(x => x.category === 'هالك');
      const dist = (DATA.shareholders.distributions || []).filter(d => d.sourceId === (e && e.id)).reduce((t, d) => t + (Number(d.totalProfit)||0), 0);
      Object.assign(out, { left: DATA.oils[oil].stickers, wasteAmt: e && e.amount, noCash: e && e._noCash, cashSame: Math.abs(computeCash().balance - cash0) < 1e-9,
                           genSame: DATA.materials.sticker.remaining === gen0, dist,
                           batchSticker: (DATA.baliBatches[DATA.baliBatches.length-1] || {}).costPerUnit });
      _removeExpense_do(e.id); out.back = DATA.oils[oil].stickers;
      // زيت ماعندوش استيكرات كفاية: 10 من الزيت والباقي من العام
      invSet('material', 'sticker', 'remaining', 100); invSet('oil', oil, 'stickers', 10);
      DATA.baliMixes.find(m => m.id === 'mxSt').remainingGrams = 200; saveData(DATA); renderBaliMaking();
      $('baliFillMixSelect').value = 'mxSt'; $('baliFillGramsUsed').value = 95; $('baliFillType').value = '2.5 مل'; $('baliFillCount').value = 40;
      $('baliFillUseSticker').checked = true; confirmBaliFill();
      out.split = [DATA.oils[oil].stickers, DATA.materials.sticker.remaining];
      const e2 = DATA.expenses.filter(x => x.category === 'هالك').pop();
      _removeExpense_do(e2.id); out.split2 = [DATA.oils[oil].stickers, DATA.materials.sticker.remaining];
      showTab('inventory'); renderInventory(); out.genRow = document.getElementById('materialsTable').innerText.includes('استيكر عام');
      return out; }""")
    check('🏷️ جدول الزيوت فيه خانة استيكرات لكل زيت، وسعر الاستيكر فوق الزيوت', r['cols'] == r['oils'] and r['price'] == '0.5' and r['set'] == 100, r)
    check('🏷️ تصنيع 40 بلية بيخصم 42 استيكر من الزيت (40 + 2 هالك 5%)، والرصيد غير الموزّع ما اتلمسش', r['left'] == 58 and r['genSame'], r)
    check('🏷️ الهالك اتسجل مصروف «هالك» بـ 1 جنيه (2 × 0.5) واتخصم من الأرباح، والكاش زي ما هو', abs((r['wasteAmt'] or 0) - 1) < 1e-9 and r['noCash'] and r['cashSame'] and abs(r['dist'] + 1) < 0.01, r)
    check('🏷️ مسح مصروف الهالك بيرجّع الاستيكرات للزيت', r['back'] == 60, r)
    check('🏷️ الزيت اللي استيكراته مش مكفّية: بياخد اللي عنده (10) والباقي (32) من الاستيكر العام، ومسح الهالك بيرجّع لكل واحد نصيبه', r['split'] == [0, 68] and r['split2'] == [0, 70], r)
    check('🏷️ الاستيكر العام (بدون اسم) ليه سطر ثابت في الخامات', r['genRow'], r)
    check('🏷️ من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_calc_live(b):
    """🧮 حاسبة التكلفة: كل الأرقام من التطبيق، والمحفوظ بيتحدّث لوحده لما الأسعار تتغيّر"""
    ctx, page, errs, info = await seeded(b)
    r = await page.evaluate("""() => {
      const oil = Object.keys(DATA.oils).sort()[0];
      DATA.oils[oil].pricePerGram = 4; DATA.oils[oil].strength = 'تقيل'; DATA.oilStrengthFix = { 'تقيل': 75, 'خفيف': 45 };
      DATA.materials.fixative.pricePerGram = 0.8; DATA.materials.sticker.pricePerUnit = 0.5; DATA.materials.alcohol.pricePerMl = 0.2;
      DATA.baliTypes['2.5 مل'] = 2.7;
      DATA.bottles['30 مل'] = DATA.bottles['30 مل'] || { count: 5, price: 0 }; DATA.bottles['30 مل'].price = 10;
      DATA.expenses.push({ id:'mfgT', date:'2099-01-01', category:'تكلفة تصنيع بلي', description:'تصنيع 10 بلية 2.5 مل (x) — 0.7 جنيه/بلية', amount:7, affectsProfit:false, affectsInventory:false });
      const stType = Object.keys(DATA.standTypes)[0], st = DATA.standTypes[stType];
      [st.frameSupply, st.packingSupply, st.extraSupply].filter(Boolean).forEach((n, i) => { DATA.supplies[n] = DATA.supplies[n] || { count: 5, price: 0 }; DATA.supplies[n].price = 10 + i; });
      const emptyExp = [st.frameSupply, st.packingSupply, st.extraSupply].filter(Boolean).reduce((a, n, i) => a + 10 + i, 0);
      saveData(DATA); showTab('calc');
      const R = document.getElementById('calcHost').shadowRoot, $ = id => R.getElementById(id);
      const pick = (id, v) => { $(id).value = v; $(id).dispatchEvent(new Event('change', { bubbles: true })); };
      pick('ro-oil', oil); pick('ro-size', '2.5 مل');
      const g = 2.5 * 0.95, oilG = g / 1.75, fixG = g - oilG;
      const exp = oilG * 4 + fixG * 0.8 + 0.5 * 1.05 + 0.7 + 2.7;
      const out = { fix: $('ro-fixpct').value, pv: $('ro-preview').innerText, exp: exp.toFixed(2), live: $('ro-live').innerText,
                    oilOpts: $('ro-oil').options.length, noOldPriceInputs: !$('ro-oilprice') && !$('ro-sticker') };
      PC.addRollOn();
      out.saved = PC && R.getElementById('rollon-cards').innerText.includes(exp.toFixed(2));
      DATA.oils[oil].pricePerGram = 6; saveData(DATA); PC.refresh();
      const exp2 = oilG * 6 + fixG * 0.8 + 0.5 * 1.05 + 0.7 + 2.7;
      out.exp2 = exp2.toFixed(2); out.updated = R.getElementById('rollon-cards').innerText.includes(exp2.toFixed(2));
      pick('sp-oil', oil); pick('sp-bottle', '30 مل'); $('sp-oilpct').value = 20; $('sp-oilpct').dispatchEvent(new Event('input', { bubbles: true }));
      const sExp = 30 * 0.2 * 6 + (30 - 6) * 0.8 * 0.2 + 0.5 * 1.05 + 0.7 + 10;
      out.sExp = sExp.toFixed(2); out.spv = $('sp-preview').innerText;
      pick('stand-type', stType); out.empty = $('stand-empty-cost').value; out.emptyExp = emptyExp.toFixed(2);
      return out; }""")
    check('🧮 البلية: الزيت والحجم من التطبيق، والنسبة 75% من «تقيل»، والتكلفة = زيت + مثبت + استيكر (+5% هالك) + آخر مصنعية + العبوة',
          r['fix'] == '75.00' and r['exp'] in r['pv'] and r['noOldPriceInputs'] and r['oilOpts'] > 2 and '0.70' in r['live'], r)
    check('🧮 البلية المحفوظة بتتحدّث لوحدها لما سعر الزيت يتغيّر في المخزون', r['saved'] and r['updated'], r)
    check('🧮 السبراي: الزجاجة وسعر الكحول من التطبيق', r['sExp'] in r['spv'], r)
    check('🧮 الاستند: تكلفة الفارغ = الإطار + التغليف من المخزون', r['empty'] == r['emptyExp'], r)
    check('🧮 من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_calc_free(b):
    """✍️ حاسبة التكلفة «حر»: كل رقم بيتكتب بالإيد، والفاضي من التطبيق، والمخزون ما بيتغيّرش"""
    ctx, page, errs, info = await seeded(b)
    r = await page.evaluate("""async () => {
      const oil = Object.keys(DATA.oils).sort()[0];
      DATA.oils[oil].pricePerGram = 4; DATA.materials.fixative.pricePerGram = 0.8; DATA.materials.sticker.pricePerUnit = 0.5; DATA.baliTypes['2.5 مل'] = 2.7;
      const stType = Object.keys(DATA.standTypes)[0];
      saveData(DATA); showTab('calc');
      const inv = JSON.stringify([DATA.oils, DATA.materials, DATA.baliTypes, DATA.expenses, DATA.standTypes, DATA.supplies]);
      const R = document.getElementById('calcHost').shadowRoot, $ = id => R.getElementById(id), wait = ms => new Promise(f => setTimeout(f, ms));
      const pick = (id, v) => { $(id).value = v; $(id).dispatchEvent(new Event('change', { bubbles: true })); };
      const type = (id, v) => { $(id).value = v; $(id).dispatchEvent(new Event('input', { bubbles: true })); };
      const cards = id => $(id).innerText, cloud = () => JSON.stringify(window.__STORE['perfume_calc/main-data'] || null);
      const out = {};
      out.appFirst = $('ro-free').hidden && $('sp-free').hidden && $('stand-empty-cost').readOnly;
      // سعر المثبت بس، والباقي من التطبيق
      PC.setMode('ro', true);
      pick('ro-oil', oil); pick('ro-size', '2.5 مل');
      out.hint = $('ro-ov-fixPrice').placeholder;
      type('ro-ov-fixPrice', 2); type('ro-ov-fixPct', 50); type('ro-ov-manufacturing', 1);
      const g = 2.5 * 0.95, oG = g / 1.5, mix = p => (oG * p + (g - oG) * 2 + 0.525 + 1 + 2.7).toFixed(2);
      out.e1 = mix(4); out.p1 = $('ro-preview').innerText;
      PC.addRollOn();
      DATA.oils[oil].pricePerGram = 6; DATA.materials.fixative.pricePerGram = 9; PC.refresh();
      out.e2 = mix(6); out.c2 = cards('rollon-cards');
      DATA.oils[oil].pricePerGram = 4; DATA.materials.fixative.pricePerGram = 0.8;
      // التعديل بيرجّع المكتوب، والرجوع لـ«من التطبيق» بيشيله
      PC.editItem('rollon', 0); out.back = [$('ro-free').hidden, $('ro-ov-fixPrice').value, $('ro-ov-sticker').value];
      PC.setMode('ro', false); out.appMode = $('ro-preview').innerText !== out.p1; PC.setMode('ro', true); PC.cancelEdit('rollon');
      // كله بالإيد من غير ولا حاجة من التطبيق
      PC.addRollOn(); out.need = R.querySelectorAll('#ro-form .field.invalid').length;
      type('ro-ov-fixPrice', -1); type('ro-ov-oilPrice', 3.5); type('ro-ov-size', 10); type('ro-ov-bottleCost', 5); PC.addRollOn();
      out.neg = $('ro-ov-fixPrice').closest('.field').classList.contains('invalid');
      type('ro-ov-fixPrice', 0.8); type('ro-ov-fixPct', 100); type('ro-ov-density', 1); type('ro-ov-sticker', 0); type('ro-ov-manufacturing', 0); type('ro-ov-extra', 2); $('ro-name').value = 'بلية حرة';
      PC.addRollOn(); out.c3 = cards('rollon-cards');   // 5×3.5 + 5×0.8 + 5 + 2 = 28.50
      // سبراي حر فيه مثبت: 10×3 + 5×1 + 35×0.8×0.5 + 10 = 59 (+ استيكر وتصنيع صفر)
      PC.setMode('sp', true); type('sp-oilpct', 20);
      for (const [k, x] of Object.entries({ oilPrice:3, alcPrice:0.5, fixPrice:1, fixPct:10, size:50, bottleCost:10, sticker:0, manufacturing:0, density:0.8 })) type('sp-ov-' + k, x);
      $('sp-name').value = 'سبراي حر'; PC.addSpray(); out.sp = cards('spray-cards');
      // استند حر: فارغ 30 + بلية بـ10 بدل 28.5 ×2 + قطعة حرة 7 = 57
      PC.setMode('stand', true); $('stand-name').value = 'استند حر'; type('stand-empty-cost', 30);
      let row = () => [...R.querySelectorAll('.piece-row')].pop();
      const sel = v => { const s = row().querySelector('select'); s.value = v; s.dispatchEvent(new Event('change', { bubbles: true })); };
      const ty = (q, v) => { const e = row().querySelector(q); e.value = v; e.dispatchEvent(new Event('input', { bubbles: true })); };
      sel('ro-1'); ty('.qty input', 2); ty('.piece-free input', 10);
      PC.addPieceRow(); sel('free'); ty('.piece-free input[type=text]', 'كيس "هدية"'); PC.addStand(); out.noCost = R.querySelectorAll('#stands-cards article').length;
      ty('.piece-free input[type=number]', 7);
      PC.addStand(); out.st = cards('stands-cards');
      PC.editItem('stand', 0); out.stBack = [$('stand-empty-cost').value, [...R.querySelectorAll('.piece-free input')].map(x => x.value)]; PC.cancelEdit('stand');
      PC.setMode('stand', false); pick('stand-type', stType); out.stApp = $('stand-empty-cost').readOnly && $('stand-empty-cost').value !== '';
      await wait(900);
      out.saved = cloud().includes('"fixPrice":2') && cloud().includes('"ovCost":7'); out.sync = $('sync-text').textContent;
      PC.refresh(); out.stable = cards('stands-cards') === out.st && cards('rollon-cards').includes('28.50');
      out.inv = JSON.stringify([DATA.oils, DATA.materials, DATA.baliTypes, DATA.expenses, DATA.standTypes, DATA.supplies]) === inv;
      return out; }""")
    check('✍️ البداية «من التطبيق»، والخانة الفاضية باين فيها رقم التطبيق', r['appFirst'] and r['hint'] == '0.8', r)
    check('✍️ سعر جرام المثبت بالإيد بيثبت، وسعر الزيت الفاضي بيفضل يتحدّث من المخزون', r['e1'] in r['p1'] and r['e2'] in r['c2'], r)
    check('✍️ التعديل بيرجّع المكتوب بس، و«من التطبيق» بيتجاهله', r['back'] == [False, '2', ''] and r['appMode'], r)
    check('✍️ بلية كلها بالإيد من غير زيت ولا حجم من التطبيق، والناقص والسالب متعلّمين', r['need'] == 3 and r['neg'] and '28.50' in r['c3'], r)
    check('✍️ سبراي حر بمثبت', '59.00' in r['sp'], r)
    check('✍️ استند حر: الفارغ والقطعة بالإيد وقطعة من برّه الحاسبة', r['noCost'] == 0 and '57.00' in r['st'] and r['stBack'] == ['30', ['10', 'كيس "هدية"', '7']] and r['stApp'], r)
    check('✍️ بيتحفظ في السحابة، والمخزون ما اتغيّرش', r['saved'] and r['stable'] and r['inv'], r)
    check('✍️ من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_two_windows(b):
    """📱 نسختين من التطبيق على نفس الجهاز (تبويب + أيقونة الشاشة الرئيسية): النسخة القديمة ماتدوسش على السحابة"""
    ctx, page, errs, info = await seeded(b)
    await page.wait_for_timeout(1500)
    # النافذة التانية (B) خدت من السحابة نسخة أحدث فيها بيعة جديدة، وكتبتها في التخزين المشترك — والنافذة دي (A) لسه فاكرة القديم
    OTHER = """async (sid) => {
      const base = getSyncBase();
      const newer = JSON.parse(localStorage.getItem(STORAGE_KEY));
      newer.sales.push({ id: sid, date: '2026-12-01', customer: 'عميل من نافذة تانية', salePrice: 100, cost: 50, profit: 50, status: 'تجهيز' });
      const nj = JSON.stringify(newer), nrev = base.rev + 1;
      window.__STORE['tayyib_sync/X'] = Object.assign(await cloudPayload(nj), { rev: nrev, deviceName: '📱 نافذة تانية' });
      localStorage.setItem('tayyib_sync_base', nj); localStorage.setItem('tayyib_sync_base_rev', String(nrev));
      localStorage.setItem(STORAGE_KEY, nj);
      localStorage.setItem('tayyib_local_meta', JSON.stringify({ w: 'other:' + sid, r: nrev }));
      return nrev; }"""
    CLOUD_IDS = "(async () => JSON.parse(await cloudDocJSON(window.__STORE['tayyib_sync/X'])).sales.map(s => String(s.id)))()"
    stale = await page.evaluate("DATA.sales.some(s => s.id === 'W1')")
    await page.evaluate(OTHER, 'W1')
    await page.evaluate("pushToCloud()"); await page.wait_for_timeout(800)
    ids = await page.evaluate(CLOUD_IDS)
    check('📱 النافذة القديمة لما ترفع: البيعة اللي جت من النافذة التانية لسه في السحابة', (not stale) and 'W1' in ids, ids[-3:])
    check('📱 والنافذة القديمة خدت البيانات الجديدة', await page.evaluate("DATA.sales.some(s => s.id === 'W1')"))
    # النافذة القديمة سجلت مصروف وهي لسه مش واخدة باللها من تحديث جديد → الاتنين يفضلوا
    await page.evaluate(OTHER, 'W2')
    await page.evaluate("""() => { DATA.expenses.push({ id:'EXP_STALE', date:'2026-12-02', category:'أخرى', description:'مصروف من النافذة القديمة', amount:15 }); saveData(DATA); }""")
    await page.wait_for_timeout(2500)
    ids = await page.evaluate(CLOUD_IDS)
    exp = await page.evaluate("(async () => JSON.parse(await cloudDocJSON(window.__STORE['tayyib_sync/X'])).expenses.some(e => e.id === 'EXP_STALE'))()")
    check('📱 تعديل في النافذة القديمة + تعديل في التانية: الاتنين اتدمجوا ووصلوا السحابة', 'W1' in ids and 'W2' in ids and exp, [ids[-3:], exp])
    # البيانات المحفوظة أقدم من «القاعدة» (حفظها فشل) → بعد الفتح تاني مايترفعش القديم فوق السحابة
    await page.evaluate("""async () => {
      const cur = JSON.parse(localStorage.getItem(STORAGE_KEY));
      const newer = JSON.parse(JSON.stringify(cur)); newer.sales.push({ id:'W3', date:'2026-12-03', customer:'عميل أحدث', salePrice: 80, cost: 40, profit: 40, status:'تجهيز' });
      const nj = JSON.stringify(newer), nrev = getSyncBase().rev + 1;
      window.__STORE['tayyib_sync/X'] = Object.assign(await cloudPayload(nj), { rev: nrev, deviceName: '💻 كمبيوتر' });
      stopSyncListenerOnly();
      const m = JSON.parse(localStorage.getItem('tayyib_local_meta') || '{}');
      localStorage.setItem('tayyib_sync_base', nj); localStorage.setItem('tayyib_sync_base_rev', String(nrev));
      localStorage.setItem('tayyib_local_meta', JSON.stringify({ w: 'old', r: nrev - 1 }));   // البيانات نفسها فضلت القديمة
    }""")
    await page.reload(); await page.wait_for_timeout(3500)
    ids = await page.evaluate(CLOUD_IDS)
    check('💾 البيانات على الجهاز أقدم من آخر مزامنة: بعد الفتح البيعة الأحدث لسه في السحابة وعلى الجهاز',
          'W3' in ids and await page.evaluate("DATA.sales.some(s => s.id === 'W3')"), ids[-3:])
    check('📱 من غير أخطاء', not errs, errs)
    await ctx.close()

async def t_mass_delete_guard(b):
    """🛡 حماية من المسح الجماعي: جهاز عايز يمسح بيعات كتير مرة واحدة من السحابة → بيسأل الأول"""
    ctx, page, errs, info = await seeded(b)
    await page.wait_for_timeout(1500)
    CLOUD_N = "(async () => JSON.parse(await cloudDocJSON(window.__STORE['tayyib_sync/X'])).sales.length)()"
    n0 = await page.evaluate(CLOUD_N)
    await page.evaluate("""() => { window.__asked = 0; window.uiConfirm = async () => { window.__asked++; return false; };
      DATA.sales.splice(0, 5); saveData(DATA); }""")
    await page.wait_for_timeout(2500)
    r = await page.evaluate("(async () => ({ asked: window.__asked, local: DATA.sales.length }))()")
    n1 = await page.evaluate(CLOUD_N)
    check('🛡 مسح 5 بيعات مرة واحدة: سأل قبل الرفع، و«لأ» خلّى السحابة زي ما هي ورجّع البيعات على الجهاز', r['asked'] == 1 and n1 == n0 and r['local'] == n0, [r, n0, n1])
    await page.evaluate("""() => { window.uiConfirm = async () => { window.__asked++; return true; }; DATA.sales.splice(0, 5); saveData(DATA); }""")
    await page.wait_for_timeout(2500)
    n2 = await page.evaluate(CLOUD_N)
    check('🛡 ولو وافقت: المسح بيترفع عادي', n2 == n0 - 5, [n0, n2])
    await page.evaluate("""() => { window.__asked = 0; DATA.sales.splice(0, 1); saveData(DATA); }""")
    await page.wait_for_timeout(2500)
    check('🛡 مسح بيعة واحدة: بيترفع من غير أسئلة', await page.evaluate("window.__asked") == 0 and await page.evaluate(CLOUD_N) == n0 - 6)
    check('🛡 من غير أخطاء', not errs, errs)
    await ctx.close()

def fmt_num(x):
    v = round(x * 100) / 100
    return (f'{v:,.2f}').rstrip('0').rstrip('.')

async def t_ship_co(b):
    """🚚 v63: شركة الشحن في البيعة — الاختيار، بيانات العميل على مقاس بوسطة، التسجيل مع «تم التأكيد»، والإلغاء (سيرفر وهمي)"""
    ctx, page, errs, info = await seeded(b, ctx_opts={'viewport': {'width': 390, 'height': 844}})
    r = await page.evaluate("async () => {" + SALE_SET + """
      const wait = ms => new Promise(r => setTimeout(r, ms)), out = {}, calls = [], toasts = [], T0 = window.uiToast; window.uiToast = uiToast = (m, o) => { toasts.push(String(m)); return T0(m, o); };
      firebase.auth().currentUser.getIdToken = () => Promise.resolve('TOK'); window.__uiAuto = {}; const last = () => toasts.join('|');
      const srv = { stopBad:false, down:false, bad:'' }, inbox = { orders:[], humans:[], usage:{ today:0, monthReplies:0, monthUsd:0 }, categories:[], ads:[], settings:{ mode:'test', testNumbers:[], depositPct:25, maxRepliesPerDay:500 }, shipping:true };
      window.fetch = async (u, op) => { const p = String(u).replace('https://bot.example.dev', ''), body = op && op.body ? JSON.parse(op.body) : null; if(srv.down) throw new TypeError('Failed to fetch'); const R = (s, j) => ({ ok:s < 400, status:s, json: async () => j }); if(p !== '/api/inbox') calls.push([p, body]);
        if(p === '/api/inbox') return R(200, inbox);
        if(p === '/api/ship/areas') return R(200, { list:[{ id:'a1', z:'z1', n:'المنصوره', a:'المنصوره' }, { id:'a2', z:'z1', n:'حي الجامعه', a:'المنصوره' }], guess: /المنصورة/.test(body.text) ? { id:'a1', z:'z1', n:'المنصوره', a:'المنصوره' } : null });
        if(p === '/api/ship') return srv.bad ? R(502, { error:srv.bad }) : R(200, { tracking:'5550' + calls.length, cost:114.5, cod:body.cod });
        if(p === '/api/ship/stop') return R(200, srv.stopBad ? { ok:false, error:'خرجت' } : { ok:true }); return R(404, { error:'مش موجود' }); };
      DATA.customers.push({ id:'cs1', name:'محل النور', phone:'+20 101 234 5678', governorate:'الدقهلية', address:'المنصورة شارع الجيش' }, { id:'cs2', name:'ناقص', phone:'123', governorate:'الدقهلية', address:'أي حتة' });
      const mk = (id, x) => { const s = { id, date:todayLocal(), customer:'محل النور', customerId:'cs1', mode:'multi', oil:'x', qty:2, cost:600, salePrice:900, profit:300, status:'تجهيز', source:'واتساب', paidNow:900, deposit:0, shippingTotal:80, shippingPaid:0, shippingNet:80, history:[], items:[{ id:id + '_0', mode:'none', label:'استند <25>', qty:2, cost:520, salePrice:900, profit:380, componentFlags:{}, rev:{ mode:'none' } }], componentFlags:{}, rev:{ mode:'multi', qty:2 }, orderStatus:'لم يتم التأكيد', shipVia:'company', ...x }; DATA.sales.push(s); return id; }, S = id => DATA.sales.find(x => x.id === id), ship = () => calls.filter(c => c[0] === '/api/ship');
      // مش مربوط
      DATA.waBotUrl = ''; mk('q0'); await updateOrderStatus('q0', 'تم التأكيد'); await wait(100); out.off = [S('q0').orderStatus, !!S('q0').ship, last().includes('لسه مش مربوطة'), dlLogHtml(S('q0')).includes('سجّلها في بوسطة')];
      DATA.waBotUrl = 'https://bot.example.dev';
      // غير مؤكد = مفيش شحنة، والتأكيد بيسجّلها
      mk('q1', { deposit:200, depositDate:todayLocal() }); out.wait = await shipRegister('q1') === false && !ship().length;
      await updateOrderStatus('q1', 'تم التأكيد'); await wait(300); let s = S('q1'), b = ship()[0][1];
      out.reg = [ship().length, s.ship.cod, b.cod, b.areaId, b.phone, b.governorate, b.ref, b.desc.includes('<'), s.shippingTotal, Math.round((s.salePrice - s.cost - s.profit) * 100)];
      const c = DATA.customers.find(x => x.id === 'cs1'); out.cust = [c.shipArea.id, c.phone, custShipMissing(c).length]; out.again = [await shipRegister('q1'), ship().length];
      out.line = [shipLine(s).includes(s.ship.tracking), shipLine(s).includes('هتحصّل')]; s.salePrice = 1000; out.warn = shipLine(s).includes('هتحصّل'); s.salePrice = 900;
      // من غير شركة شحن
      mk('q2', { shipVia:'self' }); await updateOrderStatus('q2', 'تم التأكيد'); await wait(100); mk('q3', { shipVia:undefined }); await updateOrderStatus('q3', 'تم التأكيد'); await wait(100); out.self = ship().length;
      // بيانات ناقصة
      mk('q4', { customer:'ناقص', customerId:'cs2' }); window.__uiAuto = { cancel:true }; await shipRegister('q4'); S('q4').orderStatus = 'تم التأكيد'; await shipRegister('q4'); out.miss = [ship().length, last().includes('بيانات الشحن ناقصة')]; window.__uiAuto = {};
      window.__uiAuto = { fields:{ phone:'01511112222', area:'a2', floor:'3' } }; await shipRegister('q4'); window.__uiAuto = {}; b = ship().at(-1)[1]; out.fix = [ship().length, b.areaId, b.phone, b.floor, custFullAddress(DATA.customers.find(x => x.id === 'cs2')).includes('الدور 3')];
      // بوسطة رفضت
      mk('q5', { orderStatus:'تم التأكيد' }); srv.bad = 'العنوان غلط'; await shipRegister('q5'); srv.bad = ''; out.bad = [!!S('q5').ship, last().includes('العنوان غلط')]; await shipRegister('q5'); out.retry = !!S('q5').ship;
      // الإلغاء
      const stops = () => calls.filter(x => x[0] === '/api/ship/stop').length; await cancelOrReturnSale('q5'); await wait(200); out.stop = [stops(), S('q5').ship.stop, S('q5').orderStatus]; await shipSweep(); out.once = stops();
      srv.down = true; await cancelOrReturnSale('q4'); await wait(100); const n = stops(); srv.down = false; await shipSweep(); out.offline = [stops() - n, S('q4').ship.stop];
      mk('q6', { orderStatus:'تم التأكيد' }); await shipRegister('q6'); srv.stopBad = true; await cancelOrReturnSale('q6'); await wait(200); srv.stopBad = false; out.fail = [S('q6').ship.stop, last().includes('ما اتلغتش')];
      mk('q7', { orderStatus:'تم التأكيد' }); await shipRegister('q7'); await shipDrop('q7'); out.drop = [S('q7').ship === undefined, S('q7').shipVia, S('q7').orderStatus];
      // نافذة التعديل: التحويل لشركة شحن بيسجّل، وبعدها الاختيار بيتقفل
      openSaleEdit('q2'); _shipViaSet('saleEditShipVia', 'company'); saleShipHint(true); out.hint = document.getElementById('saleEditShipHint').textContent.includes('أول ما تحفظ'); let k = ship().length; await saveSaleEdit(); await wait(300); openSaleEdit('q2'); out.edit = [ship().length - k, !!S('q2').ship, document.getElementById('saleEditShipVia').disabled, document.getElementById('saleEditShipHint').textContent.includes('متسجلة')]; closeSaleEdit();
      // فورم البيع
      showTab('sale'); populateSelects(); document.getElementById('customerSelect').value = 'cs1'; _shipViaSet('saleShipVia', 'company'); saleShipHint(); out.form = document.getElementById('saleShipHint').textContent.includes('المنصوره');
      DATA.readyPerfumes.push({ id:'rpX', oilName:'زيت', percent:20, bottleName:'30 مل', ml:30, unitCost:60, count:20, remaining:20, dateMade:todayLocal() }); populateSelects(); setSaleMode('ready'); await wait(300); { const q = document.getElementById('readyPerfumeSelect') || [...document.querySelectorAll('#tab-sale select')].find(x => [...x.options].some(o => o.value === 'rpX')); if(q){ q.value = 'rpX'; q.dispatchEvent(new Event('change', { bubbles:true })); } }
      __set('salePrice', 300); await wait(400); k = ship().length; const m0 = DATA.sales.length; saleConfirmNow(); await wait(500); s = DATA.sales[DATA.sales.length - 1]; out.newSale = [DATA.sales.length - m0, s.shipVia, ship().length - k, !!s.ship, document.getElementById('saleShipVia').value === 'self'];
      // خانة البحث في النافذة الحقيقية
      delete window.__uiAuto; const pr = custShipDialog('cs1'); await wait(300); const inp = document.querySelector('[data-pick]'); out.pick0 = inp.value; inp.value = 'الجامعة'; inp.dispatchEvent(new Event('input')); const bs = [...inp.nextElementSibling.querySelectorAll('button')]; out.pick = bs.map(x => x.textContent);
      document.querySelector('.ui-dialog').requestSubmit(); out.must = document.querySelectorAll(".ui-field.invalid").length; await wait(50); inp.nextElementSibling.querySelector("button").click(); document.querySelector('.ui-dialog').requestSubmit(); await Promise.race([pr, wait(3000)]); out.area = custArea(DATA.customers.find(x => x.id === 'cs1')).id;
      { const cc = DATA.customers.find(x => x.id === 'cs1'); cc.governorate = 'الجيزة'; out.gov = custShipMissing(cc).join(); cc.governorate = 'الدقهلية'; }
      return out; }""")
    check('🚚 بوسطة مش مربوطة: الطلب بيتأكد والزرار مستنيك', r['off'] == ['تم التأكيد', False, True, True], r['off'])
    check('🚚 غير مؤكد: مفيش شحنة', r['wait'] is True)
    check('🚚 «تم التأكيد» سجّل الشحنة: التحصيل بعد العربون، والبيانات بشكل بوسطة، والربح مظبوط', r['reg'] == [1, 700, 700, 'a1', '01012345678', 'الدقهلية', 'S-q1', False, 114.5, 0], r['reg'])
    check('🚚 بيانات الشحن اتحفظت على العميل', r['cust'] == ['a1', '01012345678', 0], r['cust'])
    check('🚚 مفيش شحنة تانية لنفس البيعة', r['again'] == [False, 1], r['again'])
    check('🚚 تحذير لو الباقي اتغير عن المتسجل في بوسطة', r['line'] == [True, False] and r['warn'], (r['line'], r['warn']))
    check('🚚 من غير شركة شحن (والبيعات القديمة): مفيش شحنة', r['self'] == 1, r['self'])
    check('🚚 بيانات ناقصة: مفيش شحنة ورسالة واضحة', r['miss'] == [1, True], r['miss'])
    check('🚚 كمّل البيانات والشحنة اتسجلت', r['fix'] == [2, 'a2', '01511112222', '3', True], r['fix'])
    check('🚚 بوسطة رفضت: السبب ظاهر، والمحاولة التانية تنفع', r['bad'] == [False, True] and r['retry'], (r['bad'], r['retry']))
    check('🚚 إلغاء البيعة بيلغي الشحنة مرة واحدة', r['stop'] == [1, 'ok', 'ملغي'] and r['once'] == 1, (r['stop'], r['once']))
    check('🚚 الإلغاء والنت قاطع: بيتجرب تاني', r['offline'] == [1, 'ok'], r['offline'])
    check('🚚 بوسطة رفضت الإلغاء: تحذير', r['fail'] == ['fail', True], r['fail'])
    check('🚚 إلغاء الشحنة لوحدها والبيعة فاضلة', r['drop'] == [True, 'self', 'تم التأكيد'], r['drop'])
    check('🚚 من نافذة التعديل: الاختيار بيسجّل وبعدها بيتقفل', r['hint'] and r['edit'] == [1, True, True, True], (r['hint'], r['edit']))
    check('🚚 فورم البيع: الاختيار بيتحفظ وبيسجّل وبيرجع لأصله', r['form'] and r['newSale'] == [1, 'company', 1, True, True], (r['form'], r['newSale']))
    check('🚚 المنطقة بالبحث (ة/ه) وإجبارية', r['pick0'] == 'المنصوره' and r['pick'] == ['حي الجامعه — المنصوره'] and r['must'] == 1 and r['area'] == 'a2', (r['pick0'], r['pick'], r['must'], r['area']))
    check('🚚 المحافظة اتغيرت: المنطقة القديمة ما تنفعش', 'المنطقة' in r['gov'], r['gov'])
    check('🚚 شركة الشحن من غير أخطاء', not errs, errs[:3])
    await ctx.close()

async def t_ads_meta(b):
    """📣 v64: كل طلب بيتربط بإعلانه برقم ميتا، والتقرير لكل إعلان لوحده (سيرفر وهمي)"""
    ctx, page, errs, info = await seeded(b, ctx_opts={'viewport': {'width': 390, 'height': 844}})
    r = await page.evaluate("async () => {" + SALE_SET + """
      const wait = ms => new Promise(r => setTimeout(r, ms)), out = {}, calls = []; firebase.auth().currentUser.getIdToken = () => Promise.resolve('TOK'); window.__uiAuto = {};
      const K = (id, ad, x) => ({ id, ad, welcome:'', people:0, clicks:0, orders:0, paid:0, deposits:0, sales:0, known:null, ...x });
      const inbox = { orders:[], humans:[], usage:{ today:0, monthReplies:0, monthUsd:0 }, categories:[], settings:{ mode:'ads', testNumbers:[], depositPct:25, maxRepliesPerDay:500 }, ads:[ K('111', 'تلقائي بدون سعر', { people:10, orders:3, deposits:2, sales:1800, welcome:':اهلا <img src=x onerror="window.__xss=1">', known:{ c:'حملة أ', s:'مجموعة أ', a:'تلقائي بدون سعر' } }), K('222', 'يدوي بدون سعر', { people:5 }), K('', 'من غير إعلان', { people:4 }) ] };
      let found = null; window.fetch = async (u, op) => { const p = String(u).replace('https://bot.example.dev', ''); calls.push(p); const R = j => ({ ok:true, status:200, json: async () => j }); return p === '/api/inbox' ? R(inbox) : p === '/api/ads/find' ? R({ ad:found }) : R({ ok:true }); };
      DATA.waBotUrl = 'https://bot.example.dev'; DATA.customers.push({ id:'ca', name:'عميل إعلان', phone:'01012345678', governorate:'القاهرة' });
      const mk = (id, x) => { const s = { id, date:todayLocal(), customer:'عميل إعلان', customerId:'ca', mode:'multi', oil:'x', qty:1, cost:600, salePrice:900, profit:300, status:'تجهيز', source:'واتساب', paidNow:900, deposit:0, shippingTotal:0, shippingPaid:0, history:[], items:[], orderStatus:'تم التأكيد', ...x }; DATA.sales.push(s); return s; };
      await waLoad(true); showTab('wa'); await wait(100); const box = document.getElementById('waBody') || document.getElementById('tab-wa'); out.before = [adReportRows().length, adReportRows()[0].name, adReportRows()[0].deposits, box.textContent.includes('اربطه بإعلان عندك')];
      const a = mk('m1', { deposit:200 }), b = mk('m2'), c = mk('m3', { orderStatus:'ملغي' }); [a, b, c].forEach(s => adAutoLink(s, '111')); out.wait = [a.adMeta, saleAdLabel(a)];
      window.__uiAuto = { fields:{ x:'__new__' } }; await adMetaLink('111'); window.__uiAuto = {}; const m = adByMeta('111'); out.link = [m && m.name, saleAdLabel(a), saleAdLabel(b, true)];
      let row = adReportRows().find(x => x.linked); out.row = [row.people, row.orders, row.deposits, row.sales, row.profit];
      setSaleAd(b, {}); out.hand = [adAutoLink(b, '111'), saleAdLabel(b)];
      const o = { id:5, ad_id:'111', ad_title:'x' }; out.name = [waAdName(o), waAdName({ ad_id:'222' })]; const d = mk('m4'); adAutoLink(d, '111'); out.auto = saleAdLabel(d, true);
      found = { ad_id:'111', name:'تلقائي بدون سعر' }; const e = mk('m5'); await adFindForSale('m5'); out.manual = saleAdLabel(e, true); found = null; const f = mk('m6'); await adFindForSale('m6'); out.none = saleAdLabel(f);
      window.__uiAuto = { fields:{ x:`${m.c}|${m.s}|${m.a}` } }; await adMetaLink('222'); out.two = [adByMeta('222').name, adReportRows().filter(x => x.linked).length, adReportRows().find(x => x.linked).people]; out.xss = !window.__xss; out.txt = box.textContent.includes('نتايج كل إعلان'); return out; }""")
    check('📣 قبل الربط: كل إعلان لوحده من أرقام البوت', r['before'] == [3, 'تلقائي بدون سعر', 2, True], r['before'])
    check('📣 البيعة بتحفظ رقم الإعلان لحد ما يتربط', r['wait'] == ['111', ''], r['wait'])
    check('📣 الربط مرة واحدة بيربط البيعات القديمة', r['link'] == ['تلقائي بدون سعر', 'حملة أ › مجموعة أ › تلقائي بدون سعر', 'تلقائي بدون سعر'], r['link'])
    check('📣 التقرير: العملاء والطلبات والعربون والمبيعات والربح من غير الملغي', r['row'] == [10, 2, 1, 1800, 600], r['row'])
    check('📣 لو شلت الإعلان بإيدك مش بيرجع', r['hand'] == [False, ''], r['hand'])
    check('📣 اسم الإعلان على كارت الطلب، والبيعة الجاية بتتربط لوحدها', r['name'] == ['تلقائي بدون سعر', 'يدوي بدون سعر'] and r['auto'] == 'تلقائي بدون سعر', (r['name'], r['auto']))
    check('📣 بيعة يدوية: الإعلان اتعرف من رقم العميل', r['manual'] == 'تلقائي بدون سعر' and r['none'] == '', (r['manual'], r['none']))
    check('📣 رقمين لنفس الإعلان بيتجمعوا', r['two'] == ['تلقائي بدون سعر', 1, 15], r['two'])
    check('📣 من غير أخطاء ولا كود من رسالة الترحيب', r['xss'] and r['txt'] and not errs, errs[:3])
    await ctx.close()

async def t_orders_import(b):
    """📥 v65: إضافة طلبات من ملف — المراجعة، الخصم، التأكيد والعربون، ومفيش تكرار (أسماء وأرقام وهمية)"""
    ctx, page, errs, info = await seeded(b, ctx_opts={'viewport': {'width': 390, 'height': 844}})
    r = await page.evaluate("async () => {" + SALE_SET + """
      const wait = ms => new Promise(r => setTimeout(r, ms)), out = {}; window.__uiAuto = {}; DATA.waBotUrl = ''; DATA.saleSources = ['إعلانات فيسبوك'];
      const app = Object.keys(DATA.standTypes).find(k => DATA.standTypes[k].baliSize === '2.5 مل' && Number(DATA.standTypes[k].capacity) === 25), D = '2026-12-26';
      DATA.baliBatches.push({ id:'bbT', type:'2.5 مل', oil:'زيت', qty:300, remaining:300, costPerUnit:5, date:D }); const stock = () => (getBaliGrouped()['2.5 مل'] || {}).totalCount || 0, st0 = stock();
      const M = (q, sum) => ({ product:'S25M', label:'استند وسط', app, qty:q, sum }), O = (key, x) => ({ key, date:D, name:'ع ' + key, phone:'01000000001', governorate:'الجيزة', address:'شارع 1', lines:[M(1, 450)], total:530, shipping:80, confirmed:false, deposit:0, ad:null, ...x });
      const AD = { id:'777', name:'إعلان ملف', c:'حملة ملف', s:'مجموعة ملف' };
      DATA.customers.push({ id:'cOld', name:'قديم', phone:'+20 100 000 0009', governorate:'الجيزة' }); DATA.sales.push({ id:'old1', date:D, customer:'قديم', customerId:'cOld', mode:'multi', items:[], qty:1, cost:1, salePrice:500, profit:1, status:'تجهيز', orderStatus:'تم التأكيد', history:[], paidNow:500, deposit:0 });
      const J = { kind:'tayyib-orders', orders:[O('k1', { ad:AD, name:'<img src=x onerror="window.__xss=1">' }), O('k2', { phone:'01000000002', phone2:'01000000003', confirmed:true, deposit:85, total:900, shipping:0, lines:[M(2, 900)], ad:AD }), O('k3', { phone:'01000000004', total:null, lines:[M(3, 0)], confirmed:true }), O('k4', { phone:'01000000009' }), O('k5', { phone:'01000000005', lines:[{ product:'BM', label:'بلية وسط', qty:100, sum:1600 }], total:1600, shipping:0, confirmed:true })] };
      const n0 = DATA.sales.length, cash0 = (DATA.paymentEvents || []).length; showTab('log'); for(const x of [null, { kind:'x' }, { kind:'tayyib-orders', orders:[O('z', { phone:'12' })] }]) { try{ ordImportOpen(x); out.bad = 'قبل'; }catch(e){ out.bad = (out.bad || 0) + 1; } }
      ordImportOpen(J); const box = document.getElementById('ordImport'); out.view = [_ord.map(o => o.on), box.querySelector('#ordSum button').disabled, box.textContent.includes('نفس الرقم ليه بيعة'), box.textContent.includes('اكتب الإجمالي')];
      ordImportAdd(); out.blocked = DATA.sales.length - n0; ordSet(2, 'total', '١٢٠٠'); out.ready = !box.querySelector('#ordSum button').disabled;
      window.__uiAuto = { fields:{ x:'__new__' } }; await ordLinkAd('777'); window.__uiAuto = {}; ordImportAdd(); await wait(100);
      const S = k => DATA.sales.find(x => x.impKey === k), a = S('k1'), c = S('k2'), d = S('k3'), e = S('k5');
      out.n = DATA.sales.length - n0; out.a = [a.orderStatus, a.salePrice, a.shippingPaid, a.shipVia, saleAdLabel(a, true), a.source]; out.c = [c.orderStatus, c.deposit, c.salePrice, depositInCash(c), saleCustomerOf(c).phone2]; out.d = [d.salePrice, d.qty]; out.e = [e.qty, e.salePrice]; out.stock = st0 - stock();
      out.money = [a, c, d, e].every(s => Math.abs(s.salePrice - s.cost - s.profit) < 0.01); out.gone = box.innerHTML === '';
      ordImportOpen(J); out.again = [_ord.filter(o => o.done).length, _ord.filter(o => o.on).length]; const n1 = DATA.sales.length; ordImportAdd(); out.dup = DATA.sales.length - n1; _ord = null; ordImportRender(); out.xss = !window.__xss; return out; }""")
    check('📥 ملف غلط أو طلب ناقص: مرفوض', r['bad'] == 3, r['bad'])
    check('📥 المراجعة: المكرر مش متعلّم، والناقص سعره بيوقف الإضافة', r['view'] == [[True, True, True, False, True], True, True, True] and r['blocked'] == 0 and r['ready'], (r['view'], r['blocked'], r['ready']))
    check('📥 الطلبات اتضافت، وغير المؤكد بإعلانه وشحنه', r['n'] == 4 and r['a'] == ['لم يتم التأكيد', 530, 80, 'self', 'إعلان ملف', 'إعلانات فيسبوك'], (r['n'], r['a']))
    check('📥 المتأكد: العربون دخل الخزنة والرقم التاني اتحفظ', r['c'] == ['تم التأكيد', 85, 900, 85, '01000000003'], r['c'])
    check('📥 السعر اللي كتبته، والبلي بالعدد، والمخزون اتخصم', r['d'] == [1200, 75] and r['e'] == [100, 1600] and r['stock'] == 250, (r['d'], r['e'], r['stock']))
    check('📥 الربح = البيع ناقص التكلفة، والملف مرتين مفيش تكرار', r['money'] and r['gone'] and r['again'] == [4, 0] and r['dup'] == 0, (r['money'], r['again'], r['dup']))
    check('📥 من غير أخطاء ولا كود من الأسماء', r['xss'] and not errs, errs[:3])
    await ctx.close()

async def t_wa_inbox(b):
    """📥 v60: طلبات واتساب — الصندوق، التأكيد، تجهيز البيعة، وشيت الشحن (سيرفر البوت وهمي)"""
    ctx, page, errs, info = await seeded(b, ctx_opts={'viewport': {'width': 390, 'height': 844}})
    r = await page.evaluate("async () => {" + SALE_SET + """
      const wait = ms => new Promise(r => setTimeout(r, ms)), out = {}, calls = [];
      firebase.auth().currentUser.getIdToken = () => Promise.resolve('TOK');
      showTab('wa'); out.empty = document.getElementById('waBox').textContent.includes('اربط البوت') && document.querySelector('[data-badge="wa"]').hidden;
      const T = 'استند 25 بلية وسط (2.5 مل)', d = DATA.standTypes[T];
      DATA.saleSources = ['إعلانات فيسبوك', 'صديق', 'أخرى'];
      DATA.baliBatches = DATA.baliBatches.filter(x => x.type !== '2.5 مل'); DATA.baliBatches.push({ id:'w25', type:'2.5 مل', oilName:'زيت تجربة', remaining:100, costPerUnit:6, dateMade:'2026-01-01' });
      [d.frameSupply, d.packingSupply].forEach(n => { DATA.supplies[n] = { count:50, price:3 }; });
      const mk = (id, st, x) => ({ id, phone:'+201512345670', status:st, total:900, deposit:225, received:null, flags:[], ad_id:'A1', ad_title:'إعلان <b>x</b>', created_at:Date.now(), receipt_at:Date.now(), tracking:null, ship_note:null, receipt:{ amount:225, app:'فودافون كاش', date:'2026-12-24', reference:'99' },
        data:{ name:'أحمد <img src=x onerror=window.__xss=1>', phone:'01512345670', governorate:'الجيزة', address:'فيصل "شارع" 5', lines:[{ product:'S25M', qty:2, label:'استند 25 بلية وسط', app:T, sum:900 }] }, ...x });
      const n0 = DATA.sales.length, c0 = DATA.customers.length;
      const srv = { orders:[mk(7, 'review', { flags:['رقم المستلم مش رقمك'] }), mk(8, 'awaiting', { total:520, shipping:80, deposit:80, receipt:null, data:{ name:'منى', phone:'01512345678', governorate:'الجيزة', address:'الهرم شارع 1', mix:'حريمي', lines:[{ product:'BM', qty:20, label:'بلية وسط', app:null, ball:true, sum:440 }] } })], humans:[{ phone:'+201099999999', name:'سعيد', needs_human:'شكوى', last_at:Date.now() }], usage:{ today:3, monthReplies:40, monthUsd:0.1 }, categories:[{ category:'عايز يطلب', n:2 }], ads:[{ ad:'x', people:5, paid:1, sales:900 }], settings:{ mode:'test', testNumbers:[], depositPct:25, maxRepliesPerDay:500 }, shipping:false };
      let down = false; const O = id => srv.orders.find(x => x.id === id);
      window.fetch = async (u, op) => { const p = String(u).replace('https://bot.example.dev', ''), body = op.body ? JSON.parse(op.body) : null; calls.push([String(u), op.method, op.headers.Authorization, op.body]);
        if(down) throw new TypeError('Failed to fetch');
        const R = (s, j) => ({ ok:s < 400, status:s, json: async () => JSON.parse(JSON.stringify(j)) }), m = p.match('^/api/orders/([0-9]+)/([a-z]+)$'), o = m && O(+m[1]);
        if(p === '/api/inbox') return R(200, srv); if(p === '/api/receipt/7') return R(200, { mime:'image/png', b64:'iVBORw0KGgo=' }); if(p === '/api/ship/areas') return R(200, { list:[{ id:'f1', z:'', n:'فيصل', a:'فيصل' }], guess:/فيصل/.test(body.text) ? { id:'f1', z:'', n:'فيصل', a:'فيصل' } : null }); if(!o) return R(404, { error:'x' });
        const dead = ['cancelled', 'returned'].includes(o.status);
        if(m[2] === 'sale'){ const st = o.sale_state, ok = body.step === 'take' ? !dead && (body.force || !st) : body.step === 'done' ? st === 'taking' : dead && st !== 'cancelled'; if(!ok) return R(409, { error:'جهاز تاني' }); o.sale_state = { take:'taking', done:'done', undo:'cancelled' }[body.step]; return R(200, { ok:true }); }
        if(m[2] === 'confirm'){ if(!['awaiting', 'review'].includes(o.status)) return R(409, { error:'اتأكد قبل كده' }); Object.assign(o, { status:'confirmed', received:body.received }); return R(200, { ok:true, ship:{ note:'x' }, msgErr:null }); }
        if(m[2] === 'cancel' || m[2] === 'returned'){ if(dead) return R(409, { error:'ملغي' }); o.status = m[2] === 'cancel' ? 'cancelled' : 'returned'; if(body.sale) o.sale_state = 'cancelled'; return R(200, { ok:true, courier: o.ship_src === 'bosta' && m[2] === 'cancel' ? { ok:!srv.stopBad, error:'out for delivery' } : undefined }); }
        if(m[2] === 'ship'){ if(body.manual) Object.assign(o, { tracking:body.manual, ship_cost:body.cost, ship_src:o.ship_src || 'manual' }); else Object.assign(o, { tracking:'778899', ship_cost:114.5, ship_src:'bosta' }); return R(200, { tracking:o.tracking, cost:o.ship_cost }); }
        return R(200, {}); };
      window.__uiAuto = { answer:'http://bad.com' }; await waSetup(); out.badUrl = !DATA.waBotUrl;
      window.__uiAuto = { answer:'https://bot.example.dev/' }; await waSetup(); await wait(200);
      const box = document.getElementById('waBox'); out.url = DATA.waBotUrl; out.auth = calls[0][2];
      out.shown = box.textContent.includes('+201512345670') && box.textContent.includes('🕒') && box.textContent.includes('رقم المستلم مش رقمك') && box.textContent.includes('شكوى');
      out.badge = !document.querySelector('#tabNav [data-badge="wa"]').hidden; out.xss = !window.__xss && !box.querySelector('.wa-card img');
      out.overflow = document.documentElement.scrollWidth <= innerWidth + 1;
      waImage(7); await wait(100); out.img = !!box.querySelector('.wa-img img');
      const bali = () => getBaliGrouped()['2.5 مل'].totalCount, fr = () => DATA.supplies[d.frameSupply].count, S = id => DATA.sales.filter(s => s.waId === id), hit = (id, a) => calls.filter(c => c[0].endsWith(`/orders/${id}/${a}`)).length;
      const cashOf = id => DATA.paymentEvents.filter(e => e.saleId === id).reduce((t, e) => t + e.amount, 0), yes = async (fn, answer) => { window.__uiAuto = { answer }; await fn(); await wait(350); };
      const s7 = S(7)[0], s8 = S(8)[0];
      out.auto = [DATA.sales.length - n0, S(7).length, s7.orderStatus, s7.status, s7.salePrice, s7.deposit, s7.source, s7.date === todayLocal(), O(7).sale_state, bali(), fr(), cashOf(s7.id), s7.notes.includes('واتساب #7'), saleCountsInProfit(s7), Math.round(s7.cost)];
      out.balls = [s8.salePrice, s8.shippingPaid, s8.items[0].bottle, s8.qty, s8.orderStatus]; out.clean = !/[<>"]/.test(s7.customer + s7.notes + JSON.stringify(DATA.customers.slice(-2)).replace(/"/g, ''));
      out.card = box.textContent.includes('متسجل بيعة: لم يتم التأكيد · تجهيز');
      await waLoad(true); await waLoad(true); out.once = [DATA.sales.length - n0, bali(), DATA.customers.length - c0];
      out.dash = dlUnconfirmedSales().filter(x => x.waId).length;
      // تأكيد من الصندوق
      await yes(() => waConfirm(7), '225'); { const s = S(7)[0]; out.conf = [JSON.parse(calls.find(c => c[0].endsWith('/7/confirm'))[3]).received, s.orderStatus, s.status, s.deposit, cashOf(s.id), s.deliveryDays, s.deliveryFrom === todayLocal(), DATA.sales.length - n0, bali(), currentTab()]; }
      // تأكيد من سجل المبيعات ← نفس شاشة التأكيد
      await yes(() => updateOrderStatus(S(8)[0].id, 'تم التأكيد'), '80'); out.confLog = [O(8).status, S(8)[0].orderStatus, S(8)[0].deposit, hit(8, 'confirm')];
      // إلغاء قبل التأكيد من سجل المبيعات
      srv.orders.push(mk(9, 'awaiting', { receipt:null }), mk(10, 'awaiting', { receipt:null }), mk(11, 'awaiting', { receipt:null }), mk(13, 'awaiting', { receipt:null })); await waLoad(true); out.b4 = [bali(), fr()];
      await yes(() => cancelOrReturnSale(S(9)[0].id), 'غيّر رأيه'); out.cLog = [S(9)[0].orderStatus, O(9).status, hit(9, 'cancel'), bali(), S(9).length];
      // إلغاء من الصندوق
      await yes(() => waAct(10, 'cancel'), true); out.cBox = [S(10)[0].orderStatus, S(10)[0].cancelReason, O(10).status, hit(10, 'cancel'), bali(), fr()];
      // العميل نفسه لغى
      Object.assign(O(11), { status:'cancelled', note:'العميل لغى' }); await waLoad(true); await wait(200); out.cCust = [S(11)[0].orderStatus, S(11)[0].cancelReason, O(11).sale_state, bali()];
      // النت فاصل وقت الإلغاء ← بيتلغي هناك أول ما يرجع
      down = true; await yes(() => cancelOrReturnSale(S(13)[0].id), 'x'); const mid = O(13).status; down = false; await waLoad(true); out.offline = [mid, S(13)[0].orderStatus, O(13).status, bali(), DATA.sales.filter(x => x.waId === 13).length];
      // متأكد: إلغاء من السجل، ورفض استلام من الصندوق
      const cash7 = cashOf(S(7)[0].id); await yes(() => cancelOrReturnSale(S(7)[0].id), '1'); out.cConf = [cash7, S(7)[0].orderStatus, O(7).status, bali()];
      await yes(() => waAct(8, 'returned'), '1'); out.ret = [S(8)[0].orderStatus, O(8).status, bali(), fr()];
      // جهاز تاني سجّلها ولسه ما اتزامنتش، وبيعة ممسوحة
      srv.orders.push(mk(14, 'awaiting', { receipt:null, sale_state:'done' }), mk(15, 'awaiting', { receipt:null })); await waLoad(true); out.other = [S(14).length, S(15).length, box.textContent.includes('سجّل البيعة')];
      await yes(() => _deleteSale_do(S(15)[0].id), true); await waLoad(true); const keep = O(15).status; _waHold = 0; await waLoad(true); out.del = [keep, O(15).status, S(15).length, bali()];
      // سبراي: من غير خصم لحد ما يختاره، وإضافة سبراي على طلب بيتراجع
      DATA.readyPerfumes.push({ id:'rp50', oilName:'سوفاج', percent:40, bottleName:'زجاجة 50 مل', ml:50, unitCost:60, count:5, remaining:5 });
      const sl = { product:'SP50', qty:1, label:'سبراي 50 مل', app:null, ball:true, spray:true, sum:170 };
      srv.orders.push(mk(16, 'review', { deposit:225 })); await waLoad(true); const c16 = S(16)[0].cost; O(16).data.lines.push(sl); O(16).total = 1070; O(16).data.note = 'سبراي 50 مل: سوفاج'; await waLoad(true); await waLoad(true);
      { const s = S(16)[0]; out.add = [s.salePrice, s.items.length, s.cost === c16, s.notes.includes('سوفاج'), S(16).length, bali()]; }
      window.__uiAuto = { answer:'225' }; await waConfirm(16); window.__uiAuto = { answer:'rp50' }; await waPickSpray(16); { const s = S(16)[0]; out.pick = [s.orderStatus, s.items[1].mode, s.cost - c16, Math.round(s.salePrice - s.cost - s.profit), DATA.readyPerfumes.find(x => x.id === 'rp50').remaining]; }
      await yes(() => waAct(16, 'cancel'), '1'); out.pickBack = [DATA.readyPerfumes.find(x => x.id === 'rp50').remaining, O(16).status, bali()];
      // بوت قديم من غير ربط
      srv.orders.push(mk(17, 'awaiting', { receipt:null })); const f0 = window.fetch; window.fetch = async (u, op) => String(u).endsWith('/sale') ? { ok:false, status:404, json: async () => ({ error:'مش موجود' }) } : f0(u, op); await waLoad(true); out.oldBot = [S(17).length, box.textContent.includes('worker.js')]; window.fetch = f0;
      srv.orders.push(mk(12, 'review', { no_deposit:1, deposit:0, receipt:null, total:530, shipping:80, data:{ name:'سيد', phone:'01512345671', governorate:'القاهرة', address:'مدينة نصر شارع 9', mix:'رجالي', lines:[{ product:'S25M', qty:1, label:'استند 25 بلية وسط', app:T, sum:450 }] } })); await waLoad(true); out.nodep = box.textContent.includes('من غير عربون') && box.textContent.includes('كلّمته وأكد') && box.textContent.includes('منهم 80 شحن') && box.textContent.includes('رجالي');
      await yes(() => waConfirm(12), '0'); out.nodepSale = [S(12)[0].salePrice, S(12)[0].shippingPaid, S(12)[0].deposit, cashOf(S(12)[0].id), S(12)[0].orderStatus];
      srv.orders.push(mk(18, 'confirmed', { received:225 })); await waLoad(true); out.csv = waSheetCsv(waToShip()); out.late = S(18).length; await yes(() => waForce(18)); out.late2 = [S(18).length, S(18)[0].orderStatus, S(18)[0].deposit];
      srv.orders.push(mk(19, 'awaiting', { receipt:null, receipt_at:null, created_at:Date.now() - 49 * 36e5 }), mk(20, 'awaiting', { receipt:null, receipt_at:null, created_at:Date.now() - 40 * 36e5 })); await waLoad(true); { const q = id => box.querySelector(`[data-wa="${id}"]`); out.late48 = [q(19).textContent.includes('يومين من غير عربون'), !!q(19).querySelector('a[href="https://wa.me/201512345670"]'), q(20).textContent.includes('من غير عربون'), S(19)[0].orderStatus]; }
      // 🚚 تكلفة الشحن لكل طلب
      { const toasts = [], T0 = window.uiToast; window.uiToast = uiToast = (m, o) => { toasts.push(String(m)); return T0(m, o); };
        srv.orders.push(mk(21, 'confirmed', { received:225, tracking:'778899', ship_cost:114.5, ship_src:'bosta', shipping:0 }), mk(22, 'confirmed', { received:225 })); await waLoad(true); await yes(() => waForce(21)); await waLoad(true); await waLoad(true); await wait(200);
        let s = S(21)[0]; const base = s.cost - s.shippingTotal; out.ship = [s.shippingTotal, Math.round((s.salePrice - s.cost - s.profit) * 100), s.waCo, s.history.filter(h => h.status === 'سعر الشحن الفعلي').length, box.querySelector('[data-wa="21"]').textContent.includes('شحن بوسطة: 114.5')];
        O(21).ship_cost = 130; await waLoad(true); await wait(100); s = S(21)[0]; out.ship2 = [s.shippingTotal, Math.round((s.cost - s.shippingTotal - base) * 100)];
        await yes(() => cancelOrReturnSale(S(21)[0].id), '1'); out.stop = [O(21).status, toasts.some(x => x.includes('778899 اتلغت كمان'))];
        await yes(() => waForce(22)); await yes(() => waShip(22), true); s = S(22)[0]; out.sent = [O(22).tracking, s.shippingTotal, toasts.some(x => x.includes('تكلفتها 114.5'))];
        srv.shipping = true; srv.orders.push(mk(23, 'review'), mk(24, 'review')); await waLoad(true); await waLoad(true); await wait(100);
        await yes(() => waConfirm(23)); await wait(150); const cf = i => JSON.parse(calls.filter(c => c[0].endsWith(`/orders/${i}/confirm`)).at(-1)[3]); S(24)[0].shipVia = 'self'; await yes(() => waConfirm(24)); await wait(150); srv.shipping = false;
        out.via = [cf(23).ship, cf(23).to && cf(23).to.areaId, cf(23).to && cf(23).to.phone, S(23)[0].shipVia, cf(24).ship, cf(24).to === undefined, waToShip().some(o => o.id === 24)];
        srv.stopBad = true; await yes(() => cancelOrReturnSale(S(22)[0].id), '1'); srv.stopBad = false; out.stopBad = [O(22).status, S(22)[0].orderStatus, toasts.some(x => x.includes('بوسطة ما ألغتش'))]; window.uiToast = uiToast = T0; }
      { const of = window.fetch, dc = [], T0 = window.uiToast, said = []; window.uiToast = uiToast = (m, k) => said.push([String(m), k]); const X = '<img src=x onerror="window.__xss=1">', h0 = srv.humans; srv.humans = [{ ...h0[0], needs_human:'📝 رد', draft:7, ask:'عايز كام؟' + X, said:'اتنين' + X, texts:JSON.stringify(['طلبك اتسجل ✅\\nالعربون 225 ج' + X, '[صورة] الأسعار']) }, h0[0]];
        window.fetch = async (u, op) => { if(!String(u).includes('/api/draft/')) return of(u, op); dc.push(String(u).split('/api')[1]); srv.humans = h0; const j = dc.length === 1 ? { ok:true, say:'اتبعتت للعميل ✅' } : { ok:false, say:'الرد ده مش مستني' }; return { ok:true, status:200, json:async () => j }; };
        showTab('wa'); await waLoad(true); const hb = () => [...document.querySelectorAll('#waBox .wa-card')].find(c => c.textContent.includes('البوت هيبعتله')); out.dr = [!!hb() && hb().textContent.includes('العربون 225 ج') && hb().textContent.includes('(مع صورة) الأسعار') && !hb().querySelector('img'), document.querySelectorAll('#waBox [onclick^="waDraft"]').length === 2];
        document.querySelector('#waBox [onclick*="waDraft(7"]').click(); await wait(250); out.dr.push(dc.join() === '/draft/7/yes', !hb(), said.some(x => x[0].includes('اتبعتت') && x[1] === 'ok')); await waDraft(7, 'no'); out.dr.push(dc[1] === '/draft/7/no' && said.at(-1)[1] === 'warn'); srv.humans = h0; window.fetch = of; window.uiToast = uiToast = T0; }
      out.xss2 = !window.__xss; showTab('log'); await wait(100); out.xss2 = out.xss2 && !window.__xss && !document.querySelector('#tab-log img[src="x"]');
      return out; }""")
    check('📥 من غير ربط: الصندوق بيقول «اربط البوت» ومفيش علامة', r['empty'], r)
    check('📥 الرابط لازم https، والطلب بيروح بتوكن الدخول', r['badUrl'] and r['url'] == 'https://bot.example.dev' and r['auth'] == 'Bearer TOK', r)
    check('📥 الكارت فيه رقم واتساب والوقت وتحذيرات الصورة، والعملاء المحتاجين رد، والعلامة ظاهرة', r['shown'] and r['badge'], r)
    check('📥 كلام العميل ما بيتنفذش كود، والصفحة مش بتعدّي عرض الموبايل', r['xss'] and r['xss2'] and r['clean'] and r['overflow'], r)
    check('📥 صورة التحويل بتظهر', r['img'], r)
    check('🔗 الطلب بيتسجل بيعة لوحده: لم يتم التأكيد + تجهيز، والبضاعة اتخصمت، والخزنة والربح زي ما هم', r['auto'][:14] == [2, 1, 'لم يتم التأكيد', 'تجهيز', 900, 0, 'إعلانات فيسبوك', True, 'done', 30, 48, 0, True, False], r['auto'])
    check('🔗 بلي فرط: بيتخصم من مقاسه بالشحن اللي على العميل', r['balls'] == [520, 80, '2.5 مل', 20, 'لم يتم التأكيد'], r['balls'])
    check('🔗 الكارت بيقول حالة البيعة، وبتظهر في «طلبات لسه ما اتأكدتش»', r['card'] and r['dash'] == 2, [r['card'], r['dash']])
    check('🔗 التحديث المتكرر ما بيكررش البيعة ولا الخصم ولا العميل', r['once'] == [2, 30, 2], r['once'])
    check('🔗 «الفلوس وصلت»: نفس البيعة بقت «تم التأكيد» والعربون دخل الخزنة ومدة التسليم اتحددت', r['conf'] == [225, 'تم التأكيد', 'تجهيز', 225, 225, 2, True, 2, 30, 'wa'], r['conf'])
    check('🔗 التأكيد من سجل المبيعات بيأكد الطلب في واتساب مرة واحدة', r['confLog'] == ['confirmed', 'تم التأكيد', 80, 1], r['confLog'])
    b = r['b4'][0]
    check('🔗 إلغاء البيعة من السجل بيلغي طلب واتساب ويرجّع البضاعة', r['cLog'] == ['ملغي', 'cancelled', 1, b + 50, 1], [r['b4'], r['cLog']])
    check('🔗 إلغاء الطلب من واتساب بيلغي البيعة ويرجّع البضاعة، مرة واحدة', r['cBox'][0] == 'ملغي' and r['cBox'][2:] == ['cancelled', 1, b + 100, r['b4'][1] + 4], r['cBox'])
    check('🔗 العميل لغى بنفسه: البيعة اتلغت وسببها مكتوب', r['cCust'] == ['ملغي', 'العميل لغى', 'cancelled', b + 150], r['cCust'])
    check('🔗 النت فاصل وقت الإلغاء: الطلب بيتلغي أول ما يرجع', r['offline'] == ['awaiting', 'ملغي', 'cancelled', b + 200, 1], r['offline'])
    check('🔗 إلغاء بيعة متأكدة بيلغي الطلب', r['cConf'] == [225, 'ملغي', 'cancelled', b + 250], r['cConf'])
    check('🔗 رفض الاستلام بيلغي البيعة ويتسجل «رفض استلام»', r['ret'][:3] == ['ملغي', 'returned', 100], r['ret'])
    check('🔗 بيعة سجّلها جهاز تاني ما بتتكررش هنا', r['other'] == [0, 1, True], r['other'])
    check('🔗 مسح البيعة بيلغي الطلب بعد مهلة «تراجع»، وما بيتسجلش تاني', r['del'] == ['awaiting', 'cancelled', 0, 100], r['del'])
    check('🔗 سبراي اتضاف وإحنا بنراجع: البيعة بقت 1,070 من غير تكرار', r['add'] == [1070, 2, True, True, 1, 50], r['add'])
    check('🔗 اختيار السبراي بيخصم من «العطور الجاهزة» ويظبط الربح، والإلغاء بيرجّعه', r['pick'] == ['تم التأكيد', 'ready', 60, 0, 4] and r['pickBack'] == [5, 'cancelled', 100], [r['pick'], r['pickBack']])
    check('🔗 نسخة بوت قديمة: مفيش بيعة ناقصة، والرسالة بتقول ارفع worker.js', r['oldBot'] == [0, True], r['oldBot'])
    check('📥 طلب من غير عربون: التحذير والشحن والتشكيلة ظاهرين، والبيعة 530 منهم 80 شحن والخزنة ما اتغيرتش', r['nodep'] and r['nodepSale'] == [530, 80, 0, 0, 'تم التأكيد'], [r['nodep'], r['nodepSale']])
    check('🔗 طلب متأكد من غير بيعة: زرار «سجّل البيعة» بيسجلها متأكدة', r['late'] == 0 and r['late2'] == [1, 'تم التأكيد', 225], [r['late'], r['late2']])
    check('⏰ بعد يومين من غير عربون: تنبيه وزرار واتساب، والبيعة ما بتتلغيش لوحدها', r['late48'] == [True, True, False, 'لم يتم التأكيد'], r['late48'])
    check('🚚 تكلفة بوسطة بتتحط على البيعة نفسها مرة واحدة، والربح مظبوط', r['ship'] == [114.5, 0, 'بوسطة', 1, True], r['ship'])
    check('🚚 التكلفة اتغيرت: البيعة بتتظبط بالفرق بس', r['ship2'] == [130, 0], r['ship2'])
    check('🚚 إلغاء البيعة بيلغي شحنة بوسطة', r['stop'] == ['cancelled', True], r['stop'])
    check('🚚 زرار «ابعت لشركة الشحن» بيجيب التكلفة', r['sent'] == ['778899', 114.5, True], r['sent'])
    check('🚚 تأكيد واتساب: الاختيار والعنوان بيروحوا للبوت', r['via'] == [True, 'f1', '01512345670', 'company', False, True, False], r['via'])
    check('🚚 بوسطة رفضت الإلغاء: تحذير واضح', r['stopBad'] == ['cancelled', 'ملغي', True], r['stopBad'])
    check('📥 شيت الشحن: صفر الموبايل محفوظ والتحصيل = الباقي', '"=""01512345670"""' in r['csv'] and '"675"' in r['csv'] and 'فيصل ""شارع"" 5' in r['csv'], r['csv'])
    check('📝 رد مستني الموافقة: النص كامل، والزرارين، ومن غير كود بيتنفذ', all(r['dr']), r['dr'])
    check('📥 من غير أخطاء', not errs, errs)
    await ctx.close()

# ═══════════════ 📰 دراسة السوق: أعداد وهمية بتتشفّر جوه الاختبار ═══════════════
MARKET_FAKE = r"""
window.__K = 'AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8';
(() => {
  const raw = Uint8Array.from({ length: 32 }, (_, i) => i), real = window.fetch;
  const enc = async (name, o) => { const iv = crypto.getRandomValues(new Uint8Array(12)), k = await crypto.subtle.importKey('raw', raw, 'AES-GCM', false, ['encrypt']);
    const c = new Uint8Array(await crypto.subtle.encrypt({ name:'AES-GCM', iv, additionalData: new TextEncoder().encode(name) }, k, new TextEncoder().encode(JSON.stringify(o))));
    let s = ''; [...iv, ...c].forEach(b => s += String.fromCharCode(b)); return btoa(s); };
  const row = (n, t) => ({ issue:n, date:'2030-01-0' + n, title:t, question:'سؤال؟', headline:'خلاصة <img src=x onerror="window.__xss=1">', numbers:[{ label:'رقم', value:'5', was:'', conf:'مؤكد' }], gaps:['x'],
    decisions:[{ type:'اعمل', title:'تجربة', step:'خطوة', measure:'رقم' }], actions:[{ kind:'واتساب', title:'اسأل مورد', why:'السعر ناقص', phone:'01000000000', text:'السعر كام؟ & الشحن' }, { kind:'موقع', title:'سجّل هنا', why:'محتاج حساب', url:'https://example.com/' }], videos:[{ title:'فيديو تجربة', url:'https://example.com/v', why:'فكرة', stats:'5 مشاهدات' }] });
  window.fetch = async (u, o) => { const n = String(u).split('market/')[1]; if(!n) return real(u, o);
    if(window.__mkOff) throw new TypeError('Failed to fetch');
    if(n === 'reader.html') return new Response('<html><head></head><body><script type="application/json" id="report">__REPORT__<\/script><h1 id="t"></h1><a id="l" href="#t">x</a><script>document.getElementById("t").textContent=JSON.parse(document.getElementById("report").textContent).title;try{parent.document.title;window.leak=1}catch(e){}<\/script></body></html>');
    if(n === 'index.enc') return new Response(await enc(n, { issues:[row(2, 'التاني'), row(1, 'الأول')] }));
    if(n === '02.enc') return new Response(await enc(n, { ...row(2, 'التاني </script><b>'), sections:[] }));
    return new Response('', { status:404 }); };
})();
"""

async def t_chats(b):
    """🧠 v68: تحليل المحادثات — مقارنة النسخ، التحميل الخام، ونسخ التحليل (سيرفر وهمي)"""
    ctx, page, errs, info = await seeded(b, ctx_opts={'viewport': {'width': 390, 'height': 844}})
    import base64; px = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==')
    async def pic(route): await route.fulfill(body=px, content_type='image/png')
    await page.route('https://bot.example.dev/img/*', pic)
    r = await page.evaluate("""async () => {
      const wait = ms => new Promise(r => setTimeout(r, ms)), out = {}, calls = []; firebase.auth().currentUser.getIdToken = () => Promise.resolve('TOK');
      DATA.waBotUrl = ''; showTab('chats'); await wait(50); const box = document.getElementById('chBox'); out.empty = box.textContent.includes('اربط البوت');
      DATA.waBotUrl = 'https://bot.example.dev'; const N = Date.now(), X = '<img src=x onerror="window.__xss=1">';
      const C = (i, ver, x) => ({ id:'c' + i, phone:'+2010000' + String(i).padStart(5, '0'), start_at:N - i * 6e4, last_in:N, ver, mixed:0, facts:JSON.stringify({ vers:[ver], words:ver === 'V3-aaaa' ? 20 : 50, repeats:ver === 'V3-aaaa' ? 0 : 1, silent:0, asked:0, blocked:0 }), ai:JSON.stringify({ stage:'بعد السعر', reason:'السعر غالي', mistakes:[], missing:[], fix:'', summary:'سأل ومشي' }), ords:'[]', ...x });
      const paid = JSON.stringify([{ s:'confirmed', t:1200, r:300 }]), chats = [];
      for(let i = 0; i < 60; i++) chats.push(C(i, 'V3-aaaa', i < 24 ? { ords:paid } : {})); for(let i = 60; i < 120; i++) chats.push(C(i, 'قديم', i < 64 ? { ords:JSON.stringify([{ s:'awaiting', t:450, r:null }]) } : {}));
      chats[30].ai = JSON.stringify({ stage:'بعد السعر', reason:'مش فاهم العرض', mistakes:[{ kind:'ما جاوبش السؤال', customer:X, bot:'رد' }], missing:['ينفع أختار الروايح؟' + X], fix:'وضّح العدد', summary:X });
      chats.push(C(200, 'V3-aaaa', { mixed:1, ords:paid }), C(201, 'V3-aaaa', { phone:'+201099999999', ords:paid }));
      let mode = 'ok', left = 9; const sent = [];
      window.fetch = async (u, op) => { const p = String(u).replace('https://bot.example.dev', ''), body = op.body ? JSON.parse(op.body) : null; calls.push([p, body, op.headers.Authorization]); const R = (s, j) => ({ ok:s < 400, status:s, json:async () => JSON.parse(JSON.stringify(j)) });
        if(mode === 'old') return R(404, { error:'مش موجود' });
        if(p === '/api/chats/report') return R(200, { ver:'V3-aaaa', note:'قواعد', chats, versions:[{ ver:'V3-aaaa', note:'قواعد', at:N }], blocked:[{ at:N, ver:'V3-aaaa', why:'سعر مش معروف 333', body:'الوسط 333 ج' }], notes:[{ note:'الرد ده محتاج يقصر', body:'رد طويل', dir:'out', ver:'V3-aaaa', at:N }], cron:false, waiting:left, tests:['+201099999999'] });
        if(p === '/api/notes') return R(200, { note:body.note });
        if(p === '/api/chats/people'){ const P = i => ({ phone:'+2010000' + String(i).padStart(5, '0'), name:'عميل ' + i + X, category:'محل بيسأل', needs_human: i === 1 ? '❓' : null, last_at:N - i, last:'in|سلام ' + X, n:3 }); return R(200, body.q ? { list:[P(1)], next:null } : body.before ? { list:[P(3)], next:null } : { list:[P(1), P(2)], next:N - 2 }); }
        if(p === '/api/chats/analyze'){ left = Math.max(0, left - 4); return R(200, { done:4, left }); }
        if(p === '/api/chats/export') return R(200, body.after ? { list:[{ 'العميل':'م-2' }], next:null } : { list:[{ 'العميل':'م-1' }], next:'z' });
        if(p === '/api/chats/view' && !window.__old) return R(200, { more:false, follow:{ s:'no', why:'إنت رديت عليه بنفسك' + X }, list:[
          { dir:'out', type:'hello', body:'أهلاً بيك\\n1️⃣ استندات' + X, ad:'إعلان ' + X, guess:1, at:N - 95e3 }, { id:'a', dir:'in', type:'text', body:'سلام ' + X, ver:'V3-aaaa', at:N - 9e4, react:'👍' }, { id:'b', dir:'out', type:'image', img:'/img/stands.jpg', body:'[صورة] *الأسعار* هنا', ver:'V3-aaaa', how:'f', st:'read', at:N - 6e4 }, { id:'m', dir:'in', type:'image', mime:'image/png', body:'[صورة]', re:'b', ver:'V3-aaaa', at:N - 5e4 },
          { id:'v', dir:'in', type:'audio', mime:'audio/ogg', body:'🎤 بكام', ver:'V3-aaaa', at:N - 4e4 }, { id:'k', dir:'out', type:'text', body:'[صورة] دي صورة', ver:'V3-aaaa', how:'c', at:N - 3e4 }, { id:'e', dir:'out', type:'text', body:'400', old:'40', ver:'مازن', at:N - 2e4 }, { id:'x', dir:'in', type:'revoked', body:'[الرسالة اتمسحت]', at:N - 1e4 }, { id:'l', dir:'in', type:'location', body:'[موقع على الخريطة]', loc:{ lat:30, lng:31, name:X }, at:N }, { id:'h', dir:'in', type:'image', img:'https://evil.example/x.jpg', body:'رابط https://example.com/a?b=1&c=2', at:N }] });
        if(p === '/api/media') return { ok:true, status:200, blob:async () => new Blob([Uint8Array.from(atob('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='), c => c.charCodeAt(0))], { type:'image/png' }) };
        if(p === '/api/chats/view') return R(404, { error:'مش موجود' });
        if(p.startsWith('/api/chat/')) return R(200, [{ id:'a', dir:'in', body:'سلام ' + X, ver:'V3-aaaa', at:N - 9e4 }, { id:'b', dir:'out', body:'أهلاً', ver:'V3-aaaa', how:'c', at:N - 6e4 }, { id:'c', dir:'out', body:'أنا', ver:'مازن', at:N }, { id:'d', dir:'out', body:'قديمة', ver:null, at:N }]);
        return R(404, { error:'x' }); };
      mode = 'old'; await chLoad(); out.old = box.textContent.includes('worker.js'); mode = 'ok'; const before = JSON.stringify(DATA);
      await chLoad(); out.cron = box.textContent.includes('المتابعات واقفة'); const t = box.textContent, vc = [...box.querySelectorAll('.wa-card')].find(x => x.textContent.includes('شغالة دلوقتي')).textContent.replace(/\\s+/g, ' ');
      out.ver = [vc.includes('محادثات60'), vc.includes('24 · 40%'), vc.includes('1,200 ج'), vc.includes('✅ تحسّن')]; out.xss = !window.__xss && !box.querySelector('img'); out.wide = document.documentElement.scrollWidth <= innerWidth + 1;
      out.diff = [_chDiff({ n:60, paid:24 }, { n:60, paid:0 }, 'paid'), _chDiff({ n:60, bad:24 }, { n:60, bad:2 }, 'bad', true), _chDiff({ n:60, paid:3 }, { n:60, paid:2 }, 'paid'), _chDiff({ n:10, paid:9 }, { n:60, paid:0 }, 'paid')];
      const txt = chReportText(); out.txt = [txt.includes('ذكاء الاصطناعي') || txt.includes('بالذكاء الاصطناعي'), txt.includes('مقارنة بـقديم: ✅ تحسّن'), txt.includes('ينفع أختار الروايح؟'), txt.includes('333') && txt.includes('الرد ده محتاج يقصر'), !/\\+?2010/.test(txt)];
      const oc = HTMLAnchorElement.prototype.click, ob = URL.createObjectURL; let blob = null, name = ''; URL.createObjectURL = b => { blob = b; return 'blob:x'; }; HTMLAnchorElement.prototype.click = function(){ name = this.download; };
      window.__uiAuto = {}; await chDownload(); const ex0 = calls.filter(c => c[0] === '/api/chats/export').at(-1)[1]; window.__uiAuto = { fields:{ w:'both', s:'noted' } }; const f0 = blob; await chDownload(); const ex1 = calls.filter(c => c[0] === '/api/chats/export').at(-1)[1], n1 = name; window.__uiAuto = { fields:{ w:'notes' } }; await chDownload('+201000000001'); const ex2 = calls.filter(c => c[0] === '/api/chats/export').at(-1)[1]; window.__uiAuto = null; out.exp = [ex0.notes, ex0.ai, ex0.noted, ex1.notes, ex1.ai, ex1.noted, n1.includes('بتعليقاتي_والتحليل'), ex2.notes, ex2.ai, ex2.phone]; blob = f0; name = 'محادثات_البوت_'; HTMLAnchorElement.prototype.click = oc; URL.createObjectURL = ob; const f = JSON.parse(await blob.text()); out.file = [name.startsWith('محادثات_البوت_'), f['المحادثات'].length, f['النسخ'][0]['الكود'], !JSON.stringify(f).includes('السعر غالي')];
      await chAnalyze(); out.an = [left, calls.filter(c => c[0] === '/api/chats/analyze').length]; await chDays(7); out.days = calls.filter(c => c[0] === '/api/chats/report').at(-1)[1].days; out.auth = calls.every(c => c[2] === 'Bearer TOK');
      await cpLoad(); const pl = document.getElementById('cpList'); out.people = [pl.querySelectorAll('.ch-p').length, pl.textContent.includes('عملاء أكتر'), pl.textContent.includes('محتاجك')]; await cpLoad(true); out.more = pl.querySelectorAll('.ch-p').length; cpSearch('منى'); await wait(550); out.search = [calls.filter(c => c[0] === '/api/chats/people').at(-1)[1].q, pl.querySelectorAll('.ch-p').length];
      { waChat('+201000000009', 'منى'); await wait(400); const v = document.getElementById('waView'), T = v.textContent, im = [...v.querySelectorAll('img')].map(i => i.src);   // البوت الجديد: ترحيب وصور وصوت
        out.wa = [T.includes('ترحيب إعلان') && T.includes('أهلاً بيك') && T.includes('من نفس الإعلان'), im.length === 2 && im[0] === 'https://bot.example.dev/img/stands.jpg' && im[1].startsWith('blob:'), v.querySelector('.wv-t b')?.textContent === 'الأسعار' && !T.includes('[صورة] الأسعار') && !T.includes('*الأسعار*'), !!v.querySelector('.wv-tk.rd') && !!v.querySelector('.wv-rc') && !!v.querySelector('[data-k="audio"]') && !!v.querySelector('.wv-q[data-go]'), T.includes('ومفيش صورة اتبعتت'), T.includes('قبل التعديل: 40') && T.includes('اتمسحت') && T.includes('المتابعة مش هتتبعت'), v.querySelector('a.wv-f').href === 'https://www.google.com/maps?q=30,31' && !!v.querySelector('.wv-t a[href="https://example.com/a?b=1&c=2"]'), !window.__xss && v.scrollWidth <= innerWidth + 1, !T.includes('نسخة قديمة')];
        v.querySelector('[data-zoom]').click(); const z = !!v.querySelector('.wv-zoom'); document.dispatchEvent(new KeyboardEvent('keydown', { key:'Escape' })); const z2 = !v.querySelector('.wv-zoom') && !!document.getElementById('waView'); document.dispatchEvent(new KeyboardEvent('keydown', { key:'Escape' })); out.zoom = [z, z2, !document.getElementById('waView')]; window.__old = 1; }
      pl.querySelector('.ch-p').click(); await wait(120); const wv = document.getElementById('waView'); out.chat = wv ? wv.textContent : ''; out.viewWide = wv.scrollWidth <= innerWidth + 1 && !wv.querySelector('img'); out.marks = [wv.querySelectorAll('.wv-m.me').length, wv.textContent.includes('ردّك إنت'), wv.textContent.includes('البوت أو إنت'), wv.querySelectorAll('[data-note]').length, wv.textContent.includes('نسخة قديمة')];
      window.__uiAuto = { answer:'رد حلو ' + X }; wv.querySelectorAll('[data-note]')[1].click(); await wait(80); window.__uiAuto = null; { const c = calls.filter(c => c[0] === '/api/notes'); out.note = [c.length, c[0][1].id, wv.querySelectorAll('.wv-note').length, wv.querySelector('.wv-note').textContent.includes('رد حلو'), !wv.querySelector('img'), !window.__xss]; }
      wv.querySelectorAll('[data-note]')[1].click(); await wait(80); document.dispatchEvent(new KeyboardEvent('keydown', { key:'Escape' })); await wait(50); out.esc = !!document.getElementById('waView') && !document.querySelector('.ui-overlay');
      document.dispatchEvent(new KeyboardEvent('keydown', { key:'Escape' })); out.closed = !document.getElementById('waView');
      out.ph = [waPhone('01000000001'), waPhone('+20 100 000 0001'), waPhone('٠١٠٠٠٠٠٠٠٠١'), waPhone('123')]; DATA.customers.push({ id:'cpT', name:'عميل شات', phone:'01000000001' }, { id:'cpT2', name:'أرضي', phone:'022222' }); renderCustomers(); out.cust = [...document.querySelectorAll('#customersTable button')].filter(b => b.textContent.includes('الشات') && b.getAttribute('onclick') === "waChat('+201000000001')").length; DATA.customers = DATA.customers.filter(c => !String(c.id).startsWith('cpT'));
      { const L = (n, f) => [...Array(10)].map((_, i) => ({ id:i + 1, name:'شخصية ' + (i + 1) + X, say:'سطر أول\\nالوسط بـ450 ج' + X, style:i ? 'أسلوب' : '', active:true, n, wait:0, rep:f(i), data:1, orders:i === 3 ? 2 : 1, paid:0, sum:900 })), of = window.fetch, sc = []; let S = { on:false, at:0, goal:25, round:1, list:L(0, () => 0) };
        await stLoad(); const sb = document.getElementById('chStyles'); out.st = [_stErr.includes('worker.js') || sb.textContent.length > 0];
        window.fetch = async (u, op) => { if(!String(u).endsWith('/api/styles')) return of(u, op); const b = JSON.parse(op.body || '{}'); sc.push(b); if('on' in b) S = { ...S, on:b.on, at:N }; if(b.active) S = { ...S, round:S.round + 1, goal:b.goal, list:S.list.map(x => ({ ...x, active:b.active.includes(x.id) })) }; return { ok:true, status:200, json:async () => JSON.parse(JSON.stringify(b.test ? { ok:true } : S)) }; };
        await stLoad(); out.st.push(sb.textContent.includes('مقفولة') && sb.querySelectorAll('.wa-card').length === 10 && !sb.textContent.includes('كمّل بأحسن')); stShow(2); out.st.push(sb.textContent.includes('سطر أول') && sb.textContent.includes('أسلوبه بعد كده') && !sb.querySelector('img') && !window.__xss);
        window.__uiAuto = {}; await stToggle(); out.st.push(sc.at(-1).on === true && sb.textContent.includes('شغالة')); await stTest(6); out.st.push(sc.at(-1).test === 6);
        S.list = L(25, i => i + 5); S.list[9].wait = 5; await stLoad(); out.st.push(!sb.textContent.includes('كمّل بأحسن') && sb.querySelector('.wa-card').textContent.includes('14 من 20')); S.list[9].wait = 0; await stLoad(); out.st.push(sb.textContent.includes('كمّل بأحسن 5'));
        await stNext(5); out.st.push(sc.at(-1).active.join() === '10,9,8,7,6' && sc.at(-1).goal === 75 && sb.textContent.includes('مش في التجربة') && sb.querySelectorAll('details .wa-card').length === 5); S.list = S.list.map(x => ({ ...x, n:75 })); await stLoad(); out.st.push(sb.textContent.includes('كمّل بأحسن 2')); out.st.push(document.documentElement.scrollWidth <= innerWidth + 1); window.__uiAuto = null; window.fetch = of; }
      { const S2 = (x, y) => _stVerdict([{ id:1, name:'أ', n:175, wait:0, rep:x }, { id:11, name:'ب', n:175, wait:0, rep:y }]); out.vd = [S2(100, 72).includes('أ'), S2(80, 75).includes('صدفة')]; }
      { const of = window.fetch, ec = []; let fail = 1, L = null; window.fetch = async (u, op) => { if(!String(u).endsWith('/api/eval')) return of(u, op); const b = JSON.parse(op.body || '{}'); ec.push(b.from); const R = (st, j) => ({ ok:st < 400, status:st, json:async () => JSON.parse(JSON.stringify(j)) });
          if(b.from === 4 && fail-- > 0) return R(502, { error:'كلود عليه زحمة' }); if(b.from != null){ const nx = b.from + 4; L = { ver:'V6-x', at:N, next:nx, done:nx >= 12, ok:nx - (nx > 4 ? 2 : 0), blocked:1, fails:nx > 4 ? [{ n:'خفيفة', s:3, q:'س', why:'ص', reply:'', blocked:'' }, { n:'سعر ' + X, s:5, q:'بكام ' + X, why:'غلط ' + X, reply:'رد ' + X, blocked:'سعر' }] : [] }; } return R(200, { ver:'V6-x', total:12, last:L }); };
        await evLoad(); const eb = document.getElementById('chEval'); out.ev = [eb.textContent.includes('لسه ما اتشغّلش')]; await evRun(); out.ev.push(ec.join() === ',0,4,4,8', eb.textContent.includes('10 من 12'), eb.textContent.includes('1 غلطة خطيرة'), eb.querySelector('.wa-card').textContent.includes('سعر'), !eb.querySelector('img'), !eb.querySelector('button').disabled);
        window.fetch = async () => ({ ok:false, status:404, json:async () => ({ error:'مش موجود' }) }); await evLoad(); out.ev.push(eb.textContent.includes('worker.js')); window.fetch = of; }
      out.same = JSON.stringify(DATA) === before; return out; }""")
    await page.set_viewport_size({'width': 1280, 'height': 860}); await page.wait_for_timeout(300)
    d = await page.evaluate("""async () => {
      const wait = ms => new Promise(r => setTimeout(r, ms)), o = {}, $ = q => document.querySelector(q); window.__old = 0; showTab('chats'); _cp.q = ''; document.querySelectorAll('.toast, .ui-toast').forEach(x => x.remove()); await cpLoad(); await wait(100);
      const R = q => $(q).getBoundingClientRect(), L = R('.cp-side'), M = R('#cpMain'); o.sides = L.left >= M.right - 2 && Math.abs(L.top - M.top) < 2 && L.width > 220 && M.width > 400; o.empty = $('#cpMain').textContent.includes('اختار عميل');
      const rows = () => [...document.querySelectorAll('#cpList .ch-p')]; o.name = rows()[0].textContent.includes('عميل 1') && rows()[0].textContent.includes('+201000000001') || rows()[0].textContent.includes('+2010000');
      rows()[0].focus(); rows()[0].click(); await wait(350); let v = $('#waView'); o.dock = v.classList.contains('dock') && v.parentElement.id === 'cpMain' && !v.hasAttribute('aria-modal') && !!v.querySelector('.wv-m'); const V = v.getBoundingClientRect(); o.inside = V.right <= L.left + 2 && V.height > 400 && getComputedStyle($('.cp-empty')).display === 'none';
      o.mark = rows()[0].getAttribute('aria-current') === 'true' && rows().filter(x => x.hasAttribute('aria-current')).length === 1; cpOpen(1); cpOpen(0); cpOpen(1); await wait(500); o.last = document.querySelectorAll('#waView').length === 1 && $('#waView').dataset.phone === rows()[1].dataset.p && rows()[1].getAttribute('aria-current') === 'true' && !rows()[0].hasAttribute('aria-current');
      await cpLoad(); o.keep = !!$('#cpMain #waView') && rows()[1].getAttribute('aria-current') === 'true'; $('#waView [data-zoom]').click(); o.zoom = $('.wv-zoom').parentElement === document.body; document.dispatchEvent(new KeyboardEvent('keydown', { key:'Escape' })); o.zoom2 = !$('.wv-zoom') && !!$('#waView');
      { const of = window.fetch, pc = []; let pv = false; window.fetch = async (u, op) => { const p = String(u).replace('https://bot.example.dev', ''); if(p.endsWith('/private')){ const b = JSON.parse(op.body); pc.push([p, b.on]); pv = b.on; return { ok:true, status:200, json:async () => ({ ok:true, private:pv }) }; } const r = await of(u, op); if(p !== '/api/chats/view') return r; const j = await r.json(); j.private = pv; j.list.find(m => m.id === 'a').und = 'عايز 2 وسط ' + '<img src=x onerror="window.__xss=1">'; return { ok:true, status:200, json:async () => j }; };
        await cpOpen(1); const ph = rows()[1].dataset.p; o.und = $('#waView .wv-un').textContent.includes('عايز 2 وسط') && !$('#waView .wv-un img'); o.pvOff = $('#waView [data-pv]').getAttribute('aria-pressed') === 'false' && !$('#waView .wv-pn'); window.__uiAuto = {}; $('#waView [data-pv]').click(); await wait(500); window.__uiAuto = null; o.pvOn = pc[0][0] === `/api/contact/${ph}/private` && pc[0][1] === true && $('#waView [data-pv]').getAttribute('aria-pressed') === 'true' && !!$('#waView .wv-pn') && rows()[1].textContent.includes('🚫 شخصي') && $('#waView').classList.contains('dock'); window.fetch = of; await cpOpen(1); o.pvOld = !$('#waView [data-pv]'); }
      showTab('customers'); await wait(50); document.dispatchEvent(new KeyboardEvent('keydown', { key:'Escape' })); o.esc = !!$('#waView'); showTab('chats'); await wait(100); o.wide = document.documentElement.scrollWidth <= innerWidth + 1; o.xss = !window.__xss; return o; }""")
    check('🧪 اختبار البوت: بيكمّل بعد الزحمة، والخطير الأول، ومن غير HTML من الردود', all(r['ev']) and all(r['vd']), [r['ev'], r['vd']])
    check('💬 الشاشة العريضة: العملاء يمين والشات شمال، وآخر عميل اتضغط عليه هو اللي مفتوح', all(d.values()), d)
    f = await page.evaluate("""async () => {
      const wait = ms => new Promise(r => setTimeout(r, ms)), o = {}, $ = q => document.querySelector(q), before = JSON.stringify(DATA), rows = () => [...document.querySelectorAll('#cpList .ch-w')], ck = i => rows()[i].querySelector('input'); delete DATA.chatDone; await cpLoad();
      o.none = rows().length > 1 && rows().every(r => !r.querySelector('input').checked); const p0 = _cp.list[0].phone, p1 = _cp.list[1].phone; ck(0).focus(); ck(0).click(); o.tick = ck(0).checked && rows()[0].classList.contains('done') && !rows()[1].classList.contains('done') && DATA.chatDone[p0] === _cp.list[0].last_at;
      await cpLoad(); o.stay = ck(0).checked; ck(0).focus(); renderPeople(); o.focus = document.activeElement === ck(0); await cpOpen(0); o.newer = $('#waView [data-dn2]').getAttribute('aria-pressed') === 'false' && !ck(0).checked; $('#waView [data-dn2]').click(); o.bar = $('#waView [data-dn2]').getAttribute('aria-pressed') === 'true' && ck(0).checked; await cpOpen(0); o.reopen = $('#waView [data-dn2]').getAttribute('aria-pressed') === 'true'; $('#waView [data-dn2]').click(); o.off = !ck(0).checked && !DATA.chatDone[p0] && $('#waView [data-dn2]').getAttribute('aria-pressed') === 'false'; $('#waView [data-dn2]').click(); o.on = ck(0).checked;
      { const of = window.fetch, late = Date.now() + 6e5; window.fetch = async (u, op) => { const r = await of(u, op); if(!String(u).endsWith('/api/chats/people')) return r; const j = await r.json(); const x = j.list.find(c => c.phone === p1); x.last_at = late; x.last = 'in|لسه موجود؟'; j.list.sort((a, b) => b.last_at - a.last_at); return { ok:true, status:200, json:async () => j }; };
        ck(1).click(); o.two = ck(1).checked; await cpFresh(); o.first = _cp.list[0].phone === p1 && rows()[0].textContent.includes('لسه موجود'); o.gone = !ck(0).checked && !rows()[0].classList.contains('done'); o.other = ck(1).checked;
        const tm = Date.now(); await cpOpen(0); _cp.list[0].last_at = late + 5000; $('#waView [data-dn2]').click(); o.unseen = !ck(0).checked; window.fetch = of; }
      DATA.chatDone = Object.fromEntries([...Array(450)].map((_, i) => ['+2011' + i, i + 1])); cpDone('+2012', true, 9999); o.cap = Object.keys(DATA.chatDone).length === 400 && !!DATA.chatDone['+2012'] && !DATA.chatDone['+20110']; o.mig = !!migrate(JSON.parse(JSON.stringify(DATA))).chatDone;
      delete DATA.chatDone; o.rest = JSON.stringify(DATA) === before; await cpLoad(); await cpOpen(0); const v = $('#waView'), R = () => v.getBoundingClientRect(), key = k => document.dispatchEvent(new KeyboardEvent('keydown', { key:k })), small = R().width; $('#waView [data-fs]').click();
      const box = $('.cp-2'), B = () => box.getBoundingClientRect(), isF = () => box.classList.contains('full'), fs = () => $('#waView [data-fs]');
      o.full = Math.round(B().width) === document.documentElement.clientWidth && Math.round(B().height) === innerHeight && small < innerWidth * .8; const L = document.elementFromPoint(100, 20), S = document.elementFromPoint(innerWidth - 60, 30); o.over = v.contains(L) && $('.cp-side').contains(S); o.listIn = $('#cpList').getBoundingClientRect().width >= 250 && $('#cpList').getBoundingClientRect().bottom <= innerHeight + 1; o.role = box.getAttribute('aria-modal') === 'true'; const x = v.querySelector('[data-x]'); o.back = getComputedStyle(x.querySelector('.wv-bk')).display !== 'none'; o.shrink = fs().title.includes('صغّر');
      v.querySelector('[data-zoom]').click(); key('Escape'); o.esc0 = !$('.wv-zoom') && isF(); key('Escape'); o.esc1 = v.isConnected && !isF() && Math.abs(R().width - small) < 2 && !box.hasAttribute('aria-modal'); fs().click(); x.click(); o.ret = v.isConnected && !isF() && v.parentElement.id === 'cpMain'; fs().click(); fs().click(); o.toggle = !isF(); fs().click(); await cpOpen(1); o.keep = isF() && $('#waView').dataset.phone === _cp.list[1].phone && fs().title.includes('صغّر');
      const go = d => $(`#waView [data-go2="${d}"]`), now = () => $('#waView').dataset.phone, ph = i => _cp.list[i].phone; await cpOpen(0); o.top = go(-1).disabled && !go(1).disabled; const n0 = _cp.list.length, more = !!_cp.next; go(1).click(); await wait(300); o.dn = now() === ph(1) && isF() && document.querySelector('#cpList [aria-current]').dataset.p === ph(1) && document.activeElement === go(1);
      go(1).click(); await wait(400); o.more = more && _cp.list.length === n0 + 1 && now() === ph(2) && go(1).disabled; go(-1).click(); go(-1).click(); await wait(400); o.fast = now() === ph(0); fs().click();
      { const of = window.fetch; window.fetch = async (u, op) => { const r = await of(u, op); if(!String(u).endsWith('/api/chats/view') || JSON.parse(op.body).phone !== ph(1)) return r; return { ok:true, status:200, json:async () => ({ list:[] }) }; }; go(1).click(); await wait(400); o.skip = now() === ph(2); window.fetch = of; }
      await waChat(ph(0), 'x'); o.noNav = !go(1) && !$('#waView').classList.contains('dock'); $('#waView [data-x]').click(); await cpLoad(); await cpOpen(0); fs().click(); o.small = small; o.pass = 1; return o; }""")
    check('☑️ علامة «خلصت»، ولما العميل يبعت بتتشال، و⛶ بيوسّع المربع كله، والسهمين بينقلوا بين الشاتات', all(f.values()), f)
    await page.evaluate("() => document.querySelector('#waView [data-x]').click()")
    await page.set_viewport_size({'width': 390, 'height': 844}); await page.wait_for_timeout(300)
    m = await page.evaluate("""async () => { const wait = ms => new Promise(r => setTimeout(r, ms)), v = document.getElementById('waView'), o = {}; o.moved = !!v && v.parentElement === document.body && !v.classList.contains('dock') && v.getAttribute('aria-modal') === 'true' && v.getBoundingClientRect().width === innerWidth; v._close(); o.gone = !document.getElementById('waView'); document.querySelector('#cpList .ch-p').click(); await wait(350); const x = document.getElementById('waView'); o.phone = x.parentElement === document.body && x.getBoundingClientRect().width === innerWidth; x._close(); o.main = getComputedStyle(document.getElementById('cpMain')).display === 'none'; return o; }""")
    check('📱 الموبايل بالطول: الشات بيفتح شاشة كاملة زي الأول', all(m.values()), m)
    check('🎭 تجربة الشخصيات: مقفولة في الأول، والمعاينة، والتشغيل، والجولات', all(r['st']), r['st'])
    check('🧠 من غير ربط أو بوت قديم: رسالة واضحة', r['empty'] and r['old'], r)
    check('⏰ التطبيق بينبّه لو التذكيرات واقفة', r['cron'], r['cron'])
    check('🧠 مقارنة النسخ: العدد والعربون والمتوسط، من غير رقم التجربة ولا المختلط', all(r['ver']), r['ver'])
    check('🧠 تحسّن أو تدهور بس لما العدد يكفي', r['diff'] == ['✅ تحسّن', '⚠️ تدهور', '➖ مفيش فرق مؤكد', 'العدد لسه قليل، متحكمش'], r['diff'])
    check('🧠 نسخ التحليل: كامل ومن غير أرقام عملاء', all(r['txt']), r['txt'])
    check('🧠 التحميل: كل الصفحات، بالنسخ، ومن غير تحليل', r['file'] == [True, 2, 'V3-aaaa', True], r['file'])
    check('🧠 «حلّل اللي مستني» بيكمّل لحد ما يخلص، والفترة بتتغيّر', r['an'] == [1, 2] or r['an'][0] == 0, (r['an'], r['days'])); check('🧠 الفترة والدخول', r['days'] == 7 and r['auth'], r['days'])
    check('🧠 المحادثة: كل رسالة عليها النسخة ومين كتبها', 'البوت · V3-aaaa · كلود' in r['chat'] and 'ردّك إنت' in r['chat'] and r['viewWide'] and r['closed'], r['chat'])
    check('💬 الشات زي واتساب: الترحيب، الصور، العلامات، الصورة الوهمية، التعديل، الروابط، الأمان', all(r['wa']), r['wa'])
    check('🖼 الصورة بتكبر، و Esc بيقفلها هي الأول وبعدها الشات', r['zoom'] == [True, True, True], r['zoom'])
    check('💬 شات كل عميل: القايمة والمزيد والبحث', r['people'] == [2, True, True] and r['more'] == 3 and r['search'] == ['منى', 1], (r['people'], r['more'], r['search']))
    check('✏️ ردود مازن بعلامة، والقديمة مش منسوبة للبوت، وزرار تعليق على كل رسالة', r['marks'] == [1, True, True, 4, True], r['marks'])
    check('✏️ التعليق بيتحفظ ويظهر، و Esc بيقفل النافذة مش الشات', r['note'] == [1, 'b', 1, True, True, True] and r['esc'], (r['note'], r['esc']))
    check('⬇️ التصدير: من غير حاجة، أو بالاتنين للي عليه تعليق، أو عميل واحد', r['exp'] == [False, False, False, True, True, True, True, True, False, '+201000000001'], r['exp'])
    check('💬 زرار الشات في صفحة العملاء، للموبايل المصري بس', r['ph'] == ['+201000000001'] * 3 + [''] and r['cust'] == 1, (r['ph'], r['cust']))
    check('🧠 مفيش كود بيتنفذ، ولا زيادة عرض، ولا حاجة اتحفظت في البيانات', r['xss'] and r['wide'] and r['same'] and not errs, (r['xss'], r['wide'], r['same'], errs[:3]))
    if os.environ.get('SHOT'):
        await page.evaluate("() => { chDays(30); window.scrollTo(0, 0); cpSearch(''); }"); await page.wait_for_timeout(400); await page.screenshot(path=os.environ['SHOT'], full_page=True)
    await ctx.close()

async def t_market(b):
    ctx, page, errs, _ = await seeded(b, init=MARKET_FAKE)
    await page.click('.tabBtn[data-tab="market"]'); await page.wait_for_timeout(200)
    await page.fill('#mkKey', 'AAAA'); await page.click('[data-act="key"]'); await page.wait_for_timeout(200)
    check('📰 كود غلط: رسالة واضحة، والكود ما بيتحفظش', 'الكود مش مظبوط' in await page.inner_text('#mkBox') and not await page.evaluate("DATA.market && DATA.market.key"))
    await page.fill('#mkKey', await page.evaluate('window.__K')); await page.click('[data-act="key"]'); await page.wait_for_timeout(300)
    txt = await page.inner_text('#mkBox')
    check('📰 الكود الصح بيفتح آخر عدد، و«محتاج منك» فيها كل المطلوب', 'العدد 02: التاني' in txt and 'محتاج منك (4)' in txt, txt[:300])
    check('📰 لينك الفيديو بيظهر', await page.get_attribute('#mkBox a[href="https://example.com/v"]', 'target') == '_blank')
    check('📰 نص العدد بيتعرض كنص مش كود', not await page.evaluate('window.__xss'))
    href = await page.get_attribute('[data-id="2-a1"] a', 'href')
    check('📰 زرار واتساب: الرقم والرسالة جاهزين', href.startswith('https://wa.me/201000000000?text=') and '%26' in href, href)
    await page.fill('[data-id="2-a1"] textarea', 'السعر 700'); await page.click('[data-id="2-a1"] [data-act="done"]'); await page.wait_for_timeout(100)
    r = await page.evaluate("[DATA.market.st['2-a1'].done, DATA.market.st['2-a1'].note, document.querySelector('#mkBox').innerText.includes('محتاج منك (3)')]")
    check('📰 «خلصت» والرد بيتحفظوا، والعدد بينقص', r == [True, 'السعر 700', True], r)
    check('📰 علامة العدد الجديد ظاهرة قبل القراية', await page.evaluate("!document.querySelector('[data-badge=market]').hidden"))
    await page.click('#mkBox [data-open="2"]'); await page.wait_for_selector('#mkReader'); await page.wait_for_timeout(500)
    fr = [f for f in page.frames if f.url.startswith('blob:')][0]
    check('📰 العدد بيفتح في القالب، معزول عن بيانات التطبيق', await fr.inner_text('#t') == 'التاني </script><b>' and not await fr.evaluate('window.leak'))
    await fr.click('#l'); await page.wait_for_timeout(100)
    await page.click('#mkReader [data-x]'); await page.wait_for_timeout(300)
    check('📰 القفل بيرجّع للتبويب، وعلامة الجديد اختفت', await page.evaluate("!document.getElementById('mkReader') && document.querySelector('[data-badge=market]').hidden && currentTab() === 'market'"))
    await page.evaluate('window.__mkOff = true'); await page.click('[data-act="reload"]'); await page.wait_for_timeout(200)
    check('📰 النت فاصل: العدد لسه ظاهر ومعاه تنبيه', 'مفيش نت' in await page.inner_text('#mkBox') and 'العدد 02' in await page.inner_text('#mkBox'))
    check('📰 من غير أخطاء', not errs, errs)
    await ctx.close()

async def main():
    if not APP.exists(): sys.exit(f'مش لاقي الملف: {APP}')
    print(f'🧪 بيختبر: {APP}\n')
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=CHROME, args=['--allow-file-access-from-files'])
        for t in (t_auth, t_seed_and_tabs, t_chats, t_market, t_money, t_ship, t_fast_open, t_compression, t_dates, t_danger, t_lock, t_wipe, t_space, t_card_search, t_ui, t_chrome, t_sale, t_link, t_readable, t_compact, t_purch_cust, t_street, t_deposit_pending, t_sticker_supplier, t_bali_no_sticker, t_planned_merge, t_delivery, t_mix_recipe, t_sale_ads, t_bali_stand_grid, t_confirm_delivery, t_sale_sections_remember, t_customer_address, t_dash_unconfirmed, t_cancel_postponed, t_month_net, t_profit_on_delivery, t_dl_copy, t_dl_profit, t_unconfirmed_out, t_dl_finish, t_customer_followup, t_ship_by_gov, t_bali_mix_auto, t_oil_strength, t_oil_stickers, t_calc_live, t_calc_free, t_two_windows, t_mass_delete_guard, t_wa_inbox, t_ship_co, t_ads_meta, t_orders_import):
            try: await t(b)
            except Exception as e: check(f'{t.__name__}: اتوقف بخطأ', False, repr(e)[:300])
        await b.close()
    ok = sum(results)
    print(f'\n{ok}/{len(results)} passed')
    sys.exit(0 if ok == len(results) else 1)

asyncio.run(main())
