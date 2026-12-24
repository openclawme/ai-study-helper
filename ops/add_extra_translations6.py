#!/usr/bin/env python3
"""Add standalone '请以原图为准。' UI message to all locales."""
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
KEY = "请以原图为准。"
EN = "Please use the original image as the reference."
client = OpenAI(api_key=os.environ.get("DEEPSEEK_API_KEY", ""), base_url="https://api.deepseek.com", timeout=60)


def tr(code, name):
    cp = CACHE / f"extra_ui_fix6_{code}.json"
    if cp.exists():
        try:
            v = json.loads(cp.read_text()).get(KEY)
            if isinstance(v, str) and v.strip():
                return v
        except Exception:
            pass
    sysp = (f"Translate this short standalone student-facing UI hint into {name}. "
            "Return ONLY a JSON object with one numeric key \"0\" containing the translated string.")
    for attempt in range(4):
        try:
            r = client.chat.completions.create(
                model="deepseek-chat",
                messages=[{"role": "system", "content": sysp},
                          {"role": "user", "content": json.dumps({"0": EN}, ensure_ascii=False)}],
                temperature=0.1, max_tokens=300, response_format={"type": "json_object"})
            txt = (r.choices[0].message.content or "").strip()
            if txt.startswith("```"):
                txt = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", txt)
                txt = re.sub(r"\s*```$", "", txt)
            v = json.loads(txt).get("0")
            if isinstance(v, str) and v.strip():
                cp.write_text(json.dumps({KEY: v}, ensure_ascii=False))
                return v
        except Exception as e:
            time.sleep(1.2 * (attempt + 1))
    raise RuntimeError(f"translate fix6 {code} failed")


def main():
    en_p = LOC / "en-US.json"
    en = json.loads(en_p.read_text())
    en.setdefault("messages", {})[KEY] = EN
    en_p.write_text(json.dumps(en, ensure_ascii=False, indent=4), encoding="utf-8")
    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = {pool.submit(tr, c, n): c for c, n in TARGETS.items()}
        for fut in as_completed(futs):
            code = futs[fut]
            v = fut.result()
            p = LOC / f"{code}.json"
            d = json.loads(p.read_text())
            d.setdefault("messages", {})[KEY] = v
            p.write_text(json.dumps(d, ensure_ascii=False, indent=4), encoding="utf-8")
            print(code, "ok", flush=True)


if __name__ == "__main__":
    main()
