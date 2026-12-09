const puppeteer = require('puppeteer-core');
const fs = require('fs');
const path = require('path');
const CHROME = process.env.CHROME_PATH || '/usr/bin/chromium';
const BASE = process.env.GCL_PROD_BASE || 'https://goodgoodstudy.cc';
const OUT = process.env.GCL_TEST_OUT || path.join(__dirname, '.artifacts');
fs.mkdirSync(OUT, { recursive: true });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const results = [];
function check(name, ok, detail) {
  results.push({ name, ok: !!ok, detail });
  console.log((ok ? 'ok ' : 'FAIL ') + name, detail === undefined ? '' : JSON.stringify(detail));
  if (!ok) throw new Error(name);
}
(async () => {
  const b = await puppeteer.launch({ executablePath: CHROME, args: ['--no-sandbox', '--disable-dev-shm-usage'] });

  async function page(width, height, path) {
    const p = await b.newPage();
    await p.setViewport({ width, height });
    const errs = [];
    p.on('pageerror', e => errs.push('pageerror: ' + e.message));
    p.on('console', m => { if (m.type() === 'error') errs.push('console: ' + m.text()); });
    const r = await p.goto(BASE + path, { waitUntil: 'networkidle2', timeout: 30000 });
    await sleep(700);
    return { p, errs, status: r.status() };
  }

  const d = await page(1366, 850, '/login?lang=zh-CN');
  check('desktop login status', d.status === 200, d.status);
  check('desktop login no errors', d.errs.length === 0, d.errs);
  const dInfo = await d.p.evaluate(() => {
    const pw = document.querySelector('#p');
    const fg = document.querySelector('#forgot');
    const toggle = document.querySelector('#pw-toggle');
    return {
      title: document.querySelector('.brand')?.innerText.trim(),
      forgotVisible: !!(fg && fg.getBoundingClientRect().width > 0),
      forgotBelowPassword: !!(pw && fg && fg.getBoundingClientRect().top > pw.getBoundingClientRect().bottom),
      toggle: !!toggle,
      overflowX: document.documentElement.scrollWidth > innerWidth,
      hint: document.querySelector('.hint')?.innerText.trim()
    };
  });
  check('desktop login layout', dInfo.forgotVisible && dInfo.forgotBelowPassword && dInfo.toggle && !dInfo.overflowX, dInfo);
  await d.p.type('#p', 'production-smoke');
  await d.p.click('#pw-toggle');
  const rev = await d.p.evaluate(() => ({ type: document.querySelector('#p').type, value: document.querySelector('#p').value, label: document.querySelector('#pw-toggle').innerText.trim() }));
  check('desktop password reveal', rev.type === 'text' && rev.value === 'production-smoke' && rev.label === '隐藏', rev);
  await d.p.screenshot({ path: OUT + '/prod-desktop-login.png' });
  await d.p.close();

  const m = await page(390, 844, '/login?lang=zh-CN');
  check('mobile login no errors', m.errs.length === 0, m.errs);
  const mInfo = await m.p.evaluate(() => ({
    overflowX: document.documentElement.scrollWidth > innerWidth,
    cardTop: Math.round(document.querySelector('.card').getBoundingClientRect().top),
    cardBottom: Math.round(document.querySelector('.card').getBoundingClientRect().bottom),
    toggle: !!document.querySelector('#pw-toggle'),
    forgotVisible: document.querySelector('#forgot')?.getBoundingClientRect().width > 0
  }));
  check('mobile login layout', !mInfo.overflowX && mInfo.toggle && mInfo.forgotVisible && mInfo.cardBottom < 844, mInfo);
  await m.p.screenshot({ path: OUT + '/prod-mobile-login.png' });
  await m.p.close();

  const e = await page(390, 844, '/login?lang=en-US');
  const eInfo = await e.p.evaluate(() => ({
    heading: document.querySelector('.brand')?.innerText.trim(),
    forgot: document.querySelector('#forgot')?.innerText.trim(),
    placeholder: document.querySelector('#u')?.placeholder,
    hint: document.querySelector('.hint')?.innerText.trim(),
    overflowX: document.documentElement.scrollWidth > innerWidth
  }));
  check('English production login', eInfo.heading === 'My AI Mistake Notebook' && eInfo.forgot === 'Forgot password?' && eInfo.placeholder === 'Username' && !eInfo.overflowX, eInfo);
  await e.p.screenshot({ path: OUT + '/prod-mobile-login-en.png' });
  await e.p.close();

  const admin = await page(1366, 850, '/admin');
  // The admin page probes /api/admin/overview before login; its 404 is expected
  // and is logged by Chromium as a resource error. Page errors must still be zero.
  const unexpected = admin.errs.filter(x => !x.includes('404'));
  check('admin page status', admin.status === 200 && unexpected.length === 0,
        { status: admin.status, errors: admin.errs });
  check('admin page content', await admin.p.evaluate(() => /管理员|admin|口令/i.test(document.body.innerText)), true);
  await admin.p.screenshot({ path: OUT + '/prod-admin.png' });
  await admin.p.close();

  const root = await page(390, 844, '/');
  check('root redirects to login', root.status === 200 && root.p.url().includes('/login'), { status: root.status, url: root.p.url() });
  await root.p.screenshot({ path: OUT + '/prod-mobile-root.png' });
  await root.p.close();

  await b.close();
  fs.writeFileSync(OUT + '/production-report.json', JSON.stringify(results, null, 2));
  console.log('RESULT ' + results.filter(x => x.ok).length + '/' + results.length);
})().catch(e => { console.error(e); process.exit(1); });
