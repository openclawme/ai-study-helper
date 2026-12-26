#!/usr/bin/env python3
"""Offline test for two-stage figure extraction, render verification, fallback and enhanced crop.
Does not call any external API; uses fake model responses and local Chromium rendering.
"""
import io
import json
import shutil
import sys
import types
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

OUT = Path(__file__).resolve().parent / ".artifacts" / "figure_pipeline_test"
OUT.mkdir(parents=True, exist_ok=True)
shutil.copy2(ROOT / "static" / "figspec.js", OUT / "figspec.js")

im = Image.new("RGB", (1000, 800), "white")
d = ImageDraw.Draw(im)
d.text((60, 30), "Question text", fill="black")
d.rectangle((100, 120, 600, 480), outline="black", width=4)
d.line((100, 120, 600, 480), fill="red", width=3)
img_path = OUT / "page.jpg"
im.save(img_path, "JPEG", quality=90)

import main  # noqa: E402

main.STATIC_DIR = str(OUT)
main.DEEPSEEK_API_KEY = "sk-test-figure-pipeline-123456"
main.FIGURE_VERIFY_ENABLED = True

row = {
    "orig_path": "page.jpg", "clean_path": "page.jpg",
    "clean_text": "如图，求图形面积。", "user_id": 1, "id": 99,
}


class Resp:
    def __init__(self, content):
        self.choices = [types.SimpleNamespace(
            message=types.SimpleNamespace(content=content), finish_reason="stop")]


SPEC = {
    "kind": "geometry", "title": "正方形", "viewBox": [0, 0, 640, 400],
    "elements": [
        {"type": "point", "id": "A", "x": 100, "y": 300, "label": "A"},
        {"type": "point", "id": "B", "x": 500, "y": 300, "label": "B"},
        {"type": "point", "id": "C", "x": 500, "y": 80, "label": "C"},
        {"type": "point", "id": "D", "x": 100, "y": 80, "label": "D"},
        {"type": "segment", "id": "AB", "a": "A", "b": "B"},
        {"type": "segment", "id": "BC", "a": "B", "b": "C"},
        {"type": "segment", "id": "CD", "a": "C", "b": "D"},
        {"type": "segment", "id": "DA", "a": "D", "b": "A"},
    ],
}


class FakeComp:
    def __init__(self, verify_verdict="pass", locate=True):
        self.verify_verdict = verify_verdict
        self.locate = locate
        self.systems = []

    def create(self, **kw):
        system = kw["messages"][0]["content"]
        self.systems.append(system)
        if "定位员" in system:
            if not self.locate:
                return Resp(json.dumps({"has_figure": False, "figures": []}))
            return Resp(json.dumps({
                "has_figure": True,
                "figures": [{"title": "正方形", "box": [0.08, 0.12, 0.65, 0.65]}],
            }))
        if "本次输入特别说明" in system:
            return Resp(json.dumps({"has_figure": True, "figures": [
                {"title": "正方形", "spec": SPEC, "box": [0, 0, 1, 1]}]}))
        if "复核员" in system:
            if self.verify_verdict == "pass":
                return Resp(json.dumps({
                    "verdict": "pass", "figures_valid": True, "confidence": "high",
                    "issues": [], "reason": "ok"}))
            return Resp(json.dumps({
                "verdict": "fail", "figures_valid": False, "confidence": "low",
                "issues": ["缺少线段"], "reason": "bad"}))
        raise RuntimeError("unexpected prompt")


def use(fake):
    main._client = lambda: types.SimpleNamespace(
        chat=types.SimpleNamespace(completions=fake))


def check(name, cond, detail=None):
    if not cond:
        raise AssertionError(f"{name}: {detail}")
    print("ok", name)


# renderer works for spec and svg
png = main._render_figure_candidate_png({"kind": "spec", "spec": SPEC})
check("renderer renders spec png", len(png) > 500 and Image.open(io.BytesIO(png)).width > 10, len(png))
svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 200">'
       '<rect x="10" y="10" width="380" height="180" fill="none" stroke="currentColor" stroke-width="2"/>'
       '<text x="100" y="100" fill="currentColor">R1</text></svg>')
png2 = main._render_figure_candidate_png({"kind": "svg", "svg": svg})
check("renderer renders svg png", len(png2) > 500, len(png2))
css = main._figure_render_font_css()
check("renderer embeds bundled CJK font",
      "GclFigSC" in css and "NotoSansSC" in css, css[:160])
svg_cn = ('<svg xmlns="http://www.w3.org/2000/svg" width="900" height="600" viewBox="0 0 400 200">'
          '<text x="30" y="100" fill="currentColor" font-size="24">电源光屏</text></svg>')
clean_cn = main.sanitize_svg_for_output(svg_cn)
check("svg sanitizer strips root width/height",
      "width=" not in clean_cn.split(">", 1)[0] and "height=" not in clean_cn.split(">", 1)[0]
      and "viewBox" in clean_cn, clean_cn[:160])
