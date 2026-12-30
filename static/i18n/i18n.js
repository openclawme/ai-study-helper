/* 轻量 i18n：源文案（简体中文）作为 msgid，译文放在 locales/*.json。
   支持 20 种界面语言；缺失词条一律回退英文。 */
(function () {
  'use strict';

  var SOURCE = 'zh-CN';
  var FALLBACK = 'en-US';
  var COOKIE = 'gcl_lang';
  var LANGUAGES = [
    { code: 'zh-CN', short: '中文', label: '简体中文' },
    { code: 'zh-TW', short: '繁中', label: '繁體中文（台灣）' },
    { code: 'en-US', short: 'EN', label: 'English' },
    { code: 'es', short: 'ES', label: 'Español' },
    { code: 'pt', short: 'PT', label: 'Português' },
    { code: 'fr', short: 'FR', label: 'Français' },
    { code: 'de', short: 'DE', label: 'Deutsch' },
    { code: 'it', short: 'IT', label: 'Italiano' },
    { code: 'nl', short: 'NL', label: 'Nederlands' },
    { code: 'pl', short: 'PL', label: 'Polski' },
    { code: 'ru', short: 'RU', label: 'Русский' },
    { code: 'tr', short: 'TR', label: 'Türkçe' },
    { code: 'ar', short: 'AR', label: 'العربية' },
    { code: 'hi', short: 'HI', label: 'हिन्दी' },
    { code: 'id', short: 'ID', label: 'Bahasa Indonesia' },
    { code: 'ms', short: 'MS', label: 'Bahasa Melayu' },
    { code: 'ja', short: 'JA', label: '日本語' },
    { code: 'ko', short: 'KO', label: '한국어' },
    { code: 'th', short: 'TH', label: 'ไทย' },
    { code: 'vi', short: 'VI', label: 'Tiếng Việt' }
  ];

  function normalize(v) {
    v = String(v || '').trim().replace(/_/g, '-');
    if (!v) return '';
    var low = v.toLowerCase();
    if (low === 'zh' || low === 'zh-cn' || low === 'zh-sg' || low.indexOf('zh-hans') === 0) return 'zh-CN';
    if (low === 'zh-tw' || low === 'zh-hk' || low === 'zh-mo' || low.indexOf('zh-hant') === 0) return 'zh-TW';
    if (low === 'en' || low.indexOf('en-') === 0) return 'en-US';
    var base = low.split('-')[0];
    if (base === 'zh') return 'zh-CN';
    for (var i = 0; i < LANGUAGES.length; i++) {
      if (LANGUAGES[i].code === base) return LANGUAGES[i].code;
    }
    return '';
  }

  function languageMeta(code) {
    for (var i = 0; i < LANGUAGES.length; i++) {
      if (LANGUAGES[i].code === code) return LANGUAGES[i];
    }
    return LANGUAGES[0];
  }

  function readCookie() {
    var m = document.cookie.match(new RegExp('(?:^|; )' + COOKIE + '=([^;]*)'));
    return m ? decodeURIComponent(m[1]) : '';
  }

  function writeCookie(locale) {
    document.cookie = COOKIE + '=' + encodeURIComponent(locale) +
      '; path=/; max-age=31536000; SameSite=Lax';
  }

  function readManual() {
    try { return normalize(localStorage.getItem('gcl_lang_manual')); } catch (e) { return ''; }
  }

  // 语言优先级：用户在应用内的明确选择 > 启动参数（Windows 壳传入系统语言）
  // > 浏览器/系统语言 > 英文。Cookie/localStorage 中的 gcl_lang 只是给服务端与
  // 离线页用的副本，不反过来锁死语言，保证换系统语言或首次安装即自动匹配。
  function chooseLocale() {
    var manual = readManual();
    if (manual) return manual;
    var q = normalize(new URLSearchParams(location.search).get('lang'));
    if (q) return q;
    var nav = '';
    var prefs = (navigator.languages && navigator.languages.length)
      ? navigator.languages : [navigator.language];
    for (var i = 0; i < prefs.length; i++) {
      var n = normalize(prefs[i]);
      if (n) { nav = n; break; }
    }
    return nav || FALLBACK;
  }

  var locale = chooseLocale();
  try { localStorage.setItem(COOKIE, locale); } catch (e) {}
  writeCookie(locale);
  var messages = {};
  var patterns = [];
  var fbMessages = {};
  var fbPatterns = [];
  var subjectMeta = {
    catalog: ['语文', '数学', '英语', '物理', '化学', '历史', '道法'],
    labels: { '语文': '语文', '数学': '数学', '英语': '英语', '物理': '物理',
              '化学': '化学', '历史': '历史', '道法': '道法' }
  };

  function fetchTable(loc) {
    return fetch('/i18n/locales/' + loc + '.json', { cache: 'no-cache' })
      .then(function (r) { if (!r.ok) throw new Error('locale ' + r.status); return r.json(); })
      .then(function (data) {
        return {
          messages: (data && data.messages) || {},
          patterns: (data && data.patterns) || [],
          subjects: (data && data.subjects) || null
        };
      });
  }

  function load() {
    if (locale === SOURCE) {
      return fetchTable(SOURCE).then(function (t) {
        if (t.subjects && t.subjects.catalog && t.subjects.labels) subjectMeta = t.subjects;
      }).catch(function () {});
    }
    var fbPromise = fetchTable(FALLBACK).catch(function () { return { messages: {}, patterns: [], subjects: null }; });
    if (locale === FALLBACK) {
      return fbPromise.then(function (fb) {
        messages = fb.messages; patterns = fb.patterns;
        if (fb.subjects && fb.subjects.catalog) subjectMeta = fb.subjects;
      });
    }
    return Promise.all([fetchTable(locale).catch(function () { return null; }), fbPromise]).then(function (res) {
      var primary = res[0], fb = res[1] || { messages: {}, patterns: [], subjects: null };
      if (!primary) {
        // 该语言词典不可用：整页回退英文
        locale = FALLBACK;
        try { localStorage.setItem(COOKIE, locale); } catch (e) {}
        writeCookie(locale);
        messages = fb.messages; patterns = fb.patterns;
        if (fb.subjects && fb.subjects.catalog) subjectMeta = fb.subjects;
      } else {
        messages = primary.messages; patterns = primary.patterns;
        fbMessages = fb.messages; fbPatterns = fb.patterns;
        if (primary.subjects && primary.subjects.catalog) subjectMeta = primary.subjects;
        else if (fb.subjects && fb.subjects.catalog) subjectMeta = fb.subjects;
      }
    });
  }

  var ready = load();

  var _reCache = Object.create(null);
  function lookup(core, msgs, pats) {
    if (Object.prototype.hasOwnProperty.call(msgs, core)) return msgs[core];
    for (var i = 0; i < pats.length; i++) {
      var p = pats[i];
      try {
        var re = _reCache[p.re];
        if (!re) { re = new RegExp(p.re); _reCache[p.re] = re; }
        var m = re.exec(core);
        if (m) {
          var out = core.replace(re, function () {
            var args = arguments;
            return String(p.to).replace(/\{(\d+)\}/g, function (_, n) {
              var val = args[+n] == null ? '' : String(args[+n]);
              // 捕获组里若是另一条界面文案（例如“删除失败：<网络提示>”），一起翻译；
              // 纯数字、英文品牌或用户数据通常不会命中词表，会原样保留。
              if (val && val !== core && val.length <= 300 && /[\u3400-\u9fff]/.test(val)) {
                var sub = translateString(val);
                if (sub) return sub;
              }
              return val;
            });
          });
          if (out !== core) return out;
        }
      } catch (e) {}
    }
    return null;
  }

  function prefixTranslation(core, msgs) {
    // 动态拼接：如“删除失败：<原因>”“这些没传上去 —— <列表>”。
    // 只认以冒号/破折号/省略号/空白结尾、长度 >=2 的词条，避免把普通句子
    // 按“我”“它”这类短词误拆。
    var best = '';
    for (var key in msgs) {
      if (!Object.prototype.hasOwnProperty.call(msgs, key)) continue;
      if (key.length < 2 || key.length >= core.length || core.indexOf(key) !== 0) continue;
      if (typeof msgs[key] !== 'string') continue;
      var tail = key.charAt(key.length - 1);
      if ('：:!！?？—–-…'.indexOf(tail) < 0 && !/\s/.test(tail)) continue;
      if (key.length > best.length) best = key;
    }
    if (!best) return null;
    var rest = core.slice(best.length);
    if (!rest) return msgs[best];
    var m = /^(\s*)([\s\S]*?)(\s*)$/.exec(rest);
    if (!m) return msgs[best] + translateCore(rest);
    return msgs[best] + m[1] + (m[2] ? translateCore(m[2]) : '') + m[3];
  }

  function translateCore(core) {
    var out = lookup(core, messages, patterns);
    if (out != null) return out;
    if (locale !== SOURCE && locale !== FALLBACK) {
      out = lookup(core, fbMessages, fbPatterns);
      if (out != null) return out;
    }
    out = prefixTranslation(core, messages);
    if (out != null) return out;
    if (locale !== SOURCE && locale !== FALLBACK) {
      out = prefixTranslation(core, fbMessages);
      if (out != null) return out;
    }
    return core;
  }

  function translateString(s) {
    s = String(s == null ? '' : s);
    var m = /^(\s*)([\s\S]*?)(\s*)$/.exec(s);
    if (!m) return s;
    var core = m[2].replace(/\s+/g, ' ').trim();
    if (!core) return s;
    return m[1] + translateCore(core) + m[3];
  }

  var SKIP_TAGS = { SCRIPT: 1, STYLE: 1, NOSCRIPT: 1, TEXTAREA: 1, CODE: 1, PRE: 1, SVG: 1 };
  var SKIP_SELECTOR = '[data-no-i18n],.rich,.ai-content,.katex,.user-content,.chat-msg-item';

  function skip(el) {
    if (!el || el.nodeType !== 1) return false;
    if (SKIP_TAGS[el.tagName]) return true;
    try { return el.closest(SKIP_SELECTOR) != null; } catch (e) { return false; }
  }

  function translateTextNode(node) {
    if (locale === SOURCE) return;
    if (!node || node.nodeType !== 3) return;
    if (skip(node.parentElement)) return;
    var raw = node.nodeValue || '';
    if (!raw) return;
    if (locale === FALLBACK && /[。，；：！？]/.test(raw) && !/[㐀-鿿]/.test(raw)) {
      node.nodeValue = raw.replace(/。/g, '.').replace(/，/g, ', ').replace(/；/g, '; ')
        .replace(/：/g, ': ').replace(/！/g, '!').replace(/？/g, '?').replace(/\.\./g, '.');
      return;
    }
    if (!/[㐀-鿿]/.test(raw)) return;
    if (raw.indexOf('{{') >= 0 || raw.indexOf('v-if') >= 0) return;
    var out = translateString(raw);
    if (locale === FALLBACK) {
      out = out.replace(/。/g, '.').replace(/，/g, ', ').replace(/；/g, '; ')
               .replace(/：/g, ': ').replace(/！/g, '!').replace(/？/g, '?')
               .replace(/\b1 questions\b/g, '1 question')
               .replace(/\b1 animations\b/g, '1 animation')
               .replace(/\b1 items\b/g, '1 item');
    }
    if (out !== raw) node.nodeValue = out;
  }

  var ATTRS = ['placeholder', 'title', 'aria-label', 'alt'];

  function translateAttrs(el) {
    if (!el || el.nodeType !== 1) return;
    if (skip(el) && el.tagName !== 'TEXTAREA' && el.tagName !== 'INPUT') return;
    for (var i = 0; i < ATTRS.length; i++) {
      var a = ATTRS[i], v = el.getAttribute(a);
      if (!v || !/[㐀-鿿]/.test(v)) continue;
      var out = translateString(v);
      if (out !== v) el.setAttribute(a, out);
    }
  }

  function updatePrivacyLinks(root) {
    var scope = root && root.querySelectorAll ? root : document;
    var isZh = locale === SOURCE || locale === 'zh-TW';
    var href = isZh ? '/privacy' : '/privacy/en';
    scope.querySelectorAll('a[href="/privacy"], a[href="/privacy/en"]').forEach(function (a) {
      a.setAttribute('href', href);
    });
    if (root && root.matches && root.matches('a[href="/privacy"], a[href="/privacy/en"]')) {
      root.setAttribute('href', href);
    }
  }

  function translateDOM(root) {
    if (!root) return;
    if (root.nodeType === 3) { translateTextNode(root); return; }
    if (root.nodeType !== 1 && root.nodeType !== 9) return;
    if (root.nodeType === 1) translateAttrs(root);
    var walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, {
      acceptNode: function (n) {
        if (n.nodeType === 1 && skip(n)) return NodeFilter.FILTER_REJECT;
        if (n.nodeType === 3 && skip(n.parentElement)) return NodeFilter.FILTER_REJECT;
        return NodeFilter.FILTER_ACCEPT;
      }
    });
    var n;
    while ((n = walker.nextNode())) {
      if (n.nodeType === 3) translateTextNode(n);
      else translateAttrs(n);
    }
    try {
      root.querySelectorAll('input,textarea').forEach(translateAttrs);
    } catch (e) {}
    try { updatePrivacyLinks(root); } catch (e) {}
  }

  function updateLabels() {
    var title = document.title;
    if (title && /[㐀-鿿]/.test(title)) {
      var t = translateString(title);
      if (t && t !== title) document.title = t;
    }
    var meta = languageMeta(locale);
    document.querySelectorAll('.i18n-toggle-label').forEach(function (el) { el.textContent = meta.short; });
    document.documentElement.lang = locale;
    document.documentElement.dir = locale === 'ar' ? 'rtl' : 'ltr';
    updatePrivacyLinks(document);
  }

  function setLocale(next) {
    next = normalize(next);
    if (!next) next = FALLBACK;
    try { localStorage.setItem(COOKIE, next); localStorage.setItem('gcl_lang_manual', next); } catch (e) {}
    writeCookie(next);
    syncLocale(next);
    try {
      var u = new URL(location.href);
      if (u.searchParams.has('lang')) {
        u.searchParams.delete('lang');
        history.replaceState(null, '', u.pathname + (u.search || '') + u.hash);
      }
    } catch (e) {}
    location.reload();
  }

  function toggle() { setLocale(locale === SOURCE ? FALLBACK : SOURCE); }

  function openPicker() {
    var old = document.getElementById('gcl-lang-picker');
    if (old) { old.remove(); return; }
    var wrap = document.createElement('div');
    wrap.id = 'gcl-lang-picker';
    wrap.setAttribute('role', 'dialog');
    wrap.setAttribute('aria-modal', 'true');
    wrap.setAttribute('aria-label', translateString('选择界面语言'));
    wrap.style.cssText = 'position:fixed;inset:0;z-index:2147483000;background:rgba(15,23,42,.55);display:flex;align-items:flex-end;justify-content:center;padding:0;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;direction:ltr';
    var card = document.createElement('div');
    card.style.cssText = 'background:#fff;color:#0f172a;width:100%;max-width:520px;max-height:82vh;border-radius:20px 20px 0 0;box-shadow:0 -12px 40px rgba(15,23,42,.25);display:flex;flex-direction:column;overflow:hidden';
    var head = document.createElement('div');
    head.style.cssText = 'display:flex;align-items:center;gap:10px;padding:14px 16px;border-bottom:1px solid #e2e8f0';
    var title = document.createElement('b');
    title.style.cssText = 'flex:1;font-size:15px';
    title.textContent = translateString('选择界面语言');
    var close = document.createElement('button');
    close.type = 'button';
    close.textContent = translateString('关闭');
    close.style.cssText = 'border:0;background:#f1f5f9;color:#475569;border-radius:10px;padding:7px 12px;font-size:12px;font-weight:700;cursor:pointer';
    close.onclick = function () { wrap.remove(); };
    head.appendChild(title); head.appendChild(close);
    var list = document.createElement('div');
    list.style.cssText = 'overflow-y:auto;padding:8px;display:grid;grid-template-columns:1fr;gap:4px';
    LANGUAGES.forEach(function (lang) {
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.lang = lang.code;
      var active = lang.code === locale;
      btn.style.cssText = 'display:flex;align-items:center;gap:10px;width:100%;text-align:left;border:1px solid ' +
        (active ? '#6366f1' : 'transparent') + ';background:' + (active ? '#eef2ff' : '#fff') +
        ';color:#0f172a;border-radius:12px;padding:11px 12px;font-size:14px;cursor:pointer';
      var name = document.createElement('span');
      name.style.cssText = 'flex:1;font-weight:600';
      name.textContent = lang.label;
      var code = document.createElement('span');
      code.style.cssText = 'font-size:11px;color:#94a3b8';
      code.textContent = lang.code;
      btn.appendChild(name); btn.appendChild(code);
      btn.onclick = function () { wrap.remove(); if (!active) setLocale(lang.code); };
      list.appendChild(btn);
    });
    card.appendChild(head); card.appendChild(list); wrap.appendChild(card);
    wrap.addEventListener('click', function (e) { if (e.target === wrap) wrap.remove(); });
    document.body.appendChild(wrap);
    close.focus();
  }

  function syncLocale(loc) {
    if (location.pathname === '/login' || location.pathname === '/privacy') return;
    try {
      fetch('/api/locale', {
        method: 'POST', keepalive: true,
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ locale: loc })
      }).catch(function () {});
    } catch (e) {}
  }

  var observer = null;
  function startObserver() {
    if (observer || !document.body) return;
    observer = new MutationObserver(function (muts) {
      if (locale === SOURCE) return;
      for (var i = 0; i < muts.length; i++) {
        var m = muts[i];
        if (m.type === 'characterData') translateTextNode(m.target);
        else if (m.type === 'attributes') translateAttrs(m.target);
        else if (m.type === 'childList') {
          for (var j = 0; j < m.addedNodes.length; j++) translateDOM(m.addedNodes[j]);
        }
      }
    });
    observer.observe(document.body, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ATTRS });
  }

  var _confirm = window.confirm;
  window.confirm = function (msg) { return _confirm.call(window, locale !== SOURCE ? translateString(msg) : msg); };
  var _alert = window.alert;
  window.alert = function (msg) { return _alert.call(window, locale !== SOURCE ? translateString(msg) : msg); };

  window.I18N = {
    ready: ready,
    languages: LANGUAGES.slice(),
    normalize: normalize,
    subjects: function () { return subjectMeta; },
    t: translateString,
    translateDOM: translateDOM,
    setLocale: setLocale,
    openPicker: openPicker,
    toggle: toggle,
    updateLabels: updateLabels
  };
  Object.defineProperty(window.I18N, 'locale', {
    get: function () { return locale; },
    enumerable: true
  });

  ready.then(function () {
    updateLabels();
    syncLocale(locale);
    if (document.body) { translateDOM(document.body); startObserver(); }
    else document.addEventListener('DOMContentLoaded', function () { translateDOM(document.body); startObserver(); });
    try { window.dispatchEvent(new CustomEvent('gcl-i18n-ready', { detail: { locale: locale } })); } catch (e) {}
  });
})();
