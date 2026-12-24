/*
 * 快速 UI 回归：桌面首页 + 详情 + 手机首页 + 主题切换 + 手机搜索。
 * 默认开发/小改动只跑这一套；完整 API/UI/主题/线上冒烟只在明确要求时跑。
 *
 * 前提：隔离测试服务已在 8011 运行，且已执行 seed_ui_user.py。
 */
const puppeteer = require('puppeteer-core');
const fs = require('fs');
const path = require('path');

const CHROME = process.env.CHROME_PATH || '/usr/bin/chromium';
const BASE = process.env.GCL_TEST_BASE || 'http://127.0.0.1:8011';
const OUT = process.env.GCL_TEST_OUT || path.join(__dirname, '.artifacts');
const USER = process.env.GCL_TEST_USER || 'uitest';
const PASS = process.env.GCL_TEST_PASS || 'TestPass123!';
fs.mkdirSync(OUT, { recursive: true });

const sleep = ms => new Promise(r => setTimeout(r, ms));
const results = [];
function check(name, ok, detail) {
  results.push({ name, ok: !!ok, detail });
  if (!ok) throw new Error('FAIL ' + name + ': ' + JSON.stringify(detail));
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

async function openPage(browser, cookie, width, height) {
  const p = await browser.newPage();
  await p.setViewport({ width, height, deviceScaleFactor: 1 });
  await p.setCookie({ name: cookie.name, value: cookie.value, domain: '127.0.0.1', path: '/' });
  const errors = [];
  p.on('pageerror', e => errors.push('pageerror: ' + e.message));
  p.on('console', m => {
    if (m.type() === 'error' && !/favicon/.test(m.text())) errors.push('console: ' + m.text());
  });
  await p.goto(BASE + '/?lang=zh-CN', { waitUntil: 'networkidle2' });
  await p.evaluate(() => { try { localStorage.clear(); } catch (e) {} });
  await p.setCookie({ name: 'gcl_lang', value: 'zh-CN', domain: '127.0.0.1', path: '/' });
  await p.goto(BASE + '/?lang=zh-CN', { waitUntil: 'networkidle2' });
  await p.waitForSelector('header h1', { timeout: 10000 });
  await sleep(450);
  return { p, errors };
}

(async () => {
  const started = Date.now();
  const loginHtml = await (await fetch(BASE + '/login')).text();
  check('login fog default', loginHtml.includes('--paper:#e9f2fb') && !loginHtml.includes('--paper:#f6f1e7'),
        null);
  const cookie = await loginCookie();
  const browser = await puppeteer.launch({
    executablePath: CHROME,
    args: ['--no-sandbox', '--disable-dev-shm-usage', '--accept-lang=zh-CN'],
    protocolTimeout: 60000
  });

  const d = await openPage(browser, cookie, 1366, 850);
  const desktop = await d.p.evaluate(() => ({
    title: document.querySelector('header h1')?.textContent.trim(),
    cards: document.querySelectorAll('article.shell-card').length,
    overflowX: document.documentElement.scrollWidth > innerWidth,
    hero: !!document.querySelector('.dash-hero'),
    lean: document.querySelectorAll('.dash-stat, .week-goal, .badge-chip').length === 0,
    subjects: [...document.querySelectorAll('.subject-tabs .chip')].map(x => x.innerText.trim()),
    kinds: [...document.querySelectorAll('.kind-grid button')].map(b => b.querySelector('span')?.textContent.trim()),
    sendBox: (() => {
      const b = [...document.querySelectorAll('.chat-send-btn')].find(x => x.getBoundingClientRect().width > 0);
      const t = b && b.parentElement.querySelector('textarea');
      if (!b || !t) return null;
      const rb = b.getBoundingClientRect(), rt = t.getBoundingClientRect();
      return { w: rb.width, h: rb.height, tw: rt.width, th: rt.height,
               top: rb.top - rt.top, bottom: rb.bottom - rt.bottom };
    })(),
    upload: [...document.querySelectorAll('button')].some(b => (b.textContent || '').includes('上传题目')),
    figureSpec: (() => {
      try {
        const s = {
          kind: 'geometry', viewBox: [0, 0, 640, 400],
          elements: [
            { type: 'point', id: 'A', x: 320, y: 60 },
            { type: 'point', id: 'B', x: 80, y: 320 },
            { type: 'point', id: 'C', x: 560, y: 320 },
            { type: 'segment', id: 'AB', a: 'A', b: 'B' },
            { type: 'segment', id: 'AC', a: 'A', b: 'C' }
          ],
          constraints: [{ type: 'equal', segments: ['AB', 'AC'] }]
        };
        const r = window.FigureSpec.render(s);
        return { errors: r.errors, svg: r.html.includes('<svg'), badge: r.html.includes('已按条件校验') };
      } catch (e) { return { errors: [String(e)] }; }
    })()
  }));
  check('desktop shell', desktop.title === '我的AI错题本' && desktop.cards >= 5
        && !desktop.overflowX && desktop.upload, desktop);
  check('desktop lean desk', desktop.hero && desktop.lean, desktop);
  check('subject renamed', desktop.subjects.includes('道法') && !desktop.subjects.includes('道德与法治'), desktop.subjects);
  check('kind tabs short labels', desktop.kinds.includes('全部') && desktop.kinds.includes('批改')
        && !desktop.kinds.includes('全部题型') && !desktop.kinds.includes('批改结果'), desktop.kinds);
  check('send button is an input-height square', desktop.sendBox
        && Math.abs(desktop.sendBox.w - desktop.sendBox.h) < 1
        && Math.abs(desktop.sendBox.h - desktop.sendBox.th) < 1
        && Math.abs(desktop.sendBox.top) < 1 && Math.abs(desktop.sendBox.bottom) < 1,
        desktop.sendBox);
  check('figure spec renderer', desktop.figureSpec && desktop.figureSpec.errors.length === 0
        && desktop.figureSpec.svg && desktop.figureSpec.badge, desktop.figureSpec);
  await d.p.screenshot({ path: path.join(OUT, 'quick-desktop.png') });

  // 主题面板：数量与切换
  await d.p.click('button[aria-label="切换主题"]');
  await sleep(250);
  const themeCount = await d.p.evaluate(() => document.querySelectorAll('.theme-card').length);
  check('theme picker count', themeCount === 16, { themeCount });
  await d.p.evaluate(() => {
    const b = [...document.querySelectorAll('button.theme-card')].find(x => x.innerText.includes('墨夜'));
    if (b) b.click();
  });
  await sleep(300);
  const dark = await d.p.evaluate(() => document.documentElement.getAttribute('data-theme'));
  check('theme switches', dark === 'moye', { dark });
  const themeConfirm = await d.p.evaluate(() => ({
    confirm: [...document.querySelectorAll('.theme-sheet button')].some(b => b.textContent.trim() === '完成')
  }));
  check('theme applies without confirm', !themeConfirm.confirm, themeConfirm);
  await d.p.evaluate(() => {
    const b = [...document.querySelectorAll('button.theme-card')].find(x => x.innerText.includes('雾白'));
    if (b) b.click();
  });
  await sleep(200);
  await d.p.click('.theme-sheet button[aria-label="关闭"]');
  await sleep(150);

  // 详情头部 + 旋转入口
  const cards = await d.p.$$('article.shell-card');
  await cards[0].click();
  await sleep(500);
  const detail = await d.p.evaluate(() => ({
    head: !!document.querySelector('.detail-head'),
    tabs: !!document.querySelector('.detail-tabbar'),
    rotate: !!document.querySelector('.detail-tab-rotate'),
    back: document.body.innerText.includes('返回'),
    bili: document.querySelector('a[href*="search.bilibili.com"]')?.href || '',
    smartedu: document.querySelector('a[href*="basic.smartedu.cn"]')?.href || '',
    overflowX: document.documentElement.scrollWidth > innerWidth
  }));
  check('desktop detail', detail.head && detail.tabs && detail.rotate && !detail.overflowX && !detail.back, detail);
  check('focused study search', decodeURIComponent(detail.bili).includes('讲解')
        && !decodeURIComponent(detail.bili).includes('压轴 技巧')
        && !decodeURIComponent(detail.smartedu).includes('中考 压轴'), detail);
  await d.p.screenshot({ path: path.join(OUT, 'quick-detail.png') });
  check('desktop console', d.errors.length === 0, d.errors);
  await d.p.close();

  const m = await openPage(browser, cookie, 390, 844);
  const mobile = await m.p.evaluate(() => ({
    title: document.querySelector('header h1')?.textContent.trim(),
    cards: document.querySelectorAll('article.shell-card').length,
    nav: document.querySelectorAll('.bottom-nav button').length,
    navLabels: [...document.querySelectorAll('.bottom-nav button')].map(b => b.innerText.trim()),
    searchBtn: !!document.querySelector('.mobile-search-btn'),
    overflowX: document.documentElement.scrollWidth > innerWidth
  }));
  check('mobile shell', mobile.title === '我的AI错题本' && mobile.cards > 0
        && mobile.nav === 3 && mobile.navLabels.includes('问小灯') && mobile.searchBtn && !mobile.overflowX, mobile);
  await m.p.click('button[aria-label="账号菜单"]');
  await sleep(200);
  const menuOpened = await m.p.evaluate(() => !!document.querySelector('.desk-menu'));
  await m.p.mouse.click(14, 28);
  await sleep(450);
  const menuClosed = await m.p.evaluate(() => !document.querySelector('.desk-menu'));
  check('account menu dismisses outside', menuOpened && menuClosed, { menuOpened, menuClosed });
  await m.p.click('.mobile-search-btn');
  await sleep(220);
  const search = await m.p.evaluate(() => ({
    open: !!document.querySelector('.mobile-search-sheet'),
    focused: document.activeElement === document.querySelector('.mobile-search-sheet input')
  }));
  check('mobile search', search.open && search.focused, search);
  await m.p.evaluate(() => [...document.querySelectorAll('.mobile-search-sheet button')].find(b => b.innerText.includes('完成'))?.click());
  await sleep(180);
  await m.p.screenshot({ path: path.join(OUT, 'quick-mobile.png') });

  const mCards = await m.p.$$('article.shell-card');
  await mCards[0].click();
  await sleep(500);
  const mobileDetail = await m.p.evaluate(() => ({
    nav: getComputedStyle(document.querySelector('.bottom-nav')).display !== 'none',
    back: document.body.innerText.includes('返回')
  }));
  check('mobile detail keeps nav', mobileDetail.nav && !mobileDetail.back, mobileDetail);
  await m.p.click('button[aria-label="题库"]');
  await sleep(300);
  check('nav returns to library', await m.p.evaluate(() => !!document.querySelector('article.shell-card')), null);

  check('mobile console', m.errors.length === 0, m.errors);
  await m.p.close();

  await browser.close();
  const report = { ok: true, tests: results.length, ms: Date.now() - started, results };
  fs.writeFileSync(path.join(OUT, 'quick-report.json'), JSON.stringify(report, null, 2));
  console.log(JSON.stringify(report, null, 2));
})().catch(e => {
  console.error(e.stack || e);
  fs.writeFileSync(path.join(OUT, 'quick-report.json'),
    JSON.stringify({ ok: false, error: e.message, results }, null, 2));
  process.exit(1);
});
