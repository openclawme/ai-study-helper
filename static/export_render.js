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

  var DEFAULT_LABELS = {
    subject_practice: '错题专练',
    answer_area: '作答区（请独立重做，不看原答案）',
    variant_practice: '【同考点变式练习】',
    variant_analysis: '【变式题解析】',
    answer_head: '答案与解析',
    ref_answer: '【参考答案】',
    multiple_methods: '【一题多解】',
    solution_steps: '【解题过程】',
    key_points: '【关键点 / 易错点】',
    error_analysis: '【错因分析】',
    classic_analysis: '【这道题好在哪里】',
    graded_result: '【批改结果】',
    method_prefix: '方法',
    original_photo: '原题照片',
    original_photo_alt: '原题照片（含当时作答与老师红笔批改）',
    original_photo_caption: '原题照片（含当时作答与批改，供对照）',
    no_solution_note: '（本题参考答案未生成或未通过独立复核，以下为原题照片）',
    ai_disclaimer: '以下解析由 AI 生成并经过独立复核，仅供参考；如与老师讲解或标准答案不一致，请以老师和原题为准。',
    explain_title: '题目讲解',
    explain_question: '题目',
    explain_no_text: '（无题干文字）',
    explain_process: '讲解过程（和小灯的对话）',
    explain_no_chat: '（还没有和小灯的对话记录）',
    explain_no_solution: '（暂无通过独立复核的答案解析）',
    explain_me: '我',
    explain_ai: '小灯',
    explain_online_refs: '联网参考：',
    explain_animation: '可视化动画：',
    explain_exported_at: '导出时间 ',
    solution_section: '参考答案与解析',
    solution_fig_invalid: '（解题图未通过几何校验，已省略；请以文字推导和原题为准）',
    review_needs_review_title: '待核对',
    review_needs_review_note: 'AI 复核置信度较低或存在分歧，以下答案/解析仅供参考，请与老师或课本核对后再采用。',
    review_needs_review_disclaimer: '以下解析由 AI 生成，但未通过严格独立复核（置信度较低或存在分歧），仅供参考；请以老师讲解和原题为准。',
    online_refs: '联网参考：',
    figure_parse_error_title: '图形规格解析失败',
    figure_parse_error_body: 'AI 返回的 figure-spec 不是合法 JSON，未画图。',
    figure_verify_failed_title: '图形校验未通过',
    figure_verify_failed_body: '未通过图形校验',
    figure_render_error_title: '图形渲染失败',
    please_refer_original: '请以原图为准',
    figure_alt: '插图'
  };
  var L = DEFAULT_LABELS;
  function label(k, fallback) { return (L && L[k]) || fallback || DEFAULT_LABELS[k] || k; }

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

  function renderInlineSvgFences(html) {
    if (!html || html.indexOf('language-svg') < 0) return html;
    if (!window.DOMPurify || typeof window.DOMPurify.sanitize !== 'function') return html;
    var re = /<pre><code[^>]*class="[^"]*language-svg[^"]*"[^>]*>([\s\S]*?)<\/code><\/pre>/g;
    return html.replace(re, function (whole, code) {
      var raw = decodeEntities(code).trim();
      if (!/^<svg[\s>]/i.test(raw)) return whole;
      var clean;
      try {
        clean = window.DOMPurify.sanitize(raw, {
          USE_PROFILES: { svg: true, svgFilters: true },
          FORBID_TAGS: ['script', 'style', 'foreignObject', 'animate', 'animateTransform', 'set'],
          FORBID_ATTR: ['onload', 'onclick', 'onerror', 'onmouseover']
        });
      } catch (e) { return whole; }
      if (!/^<svg[\s>]/i.test(clean)) return whole;
      var t = /<title[^>]*>([\s\S]*?)<\/title>/i.exec(clean);
      var caption = t ? t[1].trim() : '';
      return '<figure class="fig">' + clean +
        (caption ? '<figcaption>' + escapeHtml(caption) + '</figcaption>' : '') + '</figure>';
    });
  }

  function renderFigureSpecFences(html) {
    if (!html || html.indexOf('language-figure-spec') < 0) return html;
    if (!window.FigureSpec || typeof window.FigureSpec.render !== 'function') return html;
    var re = /<pre><code[^>]*class="[^"]*language-figure-spec[^"]*"[^>]*>([\s\S]*?)<\/code><\/pre>/g;
    return html.replace(re, function (whole, code) {
      var raw = decodeEntities(code).trim();
      var spec;
      try { spec = JSON.parse(raw); } catch (e) {
        return '<figure class="fig"><div style="border:1px solid #fca5a5;background:#fef2f2;color:#991b1b;padding:2mm 3mm;border-radius:1.5mm;font-size:9pt;text-align:left"><b>' +
          escapeHtml(label('figure_parse_error_title')) + '</b>: ' +
          escapeHtml(label('figure_parse_error_body')) + '</div></figure>';
      }
      try {
        var r = window.FigureSpec.render(normalizeSpec(spec));
        if (r && !r.errors.length && r.svg) {
          var cap = spec.title ? '<figcaption>' + escapeHtml(spec.title) + '</figcaption>' : '';
          return '<figure class="fig">' + r.svg + cap + '</figure>';
        }
        var msg = (r && r.errors && r.errors.length) ? r.errors.join('; ') : label('figure_verify_failed_body');
        return '<figure class="fig"><div style="border:1px solid #fca5a5;background:#fef2f2;color:#991b1b;padding:2mm 3mm;border-radius:1.5mm;font-size:9pt;text-align:left"><b>' +
          escapeHtml(label('figure_verify_failed_title')) + '</b>: ' +
          escapeHtml(msg) + ' (' + escapeHtml(label('please_refer_original')) + ')</div></figure>';
      } catch (e) {
        return '<figure class="fig"><div style="border:1px solid #fca5a5;background:#fef2f2;color:#991b1b;padding:2mm 3mm;border-radius:1.5mm;font-size:9pt;text-align:left"><b>' +
          escapeHtml(label('figure_render_error_title')) + '</b>: ' +
          escapeHtml(e && e.message ? e.message : String(e)) + ' (' + escapeHtml(label('please_refer_original')) + ')</div></figure>';
      }
    });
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
    html = restoreMath(html, prepared.store);
    html = renderInlineSvgFences(html);
    html = renderFigureSpecFences(html);
    return sanitizeRichHtml(html);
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
      return '<figure class="fig"><img src="' + f.crop + '" alt="' + escapeHtml(f.title || label('figure_alt')) + '">' + cap + '</figure>';
    }
    return '';
  }

  function solutionFigureHtml(f) {
    var html = figureHtml(f);
    if (html) return html;
    // 解题图必须完整通过几何校验；不能再「删掉约束硬画」——那会画出一张
    // 看起来没问题、实际与题目条件矛盾的图。校验不过就省略并明确说明。
    if (f && (f.spec || f.svg)) {
      return '<figure class="fig"><figcaption>' +
        escapeHtml(label('solution_fig_invalid')) + '</figcaption></figure>';
    }
    return '';
  }

  function appendSolutionFigure(parent, fig) {
    if (!fig) return;
    var html = solutionFigureHtml(fig);
    if (!html) return;
    var wrap = el('div', 'answer-fig');
    wrap.innerHTML = html;
    parent.appendChild(wrap);
  }

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined && text !== null) e.textContent = String(text);
    return e;
  }

  function appendAnswerBlock(parent, title, text, cls) {
    if (!text) return null;
    var block = el('div', 'answer-block' + (cls ? ' ' + cls : ''));
    if (title) block.appendChild(el('div', 'answer-block-title', title));
    var rich = el('div', 'rich');
    paintRich(rich, text);
    block.appendChild(rich);
    parent.appendChild(block);
    return block;
  }

  function analysisLabelFor(q) {
    return q.graded ? label('graded_result')
      : (q.kind === 'classic' ? label('classic_analysis') : label('error_analysis'));
  }

  function appendSolutionCore(parent, sol) {
    var methods = (sol && Array.isArray(sol.methods))
      ? sol.methods.filter(function (m) { return m && m.content; })
      : [];
    var hasSol = !!(sol && (sol.answer || methods.length));
    if (!hasSol) return false;
    if (sol.review_status === 'needs_review') {
      var warn = el('div', 'review-warning');
      warn.appendChild(el('div', 'review-warning-title', label('review_needs_review_title')));
      warn.appendChild(el('div', 'review-warning-note', label('review_needs_review_note')));
      parent.appendChild(warn);
    }
    if (sol.answer) {
      appendAnswerBlock(parent, label('ref_answer'), sol.answer, 'answer-answer');
    }
    appendSolutionFigure(parent, sol.figure);
    if (methods.length > 1) {
      parent.appendChild(el('div', 'answer-sec-title', label('multiple_methods')));
      methods.forEach(function (m, i) {
        var mbox = el('div', 'method');
        mbox.appendChild(el('div', 'method-title', m.title || (label('method_prefix') + (i + 1))));
        var mrich = el('div', 'rich');
        paintRich(mrich, m.content);
        mbox.appendChild(mrich);
        appendSolutionFigure(mbox, m.figure);
        parent.appendChild(mbox);
      });
    } else if (methods.length === 1) {
      parent.appendChild(el('div', 'answer-sec-title', label('solution_steps')));
      var mbox = el('div', 'method');
      if (methods[0].title) mbox.appendChild(el('div', 'method-title', methods[0].title));
      var mrich = el('div', 'rich');
      paintRich(mrich, methods[0].content);
      mbox.appendChild(mrich);
      appendSolutionFigure(mbox, methods[0].figure);
      parent.appendChild(mbox);
    }
    if (sol.notes) {
      appendAnswerBlock(parent, label('key_points'), sol.notes, 'answer-notes');
    }
    return true;
  }

  function appendChatSources(parent, search) {
    if (!search || !Array.isArray(search.sources) || !search.sources.length) return;
    var box = el('div', 'chat-search');
    box.appendChild(el('div', null, label('online_refs')));
    search.sources.forEach(function (s) {
      if (!s) return;
      var line = el('div');
      var title = String(s.title || s.url || '');
      var url = String(s.url || '');
      if (/^https?:\/\//i.test(url)) {
        var a = document.createElement('a');
        a.href = url;
        a.target = '_blank';
        a.rel = 'noopener noreferrer';
        a.textContent = title || url;
        line.appendChild(a);
      } else {
        line.textContent = title;
      }
      box.appendChild(line);
    });
    parent.appendChild(box);
  }

  function initExplain(data, root) {
    root.className = 'explain-doc';
    var q = data.question || {};
    if (data.title) root.appendChild(el('h1', 'doc-title', data.title));
    var metaBits = ['【' + (q.subject || '') + '】' + (q.tag || '')];
    if (q.date) metaBits.push(q.date);
    root.appendChild(el('div', 'explain-meta', metaBits.join(' · ')));

    var qsec = el('section', 'explain-sec');
    qsec.appendChild(el('div', 'explain-sec-title', label('explain_question')));
    var body = el('div', 'rich explain-q');
    paintRich(body, q.clean_text || label('explain_no_text'));
    qsec.appendChild(body);
    (q.figures || []).forEach(function (f) {
      var html = figureHtml(f);
      if (html) {
        var wrap = el('div', 'q-figs');
        wrap.innerHTML = html;
        qsec.appendChild(wrap);
      }
    });
    if (q.orig_img) {
      var fig = el('figure', 'answer-orig');
      var img = new Image();
      img.src = q.orig_img;
      img.alt = label('original_photo');
      fig.appendChild(img);
      fig.appendChild(el('figcaption', null, label('original_photo')));
      qsec.appendChild(fig);
    }
    root.appendChild(qsec);

    if (q.analysis) {
      var asec = el('section', 'explain-sec');
      asec.appendChild(el('div', 'explain-sec-title', analysisLabelFor(q).replace(/^【|】$/g, '')));
      appendAnswerBlock(asec, '', q.analysis, 'answer-analysis');
      root.appendChild(asec);
    }

    if (q.solution) {
      var ssec = el('section', 'explain-sec');
      ssec.appendChild(el('div', 'explain-sec-title', label('solution_section')));
      if (!appendSolutionCore(ssec, q.solution)) {
        ssec.appendChild(el('div', 'answer-block-title', label('explain_no_solution')));
      }
      root.appendChild(ssec);
    }

    var csec = el('section', 'explain-sec');
    csec.appendChild(el('div', 'explain-sec-title', label('explain_process')));
    var chats = Array.isArray(data.chats) ? data.chats : [];
    if (!chats.length) {
      csec.appendChild(el('div', 'answer-block-title', label('explain_no_chat')));
    } else {
      chats.forEach(function (m) {
        var isUser = m.role === 'user';
        var item = el('div', 'chat-item ' + (isUser ? 'chat-user' : 'chat-ai'));
        var role = el('div', 'chat-role', isUser ? label('explain_me') : label('explain_ai'));
        if (m.created_at) role.appendChild(el('span', 'chat-meta', String(m.created_at).slice(0, 16)));
        item.appendChild(role);
        var rich = el('div', 'rich');
        paintRich(rich, m.content || '');
        item.appendChild(rich);
        appendChatSources(item, m.search);
        if (m.anim_title || m.anim_url) {
          var anim = el('div', 'chat-anim', label('explain_animation') + (m.anim_title || m.anim_url));
          item.appendChild(anim);
        }
        csec.appendChild(item);
      });
    }
    root.appendChild(csec);

    var solNeedsReview = !!(q.solution && q.solution.review_status === 'needs_review');
    root.appendChild(el('div', 'ai-disclaimer',
      label(solNeedsReview ? 'review_needs_review_disclaimer' : 'ai_disclaimer')));
    if (data.created_at) {
      root.appendChild(el('div', 'explain-foot', label('explain_exported_at') + data.created_at));
    }
  }

  function init() {
    var raw = document.getElementById('export-data');
    if (!raw) return;
    var data;
    try { data = JSON.parse(raw.textContent); } catch (e) { return; }
    var root = document.getElementById('app');
    L = Object.assign({}, DEFAULT_LABELS, (data.labels && typeof data.labels === 'object') ? data.labels : {});
    if (data.kind === 'explain') {
      initExplain(data, root);
      document.documentElement.setAttribute('data-export-ready', '1');
      return;
    }
    root.className = 'layout-' + (data.layout === 'compact' ? 'compact' : 'roomy');

    if (data.title) {
      var docTitle = el('h1', 'doc-title', data.title);
      root.appendChild(docTitle);
    }

    var lastSubject = null;
    (data.items || []).forEach(function (it) {
      var sec = el('section', 'q');
      if (it.subject !== lastSubject) {
        sec.appendChild(el('div', 'subject-bar', (it.subject || '') + ' · ' + label('subject_practice')));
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
          vr.appendChild(el('div', 'variant-title', label('variant_practice')));
          var vq = el('div', 'rich');
          paintRich(vq, it.variant_q);
          vr.appendChild(vq);
        }
        if (it.variant_a) {
          vr.appendChild(el('div', 'variant-title', label('variant_analysis')));
          var va = el('div', 'rich variant-a');
          paintRich(va, it.variant_a);
          vr.appendChild(va);
        }
        sec.appendChild(vr);
      }

      var ans = el('div', 'answer');
      ans.appendChild(el('div', 'answer-label', label('answer_area')));
      sec.appendChild(ans);
      root.appendChild(sec);
    });

    if (data.with_answer_page) {
      (data.items || []).forEach(function (it) {
        var sol = (it.solution && typeof it.solution === 'object') ? it.solution : null;
        var methods = (sol && Array.isArray(sol.methods))
          ? sol.methods.filter(function (m) { return m && m.content; })
          : [];
        var hasSol = !!(sol && (sol.answer || methods.length));
        if (!hasSol && !it.analysis && !it.answer_img) return;
        var sec = el('section', 'answer-page');
        sec.appendChild(el('h2', 'answer-head',
          label('answer_head') + ' · ' + (it.subject || '') + ' · ' + (it.tag || '')));
        var ansNeedsReview = !!(sol && sol.review_status === 'needs_review');
        sec.appendChild(el('div', 'ai-disclaimer',
          label(ansNeedsReview ? 'review_needs_review_disclaimer' : 'ai_disclaimer')));
        if (hasSol) {
          appendSolutionCore(sec, sol);
        } else {
          sec.appendChild(el('div', 'answer-block-title', label('no_solution_note')));
        }
        if (it.analysis) {
          var analysisTitle = it.graded ? label('graded_result')
            : (it.kind === 'classic' ? label('classic_analysis') : label('error_analysis'));
          appendAnswerBlock(sec, analysisTitle, it.analysis, 'answer-analysis');
        }
        if (it.answer_img) {
          var fig = el('figure', 'answer-orig');
          var img = new Image();
          img.src = it.answer_img;
          img.alt = label('original_photo_alt');
          fig.appendChild(img);
          fig.appendChild(el('figcaption', null, label('original_photo_caption')));
          sec.appendChild(fig);
        }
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
