#!/usr/bin/env python3
"""Add irregular recrop editor/backend messages to all locales."""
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
    "圈选原题": "Select question",
    "沿题目边缘画一圈，松手自动闭合；可多次圈选合并，橡皮擦可擦掉多余部分": "Draw around the question; release to close the loop. You can add more loops and erase extra parts.",
    "套索": "Lasso",
    "矩形": "Rectangle",
    "橡皮擦": "Eraser",
    "调整顶点": "Edit points",
    "移动": "Pan",
    "自动吸附空白": "Snap to whitespace",
    "撤销": "Undo",
    "用圈选区域重新处理这道题": "Reprocess this question from selection",
    "用圈选区域新建一道题": "Create a new question from selection",
    "请先圈出题目区域": "Please circle the question area first.",
    "圈选太小了，请重新圈出完整题目": "The selection is too small. Please circle the whole question again.",
    "正在处理圈选区域…": "Processing selection…",
    "正在重新识别题目…": "Re-recognizing question…",
    "重新处理会重新识别题目，并清除已有的变式题、答案解析和插图，确定继续吗？": "Reprocessing will re-recognize the question and clear the existing practice variant, answer explanation, and figures. Continue?",
    "圈选失败：": "Selection failed: ",
    "已按圈选区域重新处理": "Question reprocessed from selection.",
    "已用圈选区域新建一道题": "New question created from selection.",
    "圈选处理失败": "Selection processing failed.",
    "圈选处理超时，请重试": "Selection processing timed out. Please try again.",
    "原图加载失败，请重试": "Could not load the original image. Please try again.",
    "圈选区域不合法": "Invalid selection area.",
    "圈选区域过多": "Too many selection areas.",
    "圈选区域为空，请重新圈选": "The selection is empty. Please circle the question again.",
    "圈选区域太小，请重新圈选": "The selection is too small. Please circle the question again.",
    "笔刷大小不合法": "Invalid brush size.",
    "原图尺寸过小": "The original image is too small.",
    "原图过大，无法圈选处理": "The original image is too large to process.",
    "原图文件不存在": "Original image file not found.",
    "这道题没有可圈选的原图": "This question has no original image to select from.",
    "不支持的圈选处理方式": "Unsupported selection processing mode.",
    "背景选项不合法": "Invalid background option.",
    "这道题正在处理中，请稍候": "This question is already being processed. Please wait.",
    "AI 重新识别失败：": "AI re-recognition failed: ",
}
PAT_EN = [
    (r"^AI 重新识别失败：(.*)$", "AI re-recognition failed: {1}"),
]
PH = re.compile(r"\{[0-9]+\}")
client = OpenAI(api_key=os.environ.get("DEEPSEEK_API_KEY", ""), base_url="https://api.deepseek.com", timeout=90)


def tr(code, name):
    cp = CACHE / f"extra_ui_fix9_{code}.json"
    if cp.exists():
        try:
            d = json.loads(cp.read_text())
            if all(k in d["messages"] for k in MSG_EN) and len(d["patterns"]) == len(PAT_EN):
                return d
        except Exception:
            pass
    payload = {"messages": MSG_EN, "patterns": {str(i): to for i, (_, to) in enumerate(PAT_EN)}}
    sysp = (f"Translate these concise student-facing UI and error messages into {name}. Keep placeholders like {{1}} unchanged. "
            "Preserve punctuation and technical terms (AI, JSON, PDF). Return ONLY a JSON object with keys messages "
            "(exact same Chinese keys -> translated values) and patterns (numeric keys '0' -> translated). Do not add/remove keys.")
    for attempt in range(4):
        try:
            r = client.chat.completions.create(
                model="deepseek-chat",
                messages=[{"role": "system", "content": sysp}, {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
                temperature=0.1, max_tokens=4096, response_format={"type": "json_object"})
            txt = (r.choices[0].message.content or "").strip()
            if txt.startswith("```"):
                txt = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", txt)
                txt = re.sub(r"\s*```$", "", txt)
            d = json.loads(txt)
            ok = all(isinstance((d.get("messages") or {}).get(k), str) and d["messages"][k].strip() for k in MSG_EN)
            pats = d.get("patterns") or {}
            ok = ok and all(isinstance(pats.get(str(i)), str) and pats[str(i)].strip() for i in range(len(PAT_EN)))
            ok = ok and all(sorted(PH.findall(to)) == sorted(PH.findall(pats[str(i)])) for i, (_, to) in enumerate(PAT_EN))
            if ok:
                cp.write_text(json.dumps(d, ensure_ascii=False))
                return d
        except Exception:
            time.sleep(1.2 * (attempt + 1))
    raise RuntimeError(f"translate fix9 {code} failed")


def main():
    en_p = LOC / "en-US.json"
    en = json.loads(en_p.read_text())
    en.setdefault("messages", {}).update(MSG_EN)
    have = {p.get("re") for p in en.get("patterns", [])}
    for rx, to in PAT_EN:
        if rx not in have:
            en["patterns"].append({"re": rx, "to": to})
    en_p.write_text(json.dumps(en, ensure_ascii=False, indent=4), encoding="utf-8")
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
            p.write_text(json.dumps(data, ensure_ascii=False, indent=4), encoding="utf-8")
            print(code, "ok", flush=True)


if __name__ == "__main__":
    main()
