#!/usr/bin/env python3
"""Prepare the 1.1.3 Microsoft Store submission payload and upload zip."""
import copy
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STORE_DIR = Path("/home/admin/boardtool/storepkg/submission_20261216")
LOC_DIR = STORE_DIR / "localized_1_1_3"
BASE = STORE_DIR / "native_1_1_2" / "after.json"
TEMPLATE = STORE_DIR / "native_1_1_2" / "payload.json"
BUNDLE = Path("/home/admin/boardtool/win_native_pkg/out/MyAIErrorNotebook-1.1.3.msixbundle")
LISTINGS = json.loads((ROOT / "ops/store_listings_20.json").read_text(encoding="utf-8"))

SHOTS = [
    ("01-home", "home"),
    ("02-detail", "detail"),
    ("03-clean", "clean"),
    ("04-export", "export"),
    ("05-chat", "chat"),
]


def main():
    base = json.loads(BASE.read_text(encoding="utf-8"))
    template = json.loads(TEMPLATE.read_text(encoding="utf-8"))
    payload = {k: copy.deepcopy(v) for k, v in template.items()
               if k not in ("id", "status", "statusDetails", "fileUploadUrl", "certificationReports")}
    payload["targetPublishMode"] = "Immediate"
    payload["targetPublishDate"] = "1601-01-01T00:00:00.0000000Z"

    tmpl = copy.deepcopy(base["listings"]["en-us"]["baseListing"])
    listings = {}
    for sc, data in LISTINGS.items():
        bl = copy.deepcopy(tmpl)
        bl.update({
            "title": data["title"],
            "shortDescription": data["shortDescription"],
            "description": data["description"],
            "features": data["features"],
            "keywords": data["keywords"],
            "releaseNotes": data["releaseNotes"],
            "privacyPolicy": data["privacyPolicy"],
            "supportContact": data["supportContact"],
            "websiteUrl": data["websiteUrl"],
            "copyrightAndTrademarkInfo": data["copyrightAndTrademarkInfo"],
            "images": [
                {
                    "fileName": f"{sc}-{stem}.png",
                    "fileStatus": "PendingUpload",
                    "description": data["screenshotDescriptions"][i],
                    "imageType": "Screenshot",
                }
                for i, (stem, _) in enumerate(SHOTS)
            ],
            "recommendedHardware": [],
            "minimumHardware": [],
        })
        listings[sc] = {"baseListing": bl, "platformOverrides": {}}
    payload["listings"] = listings

    # Replace the previous package with the 1.1.3 bundle; mark old package for removal.
    old_pkgs = []
    for p in base.get("applicationPackages") or []:
        q = copy.deepcopy(p)
        q["fileStatus"] = "PendingDelete"
        old_pkgs.append(q)
    new_pkg = {
        "fileName": "MyAIErrorNotebook-1.1.3.msixbundle",
        "fileStatus": "PendingUpload",
        "minimumDirectXVersion": "None",
        "minimumSystemRam": "None",
    }
    payload["applicationPackages"] = old_pkgs + [new_pkg]

    payload["notesForCertification"] = (
        "Native Windows desktop app (WinForms + WebView2) that opens https://goodgoodstudy.cc/. "
        "Sign in with email or phone verification, or use the guest trial button. Main flow: sign in → add a question photo "
        "→ view original / red-pen-clean / clean text → extract redraw figures → export PDF. Subscriptions and add-on packs "
        "use the Windows.Services.Store native checkout; already-owned subscriptions sync without reopening checkout. "
        "Version 1.1.3 adds 20 UI/package languages, automatic language selection from the Windows display language on first "
        "launch, region-appropriate subject lists (international subjects such as Biology, Geography and Computer Science), "
        "localized Store listings/screenshots, and mandatory-update checking via StoreContext. "
        "中文：原生 Windows 应用（WinForms + WebView2），打开 https://goodgoodstudy.cc/。支持邮箱/手机验证码登录与体验账号；"
        "可上传题目照片、查看原图/去红笔/纯净题、提取插图、导出 PDF；内购走 Windows.Services.Store 原生收银台。"
        "1.1.3 新增 20 种界面与包语言、按 Windows 显示语言自动确定界面语言、按语言/地区切换科目列表、多语言商店说明与截图，并保留启动强制更新检查。"
    )

    # Keep mandatory update behavior from 1.1.2 (already published as mandatory).
    payload["packageDeliveryOptions"] = copy.deepcopy(base["packageDeliveryOptions"])

    out_payload = LOC_DIR / "payload.json"
    out_payload.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # Build upload zip: package + all localized screenshots at root.
    out_zip = LOC_DIR / "upload.zip"
    with zipfile.ZipFile(out_zip, "w") as z:
        z.write(BUNDLE, BUNDLE.name, compress_type=zipfile.ZIP_STORED)
        for sc in LISTINGS:
            for stem, _ in SHOTS:
                p = LOC_DIR / "screenshots" / f"{sc}-{stem}.png"
                if not p.exists():
                    raise SystemExit(f"missing screenshot {p}")
                z.write(p, p.name, compress_type=zipfile.ZIP_STORED)
    print("payload", out_payload, out_payload.stat().st_size)
    print("zip", out_zip, out_zip.stat().st_size)
    print("listings", len(listings), "screenshots", len(listings) * len(SHOTS))


if __name__ == "__main__":
    main()
