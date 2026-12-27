/*
 * 原生 Store Collections 验证链路 UI 回归（隔离测试服务 + mock 原生桥）：
 *  - collections 模式下先通过 /api/store/collections-token + native.collectionsKey 获取用户凭证
 *  - 购买成功入账并发放权益
 *  - 入账网络失败时本地排队，重开付费墙自动补记且只购买一次
 *  - 取凭证失败时已付款购买不丢失，恢复后可补记
 *  - 启动同步走 /api/store/sync collections_key 并恢复订阅
 *  - 旧版原生壳无 collectionsKey 时提示更新客户端并禁止下单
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
async function clickText(p, sel, text) {
  const ok = await p.evaluate((s, t) => {
    const el = [...document.querySelectorAll(s)].find(x => (x.textContent || '').includes(t));
    if (!el) return false;
    el.click(); return true;
  }, sel, text);
  if (!ok) throw new Error('clickText not found: ' + text);
}
(async () => {
  const cookie = await loginCookie();
  async function setCollections(on) {
    const r = await fetch(BASE + '/api/_test/store_collections?on=' + (on ? '1' : '0'), {
      method: 'POST', headers: { Cookie: cookie.name + '=' + cookie.value }
    });
    if (!r.ok) throw new Error('toggle collections failed: ' + r.status + ' ' + (await r.text()).slice(0, 200));
  }
  await setCollections(true);
  const browser = await puppeteer.launch({
    executablePath: CHROME, args: ['--no-sandbox', '--disable-dev-shm-usage', '--accept-lang=zh-CN']
  });
  const p = await browser.newPage();
  await p.setViewport({ width: 1366, height: 850 });
  const errors = [];
  p.on('pageerror', e => errors.push('pageerror: ' + e.message));
  await p.evaluateOnNewDocument(() => {
    window.__nativeCalls = [];
    window.__mockKeyFail = false;
    window.__gclNativeStore = {
      version: 2,
      isAvailable: async () => {
        window.__nativeCalls.push('available');
        return { ok: true, owned: [], prices: {
          gcl_pro_monthly: '¥29.90', gcl_pro_max_monthly: '¥59.90', gcl_boost: '¥12.90'
        } };
      },
      purchase: async (sku) => {
        window.__nativeCalls.push('purchase:' + sku);
        return { ok: true, status: 'Succeeded', fulfilled: sku !== 'gcl_boost',
                 needsFulfill: sku === 'gcl_boost', token: 'native-mock-' + sku };
      },
      collectionsKey: async (serviceTicket, publisherUserId) => {
        window.__nativeCalls.push('key:' + serviceTicket + ':' + publisherUserId);
        if (window.__mockKeyFail) return { ok: false, error: 'mock key fail' };
        return { ok: true, key: 'mock-collections-key-or-token' };
      },
      fulfill: async (token) => {
        window.__nativeCalls.push('fulfill:' + token);
        return { ok: true, fulfilled: true };
      },
      restore: async () => {
        window.__nativeCalls.push('restore');
        return { ok: true, items: [] };
      }
    };
  });
  await p.setCookie({ name: cookie.name, value: cookie.value, domain: '127.0.0.1', path: '/' });
  await p.setCookie({ name: 'gcl_lang', value: 'zh-CN', domain: '127.0.0.1', path: '/' });
  await p.goto(BASE + '/', { waitUntil: 'networkidle2' });
  await p.waitForSelector('header h1', { timeout: 10000 });
  await sleep(500);
  const mode = await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return { mode: q.storeVerifyMode, enabled: q.storePurchaseEnabled };
  });
  if (mode.mode !== 'collections' || !mode.enabled) {
    throw new Error('collections mode not reflected in frontend: ' + JSON.stringify(mode));
  }
  // 1) 购买 Pro：collectionsKey → /api/store/purchase → quota
  await p.click('button[aria-label="账号菜单"]');
  await sleep(250);
  await clickText(p, '.menu-item', '额度');
  const loaded = await waitFor(async () => await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return q.payOpen && q.storeNative && q.storeAvailable && Object.keys(q.storePrices).length === 3;
  }), 8000);
  if (!loaded) throw new Error('store products did not load');
  await clickText(p, 'button', '开通 Pro');
  const proOk = await waitFor(async () => await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return !q.payBusy && q.quota && q.quota.plan === 'pro' && !q.payOpen;
  }), 10000);
  if (!proOk) throw new Error('collections pro purchase did not activate');
  const proState = await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return { calls: window.__nativeCalls.slice(), pending: q.readPendingStore().length };
  });
  if (!proState.calls.includes('purchase:gcl_pro_monthly') ||
      !proState.calls.includes('key:fake-collections-ticket:gcl-user') ||
      proState.pending !== 0) {
    throw new Error('collections pro flow wrong: ' + JSON.stringify(proState));
  }

  // 2) 网络失败购买加量包：排队 → 重开付费墙补记并履约
  await p.click('button[aria-label="账号菜单"]');
  await sleep(250);
  await clickText(p, '.menu-item', '额度');
  await waitFor(async () => await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return q.payOpen && q.storeAvailable && !q.payBusy;
  }), 8000);
  await p.evaluate(() => {
    const orig = window.fetch.bind(window);
    let failOnce = true;
    window.fetch = async (...args) => {
      const u = String(args[0] || '');
      if (failOnce && u.includes('/api/store/purchase')) {
        failOnce = false;
        throw new TypeError('Failed to fetch');
      }
      return orig(...args);
    };
  });
  const boostBefore = await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return (q.quota.boost && q.quota.boost.q) || 0;
  });
  await clickText(p, 'button', '购买加量包');
  const queued = await waitFor(async () => await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return !q.payBusy && q.pendingStoreCount === 1 && !q.payOpen;
  }), 10000);
  if (!queued) throw new Error('collections failed purchase was not queued');
  const pendingEntry = await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return q.readPendingStore()[0];
  });
  if (!pendingEntry || !pendingEntry.purchased_at) {
    throw new Error('pending entry missing purchased_at: ' + JSON.stringify(pendingEntry));
  }
  await p.click('button[aria-label="账号菜单"]');
  await sleep(250);
  await clickText(p, '.menu-item', '额度');
  const flushed = await waitFor(async () => await p.evaluate((before) => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return q.pendingStoreCount === 0 && q.quota &&
           ((q.quota.boost && q.quota.boost.q) || 0) >= before + 100;
  }, boostBefore), 10000);
  if (!flushed) throw new Error('collections queued purchase did not flush');
  const boostCalls = await p.evaluate(() => window.__nativeCalls.slice());
  if (boostCalls.filter(x => x === 'purchase:gcl_boost').length !== 1 ||
      !boostCalls.some(x => x.startsWith('fulfill:native-store:9P8RSXV8TR0V:'))) {
    throw new Error('collections boost flow wrong: ' + JSON.stringify(boostCalls));
  }

  // 3) 取凭证失败：付款后仍保留 pending，恢复后手动补记成功
  await setCollections(true);
  await p.evaluate(() => {
    window.__mockKeyFail = true;
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    q.payOpen = true;
    q.toast = '';
  });
  const boost2Before = await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return (q.quota.boost && q.quota.boost.q) || 0;
  });
  await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return q.buySku('gcl_boost');
  });
  const keyFailQueued = await waitFor(async () => await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return !q.payBusy && q.pendingStoreCount === 1 && (q.toast || '').includes('付款已完成');
  }), 8000);
  if (!keyFailQueued) throw new Error('collectionsKey failure lost paid purchase');
  await p.evaluate(() => {
    window.__mockKeyFail = false;
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return q.flushPendingStorePurchases(true);
  });
  const recovered = await waitFor(async () => await p.evaluate((before) => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return q.pendingStoreCount === 0 && q.quota &&
           ((q.quota.boost && q.quota.boost.q) || 0) >= before + 100;
  }, boost2Before), 10000);
  if (!recovered) throw new Error('pending purchase did not recover after collectionsKey restored');

  // 4) 启动同步：走 collections_key 并恢复订阅
  const syncRes = await p.evaluate(async () => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    const before = window.__nativeCalls.filter(x => x.startsWith('key:')).length;
    const r = await q.syncStorePurchases(true, true);
    const after = window.__nativeCalls.filter(x => x.startsWith('key:')).length;
    return { r, before, after };
  });
  if (!syncRes.r || !syncRes.r.ok || syncRes.r.items < 1 ||
      syncRes.r.active !== true || syncRes.after <= syncRes.before) {
    throw new Error('collections sync flow wrong: ' + JSON.stringify(syncRes));
  }

  // 5) 旧版客户端无 collectionsKey：提示更新并置为不可购买
  const oldClient = await p.evaluate(async () => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    delete window.__gclNativeStore.collectionsKey;
    await q.loadStoreProducts();
    return { available: q.storeAvailable, msg: q.storeMsg };
  });
  if (oldClient.available || !String(oldClient.msg || '').includes('版本过旧')) {
    throw new Error('old client not gated: ' + JSON.stringify(oldClient));
  }
  if (errors.length) throw new Error('page errors: ' + errors.join(' | '));
  await browser.close();
  await setCollections(false);
  console.log('PASS native store collections UI test');
})().catch(async e => {
  try { await fetch(BASE + '/api/_test/store_collections?on=0', { method: 'POST' }); } catch (_) {}
  console.error(e.message || e);
  process.exit(1);
});
