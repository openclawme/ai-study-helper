# Microsoft Store 优化方案（支持网址 / WebView2 / ARM64 / Listing）

> 日期：2027-01-03 · 任务：G1-1 · 性质：**只准备方案，不提交 Store、不改 listing、不发外部内容**。
> 任何 Partner Center 提交、listing 更新、包上传或对外发布，都必须先获得用户明确确认。
> 现状依据：`STORE_AUDIT_2027-01-01.md`、`STORE.md`、`STORE_LISTING.md`、`ops/store_listings_20.json`、`winapp/MyAIErrorNotebook/` 与 `winapp/AppxManifest.xml`。

## 0. 结论与优先级

| 优先级 | 事项 | 现状问题 | 建议动作 | 是否需要用户确认 |
|---|---|---|---|---|
| P1 | 支持网址 + FAQ 页面 | Storefront `SupportUris` 为空，Store 仅有支持邮箱；listing 无支持页链接 | 网站新增 `/support`（中英首批，可扩展 20 语言），Partner Center 填 Support URL | 页面部署随下次部署确认；Store 字段更新需确认 |
| P1 | WebView2 缺失体验 | 启动失败时已有 20 语言错误提示，但没有下载入口；listing 未说明依赖 | 启动预检 + 明确下载按钮/链接；listing 描述与 FAQ 补充系统要求；暂不打包固定 Runtime | 代码/listing 改动随下次确认后实施 |
| P2 | ARM64 支持 | 仅 x64；Surface/骁龙本不在支持列表 | 先评估需求；按下方步骤增加 `win-arm64` 包并真机/ARM VM 验证 | 构建与提交需确认 |
| P2 | Listing 文案/关键词/截图优化 | 关键词 7 个偏弱；未突出“无需注册先体验、20 语言、导出空白卷”；zh-TW 标题仍英文品牌 | 按第 4 节更新 20 语言 listing 文案/关键词/截图说明；标题改名需先预留名称 | 必须确认后再提交 |
| P3 | 评分引导节奏 | 已具备原生评分桥接与偏好入口，但无时机策略 | 在完成首次复习/导出成功后温和邀请，按版本限频一次，不阻断主流程 | 代码实施随部署确认 |

## 1. 支持网址与 FAQ

### 1.1 目标

- 在 Microsoft Store listing 补齐 **Support URL**，并让用户从商店/应用内都能找到可读的常见问题、系统要求、付费与退款说明、数据导出/删除路径。
- 支持页与隐私政策分离：隐私政策只有中英两版，支持页同样先中英、后续可扩 20 语言；非中英语言先指向英文页并在页面顶部提供语言切换说明（与当前 `/privacy/en` 策略一致）。

### 1.2 拟新增页面

- 路由：`https://goodgoodstudy.cc/support`（中文）与 `https://goodgoodstudy.cc/support/en`（英文）；公开路径，无需登录（加入 `PUBLIC_PATHS`），`no-store`、`noindex` 可选、移动端自适应。
- 页面结构：
  1. 顶部：产品名 + 一句话定位 + 支持邮箱入口（沿用 `ops/store_listings_20.json` 已配置的支持联系人，不在页面写其他个人信息）。
  2. 快速帮助：Windows 版启动失败（WebView2）、如何先体验后注册、额度/会员说明、导出与打印、数据导出与注销、AI 可能出错与反馈。
  3. FAQ（见 1.3）。
  4. 系统要求：Windows 10 19041+ / Windows 11，x64（ARM64 若后续发布再补充）；需要 Microsoft Edge WebView2 Runtime（Windows 11 通常自带，Windows 10 通常随新版 Edge 安装）。
  5. 页脚：隐私政策（`/privacy`、`/privacy/en`）、返回应用/登录页、Microsoft Store 链接。
- 商店 listing 指向：优先使用专用支持页 `https://goodgoodstudy.cc/support`（如 Partner Center 只接受一个字段且已占用 `websiteUrl`，保留 `websiteUrl=https://goodgoodstudy.cc`，Support URL 单独填 `/support`）。

