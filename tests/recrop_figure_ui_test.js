/*
 * 圈选原题（多边形/多圈/擦除/顶点编辑/重处理/新建题/移动端坐标对齐）
 * 与插图（提取、模式切换、圈选修正）浏览器回归。
 * 前提：隔离测试服务在 8011 运行，并已执行 seed_ui_user.py。
 */
const puppeteer = require('puppeteer-core');
const { execFileSync } = require('child_process');
const path = require('path');
const CHROME = process.env.CHROME_PATH || '/usr/bin/chromium';
const BASE = process.env.GCL_TEST_BASE || 'http://127.0.0.1:8011';
const OUT = process.env.GCL_TEST_OUT || path.join(__dirname, '.artifacts');
const TEST_DIR = process.env.GCL_TEST_DIR || path.join(__dirname, '.artifacts');
const TEST_DB = path.join(TEST_DIR, 'api.db');
const sleep = ms => new Promise(r => setTimeout(r, ms));
const results = [];
function check(name, ok, detail) {
  results.push({ name, ok: !!ok, detail });
  if (!ok) throw new Error('FAIL ' + name + ': ' + JSON.stringify(detail));
  console.log('ok ' + name);
}
async function loginCookie() {
  const r = await fetch(BASE + '/api/login', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username: 'uitest', password: 'TestPass123!' })
  });
  if (!r.ok) throw new Error('login ' + r.status);
  const [name, value] = r.headers.getSetCookie()[0].split(';')[0].split('=');
  return { name, value };
}
const PROXY = `document.querySelector('#app').__vue_app__._container._vnode.component.proxy`;
const boxOf = p => p.evaluate(() => {
  const r = document.querySelector('.recrop-wrap').getBoundingClientRect();
  return { x: r.x, y: r.y, w: r.width, h: r.height };
});

