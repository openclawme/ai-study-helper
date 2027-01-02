/*
 * C1-3 search + multidimensional filter UI regression:
 *  - error tag / solution / mastery selects send API params and update the list
 *  - search box sends q and renders the FTS-backed filtered list
 *  - toolbar filters do not cause horizontal overflow on mobile
 * 前提：隔离测试服务已在 8011/8031 运行，并已执行 seed_ui_user.py。
 */
const puppeteer = require('puppeteer-core');

const CHROME = process.env.CHROME_PATH || '/usr/bin/chromium';
const BASE = process.env.GCL_TEST_BASE || 'http://127.0.0.1:8011';
const USER = process.env.GCL_TEST_USER || 'uitest';
const PASS = process.env.GCL_TEST_PASS || 'TestPass123!';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const checks = [];
function check(name, ok, detail) {
  checks.push({ name, ok: !!ok });
  if (!ok) throw new Error('FAIL ' + name + ': ' + JSON.stringify(detail));
}
async function waitFor(fn, timeout = 10000, interval = 100) {
  const end = Date.now() + timeout;
  while (Date.now() < end) {
    try { if (await fn()) return true; } catch (e) {}
    await sleep(interval);
  }
  return false;
}
async function loginCookie() {
  const r = await fetch(BASE + '/api/login', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username: USER, password: PASS })
  });
  if (!r.ok) throw new Error('login ' + r.status + '（先运行 seed_ui_user.py）');
  const [name, value] = r.headers.getSetCookie()[0].split(';')[0].split('=');
  return { name, value };
}
function ck(cookie) { return cookie.name + '=' + cookie.value; }

