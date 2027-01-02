#!/usr/bin/env python3
"""Add OCR text edit/re-analyze UI messages to all locales."""
import json
import os
import re
import time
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
    "编辑题干": "Edit question text",
    "批改模式只保存题干，不重新分析错因": "Grading mode only saves the text and does not re-analyze the error.",
    "正在重新分析…": "Re-analyzing…",
    "保存并重新分析": "Save and re-analyze",
    "仅保存文字": "Save text only",
    "保存后会清除这道题已生成的答案解析、变式题和插图，确定继续吗？": "Saving will clear this question's generated answer explanation, variant and figures. Continue?",
    "已保存并重新分析": "Saved and re-analyzed",
    "题干已保存": "Question text saved",
    "保存失败：": "Save failed: ",
}
client = OpenAI(api_key=os.environ.get("DEEPSEEK_API_KEY", ""), base_url="https://api.deepseek.com", timeout=60)


def tr(code, name):
    cp = CACHE / f"extra_ocr12_{code}.json"
    if cp.exists():
        try:
            d = json.loads(cp.read_text())
            if all(isinstance(d.get(k), str) and d[k].strip() for k in MSG_EN):
                return d
        except Exception:
            pass
    sysp = (f"Translate these concise student-facing OCR/question-editing UI messages into {name}. "
            "Keep the tone short and natural. Preserve trailing colons or ellipses where present. "
            "Return ONLY a JSON object with the exact same Chinese keys and translated string values.")
    for attempt in range(4):
        try:
            r = client.chat.completions.create(
                model="deepseek-chat",
                messages=[{"role": "system", "content": sysp},
                          {"role": "user", "content": json.dumps(MSG_EN, ensure_ascii=False)}],
                temperature=0.1, max_tokens=1024, response_format={"type": "json_object"})
            txt = (r.choices[0].message.content or "").strip()
            if txt.startswith("```"):
                txt = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", txt)
                txt = re.sub(r"\s*```$", "", txt)
            d = json.loads(txt)
            if all(isinstance(d.get(k), str) and d[k].strip() for k in MSG_EN):
                cp.write_text(json.dumps(d, ensure_ascii=False))
                return d
        except Exception:
            time.sleep(1.2 * (attempt + 1))
    raise RuntimeError(f"translate ocr12 {code} failed")


def main():
    p = LOC / "en-US.json"
    en = json.loads(p.read_text())
    en.setdefault("messages", {}).update(MSG_EN)
    p.write_text(json.dumps(en, ensure_ascii=False, indent=4), encoding="utf-8")
    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = {pool.submit(tr, c, n): c for c, n in TARGETS.items()}
        for fut in as_completed(futs):
            code = futs[fut]
            try:
                d = fut.result()
            except Exception as e:
                print(code, "pending manual:", e, flush=True)
                continue
            p = LOC / f"{code}.json"
            data = json.loads(p.read_text())
            data.setdefault("messages", {}).update(d)
            p.write_text(json.dumps(data, ensure_ascii=False, indent=4), encoding="utf-8")
            print(code, "ok", flush=True)


if __name__ == "__main__":
    main()
