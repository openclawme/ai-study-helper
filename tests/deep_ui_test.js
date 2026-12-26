/*
 * 无头浏览器深度回归：
 *  - 真实登录表单 → 首页/PWA
 *  - 搜索、科目/题型筛选、排序、今日复习
 *  - 浏览器完整上传流程 → 列表更新 → 详情 → AI 对话（mock SSE）
 *  - 导出弹窗、回收站恢复/彻底删除
 *  - 账号菜单 / 修改密码弹窗 / 退出登录
 *  - 移动端原生 Store 付费墙响应式（mock window.__gclNativeStore）
 *  - 管理后台浏览器登录与退出
 *  - 可见控件可访问名称 / 表单标签 / 重复 id 扫描
 * 前提：隔离测试服务已在 8011 运行，并执行 seed_ui_user.py。
 */
const puppeteer = require('puppeteer-core');
const fs = require('fs');
const path = require('path');
const CHROME = process.env.CHROME_PATH || '/usr/bin/chromium';
const BASE = process.env.GCL_TEST_BASE || 'http://127.0.0.1:8011';
const OUT = process.env.GCL_TEST_OUT || path.join(__dirname, '.artifacts');
const USER = process.env.GCL_TEST_USER || 'uitest';
const PASS = process.env.GCL_TEST_PASS || 'TestPass123!';
const ADMIN_PASS = process.env.GCL_TEST_ADMIN_PASS || 'AdminTest-2026!';
const DEEP_OUT = path.join(OUT, 'deep');
fs.mkdirSync(DEEP_OUT, { recursive: true });