(async () => {
  // 选固定种子题（最小 id）并准备插图触发文字，避免受其他测试新增题影响
  const targetId = Number(execFileSync('python3', ['-c',
    "import sqlite3; c=sqlite3.connect(" + JSON.stringify(TEST_DB) + ");" +
    "uid=c.execute(\"SELECT id FROM users WHERE username='uitest'\").fetchone()[0];" +
    "mid=c.execute('SELECT min(id) FROM mistakes WHERE user_id=?',(uid,)).fetchone()[0];" +
    "c.execute(\"UPDATE mistakes SET clean_text=? WHERE id=?\",('如图，在三角形 ABC 中，求面积。',mid)); c.commit(); print(mid)"
  ], { cwd: path.resolve(__dirname, '..') }).toString().trim());
  const cookie = await loginCookie();
  const browser = await puppeteer.launch({
    executablePath: CHROME, args: ['--no-sandbox', '--disable-dev-shm-usage', '--accept-lang=zh-CN']
  });
  try {
    const ctx = await browser.createBrowserContext();
    const p = await ctx.newPage();
    p.on('dialog', d => d.accept().catch(() => {}));
    await p.setViewport({ width: 1366, height: 850 });
    const errs = [];
    p.on('pageerror', e => errs.push('pageerror ' + e.message));
    p.on('console', m => { if (m.type() === 'error' && !/favicon/.test(m.text())) errs.push('console ' + m.text()); });
    await p.setCookie({ name: cookie.name, value: cookie.value, domain: '127.0.0.1', path: '/' });
    await p.goto(BASE + '/?lang=zh-CN', { waitUntil: 'networkidle2' });
    await p.waitForSelector('article.shell-card', { timeout: 10000 });
    await sleep(400);

    // 1) 圈选原题：套索 / 矩形 / 擦除 / 顶点 / 撤销
    await p.evaluate((PROXY, mid) => { const q = eval(PROXY); q.openDetail(q.items.find(x => x.id === mid) || q.items[0]); }, PROXY, targetId);
    await sleep(250);
    await p.evaluate((PROXY) => { const q = eval(PROXY); q.zoom(q.current.orig_url); }, PROXY);
    await sleep(200);
    const hasBtn = await p.evaluate(() => [...document.querySelectorAll('.zoom-toolbar button')].some(x => x.textContent.includes('圈选原题')));
    check('zoom toolbar exposes recrop button', hasBtn, null);
    await p.evaluate(() => [...document.querySelectorAll('.zoom-toolbar button')].find(x => x.textContent.includes('圈选原题')).click());
    await sleep(600);
    let box = await boxOf(p);
    let st = await p.evaluate((PROXY) => {
      const q = eval(PROXY);
      const svg = document.querySelector('.recrop-svg');
      return { show: q.showRecrop, w: q.recropW, h: q.recropH, vb: svg && svg.getAttribute('viewBox') };
    }, PROXY);
    check('recrop editor loads source and viewBox', st.show && st.w > 0 && st.vb === `0 0 ${st.w} ${st.h}`, st);
    await p.evaluate((PROXY) => eval(PROXY).setRecropTool('lasso'), PROXY);
    let pt = (nx, ny) => ({ x: box.x + box.w * nx, y: box.y + box.h * ny });
    let a = pt(0.15, 0.15), b = pt(0.55, 0.2), c = pt(0.65, 0.55), d = pt(0.3, 0.65);
    await p.mouse.move(a.x, a.y); await p.mouse.down();
    for (const z of [b, c, d, a]) await p.mouse.move(z.x, z.y, { steps: 4 });
    await p.mouse.up(); await sleep(200);
    st = await p.evaluate((PROXY) => { const q = eval(PROXY); return { n: q.recropPolygons.length, pts: q.recropPolygons[0].length }; }, PROXY);
    check('lasso adds polygon', st.n === 1 && st.pts >= 4, st);
    await p.evaluate((PROXY) => eval(PROXY).setRecropTool('rect'), PROXY);
    let r1 = pt(0.1, 0.7), r2 = pt(0.45, 0.9);
    await p.mouse.move(r1.x, r1.y); await p.mouse.down(); await p.mouse.move(r2.x, r2.y, { steps: 4 }); await p.mouse.up(); await sleep(200);
    st = await p.evaluate((PROXY) => { const q = eval(PROXY); return { n: q.recropPolygons.length }; }, PROXY);
    check('multiple loops merge into selection', st.n === 2, st);
    await p.evaluate((PROXY) => eval(PROXY).setRecropTool('erase'), PROXY);
    let e1 = pt(0.2, 0.25), e2 = pt(0.4, 0.45);
    await p.mouse.move(e1.x, e1.y); await p.mouse.down(); await p.mouse.move(e2.x, e2.y, { steps: 4 }); await p.mouse.up(); await sleep(150);
    st = await p.evaluate((PROXY) => { const q = eval(PROXY); return { erases: q.recropErases.length }; }, PROXY);
    check('eraser adds stroke', st.erases === 1, st);
    await p.evaluate((PROXY) => eval(PROXY).setRecropTool('edit'), PROXY);
    const v0 = await p.evaluate((PROXY) => {
      const q = eval(PROXY); const p0 = q.recropPolygons[0][0];
      const r = document.querySelector('.recrop-wrap').getBoundingClientRect();
      return { x: r.x + r.width * p0[0], y: r.y + r.height * p0[1], old: p0.slice() };
    }, PROXY);
    await p.mouse.move(v0.x, v0.y); await p.mouse.down(); await p.mouse.move(v0.x + 24, v0.y + 16, { steps: 4 }); await p.mouse.up(); await sleep(150);
    st = await p.evaluate((PROXY) => {
      const q = eval(PROXY); return { v: q.recropPolygons[0][0], hist: q.recropHistory.length };
    }, PROXY);
    check('vertex drag edits polygon', st.v[0] !== v0.old[0] && st.hist >= 3, { old: v0.old, now: st.v });
    await p.evaluate((PROXY) => eval(PROXY).undoRecrop(), PROXY); await sleep(150);
    st = await p.evaluate((PROXY) => eval(PROXY).recropPolygons[0][0], PROXY);
    check('undo restores vertex', st[0] === v0.old[0], { old: v0.old, now: st });

    // 2) 重新处理当前题
    const beforeRev = await p.evaluate((PROXY) => eval(PROXY).current.img_rev || 0, PROXY);
    await p.evaluate((PROXY) => eval(PROXY).submitRecrop('reprocess'), PROXY);
    let done = false;
    for (let i = 0; i < 60; i++) {
      await sleep(400);
      const s = await p.evaluate((PROXY) => { const q = eval(PROXY); return { busy: q.recropBusy, show: q.showRecrop, rev: q.current.img_rev }; }, PROXY);
      if (!s.busy && !s.show) { done = s.rev === beforeRev + 1; break; }
    }
    check('reprocess updates question image', done, { beforeRev });

    // 3) 插图提取 / 模式切换 / 圈选修正
    execFileSync('python3', ['-c',
      "import sqlite3; c=sqlite3.connect(" + JSON.stringify(TEST_DB) + ");" +
      "c.execute(\"UPDATE mistakes SET clean_text=? WHERE id=?\",('如图，在三角形 ABC 中，求面积。'," + targetId + ")); c.commit()"
    ], { cwd: path.resolve(__dirname, '..') });
    await p.evaluate((PROXY, mid) => { const q = eval(PROXY); q.openDetail(q.items.find(x => x.id === mid) || q.items[0]); }, PROXY, targetId);
    await sleep(250);
    await p.evaluate((PROXY) => { eval(PROXY).view = 'cleantext'; }, PROXY);
    await sleep(200);
    await p.evaluate((PROXY) => eval(PROXY).genFigure(eval(PROXY).current), PROXY);
    let fig = null;
    for (let i = 0; i < 40; i++) {
      await sleep(350);
      fig = await p.evaluate((PROXY) => { const q = eval(PROXY); return q.figureBusy ? null : JSON.parse(JSON.stringify(q.current.figure || null)); }, PROXY);
      if (fig) break;
    }
    check('figure generated with crop and mode toggle',
          fig && fig.has_figure && fig.figures[0].crop_url
          && await p.evaluate((PROXY) => !!eval(PROXY).figureHasCrop, PROXY), fig && { mode: fig.mode, n: fig.figures && fig.figures.length });
    await p.evaluate((PROXY) => eval(PROXY).setFigureMode(eval(PROXY).current, 'crop'), PROXY); await sleep(350);
    check('figure mode switches to crop',
          await p.evaluate((PROXY) => eval(PROXY).current.figure.mode === 'crop', PROXY), null);
    await p.evaluate((PROXY) => eval(PROXY).openRecropFigure(eval(PROXY).current, 0), PROXY);
    await sleep(650);
    st = await p.evaluate((PROXY) => {
      const q = eval(PROXY); const modal = document.querySelector('.recrop-modal');
      return { idx: q.recropFigureIdx, n: q.recropPolygons.length, title: modal?.querySelector('.recrop-head-title')?.textContent.trim(),
               actions: [...modal.querySelectorAll('.recrop-actions button')].map(x => x.textContent.trim()) };
    }, PROXY);
    check('figure region editor prefilled', st.idx === 0 && st.n === 1 && st.title === '圈选修正插图' && st.actions.includes('保存插图选区'), st);
    await p.evaluate((PROXY) => { const q = eval(PROXY); q.clearRecrop(); q.setRecropTool('rect'); }, PROXY);
    box = await boxOf(p);
    let f1 = pt(0.12, 0.12), f2 = pt(0.72, 0.58);
    await p.mouse.move(f1.x, f1.y); await p.mouse.down(); await p.mouse.move(f2.x, f2.y, { steps: 4 }); await p.mouse.up(); await sleep(200);
    const oldUrl = await p.evaluate((PROXY) => eval(PROXY).current.figure.figures[0].crop_url, PROXY);
    await p.evaluate((PROXY) => eval(PROXY).submitRecropFigure(), PROXY);
    for (let i = 0; i < 30; i++) {
      await sleep(300);
      const s = await p.evaluate((PROXY) => { const q = eval(PROXY); return { busy: q.recropBusy, show: q.showRecrop }; }, PROXY);
      if (!s.busy && !s.show) break;
    }
    st = await p.evaluate((PROXY) => {
      const q = eval(PROXY); const f = q.current.figure.figures[0];
      return { mode: q.current.figure.mode, box: f.box, url: f.crop_url };
    }, PROXY);
    check('figure region saved and crop refreshed',
          st.mode === 'crop' && Math.abs(st.box[0] - 0.12) < 0.02 && Math.abs(st.box[1] - 0.12) < 0.02 && st.url && st.url !== oldUrl, { oldUrl, st });

    // 4) 移动端 390px：套索轨迹必须与鼠标坐标对齐
    const ctx2 = await browser.createBrowserContext();
    const m = await ctx2.newPage();
    await m.setViewport({ width: 390, height: 844 });
    await m.setCookie({ name: cookie.name, value: cookie.value, domain: '127.0.0.1', path: '/' });
    await m.goto(BASE + '/?lang=zh-CN', { waitUntil: 'networkidle2' });
    await m.waitForSelector('article.shell-card', { timeout: 10000 }); await sleep(400);
    await m.evaluate((PROXY, mid) => { const q = eval(PROXY); q.openDetail(q.items.find(x => x.id === mid) || q.items[0]); }, PROXY, targetId);
    await sleep(250);
    await m.evaluate((PROXY) => eval(PROXY).openRecrop(), PROXY);
    await sleep(650);
    const mbox = await boxOf(m);
    await m.evaluate((PROXY) => eval(PROXY).setRecropTool('lasso'), PROXY);
    const mp = (nx, ny) => ({ x: mbox.x + mbox.w * nx, y: mbox.y + mbox.h * ny });
    const pts = [[.2, .2], [.55, .25], [.7, .55], [.3, .7], [.2, .2]].map(([x, y]) => mp(x, y));
    await m.mouse.move(pts[0].x, pts[0].y); await m.mouse.down();
    for (const z of pts.slice(1)) await m.mouse.move(z.x, z.y, { steps: 4 });
    await m.mouse.up(); await sleep(250);
    const align = await m.evaluate((PROXY) => {
      const q = eval(PROXY); const el = document.querySelector('.recrop-poly');
      if (!el) return null;
      const r = el.getBoundingClientRect();
      const xs = q.recropPolygons[0].map(p => p[0]), ys = q.recropPolygons[0].map(p => p[1]);
      const wr = document.querySelector('.recrop-wrap').getBoundingClientRect();
      return {
        expected: { x: wr.x + Math.min(...xs) * wr.width, y: wr.y + Math.min(...ys) * wr.height,
                    r: wr.x + Math.max(...xs) * wr.width, b: wr.y + Math.max(...ys) * wr.height },
        actual: { x: r.x, y: r.y, r: r.right, b: r.bottom }
      };
    }, PROXY);
    check('mobile lasso outline aligns with pointer',
          align && Math.abs(align.actual.x - align.expected.x) < 2 && Math.abs(align.actual.y - align.expected.y) < 2
          && Math.abs(align.actual.r - align.expected.r) < 2 && Math.abs(align.actual.b - align.expected.b) < 2, align);
    await m.screenshot({ path: path.join(OUT, 'recrop-figure-mobile.png') });

    // 5) 英文界面插图区域无残留中文
    const ctx3 = await browser.createBrowserContext();
    const e = await ctx3.newPage();
    await e.setViewport({ width: 1366, height: 850 });
    await e.setCookie({ name: cookie.name, value: cookie.value, domain: '127.0.0.1', path: '/' });
    await e.goto(BASE + '/?lang=en-US', { waitUntil: 'networkidle2' });
    await e.waitForSelector('article.shell-card', { timeout: 10000 }); await sleep(400);
    await e.evaluate((PROXY, mid) => { const q = eval(PROXY); q.openDetail(q.items.find(x => x.id === mid) || q.items[0]); }, PROXY, targetId);
    await sleep(250);
    await e.evaluate((PROXY) => { eval(PROXY).view = 'cleantext'; }, PROXY);
    await sleep(250);
    const en = await e.evaluate((PROXY) => {
      const q = eval(PROXY);
      q.openRecropFigure(q.current, 0);
      return { keys: [q.askText('圈选修正插图'), q.askText('保存插图选区'), q.askText('AI 重画'), q.askText('原图裁剪')] };
    }, PROXY);
    check('english figure labels localized', en.keys.every(x => x && !/[㐀-鿿]/.test(x)), en);
    await e.evaluate((PROXY) => eval(PROXY).closeRecrop(), PROXY);

    check('no page/console errors across recrop & figure flows', errs.length === 0, errs);
  } finally {
    await browser.close();
  }
  console.log('PASS recrop & figure UI test (' + results.length + ' checks)');
})().catch(e => { console.error(e && e.stack || e); process.exit(1); });
