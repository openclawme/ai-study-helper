#!/usr/bin/env python3
"""Split Store Edge-version patterns so parentheses spacing is natural when no version is present."""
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
OLD = [
    r"^当前 Store 版没有拿到 Microsoft Store 支付接口(（当前 Edge (.*?)）)?。请把 Microsoft Edge 更新到 (\d+) 或更高版本，然后完全退出并重新打开本应用再试。$",
    r"^当前 Store 版无法连接 Microsoft Store 支付服务(（当前 Edge (.*?)）)?：请确认 Edge 已更新到 (\d+)\+，并从 Microsoft Store 重新打开本应用。$",
]
NEW = [
    (r"^当前 Store 版没有拿到 Microsoft Store 支付接口（当前 Edge (.*?)）。请把 Microsoft Edge 更新到 (\d+) 或更高版本，然后完全退出并重新打开本应用再试。$",
     "This Store version could not access the Microsoft Store payment API (Current Edge {1}). Please update Microsoft Edge to version {2} or newer, then fully quit and reopen this app."),
    (r"^当前 Store 版没有拿到 Microsoft Store 支付接口。请把 Microsoft Edge 更新到 (\d+) 或更高版本，然后完全退出并重新打开本应用再试。$",
     "This Store version could not access the Microsoft Store payment API. Please update Microsoft Edge to version {1} or newer, then fully quit and reopen this app."),
    (r"^当前 Store 版无法连接 Microsoft Store 支付服务（当前 Edge (.*?)）：请确认 Edge 已更新到 (\d+)\+，并从 Microsoft Store 重新打开本应用。$",
     "This Store version could not connect to the Microsoft Store payment service (Current Edge {1}): please make sure Edge is updated to {2}+ and reopen this app from Microsoft Store."),
    (r"^当前 Store 版无法连接 Microsoft Store 支付服务：请确认 Edge 已更新到 (\d+)\+，并从 Microsoft Store 重新打开本应用。$",
     "This Store version could not connect to the Microsoft Store payment service: please make sure Edge is updated to {1}+ and reopen this app from Microsoft Store."),
]
PH = re.compile(r"\{[0-9]+\}")
client = OpenAI(api_key=os.environ.get("DEEPSEEK_API_KEY", ""), base_url="https://api.deepseek.com", timeout=90)


def translate(code, name):
    cp = CACHE / f"store_edge_fix_{code}.json"
    if cp.exists():
        try:
            d = json.loads(cp.read_text())
            if all(isinstance(d.get(str(i)), str) and d[str(i)].strip() for i in range(len(NEW))):
                return d
        except Exception:
            pass
    payload = {str(i): to for i, (_, to) in enumerate(NEW)}
    sysp = (f"Translate these concise app payment error messages into {name}. "
            "Keep placeholders {1} and {2} exactly as-is (do not swap them), keep product names like Microsoft Store / Microsoft Edge unchanged, "
            "and preserve punctuation structure. Return ONLY a JSON object with numeric keys 0..3 and translated strings.")
    last = ""
    for attempt in range(4):
        try:
            r = client.chat.completions.create(
                model="deepseek-chat",
                messages=[{"role": "system", "content": sysp}, {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
                temperature=0.1, max_tokens=2048, response_format={"type": "json_object"})
            txt = r.choices[0].message.content.strip()
            if txt.startswith("```"):
                txt = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", txt)
                txt = re.sub(r"\s*```$", "", txt)
            d = json.loads(txt)
            ok = all(isinstance(d.get(str(i)), str) and d[str(i)].strip() for i in range(len(NEW)))
            if ok:
                for i, (_, to) in enumerate(NEW):
                    if sorted(PH.findall(to)) != sorted(PH.findall(d[str(i)])):
                        ok = False
                if ok:
                    cp.write_text(json.dumps(d, ensure_ascii=False))
                    return d
            last = "shape/placeholder mismatch"
        except Exception as e:
            last = f"{type(e).__name__}: {e}"
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"translate store edge {code}: {last}")


def apply_locale(code, translations):
    p = LOC / f"{code}.json"
    data = json.loads(p.read_text())
    pats = [x for x in data.get("patterns", []) if x.get("re") not in OLD and x.get("re") not in {rx for rx, _ in NEW}]
    for i, (rx, _) in enumerate(NEW):
        pats.append({"re": rx, "to": translations[str(i)]})
    data["patterns"] = pats
    p.write_text(json.dumps(data, ensure_ascii=False, indent=4), encoding="utf-8")


def main():
    en = {str(i): to for i, (_, to) in enumerate(NEW)}
    apply_locale("en-US", en)
    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = {pool.submit(translate, c, n): c for c, n in TARGETS.items()}
        for fut in as_completed(futs):
            code = futs[fut]
            apply_locale(code, fut.result())
            print(code, "ok", flush=True)


if __name__ == "__main__":
    main()
