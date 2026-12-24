# Windows 原生壳与原生支付（WinForms + WebView2）

`MyAIErrorNotebook/` 是 Windows Store 安装版的原生外壳，替代旧版 Edge PWA Host 包：

- 内嵌 WebView2 打开 `https://goodgoodstudy.cc/`
- 通过注入的 `window.__gclNativeStore` 桥接 `Windows.Services.Store.StoreContext`
  - `isAvailable()` → `GetAssociatedStoreProductsAsync` 读取三个内购商品和本地化价格
  - `purchase(sku)` → `RequestPurchaseAsync(StoreID)` 拉起 Windows 原生商店收银台；
    加量包成功后调用 `ReportConsumableFulfillmentAsync` 确认易耗品履单（失败会重试）
  - `restore()` → `GetUserCollectionAsync` 恢复已购订阅
- 原生桥只接受来自 `https://goodgoodstudy.cc`（及其子域名）的页面消息
- 外部链接交给系统默认浏览器，站内弹窗在同一 WebView2 环境中打开

## 构建（Linux 交叉编译）

```bash
DOTNET_CLI_HOME=/home/admin/boardtool/dotnet-home \
  /home/admin/boardtool/dotnet8/dotnet publish \
  -c Release -r win-x64 --self-contained true \
  -o /home/admin/boardtool/win_native_publish
```

## MSIX 打包

- 清单位于 `winapp/AppxManifest.xml`（Identity `16388WzzT.AI`，Version `1.1.3.0`，x64，FullTrust）
- 资源图标与 `resources.pri` 复用 `~/boardtool/storepkg/submission_20261216/final_build/modern_layout_107/`
- 产物：`~/boardtool/win_native_pkg/out/MyAIErrorNotebook-1.1.3.msixbundle`
- 注意：商店包需要先部署新版网页（前端识别 `window.__gclNativeStore`），再提交到 Partner Center。


## 1.1.3 全球化

- 原生壳与 MSIX 清单声明 20 种语言资源（resources.pri 含 20 种语言的开始菜单名称/描述）。
- 启动时读取 Windows 首选显示语言（`Windows.Globalization.ApplicationLanguages.Languages`），通过 `?lang=` 与 WebView2 `--accept-lang` 传入网页；首次安装即自动匹配，无需先点语言切换。
- 强制更新/启动错误/保存文件/商店错误等原生对话文案由 `NativeText.Generated.cs` 提供 20 种语言（由 `ops/translate_native.py` 生成）。
- 界面语言仍可在网页内手动切换；手动选择保存在 `gcl_lang_manual`，优先级高于系统语言。
