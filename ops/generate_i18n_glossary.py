#!/usr/bin/env python3
"""Generate I18N_GLOSSARY.md from static/i18n/locales (offline, deterministic)."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCALES_DIR = ROOT / "static" / "i18n" / "locales"
LOCALES = [
    ("zh-CN", "简体中文"), ("zh-TW", "繁體中文"), ("en-US", "English"),
    ("es", "Español"), ("pt", "Português"), ("fr", "Français"), ("de", "Deutsch"),
    ("it", "Italiano"), ("nl", "Nederlands"), ("pl", "Polski"), ("ru", "Русский"),
    ("tr", "Türkçe"), ("ar", "العربية"), ("hi", "हिन्दी"), ("id", "Bahasa Indonesia"),
    ("ms", "Bahasa Melayu"), ("ja", "日本語"), ("ko", "한국어"), ("th", "ไทย"),
    ("vi", "Tiếng Việt"),
]
TERMS_A = ["我的AI错题本", "错题", "经典题", "变式题", "纯净题", "原图"]
TERMS_B = ["拍照", "复习进度", "开始今日复习", "看完整解析", "编辑题干", "导出 PDF"]


def load_locales():
    data = {}
    for code, _name in LOCALES:
        p = LOCALES_DIR / f"{code}.json"
        if not p.is_file():
            raise SystemExit(f"missing locale file: {p}")
        d = json.loads(p.read_text(encoding="utf-8"))
        data[code] = d
    return data


def cell(text: str) -> str:
    # Keep table cells single-line and escape pipes.
    s = str(text or "").replace("\r", " ").replace("\n", " ").replace("|", "\\|").strip()
    return s


def term_value(entry, code: str, term: str) -> str:
    if code == "zh-CN":
        return term
    v = (entry.get("messages") or {}).get(term, "")
    if not str(v).strip():
        raise SystemExit(f"missing translation for {term!r} in {code}")
    return str(v)


def generate() -> str:
    data = load_locales()
    lines = []
    lines.append("# 国际化术语表与 20 语言母语抽检清单")
    lines.append("")
    lines.append("> 本文件由 `ops/generate_i18n_glossary.py` 从 `static/i18n/locales/*.json` 自动生成，请勿手工编辑；")
    lines.append("> 词表有更新时运行 `python3 ops/generate_i18n_glossary.py` 重新生成，并由 `tests/i18n_glossary_test.py` 校验同步。")
    lines.append("")
    lines.append("## 1. 品牌名策略")
    lines.append("")
    lines.append("- 简体中文：品牌名 **我的AI错题本**（PWA manifest `name`）；繁体中文：**我的AI錯題本**。")
    lines.append("- 其余 18 种语言统一使用英文品牌 **My AI Error Notebook**（短名 **AI Error Notebook**），不做逐语言意译，避免同一产品名在不同页面/商店 listing 中混用。")
    lines.append("- 商店 listing、网站标题、登录页与 PWA manifest 必须与下表一致；修改品牌名需同步全部 20 个词表和 Store listing（Store 对外改动仍需人工确认）。")
    lines.append("")
    lines.append("| 语言代码 | 语言 | Manifest name | Short name | 方向 |")
    lines.append("|---|---|---|---|---|")
    for code, name in LOCALES:
        manifest = data[code].get("manifest") or {}
        direction = "RTL" if code == "ar" else "LTR"
        lines.append(f"| `{code}` | {name} | {cell(manifest.get('name', ''))} | {cell(manifest.get('short_name', ''))} | {direction} |")
    lines.append("")
    lines.append("## 2. 核心术语表")
    lines.append("")
    lines.append("> 术语列标题为中文源文案（`msgid`），单元格为各语言当前生效译文。新增/修改文案时优先沿用本表术语，保持同一概念在同一语言内一致。")
    lines.append("")
    for title, terms in (("2.1 题目与内容", TERMS_A), ("2.2 学习流程与操作", TERMS_B)):
        lines.append(f"### {title}")
        lines.append("")
        lines.append("| 语言 | " + " | ".join(terms) + " |")
        lines.append("|---|" + "|".join(["---"] * len(terms)) + "|")
        for code, _name in LOCALES:
            vals = [cell(term_value(data[code], code, t)) for t in terms]
            lines.append(f"| `{code}` | " + " | ".join(vals) + " |")
        lines.append("")
    lines.append("## 3. 本地化写作规则")
    lines.append("")
    lines.append("- 所有新 UI 文案先写中文源文案加入 `en-US.json`，再同步 18 个目标语言；`zh-CN` 以 `en-US.json` 的键集合为源，缺失时回退英文。")
    lines.append("- 保留占位符（如 `{n}`、`{subject}`）、LaTeX/数学公式与题干原文语言；不要翻译 `clean_text` 原题。")
    lines.append("- 除简体/繁体中文外，其他语言界面不得残留中文；日文可保留汉字但需符合日语表达；阿拉伯语必须设置 `dir=rtl`。")
    lines.append("- 科目与考点标签使用各语言词表中的本地化学科名（`subjects.labels`），避免在非中国大陆语境硬套「道法/中考」等本地化不适用词。")
    lines.append("- RTL 布局使用逻辑属性（`start/end`、`ms-/me-`、`ps-/pe-`、`border-inline-*`）；图片对比滑块保持 LTR 数值映射，避免方向反转。")
    lines.append("- 日期、数字、货币按用户 locale 用 `Intl`/本地化格式；金额单位不要默认人民币。")
    lines.append("")
    lines.append("## 4. 自动化覆盖现状")
    lines.append("")
    lines.append("| 检查 | 覆盖范围 | 说明 |")
    lines.append("|---|---|---|")
    lines.append("| 词表完整性 + JSON 校验 | 20 语言 | `run_gates.sh static` 校验 en-US 键在 18 个目标语言均有非空译文；非中日繁体无中文残留（专项检查）。 |")
    lines.append("| 阿拉伯语 RTL 截图回归 | `ar` | `tests/rtl_ui_test.js` 覆盖登录（桌面/移动）、首页（桌面/移动）、详情与对比滑块、上传/导出弹窗，截图保存 `tests/.artifacts/rtl_ui_test/`。 |")
    lines.append("| 英文界面回归 | `en-US` | `tests/globalization_ui_test.js` 检查弹窗/登录/绑定无中文残留与国际化手机号。 |")
    lines.append("| 无障碍扫描 | `zh-CN`（默认主题） | `tests/a11y_axe_test.js` 覆盖登录/首页/详情/弹窗 WCAG 2.2 AA serious/critical=0。 |")
    lines.append("")
    lines.append("## 5. 20 语言母语抽检清单")
    lines.append("")
    lines.append("> 状态说明：`☐ 待母语者抽检` = 尚未有母语者按下列页面逐项确认；发现不一致时记录到 `IMPROVEMENT_LEDGER.md` / 反馈清单后统一改词表，不要直接改单个页面。")
    lines.append("")
    lines.append("每次抽检逐项确认：①登录/注册 ②上传引导 ③首页与列表 ④详情/纯净题/编辑 ⑤AI 对话与讲解 ⑥导出 PDF ⑦设置/额度/付费墙 ⑧错误提示与空状态；术语是否符合第 2 节表、是否生硬机翻、是否有截断/溢出。")
    lines.append("")
    lines.append("| 语言代码 | 语言 | 方向 | 自动化 | 母语抽检状态 | 抽检人/日期 | 问题记录 |")
    lines.append("|---|---|---|---|---|---|---|")
    for code, name in LOCALES:
        direction = "RTL" if code == "ar" else "LTR"
        auto = "词表覆盖 ✓"
        if code == "ar":
            auto += " / RTL 截图 ✓"
        elif code in ("en-US", "zh-TW"):
            auto += " / 界面回归 ✓"
        lines.append(f"| `{code}` | {name} | {direction} | {auto} | ☐ 待母语者抽检 | 待填写 | 待填写 |")
    lines.append("")
    lines.append("## 6. 维护流程")
    lines.append("")
    lines.append("1. 新文案先更新 `en-US.json` / 翻译脚本，再补齐 18 语言；运行 `python3 ops/generate_i18n_glossary.py`。")
    lines.append("2. 运行 `ops/improvement/run_gates.sh quick`（含词表覆盖率、RTL UI、无障碍 axe 扫描）。")
    lines.append("3. 每轮抽检 1~2 个语言按第 5 节清单走查，结果回填本表并在 `reports/IMPROVEMENT_DAILY_*.md` 记录。")
    lines.append("")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Generate I18N_GLOSSARY.md from locale dictionaries.")
    ap.add_argument("--output", default=str(ROOT / "I18N_GLOSSARY.md"))
    args = ap.parse_args(argv)
    text = generate()
    out = Path(args.output)
    out.write_text(text, encoding="utf-8")
    print(f"wrote {out} ({len(text.splitlines())} lines, {len(LOCALES)} locales)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
