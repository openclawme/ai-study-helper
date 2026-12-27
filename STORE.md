# 上架 Microsoft Store（PWA / MSIX）清单

> 目标：1.1.0 起商店安装的是原生 WinForms + WebView2 外壳（旧版为 PWA 外壳）；日常改网页只部署服务器，**不需要重新提交审核**。

## 已完成（2026-11-17）

- `static/manifest.webmanifest`：名称、图标、`start_url`、`scope`、`standalone`、截图
- `static/sw.js`：只缓存页面壳和 CDN 静态资源；`/api/`、`/media/`、`/anim/` 等个人数据一律绕过
- `static/offline.html`：断网时的离线页
- 192 / 512 / maskable 图标
- 登录页和首页注册 Service Worker；新版本提示「刷新」，不静默替换
- 生产环境验证：
  - `https://goodgoodstudy.cc/manifest.webmanifest` 无错误
  - Chrome `Page.getInstallabilityErrors` 为空
  - 断网导航落到离线页
- 商店截图（演示账号 + 假题，不含真实学生数据）：
  - `static/store-list-1366.png`
  - `static/store-detail-1366.png`

## Partner Center 身份（已拿到）

```text
Package/Identity/Name: 16388WzzT.AI
Package/Identity/Publisher: CN=D8EFFF52-B354-4D66-80F6-88043D7B12CF
PublisherDisplayName: WzzT
Package Family Name: 16388WzzT.AI_4ze4wsqskfapc
Store ID: 9P41XLJWDL44
Store 链接: https://apps.microsoft.com/detail/9P41XLJWDL44
```

Windows 包已用上述身份生成：

- `~/boardtool/storepkg/submission_20261216/out/`（新名字 · 1.0.2）
- **一个包同时支持中文和英文**：manifest / bundle 同时声明
  `<Resource Language="ZH-CN"/>` 和 `<Resource Language="EN-US"/>`，
  不再单独生成英文资源包。
- **开始菜单/应用列表名称也本地化**：`resources.pri` 内含
  `ms-resource:AppDisplayName` 等字符串资源：
  - 中文 Windows：`我的AI错题本`（磁贴短名 `AI错题本`）
  - 英文 Windows：`My AI Error Notebook`（磁贴短名 `AI Error Notebook`）
- 应用界面语言由网页应用运行时切换（右上角 `EN / 中文`），与包资源语言无关。
- 内含 `MyAIErrorNotebook-1.0.2.msixbundle`（提交 Store 用，版本 1.0.2.0）
- `MyAIErrorNotebook-1.0.2.classic.appxbundle`（老 Windows，版本 1.0.1.0）
- `MyAIErrorNotebook.sideload.msix` + `install.ps1`（本地测试用；无单独证书文件，
  安装脚本用 `pwainstaller.exe`，Windows 需允许旁加载/开发者模式）

下载：

- **Partner Center 直接上传现代包**：
  `https://goodgoodstudy.cc/download/MyAIErrorNotebook-1.0.2.msixbundle`
- **旧设备兼容包**：
  `https://goodgoodstudy.cc/download/MyAIErrorNotebook-1.0.2.classic.appxbundle`
- **原生 Windows 安装包（1.1.0，x64，Windows 10 2004+）**：
  `https://goodgoodstudy.cc/download/MyAIErrorNotebook-1.1.0.msixbundle`
- 完整测试包（zip，只给人下载，不要传到 Partner Center）：
  `https://goodgoodstudy.cc/download/windows-package.zip`

> ⚠️ Partner Center 的“上传包”只认包文件本身（`.msixbundle` / `.appxbundle`），
> **不认 zip**。把 zip 传上去会报 “unknown package type”。`windows-store-upload.zip`
> 只是把两个包打在一起方便下载；真正上传时用上面两个独立文件。

> 不要再生成为英文单独打包的 `windows-store-upload-en.zip`。同一个 identity/version
> 上传两个包会被 Partner Center 当成重复包；`-en` 旧链接现在 307 跳到多语言包。

## 额度 / 付费（全局，账号通用）

