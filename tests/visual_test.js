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
const results = [];
function check(name, ok, detail) {
  results.push({ name, ok: !!ok, detail });
  if (!ok) throw new Error('FAIL ' + name + ': ' + JSON.stringify(detail));
}

async function loginCookie() {
  const r = await fetch(BASE + '/api/login', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username: TEST_USER, password: TEST_PASS })
  });
  if (!r.ok) throw new Error('login ' + r.status);
  const raw = r.headers.getSetCookie()[0];
  const [name, value] = raw.split(';')[0].split('=');
  return { name, value };
}

async function openPage(browser, cookie, width, height, lang) {
  const p = await browser.newPage();
  await p.setViewport({ width, height, deviceScaleFactor: 1 });
  await p.setCookie({ name: cookie.name, value: cookie.value, domain: '127.0.0.1', path: '/' });
  const errors = [];
  p.on('pageerror', e => errors.push('pageerror: ' + e.message));
  p.on('console', m => {
    if (m.type() === 'error' && !/favicon/.test(m.text())) errors.push('console: ' + m.text());
  });
  await p.goto(BASE + '/', { waitUntil: 'networkidle2' });
  await p.evaluate(() => { try { localStorage.clear(); } catch (_) {} });
  await p.setCookie({ name: 'gcl_lang', value: lang || 'zh-CN', domain: '127.0.0.1', path: '/' });
  await p.reload({ waitUntil: 'networkidle2' });
  await p.waitForSelector('header h1', { timeout: 10000 });
  await sleep(650);
  return { p, errors };
}

async function clickText(p, sel, text) {
  const ok = await p.evaluate((s, t) => {
    const el = [...document.querySelectorAll(s)].find(x => (x.textContent || '').replace(/\s+/g, ' ').trim().includes(t));
    if (!el) return false;
    el.click(); return true;
  }, sel, text);
  if (!ok) throw new Error('clickText not found: ' + text);
}

