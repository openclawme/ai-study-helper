#!/usr/bin/env python3
"""Fill keys/patterns that exist in en-US.json but are missing from target locales.

Translations are cached under /home/admin/boardtool/locale_cache/fill_20270101_<locale>.json.
"""
import json, os, re, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from openai import OpenAI

ROOT = Path(__file__).resolve().parents[1]
LOC = ROOT / "static" / "i18n" / "locales"
CACHE = Path(os.environ.get("GCL_LOCALE_CACHE", "/home/admin/boardtool/locale_cache"))
CACHE.mkdir(parents=True, exist_ok=True)
TARGETS = {
    "zh-TW": "Traditional Chinese (Taiwan)", "es": "Spanish", "pt": "Portuguese (Brazil)",
    "fr": "French", "de": "German", "it": "Italian", "nl": "Dutch", "pl": "Polish",
    "ru": "Russian", "tr": "Turkish", "ar": "Arabic", "hi": "Hindi", "id": "Indonesian",
    "ms": "Malay", "ja": "Japanese", "ko": "Korean", "th": "Thai", "vi": "Vietnamese",
}
PH_RE = re.compile(r"\{[0-9A-Za-z_][^}]*\}|<[^>]+>|%[sd]")
client = OpenAI(api_key=os.environ.get("DEEPSEEK_API_KEY", ""),
                base_url="https://api.deepseek.com", timeout=90)
MODEL = os.environ.get("GCL_TRANSLATE_MODEL", "deepseek-chat")


def ph_sig(s):
    return sorted(PH_RE.findall(str(s)))


def parse_obj(txt):
    txt = str(txt or "").strip()
    if txt.startswith("```"):
        txt = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", txt)
        txt = re.sub(r"\s*```$", "", txt)
    return json.loads(txt)


def translate_one(code, name, items):
    """items: list of {id, en, kind}; returns dict id->translation."""
    cp = CACHE / f"fill_20270101_{code}.json"
    if cp.exists():
        try:
            d = json.loads(cp.read_text(encoding="utf-8"))
            if all(isinstance(d.get(x["id"]), str) and d[x["id"]].strip() for x in items):
                return d
        except Exception:
            pass
    payload = {x["id"]: x["en"] for x in items}
    sysp = (
        f"You translate concise student/parent-facing app UI strings into {name}. "
        "Return ONLY a JSON object with the exact same keys and translated values. "
        "Keep placeholders like {1}, {2}, {name}, HTML tags, newlines, arrows and technical tokens "
        "(My AI Error Notebook, Microsoft Store, Windows, PDF, Word, AI, Pro, Pro Max) intact. "
        "Keep the key name unchanged and do not add or remove keys. "
        "For arrays-ish labels, translate naturally and concisely."
    )
    last = ""
    for attempt in range(4):
        try:
            r = client.chat.completions.create(
                model=MODEL,
                messages=[{"role": "system", "content": sysp},
                          {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
                temperature=0.1, max_tokens=4096, response_format={"type": "json_object"},
            )
            d = parse_obj(r.choices[0].message.content)
            out = {}
            for x in items:
                v = d.get(x["id"])
                if not isinstance(v, str) or not v.strip():
                    raise ValueError("missing " + x["id"])
                if ph_sig(v) != ph_sig(x["en"]):
                    raise ValueError("placeholder mismatch " + x["id"])
                out[x["id"]] = v
            cp.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
            return out
        except Exception as e:
            last = f"{type(e).__name__}: {e}"
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"translate {code} failed: {last}")


def main():
    en = json.loads((LOC / "en-US.json").read_text(encoding="utf-8"))
    en_msgs = en.get("messages") or {}
    en_pats = en.get("patterns") or []
    en_pat_by_re = {p["re"]: p for p in en_pats}

    # Determine missing items from a representative non-English locale.
    proto = json.loads((LOC / "es.json").read_text(encoding="utf-8"))
    proto_msgs = proto.get("messages") or {}
    proto_pat_res = {p["re"] for p in (proto.get("patterns") or [])}
    miss_msgs = [k for k in en_msgs if k not in proto_msgs]
    miss_pats = [p for p in en_pats if p["re"] not in proto_pat_res]
    print(f"to fill: {len(miss_msgs)} messages, {len(miss_pats)} patterns", flush=True)

    # Build the canonical item list from en-US.
    items = []
    for i, k in enumerate(miss_msgs):
        items.append({"id": f"m{i}", "en": en_msgs[k], "kind": "message", "source": k})
    for i, p in enumerate(miss_pats):
        items.append({"id": f"p{i}", "en": p.get("to", ""), "kind": "pattern", "re": p["re"]})

    def work(code, name):
        target = json.loads((LOC / f"{code}.json").read_text(encoding="utf-8"))
        t_msgs = target.setdefault("messages", {})
        t_pats = target.setdefault("patterns", [])
        have_res = {p.get("re") for p in t_pats}
        todo_msgs = [k for k in en_msgs if k not in t_msgs or not isinstance(t_msgs.get(k), str) or not t_msgs.get(k).strip()]
        todo_pats = [p for p in en_pats if p["re"] not in have_res]
        if not todo_msgs and not todo_pats:
            print(f"[{code}] nothing to do", flush=True)
            return code, 0, 0
        req = []
        for i, k in enumerate(todo_msgs):
            req.append({"id": f"m{i}", "en": en_msgs[k], "kind": "message", "source": k})
        for i, p in enumerate(todo_pats):
            req.append({"id": f"p{i}", "en": p.get("to", ""), "kind": "pattern", "re": p["re"]})
        tr = translate_one(code, name, req)
        for i, k in enumerate(todo_msgs):
            t_msgs[k] = tr[f"m{i}"]
        for i, p in enumerate(todo_pats):
            np = dict(p)
            np["to"] = tr[f"p{i}"]
            t_pats.append(np)
        (LOC / f"{code}.json").write_text(json.dumps(target, ensure_ascii=False, indent=4) + "\n", encoding="utf-8")
        print(f"[{code}] filled {len(todo_msgs)} msgs, {len(todo_pats)} patterns", flush=True)
        return code, len(todo_msgs), len(todo_pats)

    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = {pool.submit(work, c, n): c for c, n in TARGETS.items()}
        for fut in as_completed(futs):
            code = futs[fut]
            try:
                fut.result()
            except Exception as e:
                print("FAILED", code, e, flush=True)
                raise


if __name__ == "__main__":
    main()
