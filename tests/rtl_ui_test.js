/*
 * F1-2 Arabic RTL regression:
 *  - login / home / detail / modals in Arabic: dir=rtl, no horizontal overflow
 *  - logical positioning of search clear button and account menu
 *  - compare slider stays usable (LTR range mapping matches overlay/divider math)
 *  - screenshots saved under tests/.artifacts/rtl_ui_test
 * 前提：隔离测试服务运行，并已执行 seed_ui_user.py。
 */
const puppeteer = require('puppeteer-core');
const fs = require('fs');
const path = require('path');

const CHROME = process.env.CHROME_PATH || '/usr/bin/chromium';
const BASE = process.env.GCL_TEST_BASE || 'http://127.0.0.1:8011';
const USER = process.env.GCL_TEST_USER || 'uitest';
const PASS = process.env.GCL_TEST_PASS || 'TestPass123!';
const OUT = path.join(__dirname, '.artifacts', 'rtl_ui_test');
fs.mkdirSync(OUT, { recursive: true });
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
async function shot(p, name) {
  const file = path.join(OUT, name + '.png');
  await p.screenshot({ path: file, fullPage: false });
  return file;
}
async function layoutInfo(p) {
  return await p.evaluate(() => ({
    dir: document.documentElement.dir,
    lang: document.documentElement.lang,
    overflowX: document.documentElement.scrollWidth > window.innerWidth + 1,
    scrollW: document.documentElement.scrollWidth,
    innerW: window.innerWidth
  }));
}

