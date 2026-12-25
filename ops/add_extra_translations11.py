#!/usr/bin/env python3
"""Add rendered-verification figure crop UI messages to all locales."""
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
    "没有识别到插图": "No figures were detected.",
    "重画复核不可用，已改用原图裁剪": "Redraw verification is unavailable; using the original-image crop instead.",
    "重画未通过独立复核，已改用原图裁剪": "The redraw did not pass independent review; using the original-image crop instead.",
    "重画未通过独立复核，已隐藏插图": "The redraw did not pass independent review; the figure was hidden.",
    "重画复核未通过，已退回原图裁剪": "The redraw did not pass review; fell back to the original-image crop.",
    "二次提取失败，沿用上一版原图裁剪": "The retry failed; keeping the previous original-image crop.",
}
client = OpenAI(api_key=os.environ.get("DEEPSEEK_API_KEY", ""), base_url="https://api.deepseek.com", timeout=60)


def tr(code, name):
    cp = CACHE / f"extra_ui_fix11_{code}.json"
    if cp.exists():
        try:
            d = json.loads(cp.read_text())
            if all(isinstance(d.get(k), str) and d[k].strip() for k in MSG_EN):
                return d
        except Exception:
            pass
    sysp = (f"Translate these concise student-facing figure extraction UI messages into {name}. "
            "Return ONLY a JSON object with the exact same Chinese keys and translated string values.")
    for attempt in range(4):
        try:
            r = client.chat.completions.create(
                model="deepseek-chat",
                messages=[{"role": "system", "content": sysp}, {"role": "user", "content": json.dumps(MSG_EN, ensure_ascii=False)}],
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
    raise RuntimeError(f"translate fix11 {code} failed")


def main():
    p = LOC / "en-US.json"
    en = json.loads(p.read_text())
    en.setdefault("messages", {}).update(MSG_EN)
    p.write_text(json.dumps(en, ensure_ascii=False, indent=4), encoding="utf-8")
    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = {pool.submit(tr, c, n): c for c, n in TARGETS.items()}
        for fut in as_completed(futs):
            code = futs[fut]
            d = fut.result()
            p = LOC / f"{code}.json"
            data = json.loads(p.read_text())
            data.setdefault("messages", {}).update(d)
            p.write_text(json.dumps(data, ensure_ascii=False, indent=4), encoding="utf-8")
            print(code, "ok", flush=True)


if __name__ == "__main__":
    main()
