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

async function loginCookie() {
  const r = await fetch(BASE + '/api/login', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username: USER, password: PASS })
  });
  if (!r.ok) throw new Error('login ' + r.status);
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
  if (errors.length) throw new Error('page errors: ' + errors.join('; '));
  console.log('PASS offline queue test', { before, after });
  await browser.close();
})().catch(e => { console.error('FAIL', e.message); process.exit(1); });
