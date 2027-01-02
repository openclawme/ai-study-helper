/*
 * B1-1 today review immersive view regression:
 *  - homepage ring / start button opens immersive dialog
 *  - right answer -> feedback (solution toggle) -> next
 *  - skip removes item from today's queue, keeps skip count
 *  - finish (收尾) persists review session summary; close returns home ring update
 *  - mobile viewport has no horizontal overflow
 * 前提：隔离测试服务已在 8011/8031 运行，并已执行 seed_ui_user.py。
 */
const puppeteer = require('puppeteer-core');
const fs = require('fs');
const path = require('path');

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

async function loginCookie() {
  const r = await fetch(BASE + '/api/login', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username: USER, password: PASS })
  });
  if (!r.ok) throw new Error('login ' + r.status + '（先运行 seed_ui_user.py）');
  const [name, value] = r.headers.getSetCookie()[0].split(';')[0].split('=');
  return { name, value };
}

async function apiJson(cookie, path) {
  const r = await fetch(BASE + path, { headers: { Cookie: cookie.name + '=' + cookie.value } });
  if (!r.ok) throw new Error(path + ' HTTP ' + r.status);
  return r.json();
}

async function waitFor(fn, timeout = 10000, interval = 120) {
  const end = Date.now() + timeout;
  while (Date.now() < end) {
    try { if (await fn()) return true; } catch (e) {}
    await sleep(interval);
  }
  return false;
}

async function openPage(browser, cookie, width, height) {
  const p = await browser.newPage();
  await p.setViewport({ width, height, deviceScaleFactor: 1 });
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
    return q && q.items && q.items.length > 0 && q.stats && q.stats.total >= 5;
  }), 10000);
  return { p, errs };
}