- 额度绑定**账号**，网页版和 Store 版登录同一个账号，共享同一份额度。
- Windows Store 只是**购买入口**：Store 安装版能拉起微软收银台；网页版额度用完时
  提示去 Store 版用同一账号购买，买完网页端自动同步。
- Store 包直接使用主域名 `https://goodgoodstudy.cc`，**不需要 `store` 子域名/DNS**。
- `QUOTA_ENFORCED=0` 可临时关闭额度做压测/回滚；正式环境保持 1。
- 上线前已存在的老账号会一次性送 Pro 一年（`store_grandfathered` 标记）。

额度：

| | 免费 | Pro | Pro Max | 加量包 |
|---|---:|---:|---:|---:|
| 价格 | ¥0 | ¥29.9/月 | ¥59.9/月 | ¥12.9 |
| 题目 | 500（终身） | 200/月 | 500/月 | +100 |
| AI 讲解 | 20（终身） | 200/月 | 500/月 | +100 |
| 动画 | 2（终身） | 10/月 | 25/月 | +5 |

- 题目额度按“上传页”扣：一张照片/一页文档 = 1 次，一页多题不额外扣。
- 会员额度每月重置；加量包不随会员到期清零。
- **原生支付（2026-12-23 起）**：新 Windows 安装版是 WinForms + WebView2 原生壳，
  付费墙通过 `window.__gclNativeStore` 调用 `Windows.Services.Store.StoreContext`：
  `RequestPurchaseAsync` 拉起 Windows 原生商店收银台，`GetUserCollectionAsync` 恢复购买，
  加量包用 `ReportConsumableFulfillmentAsync` 完成易耗品履单。旧版 Edge PWA 包仍保留
  Digital Goods API + Payment Request 作为兼容回退。
  - 原生前端/后端支持：付款成功后若入账网络失败，凭证保存在本地并自动/手动补记；
    后端 `/api/store/purchase` 按 `(user_id, purchase_token)` 幂等，重试不会重复发放额度。
  - 原生壳源码：`winapp/MyAIErrorNotebook/`；清单：`winapp/AppxManifest.xml`；
    构建产物：`~/boardtool/win_native_pkg/out/MyAIErrorNotebook-1.1.0.msixbundle`
    （Version `1.1.0.0`，x64，FullTrust，Windows 10 2004+）。
  - 依赖系统已安装的 Microsoft Edge WebView2 Runtime（Windows 11 自带；Windows 10 随新版 Edge 安装）。
  - 2026-12-23 已提交 1.1.0 审核：Submission ID `1152921505702813155`，
    `targetPublishMode=Immediate`（审核通过后立刻发布），现已 `Published`。
  - 2026-12-24 已上线网页端「已拥有订阅」识别与权益同步修复；1.1.1 包
    （主动读取 Store 许可证，已拥有时不再拉起商店收银台）已发布：
    Submission ID `1152921505702817891`。
  - 2026-12-24 1.1.2 已提交并开启强制更新：
    Submission ID `1152921505702818490`，`targetPublishMode=Immediate`，
    `packageDeliveryOptions.isMandatoryUpdate=true`（生效时间 2026-12-24T03:19:21Z），
    提交成功进入 `PreProcessing`（无阻塞错误）；
    原生壳启动时通过 `StoreContext.GetAppAndOptionalStorePackageUpdatesAsync()` 检查
    `StorePackageUpdate.Mandatory`，存在强制更新时必须下载安装完成，否则只能重试或退出。
    顶部新增手动刷新同步按钮（网页端即时生效）。
    下载：`https://goodgoodstudy.cc/download/MyAIErrorNotebook-1.1.2.msixbundle`。
  - 2026-12-24 1.1.3 全球化版本已部署并提交 Store 审核：
    - 原生包 `/home/admin/boardtool/win_native_pkg/out/MyAIErrorNotebook-1.1.3.msixbundle`
      （SHA-256 `6d09fa2511a024392f01fa5a3d3a6203f5223b349734fa21f2c271de74cd5672`）。
    - 清单与 `resources.pri` 声明 20 种语言；原生壳按 Windows 系统语言自动选择界面；
      强制更新/启动错误/保存文件/商店错误对话框支持 20 种语言。
    - Web 端已部署到 `https://goodgoodstudy.cc`（`/opt/cuoti`），20 种语言词典、
      5 套 Noto 字体与 1.1.3 下载文件已就位；生产冒烟 10/10 通过。
    - Store 提交：Submission ID `1152921505702823568`，`targetPublishMode=Immediate`，
      已 Commit 并进入 `PreProcessing`（0 错误；1.1.3.0 包 Uploaded、20 种语言、
      20 个语言 listing 与 100 张本地化截图）。强制更新配置已沿用。
    - Store 提交载荷与上传包：
      `submission_20261216/localized_1_1_3/payload.json`、
      `submission_20261216/localized_1_1_3/upload.zip`
      （20 种语言 listing + 100 张本地化截图 + 1.1.3 包）。
    - 下载路由：`https://goodgoodstudy.cc/download/MyAIErrorNotebook-1.1.3.msixbundle`。
  - 2026-12-27 1.1.4 购买验证修复版本已部署并提交 Store 审核：
    - 原生包 `/home/admin/boardtool/win_native_pkg/out/MyAIErrorNotebook-1.1.4.msixbundle`
      （SHA-256 `4fe035ed718447d676dc6121fa8e968c47578a4b6d0823bc5026b2b48d97d9dc`）。
    - 原生壳新增 `collectionsKey` 桥接（`StoreContext.GetCustomerCollectionsIdAsync`）；
      网页端在收到付款成功回调后先落本地待入账队列，再获取 Store 集合凭证，失败不丢单。
    - 后端新增 Microsoft Store Collections API 服务端验证（Entra 客户端凭据 + key 创建
      令牌 + `/api/store/collections-token` + 查询商品/订阅同步 + 易耗品按付款时间匹配），
      生产 `/opt/cuoti/.cuoti.env` 已配置 `STORE_COLLECTIONS_*` 凭据并验证令牌可获取；
      `/api/quota` 返回 `store_verify_mode=collections`、`purchase_enabled=true`。
    - 生产已部署最新 `main.py`、`index.html`、20 种语言词典与 1.1.4 下载包；
      生产冒烟 10/10 通过。
    - Store 提交：Submission ID `1152921505702849563`，`targetPublishMode=Immediate`，
      `isMandatoryUpdate=true`，已 Commit 并进入 `PreProcessing`（0 错误；1.1.4.0 包
      Uploaded、20 种语言、20 个语言 listing 与 100 张本地化截图）。
    - Store 提交载荷与上传包：
      `submission_20261216/localized_1_1_4/payload.json`、
      `submission_20261216/localized_1_1_4/upload.zip`。
    - 下载路由：`https://goodgoodstudy.cc/download/MyAIErrorNotebook-1.1.4.msixbundle`。
    - 前置检查：Partner Center → 应用 → Services → Product collections and purchases
      需关联 Entra 应用的 Client ID（本地 `.windows_store.env` 的
      `WINDOWS_STORE_CLIENT_ID`）；若未关联，Collections 查询会返回
      `InconsistentClientId`（后端映射为 502）。
    - 2026-12-27 热修（无需重发客户端）：加量包入账后由服务端调用 Collections
      `consume` 完成履约，失败时回退原生 `ReportConsumableFulfillmentAsync`；
      启动同步会自动补记未入账加量包并核销历史未履约订单；付款前先预检
      `collectionsKey`，验证链不可用时不会拉起付款窗口。已部署生产，冒烟 10/10。

