/*
 * 全球化 / 国际化回归：
 *  - 不支持的语言回退英文；20 种支持语言按词典本地化，缺失词条回退英文
 *  - 手机号文案中性（含国家/地区代码示例），不出现“海外/中国大陆”视角
 *  - 英文界面各弹窗无残留中文（排除用户题目内容和语言切换按钮“中文”）
 *  - 服务端错误、验证邮件、PWA manifest、离线页按请求语言本地化
 *  - 国际手机号在前端可通过校验并得到本地化提示
 *  - 付费墙兜底不再显示人民币假设
 *  - 时间戳带服务器时区偏移，便于全球本地化显示
 * 前提：隔离测试服务已在 8011 运行，并执行 seed_ui_user.py。
 */
const puppeteer = require('puppeteer-core');
const fs = require('fs');
const path = require('path');
const CHROME = process.env.CHROME_PATH || '/usr/bin/chromium';
const BASE = process.env.GCL_TEST_BASE || 'http://127.0.0.1:8011';
const OUT = process.env.GCL_TEST_OUT || path.join(__dirname, '.artifacts');
const OUTBOX = path.join(OUT, 'outbox.jsonl');
const USER = process.env.GCL_TEST_USER || 'uitest';
const PASS = process.env.GCL_TEST_PASS || 'TestPass123!';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const results = [];
function check(name, ok, detail) {
  results.push({ name, ok: !!ok, detail });
  if (!ok) throw new Error('FAIL ' + name + ': ' + JSON.stringify(detail));
  console.log('ok ' + name);
}
async function waitFor(fn, timeout = 10000, interval = 150) {
  const end = Date.now() + timeout;
  while (Date.now() < end) {
    try { if (await fn()) return true; } catch (e) {}
    await sleep(interval);
  }
  return false;
}
const CJK = /[\u3400-\u9fff]/;
async function chineseLeftovers(page, rootSel) {
  return page.evaluate((rootSel) => {
    const root = (rootSel && document.querySelector(rootSel)) || document.body;
    const out = [], attrs = [];
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    let n;
    while ((n = w.nextNode())) {
      const t = (n.nodeValue || '').trim();
      if (!/[\u3400-\u9fff]/.test(t)) continue;
      const p = n.parentElement;
      if (!p) continue;
      if (p.closest('script,style,svg,.rich,.ai-content,.katex,[data-no-i18n],article.shell-card,.dash-continue,.i18n-toggle-label,textarea,select')) continue;
      out.push(t.slice(0, 120));
    }
    root.querySelectorAll('[placeholder],[title],[aria-label]').forEach(el => {
      for (const a of ['placeholder', 'title', 'aria-label']) {
        const v = el.getAttribute(a);
        if (v && /[\u3400-\u9fff]/.test(v)) attrs.push(a + ':' + v.slice(0, 100));
      }
    });
    return { texts: [...new Set(out)].slice(0, 30), attrs: [...new Set(attrs)].slice(0, 20) };
  }, rootSel || null);
}
async function loginCookie() {
  const r = await fetch(BASE + '/api/login', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username: USER, password: PASS })
  });
  if (!r.ok) throw new Error('login ' + r.status);
  const [name, value] = r.headers.getSetCookie()[0].split(';')[0].split('=');
  return { name, value };
}
function outboxSize() {
  try { return fs.statSync(OUTBOX).size; } catch (e) { return 0; }
}
function readOutboxSince(mark) {
  try {
    const buf = fs.readFileSync(OUTBOX);
    return buf.slice(mark).toString('utf8').split('\n').filter(Boolean).map(line => {
      try { return JSON.parse(line); } catch (e) { return null; }
    }).filter(Boolean);
  } catch (e) { return []; }
}

