#!/usr/bin/env python3
"""Add remaining composed UI + FigureSpec strings/patterns to all 20 locales."""
import json, os, re, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from openai import OpenAI

ROOT = Path(__file__).resolve().parents[1]
LOC = ROOT / "static" / "i18n" / "locales"
CACHE = Path("/home/admin/boardtool/locale_cache")
TARGETS = {
    "zh-TW": "Traditional Chinese (Taiwan)", "es": "Spanish", "pt": "Portuguese (Brazil)",
    "fr": "French", "de": "German", "it": "Italian", "nl": "Dutch", "pl": "Polish",
    "ru": "Russian", "tr": "Turkish", "ar": "Arabic", "hi": "Hindi", "id": "Indonesian",
    "ms": "Malay", "ja": "Japanese", "ko": "Korean", "th": "Thai", "vi": "Vietnamese",
}
MSG_EN = {
    "插图": "Figure",
    "图形": "Diagram",
    "查看原图 →": "View original image →",
    "查看原图": "View original image",
    "图形校验未通过": "Figure validation failed",
    "没有画这张图，避免给你一个错误的图形；请对照原图。": "No figure was drawn to avoid showing you an incorrect diagram; please compare with the original image.",
    "没有画这张图，避免给你一个错误的图形；请以原图为准。": "No figure was drawn to avoid showing you an incorrect diagram; please use the original image as the reference.",
    "已按条件校验": "Validated against given conditions",
    "上一步": "Previous",
    "下一步": "Next",
    "播放": "Play",
    "暂停": "Pause",
    "图形讲解": "Diagram walkthrough",
    "图形规格无效": "Invalid figure specification",
    "AI 没有给出可解析的图形规格。": "AI did not provide a figure specification that could be parsed.",
    "请回原题查看原图。": "Go back to the original question to view the original image.",
    "图形组件未加载": "Figure component not loaded",
    "函数图缺少 function 规格": "Function graph is missing the function specification",
    "函数类型只支持 quadratic / linear / inverse": "Function type only supports quadratic / linear / inverse",
    "函数定义域不合法": "Invalid function domain",
    "关键点坐标不完整": "Incomplete key point coordinates",
    "图形规格为空": "Figure specification is empty",
    "缺少图形元素": "No figure elements provided",
    "点缺少 id": "Point is missing an id",
    "多边形至少需要 3 个点": "A polygon needs at least 3 points",
    "圆半径不合法": "Invalid circle radius",
    "矩形尺寸不合法": "Invalid rectangle dimensions",
    "文字元素不完整": "Incomplete text element",
    "箭头端点不存在": "Arrow endpoint does not exist",
    "等长约束至少需要两条线段": "An equal-length constraint needs at least two segments",
    "等长约束的线段不存在": "Segment in equal-length constraint does not exist",
    "直角约束的顶点或边不存在": "Vertex or arm in right-angle constraint does not exist",
    "直角约束的边长度为零": "Arm length in right-angle constraint is zero",
    "平行约束的线段不存在": "Segment in parallel constraint does not exist",
    "共线约束的点不存在": "Point in collinear constraint does not exist",
    "共点约束的线段不存在": "Segment in concurrent constraint does not exist",
    "共点约束中有平行线": "Concurrent constraint contains parallel lines",
    "共点不成立": "Concurrency condition does not hold",
}
PAT_EN = [
    (r"^函数系数 (.*) 不是数字$", "Coefficient {1} is not a number"),
    (r"^关键点 (.*) 不在函数图像上$", "Key point {1} is not on the function graph"),
    (r"^图形元素过多（上限 (\d+)）$", "Too many figure elements (limit {1})"),
    (r"^第 (\d+) 个元素缺少 type$", "Element {1} is missing a type"),
    (r"^点 (.*) 坐标不是数字$", "Point {1} coordinates are not numbers"),
    (r"^点 (.*) 超出画布$", "Point {1} is outside the canvas"),
    (r"^线段 (.*) 端点不存在$", "Segment {1} has a missing endpoint"),
    (r"^线段 (.*) 两个端点相同$", "Segment {1} has identical endpoints"),
    (r"^多边形点 (.*) 不存在$", "Polygon point {1} does not exist"),
    (r"^圆心 (.*) 不存在$", "Circle center {1} does not exist"),
    (r"^等长约束的线段 (.*) 不存在$", "Segment {1} in equal-length constraint does not exist"),
    (r"^等长不成立：(.*) 与 (.*)$", "Equal-length condition does not hold: {1} and {2}"),
    (r"^直角不成立：(.*)$", "Right-angle condition does not hold: {1}"),
    (r"^平行不成立：(.*)$", "Parallel condition does not hold: {1}"),
    (r"^共线不成立：(.*)$", "Collinear condition does not hold: {1}"),
    (r"^（当前 Edge (.*?)）$", "(Current Edge {1})"),
    (r"^（第 (\d+)/(\d+) 份）$", "(File {1} of {2})"),
    (r"^（第 (\d+)/(\d+) 份）(.*)$", "(File {1} of {2}) {3}"),
    (r"^已从「(.*)」改到「(.*)」$", "Changed from “{1}” to “{2}”"),
    (r"^已从《(.*)》拆出 (\d+) 道题$", "Split {2} questions from “{1}”"),
    (r"^已从《(.*)》批改 (\d+) 道题$", "Graded {2} questions from “{1}”"),
    (r"^上传 (\d+) 张图片$", "Upload {1} images"),
    (r"^还没有(错题|经典题|批改)$", "No {1} yet"),
    (r"^切换到(.*)$", "Switch to {1}"),
    (r"^共 (\d+) 页，开始逐页批改…$", "{1} pages total; grading page by page…"),
    (r"^正在上传 (.*)…$", "Uploading {1}…"),
    (r"^正在分析第 (\d+) 页…已入库 (\d+) 道$", "Analyzing page {1}… {2} questions saved"),
    (r"^第 (\d+) 页：(.*)$", "Page {1}: {2}"),
    (r"^有 (\d+) 页没处理成功：(.*)$", "{1} page(s) could not be processed: {2}"),
    (r"^这份文件里没有识别到题目（(.*)）$", "No questions were found in this file ({1})."),
    (r"^小灯正在整理 (\d+) 张…$", "Little Lamp is organizing {1} image(s)…"),
    (r"^后台处理中 (\d+) 张…$", "Processing {1} image(s)…"),
    (r"^当前 Store 版没有拿到 Microsoft Store 支付接口(（当前 Edge (.*?)）)?。请把 Microsoft Edge 更新到 (\d+) 或更高版本，然后完全退出并重新打开本应用再试。$",
     "This Store version could not access the Microsoft Store payment API{1}. Please update Microsoft Edge to version {3} or newer, then fully quit and reopen this app."),
    (r"^当前 Store 版无法连接 Microsoft Store 支付服务(（当前 Edge (.*?)）)?：请确认 Edge 已更新到 (\d+)\+，并从 Microsoft Store 重新打开本应用。$",
     "This Store version could not connect to the Microsoft Store payment service{1}: please make sure Edge is updated to {3}+ and reopen this app from Microsoft Store."),
]
PH = re.compile(r"\{[0-9]+\}")
client = OpenAI(api_key=os.environ.get("DEEPSEEK_API_KEY", ""), base_url="https://api.deepseek.com", timeout=90)


