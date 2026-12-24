#!/usr/bin/env python3
"""Generate localized Microsoft Store listing content for all 20 UI languages.

Outputs ops/store_listings_20.json keyed by Microsoft Store listing locale code.
Source copy is the existing zh-CN / en-US listing; other 18 languages are
translated from English via DeepSeek and cached under ~/boardtool/locale_cache.
"""
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from openai import OpenAI

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "ops" / "store_listings_20.json"
CACHE = Path(os.environ.get("GCL_LOCALE_CACHE", "/home/admin/boardtool/locale_cache"))
CACHE.mkdir(parents=True, exist_ok=True)

# UI locale -> Microsoft Store listing locale key
STORE_LOCALE = {
    "zh-CN": "zh-cn", "zh-TW": "zh-tw", "en-US": "en-us", "es": "es-es",
    "pt": "pt-br", "fr": "fr-fr", "de": "de-de", "it": "it-it",
    "nl": "nl-nl", "pl": "pl-pl", "ru": "ru-ru", "tr": "tr-tr",
    "ar": "ar-sa", "hi": "hi-in", "id": "id-id", "ms": "ms-my",
    "ja": "ja-jp", "ko": "ko-kr", "th": "th-th", "vi": "vi-vn",
}
TARGETS = {
    "zh-TW": "Traditional Chinese (Taiwan)", "es": "Spanish", "pt": "Portuguese (Brazil)",
    "fr": "French", "de": "German", "it": "Italian", "nl": "Dutch",
    "pl": "Polish", "ru": "Russian", "tr": "Turkish", "ar": "Arabic",
    "hi": "Hindi", "id": "Indonesian", "ms": "Malay", "ja": "Japanese",
    "ko": "Korean", "th": "Thai", "vi": "Vietnamese",
}

EN = {
    "title": "My AI Error Notebook",
    "shortDescription": "Snap mistakes and model questions, get step-by-step AI coaching, review on schedule, and export clean A4 worksheets or original photos.",
    "description": (
        "My AI Error Notebook is built for secondary school students. Snap a photo or upload a PDF, Word file, or text; "
        "the app splits the paper into individual questions, removes red-pen marks, and keeps the original. Instead of dumping answers, "
        "AI asks what you have tried and guides you step by step, with practice variants and interactive animated walkthroughs. "
        "Mistakes and model questions live in one library, with reviews scheduled at 1/3/7/16/35 days.\n\n"
        "Subject options adapt to your language and region (for example, Biology, Geography and Computer Science are available in the international subject set).\n\n"
        "Export a clean blank worksheet (re-typeset text with math formulas and figures redrawn from the original, with handwriting and helper lines removed), "
        "the original photo, red-pen-cleaned pages, or side-by-side comparisons, optionally with variants and an original-image answer page.\n\n"
        "Features:\n"
        "- Photo / PDF / Word / text input with automatic question splitting\n"
        "- Red-pen removal, original image preserved, clean question view\n"
        "- Guided AI explanations, practice variants, and animated walkthroughs\n"
        "- Clean worksheet export: KaTeX math typesetting plus figures redrawn from the original or cropped and erased\n"
        "- Original photo, red-pen-cleaned, and comparison exports\n"
        "- Due-today review, spaced repetition, and recycle bin\n"
        "- Per-account data isolation, account deletion, and privacy policy\n"
        "- 20 interface languages that follow your Windows or browser language automatically"
    ),
    "features": [
        "Photo / PDF / Word / text input with automatic question splitting",
        "Red-pen removal, original image preserved, clean question view",
        "Guided AI explanations, practice variants, and animated walkthroughs",
        "Clean worksheet export: KaTeX math typesetting plus figures redrawn from the original or cropped and erased",
        "Original photo, red-pen-cleaned, and comparison exports",
        "Due-today review, spaced repetition, and recycle bin",
        "Per-account data isolation, account deletion, and privacy policy",
    ],
    "keywords": ["error notebook", "mistake notebook", "AI tutor", "exam review", "spaced repetition", "study helper", "worksheet export"],
    "releaseNotes": "Version 1.1.3: support for 20 interface languages, automatic language detection from your Windows display language, and region-appropriate subject lists (including international subjects).",
    "screenshotDescriptions": [
        "Home: question library, today's desk, and due review",
        "Original photo vs. red-pen-cleaned question",
        "Clean worksheet: typeset text and redrawn figure",
        "Export options: clean worksheet, original photo, cleaned page, or comparison",
        "Guided AI chat that asks before explaining",
    ],
}

