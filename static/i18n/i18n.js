/* 轻量 i18n：源文案作为 msgid（gettext 风格），译文只放在 locales/*.json。
   这样模板里不出现英文/if(lang) 分支；以后加语言只加一个词表。 */
(function () {
  'use strict';

  var SUPPORTED = ['zh-CN', 'en-US'];
  var DEFAULT = 'zh-CN';
  var COOKIE = 'gcl_lang';

  function normalize(v) {
    v = String(v || '').trim().replace('_', '-');
    if (!v) return '';
    var low = v.toLowerCase();
    if (low.indexOf('en') === 0) return 'en-US';
    if (low.indexOf('zh') === 0) return 'zh-CN';
    // Future locales: add locales/<tag>.json; no JS change is needed.
    // Keep a conservative BCP-47 shape so cookie/query input cannot become a path.
    return /^[a-z]{2}(-[A-Za-z]{2,8})?$/.test(v) ? v : '';
  }

  function readCookie() {
    var m = document.cookie.match(new RegExp('(?:^|; )' + COOKIE + '=([^;]*)'));
    return m ? decodeURIComponent(m[1]) : '';
  }

  function writeCookie(locale) {
    document.cookie = COOKIE + '=' + encodeURIComponent(locale) +
      '; path=/; max-age=31536000; SameSite=Lax';
  }

  function chooseLocale() {
    var q = normalize(new URLSearchParams(location.search).get('lang'));
    if (q) return q;
    try {
      var saved = normalize(localStorage.getItem(COOKIE));
      if (saved) return saved;
    } catch (e) {}
    var c = normalize(readCookie());
    if (c) return c;
    var nav = normalize(navigator.language || (navigator.languages && navigator.languages[0]));
    return nav || DEFAULT;
  }

  var locale = chooseLocale();
  // Let the backend/AI know the initial choice too (not only after a manual toggle).
  try { localStorage.setItem(COOKIE, locale); } catch (e) {}
  document.cookie = COOKIE + '=' + encodeURIComponent(locale) +
    '; path=/; max-age=31536000; SameSite=Lax';
  var messages = {};
  var patterns = [];

  function load() {
    if (locale === DEFAULT) return Promise.resolve();
    return fetch('/i18n/locales/' + locale + '.json', { cache: 'no-cache' })
      .then(function (r) { if (!r.ok) throw new Error('locale ' + r.status); return r.json(); })
      .then(function (data) {
        messages = (data && data.messages) || {};
        patterns = (data && data.patterns) || [];
      })
      .catch(function () { locale = DEFAULT; messages = {}; patterns = []; });
  }

  var ready = load();

  function translateCore(core) {
    if (Object.prototype.hasOwnProperty.call(messages, core)) return messages[core];
    for (var i = 0; i < patterns.length; i++) {
      var p = patterns[i];
      try {
        var re = new RegExp(p.re);
        var m = re.exec(core);
        if (m) {
          var out = core.replace(re, function () {
            var args = arguments;
            return String(p.to).replace(/\{(\d+)\}/g, function (_, n) {
              return args[+n] == null ? '' : args[+n];
            });
          });
          // 通用兜底模式（如 "^(.+) (\\d+)$"）可能先匹配，却只是原样返回。
          // 这种不算命中，继续往下找更具体的规则，否则后面的翻译永远轮不到。
          if (out !== core) return out;
        }
      } catch (e) {}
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
  var SKIP_SELECTOR = '[data-no-i18n],.rich,.ai-content,.katex,.user-content';

  function skip(el) {
    if (!el || el.nodeType !== 1) return false;
    if (SKIP_TAGS[el.tagName]) return true;
    try { return el.closest(SKIP_SELECTOR) != null; } catch (e) { return false; }
  }

  function translateTextNode(node) {
    if (!node || node.nodeType !== 3) return;
    if (skip(node.parentElement)) return;
    var raw = node.nodeValue || '';
    if (!raw) return;
    if (locale === 'en-US' && /[。，；：！？]/.test(raw) && !/[㐀-鿿]/.test(raw)) {
      node.nodeValue = raw.replace(/。/g, '.').replace(/，/g, ', ').replace(/；/g, '; ')
        .replace(/：/g, ': ').replace(/！/g, '!').replace(/？/g, '?').replace(/\.\./g, '.');
      return;
    }
    if (!/[㐀-鿿]/.test(raw)) return;
    if (raw.indexOf('{{') >= 0 || raw.indexOf('v-if') >= 0) return;
    var out = translateString(raw);
    if (locale === 'en-US') {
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
    // TreeWalker intentionally rejects textarea to protect user input; translate its placeholder separately.
    try {
      root.querySelectorAll('input,textarea').forEach(translateAttrs);
    } catch (e) {}
  }

  function updateLabels() {
    var title = document.title;
    if (title && /[\u3400-\u9fff]/.test(title)) {
      var t = translateString(title);
      if (t && t !== title) document.title = t;
    }
    var label = locale === 'en-US' ? '中文' : 'EN';
    document.querySelectorAll('.i18n-toggle-label').forEach(function (el) { el.textContent = label; });
    document.documentElement.lang = locale;
  }

  function setLocale(next) {
    next = normalize(next) || DEFAULT;
    try { localStorage.setItem(COOKIE, next); } catch (e) {}
    writeCookie(next);
    syncLocale(next);
    // A ?lang=... from a shared link must not override the user's click after reload.
    try {
      var u = new URL(location.href);
      if (u.searchParams.has('lang')) {
        u.searchParams.delete('lang');
        history.replaceState(null, '', u.pathname + (u.search || '') + u.hash);
      }
    } catch (e) {}
    location.reload();
  }

  function toggle() { setLocale(locale === 'en-US' ? 'zh-CN' : 'en-US'); }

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
  window.confirm = function (msg) { return _confirm.call(window, locale === 'en-US' ? translateString(msg) : msg); };
  var _alert = window.alert;
  window.alert = function (msg) { return _alert.call(window, locale === 'en-US' ? translateString(msg) : msg); };

  window.I18N = {
    ready: ready,
    locale: locale,
    t: translateString,
    translateDOM: translateDOM,
    setLocale: setLocale,
    toggle: toggle,
    updateLabels: updateLabels
  };

  ready.then(function () {
    updateLabels();
    syncLocale(locale);
    if (document.body) { translateDOM(document.body); startObserver(); }
    else document.addEventListener('DOMContentLoaded', function () { translateDOM(document.body); startObserver(); });
  });
})();