const sleep = ms => new Promise(r => setTimeout(r, ms));
const results = [];
function check(name, ok, detail) {
  results.push({ name, ok: !!ok, detail });
  if (!ok) throw new Error('FAIL ' + name + ': ' + JSON.stringify(detail));
  console.log('ok ' + name);
}
async function waitFor(fn, timeout = 12000, interval = 150) {
  const end = Date.now() + timeout;
  while (Date.now() < end) {
    try { if (await fn()) return true; } catch (e) {}
    await sleep(interval);
  }
  return false;
}
async function clickText(p, sel, text) {
  const ok = await p.evaluate((s, t) => {
    const el = [...document.querySelectorAll(s)].find(x => (x.textContent || '').includes(t));
    if (!el) return false;
    el.click(); return true;
  }, sel, text);
  if (!ok) throw new Error('clickText not found: ' + text);
}
function getProxyFields(p, fields) {
  return p.evaluate((names) => {
    const q = document.querySelector('#app')?.__vue_app__?._container?._vnode?.component?.proxy;
    if (!q) return null;
    const out = {};
    for (const k of names) {
      const v = q[k];
      try {
        out[k] = (v && typeof v === 'object') ? JSON.parse(JSON.stringify(v)) : v;
      } catch (e) { out[k] = null; }
    }
    return out;
  }, fields);
}
async function cardTexts(p) {
  return p.evaluate(() => [...document.querySelectorAll('article.shell-card')]
    .map(el => (el.innerText || '').replace(/\s+/g, ' ').trim()));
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

(async () => {
  const browser = await puppeteer.launch({
    executablePath: CHROME, args: ['--no-sandbox', '--disable-dev-shm-usage', '--accept-lang=zh-CN']
  });
  const allErrors = [];
  function watch(p, label) {
    p.on('pageerror', e => allErrors.push(label + ' pageerror: ' + e.message));
    p.on('console', m => {
      if (m.type() !== 'error' || /favicon/.test(m.text())) return;
      // 管理后台未登录时按设计探测 /api/admin/overview 并返回 404（不暴露后台是否存在）
      if (label === 'admin' && /Failed to load resource.*404/.test(m.text())) return;
      allErrors.push(label + ' console: ' + m.text());
    });
    p.on('dialog', async d => { try { await d.accept(); } catch (e) {} });
  }

  // ================= 1) 桌面端：真实表单登录 + 搜索/筛选/排序 =================
  const p = await browser.newPage();
  await p.setViewport({ width: 1366, height: 850 });
  watch(p, 'desktop');
  await p.setCookie({ name: 'gcl_lang', value: 'zh-CN', domain: '127.0.0.1', path: '/' });
  await p.goto(BASE + '/login?lang=zh-CN', { waitUntil: 'networkidle2' });
  await sleep(250);
  await p.type('#u', USER);
  await p.type('#p', PASS);
  await p.click('#b');
  const entered = await waitFor(async () => await p.evaluate(() =>
    location.pathname === '/' && !!document.querySelector('header h1')
  ), 10000);
  check('UI login form enters app', entered, await p.evaluate(() => location.href));
  await p.waitForSelector('article.shell-card', { timeout: 10000 });
  await sleep(450);
  const initial = await p.evaluate(() => ({
    title: document.querySelector('header h1')?.innerText.trim(),
    cards: document.querySelectorAll('article.shell-card').length,
    overflowX: document.documentElement.scrollWidth > innerWidth,
    lang: document.documentElement.lang || ''
  }));
  check('desktop home renders', initial.title === '我的AI错题本' && initial.cards === 5 && !initial.overflowX, initial);

  // PWA manifest + service worker
  const pwa = await p.evaluate(async () => {
    const href = document.querySelector('link[rel="manifest"]')?.href || '';
    let manifestOk = false, icons = 0, startUrl = '';
    try {
      const r = await fetch(href, { cache: 'no-store' });
      manifestOk = r.ok;
      const m = await r.json();
      icons = (m.icons || []).length;
      startUrl = m.start_url || '';
    } catch (e) {}
    let swOk = false;
    try {
      const reg = await navigator.serviceWorker.getRegistration();
      swOk = !!reg;
    } catch (e) {}
    return { href, manifestOk, icons, startUrl, swOk };
  });
  check('PWA manifest and service worker registered',
        pwa.manifestOk && pwa.icons >= 2 && pwa.swOk, pwa);

  // 搜索
  await p.type('.desk-search', '抛物线');
  const searched = await waitFor(async () => (await cardTexts(p)).length === 1, 4000);
  const searchTexts = await cardTexts(p);
  check('search filters cards', searched && searchTexts[0].includes('抛物线'), searchTexts);
  await p.evaluate(() => {
    const el = document.querySelector('.desk-search');
    el.value = ''; el.dispatchEvent(new Event('input', { bubbles: true }));
  });
  const cleared = await waitFor(async () => (await cardTexts(p)).length === 5, 4000);
  check('clearing search restores list', cleared, await cardTexts(p));

  // 科目筛选
  await clickText(p, '.subject-tabs .chip', '数学');
  const mathFiltered = await waitFor(async () => (await cardTexts(p)).length === 2, 4000);
  const mathTexts = await cardTexts(p);
  check('subject filter shows only math',
        mathFiltered && mathTexts.every(x => !x.includes('文言文')), mathTexts);
  await clickText(p, '.subject-tabs .chip', '全部');
  await waitFor(async () => (await cardTexts(p)).length === 5, 4000);

  // 题型筛选：经典题（非批改）与批改单独成桶
  await p.click('button[data-kind="classic"]');
  const classicFiltered = await waitFor(async () => (await cardTexts(p)).length === 1, 4000);
  const classicTexts = await cardTexts(p);
  check('kind filter shows classic questions',
        classicFiltered && classicTexts[0].includes('几何证明'), classicTexts);
  await p.click('button[data-kind="graded"]');
  const gradedFiltered = await waitFor(async () => (await cardTexts(p)).length === 2, 4000);
  const gradedTexts = await cardTexts(p);
  check('kind filter shows graded questions separately',
        gradedFiltered && gradedTexts.every(x => !x.includes('抛物线')), gradedTexts);
  await p.click('button[data-kind=""]');
  await waitFor(async () => (await cardTexts(p)).length === 5, 4000);

  // 排序
  await p.select('.desk-select', 'time_asc');
  const sortedAsc = await waitFor(async () => {
    const t = await cardTexts(p);
    return t.length === 5 && t[0].includes('电路分析');
  }, 4000);
  check('sort oldest first', sortedAsc, (await cardTexts(p))[0]);
  await p.select('.desk-select', 'time_desc');
  const sortedDesc = await waitFor(async () => {
    const t = await cardTexts(p);
    return t.length === 5 && t[0].includes('抛物线');
  }, 4000);
  check('sort newest first', sortedDesc, (await cardTexts(p))[0]);

  // 今日复习筛选
  await clickText(p, 'button', '今天该复习');
  const dueOn = await waitFor(async () => {
    const s = await getProxyFields(p, ['dueOnly', 'dueCount']);
    const c = (await cardTexts(p)).length;
    return s && s.dueOnly === true && c === Number(s.dueCount || 0);
  }, 4000);
  check('due-only filter toggles on', dueOn, await getProxyFields(p, ['dueOnly', 'dueCount']));
  await clickText(p, 'button', '正在看：今天该复习');
  const dueOff = await waitFor(async () => {
    const s = await getProxyFields(p, ['dueOnly']);
    return s && s.dueOnly === false && (await cardTexts(p)).length === 5;
  }, 4000);
  check('due-only filter toggles off', dueOff, await getProxyFields(p, ['dueOnly']));

  // 导出 PDF 弹窗
  await clickText(p, 'button', '导出 PDF');
  const exportOpen = await waitFor(async () => await p.evaluate(() =>
    !!document.querySelector('#export-dialog-title')), 3000);
  const exportInfo = await p.evaluate(() => {
    const dlg = document.querySelector('#export-dialog-title')?.closest('[role="dialog"]');
    return {
      open: !!dlg,
      text: dlg ? dlg.innerText : '',
      radios: dlg ? dlg.querySelectorAll('input[type=radio]').length : 0,
      overflow: document.documentElement.scrollWidth > innerWidth
    };
  });
  check('export PDF dialog opens with options',
        exportOpen && exportInfo.radios >= 5 && exportInfo.text.includes('导出范围') && !exportInfo.overflow,
        exportInfo);
  await p.evaluate(() => {
    const dlg = document.querySelector('#export-dialog-title')?.closest('[role="dialog"]');
    const b = dlg && [...dlg.querySelectorAll('button')].find(x => x.getAttribute('aria-label') === '关闭');
    if (b) b.click();
  });
  await waitFor(async () => await p.evaluate(() => !document.querySelector('#export-dialog-title')), 3000);

  // ================= 2) 真实上传 → 列表 → 详情 → AI 对话 =================
  await clickText(p, 'button', '上传题目');
  await p.waitForSelector('.upload-sheet', { timeout: 4000 });
  await sleep(250);
  const imageInput = await p.$('input[type=file][accept="image/*"]');
  check('upload file input exists', !!imageInput, null);
  await imageInput.uploadFile(path.join(OUT, 'static', 'origin', 'uitest_orig.jpg'));
  const previewShown = await waitFor(async () => await p.evaluate(() =>
    !!document.querySelector('.upload-preview-item')), 5000);
  check('upload preview appears', previewShown, null);
  await p.evaluate(() => [...document.querySelectorAll('.upload-sheet button')]
    .find(b => (b.textContent || '').includes('上传 1 张图片'))?.click());
  const uploaded = await waitFor(async () => {
    const s = await getProxyFields(p, ['bgJobs']);
    const cards = await cardTexts(p);
    return cards.length === 6 && cards.some(x => x.includes('测试题干'))
      && s && (!s.bgJobs || s.bgJobs.length === 0);
  }, 20000);
  const afterUpload = await cardTexts(p);
  check('browser upload completes and adds card',
        uploaded && afterUpload.some(x => x.includes('测试题干')), afterUpload);
  await p.screenshot({ path: path.join(DEEP_OUT, 'desktop-after-upload.png') });

  // 顶部手动刷新按钮：服务端改动后点击应拉回最新数据
  const syncResult = await p.evaluate(async () => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    const it = (q.items || []).find(x => ((x.title || '') + (x.clean_text || '')).includes('测试题干'));
    if (!it) return { ok: false, reason: 'uploaded item missing' };
    const r = await fetch('/api/mistakes/' + it.id, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ subject: '物理' })
    });
    return { ok: r.ok, status: r.status, id: it.id };
  });
  check('server-side change prepared for sync', syncResult.ok, syncResult);
  const staleBeforeSync = await cardTexts(p);
  const syncBtnVisible = await p.evaluate(() => {
    const b = document.querySelector('button[aria-label="刷新同步数据"]');
    if (!b) return false;
    const r = b.getBoundingClientRect();
    return r.width >= 30 && r.height >= 30;
  });
  await p.click('button[aria-label="刷新同步数据"]');
  const synced = await waitFor(async () => {
    const s = await getProxyFields(p, ['syncing', 'toast']);
    const cards = await cardTexts(p);
    return syncBtnVisible && s && s.syncing === false
      && (s.toast || '').includes('已从服务器同步最新数据')
      && cards.some(x => x.includes('测试题干') && x.includes('物理'));
  }, 8000);
  check('top refresh button pulls latest server data',
        syncBtnVisible && synced && !staleBeforeSync.some(x => x.includes('测试题干') && x.includes('物理')),
        { syncBtnVisible, syncResult, before: staleBeforeSync, after: await cardTexts(p) });

  // 打开新题详情
  await p.evaluate(() => {
    const card = [...document.querySelectorAll('article.shell-card')]
      .find(c => (c.innerText || '').includes('测试题干'));
    if (card) card.click();
  });
  const detailOpen = await waitFor(async () => await p.evaluate(() =>
    !!document.querySelector('.detail-head-main')), 8000);
  check('uploaded card opens detail', detailOpen, null);

  // 导出当前讲解弹窗
  await clickText(p, 'button', '导出讲解');
  const explainOpen = await waitFor(async () => await p.evaluate(() =>
    !!document.querySelector('#explain-dialog-title')), 4000);
  const explainInfo = await p.evaluate(() => {
    const t = document.querySelector('#explain-dialog-title')?.closest('.shell-card, [role="dialog"], div');
    return {
      open: !!document.querySelector('#explain-dialog-title'),
      text: document.body.innerText.includes('导出当前题目与讲解')
        && document.body.innerText.includes('直接打印')
    };
  });
  check('explain export dialog opens', explainOpen && explainInfo.text, explainInfo);
  await p.evaluate(() => {
    const h = document.querySelector('#explain-dialog-title');
    const root = h && h.closest('div.fixed, div');
    const b = root && [...root.querySelectorAll('button')].find(x => x.getAttribute('aria-label') === '关闭');
    if (b) b.click();
  });
  await waitFor(async () => await p.evaluate(() => !document.querySelector('#explain-dialog-title')), 3000);

  // AI 对话（mock SSE）
  const ta = await p.$('textarea[placeholder^="问点什么"]');
  check('chat input available after selecting question', !!ta, null);
  if (ta) {
    await ta.click();
    await ta.type('这道题怎么入手？');
    await p.keyboard.press('Enter');
    const chatOk = await waitFor(async () => {
      const s = await getProxyFields(p, ['chatMsgs', 'chatSending']);
      return s && !s.chatSending && Array.isArray(s.chatMsgs)
        && s.chatMsgs.some(m => m.role === 'assistant' && (m.content || '').includes('测试讲解'))
        && s.chatMsgs.some(m => m.role === 'user' && (m.content || '').includes('这道题怎么入手'));
    }, 15000);
    check('AI chat streams mock reply', chatOk, await getProxyFields(p, ['chatMsgs', 'chatSending']));
  }
  await p.screenshot({ path: path.join(DEEP_OUT, 'desktop-detail-chat.png') });

  // ================= 3) 回收站：删除 → 恢复 → 再删除 → 彻底删除 =================
  await clickText(p, '.detail-head-side button', '删除');
  const deleted1 = await waitFor(async () => (await cardTexts(p)).length === 5, 6000);
  check('delete moves question to trash', deleted1, await cardTexts(p));
  await clickText(p, 'button', '回收站');
  const trashOpen = await waitFor(async () => await p.evaluate(() => {
    const modal = [...document.querySelectorAll('div.fixed')]
      .find(x => (x.innerText || '').includes('删除的题在这里保留'));
    return !!(modal && modal.innerText.includes('测试题干'));
  }), 6000);
  check('trash lists deleted question', trashOpen, null);
  await p.evaluate(() => {
    const rows = [...document.querySelectorAll('.fixed button')];
    for (const row of document.querySelectorAll('div.flex.items-center')) {
      if ((row.innerText || '').includes('测试题干')) {
        const b = [...row.querySelectorAll('button')].find(x => (x.textContent || '').includes('恢复'));
        if (b) { b.click(); return; }
      }
    }
  });
  const restored = await waitFor(async () => {
    const cards = await cardTexts(p);
    return cards.length === 6 && cards.some(x => x.includes('测试题干'));
  }, 6000);
  check('restore returns question to library', restored, await cardTexts(p));
  await p.evaluate(() => {
    const a = [...document.querySelectorAll('button')].find(b => b.textContent.trim() === '关闭');
    if (a) a.click();
  });
  await sleep(250);

  // 再删并彻底删除
  await p.evaluate(() => {
    const card = [...document.querySelectorAll('article.shell-card')]
      .find(c => (c.innerText || '').includes('测试题干'));
    if (card) card.click();
  });
  await waitFor(async () => await p.evaluate(() => !!document.querySelector('.detail-head-main')), 6000);
  await clickText(p, '.detail-head-side button', '删除');
  await waitFor(async () => (await cardTexts(p)).length === 5, 6000);
  await clickText(p, 'button', '回收站');
  await waitFor(async () => await p.evaluate(() => document.body.innerText.includes('测试题干')), 4000);
  await p.evaluate(() => {
    for (const row of document.querySelectorAll('div.flex.items-center')) {
      if ((row.innerText || '').includes('测试题干')) {
        const b = [...row.querySelectorAll('button')].find(x => (x.textContent || '').includes('彻底删除'));
        if (b) { b.click(); return; }
      }
    }
  });
  const purged = await waitFor(async () => {
    const cards = await cardTexts(p);
    const proxy = await getProxyFields(p, ['trashItems']);
    return cards.length === 5 && !cards.some(x => x.includes('测试题干'))
      && proxy && Array.isArray(proxy.trashItems)
      && !proxy.trashItems.some(x => (x.title || '').includes('测试题干'));
  }, 6000);
  check('purge permanently removes question', purged, await getProxyFields(p, ['trashItems']));
  await p.evaluate(() => {
    const modal = [...document.querySelectorAll('div.fixed')].find(x => (x.innerText || '').includes('回收站'));
    const b = modal && [...modal.querySelectorAll('button')].find(x => x.textContent.trim() === '关闭');
    if (b) b.click();
  });
  await sleep(200);

  // ================= 4) 可访问性 / 可用性扫描 =================
  const a11y = await p.evaluate(() => {
    const visible = el => {
      const r = el.getBoundingClientRect();
      const cs = getComputedStyle(el);
      return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && cs.display !== 'none';
    };
    const buttons = [...document.querySelectorAll('button')].filter(visible);
    const unnamed = buttons.filter(b =>
      !(b.getAttribute('aria-label') || b.getAttribute('title') || (b.innerText || '').trim()))
      .map(b => b.outerHTML.slice(0, 140));
    const inputs = [...document.querySelectorAll('input:not([type=hidden]),textarea,select')].filter(visible);
    const badInputs = inputs.filter(el => {
      if (el.getAttribute('aria-label') || el.getAttribute('aria-labelledby') ||
          el.getAttribute('title') || el.getAttribute('placeholder')) return false;
      if (el.id && document.querySelector('label[for="' + el.id + '"]')) return false;
      if (el.closest('label')) return false;
      return true;
    }).map(el => el.outerHTML.slice(0, 140));
    const noAlt = [...document.images].filter(visible).filter(i => !i.hasAttribute('alt'))
      .map(i => i.outerHTML.slice(0, 140));
    const idCounts = {};
    document.querySelectorAll('[id]').forEach(el => { idCounts[el.id] = (idCounts[el.id] || 0) + 1; });
    const dupIds = Object.keys(idCounts).filter(k => idCounts[k] > 1);
    return { buttons: buttons.length, unnamed, inputs: inputs.length, badInputs, noAlt, dupIds,
             viewportMeta: !!document.querySelector('meta[name="viewport"]') };
  });
  check('accessible names and labels on visible controls',
        a11y.unnamed.length === 0 && a11y.badInputs.length === 0 &&
        a11y.noAlt.length === 0 && a11y.dupIds.length === 0 && a11y.viewportMeta, a11y);

  // ================= 5) 账号菜单 / 修改密码弹窗 / 退出登录 =================
  await p.click('button[aria-label="账号菜单"]');
  await waitFor(async () => await p.evaluate(() => !!document.querySelector('.desk-menu')), 3000);
  const menuText = await p.evaluate(() => document.querySelector('.desk-menu')?.innerText || '');
  check('account menu shows key actions',
        ['额度', '绑定手机号', '修改密码', '切换语言', '主题', '导出我的数据', '退出登录']
          .every(x => menuText.includes(x)), menuText.slice(0, 240));
  await clickText(p, '.menu-item', '修改密码');
  const pwOpen = await waitFor(async () => await p.evaluate(() =>
    document.body.innerText.includes('当前密码') && document.body.innerText.includes('新密码（至少 10 位）')), 3000);
  check('change password modal opens', pwOpen, null);
  await p.screenshot({ path: path.join(DEEP_OUT, 'desktop-password-modal.png') });
  await p.evaluate(() => {
    const h = [...document.querySelectorAll('h3')].find(x => x.textContent.includes('修改密码'));
    const btn = h && h.closest('div')?.parentElement?.querySelector('button[aria-label="关闭"]');
    if (btn) btn.click();
  });
  await sleep(200);
  // logout through UI (dialog auto-accepted)
  await p.click('button[aria-label="账号菜单"]');
  await waitFor(async () => await p.evaluate(() => !!document.querySelector('.desk-menu')), 3000);
  await clickText(p, '.menu-item', '退出登录');
  const loggedOut = await waitFor(async () => await p.evaluate(() =>
    location.pathname === '/login' && !!document.querySelector('#guest-btn')), 6000);
  check('logout returns to login page', loggedOut, await p.evaluate(() => location.href));
  const rootProtected = await p.evaluate(async () => {
    const r = await fetch('/', { redirect: 'follow' });
    return r.url.includes('/login');
  });
  check('app requires login after logout', rootProtected, null);

  // ================= 6) 移动端原生付费墙（mock bridge，390 与 320 宽） =================
  const cookie = await loginCookie();
  const m = await browser.newPage();
  await m.setViewport({ width: 390, height: 844 });
  watch(m, 'mobile');
  await m.evaluateOnNewDocument(() => {
    window.__gclNativeStore = {
      version: 1,
      isAvailable: async () => ({
        ok: true, owned: ['gcl_pro_monthly'],
        prices: { gcl_pro_monthly: '¥29.90', gcl_pro_max_monthly: '¥59.90', gcl_boost: '¥12.90' }
      }),
      purchase: async () => ({ ok: false, status: 'AlreadyPurchased', alreadyOwned: true }),
      restore: async () => ({ ok: true, items: [{ itemId: 'gcl_pro_monthly', purchaseToken: 'native-license:gcl_pro_monthly' }] })
    };
  });
  await m.setCookie({ name: cookie.name, value: cookie.value, domain: '127.0.0.1', path: '/' });
  await m.setCookie({ name: 'gcl_lang', value: 'zh-CN', domain: '127.0.0.1', path: '/' });
  await m.goto(BASE + '/', { waitUntil: 'networkidle2' });
  await m.waitForSelector('article.shell-card', { timeout: 10000 });
  await sleep(400);
  await m.click('button[aria-label="账号菜单"]');
  await sleep(250);
  await clickText(m, '.menu-item', '额度');
  const payOpen = await waitFor(async () => {
    const s = await getProxyFields(m, ['payOpen', 'storeNative', 'storeAvailable', 'storeOwned']);
    return s && s.payOpen && s.storeNative && s.storeAvailable
      && Array.isArray(s.storeOwned) && s.storeOwned.includes('gcl_pro_monthly');
  }, 8000);
  check('mobile paywall loads native store products', payOpen, await getProxyFields(m, ['payOpen','storeNative','storeAvailable','storeOwned']));
  const pay390 = await m.evaluate(() => {
    const buttons = [...document.querySelectorAll('button')].filter(b => (b.textContent || '').includes('已拥有 · 同步权益'));
    const dlg = buttons[0]?.closest('.fixed') || document.querySelector('.fixed.inset-0.z-\\[70\\]');
    const r = dlg ? dlg.querySelector('div')?.getBoundingClientRect() : null;
    return {
      width: innerWidth,
      overflowX: document.documentElement.scrollWidth > innerWidth,
      ownedButtons: buttons.length,
      modalRight: r ? Math.round(r.right) : 0,
      modalWidth: r ? Math.round(r.width) : 0,
      restoreVisible: document.body.innerText.includes('恢复购买')
    };
  });
  check('mobile 390 paywall fits viewport and shows owned state',
        !pay390.overflowX && pay390.ownedButtons === 1 && pay390.restoreVisible
        && pay390.modalRight <= pay390.width + 1, pay390);
  await m.screenshot({ path: path.join(DEEP_OUT, 'mobile-390-paywall.png') });
  // 关闭付费墙后切到 320 宽再打开
  await m.evaluate(() => {
    const btn = [...document.querySelectorAll('button')].find(b => b.textContent.trim() === '关闭');
    if (btn) btn.click();
  });
  await sleep(200);
  await m.setViewport({ width: 320, height: 760 });
  await sleep(250);
  await m.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    q.openPaywall('');
  });
  await waitFor(async () => {
    const s = await getProxyFields(m, ['payOpen', 'storeAvailable', 'storeOwned']);
    return s && s.payOpen && s.storeOwned && s.storeOwned.includes('gcl_pro_monthly');
  }, 5000);
  await sleep(300);
  const pay320 = await m.evaluate(() => {
    const buttons = [...document.querySelectorAll('button')].filter(b => (b.textContent || '').includes('已拥有 · 同步权益'));
    const dlg = buttons[0]?.closest('.fixed') || document.querySelector('.fixed.inset-0.z-\\[70\\]');
    const r = dlg ? dlg.querySelector('div')?.getBoundingClientRect() : null;
    return {
      width: innerWidth,
      overflowX: document.documentElement.scrollWidth > innerWidth,
      ownedButtons: buttons.length,
      modalRight: r ? Math.round(r.right) : 0,
      modalWidth: r ? Math.round(r.width) : 0
    };
  });
  check('mobile 320 paywall fits viewport',
        !pay320.overflowX && pay320.ownedButtons === 1 && pay320.modalRight <= pay320.width + 1, pay320);
  await m.screenshot({ path: path.join(DEEP_OUT, 'mobile-320-paywall.png') });
  await m.close();

  // ================= 7) 管理后台浏览器登录 =================
  const ad = await browser.newPage();
  await ad.setViewport({ width: 1366, height: 850 });
  watch(ad, 'admin');
  await ad.goto(BASE + '/admin', { waitUntil: 'networkidle2' });
  await ad.waitForSelector('#pw', { timeout: 8000 });
  await ad.type('#pw', ADMIN_PASS);
  await ad.click('#loginBtn');
  const adminIn = await waitFor(async () => await ad.evaluate(() =>
    !document.querySelector('#app').hidden && (document.querySelector('#overview')?.innerText || '').length > 5
  ), 8000);
  const adminInfo = await ad.evaluate(() => ({
    loggedIn: !document.querySelector('#app').hidden,
    overviewLen: (document.querySelector('#overview')?.innerText || '').length,
    usersLen: (document.querySelector('#users')?.innerText || '').length,
    usageLen: (document.querySelector('#usage')?.innerText || '').length,
    overflowX: document.documentElement.scrollWidth > innerWidth
  }));
  check('admin login loads dashboard', adminIn && adminInfo.overviewLen > 5 && !adminInfo.overflowX, adminInfo);
  await ad.screenshot({ path: path.join(DEEP_OUT, 'admin-dashboard.png') });
  await ad.click('#logout');
  const adminOut = await waitFor(async () => await ad.evaluate(() =>
    !document.querySelector('#login').hidden), 5000);
  check('admin logout returns to login', adminOut, null);
  await ad.close();

  // ================= 8) 全流程页面错误检查 =================
  check('no browser page/console errors across deep flows', allErrors.length === 0, allErrors);

  await browser.close();
  fs.writeFileSync(path.join(OUT, 'deep-report.json'),
    JSON.stringify({ ok: true, tests: results.length, results }, null, 2));
  console.log('PASS deep browser UI test (' + results.length + ' checks)');
})().catch(async e => {
  console.error(e && e.stack || e);
  try {
    fs.writeFileSync(path.join(OUT, 'deep-report.json'),
      JSON.stringify({ ok: false, error: String(e && e.message || e), results }, null, 2));
  } catch (_) {}
  process.exit(1);
});
