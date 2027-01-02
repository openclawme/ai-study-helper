#!/usr/bin/env python3
"""Generate C# native-shell UI strings for all 20 languages.

Writes winapp/MyAIErrorNotebook/NativeText.Generated.cs. The native shell needs
these before the webview loads (startup errors, mandatory update dialog, file
dialogs, store errors), especially because language is determined by Windows.
"""
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from openai import OpenAI

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "winapp" / "MyAIErrorNotebook" / "NativeText.Generated.cs"
CACHE = Path(os.environ.get("GCL_LOCALE_CACHE", "/home/admin/boardtool/locale_cache"))
CACHE.mkdir(parents=True, exist_ok=True)

TARGETS = {
    "zh-CN": "Simplified Chinese", "zh-TW": "Traditional Chinese (Taiwan)",
    "es": "Spanish", "pt": "Portuguese", "fr": "French", "de": "German",
    "it": "Italian", "nl": "Dutch", "pl": "Polish", "ru": "Russian",
    "tr": "Turkish", "ar": "Arabic", "hi": "Hindi", "id": "Indonesian",
    "ms": "Malay", "ja": "Japanese", "ko": "Korean", "th": "Thai",
    "vi": "Vietnamese",
}

STRINGS = {
    "app_title": "My AI Error Notebook",
    "startup_error_title": "Startup error",
    "startup_error_body": "Could not start the embedded browser.\n\nPlease make sure Microsoft Edge WebView2 Runtime is installed (Windows 11 usually includes it).\n\n{0}",
    "update_required_title": "Update required",
    "update_required_body": "This version must be updated before you can continue.\nDownloading and installing the update from Microsoft Store…",
    "retry": "Retry",
    "exit": "Exit",
    "update_failed_body": "The update did not complete. You must install it to continue.",
    "update_complete_title": "Update complete",
    "update_complete_body": "The update has been installed. The app will close; please reopen it to use the new version.",
    "save_file": "Save file",
    "unknown_action": "Unknown action: ",
    "native_store_unavailable": "Microsoft Store is unavailable",
    "unknown_product": "Unknown product",
    "subscription_owned": "This subscription is already owned",
    "product_owned": "This product is already owned",
    "purchase_canceled": "Purchase canceled",
    "native_op_failed": "Native Store operation failed",
}

ZH_CN = {
    "app_title": "我的AI错题本",
    "startup_error_title": "启动失败",
    "startup_error_body": "无法启动内嵌浏览器。\n\n请确认已安装 Microsoft Edge WebView2 Runtime（Windows 11 通常自带）。\n\n{0}",
    "update_required_title": "需要更新",
    "update_required_body": "当前版本需要安装更新后才能继续使用。\n正在从 Microsoft Store 下载并安装更新，请保持网络连接…",
    "retry": "重试下载",
    "exit": "退出应用",
    "update_failed_body": "更新未完成。必须安装更新后才能继续使用。",
    "update_complete_title": "更新完成",
    "update_complete_body": "更新已安装完成。应用将关闭，请重新打开使用新版本。",
    "save_file": "保存文件",
    "unknown_action": "未知操作: ",
    "native_store_unavailable": "Microsoft Store 不可用",
    "unknown_product": "未知商品",
    "subscription_owned": "该订阅已拥有",
    "product_owned": "该商品已拥有",
    "purchase_canceled": "已取消购买",
    "native_op_failed": "原生商店操作失败",
}

client = OpenAI(api_key=os.environ.get("DEEPSEEK_API_KEY", ""),
                base_url="https://api.deepseek.com", timeout=90)
MODEL = os.environ.get("GCL_TRANSLATE_MODEL", "deepseek-chat")


