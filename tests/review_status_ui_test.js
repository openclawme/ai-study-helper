/*
 * W1-4 review-status regression:
 *  - /api/mistakes exposes solution.review_status=needs_review (verified=false)
 *  - detail header shows the "待核对" badge
 *  - /explain.html shows warning box + needs-review disclaimer (zh & en), not the verified disclaimer
 *  - stale/old verified disclaimer is never used for needs_review
 * 前提：隔离测试服务已在 8011/8031 运行，并已执行 seed_ui_user.py。
 */
const puppeteer = require('puppeteer-core');
const path = require('path');
const { execFileSync } = require('child_process');

const CHROME = process.env.CHROME_PATH || '/usr/bin/chromium';
const BASE = process.env.GCL_TEST_BASE || 'http://127.0.0.1:8011';
const USER = process.env.GCL_TEST_USER || 'uitest';
const PASS = process.env.GCL_TEST_PASS || 'TestPass123!';
const TEST_DIR = process.env.GCL_TEST_DIR || path.join(__dirname, '.artifacts');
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

function updateSolution(mid, solution) {
  const py = [
    'import json, os, sqlite3, sys',
    'db = os.path.join(os.environ["GCL_TEST_DIR"], "api.db")',
    'conn = sqlite3.connect(db)',
    'val = "" if sys.argv[2] == "__NULL__" else json.dumps(json.loads(sys.argv[2]), ensure_ascii=False)',
    'conn.execute("UPDATE mistakes SET solution_json=? WHERE id=?", (val, int(sys.argv[1])))',
    'conn.commit(); conn.close()'
  ].join('\n');
  execFileSync('python3', ['-c', py, String(mid), solution === null ? '__NULL__' : JSON.stringify(solution)], {
    env: Object.assign({}, process.env, { GCL_TEST_DIR: TEST_DIR })
  });
}

(async () => {
  const cookie = await loginCookie();
  const cookieHeader = `${cookie.name}=${cookie.value}`;
  const listResp = await fetch(BASE + '/api/mistakes', { headers: { Cookie: cookieHeader } });
  check('mistakes api ok', listResp.ok, listResp.status);
  const list = await listResp.json();
  const item = (list.items || [])[0];
  check('seed item present', !!item && !!item.id, list);
  const mid = item.id;

  const solution = {
    version: 5,
    answer: '$x=3$',
    methods: [{ title: '方法一：移项', content: '由 $x+2=5$ 得 $x=5-2=3$。' }],
    notes: '代入检验成立。',
    verified: false,
    review_status: 'needs_review',
    verification: {
      status: 'needs_review', verdict: 'fail', confidence: 'low',
      checked_at: '2026-01-02 10:00:00', independent_answer: 'x=3',
      figures_valid: true, issues: ['复核置信度较低'], reason: '存在分歧'
    }
  };
  updateSolution(mid, solution);
  try {
    const api2 = await (await fetch(BASE + '/api/mistakes', { headers: { Cookie: cookieHeader } })).json();
    const got = (api2.items || []).find(x => x.id === mid);
    check('api exposes needs_review solution', !!got && got.solution &&
      got.solution.review_status === 'needs_review' && got.solution.verified === false, got && got.solution);

    const browser = await puppeteer.launch({
      executablePath: CHROME,
      args: ['--no-sandbox', '--disable-dev-shm-usage', '--accept-lang=zh-CN']
    });
    try {
      const p = await browser.newPage();
      await p.setViewport({ width: 1366, height: 850 });
      const errs = [];
      p.on('pageerror', e => errs.push(String(e)));
      p.on('console', m => { if (m.type() === 'error' && !/favicon/.test(m.text())) errs.push(m.text()); });
      await p.setCookie({ name: cookie.name, value: cookie.value, domain: '127.0.0.1', path: '/' });
      await p.setCookie({ name: 'gcl_lang', value: 'zh-CN', domain: '127.0.0.1', path: '/' });
      await p.goto(BASE + '/?lang=zh-CN', { waitUntil: 'networkidle2' });
      await p.waitForSelector('header h1', { timeout: 10000 });
      await p.evaluate(async (id) => {
        const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
        for (let i = 0; i < 50; i++) {
          if (q && q.items && q.items.some(x => x.id === id)) break;
          await new Promise(r => setTimeout(r, 150));
        }
        const target = q.items.find(x => x.id === id);
        q.openDetail(target);
      }, mid);
      await p.waitForSelector('.detail-head', { timeout: 10000 });
      await sleep(250);
      const badge = await p.evaluate(() => {
        const head = document.querySelector('.detail-head');
        const text = head ? head.innerText : '';
        const el = [...head.querySelectorAll('span')].find(x => (x.textContent || '').trim() === '待核对');
        return { has: text.includes('待核对'), title: el ? el.getAttribute('title') : '' };
      });
      check('detail badge shows 待核对', badge.has && badge.title.includes('复核'), badge);
      check('detail page no console errors', errs.length === 0, errs);

      async function readExplain(lang) {
        const ep = await browser.newPage();
        await ep.setCookie({ name: cookie.name, value: cookie.value, domain: '127.0.0.1', path: '/' });
        await ep.setCookie({ name: 'gcl_lang', value: lang, domain: '127.0.0.1', path: '/' });
        await ep.goto(BASE + `/api/mistakes/${mid}/explain.html?lang=${lang}`, { waitUntil: 'networkidle2' });
        await ep.waitForFunction(() => document.documentElement.getAttribute('data-export-ready') === '1', { timeout: 10000 });
        const out = await ep.evaluate(() => ({
          title: (document.querySelector('.review-warning-title') || {}).textContent || '',
          note: (document.querySelector('.review-warning-note') || {}).textContent || '',
          disclaimer: (document.querySelector('.ai-disclaimer') || {}).textContent || '',
          answer: document.body.innerText
        }));
        await ep.close();
        return out;
      }
      const zh = await readExplain('zh-CN');
      check('zh explain warning box', zh.title.trim() === '待核对' && zh.note.includes('仅供参考'), zh);
      check('zh explain disclaimer is needs-review specific',
        zh.disclaimer.includes('未通过严格独立复核') && !zh.disclaimer.includes('经过独立复核'), zh);
      check('zh explain still shows candidate answer', zh.answer.includes('x=3') || zh.answer.includes('$x=3$'), zh.answer.slice(0, 200));

      const en = await readExplain('en-US');
      check('en explain warning box', en.title.trim() === 'Needs review' && en.note.includes('reference only'), en);
      check('en explain disclaimer is needs-review specific',
        en.disclaimer.includes('did not pass strict independent review'), en);
    } finally {
      await browser.close();
    }
  } finally {
    updateSolution(mid, null);
  }
  console.log('PASS review status UI test (' + (checks.length + 6) + ' checks)');
})().catch(e => {
  console.error(e.stack || e);
  process.exit(1);
});
