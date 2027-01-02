/*
 * B1-2 guide escalation UI regression:
 *  - after 2 guide hints, chat dock shows escalation panel with worked-example offer
 *  - worked example -> persisted assistant reply + offers similar question
 *  - similar question variant card appears with toggleable explanation
 *  - full solution marks "已看解析" and state reflects reveal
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
async function waitFor(fn, timeout = 10000, interval = 120) {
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
  const mid = (list.items || [])[0]?.id;
  check('seed item present', !!mid, list);
  // Start from a clean chat thread for deterministic guide state.
  await fetch(BASE + '/api/chat/' + mid, { method: 'DELETE', headers: { Cookie: ck(cookie) } });
  // Produce two guide hints through the real chat endpoint.
  for (const msg of ['给我一点提示', '再提示我一点']) {
    const r = await fetch(BASE + '/api/chat', {
      method: 'POST', headers: { 'Content-Type': 'application/json', Cookie: ck(cookie) },
      body: JSON.stringify({ id: mid, message: msg, mode: 'guide' })
    });
    check('guide chat sent: ' + msg, r.ok, r.status);
  }
  const st = await (await fetch(BASE + '/api/mistakes/' + mid + '/guide/state',
    { headers: { Cookie: ck(cookie) } })).json();
  check('state offers worked example after two hints',
    st.hint_level >= 2 && st.offer_worked_example === true && st.offer_variant === false,
    st);

  const browser = await puppeteer.launch({
    executablePath: CHROME,
    args: ['--no-sandbox', '--disable-dev-shm-usage', '--accept-lang=zh-CN'],
    protocolTimeout: 60000
  });
  try {
    const p = await browser.newPage();
    await p.setViewport({ width: 1366, height: 850 });
    const errs = [];
    p.on('pageerror', e => errs.push('pageerror: ' + e.message));
    p.on('console', m => {
      if (m.type() === 'error' && !/favicon/.test(m.text())) errs.push('console: ' + m.text());
    });
    await p.setCookie({ name: cookie.name, value: cookie.value, domain: '127.0.0.1', path: '/' });
    await p.setCookie({ name: 'gcl_lang', value: 'zh-CN', domain: '127.0.0.1', path: '/' });
    await p.goto(BASE + '/?lang=zh-CN', { waitUntil: 'networkidle2' });
    await p.waitForSelector('header h1', { timeout: 10000 });
    await waitFor(async () => await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return q && q.items && q.items.length > 0;
    }), 10000);
    await p.evaluate((id) => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      q.openDetail(q.items.find(x => x.id === id));
      q.chatOpen = true;
    }, mid);
    const ready2 = await waitFor(async () => await p.evaluate((id) => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return !!(q.current && q.current.id === id && q.guideState && q.showGuideEscalation
                && q.chatOpen && !q.chatSending);
    }, mid), 10000);
    check('escalation panel visible after hints', ready2, null);
    const panel = await p.evaluate(() => {
      const text = document.body.innerText;
      const btns = [...document.querySelectorAll('button')].map(b => (b.textContent || '').trim());
      return { hasTitle: text.includes('换个方式试试'), worked: btns.includes('看例题示范'),
               variant: btns.includes('做同类题'), reveal: btns.includes('看完整解析') };
    });
    check('offer shows worked example only before worked done',
      panel.hasTitle && panel.worked && !panel.variant && !panel.reveal, panel);

    // Worked example
    await p.evaluate(() => {
      const b = [...document.querySelectorAll('button')].find(x => (x.textContent || '').trim() === '看例题示范');
      b.click();
    });
    const workedDone = await waitFor(async () => await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return q.guideState && q.guideState.worked_example_done && q.guideState.offer_variant
        && !q.guideState.offer_worked_example && !q.guideBusy;
    }), 8000);
    check('worked example advances state and offers variant', workedDone, null);
    const afterWorked = await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      const g = q.guideState || {};
      return { last: (q.chatMsgs[q.chatMsgs.length - 1] || {}).content || '',
               hint_level: g.hint_level, worked_done: g.worked_example_done };
    });
    check('worked reply shown and state updated',
      afterWorked.last.includes('测试讲解') && afterWorked.hint_level >= 2
      && afterWorked.worked_done === true, afterWorked);

    // Similar question (variant)
    await p.evaluate(() => {
      const b = [...document.querySelectorAll('button')].find(x => (x.textContent || '').trim() === '做同类题');
      b.click();
    });
    const variantDone = await waitFor(async () => await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return q.guideState && q.guideState.variant_done && q.guideState.offer_reveal_solution
        && q.guideVariantView && (q.guideVariantView.variant_q || '').includes('变式题') && !q.guideBusy;
    }), 10000);
    check('variant generated and reveal offered', variantDone, null);
    const variantUi = await p.evaluate(() => {
      const text = document.body.innerText;
      const btns = [...document.querySelectorAll('button')].map(b => (b.textContent || '').trim());
      return { showsVariant: text.includes('变式题：已知'), reveal: btns.includes('看完整解析'),
               solutionToggle: btns.includes('展开解题解析') };
    });
    check('variant card rendered with solution toggle + reveal button',
      variantUi.showsVariant && variantUi.reveal && variantUi.solutionToggle, variantUi);

    // Reveal full solution via normal full-mode chat, server marks guide_reveal_solution
    await p.evaluate(() => {
      const b = [...document.querySelectorAll('button')].find(x => (x.textContent || '').trim() === '看完整解析');
      b.click();
    });
    const revealed = await waitFor(async () => await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return q.guideState && q.guideState.solution_revealed && !q.chatSending
        && !q.guideState.offer_reveal_solution;
    }), 10000);
    check('full solution marks solution viewed', revealed, null);
    const revealUi = await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return { text: document.body.innerText, watchedAt: q.guideState.watched_solution_at,
               last: (q.chatMsgs[q.chatMsgs.length - 1] || {}).content || '' };
    });
    check('UI shows 已看解析 + full explanation',
      revealUi.text.includes('已看解析') && !!revealUi.watchedAt && revealUi.last.includes('测试讲解'),
      revealUi);
    const apiState = await (await fetch(BASE + '/api/mistakes/' + mid + '/guide/state',
      { headers: { Cookie: ck(cookie) } })).json();
    check('backend state persists revealed/worked/variant',
      apiState.solution_revealed && apiState.worked_example_done && apiState.variant_done
      && !!apiState.watched_solution_at, apiState);
    check('no browser errors during guide escalation', errs.length === 0, errs);
    await p.close();
  } finally {
    await browser.close();
  }
  console.log('PASS guide escalation UI test (' + checks.length + ' checks)');
})().catch(e => {
  console.error(e.stack || e);
  process.exit(1);
});