(async () => {
  const cookie = await loginCookie();
  const browser = await puppeteer.launch({
    executablePath: CHROME,
    args: ['--no-sandbox', '--disable-dev-shm-usage'],
    protocolTimeout: 60000
  });

  // ================= desktop =================
  const d = await openPage(browser, cookie, 1366, 850, 'zh-CN');
  await d.p.screenshot({ path: OUT + '/desktop-1366.png' });
  const desktop = await d.p.evaluate(() => {
    const h1 = document.querySelector('header h1');
    const card = document.querySelector('article.shell-card');
    const filters = [...document.querySelectorAll('button[data-kind]')];
    return {
      h1: h1 && h1.textContent.trim(),
      cards: document.querySelectorAll('article.shell-card').length,
      firstCardTop: card && Math.round(card.getBoundingClientRect().top),
      filterHeights: filters.map(x => Math.round(x.getBoundingClientRect().height)),
      overflowX: document.documentElement.scrollWidth > innerWidth,
      uploadVisible: [...document.querySelectorAll('button')].some(b => (b.textContent || '').includes('上传题目') && b.getBoundingClientRect().height > 0),
      lamps: document.querySelectorAll('svg use[href="#i-lamp"]').length,
      questChips: document.querySelectorAll('.quest-chip').length,
      mathRendered: !!document.querySelector('.question-card .katex'),
      headerH: Math.round(document.querySelector('.desk-header').getBoundingClientRect().height),
      redundant: !!document.querySelector('.desk-greeting, .app-kind'),
      mainLeft: Math.round(document.querySelector('main').getBoundingClientRect().left),
      mainRight: Math.round(innerWidth - document.querySelector('main').getBoundingClientRect().right),
      libraryW: Math.round(document.querySelector('#library').getBoundingClientRect().width)
    };
  });
  check('desktop header', desktop.h1 === '我的AI学习助手', desktop);
  check('desktop header compact', desktop.headerH < 120 && !desktop.redundant, desktop);
  check('desktop uses full width', desktop.mainLeft <= 24 && desktop.mainRight <= 24 && desktop.libraryW >= 430, desktop);
  check('desktop 5 cards', desktop.cards === 5, desktop);
  check('desktop list above 600', desktop.firstCardTop < 600, desktop);
  check('desktop filter height >= 42', desktop.filterHeights.every(h => h >= 42), desktop);
  check('desktop no horizontal overflow', !desktop.overflowX, desktop);
  check('desktop upload visible', desktop.uploadVisible, desktop);
  check('desktop lamp + daily ritual', desktop.lamps > 0 && desktop.questChips === 3, desktop);
  check('desktop title math rendered', desktop.mathRendered, desktop);
  const dash = await d.p.evaluate(() => ({
    ring: !!document.querySelector('.dash-ring'),
    continueCard: !!document.querySelector('.dash-continue'),
    weekGoal: !!document.querySelector('.week-goal'),
    badge: !!document.querySelector('.badge-chip'),
    subjectPill: !!document.querySelector('article .q-subj'),
    emptyCards: document.querySelectorAll('.chat-empty-card').length
  }));
  check('desktop dashboard desk', dash.ring && dash.continueCard && dash.weekGoal && dash.badge && dash.subjectPill, dash);
  check('chat empty prompt cards', dash.emptyCards === 3, dash);
  check('no check-answer chat chip', await d.p.evaluate(() => !document.body.innerText.includes('检查答案')), null);

  // keyboard `/` focuses the library search
  await d.p.keyboard.press('Slash');
  await sleep(120);
  const slashFocus = await d.p.evaluate(() => document.activeElement === document.querySelector('input[type=search]'));
  check('slash focuses search', slashFocus, null);
  await d.p.keyboard.press('Escape');

  // 宽屏不应把内容锁在 1600px 里、两侧留出大片空白
  const w = await openPage(browser, cookie, 1920, 1080);
  await w.p.screenshot({ path: OUT + '/desktop-1920.png' });
  const wide = await w.p.evaluate(() => ({
    left: Math.round(document.querySelector('main').getBoundingClientRect().left),
    right: Math.round(innerWidth - document.querySelector('main').getBoundingClientRect().right),
    libraryW: Math.round(document.querySelector('#library').getBoundingClientRect().width),
    overflowX: document.documentElement.scrollWidth > innerWidth
  }));
  check('desktop 1920 uses width', wide.left <= 30 && wide.right <= 30 && wide.libraryW >= 520 && !wide.overflowX, wide);
  await w.p.close();

  // due count should follow the selected subject
  await clickText(d.p, 'button', '英语');
  await sleep(450);
  const dueEn = await d.p.evaluate(() => ({
    strip: document.querySelector('.today-strip')?.innerText.replace(/\s+/g, ' ').trim(),
    dashboard: document.querySelector('.dash-stat')?.innerText.replace(/\s+/g, ' ').trim()
  }));
  check('subject due count switches', /1/.test(dueEn.strip || '') && /1/.test(dueEn.dashboard || ''), dueEn);
  await clickText(d.p, 'button', '全部');
  await sleep(450);

  // theme picker: 13 themes, live switch, dark contrast, persistence
  await d.p.click('button[aria-label="切换主题"]');
  await sleep(300);
  await d.p.screenshot({ path: OUT + '/desktop-themes.png' });
  check('theme picker has 13 themes', await d.p.evaluate(() => document.querySelectorAll('.theme-card').length === 13), null);
  const themeTools = await d.p.evaluate(() => ({
    stars: document.querySelectorAll('.theme-fav').length,
    auto: !!document.querySelector('.theme-auto-btn')
  }));
  check('theme favorite + auto controls', themeTools.stars === 13 && themeTools.auto, themeTools);
  await d.p.evaluate(() => document.querySelector('.theme-fav')?.click());
  await sleep(100);
  check('theme favorite saves', await d.p.evaluate(() => {
    try { return JSON.parse(localStorage.getItem('gcl_theme_favs') || '[]').length === 1; } catch (e) { return false; }
  }), null);
  await d.p.evaluate(() => document.querySelector('.theme-auto-btn')?.click());
  await sleep(100);
  check('theme auto saves', await d.p.evaluate(() => localStorage.getItem('gcl_theme_auto') === '1'), null);
  await d.p.evaluate(() => document.querySelector('.theme-auto-btn')?.click());
  await sleep(100);
  await clickText(d.p, 'button.theme-card', '墨夜');
  await sleep(300);
  const darkTheme = await d.p.evaluate(() => ({
    theme: document.documentElement.getAttribute('data-theme'),
    bg: getComputedStyle(document.documentElement).backgroundColor,
    card: getComputedStyle(document.querySelector('.shell-card')).backgroundColor,
    text: getComputedStyle(document.querySelector('.q-title')).color
  }));
  check('dark theme applies', darkTheme.theme === 'moye' && darkTheme.bg === 'rgb(21, 19, 16)' && darkTheme.text !== 'rgb(32, 36, 44)', darkTheme);
  await clickText(d.p, 'button', '完成');
  await sleep(200);
  await d.p.evaluate(() => {
    const b = document.createElement('button');
    b.id = 'dark-hover-test';
    b.className = 'hover:bg-slate-50 text-slate-500 p-4';
    b.textContent = 'hover test';
    document.body.appendChild(b);
  });
  const cdp = await d.p.target().createCDPSession();
  await cdp.send('DOM.enable'); await cdp.send('CSS.enable');
  const doc = await cdp.send('DOM.getDocument');
  const node = await cdp.send('DOM.querySelector', { nodeId: doc.root.nodeId, selector: '#dark-hover-test' });
  await cdp.send('CSS.forcePseudoState', { nodeId: node.nodeId, forcedPseudoClasses: ['hover'] });
  const hoverStyle = await cdp.send('CSS.getComputedStyleForNode', { nodeId: node.nodeId });
  const darkHover = {
    bg: hoverStyle.computedStyle.find(x => x.name === 'background-color')?.value,
    color: hoverStyle.computedStyle.find(x => x.name === 'color')?.value
  };
  const rgb = (darkHover.bg || '').match(/\d+/g)?.map(Number) || [];
  const darkHoverOk = rgb.length >= 3 && (rgb[0] + rgb[1] + rgb[2]) / 3 < 100;
  check('dark hover stays readable', darkHoverOk, darkHover);
  await d.p.evaluate(() => document.querySelector('#dark-hover-test')?.remove());
  await cdp.detach();
  await d.p.reload({ waitUntil: 'networkidle2' });
  await sleep(300);
  check('theme persists', await d.p.evaluate(() => document.documentElement.getAttribute('data-theme') === 'moye'), null);
  await d.p.click('button[aria-label="切换主题"]');
  await sleep(250);
  await clickText(d.p, 'button.theme-card', '雾白');
  await sleep(200);
  await clickText(d.p, 'button', '完成');
  await sleep(200);
  check('theme restores', await d.p.evaluate(() => document.documentElement.getAttribute('data-theme') === 'fog'), null);

  await d.p.click('button[aria-label="账号菜单"]');
  await sleep(250);
  await d.p.screenshot({ path: OUT + '/desktop-account-menu.png' });
  const menu = await d.p.evaluate(() => {
    const first = document.querySelector('.menu-item');
    return { visible: !!first, text: first ? first.closest('div').innerText : '' };
  });
  check('desktop account menu', menu.visible && menu.text.includes('当前账号') && menu.text.includes('退出登录'), menu);
  await clickText(d.p, 'button', '界面偏好');
  await sleep(250);
  await d.p.screenshot({ path: OUT + '/desktop-prefs.png' });
  const prefs = await d.p.evaluate(() => ({
    rows: document.querySelectorAll('.pref-row').length,
    decor: !!document.querySelector('.desk-decor')
  }));
  check('prefs panel', prefs.rows === 4 && prefs.decor, prefs);
  await d.p.evaluate(() => document.querySelectorAll('.pref-row input')[0]?.click());
  await sleep(120);
  check('decor can be turned off', await d.p.evaluate(() => !document.querySelector('.desk-decor')), null);
  await d.p.evaluate(() => document.querySelectorAll('.pref-row input')[0]?.click());
  await sleep(120);
  await clickText(d.p, 'button', '完成');
  await sleep(200);

  await clickText(d.p, 'button', '上传题目');
  await sleep(300);
  await d.p.screenshot({ path: OUT + '/desktop-upload-modal.png' });
  const modal = await d.p.evaluate(() => ({
    open: document.body.innerText.includes('小灯要怎么帮你？'),
    modes: [...document.querySelectorAll('button')].filter(b => ['经典题', '错题', '批改作业'].includes(b.textContent.trim())).length,
    hasPhoto: document.body.innerText.includes('拍照 / 图片'),
    hasFile: document.body.innerText.includes('选文件'),
    drop: !!document.querySelector('.upload-drop')
  }));
  check('desktop upload modal', modal.open && modal.modes === 3 && modal.hasPhoto && modal.hasFile && modal.drop, modal);
  await d.p.evaluate(() => {
    const b = [...document.querySelectorAll('button')].find(x => x.getAttribute('aria-label') === '关闭');
    if (b) b.click();
  });
  await sleep(200);

  // manage mode
  await clickText(d.p, 'button', '管理');
  await sleep(200);
  const manage = await d.p.evaluate(() => ({
    checkboxes: document.querySelectorAll('article input[type=checkbox]').length,
    label: [...document.querySelectorAll('button')].find(x => ['管理', '完成'].includes(x.textContent.trim()))?.textContent.trim()
  }));
  check('manage mode checkboxes', manage.checkboxes === 5, manage);
  await clickText(d.p, 'article.shell-card', '已知抛物线');
  await sleep(250);
  const manageSel = await d.p.evaluate(() => document.body.innerText.includes('已选 1 道'));
  check('manage card selects instead of opening', manageSel, { manageSel });
  await clickText(d.p, 'button', '完成');
  await sleep(200);
  const manageOff = await d.p.evaluate(() => document.querySelectorAll('article input[type=checkbox]').length);
  check('manage mode off', manageOff === 0, { manageOff });

  // scroll reset + tabs跟着内容滚走
  const cards = await d.p.$$('article.shell-card');
  await cards[0].click();
  await sleep(650);
  const detailHead = await d.p.evaluate(() => {
    const main = document.querySelector('.detail-head-main');
    const side = document.querySelector('.detail-head-side');
    const r = x => x ? x.getBoundingClientRect() : null;
    const m = r(main), sd = r(side);
    const resource = document.querySelector('.detail-head-side .detail-resource-btn');
    const rs = r(resource);
    return {
      mainWidth: m && Math.round(m.width),
      sideOnRight: !!(m && sd && sd.left >= m.right - 4),
      resourcesOnInfoRow: !!(m && rs && Math.abs(rs.top - m.top) < 20),
      visibleSearchNote: document.body.innerText.includes('搜索词：'),
      hasCopy: document.body.innerText.includes('复制纯净题干'),
      resourceBtns: document.querySelectorAll('.detail-head-side .detail-resource-btn').length,
      tabRotate: !!document.querySelector('.detail-tab-rotate'),
      metaSelects: document.querySelectorAll('.detail-head-main select').length,
      editBtn: !!document.querySelector('.detail-head-main .detail-meta-edit'),
      headerH: Math.round(document.querySelector('.detail-head').getBoundingClientRect().height)
    };
  });
  check('detail header one row', detailHead.mainWidth > 300 && detailHead.sideOnRight && detailHead.resourcesOnInfoRow && !detailHead.visibleSearchNote, detailHead);
  check('detail resources in info row, no copy', detailHead.resourceBtns === 2 && !detailHead.hasCopy, detailHead);
  check('rotate sits before view tabs', detailHead.tabRotate, detailHead);
  check('detail metadata not filter-like', detailHead.metaSelects === 0 && detailHead.editBtn, detailHead);
  await d.p.evaluate(() => document.querySelector('.detail-meta-edit')?.click());
  await sleep(150);
  check('detail classification editable', await d.p.evaluate(() => document.querySelectorAll('.detail-head-main select').length === 2), null);
  await d.p.evaluate(() => [...document.querySelectorAll('.detail-meta-edit')].find(b => b.textContent.includes('完成'))?.click());
  await sleep(150);
  // 旋转照片：URL 版本号应变化，图片真正重新加载；转 4 次恢复原方向
  const imgBefore = await d.p.evaluate(() => document.querySelector('.detail-sheet img')?.getAttribute('src') || '');
  await d.p.click('.detail-tab-rotate');
  await sleep(900);
  const imgAfter = await d.p.evaluate(() => document.querySelector('.detail-sheet img')?.getAttribute('src') || '');
  check('image rotation updates media', imgBefore && imgAfter !== imgBefore && /[?&]v=1\b/.test(imgAfter), { imgBefore, imgAfter });
  for (let i = 0; i < 3; i++) {
    await d.p.click('.detail-tab-rotate');
    await sleep(800);
  }
  await d.p.evaluate(() => { document.querySelector('[data-detail-scroll]').scrollTop = 500; });
  await cards[1].click();
  await sleep(500);
  const reset = await d.p.evaluate(() => document.querySelector('[data-detail-scroll]').scrollTop);
  check('detail scroll reset', reset === 0, { reset });

  // 原图/纯净题：滑块对比 + 放大/缩放
  await cards[0].click();
  await sleep(500);
  const hasCompare = await d.p.evaluate(() => !!document.querySelector('.compare-toggle'));
  check('compare toggle available', hasCompare, null);
  if (hasCompare) {
    await clickText(d.p, 'button', '滑块对比');
    await sleep(250);
    check('compare slider renders', await d.p.evaluate(() => !!document.querySelector('.compare-stage')), null);
    await d.p.screenshot({ path: OUT + '/desktop-compare.png' });
    await d.p.evaluate(() => document.querySelector('.compare-stage > img')?.click());
    await sleep(300);
    check('image zoom opens', await d.p.evaluate(() => !!document.querySelector('.zoom-stage')), null);
    await d.p.evaluate(() => [...document.querySelectorAll('.zoom-toolbar button')].find(b => b.textContent.trim() === '＋')?.click());
    await sleep(120);
    const zoomed = await d.p.evaluate(() => document.querySelector('.zoom-stage img')?.style.transform || '');
    check('image zoom scales', /scale\(2\.5\)|scale\(2\.0\)|scale\(1\.5\)/.test(zoomed), zoomed);
    await d.p.evaluate(() => [...document.querySelectorAll('.zoom-toolbar button')].find(b => b.textContent.trim() === '关闭')?.click());
    await sleep(150);
    check('image zoom closes', await d.p.evaluate(() => !document.querySelector('.zoom-stage')), null);
    await clickText(d.p, 'button', '并排看');
    await sleep(100);
  }

  await d.p.setViewport({ width: 1366, height: 600 });
  await d.p.reload({ waitUntil: 'networkidle2' });
  await sleep(500);
  const cards2 = await d.p.$$('article.shell-card');
  await cards2[0].click();
  await sleep(500);
  await d.p.evaluate(() => { document.querySelector('[data-detail-scroll]').scrollTop = 5000; });
  await sleep(300);
  const tabScroll = await d.p.evaluate(() => {
    const sc = document.querySelector('[data-detail-scroll]');
    const tab = document.querySelector('.detail-tabbar');
    return { scrollTop: sc.scrollTop, delta: tab ? Math.round(tab.getBoundingClientRect().top - sc.getBoundingClientRect().top) : null };
  });
  check('detail tabs scroll away', tabScroll.delta !== null && tabScroll.delta < -20, tabScroll);
  await d.p.screenshot({ path: OUT + '/desktop-detail-scrolled.png' });
  check('desktop no console errors', d.errors.length === 0, d.errors);
  await d.p.close();

  // ================= mobile =================
  const m = await openPage(browser, cookie, 390, 844, 'zh-CN');
  await m.p.screenshot({ path: OUT + '/mobile-390.png' });
  const mobile = await m.p.evaluate(() => {
    const h1 = document.querySelector('header h1');
    const card = document.querySelector('article.shell-card');
    const filters = [...document.querySelectorAll('button[data-kind]')];
    return {
      h1: h1 && h1.textContent.trim(),
      h1Width: h1 && Math.round(h1.getBoundingClientRect().width),
      firstCardTop: card && Math.round(card.getBoundingClientRect().top),
      filterHeights: filters.map(x => Math.round(x.getBoundingClientRect().height)),
      filterWidths: filters.map(x => Math.round(x.getBoundingClientRect().width)),
      overflowX: document.documentElement.scrollWidth > innerWidth,
      fab: !!document.querySelector('button[aria-label="上传题目"]'),
      nav: [...document.querySelectorAll('.bottom-nav button')].map(x => x.innerText.replace(/\s+/g, ' ').trim()),
      navActive: document.querySelector('.bottom-nav button.on')?.innerText.trim(),
      headerH: Math.round(document.querySelector('.desk-header').getBoundingClientRect().height),
      redundant: !!document.querySelector('.desk-greeting, .app-kind')
    };
  });
  check('mobile header full', mobile.h1 === '我的AI学习助手' && mobile.h1Width > 70, mobile);
  check('mobile header compact', mobile.headerH < 120 && !mobile.redundant, mobile);
  check('mobile list above 520', mobile.firstCardTop < 520, mobile);
  check('mobile filters >= 42', mobile.filterHeights.every(h => h >= 42), mobile);
  check('mobile no horizontal overflow', !mobile.overflowX, mobile);
  check('mobile upload FAB', mobile.fab, mobile);
  check('mobile bottom nav', mobile.nav.length === 5 && mobile.nav.includes('问 AI') && mobile.nav.includes('我的'), mobile);

  await m.p.click('button[aria-label="账号菜单"]');
  await sleep(250);
  await m.p.screenshot({ path: OUT + '/mobile-account-menu.png' });
  const mMenu = await m.p.evaluate(() => ({
    visible: !!document.querySelector('.menu-item'),
    text: document.querySelector('.menu-item')?.closest('div')?.innerText.slice(0, 180)
  }));
  check('mobile account menu', mMenu.visible && mMenu.text.includes('退出登录'), mMenu);
  const menuTopClear = await m.p.evaluate(() => {
    const menu = document.querySelector('.desk-menu');
    if (!menu) return false;
    const r = menu.getBoundingClientRect();
    const hit = document.elementFromPoint(r.left + 12, r.top + 12);
    return !!(hit && hit.closest('.desk-menu'));
  });
  check('account menu above subject tabs', menuTopClear, null);
  await m.p.evaluate(() => document.querySelector('.fixed.inset-0.z-40')?.click());
  await sleep(200);

  await m.p.click('button[aria-label="我的账号"]');
  await sleep(250);
  check('mobile nav opens account', await m.p.evaluate(() => !!document.querySelector('.menu-item')), null);
  await m.p.evaluate(() => document.querySelector('.fixed.inset-0.z-40')?.click());
  await sleep(200);
  await m.p.click('button[aria-label="问 AI"]');
  await sleep(350);
  check('mobile nav opens companion', await m.p.evaluate(() => document.body.innerText.includes('问小灯学习问题')), null);
  await clickText(m.p, 'button', '返回');
  await sleep(250);
  check('mobile nav returns', await m.p.evaluate(() => !!document.querySelector('.bottom-nav')), null);
  check('no exit toast after UI close', await m.p.evaluate(() => !document.body.innerText.includes('再滑一次退出')), null);

  await m.p.click('.mobile-search-btn');
  await sleep(250);
  const searchSheet = await m.p.evaluate(() => ({
    open: !!document.querySelector('.mobile-search-sheet'),
    focused: document.activeElement === document.querySelector('.mobile-search-sheet input')
  }));
  check('mobile search popup opens', searchSheet.open && searchSheet.focused, searchSheet);
  await m.p.screenshot({ path: OUT + '/mobile-search.png' });
  await m.p.evaluate(() => [...document.querySelectorAll('.mobile-search-sheet button')].find(b => b.innerText.includes('完成'))?.click());
  await sleep(200);

  await m.p.evaluate(() => document.querySelector('.bottom-nav .nav-upload')?.click());
  await sleep(650);
  await m.p.screenshot({ path: OUT + '/mobile-upload-modal.png' });
  const mModal = await m.p.evaluate(() => ({
    open: document.body.innerText.includes('小灯要怎么帮你？'),
    overflowY: (() => { const el = [...document.querySelectorAll('.overflow-y-auto')].find(x => x.textContent.includes('这次上传')); return el ? getComputedStyle(el).overflowY : null; })()
  }));
  check('mobile upload modal', mModal.open, mModal);
  await m.p.evaluate(() => [...document.querySelectorAll('button')].find(x => x.getAttribute('aria-label') === '关闭')?.click());
  await sleep(200);

  const mCards = await m.p.$$('article.shell-card');
  await mCards[0].click();
  await sleep(650);
  await m.p.screenshot({ path: OUT + '/mobile-detail.png' });
  const mDetail = await m.p.evaluate(() => {
    const sc = document.querySelector('[data-detail-scroll]');
    const tab = document.querySelector('.detail-tabbar');
    return {
      scrollTop: sc.scrollTop,
      overflowX: document.documentElement.scrollWidth > innerWidth,
      tabs: tab ? tab.innerText.replace(/\s+/g, ' ').trim() : '',
      tabOverflow: tab ? tab.scrollWidth > tab.clientWidth + 1 : null,
      hasBack: document.body.innerText.includes('返回')
    };
  });
  check('mobile detail top', mDetail.scrollTop === 0 && mDetail.hasBack, mDetail);
  check('mobile detail no overflow', !mDetail.overflowX, mDetail);
  check('mobile detail tab labels fit', mDetail.tabs.includes('对照') && mDetail.tabs.includes('纯净题') && !mDetail.tabOverflow, mDetail);
  check('mobile no console errors', m.errors.length === 0, m.errors);
  await m.p.close();

  // ================= narrow =================
  for (const w of [360, 320]) {
    const n = await openPage(browser, cookie, w, 760, 'zh-CN');
    const r = await n.p.evaluate(() => ({
      overflowX: document.documentElement.scrollWidth > innerWidth,
      h1Width: Math.round(document.querySelector('header h1').getBoundingClientRect().width),
      filterWidths: [...document.querySelectorAll('button[data-kind]')].map(x => Math.round(x.getBoundingClientRect().width)),
      firstCardTop: Math.round(document.querySelector('article.shell-card').getBoundingClientRect().top)
    }));
    check('width ' + w + ' no overflow', !r.overflowX, r);
    await n.p.screenshot({ path: OUT + `/mobile-${w}.png` });
    await n.p.close();
  }

  // ================= English =================
  const e = await openPage(browser, cookie, 390, 844, 'en-US');
  await e.p.screenshot({ path: OUT + '/mobile-en.png' });
  const en = await e.p.evaluate(() => ({
    h1: document.querySelector('header h1')?.textContent.trim(),
    upload: [...document.querySelectorAll('button')].some(b => (b.textContent || '').includes('Upload questions')),
    ask: [...document.querySelectorAll('button')].some(b => (b.textContent || '').includes('Ask AI')),
    manage: [...document.querySelectorAll('button')].some(b => (b.textContent || '').trim() === 'Manage'),
    filters: [...document.querySelectorAll('button[data-kind]')].map(x => x.textContent.replace(/\s+/g, ' ').trim()),
    headerText: document.querySelector('header')?.innerText.replace(/\s+/g, ' ').trim(),
    overflowX: document.documentElement.scrollWidth > innerWidth
  }));
  check('English header', en.h1 === 'My AI Study Helper', en);
  check('English actions', en.upload && en.ask && en.manage, en);
  check('English filters', en.filters.includes('Graded2') && en.filters.includes('Classic1'), en);
  check('English no overflow', !en.overflowX, en);
  check('English header localized', !/[\u3400-\u9fff]/.test(en.headerText || ''), en);
  const enDesk = await openPage(browser, cookie, 1366, 850, 'en-US');
  const enDeskText = await enDesk.p.evaluate(() => [
    ...document.querySelectorAll('.dash-stat span, .week-goal > span:first-child, .dash-continue-go, .badge-chip')
  ].map(x => x.innerText.replace(/\s+/g, ' ').trim()).join(' | '));
  check('English dashboard labels localized', !/[\u3400-\u9fff]/.test(enDeskText), enDeskText);
  await enDesk.p.close();
  await e.p.click('button[aria-label="Account menu"]');
  await sleep(250);
  const enMenu = await e.p.evaluate(() => document.querySelector('.menu-item')?.closest('div')?.innerText || '');
  check('English menu quota', /Questions \d+ · Chats \d+ · Animations \d+/.test(enMenu), enMenu);
  await e.p.screenshot({ path: OUT + '/mobile-en-menu.png' });
  await e.p.close();

  // ================= 拖拽上传（新交互） =================
  const u = await openPage(browser, cookie, 1366, 850, 'zh-CN');
  await clickText(u.p, 'button', '上传题目');
  await sleep(450);
  const dropEvent = await u.p.evaluate(async () => {
    const c = document.createElement('canvas'); c.width = 320; c.height = 200;
    const ctx = c.getContext('2d'); ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, 320, 200);
    ctx.fillStyle = '#246'; ctx.font = '20px sans-serif'; ctx.fillText('drop test', 30, 80);
    const blob = await new Promise(r => c.toBlob(r, 'image/png'));
    const file = new File([blob], 'design-test.png', { type: 'image/png' });
    const dt = new DataTransfer(); dt.items.add(file);
    const el = document.querySelector('.upload-drop');
    let seen = 0;
    el.addEventListener('drop', ev => { seen = (ev.dataTransfer && ev.dataTransfer.files || []).length; }, { once: true });
    el.dispatchEvent(new DragEvent('drop', { bubbles: true, cancelable: true, dataTransfer: dt }));
    return { seen, dtFiles: dt.files.length, sheet: !!document.querySelector('.upload-sheet') };
  });
  let drop = { preview: false, uploading: false };
  for (let i = 0; i < 10; i++) {
    await sleep(150);
    drop = await u.p.evaluate(() => ({
      preview: !!document.querySelector('.upload-preview-item'),
      uploading: !!document.querySelector('.upload-progress')
    }));
    if (drop.preview || drop.uploading) break;
  }
  check('upload drop shows preview', drop.preview, { ...drop, ...dropEvent });
  await u.p.screenshot({ path: OUT + '/desktop-upload-progress.png' });
  await sleep(1200);
  check('upload drop starts processing', await u.p.evaluate(() => !document.querySelector('.upload-sheet') || !!document.querySelector('.upload-progress')), null);
  await u.p.close();

  // ================= login page =================
  const l = await browser.newPage();
  const lerrs = [];
  l.on('pageerror', x => lerrs.push(x.message));
  await l.setViewport({ width: 390, height: 844 });
  await l.goto(BASE + '/login?lang=zh-CN', { waitUntil: 'networkidle2' });
  await sleep(300);
  await l.screenshot({ path: OUT + '/login-mobile.png' });
  await l.type('#p', 'secret123');
  await l.click('#pw-toggle');
  const reveal = await l.evaluate(() => ({
    type: document.querySelector('#p').type,
    value: document.querySelector('#p').value,
    label: document.querySelector('#pw-toggle').textContent.trim()
  }));
  check('login password reveal', reveal.type === 'text' && reveal.value === 'secret123' && reveal.label === '隐藏', reveal);
  await l.click('#pw-toggle');
  const hide = await l.evaluate(() => ({ type: document.querySelector('#p').type, label: document.querySelector('#pw-toggle').textContent.trim() }));
  check('login password hide', hide.type === 'password' && hide.label === '显示', hide);
  const forgot = await l.evaluate(() => {
    const r = document.querySelector('#reset-link');
    r.style.display = '';
    const p = document.querySelector('#p');
    const f = document.querySelector('#forgot');
    const btn = document.querySelector('#b');
    return {
      below: f.getBoundingClientRect().top > p.getBoundingClientRect().bottom,
      aboveButton: f.getBoundingClientRect().top < btn.getBoundingClientRect().top,
      ctaCount: document.querySelectorAll('.promo-slide.on .promo-cta').length
    };
  });
  check('login forgot placement', forgot.below && forgot.aboveButton, forgot);
  check('login promo not duplicated', forgot.ctaCount === 1, forgot);
  check('login no console errors', lerrs.length === 0, lerrs);
  await l.close();

  await browser.close();
  fs.writeFileSync(OUT + '/test-report.json', JSON.stringify(results, null, 2));
  console.log(JSON.stringify({ ok: true, tests: results.length, results }, null, 2));
})().catch(async e => {
  console.error(e.stack || e);
  try { fs.writeFileSync(OUT + '/test-report.json', JSON.stringify({ ok: false, error: e.message, results }, null, 2)); } catch (_) {}
  process.exit(1);
});
