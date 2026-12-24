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

- 清单位于 `winapp/AppxManifest.xml`（Identity `16388WzzT.AI`，Version `1.1.1.0`，x64，FullTrust）
- 资源图标与 `resources.pri` 复用 `~/boardtool/storepkg/submission_20261216/final_build/modern_layout_107/`
- 产物：`~/boardtool/win_native_pkg/out/MyAIErrorNotebook-1.1.1.msixbundle`
- 注意：商店包需要先部署新版网页（前端识别 `window.__gclNativeStore`），再提交到 Partner Center。