(async () => {
  const cookie = await loginCookie();
  const initialStats = await apiJson(cookie, '/api/stats');
  const initRT = initialStats.review_today || {};
  check('stats includes review_today summary',
    initRT.planned >= 5 && initRT.completed === 0 && initRT.skipped === 0, initRT);

  const browser = await puppeteer.launch({
    executablePath: CHROME,
    args: ['--no-sandbox', '--disable-dev-shm-usage', '--accept-lang=zh-CN'],
    protocolTimeout: 60000
  });
  try {
    const { p, errs } = await openPage(browser, cookie, 1366, 850);
    // Homepage ring now shows today's completed/planned once there is a plan.
    const home = await p.evaluate(() => ({
      ring: document.querySelector('.dash-ring-label')?.innerText.replace(/\s+/g, ' ').trim(),
      startBtn: [...document.querySelectorAll('button')].some(b => (b.textContent || '').includes('开始今日复习'))
    }));
    check('homepage exposes start today review + completion ring',
      home.startBtn && /已完成\s*0\//.test(home.ring || ''), home);

    await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      q.openTodayReview();
    });
    const opened = await waitFor(async () => await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      const dlg = document.querySelector('[role="dialog"][aria-labelledby="today-review-title"]');
      return !!dlg && !q.todayReviewLoading && q.todayReviewPhase === 'review' && !!q.todayReviewItem;
    }), 8000);
    check('immersive today review dialog opens', opened, null);
    const first = await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      const dlg = document.querySelector('[role="dialog"][aria-labelledby="today-review-title"]');
      return {
        title: document.querySelector('#today-review-title')?.textContent.trim(),
        itemId: q.todayReviewItem.id,
        planned: q.todayReviewSummary.planned,
        remaining: q.todayReviewSummary.remaining,
        buttons: [...dlg.querySelectorAll('button')].map(b => (b.textContent || '').trim()),
        modalContainsFocus: !!(dlg && dlg.contains(document.activeElement)),
        overflowX: document.documentElement.scrollWidth > innerWidth
      };
    });
    check('dialog shows title, item, actions and focus trap',
      first.title === '今日复习' && first.planned >= 5 && first.remaining === first.planned
      && first.buttons.includes('我做对了') && first.buttons.includes('我做错了')
      && first.buttons.includes('跳过这题') && first.buttons.includes('收尾')
      && first.modalContainsFocus && !first.overflowX, first);

    // Mark right -> feedback phase with solution toggle -> next item
    await p.evaluate(() => {
      const b = [...document.querySelectorAll('[aria-labelledby="today-review-title"] button')]
        .find(x => (x.textContent || '').trim() === '我做对了');
      b.click();
    });
    const fb = await waitFor(async () => await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return q.todayReviewPhase === 'feedback' && q.todayReviewFeedback === 'right';
    }), 8000);
    check('right answer enters feedback phase', fb, null);
    const fbText = await p.evaluate(() => {
      const dlg = document.querySelector('[aria-labelledby="today-review-title"]');
      return { text: dlg.innerText, completed: document.querySelector('#app').__vue_app__._container._vnode.component.proxy.todayReviewSummary.completed };
    });
    check('feedback shows result and updated completed count',
      fbText.text.includes('做对了') && fbText.text.includes('下一题') && fbText.completed === 1, fbText);
    await p.evaluate(() => {
      const b = [...document.querySelectorAll('[aria-labelledby="today-review-title"] button')]
        .find(x => (x.textContent || '').trim() === '展开解题解析');
      if (b) b.click();
    });
    await sleep(150);
    const solOpen = await p.evaluate(() => {
      const dlg = document.querySelector('[aria-labelledby="today-review-title"]');
      return [...dlg.querySelectorAll('button')].some(b => (b.textContent || '').trim() === '收起解析');
    });
    check('solution toggle opens in feedback', solOpen, null);
    const beforeNextId = first.itemId;
    await p.evaluate(() => {
      const b = [...document.querySelectorAll('[aria-labelledby="today-review-title"] button')]
        .find(x => (x.textContent || '').trim() === '下一题');
      b.click();
    });
    const nextReady = await waitFor(async () => await p.evaluate((prevId) => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return q.todayReviewPhase === 'review' && q.todayReviewItem && q.todayReviewItem.id !== prevId
        && q.todayReviewSummary.completed === 1 && q.todayReviewSummary.remaining === q.todayReviewSummary.planned - 1;
    }, beforeNextId), 8000);
    check('next question loads and summary updates', nextReady, null);

    // Skip current -> skipped=1, remaining decreases
    const skipId = await p.evaluate(() => document.querySelector('#app').__vue_app__._container._vnode.component.proxy.todayReviewItem.id);
    await p.evaluate(() => {
      const b = [...document.querySelectorAll('[aria-labelledby="today-review-title"] button')]
        .find(x => (x.textContent || '').trim() === '跳过这题');
      b.click();
    });
    const skipped = await waitFor(async () => await p.evaluate((id) => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return q.todayReviewPhase === 'review' && q.todayReviewSummary.skipped === 1
        && q.todayReviewSummary.remaining === q.todayReviewSummary.planned - 2
        && q.todayReviewItem && q.todayReviewItem.id !== id;
    }, skipId), 8000);
    check('skip advances queue without completing item', skipped, null);

    // Finish -> summary screen, persisted session
    await p.evaluate(() => {
      const b = [...document.querySelectorAll('[aria-labelledby="today-review-title"] button')]
        .find(x => (x.textContent || '').trim() === '收尾');
      b.click();
    });
    const summaryShown = await waitFor(async () => await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return q.todayReviewPhase === 'summary' && !!q.todayReviewSummary.finished_at;
    }), 8000);
    check('finish shows summary with finished_at', summaryShown, null);
    const sumText = await p.evaluate(() => {
      const dlg = document.querySelector('[aria-labelledby="today-review-title"]');
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      const s = q.todayReviewSummary || {};
      return { text: dlg.innerText, completed: s.completed, skipped: s.skipped,
               planned: s.planned, remaining: s.remaining, finished_at: s.finished_at };
    });
    check('summary displays completed/planned/skipped',
      sumText.text.includes('已完成') && sumText.text.includes('计划') && sumText.text.includes('跳过')
      && sumText.completed === 1 && sumText.skipped === 1
      && sumText.remaining === sumText.planned - 2 && !!sumText.finished_at, sumText);
    const apiAfter = await apiJson(cookie, '/api/review/today');
    check('backend persisted session summary',
      apiAfter.summary.completed === 1 && apiAfter.summary.skipped === 1
      && !!apiAfter.summary.finished_at && apiAfter.summary.remaining === sumText.remaining,
      apiAfter.summary);

    // Close via 完成 -> ring reflects updated progress
    await p.evaluate(() => {
      const dlg = document.querySelector('[aria-labelledby="today-review-title"]');
      const b = [...dlg.querySelectorAll('button')].find(x => (x.textContent || '').trim() === '完成');
      b.click();
    });
    const closed = await waitFor(async () => await p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return !q.todayReviewOpen;
    }), 5000);
    check('summary close returns to library', closed, null);
    await sleep(300);
    const home2 = await p.evaluate(() => ({
      ring: document.querySelector('.dash-ring-label')?.innerText.replace(/\s+/g, ' ').trim(),
      errors: []
    }));
    check('homepage ring reflects completed/planned', /已完成\s*1\//.test(home2.ring || ''), home2);
    const statsAfter = await apiJson(cookie, '/api/stats');
    check('stats reflects today completion',
      statsAfter.review_today.completed === 1 && statsAfter.review_today.skipped === 1
      && statsAfter.total >= 5, statsAfter.review_today);
    check('desktop no browser errors', errs.length === 0, errs);
    await p.close();

    // Mobile overflow check
    const m = await openPage(browser, cookie, 390, 844);
    await m.p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      q.openTodayReview();
    });
    await waitFor(async () => await m.p.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      return q.todayReviewOpen && !q.todayReviewLoading;
    }), 8000);
    const mob = await m.p.evaluate(() => ({
      overflowX: document.documentElement.scrollWidth > innerWidth,
      dialog: !!document.querySelector('[role="dialog"][aria-labelledby="today-review-title"]'),
      closeVisible: [...document.querySelectorAll('[aria-labelledby="today-review-title"] button')]
        .some(b => b.getAttribute('aria-label') === '关闭')
    }));
    check('mobile today review fits viewport', mob.dialog && mob.closeVisible && !mob.overflowX, mob);
    check('mobile no browser errors', m.errs.length === 0, m.errs);
    await m.p.close();
  } finally {
    await browser.close();
  }
  console.log('PASS today review UI test (' + (checks.length + 0) + ' checks)');
})().catch(e => {
  console.error(e.stack || e);
  process.exit(1);
});