Partner Center 的 `InAppOfferToken` 必须与代码里的 SKU 一致：

- `gcl_pro_monthly`（Store ID `9PK4GLJ88T9Q`）
- `gcl_pro_max_monthly`（Store ID `9N3N2MNDT9J5`）
- `gcl_boost`（Store ID `9P8RSXV8TR0V`）

✅ 已确认 Partner Center 的 **产品 ID** 就是 `gcl_*`，与代码一致，不需要改代码。

⚠️ **Store ID 不是 Digital Goods API 的 `itemId`**。API 用的是 add-on 的
**Product ID / In-app offer token**。

⚠️ 三个 add-on 当前状态是 **未提交**。草稿状态的商品不会出现在
`getDetails()` / `listPurchases()` 里，也无法购买。必须逐个提交，设置价格、市场和
可用性，发布后才能做内购测试。

**安全说明（2026-12-27 更新）**：

- 原生 1.1.4 起已接入 Microsoft Store Collections API 服务端验证：
  - 后台用 Entra 客户端凭据（`STORE_COLLECTIONS_CLIENT_ID/SECRET/TENANT_ID`）获取
    服务令牌与短期 key 创建令牌；客户端只会拿到 key 创建令牌，并通过原生
    `StoreContext.GetCustomerCollectionsIdAsync` 换取 30 天用户集合 key；
  - `/api/store/purchase` 用服务令牌 + 用户 key 查询 Collections API，按商品/状态/
    订阅到期时间校验后才入账，`store_orders.verified=1`；
  - `/api/store/sync` 用同一 key 恢复有效订阅；
  - 未配置验证服务时 fail closed（`/api/quota` 返回 `purchase_enabled=false`，下单 503）。
