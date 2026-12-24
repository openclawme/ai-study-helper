#!/usr/bin/env python3
"""Generate the 18 non-source UI locale dictionaries from en-US.json via DeepSeek.

Usage:
  python3 ops/translate_locales.py                 # all target locales
  python3 ops/translate_locales.py --langs ja es   # selected locales
  python3 ops/translate_locales.py --merge-only    # validate/merge offline/manifest only

The en-US file remains the canonical English fallback. Missing translations
fall back to en-US at runtime in both the browser and the backend.
"""
import argparse
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from openai import OpenAI

ROOT = Path(__file__).resolve().parents[1]
LOCALES = ROOT / "static" / "i18n" / "locales"
EN_PATH = LOCALES / "en-US.json"
CACHE = Path(os.environ.get("GCL_LOCALE_CACHE", "/home/admin/boardtool/locale_cache"))
CACHE.mkdir(parents=True, exist_ok=True)

TARGETS = {
    "zh-TW": "Traditional Chinese (Taiwan)",
    "es": "Spanish",
    "pt": "Portuguese",
    "fr": "French",
    "de": "German",
    "it": "Italian",
    "nl": "Dutch",
    "pl": "Polish",
    "ru": "Russian",
    "tr": "Turkish",
    "ar": "Arabic",
    "hi": "Hindi",
    "id": "Indonesian",
    "ms": "Malay",
    "ja": "Japanese",
    "ko": "Korean",
    "th": "Thai",
    "vi": "Vietnamese",
}

EXTRA_EN = {
    "description": "Snap mistakes and model questions, get step-by-step AI coaching, review on schedule, and export clean worksheets.",
    "offline_title": "You are offline",
    "offline_desc": "Reconnect and refresh to continue. Your questions, photos and chats are safely stored on the server.",
    "offline_retry": "Reconnect",
    "offline_home": "Back to home",
    "offline_doc_title": "Offline · My AI Error Notebook",
}

PH_RE = re.compile(r"\{[0-9A-Za-z_][^}]*\}|<[^>]+>|%[sd]")

client = OpenAI(api_key=os.environ.get("DEEPSEEK_API_KEY", ""),
                base_url="https://api.deepseek.com", timeout=90)
MODEL = os.environ.get("GCL_TRANSLATE_MODEL", "deepseek-chat")


def ph_sig(s):
    return sorted(PH_RE.findall(str(s)))


def parse_json_obj(txt):
    txt = str(txt or "").strip()
    if txt.startswith("```"):
        txt = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", txt)
        txt = re.sub(r"\s*```$", "", txt)
    return json.loads(txt)


def call_translate(values, lang_name, kind="ui"):
    """values: list[str] -> list[str] same length."""
    ids = [str(i) for i in range(len(values))]
    payload = {str(i): str(v) for i, v in enumerate(values)}
    sys_prompt = (
        f"You translate software UI strings into {lang_name}. "
        "Translate natural, concise app wording for students and parents. "
        "Return ONLY a JSON object with the exact same numeric keys and translated string values. "
        "Preserve every placeholder like {1}, {name}, HTML tags like <br> or <kbd>, newlines, "
        "markdown markers, URLs, emoji, and technical tokens such as My AI Error Notebook, Microsoft Store, "
        "Pro, Pro Max, Microsoft, DeepSeek, DEEPSEEK_API_KEY, JPG/PNG, PDF, ZIP, OCR, AI, HTTP. "
        "Do not add or remove keys, and do not translate the numeric keys."
    )
    user = json.dumps(payload, ensure_ascii=False)
    r = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "system", "content": sys_prompt},
                  {"role": "user", "content": user}],
        temperature=0.1, max_tokens=8192,
        response_format={"type": "json_object"},
    )
    data = parse_json_obj(r.choices[0].message.content)
    out = []
    for i, src in enumerate(values):
        val = data.get(str(i))
        if not isinstance(val, str):
            raise ValueError(f"missing key {i}")
        out.append(val)
    return out


def translate_values(values, lang_name, cache_key):
    """Translate list with caching, validation, retries and split fallback."""
    cpath = CACHE / f"{cache_key}.json"
    if cpath.exists():
        try:
            cached = json.loads(cpath.read_text(encoding="utf-8"))
            if isinstance(cached, list) and len(cached) == len(values) and all(isinstance(x, str) for x in cached):
                return cached
        except Exception:
            pass
    if not values:
        return []
    CHUNK = 70
    results = [None] * len(values)
    for start in range(0, len(values), CHUNK):
        batch = values[start:start + CHUNK]
        tr = translate_chunk(batch, lang_name, cache_key, start)
        results[start:start + len(batch)] = tr
    cpath.write_text(json.dumps(results, ensure_ascii=False), encoding="utf-8")
    return results


def translate_chunk(batch, lang_name, cache_key, start_offset, depth=0):
    last_err = ""
    for attempt in range(3):
        try:
            out = call_translate(batch, lang_name)
            bad = []
            for i, (src, dst) in enumerate(zip(batch, out)):
                if ph_sig(src) != ph_sig(dst):
                    bad.append(i)
            if not bad:
                print(f"    [{cache_key}] chunk {start_offset} ({len(batch)}) ok", flush=True)
                return out
            last_err = f"placeholder mismatch at {bad[:5]}"
        except Exception as e:
            last_err = f"{type(e).__name__}: {str(e)[:160]}"
        time.sleep(1.2 * (attempt + 1))
    if len(batch) > 1 and depth < 2:
        mid = len(batch) // 2
        print(f"    [{cache_key}] split {start_offset} after {last_err}", flush=True)
        return (translate_chunk(batch[:mid], lang_name, cache_key, start_offset, depth + 1)
                + translate_chunk(batch[mid:], lang_name, cache_key, start_offset + mid, depth + 1))
    raise RuntimeError(f"translation failed [{cache_key} @{start_offset}]: {last_err}")


