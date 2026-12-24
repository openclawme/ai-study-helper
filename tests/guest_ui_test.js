/*
 * 体验账号 + 简化注册 / 验证码登录 UI 回归。
 * 前提：隔离测试服务在 8011 运行；邮箱验证码写入 .artifacts/outbox.jsonl。
 */
const puppeteer = require('puppeteer-core');
const fs = require('fs');
const path = require('path');
const CHROME = process.env.CHROME_PATH || '/usr/bin/chromium';
const BASE = process.env.GCL_TEST_BASE || 'http://127.0.0.1:8011';
const OUT = process.env.GCL_TEST_OUT || path.join(__dirname, '.artifacts');
const OUTBOX = path.join(OUT, 'outbox.jsonl');
const sleep = ms => new Promise(r => setTimeout(r, ms));

function outboxMark() {
  try { return fs.readFileSync(OUTBOX, 'utf8').length; } catch (e) { return 0; }
}
async function mailCode(to, mark) {
  for (let i = 0; i < 60; i++) {
    let text = '';
    try { text = fs.readFileSync(OUTBOX, 'utf8').slice(mark); } catch (e) {}
    for (const line of text.split('\n').reverse()) {
      try {
        const o = JSON.parse(line);
        if (o.to !== to) continue;
        const m = /(?:验证码|code)[^0-9]{0,10}([0-9]{6})/i.exec(o.body || '') ||
                  /\b([0-9]{6})\b/.exec(o.body || '');
        if (m) return m[1];
      } catch (e) {}
    }
    await sleep(150);
  }
  throw new Error('mail code not found for ' + to);
}
async function waitFor(fn, timeout = 10000, interval = 150) {
  const end = Date.now() + timeout;
  while (Date.now() < end) {
    try { if (await fn()) return true; } catch (e) { /* 导航中执行上下文会短暂销毁 */ }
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

(async () => {
  const browser = await puppeteer.launch({
    executablePath: CHROME, args: ['--no-sandbox', '--disable-dev-shm-usage', '--accept-lang=zh-CN']
  });
  const errors = [];

  // ---------- 1) 游客一键体验 → 绑定手机号/邮箱 ----------
  const p = await browser.newPage();
  await p.setViewport({ width: 1366, height: 850 });
  p.on('pageerror', e => errors.push('guest: ' + e.message));
  await p.setCookie({ name: 'gcl_lang', value: 'zh-CN', domain: '127.0.0.1', path: '/' });
  await p.goto(BASE + '/login', { waitUntil: 'networkidle2' });
  await sleep(350);
  const hasGuest = await p.evaluate(() => {
    const b = document.getElementById('guest-btn');
    return !!(b && b.getBoundingClientRect().height > 20 && b.innerText.includes('先体验'));
  });
  if (!hasGuest) throw new Error('guest trial button missing');
  await p.click('#guest-btn');
  const entered = await waitFor(async () => await p.evaluate(() => {
    const q = document.querySelector('#app')?.__vue_app__?._container?._vnode?.component?.proxy;
    return !!(q && q.me && q.isGuest);
  }), 10000);
  if (!entered) throw new Error('guest did not enter app');
  await sleep(500);
  const guestState = await p.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return { me: q.me,
             banner: !!document.querySelector('.guest-banner'),
             bannerText: document.querySelector('.guest-banner')?.innerText || '',
             limited: !!(q.quota && q.quota.limits && q.quota.limits.free && q.quota.limits.free.q === 5) };
  });
  if (!guestState.banner || !guestState.bannerText.includes('体验账号') || !guestState.limited) {
    throw new Error('guest banner/quota missing: ' + JSON.stringify(guestState));
  }
  const guestName = guestState.me;
  await p.click('button[aria-label="账号菜单"]');
  await sleep(250);
  // 查看额度：未用过的体验账号应显示剩余数量，而不是「已用完」
  await clickText(p, '.menu-item', '体验额度');
  await sleep(200);
  const quotaInfo = await p.evaluate(() => {
    const box = document.querySelector('[aria-labelledby="guest-bind-title"]');
    return box ? box.innerText : '';
  });
  if (!quotaInfo.includes('当前体验额度剩余') || quotaInfo.includes('体验额度已用完')) {
    throw new Error('guest quota view wrong: ' + quotaInfo.slice(0, 160));
  }
  await p.evaluate(() => {
    const b = document.querySelector('[aria-labelledby="guest-bind-title"] button[aria-label="关闭"]');
    if (b) b.click();
  });
  await sleep(150);
  // 退出登录后再点「先体验」：必须回到同一个体验账号
  await p.evaluate(async () => { await fetch('/api/logout', { method: 'POST' }); });
  await p.goto(BASE + '/login', { waitUntil: 'networkidle2' });
  await sleep(300);
  await p.click('#guest-btn');
  const resumed = await waitFor(async () => await p.evaluate((name) => {
    const q = document.querySelector('#app')?.__vue_app__?._container?._vnode?.component?.proxy;
    return !!(q && q.me === name && q.isGuest);
  }, guestName), 10000);
  if (!resumed) throw new Error('guest resume did not keep same account');
  await sleep(300);
  await p.click('button[aria-label="账号菜单"]');
  await sleep(250);
  const menuHasBind = await p.evaluate(() => document.body.innerText.includes('绑定手机号 / 邮箱'));
  if (!menuHasBind) throw new Error('guest bind menu item missing');
  await clickText(p, '.menu-item', '绑定手机号 / 邮箱');
  await p.waitForSelector('#guest-bind-account', { timeout: 3000 });
  const bindEmail = 'guestui_' + Date.now() + '@example.com';
  await p.type('#guest-bind-account', bindEmail);
  const mark1 = outboxMark();
  await p.evaluate(() => {
    const btns = [...document.querySelectorAll('[aria-labelledby="guest-bind-title"] button')];
    const b = btns.find(x => (x.textContent || '').includes('发送验证码'));
    if (b) b.click();
  });
  await sleep(350);
  const code1 = await mailCode(bindEmail, mark1);
  if (!(await p.$('#guest-bind-code'))) throw new Error('guest bind code input missing');
  await p.type('#guest-bind-code', code1);
  await p.evaluate(() => {
    const btns = [...document.querySelectorAll('[aria-labelledby="guest-bind-title"] button')];
    const b = btns.find(x => (x.textContent || '').includes('确认绑定并保存'));
    if (b) b.click();
  });
  const upgraded = await waitFor(async () => await p.evaluate(() => {
    const q = document.querySelector('#app')?.__vue_app__?._container?._vnode?.component?.proxy;
    return !!(q && q.me && q.isGuest === false);
  }), 10000);
  if (!upgraded) throw new Error('guest bind did not upgrade');
  await sleep(350);
  const stillBanner = await p.evaluate(() => !!document.querySelector('.guest-banner'));
  if (stillBanner) throw new Error('guest banner still visible after bind');
  await p.close();

  // ---------- 2) 快速注册（只填手机号/邮箱） + 验证码登录 ----------
  const b2 = await puppeteer.launch({
    executablePath: CHROME, args: ['--no-sandbox', '--disable-dev-shm-usage', '--accept-lang=zh-CN']
  });
  const q = await b2.newPage();
  await q.setViewport({ width: 1366, height: 850 });
  q.on('pageerror', e => errors.push('quick: ' + e.message));
  await q.setCookie({ name: 'gcl_lang', value: 'zh-CN', domain: '127.0.0.1', path: '/' });
  await q.goto(BASE + '/login', { waitUntil: 'networkidle2' });
  await sleep(350);
  await q.click('#tab-reg');
  await sleep(200);
  const regFields = await q.evaluate(() => {
    const vis = el => !!(el && el.getBoundingClientRect().width > 0 && el.getBoundingClientRect().height > 0);
    return { u: vis(document.querySelector('#u')), p: vis(document.querySelector('#p')),
             ph: vis(document.querySelector('#ph')) };
  });
  if (regFields.u || regFields.p || !regFields.ph) {
    throw new Error('quick register fields wrong: ' + JSON.stringify(regFields));
  }
  const qEmail = 'quickui_' + Date.now() + '@example.com';
  await q.type('#ph', qEmail);
  const mark2 = outboxMark();
  await q.click('#b');
  await waitFor(async () => await q.evaluate(() => {
    const el = document.querySelector('#cd');
    return !!(el && el.getBoundingClientRect().width > 0);
  }), 6000);
  const code2 = await mailCode(qEmail, mark2);
  await q.type('#cd', code2);
  await q.click('#b');
  const qEntered = await waitFor(async () => await q.evaluate(() => !!document.querySelector('header h1')), 10000);
  if (!qEntered) throw new Error('quick register did not enter app');
  await sleep(400);
  const qSess = await q.evaluate(async () => (await fetch('/api/session')).json());
  if (!qSess.ok || qSess.is_guest || qSess.has_password || !String(qSess.username || '').startsWith('u_')) {
    throw new Error('quick register session wrong: ' + JSON.stringify(qSess));
  }

  // 验证码登录：回登录页 → 切到验证码登录 → 收码 → 登录
  await q.goto(BASE + '/login', { waitUntil: 'networkidle2' });
  await sleep(300);
  await q.click('#alt-login-link');
  await sleep(200);
  await q.type('#ph', qEmail);
  const mark3 = outboxMark();
  await q.click('#b');
  await waitFor(async () => await q.evaluate(() => {
    const el = document.querySelector('#cd');
    return !!(el && el.getBoundingClientRect().width > 0);
  }), 6000);
  const code3 = await mailCode(qEmail, mark3);
  await q.type('#cd', code3);
  await q.click('#b');
  const otpEntered = await waitFor(async () => await q.evaluate(() => !!document.querySelector('header h1')), 10000);
  if (!otpEntered) throw new Error('OTP login did not enter app');
  await sleep(350);
  const otpSess = await q.evaluate(async () => (await fetch('/api/session')).json());
  if (otpSess.username !== qSess.username) {
    throw new Error('OTP login wrong user: ' + JSON.stringify(otpSess));
  }
  await q.close();
  await b2.close();
  await browser.close();

  if (errors.length) throw new Error('page errors: ' + errors.join('; '));
  console.log('PASS guest/quick-register/OTP UI test');
})().catch(e => { console.error('FAIL', e.message); process.exit(1); });
