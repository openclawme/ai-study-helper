#!/usr/bin/env python3
"""Generate per-locale subject catalogs and export/PDF label metadata.

Adds two metadata blocks to every locale JSON (including zh-CN + en-US):
  "subjects": {"catalog": [...canonical keys...], "labels": {key: localized label}}
  "export":   {english_export_key: localized label}
Source of truth for export labels is `_EXPORT_LABELS_EN` / `_EXPORT_LABELS_ZH`
in main.py. Run after ops/translate_locales.py.
"""
import ast
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from openai import OpenAI

ROOT = Path(__file__).resolve().parents[1]
LOCALES = ROOT / "static" / "i18n" / "locales"
MAIN = ROOT / "main.py"
CACHE = Path(os.environ.get("GCL_LOCALE_CACHE", "/home/admin/boardtool/locale_cache"))
CACHE.mkdir(parents=True, exist_ok=True)

TARGETS = {
    "zh-TW": "Traditional Chinese (Taiwan)",
    "es": "Spanish", "pt": "Portuguese", "fr": "French", "de": "German",
    "it": "Italian", "nl": "Dutch", "pl": "Polish", "ru": "Russian",
    "tr": "Turkish", "ar": "Arabic", "hi": "Hindi", "id": "Indonesian",
    "ms": "Malay", "ja": "Japanese", "ko": "Korean", "th": "Thai",
    "vi": "Vietnamese",
}

# canonical internal keys -> English subject names used for translation
INTL_SUBJECTS = {
    "数学": "Mathematics",
    "英语": "English",
    "物理": "Physics",
    "化学": "Chemistry",
    "生物": "Biology",
    "历史": "History",
    "地理": "Geography",
    "信息技术": "Computer Science",
}
ZH_CN_SUBJECTS = {
    "语文": "语文", "数学": "数学", "英语": "英语", "物理": "物理",
    "化学": "化学", "历史": "历史", "道法": "道法",
}
ZH_TW_SUBJECTS = {
    "语文": "國文", "数学": "數學", "英语": "英文", "物理": "物理",
    "化学": "化學", "生物": "生物", "历史": "歷史", "地理": "地理",
    "道法": "公民與社會",
}

client = OpenAI(api_key=os.environ.get("DEEPSEEK_API_KEY", ""),
                base_url="https://api.deepseek.com", timeout=90)
MODEL = os.environ.get("GCL_TRANSLATE_MODEL", "deepseek-chat")


def extract_export_labels():
    tree = ast.parse(MAIN.read_text(encoding="utf-8"))
    found = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            t = node.targets[0]
            if isinstance(t, ast.Name) and t.id in ("_EXPORT_LABELS_EN", "_EXPORT_LABELS_ZH"):
                found[t.id] = ast.literal_eval(node.value)
    if set(found) != {"_EXPORT_LABELS_EN", "_EXPORT_LABELS_ZH"}:
        raise SystemExit("could not locate export labels in main.py")
    return found["_EXPORT_LABELS_EN"], found["_EXPORT_LABELS_ZH"]


def call_translate(values, lang_name):
    payload = {str(i): str(v) for i, v in enumerate(values)}
    sys_prompt = (
        f"You translate concise student-facing study app labels into {lang_name}. "
        "Use natural terminology used in local schools for school subjects and worksheet/PDF sections. "
        "Return ONLY a JSON object with the exact same numeric keys and translated string values. "
        "Preserve placeholders like {1}, {name}, punctuation structure, [brackets], and technical tokens. "
        "Do not translate the brand name 'My AI Error Notebook'. Do not add or remove keys."
    )
    r = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "system", "content": sys_prompt},
                  {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
        temperature=0.1, max_tokens=4096, response_format={"type": "json_object"},
    )
    txt = (r.choices[0].message.content or "").strip()
    if txt.startswith("```"):
        txt = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", txt)
        txt = re.sub(r"\s*```$", "", txt)
    data = json.loads(txt)
    out = []
    for i in range(len(values)):
        val = data.get(str(i))
        if not isinstance(val, str) or not val.strip():
            raise ValueError(f"missing translation #{i}")
        out.append(val)
    return out


