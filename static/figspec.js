/* 图形规格渲染器（figure-spec / anim-spec）
 *
 * 为什么不让模型直接画 SVG：模型是"看图后凭感觉重画"，坐标和几何关系都会走样。
 * 这里只接收结构化规格（点、线、圆、函数、约束），由固定代码画图，并先校验
 * 等长 / 直角 / 平行 / 共线 / 共点 / 函数关键点。校验不过就不画，交给上层
 * 回退到原图。
 *
 * 暴露：window.FigureSpec = { validate, render, mount }
 */
(function (global) {
  'use strict';

  var DEFAULT_VB = [0, 0, 640, 400];
  var MAX_ELEMENTS = 160;
  var EPS = 1e-9;

  /* 图形组件会出现在普通页面（有 I18N）、导出 PDF、以及 sandbox 动画页
     （两者没有 I18N，由服务端把精简词表放进 __GCL_FIG_I18N）。 */
  function lookupTable(tbl, core) {
    if (!tbl) return null;
    var msgs = tbl.messages || {};
    if (Object.prototype.hasOwnProperty.call(msgs, core)) return msgs[core];
    var pats = tbl.patterns || [];
    for (var i = 0; i < pats.length; i++) {
      var p = pats[i];
      try {
        var re = new RegExp(p.re);
        var m = re.exec(core);
        if (!m) continue;
        var out = core.replace(re, function () {
          var args = arguments;
          return String(p.to).replace(/\{(\d+)\}/g, function (_, n) {
            var val = args[+n] == null ? '' : String(args[+n]);
            if (val && val !== core && val.length <= 300 && /[㐀-鿿]/.test(val)) {
              var sub = translateWith(tbl, val);
              if (sub) return sub;
            }
            return val;
          });
        });
        if (out !== core) return out;
      } catch (e) {}
    }
    return null;
  }

  function translateWith(tbl, s) {
    s = String(s == null ? '' : s);
    var m = /^(\s*)([\s\S]*?)(\s*)$/.exec(s);
    if (!m) return s;
    var core = m[2].replace(/\s+/g, ' ').trim();
    if (!core || !/[㐀-鿿]/.test(core)) return s;
    var out = lookupTable(tbl, core);
    return m[1] + (out == null ? core : out) + m[3];
  }

  function T(s) {
    s = String(s == null ? '' : s);
    if (global.I18N && typeof global.I18N.t === 'function') {
      try {
        var v = global.I18N.t(s);
        if (v) return v;
      } catch (e) {}
    }
    if (global.__GCL_FIG_I18N) {
      try { return translateWith(global.__GCL_FIG_I18N, s); } catch (e) {}
    }
    return s;
  }

  function isZhLocale() {
    var loc = '';
    try {
      loc = (global.I18N && global.I18N.locale) ||
            (global.__GCL_FIG_I18N && global.__GCL_FIG_I18N.locale) || '';
      if (!loc && typeof document !== 'undefined') {
        loc = document.documentElement.getAttribute('lang') || '';
      }
    } catch (e) {}
    return /^zh/i.test(loc);
  }

  function isNum(v) {
    return typeof v === 'number' && isFinite(v);
  }

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function round(v) {
    return Math.round(v * 1000) / 1000;
  }

  function viewBox(spec) {
    var vb = spec && spec.viewBox;
    if (!Array.isArray(vb) || vb.length !== 4 || !vb.every(isNum)) return DEFAULT_VB.slice();
    if (vb[2] <= 0 || vb[3] <= 0) return DEFAULT_VB.slice();
    return vb.map(Number);
  }

  function pointsOf(spec) {
    var out = {};
    var els = Array.isArray(spec.elements) ? spec.elements : [];
    for (var i = 0; i < els.length; i++) {
      var el = els[i];
      if (el && el.type === 'point' && typeof el.id === 'string' && isNum(el.x) && isNum(el.y)) {
        out[el.id] = { x: el.x, y: el.y, label: el.label == null ? el.id : String(el.label) };
      }
    }
    return out;
  }

  function byId(spec) {
    var out = {};
    var els = Array.isArray(spec.elements) ? spec.elements : [];
    for (var i = 0; i < els.length; i++) {
      if (els[i] && typeof els[i].id === 'string') out[els[i].id] = els[i];
    }
    return out;
  }

  function pairOf(spec, id) {
    var map = byId(spec), pts = pointsOf(spec);
    var el = map[id];
    if (!el || (el.type !== 'segment' && el.type !== 'line')) return null;
    var a = pts[el.a], b = pts[el.b];
    if (!a || !b) return null;
    return [a, b];
  }

  function vsub(a, b) { return { x: a.x - b.x, y: a.y - b.y }; }
  function length(v) { return Math.sqrt(v.x * v.x + v.y * v.y); }
  function dist(a, b) { return length(vsub(a, b)); }
  function cross(u, v) { return u.x * v.y - u.y * v.x; }
  function dot(u, v) { return u.x * v.x + u.y * v.y; }

  function fnValue(fn, x) {
    if (!fn || typeof fn !== 'object') return NaN;
    if (fn.form === 'quadratic') return fn.a * x * x + fn.b * x + fn.c;
    if (fn.form === 'linear') return fn.k * x + fn.b;
    if (fn.form === 'inverse') return x === 0 ? NaN : fn.k / x;
    return NaN;
  }

  function fnDomain(fn) {
    if (fn && Array.isArray(fn.domain) && fn.domain.length === 2 &&
        isNum(fn.domain[0]) && isNum(fn.domain[1]) && fn.domain[0] < fn.domain[1]) {
      return [fn.domain[0], fn.domain[1]];
    }
    return [-6, 6];
  }

  /* ────────────────────────── 校验 ────────────────────────── */
  function validateFunction(spec, errors) {
    var fn = spec.function;
    if (!fn || typeof fn !== 'object') {
      errors.push('函数图缺少 function 规格');
      return;
    }
    if (['quadratic', 'linear', 'inverse'].indexOf(fn.form) < 0) {
      errors.push('函数类型只支持 quadratic / linear / inverse');
      return;
    }
    var coeffs = fn.form === 'quadratic' ? ['a', 'b', 'c'] : (fn.form === 'linear' ? ['k', 'b'] : ['k']);
    for (var i = 0; i < coeffs.length; i++) {
      if (!isNum(fn[coeffs[i]])) errors.push('函数系数 ' + coeffs[i] + ' 不是数字');
    }
    var d = fnDomain(fn);
    if (d[0] >= d[1]) errors.push('函数定义域不合法');
    var pts = Array.isArray(spec.key_points) ? spec.key_points : [];
    for (var j = 0; j < pts.length; j++) {
      var p = pts[j];
      if (!p || !isNum(p.x) || !isNum(p.y)) {
        errors.push('关键点坐标不完整');
        continue;
      }
      var y = fnValue(fn, p.x);
      if (!isFinite(y) || Math.abs(y - p.y) > 0.25) {
        errors.push('关键点 ' + (p.label || ('(' + p.x + ',' + p.y + ')')) + ' 不在函数图像上');
      }
    }
  }

  function validate(spec) {
    var errors = [];
    if (!spec || typeof spec !== 'object' || Array.isArray(spec)) {
      return ['图形规格为空'];
    }
    var kind = spec.kind || 'geometry';
    if (kind === 'function') {
      validateFunction(spec, errors);
      return errors;
    }
    var vb = viewBox(spec);
    var els = Array.isArray(spec.elements) ? spec.elements : [];
    if (!els.length) errors.push('缺少图形元素');
    if (els.length > MAX_ELEMENTS) errors.push('图形元素过多（上限 ' + MAX_ELEMENTS + '）');
    var pts = pointsOf(spec);
    var map = byId(spec);

    for (var i = 0; i < els.length; i++) {
      var el = els[i];
      if (!el || typeof el.type !== 'string') {
        errors.push('第 ' + (i + 1) + ' 个元素缺少 type');
        continue;
      }
      if (el.type === 'point') {
        if (!el.id) errors.push('点缺少 id');
        if (!isNum(el.x) || !isNum(el.y)) {
          errors.push('点 ' + (el.id || (i + 1)) + ' 坐标不是数字');
        } else if (el.x < 0 || el.y < 0 || el.x > vb[2] || el.y > vb[3]) {
          errors.push('点 ' + (el.id || (i + 1)) + ' 超出画布');
        }
      } else if (el.type === 'segment' || el.type === 'line') {
        if (!pts[el.a] || !pts[el.b]) errors.push('线段 ' + (el.id || (i + 1)) + ' 端点不存在');
        if (el.a === el.b) errors.push('线段 ' + (el.id || (i + 1)) + ' 两个端点相同');
      } else if (el.type === 'polygon') {
        var ps = Array.isArray(el.points) ? el.points : [];
        if (ps.length < 3) errors.push('多边形至少需要 3 个点');
        for (var q = 0; q < ps.length; q++) {
          if (!pts[ps[q]]) errors.push('多边形点 ' + ps[q] + ' 不存在');
        }
      } else if (el.type === 'circle') {
        var c = typeof el.center === 'string' ? pts[el.center] : null;
        var hasNumCenter = isNum(el.cx) && isNum(el.cy);
        if (typeof el.center === 'string' && !c) errors.push('圆心 ' + el.center + ' 不存在');
        else if (!c && !hasNumCenter) errors.push('圆缺少圆心（center 点或 cx/cy 数值）');
        if (!(isNum(el.r) && el.r > 0)) errors.push('圆半径不合法');
      } else if (el.type === 'rect') {
        if (![el.x, el.y, el.w, el.h].every(isNum) || el.w <= 0 || el.h <= 0) {
          errors.push('矩形尺寸不合法');
        }
      } else if (el.type === 'text') {
        if (!isNum(el.x) || !isNum(el.y) || !el.text) errors.push('文字元素不完整');
      } else if (el.type === 'arrow') {
        if (!pts[el.a] || !pts[el.b]) errors.push('箭头端点不存在');
      }
    }

    var cons = Array.isArray(spec.constraints) ? spec.constraints : [];
    for (var j = 0; j < cons.length; j++) {
      var c = cons[j];
      if (!c || typeof c.type !== 'string') continue;
      if (c.type === 'equal') {
        var ids = Array.isArray(c.segments) ? c.segments : [];
        if (ids.length < 2) { errors.push('等长约束至少需要两条线段'); continue; }
        var base = pairOf(spec, ids[0]);
        if (!base) { errors.push('等长约束的线段不存在'); continue; }
        var L0 = dist(base[0], base[1]);
        for (var k = 1; k < ids.length; k++) {
          var seg = pairOf(spec, ids[k]);
          if (!seg) { errors.push('等长约束的线段 ' + ids[k] + ' 不存在'); continue; }
          if (Math.abs(dist(seg[0], seg[1]) - L0) > Math.max(2, L0 * 0.04)) {
            errors.push('等长不成立：' + ids[0] + ' 与 ' + ids[k]);
          }
        }
      } else if (c.type === 'right_angle') {
        var p = pts[c.at];
        if (!p || !Array.isArray(c.arms) || c.arms.length !== 2 || !pts[c.arms[0]] || !pts[c.arms[1]]) {
          errors.push('直角约束的顶点或边不存在');
          continue;
        }
        var u = vsub(pts[c.arms[0]], p), v = vsub(pts[c.arms[1]], p);
        if (length(u) < EPS || length(v) < EPS) { errors.push('直角约束的边长度为零'); continue; }
        if (Math.abs(dot(u, v)) / (length(u) * length(v)) > 0.06) {
          errors.push('直角不成立：' + c.at);
        }
      } else if (c.type === 'parallel') {
        var a1 = pairOf(spec, (c.segments || [])[0]);
        var b1 = pairOf(spec, (c.segments || [])[1]);
        if (!a1 || !b1) { errors.push('平行约束的线段不存在'); continue; }
        var u1 = vsub(a1[1], a1[0]), v1 = vsub(b1[1], b1[0]);
        if (Math.abs(cross(u1, v1)) / (length(u1) * length(v1) + EPS) > 0.06) {
          errors.push('平行不成立：' + c.segments.join(' / '));
        }
      } else if (c.type === 'collinear') {
        var list = Array.isArray(c.points) ? c.points : [];
        if (list.length < 3 || !list.every(function (id) { return !!pts[id]; })) {
          errors.push('共线约束的点不存在');
          continue;
        }
        var p0 = pts[list[0]], p1 = pts[list[1]];
        var dir = vsub(p1, p0);
        for (var m = 2; m < list.length; m++) {
          var dd = Math.abs(cross(dir, vsub(pts[list[m]], p0))) / (length(dir) + EPS);
          if (dd > 3) errors.push('共线不成立：' + list[m]);
        }
      } else if (c.type === 'concurrent') {
        var segs = (c.segments || []).map(function (id) { return pairOf(spec, id); });
        if (segs.length < 3 || segs.some(function (s) { return !s; })) {
          errors.push('共点约束的线段不存在');
          continue;
        }
        // 取第一条与其余线段的交点，要求彼此接近
        function inter(a, b) {
          var p1 = a[0], p2 = a[1], p3 = b[0], p4 = b[1];
          var d1 = vsub(p2, p1), d2 = vsub(p4, p3);
          var den = cross(d1, d2);
          if (Math.abs(den) < EPS) return null;
          var t = cross(vsub(p3, p1), d2) / den;
          return { x: p1.x + d1.x * t, y: p1.y + d1.y * t };
        }
        var baseP = inter(segs[0], segs[1]);
        if (!baseP) errors.push('共点约束中有平行线');
        else {
          for (var n = 2; n < segs.length; n++) {
            var ip = inter(segs[0], segs[n]);
            if (!ip || dist(ip, baseP) > 8) errors.push('共点不成立');
          }
        }
      }
    }
    return errors;
  }

  /* ────────────────────────── 绘制 ────────────────────────── */
  function textAttrs(size, anchor) {
    return 'font-size="' + (size || 14) + '" fill="currentColor"' +
      ' text-anchor="' + (anchor || 'start') + '"' +
      ' style="paint-order:stroke;stroke:var(--surface,#fff);stroke-width:4px;stroke-linejoin:round"';
  }

  function pointLabel(p, label) {
    if (!label) return '';
    var dy = p.y < 34 ? 18 : -9;
    return '<text x="' + round(p.x + 8) + '" y="' + round(p.y + dy) + '" ' +
      textAttrs(14) + '>' + esc(label) + '</text>';
  }

  function geometrySvg(spec) {
    var vb = viewBox(spec);
    var els = Array.isArray(spec.elements) ? spec.elements : [];
    var pts = pointsOf(spec);
    var out = [];
    out.push('<svg viewBox="0 0 ' + vb[2] + ' ' + vb[3] + '" role="img" xmlns="http://www.w3.org/2000/svg">');
    out.push('<defs><marker id="fs-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="currentColor"/></marker></defs>');
    out.push('<g fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">');

    // 面
    els.forEach(function (el) {
      if (el.type === 'polygon') {
        var ps = el.points.map(function (id) { return pts[id]; });
        var str = ps.map(function (p) { return round(p.x) + ',' + round(p.y); }).join(' ');
        out.push('<g data-el="' + esc(el.id || '') + '"><polygon points="' + str +
          '" fill="currentColor" fill-opacity="0.07" stroke="currentColor" stroke-width="2"/></g>');
      } else if (el.type === 'circle') {
        var c = typeof el.center === 'string' ? pts[el.center] : null;
        if (!c && isNum(el.cx) && isNum(el.cy)) c = { x: el.cx, y: el.cy };
        if (c) {
          var cDash = el.dash ? ' stroke-dasharray="7 5"' : '';
          out.push('<g data-el="' + esc(el.id || '') + '"><circle cx="' + round(c.x) + '" cy="' + round(c.y) +
            '" r="' + round(el.r) + '" fill="none" stroke="currentColor" stroke-width="2"' + cDash + '/>' +
            (el.label ? '<text x="' + round(c.x) + '" y="' + round(c.y - el.r - 8) + '" ' + textAttrs(13, 'middle') + '>' + esc(el.label) + '</text>' : '') +
            '</g>');
        }
      } else if (el.type === 'rect') {
        var rDash = el.dash ? ' stroke-dasharray="7 5"' : '';
        out.push('<g data-el="' + esc(el.id || '') + '"><rect x="' + round(el.x) + '" y="' + round(el.y) +
          '" width="' + round(el.w) + '" height="' + round(el.h) +
          '" fill="none" stroke="currentColor" stroke-width="2"' + rDash + '/>' +
          (el.label ? '<text x="' + round(el.x + el.w / 2) + '" y="' + round(el.y - 6) + '" ' + textAttrs(12, 'middle') + '>' + esc(el.label) + '</text>' : '') +
          '</g>');
      }
    });

    // 线
    els.forEach(function (el) {
      if (el.type === 'segment' || el.type === 'line' || el.type === 'arrow') {
        var a = pts[el.a], b = pts[el.b];
        if (!a || !b) return;
        var x1 = a.x, y1 = a.y, x2 = b.x, y2 = b.y;
        if (el.type === 'line') {
          var dx = x2 - x1, dy = y2 - y1, L = Math.sqrt(dx * dx + dy * dy) || 1;
          x1 -= dx / L * 3000; y1 -= dy / L * 3000;
          x2 += dx / L * 3000; y2 += dy / L * 3000;
        }
        var attrs = 'stroke="currentColor" stroke-width="2"';
        if (el.dash) attrs += ' stroke-dasharray="7 5"';
        if (el.type === 'arrow') attrs += ' marker-end="url(#fs-arrow)"';
        var body = '<line x1="' + round(x1) + '" y1="' + round(y1) + '" x2="' + round(x2) + '" y2="' + round(y2) + '" ' + attrs + '/>';
        if (el.label) {
          var mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
          var vx = b.x - a.x, vy = b.y - a.y, vl = Math.sqrt(vx * vx + vy * vy) || 1;
          var ox = -vy / vl * 14, oy = vx / vl * 14;
          body += '<text x="' + round(mx + ox) + '" y="' + round(my + oy) + '" ' + textAttrs(12, 'middle') + '>' + esc(el.label) + '</text>';
        }
        out.push('<g data-el="' + esc(el.id || '') + '">' + body + '</g>');
      }
    });

    // 点与文字
    els.forEach(function (el) {
      if (el.type === 'point') {
        var p = pts[el.id];
        out.push('<g data-el="' + esc(el.id) + '"><circle cx="' + round(p.x) + '" cy="' + round(p.y) +
          '" r="3.6" fill="currentColor"/>' + pointLabel(p, p.label) + '</g>');
      } else if (el.type === 'text') {
        var tsize = isNum(el.size) ? el.size : 13;
        var tanchor = el.anchor === 'middle' || el.anchor === 'end' ? el.anchor : 'start';
        out.push('<g data-el="' + esc(el.id || '') + '"><text x="' + round(el.x) + '" y="' + round(el.y) +
          '" ' + textAttrs(tsize, tanchor) + '>' + esc(el.text) + '</text></g>');
      }
    });

    // 约束标记（直角小方块 / 等长刻度 / 平行箭头）
    (Array.isArray(spec.constraints) ? spec.constraints : []).forEach(function (c, idx) {
      var mark = '';
      if (c.type === 'right_angle' && pts[c.at] && c.arms && pts[c.arms[0]] && pts[c.arms[1]]) {
        var p = pts[c.at], u = vsub(pts[c.arms[0]], p), v = vsub(pts[c.arms[1]], p);
        var ul = length(u) || 1, vl = length(v) || 1, s = 14;
        var ux = u.x / ul, uy = u.y / ul, vx = v.x / vl, vy = v.y / vl;
        var p1 = { x: p.x + ux * s, y: p.y + uy * s };
        var p2 = { x: p.x + ux * s + vx * s, y: p.y + uy * s + vy * s };
        var p3 = { x: p.x + vx * s, y: p.y + vy * s };
        mark = '<polyline points="' + round(p1.x) + ',' + round(p1.y) + ' ' + round(p2.x) + ',' + round(p2.y) + ' ' + round(p3.x) + ',' + round(p3.y) + '" fill="none" stroke="currentColor" stroke-width="1.6"/>';
      } else if (c.type === 'equal' && c.segments) {
        c.segments.forEach(function (id, gi) {
          var seg = pairOf(spec, id);
          if (!seg) return;
          var a = seg[0], b = seg[1];
          var mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
          var vx = b.x - a.x, vy = b.y - a.y, L = Math.sqrt(vx * vx + vy * vy) || 1;
          var ux = vx / L, uy = vy / L, nx = -uy, ny = ux;
          for (var t = 0; t <= gi; t++) {
            var cx = mx + ux * (t * 5 - gi * 2.5), cy = my + uy * (t * 5 - gi * 2.5);
            mark += '<line x1="' + round(cx - nx * 5) + '" y1="' + round(cy - ny * 5) +
              '" x2="' + round(cx + nx * 5) + '" y2="' + round(cy + ny * 5) + '" stroke="currentColor" stroke-width="1.8"/>';
          }
        });
      } else if (c.type === 'parallel' && c.segments) {
        c.segments.forEach(function (id) {
          var seg = pairOf(spec, id);
          if (!seg) return;
          var a = seg[0], b = seg[1];
          var mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
          var vx = b.x - a.x, vy = b.y - a.y, L = Math.sqrt(vx * vx + vy * vy) || 1;
          var ux = vx / L, uy = vy / L;
          mark += '<polyline points="' + round(mx - ux * 7 - uy * 6) + ',' + round(my - uy * 7 + ux * 6) +
            ' ' + round(mx) + ',' + round(my) + ' ' + round(mx - ux * 7 + uy * 6) + ',' + round(my - uy * 7 - ux * 6) +
            '" fill="none" stroke="currentColor" stroke-width="1.6"/>';
        });
      }
      if (mark) out.push('<g data-el="constraint:' + idx + '">' + mark + '</g>');
    });

    out.push('</g></svg>');
    return out.join('');
  }

  function functionSvg(spec) {
    var vb = viewBox(spec);
    var fn = spec.function || {};
    var dom = fnDomain(fn);
    var w = vb[2], h = vb[3];
    var left = 54, right = w - 24, top = 26, bottom = h - 34;
    var samples = 260;
    var ymin = Infinity, ymax = -Infinity;
    var values = [];
    for (var i = 0; i <= samples; i++) {
      var x = dom[0] + (dom[1] - dom[0]) * i / samples;
      var y = fnValue(fn, x);
      values.push({ x: x, y: y });
      if (isFinite(y) && Math.abs(y) < 1e5) {
        if (y < ymin) ymin = y;
        if (y > ymax) ymax = y;
      }
    }
    if (!isFinite(ymin) || !isFinite(ymax)) { ymin = -5; ymax = 5; }
    if (Array.isArray(fn.yrange) && fn.yrange.length === 2 && fn.yrange.every(isNum) && fn.yrange[0] < fn.yrange[1]) {
      ymin = fn.yrange[0]; ymax = fn.yrange[1];
    } else {
      var pad = Math.max(0.8, (ymax - ymin) * 0.12);
      ymin -= pad; ymax += pad;
      if (ymax - ymin < 1) { ymin -= 1; ymax += 1; }
    }
    function X(x) { return left + (x - dom[0]) / (dom[1] - dom[0]) * (right - left); }
    function Y(y) { return bottom - (y - ymin) / (ymax - ymin) * (bottom - top); }

    function niceStep(range) {
      var raw = range / 8;
      var mag = Math.pow(10, Math.floor(Math.log(raw) / Math.LN10));
      var n = raw / mag;
      var step = n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10;
      return step * mag;
    }
    var stepX = niceStep(dom[1] - dom[0]);
    var stepY = niceStep(ymax - ymin);
    var out = [];
    out.push('<svg viewBox="0 0 ' + w + ' ' + h + '" role="img" xmlns="http://www.w3.org/2000/svg">');
    out.push('<g stroke="currentColor" stroke-width="1" opacity="0.10">');
    for (var gx = Math.ceil(dom[0] / stepX) * stepX; gx <= dom[1] + EPS; gx += stepX) {
      var px = X(gx);
      out.push('<line x1="' + round(px) + '" y1="' + top + '" x2="' + round(px) + '" y2="' + bottom + '"/>');
    }
    for (var gy = Math.ceil(ymin / stepY) * stepY; gy <= ymax + EPS; gy += stepY) {
      var py = Y(gy);
      out.push('<line x1="' + left + '" y1="' + round(py) + '" x2="' + right + '" y2="' + round(py) + '"/>');
    }
    out.push('</g>');
    // 坐标轴
    out.push('<g stroke="currentColor" stroke-width="1.6" opacity="0.65">');
    var y0 = (ymin <= 0 && ymax >= 0) ? Y(0) : bottom;
    var x0 = (dom[0] <= 0 && dom[1] >= 0) ? X(0) : left;
    out.push('<line x1="' + left + '" y1="' + round(y0) + '" x2="' + right + '" y2="' + round(y0) + '"/>');
    out.push('<line x1="' + round(x0) + '" y1="' + top + '" x2="' + round(x0) + '" y2="' + bottom + '"/>');
    out.push('</g>');
    out.push('<g fill="currentColor" opacity="0.55" font-size="11" font-family="system-ui,sans-serif">');
    for (var lx = Math.ceil(dom[0] / stepX) * stepX; lx <= dom[1] + EPS; lx += stepX) {
      if (Math.abs(lx) < EPS) continue;
      out.push('<text x="' + round(X(lx)) + '" y="' + round(y0 + 15) + '" text-anchor="middle">' + round(lx) + '</text>');
    }
    for (var ly = Math.ceil(ymin / stepY) * stepY; ly <= ymax + EPS; ly += stepY) {
      if (Math.abs(ly) < EPS) continue;
      out.push('<text x="' + round(x0 - 8) + '" y="' + round(Y(ly) + 4) + '" text-anchor="end">' + round(ly) + '</text>');
    }
    out.push('</g>');
    // 曲线
    var path = '';
    var pen = false;
    values.forEach(function (p) {
      if (!isFinite(p.y) || p.y < ymin - 1e5 || p.y > ymax + 1e5) { pen = false; return; }
      if (!pen) { path += 'M' + round(X(p.x)) + ',' + round(Y(p.y)); pen = true; }
      else path += ' L' + round(X(p.x)) + ',' + round(Y(p.y));
    });
    out.push('<path d="' + path + '" fill="none" stroke="currentColor" stroke-width="2.4" data-el="function"/>');
    // 关键点
    (Array.isArray(spec.key_points) ? spec.key_points : []).forEach(function (p, idx) {
      var px = X(p.x), py = Y(p.y);
      out.push('<g data-el="key:' + idx + '"><circle cx="' + round(px) + '" cy="' + round(py) +
        '" r="4" fill="currentColor"/><text x="' + round(px + 8) + '" y="' + round(py - 9) + '" ' +
        textAttrs(12) + '>' + esc(p.label || ('(' + p.x + ', ' + p.y + ')')) + '</text></g>');
    });
    out.push('</svg>');
    return out.join('');
  }

  function buildSvg(spec) {
    return (spec.kind === 'function') ? functionSvg(spec) : geometrySvg(spec);
  }

  function errorHtml(spec, errors, opts, forMount) {
    opts = opts || {};
    var zh = isZhLocale();
    var title = esc((spec && spec.title) || T('图形'));
    var msg = errors.slice(0, 4).map(function (e) { return esc(T(e)); }).join(zh ? '；' : '; ');
    var orig = opts.origUrl
      ? (forMount
          ? '<img src="' + esc(opts.origUrl) + '" alt="' + esc(T('原图')) + '" style="max-width:100%;border-radius:12px;margin-top:10px">'
          : '<a href="' + esc(opts.origUrl) + '" target="_blank" rel="noopener">' + esc(T('查看原图 →')) + '</a>')
      : '';
    var advice = orig
      ? T('没有画这张图，避免给你一个错误的图形；请对照原图。')
      : T('没有画这张图，避免给你一个错误的图形；请以原图为准。');
    return '<figure class="svg-fig fig-invalid"><div class="fig-invalid-box">' +
      '<b>' + esc(T('图形校验未通过')) + '</b><p>' + title + (zh ? '：' : ': ') + msg + '</p>' +
      '<small>' + esc(advice) + '</small>' +
      (orig ? '<div>' + orig + '</div>' : '') +
      '</div></figure>';
  }

  function render(spec, opts) {
    opts = opts || {};
    var errors = validate(spec);
    if (errors.length) return { html: errorHtml(spec, errors, opts, false), errors: errors, svg: '' };
    var svg = buildSvg(spec);
    var caption = esc(spec.title || '');
    var badge = '<span class="fig-badge">' + esc(T('已按条件校验')) + '</span>';
    return {
      html: '<figure class="svg-fig fig-spec">' + svg +
        '<figcaption>' + caption + (caption ? ' ' : '') + badge + '</figcaption></figure>',
      errors: [], svg: svg
    };
  }

  function applyStep(host, step) {
    var all = host.querySelectorAll('[data-el]');
    var show = step && Array.isArray(step.show) ? step.show : null;
    var hot = step && Array.isArray(step.highlight) ? step.highlight : [];
    for (var i = 0; i < all.length; i++) {
      var id = all[i].getAttribute('data-el');
      all[i].classList.remove('fs-hidden', 'fs-hot');
      if (show && show.indexOf(id) < 0) all[i].classList.add('fs-hidden');
      if (hot.indexOf(id) >= 0) all[i].classList.add('fs-hot');
    }
  }

  function mount(host, spec, opts) {
    opts = opts || {};
    var errors = validate(spec);
    if (errors.length) {
      host.innerHTML = errorHtml(spec, errors, opts, true);
      return;
    }
    var svg = buildSvg(spec);
    host.innerHTML = '<div class="fs-stage">' + svg + '</div>';
    var steps = Array.isArray(spec.steps) ? spec.steps.filter(function (s) { return s && typeof s === 'object'; }) : [];
    if (!steps.length) return;

    var wrap = document.createElement('div');
    wrap.className = 'fs-bar';
    var prev = document.createElement('button');
    prev.type = 'button'; prev.textContent = T('上一步');
    var next = document.createElement('button');
    next.type = 'button'; next.textContent = T('下一步');
    var play = document.createElement('button');
    play.type = 'button'; play.textContent = T('播放');
    var label = document.createElement('div');
    label.className = 'fs-step-label';
    var note = document.createElement('div');
    note.className = 'fs-step-note';
    wrap.appendChild(prev); wrap.appendChild(next); wrap.appendChild(play); wrap.appendChild(label);
    host.appendChild(wrap);
    host.appendChild(note);
    if (opts.origUrl) {
      var a = document.createElement('a');
      a.className = 'fs-orig'; a.href = opts.origUrl; a.target = '_blank';
      a.rel = 'noopener'; a.textContent = T('查看原图');
      host.appendChild(a);
    }

    var idx = 0, timer = null;
    function show(i) {
      idx = Math.max(0, Math.min(steps.length - 1, i));
      var st = steps[idx] || {};
      label.textContent = (idx + 1) + ' / ' + steps.length + '  ' + (st.title || '');
      note.textContent = st.note || '';
      applyStep(host, st);
      prev.disabled = idx === 0;
      next.disabled = idx === steps.length - 1;
    }
    function stop() {
      if (timer) clearInterval(timer);
      timer = null;
      play.textContent = T('播放');
    }
    prev.onclick = function () { stop(); show(idx - 1); };
    next.onclick = function () { stop(); show(idx + 1); };
    play.onclick = function () {
      if (timer) { stop(); return; }
      if (idx >= steps.length - 1) show(0);
      play.textContent = T('暂停');
      timer = setInterval(function () {
        if (idx >= steps.length - 1) { stop(); return; }
        show(idx + 1);
      }, 2600);
    };
    show(0);
  }

  global.FigureSpec = {
    version: '1.0',
    validate: validate,
    render: render,
    mount: mount,
    buildSvg: buildSvg,
    t: T
  };
})(typeof window !== 'undefined' ? window : globalThis);