ZH = {
    "title": "我的AI错题本",
    "shortDescription": "拍照整理错题和经典题，AI 不直接给答案，按天复习，导出空白全新题和原图打印卷。",
    "description": (
        "我的AI错题本面向中学生：拍照或上传 PDF / Word / 文本，自动拆成一道一道题，去红笔、保留原图。"
        "AI 不直接给答案，而是先问后答、一步一步讲到懂；还支持同考点变式题和可交互动画演示。"
        "错题和经典题放在同一个题库里，按 1/3/7/16/35 天安排复习。\n\n"
        "科目会根据界面语言和地区自动调整（国际科目包含生物、地理、信息技术等）。\n\n"
        "导出支持「全新题」（纯文本 + 按原图重画的插图，空白无手写、无辅助线，公式排版清晰）、"
        "「原始照片」「去红笔卷」「对照卷」，还可以附上变式题和原图答案页。\n\n"
        "主要功能：\n"
        "- 拍照 / PDF / Word / 文本录入，自动拆题\n"
        "- 去红笔、保留原图，生成纯净题\n"
        "- AI 先问后答、分步讲解、变式题、动画演示\n"
        "- 全新题导出：KaTeX 公式排版 + 插图按原图重画 / 原图裁剪擦除\n"
        "- 原始照片、去红笔卷、对照卷导出\n"
        "- 今天该复习、间隔复习、回收站\n"
        "- 账号数据隔离、账号注销、隐私政策\n"
        "- 支持 20 种界面语言，自动跟随 Windows 或浏览器语言"
    ),
    "features": [
        "拍照 / PDF / Word / 文本录入，自动拆题",
        "去红笔、保留原图，生成纯净题",
        "AI 先问后答、分步讲解、变式题、动画演示",
        "全新题导出：KaTeX 公式排版 + 插图按原图重画 / 原图裁剪擦除",
        "原始照片、去红笔卷、对照卷导出",
        "今天该复习、间隔复习、回收站",
        "账号数据隔离、账号注销、隐私政策",
    ],
    "keywords": ["错题本", "经典题", "AI 错题本", "初中", "复习", "错题打印", "学习助手"],
    "releaseNotes": "1.1.3 版本：界面与商店说明支持 20 种语言，自动跟随 Windows 显示语言，并按地区提供合适的科目列表（含国际科目）。",
    "screenshotDescriptions": [
        "首页：题库、今日书桌与待复习",
        "原图与去红笔纯净题对照，查看错因",
        "全新题：纯文本 + 插图按原图重画",
        "导出全新题、原始照片、去红笔卷或对照卷",
        "AI 先问后答，一步一步引导讲解",
    ],
}
ZH_TW_OVERRIDE = {
    "title": "我的AI錯題本",
    "shortDescription": "拍照整理錯題和經典題，AI 不直接給答案，按天複習，匯出空白全新題和原圖列印卷。",
    "releaseNotes": "1.1.3 版本：介面與商店說明支援 20 種語言，自動跟隨 Windows 顯示語言，並依地區提供合適的科目列表（含國際科目）。",
}

client = OpenAI(api_key=os.environ.get("DEEPSEEK_API_KEY", ""),
                base_url="https://api.deepseek.com", timeout=90)
MODEL = os.environ.get("GCL_TRANSLATE_MODEL", "deepseek-chat")


def translate(code, lang_name):
    cpath = CACHE / f"store_{code}.json"
    if cpath.exists():
        try:
            d = json.loads(cpath.read_text(encoding="utf-8"))
            if all(k in d for k in EN):
                return d
        except Exception:
            pass
    sys_prompt = (
        f"You translate a Microsoft Store app listing into {lang_name}. "
        "Write natural, polished marketing copy for students and parents. "
        "Keep the brand 'My AI Error Notebook' in English. Keep math/LaTeX notation, PDF, Word, AI, KaTeX, Windows, Microsoft Store as is. "
        "Return ONLY a JSON object with exactly the keys: title, shortDescription, description, features (array of 7 strings), "
        "keywords (array of 7 strings), releaseNotes, screenshotDescriptions (array of 5 strings). "
        "Do not add keys. Keep feature order and screenshot count."
    )
    last = ""
    for attempt in range(4):
        try:
            r = client.chat.completions.create(
                model=MODEL,
                messages=[{"role": "system", "content": sys_prompt},
                          {"role": "user", "content": json.dumps(EN, ensure_ascii=False)}],
                temperature=0.2, max_tokens=4096, response_format={"type": "json_object"},
            )
            txt = r.choices[0].message.content.strip()
            if txt.startswith("```"):
                txt = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", txt)
                txt = re.sub(r"\s*```$", "", txt)
            d = json.loads(txt)
            if (isinstance(d.get("features"), list) and len(d["features"]) == 7
                    and isinstance(d.get("keywords"), list) and len(d["keywords"]) == 7
                    and isinstance(d.get("screenshotDescriptions"), list) and len(d["screenshotDescriptions"]) == 5
                    and all(isinstance(d.get(k), str) and d[k].strip() for k in ("title", "shortDescription", "description", "releaseNotes"))):
                cpath.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
                return d
            last = "shape mismatch"
        except Exception as e:
            last = f"{type(e).__name__}: {e}"
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"store translation {code} failed: {last}")


def enrich(code, d):
    store_code = STORE_LOCALE[code]
    out = dict(d)
    out["storeLocale"] = store_code
    out["privacyPolicy"] = "https://goodgoodstudy.cc/privacy" if code in ("zh-CN", "zh-TW") else "https://goodgoodstudy.cc/privacy/en"
    out["supportContact"] = "openclawmail@qq.com"
    out["websiteUrl"] = "https://goodgoodstudy.cc"
    out["copyrightAndTrademarkInfo"] = "© 2026 WzzT"
    return out


def main():
    result = {}
    result["zh-cn"] = enrich("zh-CN", ZH)
    result["en-us"] = enrich("en-US", EN)
    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = {pool.submit(translate, c, n): c for c, n in TARGETS.items()}
        for fut in as_completed(futs):
            code = futs[fut]
            d = fut.result()
            if code == "zh-TW":
                d["title"] = ZH_TW_OVERRIDE["title"]
                d["shortDescription"] = ZH_TW_OVERRIDE["shortDescription"]
                d["releaseNotes"] = ZH_TW_OVERRIDE["releaseNotes"]
            # keep Store title consistent with reserved names: zh-cn localized, everything else brand name
            if code != "zh-CN":
                d["title"] = "My AI Error Notebook"
            result[STORE_LOCALE[code]] = enrich(code, d)
            print(f"[{code}] -> {STORE_LOCALE[code]} ok", flush=True)
    # stable file keyed by UI canonical locale too
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", OUT, len(result))


if __name__ == "__main__":
    main()
