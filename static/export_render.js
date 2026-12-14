/* 导出「全新题」PDF 用的页面渲染脚本。
 *
 * 和数据一起塞进本地临时 HTML，由无头 Chromium 打开并打印成 PDF：
 *   · marked 解析 Markdown；KaTeX 渲染数学公式（和网页端同款）
 *   · DOMPurify 过滤模型输出里的 HTML（试卷图片可能带来提示注入）
 *   · FigureSpec 渲染 figure-spec（约束校验不过就退回原图裁剪）
 *   · 非数学 SVG 再走一遍 DOMPurify（服务端已做过一次白名单清洗）
 */
(function () {
  'use strict';

  function escapeHtml(s) {
    return String(s == null ? '' : s).replace(/[&<>]/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c];
    });
  }

  function decodeEntities(s) {
    return String(s).replace(/&(#x?[0-9a-fA-F]+|[a-zA-Z]+);/g, function (m, e) {
      if (e.charAt(0) === '#') {
        var n = (e.charAt(1) === 'x' || e.charAt(1) === 'X')
          ? parseInt(e.slice(2), 16) : parseInt(e.slice(1), 10);
        return isNaN(n) ? m : String.fromCharCode(n);
      }
      var map = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: ' ' };
      return map[e] !== undefined ? map[e] : m;
    });
  }

  var LATEX_CMD = new RegExp(
    '\\\\(?:frac|dfrac|tfrac|sqrt|text|mathrm|mathbf|mathit|operatorname|' +
    'times|div|pm|mp|cdot|ast|leq|geq|neq|approx|equiv|sim|propto|infty|' +
    'Omega|omega|alpha|beta|gamma|delta|epsilon|varepsilon|theta|lambda|mu|' +
    'nu|pi|rho|sigma|tau|phi|varphi|chi|psi|Delta|Gamma|Theta|Lambda|Sigma|' +
    'Phi|Psi|sum|prod|int|oint|angle|triangle|parallel|perp|circ|because|' +
    'therefore|overline|underline|vec|hat|bar|dot|ddot|left|right|begin|end|' +
    'quad|qquad|sin|cos|tan|cot|sec|csc|log|ln|lg|max|min|lim|' +
    'to|rightarrow|leftarrow|Rightarrow|Leftrightarrow|' +
    'uparrow|downarrow|updownarrow|xrightarrow|xleftarrow|overset|underset|' +
    'subset|supset|subseteq|supseteq|forall|exists|partial|nabla|' +
    'binom|pmatrix|bmatrix|vmatrix|cases|array|aligned|gathered|' +
    'approx|propto|simeq|cong|ll|gg|odot|otimes|oplus|' +
    'deg|prime|ldots|cdots|vdots|ddots|displaystyle|limits)\\b'
  );
  var CHEM_FORMULA = /^(?=[A-Za-z0-9_()·]*\d)(?:[A-Z][a-z]?\d*_?\d*|\([A-Za-z0-9_]*\)_?\d*){2,}$/;
  var MATH_CHAR = /[A-Za-z0-9\s=+\-*/^_{}()\[\].,\\<>|]/;
  var MATH_PLACEHOLDER = /%%MATH(\d+)%%/g;

  function wrapBareLatexInLine(line) {
    if (line.indexOf('$') >= 0) return line;
    if (/^\s*\|/.test(line)) return line;
    if (!LATEX_CMD.test(line) && !(/\d/.test(line) && /[_()]/.test(line))) return line;
    var prefix = '';
    var mp = /^(\s*(?:[-*+]|\d+[.)])\s+|\s*#{1,6}\s+|\s*>\s*)/.exec(line);
    var body = line;
    if (mp) { prefix = mp[0]; body = line.slice(prefix.length); }
    var stash = [];
    var masked = body.replace(
      /\\(?:text|textrm|textit|mathrm|mathbf|mathit|operatorname|mbox)\s*\{[^{}]*\}/g,
      function (m) { stash.push(m); return 'QzT' + (stash.length - 1) + 'TzQ'; }
    );
    var unmask = function (s) {
      return s.replace(/QzT(\d+)TzQ/g, function (m, k) { return stash[+k]; });
    };
    var out = '', i = 0;
    while (i < masked.length) {
      if (!MATH_CHAR.test(masked[i])) { out += masked[i++]; continue; }
      var j = i;
      while (j < masked.length && MATH_CHAR.test(masked[j])) j++;
      var raw = unmask(masked.slice(i, j));
      var t = raw.trim();
      var isMath = LATEX_CMD.test(raw) || CHEM_FORMULA.test(t);
      if (isMath) {
        var at = raw.indexOf(t);
        var lead = raw.slice(0, at), trail = raw.slice(at + t.length);
        var whole = (out.trim() === '' && lead.trim() === '' && masked.slice(j).trim() === '');
        var d = whole ? '$$' : '$';
        out += lead + d + t + d + trail;
      } else {
        out += raw;
      }
      i = j;
    }
    return prefix + out;
  }

  var MATH_SPAN_RE = /\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\]|\\\([\s\S]+?\\\)|\$[^$\n]+?\$/g;

  function autoWrapBareLatex(text) {
    var stash = [];
    var masked = String(text).replace(MATH_SPAN_RE, function (m) {
      stash.push(m);
      return '\u0001' + (stash.length - 1) + '\u0001';
    });
    var lines = masked.split('\n'), inFence = false, out = [];
    lines.forEach(function (line, idx) {
      if (/^\s*```/.test(line)) { inFence = !inFence; out.push(line); return; }
      if (inFence) { out.push(line); return; }
      var w = wrapBareLatexInLine(line);
      out.push(w);
      var isBlock = /^\s*\$\$[\s\S]+\$\$\s*$/.test(w);
      var next = lines[idx + 1];
      if (isBlock && next !== undefined && next.trim() !== '') out.push('');
    });
    return out.join('\n').replace(/\u0001(\d+)\u0001/g, function (m, k) {
      return stash[+k] === undefined ? m : stash[+k];
    });
  }

  function protectMath(text) {
    var store = [];
    var re = /\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\]|\\\([\s\S]+?\\\)|\$[^$\n]+?\$/g;
    var out = String(text).replace(re, function (m) {
      store.push(m);
      return '%%MATH' + (store.length - 1) + '%%';
    });
    return { text: out, store: store };
  }

  function restoreMath(html, store) {
    return html.replace(MATH_PLACEHOLDER, function (m, i) {
      var v = store[+i];
      return (v === undefined) ? m : v;
    });
  }

  function sanitizeRichHtml(html) {
    if (window.DOMPurify && typeof window.DOMPurify.sanitize === 'function') {
      return window.DOMPurify.sanitize(html, {
        USE_PROFILES: { html: true, svg: true, svgFilters: true },
        FORBID_TAGS: ['script', 'style', 'foreignObject', 'animate', 'animateTransform', 'set',
                      'form', 'input', 'button', 'textarea', 'select', 'option',
                      'iframe', 'object', 'embed'],
        FORBID_ATTR: ['onload', 'onclick', 'onerror', 'onmouseover', 'onfocus', 'onmouseenter']
      });
    }
    return '<p>' + escapeHtml(html).replace(/\n/g, '<br>') + '</p>';
  }

  function mdToHtml(text) {
    if (!text) return '';
    var prepared = protectMath(autoWrapBareLatex(text));
    var html;
    if (window.marked && typeof window.marked.parse === 'function') {
      try { html = window.marked.parse(prepared.text, { breaks: true, gfm: true }); }
      catch (e) { html = '<p>' + escapeHtml(prepared.text).replace(/\n/g, '<br>') + '</p>'; }
    } else {
      html = '<p>' + escapeHtml(prepared.text).replace(/\n/g, '<br>') + '</p>';
    }
    return sanitizeRichHtml(restoreMath(html, prepared.store));
  }

  function paintRich(el, text) {
    el.innerHTML = mdToHtml(text);
    if (window.renderMathInElement) {
      try {
        window.renderMathInElement(el, {
          delimiters: [
            { left: '$$', right: '$$', display: true },
            { left: '\\[', right: '\\]', display: true },
            { left: '$', right: '$', display: false },
            { left: '\\(', right: '\\)', display: false }
          ],
          throwOnError: false,
          ignoredTags: ['script', 'noscript', 'style', 'textarea', 'pre', 'code']
        });
      } catch (e) { /* 公式失败不影响文字 */ }
    }
  }

  function normalizeSpec(s) {
    if (!s || typeof s !== 'object') return s;
    if (!s.elements && !s.function && ['quadratic', 'linear', 'inverse'].indexOf(s.form) >= 0) {
      var fn = { form: s.form };
      ['a', 'b', 'c', 'k', 'domain', 'yrange'].forEach(function (k) {
        if (s[k] !== undefined) fn[k] = s[k];
      });
      var norm = { kind: 'function', function: fn,
                   viewBox: Array.isArray(s.viewBox) && s.viewBox.length === 4 ? s.viewBox : [0, 0, 640, 400] };
      if (Array.isArray(s.key_points)) norm.key_points = s.key_points;
      if (s.title) norm.title = String(s.title);
      return norm;
    }
    return s;
  }

  function figureHtml(f) {
    if (!f) return '';
    var cap = f.title ? '<figcaption>' + escapeHtml(f.title) + '</figcaption>' : '';
    if (f.spec && window.FigureSpec && typeof window.FigureSpec.render === 'function') {
      try {
        var r = window.FigureSpec.render(normalizeSpec(f.spec));
        if (r && !r.errors.length && r.svg) {
          return '<figure class="fig">' + r.svg + cap + '</figure>';
        }
      } catch (e) { /* fallthrough */ }
    }
    if (f.svg && window.DOMPurify) {
      try {
        var clean = window.DOMPurify.sanitize(f.svg, {
          USE_PROFILES: { svg: true, svgFilters: true },
          FORBID_TAGS: ['script', 'style', 'foreignObject', 'animate', 'animateTransform', 'set'],
          FORBID_ATTR: ['onload', 'onclick', 'onerror', 'onmouseover']
        });
        if (/^<svg[\s>]/i.test(clean)) return '<figure class="fig">' + clean + cap + '</figure>';
      } catch (e) { /* fallthrough */ }
    }
    if (f.crop) {
      return '<figure class="fig"><img src="' + f.crop + '" alt="' + escapeHtml(f.title || '插图') + '">' + cap + '</figure>';
    }
    return '';
  }

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined && text !== null) e.textContent = String(text);
    return e;
  }

  function init() {
    var raw = document.getElementById('export-data');
    if (!raw) return;
    var data;
    try { data = JSON.parse(raw.textContent); } catch (e) { return; }
    var root = document.getElementById('app');
    root.className = 'layout-' + (data.layout === 'compact' ? 'compact' : 'roomy');

    if (data.title) {
      var docTitle = el('h1', 'doc-title', data.title);
      root.appendChild(docTitle);
    }

    var lastSubject = null;
    (data.items || []).forEach(function (it) {
      var sec = el('section', 'q');
      if (it.subject !== lastSubject) {
        sec.appendChild(el('div', 'subject-bar', (it.subject || '') + ' · 错题专练'));
        lastSubject = it.subject;
      }
      var head = el('div', 'q-head');
      head.appendChild(el('span', 'q-idx', it.idx + '.'));
      head.appendChild(el('span', 'q-subj', '[' + (it.subject || '') + ']'));
      if (it.tag) head.appendChild(el('span', 'q-tag', it.tag));
      if (it.date) head.appendChild(el('span', 'q-date', it.date));
      sec.appendChild(head);

      var body = el('div', 'q-text rich');
      paintRich(body, it.clean_text || '');
      sec.appendChild(body);

      (it.figures || []).forEach(function (f) {
        var html = figureHtml(f);
        if (html) {
          var wrap = el('div', 'q-figs');
          wrap.innerHTML = html;
          sec.appendChild(wrap);
        }
      });

      if (data.with_variant && (it.variant_q || it.variant_a)) {
        var vr = el('div', 'variant');
        if (it.variant_q) {
          vr.appendChild(el('div', 'variant-title', '【同考点变式练习】'));
          var vq = el('div', 'rich');
          paintRich(vq, it.variant_q);
          vr.appendChild(vq);
        }
        if (it.variant_a) {
          vr.appendChild(el('div', 'variant-title', '【变式题解析】'));
          var va = el('div', 'rich variant-a');
          paintRich(va, it.variant_a);
          vr.appendChild(va);
        }
        sec.appendChild(vr);
      }

      var ans = el('div', 'answer');
      ans.appendChild(el('div', 'answer-label', '作答区（请独立重做，不看原答案）'));
      sec.appendChild(ans);
      root.appendChild(sec);
    });

    if (data.with_answer_page) {
      (data.items || []).forEach(function (it) {
        if (!it.answer_img) return;
        var sec = el('section', 'answer-page');
        sec.appendChild(el('h2', 'answer-head',
          '答案与错因 · 【' + (it.subject || '') + '】' + (it.tag || '')));
        var img = new Image();
        img.src = it.answer_img;
        img.alt = '原图（含当时的手写过程与老师红笔批改）';
        sec.appendChild(img);
        root.appendChild(sec);
      });
    }
    document.documentElement.setAttribute('data-export-ready', '1');
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
