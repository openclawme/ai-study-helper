#!/usr/bin/env bash
# 构建 Windows 原生壳 MSIX（Linux 交叉编译 + makemsix 打包）。
# 前提：~ /home/admin/boardtool/dotnet8 与 msix_packaging/.vs/bin/makemsix 已就绪。
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DOTNET_HOME="${DOTNET_CLI_HOME:-/home/admin/boardtool/dotnet-home}"
DOTNET="${DOTNET_BIN:-/home/admin/boardtool/dotnet8/dotnet}"
MAKEMSIX="${MAKEMSIX_BIN:-/home/admin/boardtool/msix_packaging/.vs/bin/makemsix}"
PUBLISH="${NATIVE_PUBLISH_DIR:-/home/admin/boardtool/win_native_publish}"
OUT="${NATIVE_OUT_DIR:-/home/admin/boardtool/win_native_pkg/out}"
ASSETS="${STORE_ASSETS_DIR:-/home/admin/boardtool/storepkg/submission_20261216/final_build/modern_layout_107}"
BUILD="${NATIVE_BUILD_DIR:-/home/admin/boardtool/win_native_pkg/build}"

DOTNET_CLI_HOME="$DOTNET_HOME" DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_NOLOGO=1 \
  "$DOTNET" publish "$ROOT/winapp/MyAIErrorNotebook/MyAIErrorNotebook.csproj" \
  -c Release -r win-x64 --self-contained true -o "$PUBLISH"

rm -rf "$BUILD" "$OUT"
mkdir -p "$BUILD/Images" "$OUT"
cp -a "$PUBLISH/." "$BUILD/"
rm -f "$BUILD"/*.xml
cp -a "$ASSETS/Images/." "$BUILD/Images/"
RESOURCES_PRI="${RESOURCES_PRI:-/home/admin/boardtool/storepkg/submission_20261216/localized_1_1_3/resources.pri}"
if [ ! -f "$RESOURCES_PRI" ]; then
  echo "error: 20-language resources.pri not found at $RESOURCES_PRI (refusing to build a package whose manifest declares 20 languages with the old 2-language PRI)" >&2
  exit 1
fi
cp "$RESOURCES_PRI" "$BUILD/resources.pri"
cp "$ROOT/winapp/AppxManifest.xml" "$BUILD/AppxManifest.xml"
"$MAKEMSIX" pack -d "$BUILD" -p "$OUT/MyAIErrorNotebook-1.1.3-x64.msix"

python3 - "$OUT" <<'PY'
import base64, hashlib, os, sys, zipfile
out = sys.argv[1]
appx = os.path.join(out, 'MyAIErrorNotebook-1.1.3-x64.msix')
bundle = os.path.join(out, 'MyAIErrorNotebook-1.1.3.msixbundle')
inner_name = 'MyAIErrorNotebook.appx'
version = '1.1.3.0'
appx_bytes = open(appx, 'rb').read()
offset = 30 + len(inner_name.encode())
manifest = f'''<?xml version="1.0" encoding="UTF-8" standalone="no"?>
<Bundle xmlns="http://schemas.microsoft.com/appx/2013/bundle" SchemaVersion="5.0" xmlns:b4="http://schemas.microsoft.com/appx/2018/bundle" xmlns:b5="http://schemas.microsoft.com/appx/2019/bundle" IgnorableNamespaces="b4 b5">
\t<Identity Name="16388WzzT.AI" Publisher="CN=D8EFFF52-B354-4D66-80F6-88043D7B12CF" Version="{version}"/>
\t<Packages>
\t\t<Package Type="application" Version="{version}" Architecture="x64" FileName="{inner_name}" Offset="{offset}" Size="{len(appx_bytes)}">
\t\t\t<Resources>
\t\t\t\t<Resource Language="ZH-CN"/>\n\t\t\t\t<Resource Language="ZH-TW"/>\n\t\t\t\t<Resource Language="EN-US"/>\n\t\t\t\t<Resource Language="ES-ES"/>\n\t\t\t\t<Resource Language="PT-BR"/>\n\t\t\t\t<Resource Language="FR-FR"/>\n\t\t\t\t<Resource Language="DE-DE"/>\n\t\t\t\t<Resource Language="IT-IT"/>\n\t\t\t\t<Resource Language="NL-NL"/>\n\t\t\t\t<Resource Language="PL-PL"/>\n\t\t\t\t<Resource Language="RU-RU"/>\n\t\t\t\t<Resource Language="TR-TR"/>\n\t\t\t\t<Resource Language="AR-SA"/>\n\t\t\t\t<Resource Language="HI-IN"/>\n\t\t\t\t<Resource Language="ID-ID"/>\n\t\t\t\t<Resource Language="MS-MY"/>\n\t\t\t\t<Resource Language="JA-JP"/>\n\t\t\t\t<Resource Language="KO-KR"/>\n\t\t\t\t<Resource Language="TH-TH"/>\n\t\t\t\t<Resource Language="VI-VN"/>
\t\t\t</Resources>
\t\t\t<b4:Dependencies>
\t\t\t\t<b4:TargetDeviceFamily Name="Windows.Desktop" MinVersion="10.0.19041.0" MaxVersionTested="10.0.19041.0"/>
\t\t\t</b4:Dependencies>
\t\t</Package>
\t</Packages>
</Bundle>'''.encode()
manifest_name = 'AppxMetadata/AppxBundleManifest.xml'
lfh_size = 30 + len(manifest_name.encode())
block_hash = base64.b64encode(hashlib.sha256(manifest).digest()).decode()
blockmap = f'''<?xml version="1.0" encoding="UTF-8" standalone="no"?>
<BlockMap xmlns="http://schemas.microsoft.com/appx/2010/blockmap" HashMethod="http://www.w3.org/2001/04/xmlenc#sha256"><File Name="AppxMetadata\\AppxBundleManifest.xml" Size="{len(manifest)}" LfhSize="{lfh_size}"><Block Hash="{block_hash}"/></File></BlockMap>'''.encode()
content_types = b'''<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="appx" ContentType="application/vnd.ms-appx" /><Default Extension="xml" ContentType="application/vnd.ms-appx.bundlemanifest+xml" /><Override PartName="/AppxBlockMap.xml" ContentType="application/vnd.ms-appx.blockmap+xml" /></Types>'''
def info(name, compression):
    zi = zipfile.ZipInfo(name, date_time=(2026, 12, 24, 0, 0, 0))
    zi.compress_type = compression
    zi.external_attr = 0o644 << 16
    zi.extra = b''
    return zi
with zipfile.ZipFile(bundle, 'w') as z:
    z.writestr(info(inner_name, zipfile.ZIP_STORED), appx_bytes)
    z.writestr(info(manifest_name, zipfile.ZIP_STORED), manifest)
    z.writestr(info('AppxBlockMap.xml', zipfile.ZIP_DEFLATED), blockmap)
    z.writestr(info('[Content_Types].xml', zipfile.ZIP_DEFLATED), content_types)
print('bundle:', bundle, os.path.getsize(bundle))
print('sha256:', hashlib.sha256(open(bundle, 'rb').read()).hexdigest())
PY
