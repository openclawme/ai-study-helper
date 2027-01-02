#!/usr/bin/env python3
"""Tests for generated I18N glossary + 20-language native spot-check checklist."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ops"))
import generate_i18n_glossary as gen  # noqa: E402

checks = 0


def check(name, cond, detail=None):
    global checks
    if not cond:
        raise AssertionError(f"{name}: {detail}")
    checks += 1
    print("ok", name)


report_path = ROOT / "I18N_GLOSSARY.md"
check("glossary file exists", report_path.is_file())
text = report_path.read_text(encoding="utf-8")
fresh = gen.generate()
check("glossary in sync with locale files", text == fresh,
      {"file_lines": len(text.splitlines()), "fresh_lines": len(fresh.splitlines())})

loc_files = sorted(p.stem for p in (ROOT / "static" / "i18n" / "locales").glob("*.json"))
codes = [c for c, _ in gen.LOCALES]
check("20 locales declared and match locale files",
      len(codes) == 20 and len(set(codes)) == 20 and sorted(codes) == loc_files, codes)
data = gen.load_locales()
check("brand policy documented",
      "我的AI错题本" in text and "My AI Error Notebook" in text
      and "AI Error Notebook" in text and "品牌名策略" in text)
for code, name in gen.LOCALES:
    manifest = data[code].get("manifest") or {}
    row = f"| `{code}` | {name} | {gen.cell(manifest.get('name', ''))} | {gen.cell(manifest.get('short_name', ''))} |"
    check(f"brand row for {code}", row in text and manifest.get("name"), row)

for term in gen.TERMS_A + gen.TERMS_B:
    check(f"term header present: {term}", f"| {term} " in text or text.count(term) > 0)
# every locale has a row in both term tables and checklist
for code, _name in gen.LOCALES:
    code_rows = len(re.findall(r"^\| `" + re.escape(code) + r"` \|", text, flags=re.M))
    check(f"locale rows present for {code}", code_rows >= 4, code_rows)
pending_rows = len(re.findall(r"^\| `[^`]+` \|.*☐ 待母语者抽检", text, flags=re.M))
check("native checklist has 20 pending rows", pending_rows == 20, pending_rows)
check("RTL checklist notes Arabic + screenshot test",
      "RTL 截图" in text and "tests/rtl_ui_test.js" in text and "`ar`" in text)

# Every core term value is present in the glossary table, non-empty, and no CJK leaks.
cjk_leaks = []
for code, _name in gen.LOCALES:
    for term in gen.TERMS_A + gen.TERMS_B:
        val = gen.term_value(data[code], code, term)
        if not val.strip():
            raise AssertionError(f"empty term {term} for {code}")
        escaped = gen.cell(val)
        if escaped not in text:
            raise AssertionError(f"term value missing from glossary: {code}/{term}={val!r}")
        if code not in ("zh-CN", "zh-TW", "ja") and re.search(r"[一-鿿]", val):
            cjk_leaks.append((code, term, val))
check("core term translations non-empty and present in glossary", True)
check("no CJK leaks in core terms outside zh/ja", not cjk_leaks, cjk_leaks[:5])
check("writing rules cover placeholders/LaTeX/RTL/Intl",
      "占位符" in text and "LaTeX" in text and "逻辑属性" in text and "Intl" in text)
check("maintenance workflow documented",
      "generate_i18n_glossary.py" in text and "run_gates.sh" in text)

print(f"PASS i18n glossary test ({checks} checks)")
