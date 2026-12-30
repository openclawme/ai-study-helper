/*
 * 离线拍照队列回归：断网时选择图片 → 进入 IndexedDB 离线队列 → 联网后自动补传。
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

const OUTBOX = path.join(OUT, 'outbox.jsonl');
async function loginCookie() {
  const r = await fetch(BASE + '/api/login', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username: USER, password: PASS })
  });
  if (!r.ok) throw new Error('login ' + r.status);
  const [name, value] = r.headers.getSetCookie()[0].split(';')[0].split('=');
  return { name, value };
}
function outboxSize() {
  try { return fs.statSync(OUTBOX).size; } catch (e) { return 0; }
}
function waitMailCode(email, mark, timeoutMs = 8000) {
  const end = Date.now() + timeoutMs;
  return new Promise((resolve, reject) => {
    const tick = () => {
      try {
        const raw = fs.readFileSync(OUTBOX);
        const text = raw.slice(mark).toString('utf8');
        for (const line of text.split('\n').filter(Boolean).reverse()) {
          let o; try { o = JSON.parse(line); } catch (e) { continue; }
          if (o.to !== email) continue;
          const m = /(?:验证码|code)[^0-9]{0,10}([0-9]{6})/i.exec(o.body || '')
            || /\b([0-9]{6})\b/.exec(o.body || '');
          if (m) return resolve(m[1]);
        }
      } catch (e) {}
      if (Date.now() > end) return reject(new Error('mail code timeout for ' + email));
      setTimeout(tick, 150);
    };
    tick();
  });
}
async function makeSecondAccount() {
  const email = 'offline_b_' + Date.now() + '@example.com';
  const mark = outboxSize();
  let r = await fetch(BASE + '/api/register', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email })
  });
  let j = await r.json();
  if (!r.ok || !j.username) throw new Error('register B failed ' + r.status + ' ' + JSON.stringify(j));
  const code = await waitMailCode(email, mark);
  r = await fetch(BASE + '/api/register/verify', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username: j.username, code })
  });
  if (!r.ok) throw new Error('verify B failed ' + r.status);
  const [name, value] = r.headers.getSetCookie()[0].split(';')[0].split('=');
  return { username: j.username, cookie: { name, value } };
}

(async () => {
  const cookie = await loginCookie();
  const browser = await puppeteer.launch({
    executablePath: CHROME, args: ['--no-sandbox', '--disable-dev-shm-usage', '--accept-lang=zh-CN']
  });
  const p = await browser.newPage();
  await p.setViewport({ width: 1366, height: 850 });
  await p.setCookie({ name: cookie.name, value: cookie.value, domain: '127.0.0.1', path: '/' });
  await p.setCookie({ name: 'gcl_lang', value: 'zh-CN', domain: '127.0.0.1', path: '/' });
  const errors = [];
  p.on('pageerror', e => errors.push(e.message));
  await p.goto(BASE + '/', { waitUntil: 'networkidle2' });
  await p.waitForSelector('article.shell-card');
  await sleep(400);

  const before = await p.evaluate(async () => {
    const r = await fetch('/api/mistakes');
    const d = await r.json();
    return (d.items || []).length;
  });

  await p.setOfflineMode(true);
  await sleep(250);
  await p.evaluate(() => {
    const b = [...document.querySelectorAll('button')].find(x => (x.textContent || '').includes('上传题目'));
    if (b) b.click();
  });
  await sleep(350);
  const imageInput = await p.$('input[type=file][accept="image/*"]');
  if (!imageInput) throw new Error('file input not found');
  await imageInput.uploadFile(path.join(OUT, 'static', 'origin', 'uitest_orig.jpg'));
  await p.waitForSelector('.upload-preview-item', { timeout: 5000 });
  await p.evaluate(() => {
    const b = [...document.querySelectorAll('.upload-sheet button')]
      .find(x => (x.textContent || '').includes('上传 1 张图片'));
    if (b) b.click();
  });

  let queued = false;
  for (let i = 0; i < 30; i++) {
    await sleep(150);
    const st = await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return { count: q.offlineQueueCount, open: q.showUpload, toast: q.toast };
    });
    if (st.count >= 1) {
      queued = true;
      console.log('queued offline:', st.count, 'toast:', st.toast);
      break;
    }
  }
  if (!queued) throw new Error('offline image was not queued');

  // 关键隔离：A 队列存在本机 IndexedDB，B 登录后不能把 A 的照片补传到 B 账号
  const acctB = await makeSecondAccount();
  const p2 = await browser.newPage();
  await p2.setViewport({ width: 1366, height: 850 });
  await p2.setCookie({ name: acctB.cookie.name, value: acctB.cookie.value, domain: '127.0.0.1', path: '/' });
  await p2.setCookie({ name: 'gcl_lang', value: 'zh-CN', domain: '127.0.0.1', path: '/' });
  await p2.goto(BASE + '/', { waitUntil: 'networkidle2' });
  await p2.waitForFunction(() => {
    const app = document.querySelector('#app');
    const q = app && app.__vue_app__ && app.__vue_app__._container._vnode.component.proxy;
    return q && q.me;
  }, { timeout: 10000 });
  await sleep(1200);
  const bState = await p2.evaluate(async () => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    const r = await fetch('/api/mistakes');
    const d = await r.json();
    return { me: q.me, uid: q.myUid, count: q.offlineQueueCount, items: (d.items || []).length };
  });
  if (bState.count !== 0 || bState.items !== 0) {
    throw new Error('account B drained account A offline queue: ' + JSON.stringify(bState));
  }
  await p2.close();
  // 恢复 A 的 cookie（同一 browser context 的 cookie 被 B 覆盖过），再联网补传
  await p.setCookie({ name: cookie.name, value: cookie.value, domain: '127.0.0.1', path: '/' });
  await p.setOfflineMode(false);
  await p.evaluate(() => window.dispatchEvent(new Event('online')));

  let drained = false, after = before;
  for (let i = 0; i < 80; i++) {
    await sleep(200);
    const st = await p.evaluate(async () => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      const r = await fetch('/api/mistakes');
      const d = await r.json();
      return { count: q.offlineQueueCount, draining: q.offlineDraining, n: (d.items || []).length };
    });
    after = st.n;
    if (st.count === 0 && !st.draining && st.n > before) { drained = true; break; }
  }
  if (!drained) throw new Error('offline queue did not drain: before=' + before + ' after=' + after);

  // 旧版 v1 队列没有 owner_uid：升级后不能自动猜归属，必须隔离提示并允许用户清理。
  const legacyCtx = await browser.createBrowserContext();
  const lp = await legacyCtx.newPage();
  await lp.setCookie({ name: cookie.name, value: cookie.value, domain: '127.0.0.1', path: '/' });
  await lp.goto(BASE + '/offline.html', { waitUntil: 'domcontentloaded' });
  await lp.evaluate(() => new Promise((resolve, reject) => {
    const req = indexedDB.open('gcl-offline', 1);
    req.onupgradeneeded = () => req.result.createObjectStore('uploads', { keyPath: 'id' });
    req.onerror = () => reject(req.error);
    req.onsuccess = () => {
      const db = req.result;
      const tx = db.transaction('uploads', 'readwrite');
      tx.objectStore('uploads').put({ id: 'legacy-photo', name: 'old.jpg', created_at: 1 });
      tx.oncomplete = () => { db.close(); resolve(); };
      tx.onerror = () => reject(tx.error);
    };
  }));
  await lp.goto(BASE + '/', { waitUntil: 'networkidle2' });
  await lp.waitForFunction(() => {
    const app = document.querySelector('#app');
    const q = app && app.__vue_app__ && app.__vue_app__._container._vnode.component.proxy;
    return q && q.offlineLegacyCount === 1;
  }, { timeout: 10000 });
  lp.on('dialog', d => d.accept());
  await lp.evaluate(() => document.querySelector('#app').__vue_app__._container._vnode.component.proxy.clearLegacyOffline());
  await lp.waitForFunction(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return q.offlineLegacyCount === 0;
  }, { timeout: 5000 });
  await legacyCtx.close();
  console.log('PASS legacy offline queue quarantine and cleanup');

  if (errors.length) throw new Error('page errors: ' + errors.join('; '));
  console.log('PASS offline queue test', { before, after });
  await browser.close();
})().catch(e => { console.error('FAIL', e.message); process.exit(1); });