(async () => {
  const cookie = await loginCookie();
  const list = await (await fetch(BASE + '/api/mistakes', { headers: { Cookie: ck(cookie) } })).json();
  const target = (list.items || []).find(x => x.tag === '文言文阅读') || (list.items || [])[0];
  check('seed item present', !!(target && target.id), list);
  const mid = target.id;
  const pr = await fetch(BASE + '/api/mistakes/' + mid, {
    method: 'PATCH', headers: { 'Content-Type': 'application/json', Cookie: ck(cookie) },
    body: JSON.stringify({ error_tags: ['calculation'] })
  });
  check('seed error tag patched', pr.ok, pr.status);

  const api = async (qs) => {
    const r = await fetch(BASE + '/api/mistakes' + qs, { headers: { Cookie: ck(cookie) } });
    if (!r.ok) throw new Error('api ' + qs + ' ' + r.status);
    return r.json();
  };

  const browser = await puppeteer.launch({
    executablePath: CHROME,
    args: ['--no-sandbox', '--disable-dev-shm-usage', '--accept-lang=zh-CN'],
    protocolTimeout: 60000
  });
  try {
    const p = await browser.newPage();
    await p.setViewport({ width: 1366, height: 850 });
    const errs = [];
    const listReqs = [];
    p.on('pageerror', e => errs.push('pageerror: ' + e.message));
    p.on('console', m => {
      if (m.type() === 'error' && !/favicon/.test(m.text())) errs.push('console: ' + m.text());
    });
    p.on('request', req => {
      const u = req.url();
      if (req.method() === 'GET' && u.includes('/api/mistakes?')) listReqs.push(u);
    });
    await p.setCookie({ name: cookie.name, value: cookie.value, domain: '127.0.0.1', path: '/' });
    await p.setCookie({ name: 'gcl_lang', value: 'zh-CN', domain: '127.0.0.1', path: '/' });
    await p.goto(BASE + '/?lang=zh-CN', { waitUntil: 'networkidle2' });
    await p.waitForSelector('header h1', { timeout: 10000 });
    const booted = await waitFor(async () => await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return q && q.items && q.items.length > 0 && !q.loading;
    }), 10000);
    check('app booted with items', booted, null);
    const baseCount = await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return q.listTotal;
    });

    const setSelect = async (filter, value) => {
      await p.evaluate((f, v) => {
        const s = document.querySelector(`select[data-filter="${f}"]`);
        if (!s) throw new Error('missing filter select ' + f);
        const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set;
        setter.call(s, v);
        s.dispatchEvent(new Event('change', { bubbles: true }));
      }, filter, value);
    };

    // ── 1) error tag filter ─────────────────────────────────────────────
    listReqs.length = 0;
    const expErr = await api('?error_tag=calculation');
    check('error tag fixture returns target', expErr.items.some(x => x.id === mid), expErr.total);
    await setSelect('error-tag', 'calculation');
    const errApplied = await waitFor(async () => await p.evaluate((n) => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return !q.loading && q.filterErrorTag === 'calculation' && q.listTotal === n;
    }, expErr.total), 8000);
    check('error tag filter updates list', errApplied && listReqs.some(u =>
      new URL(u).searchParams.get('error_tag') === 'calculation'), listReqs);
    const errUi = await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return { total: q.listTotal, ids: q.items.map(x => x.id),
               allTagged: q.items.every(x => (x.error_tags || []).includes('calculation')) };
    });
    check('error tag filter renders only matching items',
      errUi.total === expErr.total && errUi.allTagged
      && expErr.items.every(x => errUi.ids.includes(x.id)), errUi);

    // ── 2) solution filter combined with error tag ──────────────────────
    listReqs.length = 0;
    const expSol = await api('?error_tag=calculation&has_solution=true');
    await setSelect('solution', '1');
    const solApplied = await waitFor(async () => await p.evaluate((n) => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return !q.loading && q.filterSolution === '1' && q.listTotal === n;
    }, expSol.total), 8000);
    check('solution filter combines with error tag',
      solApplied && listReqs.some(u => {
        const sp = new URL(u).searchParams;
        return sp.get('has_solution') === 'true' && sp.get('error_tag') === 'calculation';
      }), listReqs);
    await setSelect('solution', '');
    await setSelect('error-tag', '');
    await waitFor(async () => await p.evaluate((n) => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return !q.loading && q.listTotal === n && q.filterSolution === '' && q.filterErrorTag === '';
    }, baseCount), 8000);

    // ── 3) mastery filter ───────────────────────────────────────────────
    listReqs.length = 0;
    const expMaster = await api('?mastered=true');
    await setSelect('mastered', '1');
    const masterApplied = await waitFor(async () => await p.evaluate((n) => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return !q.loading && q.filterMastered === '1' && q.listTotal === n;
    }, expMaster.total), 8000);
    check('mastery filter sends mastered=true and updates total',
      masterApplied && listReqs.some(u => new URL(u).searchParams.get('mastered') === 'true'),
      listReqs);
    await setSelect('mastered', '');
    await waitFor(async () => await p.evaluate((n) => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return !q.loading && q.listTotal === n && q.filterMastered === '';
    }, baseCount), 8000);

    // ── 4) keyword search (FTS5 path) ───────────────────────────────────
    listReqs.length = 0;
    const kw = '文言文阅读';
    const expSearch = await api('?q=' + encodeURIComponent(kw));
    check('search fixture has hit', expSearch.total >= 1
      && expSearch.items.some(x => x.id === mid), expSearch.total);
    await p.evaluate((val) => {
      const inp = document.querySelector('.desk-search');
      const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
      setter.call(inp, val);
      inp.dispatchEvent(new Event('input', { bubbles: true }));
    }, kw);
    const searchApplied = await waitFor(async () => await p.evaluate((n) => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return !q.loading && q.search === '文言文阅读' && q.listTotal === n;
    }, expSearch.total), 8000);
    check('search sends q and updates list total',
      searchApplied && listReqs.some(u => new URL(u).searchParams.get('q') === kw), listReqs);
    const searchItems = await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return q.items.map(x => ({ id: x.id, title: x.title, tag: x.tag, clean_text: x.clean_text }));
    });
    check('search results match keyword and target',
      searchItems.some(x => x.id === mid)
      && searchItems.every(x => (x.title + x.tag + x.clean_text).includes(kw)), searchItems);
    // Clear search -> back to full list
    await p.evaluate(() => {
      const inp = document.querySelector('.desk-search');
      const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
      setter.call(inp, '');
      inp.dispatchEvent(new Event('input', { bubbles: true }));
    });
    const cleared = await waitFor(async () => await p.evaluate((n) => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return !q.loading && q.search === '' && q.listTotal === n;
    }, baseCount), 8000);
    check('clearing search restores list', cleared, baseCount);

    // ── 5) mobile layout check ──────────────────────────────────────────
    await p.setViewport({ width: 390, height: 844 });
    await sleep(500);
    const mobile = await p.evaluate(() => {
      const selects = [...document.querySelectorAll('select[data-filter]')];
      return {
        overflowX: document.documentElement.scrollWidth > window.innerWidth + 1,
        filters: selects.length,
        visible: selects.every(s => s.getBoundingClientRect().width > 0)
      };
    });
    check('mobile toolbar filters visible without horizontal overflow',
      mobile.filters === 3 && mobile.visible && !mobile.overflowX, mobile);
    check('no browser errors during search/filter flow', errs.length === 0, errs);
    await p.close();
  } finally {
    await browser.close();
  }
  console.log('PASS search filter UI test (' + checks.length + ' checks)');
})().catch(e => {
  console.error(e.stack || e);
  process.exit(1);
});