def tr(code, name):
    cp = CACHE / f"extra_ui_fix5_{code}.json"
    if cp.exists():
        try:
            d = json.loads(cp.read_text())
            if all(k in d["messages"] for k in MSG_EN) and len(d["patterns"]) == len(PAT_EN):
                return d
        except Exception:
            pass
    payload = {"messages": MSG_EN, "patterns": {str(i): to for i, (_, to) in enumerate(PAT_EN)}}
    sysp = (
        f"Translate these concise student-facing UI and geometry-validation messages into {name}. "
        "Keep placeholders like {1}, {2}, {3} unchanged and keep their meaning. "
        "Translate natural, brief app wording for students. Preserve punctuation structure and technical tokens such as JSON/id/type/quadratic. "
        "Return ONLY a JSON object with keys messages (object with the exact same Chinese keys and translated values) "
        "and patterns (object numeric keys '0'..'%d' with translated values). Do not add or remove keys."
        % (len(PAT_EN) - 1)
    )
    last = ""
    for attempt in range(4):
        try:
            r = client.chat.completions.create(
                model="deepseek-chat",
                messages=[{"role": "system", "content": sysp}, {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
                temperature=0.1, max_tokens=8192, response_format={"type": "json_object"})
            txt = r.choices[0].message.content.strip()
            if txt.startswith("```"):
                txt = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", txt)
                txt = re.sub(r"\s*```$", "", txt)
            d = json.loads(txt)
            ok = all(isinstance((d.get("messages") or {}).get(k), str) and d["messages"][k].strip() for k in MSG_EN)
            pats = d.get("patterns") or {}
            ok = ok and all(isinstance(pats.get(str(i)), str) and pats[str(i)].strip() for i in range(len(PAT_EN)))
            if ok:
                for i, (_, to) in enumerate(PAT_EN):
                    if sorted(PH.findall(to)) != sorted(PH.findall(pats[str(i)])):
                        ok = False
                if ok:
                    cp.write_text(json.dumps(d, ensure_ascii=False))
                    return d
            last = "shape/placeholder mismatch"
        except Exception as e:
            last = f"{type(e).__name__}: {e}"
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"translate extra5 {code}: {last}")


def main():
    en_path = LOC / "en-US.json"
    en = json.loads(en_path.read_text())
    en["messages"].update(MSG_EN)
    en.setdefault("export", {})["figure_alt"] = "Figure"
    existing_res = {p.get("re") for p in en.get("patterns", [])}
    for rx, to in PAT_EN:
        if rx not in existing_res:
            en["patterns"].append({"re": rx, "to": to})
    en_path.write_text(json.dumps(en, ensure_ascii=False, indent=4), encoding="utf-8")

    zh_path = LOC / "zh-CN.json"
    zh = json.loads(zh_path.read_text())
    zh.setdefault("export", {})["figure_alt"] = "插图"
    zh_path.write_text(json.dumps(zh, ensure_ascii=False, indent=4), encoding="utf-8")

    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = {pool.submit(tr, c, n): c for c, n in TARGETS.items()}
        for fut in as_completed(futs):
            code = futs[fut]
            d = fut.result()
            p = LOC / f"{code}.json"
            data = json.loads(p.read_text())
            data["messages"].update(d["messages"])
            have = {x.get("re") for x in data.get("patterns", [])}
            for i, (rx, _) in enumerate(PAT_EN):
                if rx not in have:
                    data["patterns"].append({"re": rx, "to": d["patterns"][str(i)]})
            data.setdefault("export", {})["figure_alt"] = d["messages"]["插图"]
            p.write_text(json.dumps(data, ensure_ascii=False, indent=4), encoding="utf-8")
            print(code, "ok", flush=True)


if __name__ == "__main__":
    main()