### 1.3 可直接上线的 FAQ 草案（中英）

| # | 问题 | 回答要点 |
|---|---|---|
| 1 | 需要注册才能用吗？ | 不需要，登录页点「先体验，不用注册」可直接拍照使用；绑定手机号/邮箱后数据永久保存并多端同步。 |
| 2 | 支持哪些系统？ | Windows 10 19041 及以上 / Windows 11；当前 Store 包为 x64。需要 WebView2 Runtime（Windows 11 通常自带）。 |
| 3 | 启动提示无法启动内嵌浏览器？ | 安装/修复 Microsoft Edge WebView2 Runtime 后重试；或直接在浏览器打开 https://goodgoodstudy.cc/ 使用网页版（同一账号数据互通）。 |
| 4 | AI 的答案/解析一定对吗？ | 不保证；AI 可能出错，结果会经过自动复核，界面与导出会标注「待核对」，发现错误请用「AI 有误」反馈，我们会用于改进。 |
| 5 | 会员/加量包怎么收费与退款？ | 订阅与加量包通过 Microsoft Store 收银台支付；订阅由 Microsoft Store 管理，可在 Store 账户取消；退款按 Microsoft Store 政策申请。 |
| 6 | 题目/AI 讲解/动画额度怎么算？ | 免费版与 Pro/Pro Max 按题目（上传页）、AI 讲解、动画分别计数；网页版与 Store 版同一账号共享额度；详见应用内额度说明。 |
| 7 | 如何导出/备份/删除我的数据？ | 应用内支持导出 PDF 与账号数据导出；注销账号会永久删除全部错题、照片、对话与动画，不可恢复。 |
| 8 | 支持哪些语言？ | 界面、商店 listing 与原生包支持 20 种语言；在登录页/设置里可切换，Windows 安装版首次启动跟随系统语言。 |
| 9 | 手机能用吗？ | 可以用手机浏览器访问同一网址并登录同一账号；也支持 Windows 安装版。 |
| 10 | 怎么联系支持？ | 通过 listing 配置的支持邮箱联系，附上账号名（不要发送密码/验证码）与问题截图（可打码个人信息）。 |

### 1.4 Partner Center / 提交脚本改动清单（待确认后实施）

1. 新增支持页路由并在生产部署（与当前待部署批次一起或单独确认窗口）。
2. 核对 Partner Center 提交 API 的 Support URL 字段：当前 `prepare_store_submission.py` 的 `baseListing` 只有 `privacyPolicy`、`supportContact`、`websiteUrl`；`SupportUris` 需通过 Partner Center UI 或补充正确的 payload 字段设置。
3. 若 API 模板无该字段，先在 Partner Center 手动核验（仅查看/填写测试环境前需确认），再把字段写入 `ops/prepare_store_submission.py` 与 `ops/store_listings_20.json` 的 20 语言条目。
4. 提交后验证：公开 Storefront API 的 `SupportUris` 返回 `https://goodgoodstudy.cc/support`，商店页面“更多信息/支持”可点击，移动网络可打开。
5. 验收：支持页 200、中英切换、FAQ 可搜索或锚点、无敏感信息、无外链脚本、移动端无横向溢出；`quick` 门禁通过。

## 2. WebView2 Runtime 评估

### 2.1 现状

- 原生壳为 .NET 8 WinForms + `Microsoft.Web.WebView2 1.0.3856.49`（`winapp/MyAIErrorNotebook/MyAIErrorNotebook.csproj`），依赖设备已安装 Microsoft Edge WebView2 Runtime。
- Windows 11 与多数已更新 Windows 10 自带；LTSC、精简版、移除 Edge 的机器可能缺失。
- 现有 `InitWebViewAsync()` 在 `CoreWebView2Environment.CreateAsync` / `EnsureCoreWebView2Async` 失败时捕获异常并弹出本地化的 `startup_error_title/body`（20 语言已含“请确认已安装 Microsoft Edge WebView2 Runtime”），但**没有可点击的下载入口**，listing 描述也未说明依赖。

