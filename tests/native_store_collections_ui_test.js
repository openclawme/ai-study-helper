/*
 * 原生 Store Collections 验证链路 UI 回归（隔离测试服务 + mock 原生桥）：
 *  - collections 模式下先获取 key 并预检，再拉起付款窗口
 *  - 购买成功入账并发放权益；服务端履约成功时不重复调用原生 fulfill
 *  - 入账网络失败本地排队，重开付费墙自动补记且只购买一次
 *  - 服务端 consume 失败时回退原生 fulfill
 *  - AlreadyOwnsContent：恢复未入账/未核销的加量包并允许继续购买多个
 *  - collectionsKey 预检失败时不发起付款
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
  const cookieHeader = cookie.name + '=' + cookie.value;
  async function testPost(path) {
    const r = await fetch(BASE + path, { method: 'POST', headers: { Cookie: cookieHeader } });
    if (!r.ok) throw new Error('test endpoint ' + path + ' failed: ' + r.status + ' ' + (await r.text()).slice(0, 200));
    return r.json();
  }
  async function setCollections(on, consume = 1) {
    return testPost('/api/_test/store_collections?on=' + (on ? '1' : '0') + '&consume=' + consume);
  }
  const addSub = () => testPost('/api/_test/store_collections_add_sub');
  const addBoost = () => testPost('/api/_test/store_collections_add_boost');
  await setCollections(true, 1);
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
    window.__mockAlreadyOwns = false;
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
        if (window.__mockAlreadyOwns) {
          return { ok: false, status: 'AlreadyPurchased', alreadyOwned: true, error: '您似乎已拥有它' };
        }
        return { ok: true, status: 'Succeeded', fulfilled: sku !== 'gcl_boost',
                 needsFulfill: sku === 'gcl_boost', token: 'native-mock-' + sku };
      },
      collectionsKey: async (serviceTicket, publisherUserId) => {
        if (window.__mockKeyFail) return { ok: false, error: 'mock key fail' };
        window.__nativeCalls.push('key:' + serviceTicket + ':' + publisherUserId);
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
  // 1) 购买 Pro：collectionsKey 预检 → /api/store/purchase → quota
  await p.click('button[aria-label="账号菜单"]');
  await sleep(250);
  await clickText(p, '.menu-item', '额度');
  const loaded = await waitFor(async () => await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return q.payOpen && q.storeNative && q.storeAvailable && Object.keys(q.storePrices).length === 3;
  }), 8000);
  if (!loaded) throw new Error('store products did not load');
  await addSub();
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
  const keyIdx = proState.calls.findIndex(x => x.startsWith('key:'));
  const buyProIdx = proState.calls.indexOf('purchase:gcl_pro_monthly');
  if (!proState.calls.includes('key:fake-collections-ticket:gcl-user') ||
      keyIdx < 0 || buyProIdx < 0 || keyIdx > buyProIdx || proState.pending !== 0) {
    throw new Error('collections pro flow wrong: ' + JSON.stringify(proState));
  }

  // 2) 网络失败购买加量包：排队 → 重开付费墙补记；服务端履约成功后不再调用原生 fulfill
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
  await addBoost();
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
      boostCalls.some(x => x.startsWith('fulfill:'))) {
    throw new Error('collections server-fulfilled boost flow wrong: ' + JSON.stringify(boostCalls));
  }

  // 3) 服务端 consume 失败：前端回退原生 fulfill
  await setCollections(true, 0);
  await addBoost();
  await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    q.payOpen = true; q.toast = '';
  });
  const boost3Before = await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return (q.quota.boost && q.quota.boost.q) || 0;
  });
  await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return q.buySku('gcl_boost');
  });
  const fallbackOk = await waitFor(async () => await p.evaluate((before) => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    const calls = window.__nativeCalls || [];
    return !q.payBusy && q.pendingStoreCount === 0 && q.quota &&
           ((q.quota.boost && q.quota.boost.q) || 0) >= before + 100 &&
           calls.some(x => x.startsWith('fulfill:native-store:9P8RSXV8TR0V:'));
  }, boost3Before), 10000);
  if (!fallbackOk) throw new Error('native fulfill fallback not exercised');

  // 4) 商店报已拥有：同步恢复未入账加量包并核销；随后可继续购买第二个
  await setCollections(true, 1);
  await addBoost();
  await p.evaluate(() => {
    window.__mockAlreadyOwns = true;
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    q.payOpen = true; q.toast = '';
  });
  const boost4Before = await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return (q.quota.boost && q.quota.boost.q) || 0;
  });
  await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return q.buySku('gcl_boost');
  });
  const recovered = await waitFor(async () => await p.evaluate((before) => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return !q.payBusy && q.pendingStoreCount === 0 && q.quota &&
           ((q.quota.boost && q.quota.boost.q) || 0) >= before + 100 &&
           (q.toast || '').includes('已补记');
  }, boost4Before), 10000);
  if (!recovered) throw new Error('already-owned boost was not recovered from sync');
  // 新购买一笔加量包（测试服务新增一笔未核销商品）
  await addBoost();
  const boost4Mid = await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return (q.quota.boost && q.quota.boost.q) || 0;
  });
  await p.evaluate(() => {
    window.__mockAlreadyOwns = false;
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    q.payOpen = true; q.toast = '';
    return q.buySku('gcl_boost');
  });
  const secondBuy = await waitFor(async () => await p.evaluate((before) => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return !q.payBusy && q.pendingStoreCount === 0 && q.quota &&
           ((q.quota.boost && q.quota.boost.q) || 0) >= before + 100;
  }, boost4Mid), 10000);
  if (!secondBuy) {
    const dbg = await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return { busy: q.payBusy, pending: q.pendingStoreCount, pendingList: q.readPendingStore(),
               quota: q.quota && q.quota.boost, toast: q.toast, calls: window.__nativeCalls.slice() };
    });
    throw new Error('second boost purchase after recovery failed: ' + JSON.stringify(dbg));
  }

  // 5) collectionsKey 预检失败：不得拉起付款窗口、不得留 pending
  const preflight = await p.evaluate(async () => {
    window.__mockKeyFail = true;
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    q.payOpen = true; q.toast = '';
    const before = window.__nativeCalls.filter(x => x === 'purchase:gcl_boost').length;
    await q.buySku('gcl_boost');
    const after = window.__nativeCalls.filter(x => x === 'purchase:gcl_boost').length;
    return { before, after, pending: q.pendingStoreCount, toast: q.toast || '' };
  });
  if (preflight.after !== preflight.before || preflight.pending !== 0 ||
      !preflight.toast.includes('商店内购暂时不可用')) {
    throw new Error('preflight key failure charged or queued purchase: ' + JSON.stringify(preflight));
  }
  await p.evaluate(() => { window.__mockKeyFail = false; });

  // 6) 启动同步：走 collections_key 并恢复订阅
  await addSub();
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

  // 7) 旧版客户端无 collectionsKey：提示更新并置为不可购买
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
