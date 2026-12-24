/* Capture the 5 localized Store screenshots for one UI locale.
   Usage: node ops/capture_store_screenshot.js <canonical-locale> <output-dir> */
const puppeteer = require('../tests/node_modules/puppeteer-core');
const path = require('path');
const fs = require('fs');

const CODE = process.argv[2];
const OUT = process.argv[3];
const BASE = process.env.GCL_TEST_BASE || 'http://127.0.0.1:8011';
const CHROME = process.env.CHROME_PATH || '/home/admin/.cache/puppeteer/chrome/linux-154.0.8037.57/chrome-linux64/chrome';
const sleep = ms => new Promise(r => setTimeout(r, ms));

(async () => {
  if (!CODE || !OUT) throw new Error('usage: locale outdir');
  const r = await fetch(BASE + '/api/login', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username: 'uitest', password: 'TestPass123!' })
  });
  if (!r.ok) throw new Error('login ' + r.status);
  const [cname, cvalue] = r.headers.getSetCookie()[0].split(';')[0].split('=');
  const browser = await puppeteer.launch({
    executablePath: CHROME,
    args: ['--no-sandbox', '--disable-dev-shm-usage', '--font-render-hinting=none']
  });
  try {
    const ctx = await browser.createBrowserContext();
    const page = await ctx.newPage();
    await page.setViewport({ width: 1366, height: 768, deviceScaleFactor: 1 });
    await page.setCookie({ name: cname, value: cvalue, domain: '127.0.0.1', path: '/' });
    await page.setExtraHTTPHeaders({ 'Accept-Language': CODE });
    const url = BASE + '/?lang=' + encodeURIComponent(CODE);
    await page.goto(url, { waitUntil: 'networkidle2', timeout: 30000 });
    await page.waitForSelector('article.shell-card', { timeout: 15000 });
    await sleep(1300);
    const proxy = `document.querySelector('#app').__vue_app__._container._vnode.component.proxy`;
    const shot = async (name) => {
      await page.screenshot({ path: path.join(OUT, name), type: 'png' });
    };
    // 01 home (wait for all visible images)
    await page.evaluate(() => Promise.all([...document.images].map(img => img.complete ? 0 : new Promise(r => { img.onload = img.onerror = r; }))));
    await shot('01-home.png');

    // 02 detail
    await page.evaluate((proxy) => {
      const q = eval(proxy);
      q.openDetail(q.items[0]);
      q.view = 'split';
    }, proxy);
    await sleep(1100);
    await page.evaluate(() => Promise.all([...document.images].map(img => img.complete ? 0 : new Promise(r => { img.onload = img.onerror = r; }))));
    await shot('02-detail.png');

    // 03 clean text
    await page.evaluate((proxy) => { const q = eval(proxy); q.view = 'cleantext'; }, proxy);
    await sleep(700);
    await shot('03-clean.png');

    // 04 export modal
    await page.evaluate((proxy) => {
      const q = eval(proxy);
      q.current = null; q.view = 'split'; q.showExport = false; q.openExport();
    }, proxy);
    await page.waitForSelector('#app .fixed.inset-0', { timeout: 5000 }).catch(() => {});
    await sleep(900);
    await shot('04-export.png');

    // 05 chat: close export, open first item, show chat panel with seeded demo messages
    await page.evaluate((proxy) => {
      const q = eval(proxy);
      q.showExport = false;
      q.openDetail(q.items[0]);
      q.chatOpen = true;
    }, proxy);
    await sleep(1200);
    await page.evaluate(() => {
      const u = document.querySelector('.chat-bubble-user');
      if (u) {
        let el = u.parentElement;
        while (el && el !== document.body) {
          const st = getComputedStyle(el);
          if ((st.overflowY === 'auto' || st.overflowY === 'scroll') && el.scrollHeight > el.clientHeight) {
            el.scrollTop = Math.max(0, u.offsetTop - 120);
            break;
          }
          el = el.parentElement;
        }
        u.scrollIntoView({ block: 'center' });
      }
    });
    await sleep(400);
    await shot('05-chat.png');
    await page.close();
    await ctx.close();
  } finally {
    await browser.close();
  }
  console.log('captured', CODE, '->', OUT);
})().catch(e => { console.error(e.stack || e); process.exit(1); });
