/*
 * C1-2 UI regression:
 *  - OCR clean text is editable; save + re-analyze updates tag/analysis/text via API
 *  - save-only keeps existing analysis/tag and persists corrected text
 *  - partial upload failure keeps only failed preview entries in the modal for retry
 *  - network failure queues in IndexedDB and drainOfflineQueue recovers after network returns
 * 前提：隔离测试服务已在 8031/8011 运行，并已执行 seed_ui_user.py。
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
async function waitFor(fn, timeout = 12000, interval = 120) {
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
  const seed = (list.items || []).find(x => !x.graded) || (list.items || [])[0];
  check('seed item present', !!(seed && seed.id), list);
  const mid = seed.id;

  const browser = await puppeteer.launch({
    executablePath: CHROME,
    args: ['--no-sandbox', '--disable-dev-shm-usage', '--accept-lang=zh-CN'],
    protocolTimeout: 60000
  });
  try {
    const p = await browser.newPage();
    await p.setViewport({ width: 1366, height: 850 });
    const errs = [];
    const dialogs = [];
    p.on('pageerror', e => errs.push('pageerror: ' + e.message));
    p.on('console', m => {
      if (m.type() === 'error' && !/favicon/.test(m.text())
          && !/Failed to load resource.*(status of 500|net::ERR_FAILED)/.test(m.text())) {
        errs.push('console: ' + m.text());
      }
    });
    p.on('dialog', async d => { dialogs.push(d.message()); await d.accept(); });
    await p.setCookie({ name: cookie.name, value: cookie.value, domain: '127.0.0.1', path: '/' });
    await p.setCookie({ name: 'gcl_lang', value: 'zh-CN', domain: '127.0.0.1', path: '/' });
    await p.goto(BASE + '/?lang=zh-CN', { waitUntil: 'networkidle2' });
    await p.waitForSelector('header h1', { timeout: 10000 });
    const booted = await waitFor(async () => await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return q && q.items && q.items.length > 0 && q.myUid > 0;
    }), 10000);
    check('app booted with user and items', booted, null);
    const initialCount = await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return q.items.length;
    });

    // ── 1) OCR edit + re-analyze ──────────────────────────────────────────
    await p.evaluate((id) => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      q.openDetail(q.items.find(x => x.id === id));
      q.view = 'cleantext';
    }, mid);
    const detailReady = await waitFor(async () => await p.evaluate((id) => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return !!(q.current && q.current.id === id && q.view === 'cleantext');
    }, mid), 8000);
    check('detail clean-text tab ready', detailReady, null);
    const editBtnReady = await waitFor(async () => await p.evaluate(() => {
      return [...document.querySelectorAll('button')].some(b => (b.textContent || '').trim() === '编辑题干');
    }), 5000);
    check('edit question text button visible', editBtnReady, null);
    await p.evaluate(() => {
      const b = [...document.querySelectorAll('button')].find(x => (x.textContent || '').trim() === '编辑题干');
      b.click();
    });
    await p.waitForSelector('#ocr-text-edit', { timeout: 5000 });
    const initialDraft = await p.evaluate(() => document.querySelector('#ocr-text-edit').value);
    check('editor prefilled with current clean text',
      initialDraft.length > 0 && initialDraft === await p.evaluate(() => {
        const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
        return q.current.clean_text || '';
      }), initialDraft);

    const newText = '校正后的题干：已知 $x+2=5$，求 $x$。';
    await p.evaluate((val) => {
      const ta = document.querySelector('#ocr-text-edit');
      const setter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set;
      setter.call(ta, val);
      ta.dispatchEvent(new Event('input', { bubbles: true }));
    }, newText);
    await p.evaluate(() => {
      const b = [...document.querySelectorAll('button')].find(x => (x.textContent || '').trim() === '保存并重新分析');
      b.click();
    });
    const reanalyzed = await waitFor(async () => await p.evaluate((want) => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return !!(q.current && q.current.clean_text === want
        && q.current.tag === '数学-重分析考点' && String(q.current.analysis || '').startsWith('重分析')
        && !q.ocrBusy && q.ocrEditOpen === false);
    }, newText), 10000);
    check('save + re-analyze updates current item', reanalyzed, await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return { clean_text: q.current && q.current.clean_text, tag: q.current && q.current.tag,
               analysis: q.current && q.current.analysis, busy: q.ocrBusy, open: q.ocrEditOpen };
    }));
    check('confirm dialog warned about derived caches',
      dialogs.some(d => d.includes('保存后会清除')), dialogs);
    const toast1 = await waitFor(async () => await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return q.toast === '已保存并重新分析';
    }), 4000);
    check('toast confirms re-analysis', toast1, null);
    const apiAfter = await (await fetch(BASE + '/api/mistakes', { headers: { Cookie: ck(cookie) } })).json();
    const persisted = (apiAfter.items || []).find(x => x.id === mid);
    check('re-analysis persisted to backend',
      persisted && persisted.clean_text === newText && persisted.tag === '数学-重分析考点'
      && String(persisted.analysis || '').startsWith('重分析'), persisted);

    // Save-only path keeps re-analyzed tag/analysis and updates text.
    await p.evaluate(() => {
      const b = [...document.querySelectorAll('button')].find(x => (x.textContent || '').trim() === '编辑题干');
      b.click();
    });
    await p.waitForSelector('#ocr-text-edit', { timeout: 5000 });
    const savedText = '仅校正文字，不重分析。';
    await p.evaluate((val) => {
      const ta = document.querySelector('#ocr-text-edit');
      const setter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set;
      setter.call(ta, val);
      ta.dispatchEvent(new Event('input', { bubbles: true }));
    }, savedText);
    await p.evaluate(() => {
      const b = [...document.querySelectorAll('button')].find(x => (x.textContent || '').trim() === '仅保存文字');
      b.click();
    });
    const savedOnly = await waitFor(async () => await p.evaluate((want) => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return !!(q.current && q.current.clean_text === want
        && q.current.tag === '数学-重分析考点' && !q.ocrBusy && q.ocrEditOpen === false);
    }, savedText), 8000);
    check('save-only updates text and keeps tag/analysis', savedOnly, null);
    const toast2 = await waitFor(async () => await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return q.toast === '题干已保存';
    }), 4000);
    check('toast confirms text saved', toast2, null);

    // ── 2) Upload failure retention + retry ─────────────────────────────
    let uploadMode = 'ok';
    let uploadCount = 0;
    await p.setRequestInterception(true);
    p.on('request', req => {
      const u = req.url();
      if (u.endsWith('/api/upload') && req.method() === 'POST') {
        uploadCount++;
        if (uploadMode === 'failFirst' && uploadCount === 1) {
          return req.respond({ status: 500, contentType: 'application/json',
            body: JSON.stringify({ detail: '服务器暂时繁忙' }) });
        }
        if (uploadMode === 'abort') return req.abort('failed');
      }
      req.continue();
    });

    const madeFiles = await p.evaluate(async () => {
      const mk = async (name) => {
        const c = document.createElement('canvas');
        c.width = 180; c.height = 120;
        const ctx = c.getContext('2d');
        ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, 180, 120);
        ctx.fillStyle = '#111'; ctx.font = '20px sans-serif'; ctx.fillText('1+1=2', 20, 60);
        const blob = await new Promise(r => c.toBlob(r, 'image/jpeg', 0.9));
        return new File([blob], name, { type: 'image/jpeg' });
      };
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      q.openUpload();
      const f1 = await mk('fail-a.jpg');
      const f2 = await mk('ok-b.jpg');
      window.__ocrF1 = f1; window.__ocrF2 = f2;
      q.uploadPreview = [
        { file: f1, name: 'fail-a.jpg', url: URL.createObjectURL(f1), isImage: true,
          cropped: false, selected: false, single: true },
        { file: f2, name: 'ok-b.jpg', url: URL.createObjectURL(f2), isImage: true,
          cropped: false, selected: false, single: true }
      ];
      return true;
    });
    check('upload preview seeded with two images', madeFiles, null);

    uploadMode = 'failFirst';
    uploadCount = 0;
    await p.evaluate(async () => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      await q.startPendingUpload();
    });
    const partialKept = await waitFor(async () => await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return !q.uploading && q.showUpload === true && q.uploadPreview.length === 1
        && q.uploadPreview[0].name === 'fail-a.jpg';
    }), 10000);
    check('partial failure keeps only failed preview and modal open', partialKept,
      await p.evaluate(() => {
        const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
        return { uploading: q.uploading, showUpload: q.showUpload,
                 preview: (q.uploadPreview || []).map(x => x.name),
                 toast: q.toast, uploadCount: 0 };
      }));
    const failToast = await waitFor(async () => await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return String(q.toast || '').includes('这些没传上去')
        && String(q.toast || '').includes('fail-a.jpg');
    }), 4000);
    check('failed upload shows error toast with filename', failToast, null);

    uploadMode = 'ok';
    await p.evaluate(() => {
      const b = [...document.querySelectorAll('button')].find(x => (x.textContent || '').trim() === '上传 1 张图片');
      if (!b) throw new Error('retry upload button missing');
      b.click();
    });
    const retried = await waitFor(async () => await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return !q.uploading && q.showUpload === false && q.uploadPreview.length === 0;
    }), 12000);
    check('retry uploads failed image and clears preview', retried, null);
    const jobsSettled = await waitFor(async () => await p.evaluate((n) => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return q.bgJobs.length === 0 && q.items.length >= n + 2;
    }, initialCount), 20000);
    check('successful uploads settle in background and add items', jobsSettled,
      await p.evaluate((n) => {
        const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
        return { items: q.items.length, initial: n, bg: q.bgJobs.length };
      }, initialCount));

    // ── 3) Network failure -> offline queue -> recovery ──────────────────
    await p.evaluate(async () => {
      const c = document.createElement('canvas');
      c.width = 160; c.height = 120;
      const ctx = c.getContext('2d');
      ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, 160, 120);
      ctx.fillStyle = '#000'; ctx.font = '18px sans-serif'; ctx.fillText('2+2=4', 20, 60);
      const blob = await new Promise(r => c.toBlob(r, 'image/jpeg', 0.9));
      const f3 = new File([blob], 'offline-c.jpg', { type: 'image/jpeg' });
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      q.openUpload();
      q.uploadPreview = [
        { file: f3, name: 'offline-c.jpg', url: URL.createObjectURL(f3), isImage: true,
          cropped: false, selected: false, single: true }
      ];
    });
    uploadMode = 'abort';
    await p.evaluate(async () => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      await q.startPendingUpload();
    });
    const queued = await waitFor(async () => await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return !q.uploading && q.offlineQueueCount === 1 && q.showUpload === false;
    }), 10000);
    check('network failure queues image offline', queued, await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return { offline: q.offlineQueueCount, showUpload: q.showUpload, toast: q.toast };
    }));

    uploadMode = 'ok';
    await p.evaluate(async () => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      await q.drainOfflineQueue();
    });
    const drained = await waitFor(async () => await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return q.offlineQueueCount === 0 && q.bgJobs.length === 0 && !q.offlineDraining;
    }), 15000);
    check('offline queue drains after network recovers', drained, await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return { offline: q.offlineQueueCount, bg: q.bgJobs.length, draining: q.offlineDraining };
    }));
    const itemsGrew = await waitFor(async () => await p.evaluate((n) => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return q.items.length >= n + 3;
    }, initialCount), 12000);
    const finalItems = await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return q.items.length;
    });
    check('recovered offline upload adds item', itemsGrew, { finalItems, initialCount });
    check('no browser errors during OCR/upload flow', errs.length === 0, errs);
    await p.close();
  } finally {
    await browser.close();
  }
  console.log('PASS OCR upload recovery UI test (' + checks.length + ' checks)');
})().catch(e => {
  console.error(e.stack || e);
  process.exit(1);
});
