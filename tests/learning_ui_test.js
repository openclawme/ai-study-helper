/*
 * 学习功能 UI 回归：错因标签、自评把握、数据导出入口。
 * 前提：隔离测试服务在 8011 运行，且已执行 seed_ui_user.py。
 */
const puppeteer = require('puppeteer-core');
const path = require('path');
const CHROME = process.env.CHROME_PATH || '/usr/bin/chromium';
const BASE = process.env.GCL_TEST_BASE || 'http://127.0.0.1:8011';
const USER = process.env.GCL_TEST_USER || 'uitest';
const PASS = process.env.GCL_TEST_PASS || 'TestPass123!';
const sleep = ms => new Promise(r => setTimeout(r, ms));

(async () => {
  const lr = await fetch(BASE + '/api/login', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username: USER, password: PASS })
  });
  if (!lr.ok) throw new Error('login ' + lr.status);
  const cookie = lr.headers.getSetCookie()[0].split(';')[0];
  const hdr = { Cookie: cookie, 'Content-Type': 'application/json' };
  const list = await (await fetch(BASE + '/api/mistakes', { headers: hdr })).json();
  const item = (list.items || []).find(x => ((x.title || '') + (x.clean_text || '')).includes('已知抛物线'))
    || (list.items || [])[0];
  if (!item) throw new Error('no item');
  // 生成一条变式题，供自评把握 UI 测试
  const vr = await fetch(BASE + `/api/variant/${item.id}`, { method: 'POST', headers: hdr });
  if (!vr.ok) throw new Error('variant ' + vr.status);

  const [name, value] = cookie.split('=');
  const browser = await puppeteer.launch({
    executablePath: CHROME, args: ['--no-sandbox', '--disable-dev-shm-usage', '--accept-lang=zh-CN']
  });
  const p = await browser.newPage();
  await p.setViewport({ width: 1366, height: 850 });
  await p.setCookie({ name, value, domain: '127.0.0.1', path: '/' });
  await p.setCookie({ name: 'gcl_lang', value: 'zh-CN', domain: '127.0.0.1', path: '/' });
  const errors = [];
  p.on('pageerror', e => errors.push(e.message));
  await p.goto(BASE + '/', { waitUntil: 'networkidle2' });
  await p.waitForSelector('article.shell-card');
  await sleep(300);

  await p.evaluate((id) => {
    const card = [...document.querySelectorAll('article.shell-card')]
      .find(c => c.innerText.includes('已知抛物线'));
    if (card) card.click();
  }, item.id);
  await p.waitForSelector('.detail-head-main');
  await sleep(400);

  // 展开分析，点错因标签
  const openAnalysis = await p.evaluate(() => {
    const b = document.querySelector('.analysis-sheet button');
    if (b) b.click();
    return !!b;
  });
  if (!openAnalysis) throw new Error('analysis card missing');
  await sleep(250);
  const tagState = await p.evaluate(() => {
    const b = [...document.querySelectorAll('.analysis-sheet button')]
      .find(x => (x.textContent || '').trim() === '概念不清');
    if (!b) return null;
    b.click();
    return true;
  });
  if (!tagState) throw new Error('error tag chip missing');
  await sleep(500);
  const afterTag = await p.evaluate(async () => {
    const r = await fetch('/api/mistakes');
    const d = await r.json();
    return (d.items || []).some(x => (x.error_tags || []).includes('concept'));
  });
  if (!afterTag) throw new Error('error tag was not saved');

  // 变式题区域：展开并选择“不确定/猜的”，点“我做对了”
  const varOpen = await p.evaluate(() => {
    const b = [...document.querySelectorAll('button')]
      .find(x => (x.textContent || '').includes('举一反三'));
    if (b) b.click();
    return !!b;
  });
  if (!varOpen) throw new Error('variant header missing');
  await sleep(400);
  const conf = await p.evaluate(() => {
    const low = [...document.querySelectorAll('.conf-chip')]
      .find(x => (x.textContent || '').includes('不确定'));
    if (!low) return false;
    low.click();
    return true;
  });
  if (!conf) throw new Error('confidence chip missing');
  await sleep(150);
  const marked = await p.evaluate(() => {
    const b = [...document.querySelectorAll('button')]
      .find(x => (x.textContent || '').includes('我做对了'));
    if (!b) return false;
    b.click();
    return true;
  });
  if (!marked) throw new Error('mark variant button missing');
  await sleep(700);
  const summary = await p.evaluate(async () => {
    const r = await fetch('/api/learning/summary');
    return await r.json();
  });
  if (!(summary.reviewed_7d >= 1 && summary.concepts.length >= 1)) {
    throw new Error('learning summary not updated: ' + JSON.stringify(summary));
  }

  // 账号菜单里有数据导出入口
  await p.click('button[aria-label="账号菜单"]');
  await sleep(250);
  const hasExport = await p.evaluate(() => document.body.innerText.includes('导出我的数据'));
  if (!hasExport) throw new Error('export data menu item missing');
  await p.keyboard.press('Escape');

  if (errors.length) throw new Error('page errors: ' + errors.join('; '));
  console.log('PASS learning UI test', { tags: 'concept', reviewed_7d: summary.reviewed_7d });
  await browser.close();
})().catch(e => { console.error('FAIL', e.message); process.exit(1); });
