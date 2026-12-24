#!/usr/bin/env python3
"""Add mistake-source and AI-status strings/patterns to all locales."""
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
MSG_EN = {"来自": "From", "照片": "Photo"}
PAT_EN = [
    (r"^《(.*)》第 (\d+) 页$", "“{1}”, page {2}"),
    (r"^《(.*)》$", "“{1}”"),
    (r"^error:模型返回内容为空或不是合法 json（官方已知偶发问题）$",
     "error: the model returned empty content or invalid JSON (a known occasional issue)"),
    (r"^error:推理占满 token 预算被截断（finish_reason=length，reasoning_tokens=(.*)，上限 (\d+)）$",
     "error: reasoning used up the token budget and was truncated (finish_reason=length, reasoning_tokens={1}, limit {2})"),
]
PH = re.compile(r"\{[0-9]+\}")
client = OpenAI(api_key=os.environ.get("DEEPSEEK_API_KEY", ""), base_url="https://api.deepseek.com", timeout=60)


def tr(code, name):
    cp = CACHE / f"extra_ui_fix8_{code}.json"
    if cp.exists():
        try:
            d = json.loads(cp.read_text())
            if all(k in d["messages"] for k in MSG_EN) and len(d["patterns"]) == len(PAT_EN):
                return d
        except Exception:
            pass
    payload = {"messages": MSG_EN, "patterns": {str(i): to for i, (_, to) in enumerate(PAT_EN)}}
    sysp = (f"Translate these concise student-facing UI/system messages into {name}. Keep placeholders like {{1}}, {{2}} unchanged. "
            "Keep technical tokens like error:, json, finish_reason=length, reasoning_tokens unchanged. "
            "Return ONLY a JSON object with keys messages (exact same Chinese keys -> translated strings) and patterns "
            "(numeric keys 0..3 -> translated strings). Do not add or remove keys.")
    for attempt in range(4):
        try:
            r = client.chat.completions.create(
                model="deepseek-chat",
                messages=[{"role": "system", "content": sysp}, {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
                temperature=0.1, max_tokens=2048, response_format={"type": "json_object"})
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
    raise RuntimeError(f"translate fix8 {code} failed")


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
