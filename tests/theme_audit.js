const puppeteer = require('puppeteer-core');
const fs = require('fs');
const path = require('path');
const CHROME = process.env.CHROME_PATH || '/usr/bin/chromium';
const BASE = process.env.GCL_TEST_BASE || 'http://127.0.0.1:8011';
const OUT = process.env.GCL_TEST_OUT || path.join(__dirname, '.artifacts');
const TEST_USER = process.env.GCL_TEST_USER || 'uitest';
const TEST_PASS = process.env.GCL_TEST_PASS || 'TestPass123!';
fs.mkdirSync(OUT, { recursive: true });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const themes = ['fog','xuan','celadon','sun','moon','ink','violet','sand','green','warmgray','dai','jiang','moye','yetao','obsidian','forest'];

(async () => {
  const r = await fetch(BASE + '/api/login', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({username:TEST_USER,password:TEST_PASS}) });
  const [name,value] = r.headers.getSetCookie()[0].split(';')[0].split('=');
  const b = await puppeteer.launch({ executablePath: CHROME, args: ['--no-sandbox','--disable-dev-shm-usage', '--accept-lang=zh-CN'] });
  const p = await b.newPage();
  await p.setViewport({ width: 1366, height: 850 });
  await p.setCookie({ name, value, domain:'127.0.0.1', path:'/' });
  await p.goto(BASE + '/?lang=zh-CN', { waitUntil:'networkidle2' });
  await p.evaluate(() => { try { localStorage.clear(); } catch (_) {} });
  await p.setCookie({ name:'gcl_lang', value:'zh-CN', domain:'127.0.0.1', path:'/' });
  const report = [];
  for (const id of themes) {
    await p.evaluate(t => { localStorage.setItem('gcl_theme', t); }, id);
    await p.reload({ waitUntil:'networkidle2' });
    await sleep(450);
    const info = await p.evaluate(() => {
      const root = getComputedStyle(document.documentElement);
      const body = getComputedStyle(document.body);
      const card = document.querySelector('.shell-card');
      const cs = card ? getComputedStyle(card) : null;
      const ink = root.getPropertyValue('--ink').trim();
      const surface = root.getPropertyValue('--surface').trim();
      const primary = root.getPropertyValue('--primary').trim();
      return {
        theme: document.documentElement.getAttribute('data-theme'),
        bodyBg: body.backgroundColor, ink, surface, primary,
        cardBg: cs && cs.backgroundColor, cardColor: cs && cs.color,
        overflowX: document.documentElement.scrollWidth > innerWidth,
        navBg: getComputedStyle(document.querySelector('.bottom-nav') || document.body).backgroundColor,
        headerBg: getComputedStyle(document.querySelector('.desk-header')).backgroundColor,
        cardCount: document.querySelectorAll('article.shell-card').length
      };
    });
    report.push(info);
    await p.screenshot({ path: path.join(OUT, 'theme-' + id + '.png') });
  }
  fs.writeFileSync(path.join(OUT, 'theme-audit.json'), JSON.stringify(report, null, 2));
  console.log(JSON.stringify(report, null, 2));
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
