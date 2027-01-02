#!/usr/bin/env python3
"""Validate G1-1 Store optimization plan document structure and safety gates."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "reports" / "STORE_OPTIMIZATION_PLAN_2027-01-03.md"
checks = 0


def check(name, cond, detail=None):
    global checks
    if not cond:
        raise AssertionError(f"{name}: {detail}")
    checks += 1
    print("ok", name)


check("plan exists", DOC.is_file())
text = DOC.read_text(encoding="utf-8")
check("plan is substantive", len(text) > 4000 and len(text.splitlines()) > 80, len(text))
sections = ["支持网址", "FAQ", "WebView2", "ARM64", "Listing", "验收标准"]
for s in sections:
    check(f"section/term present: {s}", s in text, s)
check("support URL proposal present", "https://goodgoodstudy.cc/support" in text
      and "SupportUris" in text and "/support/en" in text)
import re
faq_rows = len(re.findall(r"^\| \d+ \|", text, flags=re.M))
check("FAQ draft has >= 8 Q&A rows", faq_rows >= 8 and text.count("| ") > 60
      and "需要注册才能用吗" in text and "先体验" in text
      and "WebView2 Runtime" in text and "退款" in text)
check("WebView2 assessment includes preflight and download link",
      "GetAvailableBrowserVersionString" in text
      and "developer.microsoft.com/microsoft-edge/webview2" in text
      and "Evergreen Bootstrapper" in text and "固定版本" in text)
check("ARM64 assessment includes build identifiers and validation",
      "win-arm64" in text and "ARM64" in text and "ProcessorArchitecture" in text
      and "x64" in text and "验证矩阵" in text)
check("listing optimization covers 20 languages, keywords, screenshots, release notes",
      "20 语言" in text and "关键词" in text and "截图" in text
      and "releaseNotes" in text and "评分引导" in text)
check("confirmation gate explicit (no auto submit)",
      "只准备方案，不提交 Store" in text and "必须" in text
      and "用户明确确认" in text)
check("no automatic publish instruction",
      "立即提交 Store" not in text and "自动提交" not in text.replace("不包含任何自动提交", ""))
check("references current repo files",
      "ops/store_listings_20.json" in text and "winapp/MyAIErrorNotebook/" in text
      and "ops/prepare_store_submission.py" in text and "I18N_GLOSSARY.md" in text)
print(f"PASS store plan test ({checks} checks)")
