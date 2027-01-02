/*
 * Sprint 1 UI 回归：
 *  - 公共 Modal 无障碍：打开后焦点进入弹窗、背景 inert、Escape 关闭并恢复焦点
 *  - AI 纠错反馈弹窗：打开/提交/成功提示
 *  - 后台上传任务持久化：刷新后从 localStorage 恢复并继续轮询
 * 前提：隔离测试服务已在 8011 运行，并执行 seed_ui_user.py。
 */
const puppeteer = require('puppeteer-core');
const CHROME = process.env.CHROME_PATH || '/usr/bin/chromium';
const BASE = process.env.GCL_TEST_BASE || 'http://127.0.0.1:8011';
const USER = process.env.GCL_TEST_USER || 'uitest';
const PASS = process.env.GCL_TEST_PASS || 'TestPass123!';
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function waitFor(fn, timeout = 10000, interval = 150) {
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
(async () => {
  const cookie = await loginCookie();
  const browser = await puppeteer.launch({
    executablePath: CHROME, args: ['--no-sandbox', '--disable-dev-shm-usage', '--accept-lang=zh-CN']
  });
  const p = await browser.newPage();
  await p.setViewport({ width: 1366, height: 850 });
  const errors = [];
  p.on('pageerror', e => errors.push('pageerror: ' + e.message));
  await p.evaluateOnNewDocument(() => {
    const origFetch = window.fetch.bind(window);
    window.fetch = async (input, init) => {
      const u = String(input && input.url ? input.url : input || '');
      if (u.includes('/api/upload/jobs/persist-job-1')) {
        return new Response(JSON.stringify({ status: 'processing', message: '处理中' }),
          { status: 200, headers: { 'Content-Type': 'application/json' } });
      }
      return origFetch(input, init);
    };
  });
  await p.setCookie({ name: cookie.name, value: cookie.value, domain: '127.0.0.1', path: '/' });
  await p.setCookie({ name: 'gcl_lang', value: 'zh-CN', domain: '127.0.0.1', path: '/' });
  await p.goto(BASE + '/', { waitUntil: 'networkidle2' });
  await p.waitForSelector('header h1', { timeout: 10000 });
  await waitFor(async () => await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return q && q.items && q.items.length > 0 && q.me === 'uitest';
  }), 10000);

  // 1) Modal focus trap + inert + Escape restore
  const modalOpen = await p.evaluate(async () => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    const trigger = document.querySelector('header button[aria-label="账号菜单"]');
    if (trigger) trigger.focus();
    q.openExport();
    await new Promise(r => setTimeout(r, 120));
    const dlg = document.querySelector('[role="dialog"][aria-modal="true"]');
    return {
      dialog: !!dlg,
      activeInside: !!(dlg && dlg.contains(document.activeElement)),
      inertCount: document.querySelectorAll('[inert]').length,
      label: dlg ? (dlg.getAttribute('aria-labelledby') || dlg.getAttribute('aria-label') || '') : ''
    };
  });
  if (!modalOpen.dialog || !modalOpen.activeInside || modalOpen.inertCount < 1 || !modalOpen.label) {
    throw new Error('modal a11y open failed: ' + JSON.stringify(modalOpen));
  }
  // Tab should stay inside dialog
  await p.keyboard.press('Tab');
  const stillInside = await p.evaluate(() => {
    const dlg = document.querySelector('[role="dialog"][aria-modal="true"]');
    return !!(dlg && dlg.contains(document.activeElement));
  });
  if (!stillInside) throw new Error('Tab escaped modal');
  await p.keyboard.press('Escape');
  const modalClosed = await waitFor(async () => await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return !q.showExport && document.querySelectorAll('[inert]').length === 0;
  }), 3000);
  if (!modalClosed) throw new Error('Escape did not close modal / clear inert');
  const focusRestored = await p.evaluate(() => {
    const el = document.activeElement;
    return !!(el && el.getAttribute && el.getAttribute('aria-label') === '账号菜单');
  });
  if (!focusRestored) throw new Error('focus was not restored to trigger after modal close');

  // 2) AI feedback modal + submit
  await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    q.openDetail(q.items[0]);
  });
  await waitFor(async () => await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return !!(q.current && q.current.id);
  }), 5000);
  await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    q.openAiFeedback('variant');
    q.aiFeedbackReason = 'wrong_step';
    q.aiFeedbackDetail = '第二步符号反了（UI 回归）';
  });
  const fbOpen = await waitFor(async () => await p.evaluate(() => {
    const dlg = document.querySelector('#ai-feedback-title');
    return !!(dlg && dlg.closest('[role="dialog"]'));
  }), 3000);
  if (!fbOpen) throw new Error('feedback modal did not open');
  await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return q.submitAiFeedback();
  });
  const fbDone = await waitFor(async () => await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return !q.showAiFeedback && !q.aiFeedbackBusy && (q.toast || '').includes('已收到反馈');
  }), 5000);
  if (!fbDone) {
    const st = await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return { show: q.showAiFeedback, busy: q.aiFeedbackBusy, toast: q.toast };
    });
    throw new Error('feedback submit failed: ' + JSON.stringify(st));
  }

  // 3) bgJobs persistence across reload
  await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    q.pollBgJobs = () => {};
    q.addBgJob({ id: 'persist-job-1', label: '持久化测试' });
  });
  const beforeReload = await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    const raw = JSON.parse(localStorage.getItem('gcl_bg_jobs_v1') || '[]');
    return { jobs: q.bgJobs.map(x => x.id), stored: raw.map(x => x.id) };
  });
  if (!beforeReload.jobs.includes('persist-job-1') || !beforeReload.stored.includes('persist-job-1')) {
    throw new Error('bg job not persisted: ' + JSON.stringify(beforeReload));
  }
  await p.reload({ waitUntil: 'networkidle2' });
  await p.waitForSelector('header h1', { timeout: 10000 });
  const restored = await waitFor(async () => await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return q && q.bgJobs && q.bgJobs.some(x => x.id === 'persist-job-1');
  }), 6000);
  if (!restored) throw new Error('bg job not restored after reload');
  await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    q.removeBgJob('persist-job-1');
  });
  // 4) Native Store rating bridge + preferences links
  const rateState = await p.evaluate(async () => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    let called = 0;
    window.__gclNativeStore = { rate: async () => { called++; return { ok: true, status: 'Succeeded' }; } };
    await q.rateApp();
    const prefs = document.querySelector('#prefs-test-marker');
    return { called, hasStoreLink: !!q.storeLink };
  });
  if (rateState.called !== 1 || !rateState.hasStoreLink) {
    throw new Error('native rating bridge not wired: ' + JSON.stringify(rateState));
  }
  if (errors.length) throw new Error('page errors: ' + errors.join(' | '));
  await browser.close();
  console.log('PASS sprint1 UI test');
})().catch(e => { console.error(e.message || e); process.exit(1); });