- 历史 2026-12-23 风险说明（PWA / 旧版 1.1.3 客户端）：Digital Goods API 的
  `purchaseToken` 是商品 ID，无法服务端验签；目前旧客户端已被提示升级且不能使用
  1.1.4 的 collectionsKey 流程。原先已加的缓解仍保留：
  - 购买回调按用户限流（默认每小时 12 次、加量包每天 20 次）；
  - 记录 IP/UA 审计信息到 `store_orders.raw`；
  - `/api/store/sync` 只恢复本账号历史确实有过购买流水的订阅 SKU，伪造
    `listPurchases` 返回值不能直接开会员；
  - 会话改密/重置后旧 Cookie 立即失效。
- **可选的服务端验证钩子（2026-12-23）**：如果已有原生桥接或外部收据验证服务，
  配置环境变量 `STORE_VERIFY_URL`（可选 `STORE_VERIFY_SECRET`、`STORE_VERIFY_TIMEOUT`）后：
  - `/api/store/purchase` 会先 POST `{"user_id","username","sku","kind","purchase_token"}`
    到该地址，只有返回 `{"valid": true}`（或 `{"ok": true}`）才入账；未配置/失败一律拒绝；
  - `/api/store/sync` 在恢复历史订阅前也会对每个 SKU 调用同一验证端点；
  - 端点异常按“不通过”处理（fail closed）。未配置该变量时行为与下文相同。
- Collections 验证已取代旧的客户端回调入账路径作为原生 1.1.4 的默认路径；
  若 Entra 凭据未配置或 Partner Center 未关联 Client ID，会按 fail closed 拒绝下单。
- **CSP 与 PaymentRequest（2026-12-23）**：`_CSP_MAIN` 的 `connect-src` 必须包含
  `https://store.microsoft.com`（以及其可能的重定向域名 `https://www.microsoftstore.com`、
  `https://www.microsoft.com`、`https://*.microsoft.com`），否则 Store 版会报
  `Failed to construct 'PaymentRequest': https://store.microsoft.com/billing payment method identifier violates Content Security Policy`。
  另外 Chromium 对支付方式清单的跨站重定向有限制；如果 CSP 放行后仍出现
  `Cross-site redirect ... not allowed for payment manifests`，说明是微软支付清单的
  服务端重定向问题，需要确认 Microsoft Store 内购商品已发布并从 Store 版 PWA 重试。
- ⚠️ 还需在 Partner Center 确认三个内购商品已经 **提交并发布**（草稿状态不会出现在
  `getDetails()` / `listPurchases()`）。Store 安装版报“没有拿到支付接口”时，先确认
  Edge 已更新到 134+ 且应用确实是从 Microsoft Store 安装并打开的。

## 上架前你需要准备

1. **Microsoft Partner Center 开发者账号**
   - 个人或公司账号；未成年学生通常需要监护人协助注册。
