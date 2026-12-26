/*
 * 原生 Store 支付桥 UI 回归（mock window.__gclNativeStore）：
 *  - 商品/价格读取走原生桥
 *  - 购买成功入账
 *  - 入账网络失败时凭证落本地，重新进入付费墙自动补记（不重复购买）
 *  - 恢复购买走原生 restore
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
  const browser = await puppeteer.launch({
    executablePath: CHROME, args: ['--no-sandbox', '--disable-dev-shm-usage', '--accept-lang=zh-CN']
  });
  const p = await browser.newPage();
  await p.setViewport({ width: 1366, height: 850 });
  const errors = [];
  p.on('pageerror', e => errors.push('pageerror: ' + e.message));
  await p.evaluateOnNewDocument(() => {
    window.__nativeCalls = [];
    window.__mockOwned = false;
    window.__mockOwnedAsError = false;
    window.__mockFulfillFail = false;
    window.__gclNativeStore = {
      version: 1,
      isAvailable: async () => {
        window.__nativeCalls.push('available');
        return { ok: true, owned: window.__mockOwned ? ['gcl_pro_monthly'] : [], prices: {
          gcl_pro_monthly: '¥29.90', gcl_pro_max_monthly: '¥59.90', gcl_boost: '¥12.90'
        } };
      },
      purchase: async (sku) => {
        window.__nativeCalls.push('purchase:' + sku);
        if (window.__mockOwnedAsError && sku !== 'gcl_boost') {
          return { ok: false, status: 'Exception', error: 'PUR-UserAlreadyOwnsContent' };
        }
        if (window.__mockOwned && sku !== 'gcl_boost') {
          return { ok: false, status: 'AlreadyPurchased', alreadyOwned: true, error: '该商品已拥有' };
        }
        return { ok: true, status: 'Succeeded', fulfilled: sku !== 'gcl_boost',
                 needsFulfill: sku === 'gcl_boost',
                 token: 'verified:native-ui-' + sku + '-' + Date.now() };
      },
      fulfill: async (token) => {
        window.__nativeCalls.push('fulfill:' + token);
        if (window.__mockFulfillFail) return { ok: false, error: 'mock fulfill fail' };
        return { ok: true, fulfilled: true };
      },
      restore: async () => {
        window.__nativeCalls.push('restore');
        return { ok: true, items: window.__mockOwned
          ? [{ itemId: 'gcl_pro_monthly', purchaseToken: 'verified:native-license:gcl_pro_monthly' }]
          : [] };
      }
    };
  });
  await p.setCookie({ name: cookie.name, value: cookie.value, domain: '127.0.0.1', path: '/' });
  await p.setCookie({ name: 'gcl_lang', value: 'zh-CN', domain: '127.0.0.1', path: '/' });
  await p.goto(BASE + '/', { waitUntil: 'networkidle2' });
  await p.waitForSelector('header h1', { timeout: 10000 });
  await sleep(500);
  const base = await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return { me: q.me, isGuest: q.isGuest, storeMode: q.storeMode };
  });
  if (base.me !== USER || base.isGuest || !base.storeMode) {
    throw new Error('unexpected user state: ' + JSON.stringify(base));
  }
  // 打开额度/付费墙
  await p.click('button[aria-label="账号菜单"]');
  await sleep(250);
  await clickText(p, '.menu-item', '额度');
  const loaded = await waitFor(async () => await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return q.payOpen && q.storeNative && q.storeAvailable && Object.keys(q.storePrices).length === 3;
  }), 8000);
  if (!loaded) throw new Error('native store products did not load');
  const priceText = await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return q.priceFor(q.payPlans[0]);
  });
  if (!priceText.includes('29.90')) throw new Error('native price not shown: ' + priceText);
  // 1) 原生购买 Pro
  await clickText(p, 'button', '开通 Pro');
  const proOk = await waitFor(async () => await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return !q.payBusy && q.quota && q.quota.plan === 'pro' && !q.payOpen;
  }), 10000);
  if (!proOk) throw new Error('native pro purchase did not activate');
  const afterPro = await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return { calls: window.__nativeCalls.slice(), pending: q.readPendingStore().length,
             toast: q.toast };
  });
  if (!afterPro.calls.includes('purchase:gcl_pro_monthly') || afterPro.pending !== 0) {
    throw new Error('pro purchase state wrong: ' + JSON.stringify(afterPro));
  }
  // 2) 再次打开，模拟网络失败购买加量包 → 凭证排队 → 再次打开自动补记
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
  if (!queued) throw new Error('failed purchase was not queued locally');
  const pendingSnapshot = await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return q.readPendingStore();
  });
  if (pendingSnapshot.length !== 1 || pendingSnapshot[0].sku !== 'gcl_boost') {
    throw new Error('pending entry wrong: ' + JSON.stringify(pendingSnapshot));
  }
  // 重新打开付费墙：openPaywall 自动 flush 队列
  await p.click('button[aria-label="账号菜单"]');
  await sleep(250);
  await clickText(p, '.menu-item', '额度');
  const flushed = await waitFor(async () => await p.evaluate((before) => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return q.pendingStoreCount === 0 && q.quota &&
           ((q.quota.boost && q.quota.boost.q) || 0) >= before + 100;
  }, boostBefore), 10000);
  if (!flushed) throw new Error('queued purchase did not flush on reopen');
  const boostCallStats = await p.evaluate(() => {
    const calls = window.__nativeCalls || [];
    return { boosts: calls.filter(x => x === 'purchase:gcl_boost').length,
             fulfills: calls.filter(x => x.startsWith('fulfill:')).length };
  });
  if (boostCallStats.boosts !== 1) throw new Error('boost purchased more than once: ' + JSON.stringify(boostCallStats));
  if (boostCallStats.fulfills !== 1) throw new Error('boost fulfillment not called after backend grant: ' + JSON.stringify(boostCallStats));
  // 3) 恢复购买
  await clickText(p, 'button', '恢复购买');
  const restored = await waitFor(async () => await p.evaluate(() => {
    const calls = window.__nativeCalls || [];
    return calls.filter(x => x === 'restore').length >= 2;
  }), 8000);
  if (!restored) throw new Error('native restore not called');
  // 4) 已拥有订阅：按钮变为同步权益；点击不拉起收银台，直接恢复并提示已生效
  await p.evaluate(() => {
    window.__mockOwned = true;
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return q.loadStoreProducts();
  });
  const ownedLoaded = await waitFor(async () => await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return q.storeOwned.includes('gcl_pro_monthly');
  }), 5000);
  if (!ownedLoaded) throw new Error('owned subscription not reflected in products');
  const beforeOwned = await p.evaluate(() => window.__nativeCalls.slice());
  await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return q.buySku('gcl_pro_monthly');
  });
  const ownedHandled = await waitFor(async () => await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return !q.payBusy && (q.toast || '').includes('您已拥有该会员');
  }), 8000);
  if (!ownedHandled) throw new Error('already-owned subscription not handled');
  const afterOwned = await p.evaluate(() => ({
    calls: window.__nativeCalls.slice(),
    pending: document.querySelector('#app').__vue_app__._container._vnode.component.proxy.pendingStoreCount
  }));
  const newCalls = afterOwned.calls.slice(beforeOwned.length);
  if (newCalls.some(x => x === 'purchase:gcl_pro_monthly') || !newCalls.includes('restore')) {
    throw new Error('already-owned should restore without opening checkout: ' + JSON.stringify(newCalls));
  }
  if (afterOwned.pending !== 0) throw new Error('pending queue should stay empty');
  // 5) 旧版原生壳可能把 PUR-UserAlreadyOwnsContent 作为错误文本返回 → 也要识别为已拥有并同步
  await p.evaluate(() => {
    window.__mockOwned = false;
    window.__mockOwnedAsError = true;
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    q.storeOwned = [];
    q.payOpen = true;
    q.toast = '';
    return q.buySku('gcl_pro_monthly');
  });
  const purHandled = await waitFor(async () => await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return !q.payBusy && (q.toast || '').includes('您已拥有该会员');
  }), 8000);
  if (!purHandled) throw new Error('PUR-UserAlreadyOwnsContent was not handled as owned');
  if (errors.length) throw new Error('page errors: ' + errors.join(' | '));
  await browser.close();
  console.log('PASS native store UI test');
})().catch(e => { console.error(e.message || e); process.exit(1); });