def build_locale(code, en):
    lang_name = TARGETS[code]
    msgs = en["messages"]
    pats = en.get("patterns") or []
    keys = list(msgs.keys())
    print(f"[{code}] messages={len(keys)} patterns={len(pats)}", flush=True)
    mvals = translate_values([msgs[k] for k in keys], lang_name, f"{code}_messages")
    # patterns: translate `to` templates only, keep regex keys untouched
    pvals = translate_values([p.get("to", "") for p in pats], lang_name, f"{code}_patterns")
    extra_keys = list(EXTRA_EN.keys())
    evals = translate_values([EXTRA_EN[k] for k in extra_keys], lang_name, f"{code}_extra")
    extra = dict(zip(extra_keys, evals))
    out = {
        "messages": {k: v for k, v in zip(keys, mvals)},
        "patterns": [{"re": p.get("re", ""), "to": v} for p, v in zip(pats, pvals)],
    }
    if code == "zh-TW":
        manifest = {
            "name": "我的AI錯題本",
            "short_name": "AI錯題本",
            "description": extra["description"],
        }
        offline = {
            "title": "暫時離線",
            "desc": extra["offline_desc"],
            "retry": "重新連線",
            "home": "返回首頁",
            "doc_title": "暫時離線 · 我的AI錯題本",
        }
    else:
        manifest = {
            "name": "My AI Error Notebook",
            "short_name": "AI Error Notebook",
            "description": extra["description"],
        }
        offline = {
            "title": extra["offline_title"],
            "desc": extra["offline_desc"],
            "retry": extra["offline_retry"],
            "home": extra["offline_home"],
            "doc_title": extra["offline_doc_title"],
        }
    out["manifest"] = manifest
    out["offline"] = offline
    # Preserve subject catalogs + export/PDF labels generated by ops/translate_meta.py.
    existing = LOCALES / f"{code}.json"
    if existing.exists():
        try:
            prev = json.loads(existing.read_text(encoding="utf-8"))
            for meta_key in ("subjects", "export"):
                if meta_key in prev:
                    out[meta_key] = prev[meta_key]
            if isinstance(prev.get("manifest"), dict):
                for mk in ("shortcut_name", "shortcut_short_name", "screenshot_home", "screenshot_detail"):
                    if prev["manifest"].get(mk):
                        out["manifest"][mk] = prev["manifest"][mk]
        except Exception:
            pass
    return out


def validate_locale(code, data, en):
    errs = []
    if "subjects" not in data or "export" not in data:
        errs.append("missing subjects/export metadata (run ops/translate_meta.py)")
    for k in en["messages"]:
        if k not in data.get("messages", {}):
            errs.append("missing msg " + k[:40])
        elif not str(data["messages"][k]).strip():
            errs.append("empty msg " + k[:40])
    if len(data.get("patterns") or []) != len(en.get("patterns") or []):
        errs.append("pattern count mismatch")
    for i, p in enumerate(en.get("patterns") or []):
        q = (data.get("patterns") or [{}])[i]
        if p.get("re") != q.get("re"):
            errs.append(f"pattern re mismatch #{i}")
        if ph_sig(p.get("to", "")) != ph_sig(q.get("to", "")):
            errs.append(f"pattern placeholder mismatch #{i}")
            break
    return errs[:20]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--langs", nargs="*", default=[])
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--merge-only", action="store_true")
    args = ap.parse_args()
    en = json.loads(EN_PATH.read_text(encoding="utf-8"))
    # ensure en-US has manifest/offline metadata for server/browser reference
    changed = False
    if "manifest" not in en:
        en["manifest"] = {
            "name": "My AI Error Notebook",
            "short_name": "AI Error Notebook",
            "description": EXTRA_EN["description"],
        }
        changed = True
    if "offline" not in en:
        en["offline"] = {
            "title": EXTRA_EN["offline_title"], "desc": EXTRA_EN["offline_desc"],
            "retry": EXTRA_EN["offline_retry"], "home": EXTRA_EN["offline_home"],
            "doc_title": EXTRA_EN["offline_doc_title"],
        }
        changed = True
    if changed:
        EN_PATH.write_text(json.dumps(en, ensure_ascii=False, indent=4), encoding="utf-8")
    targets = args.langs or list(TARGETS.keys())
    if args.merge_only:
        # validate existing files without calling API
        for code in targets:
            path = LOCALES / f"{code}.json"
            if path.exists():
                data = json.loads(path.read_text(encoding="utf-8"))
                errs = validate_locale(code, data, en)
                print(code, "OK" if not errs else errs)
        return
    errors = []
    with ThreadPoolExecutor(max_workers=max(1, min(args.workers, len(targets)))) as pool:
        futs = {pool.submit(build_locale, c, en): c for c in targets}
        for fut in as_completed(futs):
            code = futs[fut]
            try:
                data = fut.result()
                errs = validate_locale(code, data, en)
                if errs:
                    print(f"[{code}] VALIDATION ERRORS: {errs}", flush=True)
                    errors.append((code, errs))
                    continue
                (LOCALES / f"{code}.json").write_text(
                    json.dumps(data, ensure_ascii=False, indent=4), encoding="utf-8")
                print(f"[{code}] wrote {LOCALES / (code + '.json')}", flush=True)
            except Exception as e:
                print(f"[{code}] FAILED: {type(e).__name__}: {e}", flush=True)
                errors.append((code, str(e)))
    if errors:
        print("ERRORS:", errors, flush=True)
        raise SystemExit(1)
    print("ALL LOCALES DONE", flush=True)


if __name__ == "__main__":
    main()