(async () => {
  const cookie = await loginCookie();
  const browser = await puppeteer.launch({
    executablePath: CHROME,
    args: ['--no-sandbox', '--disable-dev-shm-usage', '--accept-lang=ar'],
    protocolTimeout: 60000
  });
  const pageErrors = [];
  const shots = [];
  try {
    // ── login Arabic (desktop + mobile) ────────────────────────────────
    const lp = await browser.newPage();
    lp.on('pageerror', e => pageErrors.push('pageerror: ' + e.message));
    const lpErrs = [];
    lp.on('console', m => { if (m.type() === 'error' && !/favicon/.test(m.text())) lpErrs.push(m.text()); });
    await lp.setCookie({ name: 'gcl_lang', value: 'ar', domain: '127.0.0.1', path: '/' });
    await lp.setViewport({ width: 1366, height: 900 });
    await lp.goto(BASE + '/login?lang=ar', { waitUntil: 'networkidle2' });
    await waitFor(async () => (await lp.evaluate(() => document.documentElement.dir)) === 'rtl', 5000);
    let info = await layoutInfo(lp);
    check('Arabic login desktop is RTL without overflow',
      info.dir === 'rtl' && info.lang === 'ar' && !info.overflowX, info);
    shots.push(await shot(lp, 'rtl-login-desktop'));
    await lp.setViewport({ width: 390, height: 844 });
    await sleep(300);
    info = await layoutInfo(lp);
    check('Arabic login mobile is RTL without overflow',
      info.dir === 'rtl' && !info.overflowX, info);
    shots.push(await shot(lp, 'rtl-login-mobile'));
    check('Arabic login has no console errors', lpErrs.length === 0, lpErrs);
    await lp.close();

    // ── app Arabic ──────────────────────────────────────────────────────
    const p = await browser.newPage();
    const appErrs = [];
    p.on('pageerror', e => pageErrors.push('pageerror: ' + e.message));
    p.on('console', m => { if (m.type() === 'error' && !/favicon/.test(m.text())) appErrs.push(m.text()); });
    await p.setViewport({ width: 1366, height: 900 });
    await p.setCookie({ name: cookie.name, value: cookie.value, domain: '127.0.0.1', path: '/' });
    await p.setCookie({ name: 'gcl_lang', value: 'ar', domain: '127.0.0.1', path: '/' });
    await p.goto(BASE + '/?lang=ar', { waitUntil: 'networkidle2' });
    await p.waitForSelector('header h1', { timeout: 10000 });
    const booted = await waitFor(async () => await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return !!(q && q.items && q.items.length > 0 && !q.loading
        && document.documentElement.dir === 'rtl' && q.myUid > 0);
    }), 10000);
    check('Arabic app booted RTL', booted, await p.evaluate(() => document.documentElement.dir));
    info = await layoutInfo(p);
    check('Arabic home desktop no overflow', info.dir === 'rtl' && !info.overflowX, info);
    shots.push(await shot(p, 'rtl-home-desktop'));

    // Search clear button uses logical end (left side in RTL), icon uses start (right side)
    await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      q.search = 'x';
      q.loadList();
    });
    await waitFor(async () => await p.evaluate(() => {
      return !!document.querySelector('.desk-toolbar .relative button');
    }), 5000);
    await sleep(300);
    const searchGeo = await p.evaluate(() => {
      const cont = document.querySelector('.desk-toolbar .relative');
      const input = cont.querySelector('input.desk-search');
      const icon = cont.querySelector(':scope > svg.absolute');
      const clear = cont.querySelector(':scope > button');
      const cr = cont.getBoundingClientRect(), ir = input.getBoundingClientRect();
      const iconR = icon.getBoundingClientRect(), clrR = clear.getBoundingClientRect();
      return {
        inside: clrR.left >= ir.left && clrR.right <= ir.right && iconR.left >= ir.left && iconR.right <= ir.right,
        iconOnStartSide: iconR.left > clrR.left, // RTL start = right
        clearOnEndSide: clrR.left < iconR.left,
        contW: cr.width
      };
    });
    check('Arabic search icon/clear positioned logically (start/end)',
      searchGeo.inside && searchGeo.iconOnStartSide && searchGeo.clearOnEndSide, searchGeo);
    await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      q.search = '';
      q.loadList();
    });
    await sleep(400);

    // Account menu stays inside the viewport and aligns to inline end
    await p.evaluate(() => document.querySelector('.avatar-button').click());
    await waitFor(async () => await p.evaluate(() => !!document.querySelector('.desk-menu')), 3000);
    await sleep(700);
    const menuGeo = await p.evaluate(() => {
      const m = document.querySelector('.desk-menu').getBoundingClientRect();
      const b = document.querySelector('.avatar-button').getBoundingClientRect();
      return { left: m.left, right: m.right, vw: window.innerWidth,
               menuLeft: m.left, btnLeft: b.left, btnRight: b.right };
    });
    check('Arabic account menu fits inside viewport',
      menuGeo.left >= -1 && menuGeo.right <= menuGeo.vw + 1
      && Math.abs(menuGeo.menuLeft - menuGeo.btnLeft) <= 2, menuGeo);
    await p.evaluate(() => document.querySelector('.avatar-button').click());
    await sleep(200);

    // Mobile home + mobile search sheet
    await p.setViewport({ width: 390, height: 844 });
    await sleep(400);
    info = await layoutInfo(p);
    check('Arabic home mobile no overflow', !info.overflowX, info);
    shots.push(await shot(p, 'rtl-home-mobile'));
    await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      q.openMobileSearch();
    });
    await sleep(400);
    const sheetGeo = await p.evaluate(() => {
      const s = document.querySelector('.mobile-search-sheet');
      if (!s) return null;
      const r = s.getBoundingClientRect();
      return { left: r.left, right: r.right, vw: window.innerWidth,
               overflow: document.documentElement.scrollWidth > window.innerWidth + 1 };
    });
    check('Arabic mobile search sheet fits without overflow',
      sheetGeo && sheetGeo.left >= 0 && sheetGeo.right <= sheetGeo.vw + 1 && !sheetGeo.overflow, sheetGeo);
    await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      q.closeMobileSearch();
    });
    await sleep(300);

    // Detail + compare slider
    await p.setViewport({ width: 1366, height: 900 });
    await sleep(300);
    await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      q.openDetail(q.items.find(x => x.orig_url && x.clean_url) || q.items[0]);
    });
    await sleep(700);
    info = await layoutInfo(p);
    check('Arabic detail no overflow', info.dir === 'rtl' && !info.overflowX, info);
    // switch compare mode on (if available)
    const hasCompare = await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      const btn = document.querySelector('.compare-toggle');
      if (!btn) return false;
      btn.click();
      return true;
    });
    await sleep(350);
    const compareGeo = await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      q.comparePos = 25;
      return new Promise(resolve => setTimeout(() => {
        const stage = document.querySelector('.compare-stage');
        const range = document.querySelector('.compare-range');
        const divider = document.querySelector('.compare-divider');
        if (!stage || !range || !divider) { resolve({ hasCompare: false }); return; }
        const sr = stage.getBoundingClientRect(), dr = divider.getBoundingClientRect();
        resolve({
          hasCompare: true,
          rangeDir: getComputedStyle(range).direction,
          dividerPct: Math.round(((dr.left + dr.width / 2 - sr.left) / sr.width) * 100),
          overlayClip: document.querySelector('.compare-overlay').style.clipPath || ''
        });
      }, 150));
    });
    if (hasCompare && compareGeo.hasCompare) {
      check('Arabic compare slider keeps LTR value mapping consistent with divider/overlay',
        compareGeo.rangeDir === 'ltr' && Math.abs(compareGeo.dividerPct - 25) <= 4
        && compareGeo.overlayClip.includes('75%'), compareGeo);
    } else {
      check('compare slider control present for seed item', false, compareGeo);
    }
    shots.push(await shot(p, 'rtl-detail-compare'));

    // Detail mobile no overflow
    await p.setViewport({ width: 390, height: 844 });
    await sleep(400);
    info = await layoutInfo(p);
    check('Arabic detail mobile no overflow', !info.overflowX, info);
    shots.push(await shot(p, 'rtl-detail-mobile'));
    await p.setViewport({ width: 1366, height: 900 });
    await sleep(250);

    // Upload modal
    await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      q.openUpload();
    });
    await sleep(450);
    info = await layoutInfo(p);
    const uploadGeo = await p.evaluate(() => {
      const s = document.querySelector('.upload-sheet');
      if (!s) return null;
      const r = s.getBoundingClientRect();
      return { left: r.left, right: r.right, vw: window.innerWidth };
    });
    check('Arabic upload modal fits without overflow',
      !info.overflowX && uploadGeo && uploadGeo.left >= 0 && uploadGeo.right <= uploadGeo.vw + 1,
      { info, uploadGeo });
    shots.push(await shot(p, 'rtl-upload-modal'));

    // Export modal
    await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      q.showUpload = false;
      q.openExport();
    });
    await sleep(450);
    info = await layoutInfo(p);
    const exportGeo = await p.evaluate(() => {
      const sheets = [...document.querySelectorAll('[role="dialog"]')].filter(x => x.getBoundingClientRect().width > 0);
      const s = sheets[sheets.length - 1];
      if (!s) return null;
      const r = s.getBoundingClientRect();
      return { left: r.left, right: r.right, vw: window.innerWidth };
    });
    check('Arabic export modal fits without overflow',
      !info.overflowX && exportGeo && exportGeo.left >= 0 && exportGeo.right <= exportGeo.vw + 1,
      { info, exportGeo });
    shots.push(await shot(p, 'rtl-export-modal'));

    check('Arabic app has no console errors', appErrs.length === 0, appErrs);
    check('no browser page errors during RTL flow', pageErrors.length === 0, pageErrors);
    check('RTL screenshots saved', shots.length >= 7
      && shots.every(f => fs.existsSync(f) && fs.statSync(f).size > 5000),
      shots.map(f => ({ f: path.basename(f), size: fs.existsSync(f) ? fs.statSync(f).size : 0 })));
    await p.close();
  } finally {
    await browser.close();
  }
  console.log('PASS RTL UI test (' + checks.length + ' checks)');
})().catch(e => {
  console.error(e.stack || e);
  process.exit(1);
});