### 2.2 方案对比

| 方案 | 做法 | 包体/商店影响 | 建议 |
|---|---|---|---|
| A. 预检 + 明确引导（推荐） | 初始化前调用 `CoreWebView2Environment.GetAvailableBrowserVersionString()`；缺失时显示本地化对话框：说明 + 「打开 WebView2 下载页」按钮（系统浏览器打开微软官方页）+ 复制链接；用户关闭后再退出 | 不改包体，改动小；需发 1.1.6 原生包 | **采用** |
| B. 随包分发 Evergreen Bootstrapper | 包内放 ~1.8MB 安装引导并在缺失时拉起 | 需处理商店政策、静默安装权限与失败回退，审核风险上升 | 观察，不优先 |
| C. 固定版本 Runtime 打包 | 包内含固定版 WebView2 Runtime（约 150MB+） | 包体大幅增加，更新需重发整包 | 不采用（除非大量无 Runtime 机器） |
| D. 仅文案说明 | listing/FAQ 说明依赖，启动失败沿用现有提示 | 零代码，但用户仍不知道去哪下载 | 与 A 同时做文案 |

### 2.3 推荐实施步骤（确认后）

1. `Program.cs`：
   - 在 `InitWebViewAsync()` 开头检查 `CoreWebView2Environment.GetAvailableBrowserVersionString()`（空字符串或异常视为缺失）。
   - 缺失时弹窗：标题沿用/新增 `webview2_missing_title`，正文 `webview2_missing_body`（含官方下载链接文本），按钮 `webview2_download` 打开 `https://developer.microsoft.com/microsoft-edge/webview2/consumer/`，另提供 `复制链接`/`退出`；不进入主界面。
   - 保留现有 catch 兜底，`startup_error_body` 中注明可直接用 Edge/Chrome 打开 `https://goodgoodstudy.cc/` 使用网页版。
2. `ops/translate_native.py` 增加 4~5 个原生文案键，经现有 20 语言翻译流程补齐 `NativeText.Generated.cs`（保持 `{0}` 占位符与产品名/官方名称不译）。
3. Store listing：20 语言描述/系统要求增加“需要 Microsoft Edge WebView2 Runtime（Windows 11 通常自带；若缺失请安装后重试）”一句；支持页 FAQ #3 同步。
4. 测试：
   - 静态：`translate_native.py --check`/现有构建检查；
   - 手动：在未安装 WebView2 Runtime 的 Windows 10 测试机/沙盒验证弹窗、下载按钮、退出与 20 语言文案；
   - 回归：安装 Runtime 的正常机器路径不变，`sprint1_ui_test.js` 原生桥 mock 通过。
5. 版本与提交：随 1.1.6 原生包提交时一并更新 release notes（需用户确认）。

## 3. ARM64 评估

### 3.1 现状与可行性

- 当前 `csproj` 固定 `Platforms=x64`、`PlatformTarget=x64`、`RuntimeIdentifier=win-x64`；`AppxManifest.xml` 的 `ProcessorArchitecture="x64"`；已发布包只有 x64（`MyAIErrorNotebook-1.1.5-x64.msix` / `.msixbundle`）。
- 原生壳只依赖 .NET 8 WinForms + Microsoft.Web.WebView2 SDK；业务处理（OpenCV/PDF/AI）全部在远程网页服务，不在客户端打包本地原生库，**没有第三方 x64-only DLL 阻塞**。
- .NET 8 WinForms 与 WebView2 均支持 Windows on ARM64（Snapdragon X / Surface 等）；WebView2 Runtime ARM64 随 Edge 提供。
- 因此 **技术可行**；主要成本是构建管线、ARM64 真机/虚拟机验证、商店多架构包上传与审核。

### 3.2 实施步骤（若决定支持）

1. 修改 `winapp/MyAIErrorNotebook/MyAIErrorNotebook.csproj`：
   - `<Platforms>x64;ARM64</Platforms>`；
   - 按 Platform 条件设置 `<PlatformTarget>` 与 `<RuntimeIdentifier>`（x64→`win-x64`，ARM64→`win-arm64`）；
   - 保持 `SelfContained=true`、`Version=1.1.6`（或当时版本）。