(async () => {
  const browser = await puppeteer.launch({
    executablePath: CHROME, args: ['--no-sandbox', '--disable-dev-shm-usage']
  });
  const allErrors = [];
  const watch = (p, label) => {
    p.on('pageerror', e => allErrors.push(label + ' pageerror: ' + e.message));
    p.on('console', m => {
      if (m.type() !== 'error' || /favicon/.test(m.text())) return;
      // 测试环境未配置国际短信通道，绑定 +81 号码返回 503 是预期结果
      if (label === 'app-en' && /Failed to load resource.*503/.test(m.text())) return;
      allErrors.push(label + ' console: ' + m.text());
    });
  };

  // ================= 1) 不支持的语言回退英文 =================
  const lp = await browser.newPage();
  await lp.setViewport({ width: 1366, height: 850 });
  watch(lp, 'login-fallback');
  await lp.evaluateOnNewDocument(() => {
    Object.defineProperty(navigator, 'language', { get: () => 'af-ZA' });
    Object.defineProperty(navigator, 'languages', { get: () => ['af-ZA', 'af'] });
  });
  await lp.setExtraHTTPHeaders({ 'Accept-Language': 'af-ZA,af;q=0.9,en;q=0.8' });
  await lp.goto(BASE + '/login', { waitUntil: 'networkidle2' });
  await sleep(700);
  const loginInfo = await lp.evaluate(() => ({
    lang: document.documentElement.lang,
    title: document.title,
    heading: document.querySelector('h1')?.innerText.trim(),
    privacyHref: document.querySelector('.tip a')?.getAttribute('href'),
    placeholderLogin: document.querySelector('#p')?.placeholder,
    storeHref: document.querySelector('.store-cta a')?.getAttribute('href'),
    storeText: document.querySelector('.store-cta a')?.innerText.trim()
  }));
  check('unsupported browser language falls back to English',
        loginInfo.lang === 'en-US' && /My AI Error Notebook/.test(loginInfo.title)
        && loginInfo.heading === 'Welcome back', loginInfo);
  check('fallback English login privacy link points to English policy',
        loginInfo.privacyHref === '/privacy/en', loginInfo);
  check('login page exposes localized Microsoft Store download link',
        loginInfo.storeHref === 'https://apps.microsoft.com/detail/9P41XLJWDL44'
        && /Microsoft Store/i.test(loginInfo.storeText || '') && !CJK.test(loginInfo.storeText || ''),
        { storeHref: loginInfo.storeHref, storeText: loginInfo.storeText });
  let leftovers = await chineseLeftovers(lp);
  check('English login page has no Chinese chrome',
        leftovers.texts.length === 0 && leftovers.attrs.length === 0, leftovers);

  // 注册/验证码/重置模式与中性手机号提示
  await lp.click('#tab-reg');
  await sleep(300);
  const phoneHint = await lp.evaluate(() => ({
    placeholder: document.querySelector('#ph')?.placeholder || '',
    maxlength: document.querySelector('#ph')?.getAttribute('maxlength'),
    label: document.querySelector('#ph-label')?.innerText.trim() || ''
  }));
  check('registration phone hint is neutral and international-ready',
        /country code/i.test(phoneHint.placeholder) && /\+81/.test(phoneHint.placeholder)
        && !/海外|mainland/i.test(phoneHint.placeholder) && phoneHint.maxlength === '120', phoneHint);
  leftovers = await chineseLeftovers(lp);
  check('English registration mode has no Chinese chrome',
        leftovers.texts.length === 0 && leftovers.attrs.length === 0, leftovers);
  await lp.click('#tab-login'); await sleep(200);
  await lp.click('#alt-login-link'); await sleep(250);
  leftovers = await chineseLeftovers(lp);
  check('English code-login mode has no Chinese chrome',
        leftovers.texts.length === 0 && leftovers.attrs.length === 0, leftovers);
  await lp.click('#alt-login-link'); await sleep(200);
  await lp.click('#forgot'); await sleep(250);
  leftovers = await chineseLeftovers(lp);
  check('English reset mode has no Chinese chrome',
        leftovers.texts.length === 0 && leftovers.attrs.length === 0, leftovers);
  const dynamicTexts = await lp.evaluate(() => [
    I18N.t('删除失败：网络连接中断了。检查一下手机的网络，稍后会自动恢复'),
    I18N.t('把这道题移进回收站？3 天内可以恢复。'),
    I18N.t('清空这道题的对话记录？'),
    I18N.t('第 1/2 张：正在压缩并提交…'),
    I18N.t('我试到哪了：')
  ]);
  check('dynamic concatenated UI strings are localized',
        dynamicTexts[0].startsWith('Delete failed: Network connection lost')
        && dynamicTexts[1].includes('3 days')
        && dynamicTexts[2] === 'Clear the chat history for this question?'
        && dynamicTexts[3] === 'Image 1 of 2: Compressing and submitting…'
        && dynamicTexts[4].trim() === 'Here is what I tried:'
        && dynamicTexts.every(x => !CJK.test(x)), dynamicTexts);

  // ================= 1b) 20 种语言选择器 + 日语/繁体/阿语/缺失回退 =================
  const localeDir = path.join(__dirname, '..', 'static', 'i18n', 'locales');
  const enDict = JSON.parse(fs.readFileSync(path.join(localeDir, 'en-US.json'), 'utf8'));
  const localeGaps = fs.readdirSync(localeDir).filter(f => f.endsWith('.json') && f !== 'zh-CN.json').map(file => {
    const d = JSON.parse(fs.readFileSync(path.join(localeDir, file), 'utf8'));
    const msgs = d.messages || {};
    const pats = new Set((d.patterns || []).map(p => p.re));
    const missingMsgs = Object.keys(enDict.messages || {}).filter(k => typeof msgs[k] !== 'string' || !msgs[k].trim());
    const missingPats = (enDict.patterns || []).map(p => p.re).filter(re => !pats.has(re));
    return { file, missingMsgs, missingPats };
  }).filter(x => x.missingMsgs.length || x.missingPats.length);
  check('all locale dictionaries cover every English key and pattern', localeGaps.length === 0, localeGaps);
  const jaDict = JSON.parse(fs.readFileSync(path.join(localeDir, 'ja.json'), 'utf8'));
  const arDict = JSON.parse(fs.readFileSync(path.join(localeDir, 'ar.json'), 'utf8'));
  const twDict = JSON.parse(fs.readFileSync(path.join(localeDir, 'zh-TW.json'), 'utf8'));
  const esDict = JSON.parse(fs.readFileSync(path.join(localeDir, 'es.json'), 'utf8'));
  const jpCtx = await browser.createBrowserContext();
  const jp = await jpCtx.newPage();
  await jp.setViewport({ width: 1366, height: 850 });
  watch(jp, 'login-ja');
  await jp.evaluateOnNewDocument(() => {
    Object.defineProperty(navigator, 'language', { get: () => 'ja-JP' });
    Object.defineProperty(navigator, 'languages', { get: () => ['ja-JP', 'ja'] });
    try { localStorage.setItem('gcl_lang', 'en-US'); } catch (e) {}
  });
  await jp.setExtraHTTPHeaders({ 'Accept-Language': 'ja-JP,ja;q=0.9,en;q=0.8' });
  await jp.setCookie({ name: 'gcl_lang', value: 'en-US', domain: '127.0.0.1', path: '/' });
  await jp.goto(BASE + '/login', { waitUntil: 'networkidle2' });
  await sleep(800);
  const jpInfo = await jp.evaluate(() => ({
    lang: document.documentElement.lang,
    dir: document.documentElement.dir,
    heading: document.querySelector('h1')?.innerText.trim(),
    toggle: document.querySelector('.i18n-toggle-label')?.textContent.trim()
  }));
  check('system language determines UI even with stale old cookie/storage',
        jpInfo.lang === 'ja' && jpInfo.dir === 'ltr'
        && jpInfo.heading === jaDict.messages['欢迎回来'] && jpInfo.toggle === 'JA', jpInfo);
  const jpSubj = await jp.evaluate(() => {
    const m = window.I18N && I18N.subjects ? I18N.subjects() : {};
    return { labels: m.labels || {}, catalog: m.catalog || [] };
  });
  check('Japanese subject catalog is localized and international',
        !jpSubj.catalog.includes('道法') && jpSubj.catalog.includes('生物')
        && jpSubj.labels['数学'] === '数学' && jpSubj.labels['信息技术'] === '情報科学',
        jpSubj);
  // 打开语言选择器，应有 20 种语言；选择阿拉伯语后 RTL 生效
  await jp.click('button[onclick*="openPicker"]');
  await jp.waitForSelector('#gcl-lang-picker', { timeout: 3000 });
  const picker = await jp.evaluate(() => ({
    count: document.querySelectorAll('#gcl-lang-picker button[lang]').length,
    labels: [...document.querySelectorAll('#gcl-lang-picker button[lang] span:first-child')].map(e => e.textContent.trim()),
    title: document.querySelector('#gcl-lang-picker b')?.textContent.trim()
  }));
  check('language picker lists all 20 languages',
        picker.count === 20 && picker.title === jaDict.messages['选择界面语言']
        && picker.labels.includes('简体中文') && picker.labels.includes('繁體中文（台灣）')
        && picker.labels.includes('English') && picker.labels.includes('日本語')
        && picker.labels.includes('العربية'), picker);
  await jp.click('#gcl-lang-picker button[lang="ar"]');
  const arReady = await waitFor(async () => await jp.evaluate(() => document.documentElement.lang === 'ar'), 8000);
  await sleep(500);
  const arInfo = await jp.evaluate(() => ({
    lang: document.documentElement.lang,
    dir: document.documentElement.dir,
    heading: document.querySelector('h1')?.innerText.trim()
  }));
  check('Arabic locale applies RTL and localized strings',
        arReady && arInfo.dir === 'rtl' && arInfo.heading === arDict.messages['欢迎回来'], arInfo);
  await jp.close();
  await jpCtx.close();

  // 繁体中文（台湾）
  const twCtx = await browser.createBrowserContext();
  const tw = await twCtx.newPage();
  await tw.setViewport({ width: 1366, height: 850 });
  watch(tw, 'login-zh-TW');
  await tw.setCookie({ name: 'gcl_lang', value: 'zh-TW', domain: '127.0.0.1', path: '/' });
  await tw.goto(BASE + '/login?lang=zh-TW', { waitUntil: 'networkidle2' });
  await sleep(700);
  const twInfo = await tw.evaluate(() => ({
    lang: document.documentElement.lang,
    heading: document.querySelector('h1')?.innerText.trim()
  }));
  check('Traditional Chinese (Taiwan) locale works',
        twInfo.lang === 'zh-TW' && twInfo.heading === twDict.messages['欢迎回来'], twInfo);
  const twSubj = await tw.evaluate(() => {
    const q = document.querySelector('#app');
    const m = window.I18N && I18N.subjects ? I18N.subjects() : {};
    return { labels: m.labels || {}, catalog: m.catalog || [] };
  });
  check('Taiwan subject labels use Taiwanese curriculum terms',
        twSubj.labels['语文'] === '國文' && twSubj.labels['道法'] === '公民與社會'
        && twSubj.catalog.includes('道法'), twSubj);
  await tw.close();
  await twCtx.close();

  // 词典缺词时按条目回退英文
  const fbCtx = await browser.createBrowserContext();
  const fbPage = await fbCtx.newPage();
  await fbPage.setViewport({ width: 1366, height: 850 });
  await fbPage.setRequestInterception(true);
  const esPartial = JSON.parse(JSON.stringify(esDict));
  delete esPartial.messages['欢迎回来'];
  fbPage.on('request', req => {
    if (req.url().endsWith('/i18n/locales/es.json')) {
      req.respond({ status: 200, contentType: 'application/json', body: JSON.stringify(esPartial) }).catch(() => {});
    } else {
      req.continue().catch(() => {});
    }
  });
  await fbPage.evaluateOnNewDocument(() => {
    Object.defineProperty(navigator, 'language', { get: () => 'es-ES' });
    Object.defineProperty(navigator, 'languages', { get: () => ['es-ES', 'es'] });
  });
  await fbPage.goto(BASE + '/login', { waitUntil: 'networkidle2' });
  await sleep(700);
  const fbInfo = await fbPage.evaluate(() => ({
    lang: document.documentElement.lang,
    heading: document.querySelector('h1')?.innerText.trim()
  }));
  check('missing dictionary entry falls back to English',
        fbInfo.lang === 'es' && fbInfo.heading === 'Welcome back', fbInfo);
  await fbPage.close();
  await fbCtx.close();

  // 规范列出的 20 个语言代码逐一验证（含 zh / en 别名归一）
  const SPEC20 = [
    ['zh', 'zh-CN'], ['zh-TW', 'zh-TW'], ['en', 'en-US'], ['es', 'es'], ['pt', 'pt'],
    ['fr', 'fr'], ['de', 'de'], ['it', 'it'], ['nl', 'nl'], ['pl', 'pl'], ['ru', 'ru'],
    ['tr', 'tr'], ['ar', 'ar'], ['hi', 'hi'], ['id', 'id'], ['ms', 'ms'], ['ja', 'ja'],
    ['ko', 'ko'], ['th', 'th'], ['vi', 'vi']
  ];
  for (const [code, canonical] of SPEC20) {
    const dict = canonical === 'zh-CN'
      ? { messages: { '欢迎回来': '欢迎回来' } }
      : JSON.parse(fs.readFileSync(path.join(localeDir, canonical + '.json'), 'utf8'));
    const ctx = await browser.createBrowserContext();
    const page = await ctx.newPage();
    await page.goto(BASE + '/login?lang=' + encodeURIComponent(code), { waitUntil: 'networkidle2' });
    const ok = await waitFor(async () => await page.evaluate((c) =>
      document.documentElement.lang === c &&
      (document.querySelector('h1')?.innerText || '').trim().length > 0, canonical), 4000);
    const info = await page.evaluate(() => ({
      lang: document.documentElement.lang,
      dir: document.documentElement.dir,
      heading: document.querySelector('h1')?.innerText.trim()
    }));
    check('locale #' + code + ' loads localized UI',
          ok && info.lang === canonical && info.heading === dict.messages['欢迎回来']
          && (code === 'ar' ? info.dir === 'rtl' : info.dir !== 'rtl'), info);
    await page.close();
    await ctx.close();
  }

  // 词典文件本身加载失败时整页回退英文，I18N.locale 同步更新
  {
    const missCtx = await browser.createBrowserContext();
    const missPage = await missCtx.newPage();
    await missPage.setViewport({ width: 1366, height: 850 });
    await missPage.setRequestInterception(true);
    missPage.on('request', req => {
      if (req.url().endsWith('/i18n/locales/ja.json')) {
        req.respond({ status: 404, contentType: 'text/plain', body: 'missing' }).catch(() => {});
      } else req.continue().catch(() => {});
    });
    await missPage.evaluateOnNewDocument(() => {
      Object.defineProperty(navigator, 'language', { get: () => 'ja-JP' });
      Object.defineProperty(navigator, 'languages', { get: () => ['ja-JP'] });
    });
    await missPage.goto(BASE + '/login', { waitUntil: 'networkidle2' });
    await sleep(700);
    const missInfo = await missPage.evaluate(() => ({
      lang: document.documentElement.lang,
      apiLocale: window.I18N ? I18N.locale : '',
      heading: document.querySelector('h1')?.innerText.trim()
    }));
    check('missing locale file falls back to English and updates I18N.locale',
          missInfo.lang === 'en-US' && missInfo.apiLocale === 'en-US'
          && missInfo.heading === 'Welcome back', missInfo);
    await missPage.close(); await missCtx.close();
  }

  // ================= 2) 离线页 / 隐私页 / manifest =================
  async function offlineAs(lang) {
    await lp.goto(BASE + '/offline.html?lang=' + encodeURIComponent(lang), { waitUntil: 'networkidle2' });
    return await lp.evaluate(() => ({ text: document.body.innerText, dir: document.documentElement.dir }));
  }
  const offEn = await offlineAs('en-US');
  check('offline page localized to English', /You are offline/i.test(offEn.text) && !CJK.test(offEn.text), offEn.text.slice(0, 120));
  const offZh = await offlineAs('zh-CN');
  check('offline page keeps Chinese for zh-CN', /暂时离线/.test(offZh.text), offZh.text.slice(0, 80));
  const offJa = await offlineAs('ja');
  check('offline page localized to Japanese', offJa.text.includes(jaDict.offline.title), offJa.text.slice(0, 80));
  const offAr = await offlineAs('ar');
  check('offline page localized to Arabic with RTL',
        offAr.text.includes(arDict.offline.title) && offAr.dir === 'rtl', offAr.text.slice(0, 80));
  await lp.goto(BASE + '/privacy/en', { waitUntil: 'networkidle2' });
  const privEn = await lp.evaluate(() => document.body.innerText);
  check('English privacy policy loads', /Privacy Policy/.test(privEn) && !/WeChat/.test(privEn), privEn.slice(0, 100));
  await lp.close();

  const manJa = await (await fetch(BASE + '/manifest.webmanifest', { headers: { 'Accept-Language': 'ja-JP' } })).json();
  const manTw = await (await fetch(BASE + '/manifest.webmanifest', { headers: { 'Accept-Language': 'zh-TW' } })).json();
  const manZh = await (await fetch(BASE + '/manifest.webmanifest', { headers: { 'Accept-Language': 'zh-CN' } })).json();
  check('manifest localized by request language',
        manJa.name === 'My AI Error Notebook' && manJa.lang === 'ja'
        && manJa.description === jaDict.manifest.description
        && manTw.name === '我的AI錯題本' && manTw.lang === 'zh-TW'
        && manZh.name === '我的AI错题本' && manZh.lang === 'zh-CN',
        { ja: manJa.lang, tw: manTw.name, zh: manZh.name });
  const manAr = await (await fetch(BASE + '/manifest.webmanifest', { headers: { 'Accept-Language': 'ar-SA' } })).json();
  check('manifest shortcuts/screenshots localized and RTL',
        manAr.dir === 'rtl' && manAr.shortcuts[0].name === arDict.manifest.shortcut_name
        && manAr.screenshots[0].label === arDict.manifest.screenshot_home
        && manAr.screenshots[1].label === arDict.manifest.screenshot_detail,
        { dir: manAr.dir, sc: manAr.shortcuts[0].name, ss: manAr.screenshots.map(s => s.label) });

  // ================= 3) 服务端错误 / 国际手机号 / 验证邮件 =================
  const wrong = await fetch(BASE + '/api/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Accept-Language': 'af-ZA' },
    body: JSON.stringify({ username: 'nobody_here', password: 'wrong-password' })
  });
  const wrongJson = await wrong.json();
  check('API errors fall back to English for unsupported languages',
        wrong.status === 401 && /incorrect/i.test(wrongJson.detail || '') && !CJK.test(wrongJson.detail || ''), wrongJson);
  const wrongJa = await fetch(BASE + '/api/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Accept-Language': 'ja-JP' },
    body: JSON.stringify({ username: 'nobody_here', password: 'wrong-password' })
  });
  const wrongJaJson = await wrongJa.json();
  check('API errors localized to Japanese',
        wrongJa.status === 401 && wrongJaJson.detail === jaDict.messages['用户名或密码不正确'], wrongJaJson);
  const gRes = await fetch(BASE + '/api/guest', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: '{}'
  });
  const gCookie = gRes.headers.getSetCookie()[0].split(';')[0];
  const localeApi = await fetch(BASE + '/api/locale', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Accept-Language': 'ja-JP', Cookie: gCookie },
    body: JSON.stringify({ locale: 'ja' })
  });
  const locJson = await localeApi.json();
  check('locale API accepts one of 20 language codes', localeApi.ok && locJson.locale === 'ja', locJson);

  const phoneReg = await fetch(BASE + '/api/register', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Accept-Language': 'af-ZA' },
    body: JSON.stringify({ phone: '+81 90 1234 5678', email: '' })
  });
  const phoneJson = await phoneReg.json();
  check('international phone registration gets neutral localized message',
        [503, 200].includes(phoneReg.status) && !CJK.test(phoneJson.detail || '')
        && !/海外|Overseas/i.test(phoneJson.detail || ''), { status: phoneReg.status, body: phoneJson });

  const email = 'global_ui_' + Date.now() + '@example.com';
  const mark = outboxSize();
  const reg = await fetch(BASE + '/api/register', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Accept-Language': 'af-ZA' },
    body: JSON.stringify({ email })
  });
  check('email quick registration request accepted', reg.ok, reg.status);
  const mailOk = await waitFor(async () => readOutboxSince(mark).some(m => m.to === email), 8000);
  const mail = readOutboxSince(mark).find(m => m.to === email) || {};
  check('verification email localized to English',
        mailOk && /My AI Error Notebook/.test(mail.subject || '')
        && /Your .* code is/i.test(mail.body || '') && !CJK.test(mail.subject || ''), mail);
  const mailText = [mail.subject, mail.body].join('\n');
  check('verification email body has no Chinese', mailOk && !CJK.test(mailText), mailText.slice(0, 200));

  // ================= 4) English app UI + 国际手机号绑定校验 =================
  const cookie = await loginCookie();
  const appCtx = await browser.createBrowserContext();
  const a = await appCtx.newPage();
  await a.setViewport({ width: 1366, height: 850 });
  watch(a, 'app-en');
  await a.setExtraHTTPHeaders({ 'Accept-Language': 'en-US,en;q=0.9' });
  await a.setCookie({ name: cookie.name, value: cookie.value, domain: '127.0.0.1', path: '/' });
  await a.setCookie({ name: 'gcl_lang', value: 'en-US', domain: '127.0.0.1', path: '/' });
  await a.goto(BASE + '/', { waitUntil: 'networkidle2' });
  await a.waitForSelector('article.shell-card', { timeout: 10000 });
  await sleep(600);
  leftovers = await chineseLeftovers(a);
  check('English app home has no Chinese chrome',
        leftovers.texts.length === 0 && leftovers.attrs.length === 0, leftovers);
  const subjEn = await a.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return { catalog: q.subjectCatalog, labels: q.subjectCatalog.map(s => q.subjectLabel(s)) };
  });
  check('English subject catalog is international (no 道法/语文)',
        !subjEn.catalog.includes('道法') && !subjEn.catalog.includes('语文')
        && subjEn.catalog.includes('数学') && subjEn.catalog.includes('生物')
        && subjEn.catalog.includes('地理') && subjEn.catalog.includes('信息技术')
        && subjEn.labels.includes('Mathematics') && subjEn.labels.includes('Biology')
        && subjEn.labels.includes('Geography') && subjEn.labels.includes('Computer Science')
        && !subjEn.labels.includes('Ethics & Law'), subjEn);
  const cnLinks = await a.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    q.openDetail(q.items[0]);
    const txt = (document.querySelector('.detail-head-side')?.innerText || '').replace(/\s+/g, ' ');
    const showCn = q.showCnResources;
    q.current = null;
    return { showCn, txt };
  });
  check('English detail hides China-only study links',
        cnLinks.showCn === false && !/B站|Bilibili|Smart Education|智慧教育/.test(cnLinks.txt), cnLinks);
  await sleep(200);
  const apiItems = await a.evaluate(async () => await (await fetch('/api/mistakes')).json());
  const iso = (apiItems.items && apiItems.items[0] && apiItems.items[0].created_at_iso) || '';
  check('API exposes timezone-aware created_at_iso', /[+-]\d\d:\d\d$/.test(iso), iso);

  const dynEn = await a.evaluate(() => {
    const T = s => window.I18N.t(s);
    const samples = [
      '已从「数学」改到「物理」',
      '（第 1/2 份）共 3 页，开始逐页批改…',
      '（第 1/2 份）正在上传 paper.pdf…',
      '小灯正在整理 2 张…',
      '上传 2 张图片',
      '还没有错题',
      '来自',
      '照片',
      '《paper.pdf》第 2 页',
      '（AI 未完成：error:模型返回内容为空或不是合法 json（官方已知偶发问题））',
      '关闭，回到 AI 自由问答',
      '当前讲解：2 条对话',
      '· 编号 #1',
      '当前 Store 版没有拿到 Microsoft Store 支付接口（当前 Edge 134.0）。请把 Microsoft Edge 更新到 134 或更高版本，然后完全退出并重新打开本应用再试。'
    ].map(s => T(s));
    const validSpec = { kind: 'geometry', title: 'Demo', steps: [{ title: 'Step', show: ['A'] }], elements: [
      { type: 'point', id: 'A', x: 0, y: 0 }, { type: 'point', id: 'B', x: 2, y: 0 },
      { type: 'segment', id: 's', a: 'A', b: 'B' }
    ] };
    const good = window.FigureSpec.render(validSpec);
    const bad = window.FigureSpec.render({ kind: 'geometry', elements: [] });
    const host = document.createElement('div');
    window.FigureSpec.mount(host, validSpec, {});
    const btns = [...host.querySelectorAll('button')].map(b => b.textContent);
    const invalidFence = window.renderFigureSpecs('<pre><code class="language-figure-spec">not-json</code></pre>');
    return { samples, goodHtml: good.html, badHtml: bad.html, btns, invalidFence };
  });
  check('English composed UI and FigureSpec strings are localized',
        dynEn.samples.every(s => s && !/[\u3400-\u9fff]/.test(s))
        && /Validated against given conditions/.test(dynEn.goodHtml)
        && /Figure validation failed/.test(dynEn.badHtml) && !/[\u3400-\u9fff]/.test(dynEn.badHtml)
        && dynEn.btns.join('|') === 'Previous|Next|Play'
        && /Could not parse the figure specification/.test(dynEn.invalidFence)
        && !/[\u3400-\u9fff]/.test(dynEn.invalidFence), dynEn);

  // 聊天项不能整块跳过 i18n：AI 正文保持原文，但“思考过程/展开收起”等 UI 控件必须翻译。
  await a.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    q.current = null;
    q.sendChat('Please explain x+1=2.', 'full', false);
  });
  await waitFor(async () => await a.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    return !q.chatSending && (q.chatMsgs || []).length >= 2;
  }), 10000);
  await sleep(700);
  const chatUi = await a.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    const buttons = [...document.querySelectorAll('.chat-msg-item button')]
      .map(b => (b.innerText || '').trim()).filter(Boolean);
    q.chatOpen = false;
    return buttons;
  });
  check('English chat controls are localized while AI text stays untouched',
        chatUi.some(x => /Reasoning/i.test(x)) && chatUi.every(x => !CJK.test(x)), chatUi);

  // 打开各弹窗扫描残留中文
  const modals = [
    ['upload', `q.openUpload()`], ['help', `q.showUploadHelp=true`], ['export', `q.openExport()`],
    ['trash', `q.openTrash()`], ['themes', `q.openThemes()`], ['phoneQR', `q.showPhoneQR=true`],
    ['prefs', `q.showPrefs=true`], ['pw', `q.openPw()`], ['delete', `q.openDelete()`],
    ['paywall', `q.openPaywall('')`], ['phone', `q.openPhone()`],
    ['guestbind', `q.openGuestBind('', 'info')`]
  ];
  for (const [name, code] of modals) {
    await a.evaluate((code) => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      eval(code);
    }, code);
    await sleep(400);
    leftovers = await chineseLeftovers(a);
    check('English modal clean: ' + name,
          leftovers.texts.length === 0 && leftovers.attrs.length === 0, leftovers);
    if (name === 'paywall') {
      await waitFor(async () => (await a.evaluate(() => document.body.innerText)).includes('See Store for pricing'), 4000);
      const payInfo = await a.evaluate(() => {
        const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
        return { payOpen: q.payOpen, text: document.body.innerText, fallbacks: (q.payPlans || []).map(p => p.fallback) };
      });
      const payText = payInfo.text;
      const idx = payText.indexOf('See Store for pricing');
      check('English paywall has no CNY assumption',
            idx >= 0 && !/¥/.test(payText.slice(Math.max(0, idx - 120))),
            { idx, payOpen: payInfo.payOpen, fallbacks: payInfo.fallbacks, slice: payText.slice(-500) });
    }
    await a.evaluate(() => {
      const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
      for (const k of ['showUpload', 'showUploadHelp', 'showExport', 'showTrash', 'showThemes', 'showPhoneQR',
        'showPrefs', 'showPw', 'showDelete', 'payOpen', 'showPhone', 'showGuestBind']) q[k] = false;
    });
    await sleep(160);
  }

  // 圈选原题弹窗：英文界面不残留中文
  await a.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    q.openDetail(q.items[0]);
    q.$nextTick(() => {
      q.zoom(q.current.orig_url || q.current.page_url);
      q.openRecrop();
    });
  });
  await sleep(900);
  const recropInfo = await a.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    const modal = document.querySelector('.recrop-modal');
    return {
      open: q.showRecrop, hasModal: !!modal, w: q.recropW, buttons: modal ? [...modal.querySelectorAll('.recrop-tool, .recrop-actions button')].map(x => x.textContent.trim()) : []
    };
  });
  leftovers = await chineseLeftovers(a, '.recrop-modal');
  check('English recrop modal clean',
        recropInfo.open && recropInfo.hasModal && recropInfo.w > 0
        && recropInfo.buttons.some(x => /Lasso/.test(x))
        && leftovers.texts.length === 0 && leftovers.attrs.length === 0,
        { recropInfo, leftovers });
  await a.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    q.closeRecrop();
    q.current = null;
  });
  await sleep(200);

  // 国际手机号绑定：前端接受 +81 格式，后端返回中性本地化提示
  await a.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    q.openPhone();
    q.bindPhone = '+81 90 1234 5678';
  });
  await sleep(300);
  const phoneModal = await a.evaluate(() => {
    const input = document.querySelector('input[type="tel"]');
    const btn = [...document.querySelectorAll('button')].find(b => (b.textContent || '').includes('Send code'));
    return { value: input?.value, disabled: btn?.disabled, placeholder: input?.placeholder };
  });
  check('international phone accepted by bind UI',
        phoneModal.value === '+81 90 1234 5678' && phoneModal.disabled === false
        && /\+81/.test(phoneModal.placeholder || ''), phoneModal);
  await a.evaluate(() => {
    const btn = [...document.querySelectorAll('button')].find(b => (b.textContent || '').includes('Send code'));
    if (btn) btn.click();
  });
  const phoneErr = await waitFor(async () => await a.evaluate(() => {
    const q = document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    const el = [...document.querySelectorAll('p')].find(p => (p.className || '').includes('text-rose-600') && (p.innerText || '').includes('SMS verification'));
    return !!(q && q.bindErr && !q.bindBusy && el);
  }), 6000);
  const bindErr = await a.evaluate(() => {
    const el = [...document.querySelectorAll('p')].find(p => (p.className || '').includes('text-rose-600') && /SMS|发送失败/.test(p.innerText || ''));
    return el ? el.innerText.trim() : '';
  });
  check('international phone bind error is neutral English',
        phoneErr && bindErr && !CJK.test(bindErr) && !/Overseas/i.test(bindErr) && /SMS verification/i.test(bindErr), bindErr);

  check('no browser page/console errors during globalization flows', allErrors.length === 0, allErrors);
  await browser.close();
  fs.writeFileSync(path.join(OUT, 'globalization-report.json'),
    JSON.stringify({ ok: true, tests: results.length, results }, null, 2));
  console.log('PASS globalization UI test (' + results.length + ' checks)');
})().catch(async e => {
  console.error(e && e.stack || e);
  try {
    fs.writeFileSync(path.join(OUT, 'globalization-report.json'),
      JSON.stringify({ ok: false, error: String(e && e.message || e), results }, null, 2));
  } catch (_) {}
  process.exit(1);
});
