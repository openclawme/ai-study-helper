/*
 * F1-1 WCAG 2.2 AA automated scan (axe-core) for login / home / detail / modals.
 * Fails if any scenario reports a serious or critical violation.
 * 前提：隔离测试服务运行，并已执行 seed_ui_user.py；axe-core 在 tests/node_modules。
 */
const puppeteer = require('puppeteer-core');
const path = require('path');

const CHROME = process.env.CHROME_PATH || '/usr/bin/chromium';
const BASE = process.env.GCL_TEST_BASE || 'http://127.0.0.1:8011';
const USER = process.env.GCL_TEST_USER || 'uitest';
const PASS = process.env.GCL_TEST_PASS || 'TestPass123!';
const AXE_PATH = require.resolve('axe-core/axe.min.js');
const sleep = ms => new Promise(r => setTimeout(r, ms));
const WCAG_TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'];
const results = [];
function check(name, ok, detail) {
  results.push({ name, ok: !!ok });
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
async function scan(page, label) {
  await page.evaluate(() => { if (document.activeElement && document.activeElement.blur) document.activeElement.blur(); });
  // Freeze modal/card transitions so contrast is measured on the settled UI.
  await page.evaluate(() => {
    if (!document.getElementById('__axe_no_anim')) {
      const st = document.createElement('style');
      st.id = '__axe_no_anim';
      st.textContent = '*,*::before,*::after{animation:none !important;transition:none !important;}';
      document.head.appendChild(st);
    }
  });
  await page.addScriptTag({ path: AXE_PATH });
  const out = await page.evaluate(async (tags) => {
    const r = await axe.run(document, {
      runOnly: { type: 'tag', values: tags },
      resultTypes: ['violations']
    });
    return r.violations.map(v => ({
      id: v.id, impact: v.impact, help: v.help,
      nodes: v.nodes.slice(0, 5).map(n => ({ target: n.target, html: (n.html || '').slice(0, 120) }))
    }));
  }, WCAG_TAGS);
  const bad = out.filter(v => v.impact === 'serious' || v.impact === 'critical');
  const minor = out.filter(v => v.impact !== 'serious' && v.impact !== 'critical');
  if (minor.length) console.log('axe ' + label + ' minor/moderate:', JSON.stringify(minor));
  check('axe ' + label + ': no serious/critical', bad.length === 0, bad);
  return out;
}

(async () => {
  const cookie = await loginCookie();
  const browser = await puppeteer.launch({
    executablePath: CHROME,
    args: ['--no-sandbox', '--disable-dev-shm-usage', '--accept-lang=zh-CN'],
    protocolTimeout: 60000
  });
  try {
    // ── login (desktop + mobile) ────────────────────────────────────────
    const loginPage = await browser.newPage();
    const pageErrors = [];
    loginPage.on('pageerror', e => pageErrors.push('pageerror: ' + e.message));
    await loginPage.setViewport({ width: 1366, height: 900 });
    await loginPage.goto(BASE + '/login', { waitUntil: 'networkidle2' });
    const loginViolations = await scan(loginPage, 'login-desktop');
    await loginPage.setViewport({ width: 390, height: 844 });
    await sleep(400);
    const loginMobileViolations = await scan(loginPage, 'login-mobile');
    await loginPage.close();

    // ── logged-in app ───────────────────────────────────────────────────
    const p = await browser.newPage();
    await p.setViewport({ width: 1366, height: 900 });
    p.on('pageerror', e => pageErrors.push('pageerror: ' + e.message));
    await p.setCookie({ name: cookie.name, value: cookie.value, domain: '127.0.0.1', path: '/' });
    await p.setCookie({ name: 'gcl_lang', value: 'zh-CN', domain: '127.0.0.1', path: '/' });
    await p.goto(BASE + '/?lang=zh-CN', { waitUntil: 'networkidle2' });
    await p.waitForSelector('header h1', { timeout: 10000 });
    const booted = await waitFor(async () => await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return q && q.items && q.items.length > 0 && !q.loading;
    }), 10000);
    check('app booted for a11y scan', booted, null);
    await scan(p, 'home-desktop');

    // Mobile home (bottom nav + compact header + cards)
    await p.setViewport({ width: 390, height: 844 });
    await sleep(400);
    await scan(p, 'home-mobile');
    await p.setViewport({ width: 1366, height: 900 });
    await sleep(300);

    // Detail view
    await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      q.openDetail(q.items.find(x => x.orig_url) || q.items[0]);
    });
    await sleep(700);
    await scan(p, 'detail-desktop');
    // Clean-text tab + OCR edit form
    await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      q.view = 'cleantext';
      q.startOcrEdit();
    });
    await sleep(300);
    await scan(p, 'detail-ocr-edit');
    await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      q.cancelOcrEdit();
      q.view = 'split';
    });
    await sleep(200);

    // Upload modal
    await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      q.openUpload();
    });
    await sleep(400);
    await scan(p, 'upload-modal');

    // Export modal
    await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      q.showUpload = false;
      q.openExport();
    });
    await sleep(400);
    await scan(p, 'export-modal');

    // Preferences modal
    await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      q.showExport = false;
      q.showPrefs = true;
    });
    await sleep(400);
    await scan(p, 'prefs-modal');

    // Themes modal
    await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      q.showPrefs = false;
      q.showThemes = true;
    });
    await sleep(400);
    await scan(p, 'themes-modal');

    // AI feedback modal
    await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      q.showThemes = false;
      q.openAiFeedback('ocr');
    });
    await sleep(400);
    await scan(p, 'ai-feedback-modal');

    check('no browser page errors during a11y scan', pageErrors.length === 0, pageErrors);
    await p.close();
  } finally {
    await browser.close();
  }
  console.log('PASS a11y axe test (' + results.length + ' checks)');
})().catch(e => {
  console.error(e.stack || e);
  process.exit(1);
});