2. 在具备 Windows SDK 的构建机执行两套发布：`dotnet publish -c Release -r win-x64` 与 `-r win-arm64`，分别生成 MSIX（Manifest 中 `ProcessorArchitecture` 按架构写入），再打包成包含两个架构的 `.msixbundle`（同一 Identity/Publisher/Version；通过现有签名证书）。
3. 更新 `ops/prepare_store_submission.py` / 提交模板：替换包为多架构 bundle；`notesForCertification` 说明 x64+ARM64、WebView2 依赖。
4. 验证矩阵（必须通过才能提交）：
   - ARM64 Windows 11 真机或 ARM64 虚拟机：安装、启动、WebView2 加载、登录/先体验、上传题图、详情、导出 PDF 下载、强更检查、原生 Store 购买 mock/沙盒、评分桥接；
   - x64 机器回归：原有功能、自动更新到新 bundle；
   - 卸载/重装与数据目录兼容；无“x64 模拟”标记或架构错误；
   - 包完整性/签名校验、Store 提交流水 line 无警告阻塞。
5. 商店与文档：listing 系统要求改为“Windows 10 19041+ / Windows 11，支持 x64 与 ARM64”；下载路由与 `STORE.md` 同步；ARM64 包仅在确认后上传。

### 3.3 决策建议

- 先看 Partner Center 报告中的设备架构/安装分布；若 ARM64 设备占比低且无用户请求，**暂不增加构建矩阵**，只把方案保存备用。
- 若决定支持：预计 1 个工作日内完成构建脚本 + 打包，验证依赖真实 ARM64 设备/VM；验收标准为 3.2 第 4 步全过；不建议在未验证情况下直接上传 ARM64 包。

## 4. Store Listing 优化方案（20 语言）

> 约束：Microsoft Store listing 关键词最多 7 个；shortDescription 简洁（当前约 100 字符以内），description 可分段；所有改动先更新 `ops/store_listings_20.json` 并用 `prepare_store_submission.py` 生成预览，**最终提交前必须用户确认**。品牌名策略见 `I18N_GLOSSARY.md`：zh-CN/zh-TW 中文品牌，其余 18 语言统一 `My AI Error Notebook`。

### 4.1 关键词（高意图词，保持 7 个）

- `en-us` 建议：`AI homework helper`、`mistake notebook`、`error tracker`、`exam review`、`spaced repetition`、`worksheet maker`、`study planner`。
  - 说明：保留原有 `mistake notebook` 与 `spaced repetition`；补充作业辅导/错题追踪/试卷导出/学习计划高搜索意图词；不再使用过于宽泛的 `study helper`。
- `zh-cn` 建议：`错题本`、`AI错题本`、`错题整理`、`试卷还原`、`空白卷打印`、`AI家教`、`初中复习`。
  - 说明：覆盖“整理错题/还原空白卷/打印重做/初中复习”核心场景；`经典题` 放入短描述与描述正文，不占关键词额度。
- 其他 18 语言：由本语言词表核心术语（`I18N_GLOSSARY.md` 的「变式题/纯净题/错题/经典题」等）派生 7 个词，避免直接逐词机器直译；抽检时确认无英文/中文残留。

### 4.2 短描述与描述要点

每个语言短描述均包含 4 个要点（按语言自然表达，不硬塞英文）：

1. 拍照收错题与经典题（`拍照整理错题和经典题`）
2. AI 分步讲思路、不直接甩答案，支持变式题与提示升级（`AI 分步引导，先提示再例题示范/同类变式`）
3. 按天复习 + 今日复习沉浸清单（`到期自动安排今日复习`）
4. 导出空白重做卷/原图卷、支持 OCR 题干校正与 20 种语言（`导出 A4 空白题/原图卷`）

中文短描述候选（≤ 现有长度）：
> 拍照整理错题和经典题，AI 分步讲思路不直接给答案，按天复习，导出空白重做卷与原图打印卷；无需注册可先体验，支持 20 种语言。