2. **保留应用名称**
   - 包内实际使用的中文名：`我的AI错题本`
   - 包内实际使用的英文名：`My AI Error Notebook`
   - 这两个都要在 Partner Center 预留；如果只想留一个，见第 4 条的拆分说明
3. **包标识**（Partner Center → 应用 → 产品标识）
   - `Package/Identity/Name`
   - `Package/Identity/Publisher`
   - `Package/Properties/PublisherDisplayName`
4. **应用名称预留**
   - Partner Center → 产品管理 → **管理应用名称**，把包内
     `Package/Properties/DisplayName` 的每个语言值都预留：
     `我的AI错题本`、`My AI Error Notebook`。
   - 否则上传包会报
     `This package's manifest (Package/Properties/DisplayName) uses a display name that you have not reserved`。
   - **开始菜单名称**由 `uap:VisualElements/@DisplayName` 控制，可以和商店产品名分开；
     商店产品名只要求匹配已预留名称。
5. **隐私政策 URL** 和 **支持 URL/邮箱**
   - 中文版：`https://goodgoodstudy.cc/privacy`
   - 完整英文版：`https://goodgoodstudy.cc/privacy/en`
   - 联系邮箱已设置为 `openclawmail@qq.com`（环境变量 `PRIVACY_CONTACT`）
6. **年龄分级问卷**
   - 应用面向初三学生，含未成年人照片/对话，需如实填写数据收集项。
7. **商店文案/关键词/截图**
   - 分类：Education
   - 截图可先用上面两张，建议再补 2~4 张（手机端、AI 对话、导出 PDF）。

## PWABuilder 打包步骤

1. 打开 <https://www.pwabuilder.com>，输入 `https://goodgoodstudy.cc`。
2. 查看报告：manifest、Service Worker、HTTPS 应全部通过。
3. 选择 **Package for Stores → Windows**。
4. 填入 Partner Center 里的 Package ID / Publisher / Publisher Display Name。
   - 资源语言要同时包含中文和英文：`zh-CN,en-US`（PWABuilder 网页表单只给单选，
     但后端支持逗号分隔；直接调 API 时传 `"resourceLanguage": "zh-CN,en-US"`）。
   - 开始菜单名称的本地化还要在包内用 `makepri` 生成带
     `Strings/zh-CN/Resources.resw`、`Strings/en-US/Resources.resw` 的
     `resources.pri`，manifest 里写 `ms-resource:AppDisplayName`。
     只把 `Resource Language` 列成两种语言，磁贴名称仍然只有一种。
5. 下载 `.msix` / `.msixupload`。
6. 在**干净的 Windows 10/11 虚拟机**（不装 Python/Node）安装测试：
   - 首次启动、登录、上传、AI 对话、导出 PDF
   - 断网显示离线页
   - 卸载/重装
7. Partner Center → New product → 上传包 → 填写 Store listing → 提交审核。

## 更新规则

| 改动 | 是否要重新提审 |
|---|---|
| 网页代码、样式、接口、AI 功能 | **不要**，部署服务器即可 |
| Service Worker / manifest 内容 | 不要（但改 `SHELL_CACHE` 版本，确保缓存刷新） |
| 应用名、图标、`start_url`、权限、包标识 | 要，重新打 MSIX |
| 隐私政策、年龄分级 | 在 Partner Center 更新，通常要审核 |

**注意**：导航请求已设为网络优先，用户下次打开会拿最新 HTML；静态资源 stale-while-revalidate。改 `sw.js` 的 `SHELL_CACHE` 版本可强制清理旧缓存。

## 已完成的产品能力

1. **用户自助注销账号**
   「修改密码 → 注销账号」可永久删除账号、题目、照片、对话、动画和额度记录；
   会提示用户先取消 Microsoft Store 订阅。
2. **公开隐私政策页**
   `https://goodgoodstudy.cc/privacy`，覆盖数据收集、第三方、保存期限、删除方式、
   未成年人保护和联系方式。

## 还需要你提供

- Partner Center 上传两个包并创建私有飞行测试；
- 商店文案、年龄分级、全球市场定价。

用户自助注销和 `/privacy` 页面已经完成，不需要再重复实现。