def cached_translate(code, lang_name, items):
    """items: ordered dict-like list of (key, source_text) -> ordered dict results."""
    cpath = CACHE / f"meta_{code}.json"
    cached = None
    if cpath.exists():
        try:
            cached = json.loads(cpath.read_text(encoding="utf-8"))
        except Exception:
            cached = None
    if isinstance(cached, dict) and all(k in cached for k, _ in items):
        return cached
    values = [v for _, v in items]
    last = ""
    for attempt in range(4):
        try:
            vals = call_translate(values, lang_name)
            out = {k: v for (k, _), v in zip(items, vals)}
            cpath.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
            return out
        except Exception as e:
            last = f"{type(e).__name__}: {e}"
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"translate meta {code} failed: {last}")


def build_one(code, en_labels, zh_labels):
    items = []
    if code == "zh-TW":
        # Source for zh-TW metadata is English, so it also matches the PDF/export UI.
        items += [("subject:" + k, INTL_SUBJECTS[k]) for k in INTL_SUBJECTS]
        items += [("export:" + k, en_labels[k]) for k in en_labels]
        tr = cached_translate(code, TARGETS[code], items)
        labels = {k: tr["subject:" + k] for k in INTL_SUBJECTS}
        # Taiwan curriculum uses these terms for the Chinese-language subjects.
        labels.update({k: v for k, v in ZH_TW_SUBJECTS.items() if k in ("语文", "道法")})
        subjects = {
            "catalog": ["语文", "数学", "英语", "物理", "化学", "生物", "历史", "地理", "道法"],
            "labels": {**{k: labels[k] for k in ("语文", "数学", "英语", "物理", "化学", "生物", "历史", "地理", "道法")}},
        }
        export = {k: tr["export:" + k] for k in en_labels}
    else:
        items = [("subject:" + k, INTL_SUBJECTS[k]) for k in INTL_SUBJECTS]
        items += [("export:" + k, en_labels[k]) for k in en_labels]
        tr = cached_translate(code, TARGETS[code], items)
        subjects = {
            "catalog": list(INTL_SUBJECTS.keys()),
            "labels": {k: tr["subject:" + k] for k in INTL_SUBJECTS},
        }
        export = {k: tr["export:" + k] for k in en_labels}
    return subjects, export


def main():
    en_labels, zh_labels = extract_export_labels()
    # source locales
    with open(LOCALES / "en-US.json", encoding="utf-8") as f:
        en = json.load(f)
    en["subjects"] = {"catalog": list(INTL_SUBJECTS.keys()), "labels": dict(INTL_SUBJECTS)}
    en["export"] = dict(en_labels)
    (LOCALES / "en-US.json").write_text(json.dumps(en, ensure_ascii=False, indent=4), encoding="utf-8")

    with open(LOCALES / "zh-CN.json", encoding="utf-8") as f:
        zh = json.load(f)
    zh["subjects"] = {"catalog": list(ZH_CN_SUBJECTS.keys()), "labels": dict(ZH_CN_SUBJECTS)}
    zh["export"] = dict(zh_labels)
    (LOCALES / "zh-CN.json").write_text(json.dumps(zh, ensure_ascii=False, indent=4), encoding="utf-8")

    errors = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = {pool.submit(build_one, c, en_labels, zh_labels): c for c in TARGETS}
        for fut in as_completed(futs):
            code = futs[fut]
            try:
                subjects, export = fut.result()
                path = LOCALES / f"{code}.json"
                data = json.loads(path.read_text(encoding="utf-8"))
                data["subjects"] = subjects
                data["export"] = export
                path.write_text(json.dumps(data, ensure_ascii=False, indent=4), encoding="utf-8")
                print(f"[{code}] subjects={len(subjects['labels'])} export={len(export)}", flush=True)
            except Exception as e:
                errors.append((code, str(e)))
                print(f"[{code}] ERROR {e}", flush=True)
    if errors:
        raise SystemExit(f"failed: {errors}")


if __name__ == "__main__":
    main()