英文短描述候选：
> Snap mistakes & model questions, get step-by-step AI tutoring (hints → worked example → practice variant), review on schedule, and export clean printable worksheets. Try before signing up; 20 languages.

描述正文结构（每语言）：
1. 首段价值主张 + “无需注册，点先体验即可拍照使用”。
2. 功能列表（拍摄/去红笔/纯净题、AI 引导与变式、今日复习、OCR 题干编辑、插图与 PDF 导出、20 语言）。
3. 适合谁（初中/高中/复习备考/家长检查）。
4. 付费与额度一句话（免费额度；Pro/Pro Max/加量包；订阅由 Microsoft Store 管理）。
5. 系统要求（Windows 10 19041+/11 x64；需要 WebView2 Runtime；ARM64 如上线再补充）。
6. AI 可能出错、请核对并反馈；隐私政策与支持页链接。

### 4.3 截图优化

- 当前 20 语言 × 5 张（`01-home`…`05-chat`），保持不变；建议重拍/重排时：
  - 第 1 张突出“无需注册先体验 + 拍照整理 + 20 语言”；
  - 第 2 张展示“原图/去红笔/纯净题”对比与 OCR 编辑；
  - 第 3 张展示提示升级路径（提示→例题示范→同类变式）；
  - 第 4 张展示今日复习沉浸视图/完成环；
  - 第 5 张展示导出空白重做卷与 AI 解析。
- 截图描述（`screenshotDescriptions`）同步更新为新文案；不出现真实学生信息；生成脚本继续使用演示账号与假题。
- 本地化截图与标题/描述逐语言一致；阿拉伯语检查 RTL 截图无溢出（`rtl_ui_test.js` 截图可作母语抽检参考）。

### 4.4 标题、Release Notes 与评分

- 标题：`zh-CN` 保留「我的AI错题本」；`zh-TW` 若要改为「我的AI錯題本」需先在 Partner Center 预留名称并确认，不自动改；其他语言保持 `My AI Error Notebook`（品牌一致性）。
- Release notes：每次原生包更新必须更新 20 语言 releaseNotes，模板：
  > 本次更新：修复 WebView2 缺失提示并可一键打开下载页；改进稳定性与多语言文案；支持/FAQ 页面已上线。
  > 中文 / 英文两条基准，其余 18 语言经翻译流程生成。
- 评分引导节奏（后续版本，随代码确认）：仅在用户完成首次复习收尾或首次导出成功后出现一次温和邀请（非弹窗阻断），每版本最多一次，可在偏好设置关闭；复用已有 `StoreContext.RequestRateAndReviewAppAsync()`；不在首次启动/失败页请求评分。

### 4.5 Listing 验收与提交前检查（全部待确认）

- [ ] 20 语言 `title/shortDescription/description/features/keywords/releaseNotes` 更新并校验长度/无中文残留（非中日繁体）。
- [ ] 支持 URL、隐私政策 URL、支持联系人三项在 Partner Center 核对无误。
- [ ] 截图与截图描述一致，新截图无 PII。
- [ ] `ops/prepare_store_submission.py` 输出新 `payload.json`/`upload.zip` 并在本地检查（不上传）。
- [ ] 用户明确确认后，才执行 Partner Center 提交/上传/发布。
- [ ] 提交后回读 Storefront API，确认 listing、SupportUris、版本号、release notes 生效。

## 5. 验收标准（G1-1）

- 本方案文档覆盖：支持网址 + FAQ 草案、WebView2 依赖评估与推荐实现、ARM64 评估与构建/验证步骤、20 语言 listing 优化与验收清单、确认门禁。
- 不包含任何自动提交/对外发布动作；不在本机保存或输出任何 Store 凭据、口令或用户数据。
- 后续实施时：支持页/原生包/listing 均按本方案逐项确认，并同步更新 `STORE.md`、`STORE_LISTING.md`、`I18N_GLOSSARY.md`（如术语变化）。