def translate(code, lang_name):
    cpath = CACHE / f"native_{code}.json"
    if cpath.exists():
        try:
            d = json.loads(cpath.read_text(encoding="utf-8"))
            if all(k in d for k in STRINGS):
                return d
        except Exception:
            pass
    payload = {k: STRINGS[k] for k in STRINGS}
    sys_prompt = (
        f"You translate desktop app UI strings into {lang_name}. "
        "Keep them concise and natural for students. Keep the brand name 'My AI Error Notebook' "
        "in English (except Simplified/Traditional Chinese where '我的AI错题本' / '我的AI錯題本' is fine). "
        "Preserve {0}, newlines, and Microsoft Store / Microsoft Edge WebView2 Runtime / Windows 11 names. "
        "Return ONLY a JSON object with exactly these keys: " + ", ".join(STRINGS.keys())
    )
    last = ""
    for attempt in range(4):
        try:
            r = client.chat.completions.create(
                model=MODEL,
                messages=[{"role": "system", "content": sys_prompt},
                          {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
                temperature=0.1, max_tokens=2048, response_format={"type": "json_object"},
            )
            txt = r.choices[0].message.content.strip()
            if txt.startswith("```"):
                txt = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", txt)
                txt = re.sub(r"\s*```$", "", txt)
            d = json.loads(txt)
            out = {k: str(d.get(k) or "") for k in STRINGS}
            if all(out.values()):
                cpath.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
                return out
            last = "missing keys"
        except Exception as e:
            last = f"{type(e).__name__}: {e}"
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"native translation {code} failed: {last}")


def cs(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t") + '"'


def main():
    result = {"en-US": dict(STRINGS), "zh-CN": dict(ZH_CN)}
    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = {pool.submit(translate, c, n): c for c, n in TARGETS.items() if c != "zh-CN"}
        for fut in as_completed(futs):
            code = futs[fut]
            result[code] = fut.result()
            print(f"[{code}] ok", flush=True)
    # Traditional Chinese keeps the localized product name (matches the web app title).
    result["zh-TW"]["app_title"] = "我的AI錯題本"
    lines = [
        "// <auto-generated> by ops/translate_native.py — do not edit by hand. </auto-generated>",
        "using System;",
        "using System.Collections.Generic;",
        "using System.Globalization;",
        "",
        "namespace MyAIErrorNotebook;",
        "",
        "internal static class NativeText",
        "{",
        "    private static readonly Dictionary<string, Dictionary<string, string>> Tables = new(StringComparer.OrdinalIgnoreCase)",
        "    {",
    ]
    for code in ["zh-CN", "zh-TW", "en-US", "es", "pt", "fr", "de", "it", "nl", "pl", "ru", "tr", "ar", "hi", "id", "ms", "ja", "ko", "th", "vi"]:
        d = result[code]
        lines.append(f"        [{cs(code)}] = new(StringComparer.OrdinalIgnoreCase) {{")
        for k, v in d.items():
            lines.append(f"            [{cs(k)}] = {cs(v)},")
        lines.append("        },")
    lines += [
        "    };",
        "",
        "    public static string NormalizeLocale(string? raw)",
        "    {",
        "        var s = (raw ?? \"\").Trim().Replace('_', '-');",
        "        if (s.Length == 0) return \"en-US\";",
        "        var low = s.ToLowerInvariant();",
        "        if (low == \"zh\" || low == \"zh-cn\" || low == \"zh-sg\" || low.StartsWith(\"zh-hans\")) return \"zh-CN\";",
        "        if (low == \"zh-tw\" || low == \"zh-hk\" || low == \"zh-mo\" || low.StartsWith(\"zh-hant\")) return \"zh-TW\";",
        "        if (low == \"en\" || low.StartsWith(\"en-\")) return \"en-US\";",
        "        var baseCode = low.Split('-')[0];",
        "        foreach (var code in Tables.Keys)",
        "        {",
        "            if (code.Equals(baseCode, StringComparison.OrdinalIgnoreCase)) return code;",
        "        }",
        "        if (baseCode == \"zh\") return \"zh-CN\";",
        "        return \"en-US\";",
        "    }",
        "",
        "    public static string DetectSystemLocale()",
        "    {",
        "        try",
        "        {",
        "            foreach (var lang in Windows.Globalization.ApplicationLanguages.Languages)",
        "            {",
        "                var code = NormalizeLocale(lang);",
        "                if (code != \"en-US\" || lang.StartsWith(\"en\", StringComparison.OrdinalIgnoreCase)) return code;",
        "            }",
        "        }",
        "        catch { }",
        "        try { return NormalizeLocale(CultureInfo.CurrentUICulture.Name); } catch { }",
        "        try { return NormalizeLocale(CultureInfo.InstalledUICulture.Name); } catch { }",
        "        try { return NormalizeLocale(CultureInfo.CurrentCulture.Name); } catch { }",
        "        return \"en-US\";",
        "    }",
        "",
        "    public static string T(string locale, string key)",
        "    {",
        "        locale = NormalizeLocale(locale);",
        "        if (Tables.TryGetValue(locale, out var table) && table.TryGetValue(key, out var value)) return value;",
        "        if (Tables.TryGetValue(\"en-US\", out var en) && en.TryGetValue(key, out var fallback)) return fallback;",
        "        return key;",
        "    }",
        "}",
        "",
    ]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
