/*
 * 旧版 PWA PaymentRequest 购买路径回归（mock PaymentRequest / Digital Goods）：
 *  - 拿到商店凭证后网络异常/5xx：保留 pending、complete('success')、提示付款已完成
 *  - 明确 4xx 拒绝：complete('fail') 并移除 pending
 *  - 后端已到账但核销失败：保留 pending，重试同步后核销成功并清理
 * 前提：隔离测试服务已在 8011 运行，并执行 seed_ui_user.py。
 */
const puppeteer = require('puppeteer-core');
const path = require('path');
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
  const ctx = await browser.createBrowserContext();
  const p = await ctx.newPage();
  await p.setViewport({ width: 1366, height: 850 });
  const errors = [];
  p.on('pageerror', e => errors.push('pageerror: ' + e.message));
  await p.evaluateOnNewDocument(() => {
    window.__pwaCalls = [];
    window.__pwaMode = 'network';
    window.__pwaConsumeFail = false;
    let seq = 0;
    window.PaymentRequest = class {
      constructor(methods) { this.methods = methods; }
      async show() {
        const token = 'pwa-mock-token-' + (++seq);
        window.__pwaLastToken = token;
        window.__pwaCalls.push('show');
        return {
          details: { token },
          complete: async (result) => { window.__pwaCalls.push('complete:' + result); }
        };
      }
    };
    Object.defineProperty(window, 'getDigitalGoodsService', {
      configurable: true,
      value: async () => ({
        getDetails: async (skus) => (skus || []).map(s => ({
          itemId: s, title: s, formattedPrice: '¥1.00'
        })),
        consume: async (token) => {
          window.__pwaCalls.push('consume:' + token);
          if (window.__pwaConsumeFail) throw new Error('mock consume failed');
        }
      })
    });
    const origFetch = window.fetch.bind(window);
    window.fetch = async (input, init) => {
      const u = String(input && input.url ? input.url : input || '');
      if (u.includes('/api/store/purchase')) {
        window.__pwaCalls.push('purchase:' + window.__pwaMode);
        if (window.__pwaMode === 'network') throw new TypeError('Failed to fetch');
        if (window.__pwaMode === '503') {
          return new Response(JSON.stringify({ detail: 'mock busy' }),
            { status: 503, headers: { 'Content-Type': 'application/json' } });
        }
        if (window.__pwaMode === '403') {
          return new Response(JSON.stringify({ detail: 'mock rejected' }),
            { status: 403, headers: { 'Content-Type': 'application/json' } });
        }
        return new Response(JSON.stringify({ ok: true, store_mode: true }),
          { status: 200, headers: { 'Content-Type': 'application/json' } });
      }
      return origFetch(input, init);
    };
  });
  await p.setCookie({ name: cookie.name, value: cookie.value, domain: '127.0.0.1', path: '/' });
  await p.setCookie({ name: 'gcl_lang', value: 'zh-CN', domain: '127.0.0.1', path: '/' });
  await p.goto(BASE + '/', { waitUntil: 'networkidle2' });
  await p.waitForSelector('header h1', { timeout: 10000 });
  await sleep(400);
  await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    q.payBusy = false;
    q.storePurchaseEnabled = true;
    q.storeAvailable = true;
    q.storeNative = false;
    q.payResult = null;
    q._dg = {
      consume: async (token) => {
        window.__pwaCalls.push('consume-direct:' + token);
        if (window.__pwaConsumeFail) throw new Error('mock consume failed');
      }
    };
    return q.writePendingStore([]);
  });
  async function runBuy(mode) {
    await p.evaluate((m) => {
      window.__pwaMode = m;
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      q.payBusy = false;
      q.payResult = null;
      q.toast = '';
      return q.buySku('gcl_boost');
    }, mode);
    await waitFor(async () => await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return !q.payBusy;
    }), 8000);
    return await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return {
        pending: q.readPendingStore(),
        count: q.pendingStoreCount,
        calls: window.__pwaCalls.slice(),
        toast: q.toast || '',
        payResultKind: q.payResult ? q.payResult.kind : ''
      };
    });
  }

  // 1) 网络异常：保留 pending，complete success，付款已完成提示
  await p.evaluate(() => { window.__pwaCalls = []; });
  let st = await runBuy('network');
  if (st.count !== 1 || st.pending[0].channel !== 'pwa'
      || !String(st.pending[0].purchase_token || '').startsWith('pwa-mock-token-')) {
    throw new Error('network failure did not retain pwa pending: ' + JSON.stringify(st));
  }
  if (!st.calls.includes('complete:success') || st.calls.includes('complete:fail')) {
    throw new Error('network failure payment response not completed as success: ' + JSON.stringify(st.calls));
  }
  if (!st.toast.includes('付款已完成') || st.payResultKind !== 'pending') {
    throw new Error('network failure did not show paid-pending state: ' + JSON.stringify(st));
  }

  // 2) 503：保留 pending，并记录错误
  await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    q.removePendingStore(q.readPendingStore()[0].token);
    window.__pwaCalls = [];
  });
  st = await runBuy('503');
  if (st.count !== 1 || !String(st.pending[0].last_error || '').includes('mock busy')
      || !st.calls.includes('complete:success')) {
    throw new Error('503 retryable failure did not retain pending: ' + JSON.stringify(st));
  }

  // 3) 403 明确拒绝：complete fail 并移除 pending
  await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    q.removePendingStore(q.readPendingStore()[0].token);
    window.__pwaCalls = [];
  });
  st = await runBuy('403');
  if (st.count !== 0 || !st.calls.includes('complete:fail') || st.calls.includes('complete:success')
      || !st.toast.includes('购买未完成')) {
    throw new Error('403 definitive failure should complete fail and clear pending: ' + JSON.stringify(st));
  }

  // 4) 入账成功但核销失败：保留 pending；重试核销成功后清除
  await p.evaluate(() => {
    window.__pwaMode = 'ok';
    window.__pwaConsumeFail = true;
    window.__pwaCalls = [];
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    q.payBusy = false;
    q.payResult = null;
    q.toast = '';
    return q.buySku('gcl_boost');
  });
  await waitFor(async () => await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return !q.payBusy;
  }), 8000);
  st = await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return { pending: q.readPendingStore(), count: q.pendingStoreCount,
             calls: window.__pwaCalls.slice(), toast: q.toast || '' };
  });
  if (st.count !== 1 || !st.calls.includes('complete:success')
      || !st.pending[0].last_error.includes('核销')) {
    throw new Error('consume failure did not retain pending: ' + JSON.stringify(st));
  }
  await p.evaluate(() => {
    window.__pwaConsumeFail = false;
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    q.payBusy = false;
    return q.flushPendingStorePurchases(true);
  });
  const cleaned = await waitFor(async () => await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return q.pendingStoreCount === 0 && !q._pendingStoreFlushing;
  }), 8000);
  if (!cleaned) {
    const snap = await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return { pending: q.readPendingStore(), calls: window.__pwaCalls.slice(), toast: q.toast };
    });
    throw new Error('pending consume retry did not clear: ' + JSON.stringify(snap));
  }

  // 5) pending queue 读改写必须串行：并发入队两条不能互相覆盖
  const concurrent = await p.evaluate(async () => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    await q.writePendingStore([]);
    await Promise.all([
      q.queuePendingStore({ sku: 'gcl_boost', token: 'ct-a', owner: q.me, source: 'native' }),
      q.queuePendingStore({ sku: 'gcl_boost', token: 'ct-b', owner: q.me, source: 'native' })
    ]);
    const tokens = q.readPendingStore().map(x => x.token).sort();
    await Promise.all([q.removePendingStore('ct-a'), q.removePendingStore('ct-b')]);
    return { tokens, after: q.readPendingStore().length };
  });
  if (concurrent.tokens.join(',') !== 'ct-a,ct-b' || concurrent.after !== 0) {
    throw new Error('concurrent pending queue mutation lost entries: ' + JSON.stringify(concurrent));
  }

  // 6) 两个标签页同时写 pending queue：Web Locks 串行化 + storage 事件刷新计数
  const p2 = await ctx.newPage();
  await p2.setCookie({ name: cookie.name, value: cookie.value, domain: '127.0.0.1', path: '/' });
  await p2.goto(BASE + '/', { waitUntil: 'networkidle2' });
  await p2.waitForSelector('header h1', { timeout: 10000 });
  await p.evaluate(async () => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    await q.writePendingStore([]);
  });
  await Promise.all([
    p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return q.queuePendingStore({ sku: 'gcl_boost', token: 'tab-a', owner: q.me, source: 'native' });
    }),
    p2.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return q.queuePendingStore({ sku: 'gcl_boost', token: 'tab-b', owner: q.me, source: 'native' });
    })
  ]);
  const tabSynced = await waitFor(async () => await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return q.readPendingStore().length === 2 && q.pendingStoreCount === 2;
  }), 4000);
  const tabState = await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return { tokens: q.readPendingStore().map(x => x.token).sort(), count: q.pendingStoreCount };
  });
  if (!tabSynced || tabState.tokens.join(',') !== 'tab-a,tab-b' || tabState.count !== 2) {
    throw new Error('cross-tab pending queue lost entries: ' + JSON.stringify(tabState));
  }
  await p.evaluate(async () => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    await Promise.all([q.removePendingStore('tab-a'), q.removePendingStore('tab-b')]);
  });
  await p2.close();
  if (errors.length) throw new Error('page errors: ' + errors.join(' | '));
  await browser.close();
  console.log('PASS pwa store pending UI test');
})().catch(e => { console.error(e.message || e); process.exit(1); });