png_cn = main._render_figure_candidate_png({"kind": "svg", "svg": svg_cn})
check("renderer draws chinese svg labels", len(png_cn) > 600, len(png_cn))
gridded = main._figure_add_locate_grid(img_path.read_bytes())
check("locator grid overlay generated", len(gridded) > 1000, len(gridded))
vf = main._parse_figure_verify_json(json.dumps({
    "verdict": "fail", "figures_valid": False, "confidence": "low",
    "issues": ["漏了标签 B"], "fix_instructions": ["在 BC 右端补上 B"], "reason": "bad"}))
check("verifier parses fix instructions",
      vf and vf.get("fix_instructions") == ["在 BC 右端补上 B"], vf)

# AI 识别底图：只温和提白，保留原始颜色/印刷红线和细节
crop = main._figure_clean_crop_bytes(row, box=[0.08, 0.12, 0.65, 0.65])
check("enhanced crop generated", len(crop) > 500, len(crop))
crop_im = Image.open(io.BytesIO(crop)).convert("RGB")
import numpy as _np  # noqa: E402
_arr = _np.array(crop_im)
check("enhanced crop is whitened", float((_arr.min(axis=2) > 220).mean()) > 0.70)
_red = ((_arr[:, :, 0] > 150) & (_arr[:, :, 1] < 130) & (_arr[:, :, 2] < 130))
check("enhanced crop keeps printed color", int(_red.sum()) > 20, int(_red.sum()))

# 原图裁剪展示：必须保持原照片观感（不能变成去红/漂白图）
photo = main._figure_photo_crop_bytes(row, box=[0.08, 0.12, 0.65, 0.65])
check("photo crop generated", len(photo) > 500, len(photo))
_pim = Image.open(io.BytesIO(photo)).convert("RGB")
_pa = _np.array(_pim)
_pred = ((_pa[:, :, 0] > 150) & (_pa[:, :, 1] < 130) & (_pa[:, :, 2] < 130))
check("photo crop preserves original red pixels", int(_pred.sum()) > 20, int(_pred.sum()))
media_bytes, media_type = main.crop_figure_bytes(row, {"box": [0.08, 0.12, 0.65, 0.65]})
_ma = _np.array(Image.open(io.BytesIO(media_bytes)).convert("RGB"))
_mred = ((_ma[:, :, 0] > 150) & (_ma[:, :, 1] < 130) & (_ma[:, :, 2] < 130))
check("crop_figure_bytes returns natural original crop",
      media_type == "image/jpeg" and int(_mred.sum()) > 20, (media_type, int(_mred.sum())))

# 圆支持数值圆心 cx/cy（修复之前提示写 cx/cy 但渲染器只认 center 点导致漏画）
CIRCLE_SPEC = {
    "kind": "geometry", "title": "圆", "viewBox": [0, 0, 400, 300],
    "elements": [{"type": "circle", "id": "c1", "cx": 200, "cy": 150, "r": 80}],
}
check("validator accepts numeric circle center", not main._figure_spec_errors(CIRCLE_SPEC),
      main._figure_spec_errors(CIRCLE_SPEC))
check("validator rejects circle without center",
      bool(main._figure_spec_errors({"kind": "geometry", "viewBox": [0, 0, 400, 300],
                                     "elements": [{"type": "circle", "id": "c", "r": 30}]})), None)
png_circle = main._render_figure_candidate_png({"kind": "spec", "spec": CIRCLE_SPEC})
check("renderer draws numeric circle", len(png_circle) > 500, len(png_circle))

# pass path
use(FakeComp("pass"))
res = main.call_extract_figure(row)
fig = (res.get("figures") or [{}])[0]
check("two-stage pass yields verified spec",
      res.get("has_figure") and fig.get("kind") == "spec" and fig.get("render_verified") is True
      and fig.get("box") == [0.08, 0.12, 0.65, 0.65], res)

# verification failure falls back to original crop, and retry sends visual comparison + issues
fake_fail = FakeComp("fail")
use(fake_fail)
res2 = main.call_extract_figure(row)
fig2 = (res2.get("figures") or [{}])[0]
check("failed verification falls back to crop",
      res2.get("has_figure") and fig2.get("kind") == "crop" and res2.get("verify_fallback") is True
      and res2.get("mode") == "crop", res2)
check("failed verification retries with visual comparison",
      any("本次是修正重试" in x for x in fake_fail.systems), fake_fail.systems)

# no figure
use(FakeComp("pass", locate=False))
row_none = dict(row, clean_text="普通计算题")
res3 = main.call_extract_figure(row_none)
check("no figure returns none", res3.get("has_figure") is False, res3)

print("PASS figure pipeline test (20 checks)")
