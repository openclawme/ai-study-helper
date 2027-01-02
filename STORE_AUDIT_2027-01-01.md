# Microsoft Store 与多语言专项检查（2027-01-01）

## 结论摘要

- **Store 页面本身没有掉线或审核阻塞**：公开 Storefront API 与商店页面显示应用为 `Public`、免费、支持 Windows 10 19041+ / x64，在美国、中国、日本、德国、英国、巴西、印度等市场均可查询；当前线上版本 `1.1.4`，2026-12-17 发布，最近更新 2026-12-27；支持 20 种语言，20 种语言都有 5 张 1366×768 本地化截图。
- **下载量接近 0 的主因不是某个单点故障，而是冷启动 + 渠道错配**：
  1. 应用刚上线约两周，商店评分/评论均为 **0**；
  2. Windows Store 自身几乎不提供自然发现流量，学生/家长主场景在手机和微信；
  3. 网站登录页之前**没有 Microsoft Store 下载入口**，外部搜索引擎也搜不到该 Store 页面；
  4. 英文产品名 `My AI Error Notebook` 搜索意图弱，摘要/关键词缺少高意图词；
  5. 没有应用内评分引导，也没有主动评价的正向循环。
- **确实存在的多语言问题**：19 个非英文语言包中曾缺少 38 条界面文案和 5 条动态文案模式（包括繁体中文缺 27 条、反馈弹窗、加载更多、旧版离线照片、导出警告等），这些位置会回退英文或夹杂英文；本次已补齐并加测试门禁。
- **本次已顺手修复的代码问题**：补齐全部 19 个语言包；修复泰语 2 条残留中文；修正繁体中文 Windows 原生窗口标题；登录页增加静态 Microsoft Store 下载入口；偏好设置增加评分入口；原生壳新增 `StoreContext.RequestRateAndReviewAppAsync()` 评分桥接；重新构建 Windows 1.1.5 包。

---

## 1. 商店公开数据核对

| 项目 | 检查结果 |
|---|---|
| 商店 ID / 链接 | `9P41XLJWDL44`，https://apps.microsoft.com/detail/9P41XLJWDL44 |
| 线上版本 | `1.1.4`（本地已有 `1.1.5` 构建，尚未提交审核） |
| 发布 / 更新 | 2026-12-17 首发；2026-12-27 更新到 1.1.4 |
| 价格 / 内购 | 免费 + 内购（`hasInAppPurchases=true`） |
| 分类 | Education / Study aids（教育 / 学习助手） |
| 支持语言 | 20 种（与包资源及商店 listing 一致） |
| 评分 / 评论 | `AverageRating=0`，`RatingCount=0`，公开评论 API 返回 `NoRating` |
| 市场可用性 | US/CN/JP/DE/GB/BR/IN 等正常返回；仅 IR/KP 等受制裁地区不可用 |
| 系统要求 | Windows 10 19041+，x64；未提及 WebView2 Runtime 依赖 |
| Store 列表国际化 | 日语/德语/阿语/西语/葡语/韩语/繁体都返回本地化描述、功能点、5 张截图说明 |
| Support URI | Storefront API 的 `SupportUris` 没有可用字段；建议在 Partner Center 补支持网址（如 `https://goodgoodstudy.cc/`） |
| 公开网页链接 | 登录页此前没有任何 Store 链接；外部网页搜索未索引该 Store 页面 |

---

## 2. 多语言问题与修复

### 2.1 已修复：语言包缺词

检查 `static/i18n/locales` 时发现 `en-US` 有 1257 条文案 + 192 条 pattern，而所有其他语言包都停在 1219 条 + 187 条：

- 缺 38 条消息：上轮新增的反馈弹窗整套文案、加载/失败/重试、旧版离线照片隔离、导出截断/缺失警告等；
- 缺 5 条 pattern：文档页数截断、旧版离线照片提示、清理确认、导出答案解析缺失提示；
- 19 个目标语言全部受影响，其中 `zh-TW` 缺 27 条（其余同形中文已存在）；
- 结果：非中文用户在这些界面会回退英文，繁中会出现简体/英文混排。
- 另发现泰语 `保存插图选区` / `已保存插图选区` 两条译文残留中文“选区”。

**已修复**：通过翻译补齐所有 19 个语言包的 1260 条消息 + 192 条 pattern，修复泰语残留，并在 `tests/globalization_ui_test.js` 增加“所有语言包必须覆盖英文全部 key 与 pattern”的回归断言。

### 2.2 已修复：繁体中文原生窗口标题

`NativeText.Generated.cs` 中 `zh-TW` 的 `app_title` 曾为 `My AI Error Notebook`（与网页的“我的 AI 錯題本”不一致）；已改为 `我的AI錯題本`，并同步修正 `ops/translate_native.py` 防止重新生成时回退。

### 2.3 仍需注意的多语言/产品一致性

- **品牌名不统一**：Store 标题在非中文市场统一是 `My AI Error Notebook`，原生窗口标题同样；但网页端在 `es/fr/pt/ar/id/ms/th` 等语言里把应用名翻译成 `Mi Cuaderno de Errores con IA`、`Mon AI Error Notebook`、`Mon cahier d'erreurs IA` 等。建议统一为“品牌名保持 My AI Error Notebook，其余界面全部本地化”，或统一本地化品牌名；不要一半一半。
- **Store `zh-tw` 标题仍是英文品牌**（`My AI Error Notebook`），描述是繁体中文。若要标题也繁中化，需要先在 Partner Center 预留对应名称再改 listing。
- **隐私政策只有中英两版**：19 个非中文 Store listing 都指向 `/privacy/en`，法律文本多语言化按之前约定暂缓，但正式大规模推广前建议至少补齐主要市场语言或明确英文版为唯一法律文本。
- **Store 支持联系人**：payload 中只有支持邮箱 `openclawmail@qq.com`，Storefront `SupportUris` 为空；建议补支持网址和可用的支持页面/FAQ。
- **Latin 之外文本抽查**：泰语已修；其余 18 语言新增词条已通过脚本校验无中文残留（日文/繁中允许汉字）。建议后续由母语者抽查按钮和错误提示。

---

## 3. Windows Store 下载量低的原因分析

### 3.1 可以确认的非技术原因（优先）

1. **上线时间短 + 0 评分冷启动**：应用 2026-12-17 才发布，公开页 0 评分、0 评论。Microsoft Store 的推荐与搜索排序高度依赖安装增速、评分和评论；没有首批真实用户评分时，很难获得自然曝光。
2. **Store 站内搜索/自然流量薄**：公开搜索接口与第三方开发者案例均显示，Microsoft Store 更接近“下载与自动更新渠道”，不是营销发现引擎；新应用通常只有精确搜名字才可能找到。没有外部链接导入时，页面浏览量本身会接近 0。
3. **受众渠道错配**：目标用户是初中生/家长，主要入口是手机、微信、学校和家长群；Windows Store 只覆盖桌面端，且学生写作业拍照场景多在手机。仅靠 Windows Store 上架，结构性天花板很低。
4. **网站没有把流量导到 Store**：登录页此前没有任何 Store 入口，用户在网页版登录页不会看到 Windows 版；外部搜索引擎也搜不到 Store 页面（WebSearch 无结果）。本次已在登录页加静态 Store 链接，并在偏好设置里加入口。
5. **英文产品名搜索意图弱**：`My AI Error Notebook` 是直译品牌名，不像 `AI Tutor`、`Homework Helper`、`Mistake Notebook`、`Study Planner` 那样匹配搜索词；当前关键词只有 7 个/语言，且英文关键词里缺少高频搜索词。
6. **没有评分引导**：尚无应用内评价入口，用户即使满意也不会主动去 Store 评分；本次 1.1.5 原生壳已新增评分桥接和按钮（尚未提交 Store）。
7. **首次打开是登录墙**：Store 简介/截图没有强调“无需注册可先体验（guest trial）”；新用户从 Store 下载后先看到登录/注册页，容易流失，进一步压低评分和留存。

### 3.2 需要检查/补强的技术项

- **WebView2 Runtime 依赖**：包只声明 `Windows.Desktop 10.0.19041.0`，没有声明/引导安装 WebView2 Runtime。Windows 11 和新版 Windows 10 通常自带，但 LTSC/精简/旧 Edge 环境可能缺失，表现为启动报错后退出。建议在 Store 描述/支持页明确说明，或评估在启动阶段检测并给出下载引导/打包固定版本。
- **架构仅 x64**：ARM64 Windows 设备（Surface 等）不在支持列表；可根据用户分布评估增加 `win-arm64` 构建。
- **1.1.5 尚未提交审核**：线上是 1.1.4；本次原生壳新增评分桥接、繁体标题修复，另有此前桥梁超时/端口校验等修复都在本地 1.1.5 包里（新 SHA-256 `3ed8a89cad8a6c982d2c9daee41a68e5297e0c17f6eb34c0d94bed840465fd02`），应尽快连同更新后的 listing 提交审核。
- **Store listing 更新**：当前线上 release notes 还停留在 1.1.4；支持网址缺失；建议下一次提交一并优化：
  - 标题若允许更换：优先保留中文“我的AI错题本”，英文可评估更易搜索的名称（需先预留）；
  - 简短描述加入高意图词：`AI homework helper / mistake notebook / exam review / clean worksheet export`；
  - 关键词补充：`AI tutor, homework helper, mistake tracker, study planner, exam prep, math homework, worksheet maker, flashcards, spaced repetition`；中文补充：`错题整理, 试卷还原, 空白卷打印, AI家教, 初中数学, 期末复习`；
  - 明确写“无需注册可先体验，支持 20 种语言，Windows 10/11 x64”；
  - 支持网址填 `https://goodgoodstudy.cc/`（或支持/FAQ 页面）。
- **建议在网站外链导流**：登录页已加 Microsoft Store 按钮；建议继续在 PWA 安装页、官网介绍/SEO 页面、隐私页页脚放 Store 徽章；外部渠道（学校/家长群、B 站/小红书/知乎/公众号、Product Hunt/Reddit 等）带 UTM/Store 链接导流，并邀请前 20~50 位真实用户评分。
- **移动端战略**：如果核心目标是下载/活跃增长，应优先推进手机端路线（PWA 体验优化、Android 打包或微信小程序评估），而不是把增长押在 Windows Store。

---

## 4. 本轮已实施的修改与验证

### 代码/资源修改

- 19 个语言包补齐全量文案与 pattern；修复泰语残留中文。
- `main.py`：登录页新增静态 Microsoft Store 下载链接（`https://apps.microsoft.com/detail/9P41XLJWDL44`）及样式。
- `index.html`：偏好设置新增“去 Microsoft Store 评分”和“Windows 版免费安装”入口；新增 `rateApp()`。
- `winapp/MyAIErrorNotebook/Program.cs`：原生桥新增 `rate()`，调用 `StoreContext.RequestRateAndReviewAppAsync()`。
- `winapp/MyAIErrorNotebook/NativeText.Generated.cs` + `ops/translate_native.py`：修复 `zh-TW` 窗口标题。
- Windows 1.1.5 重新构建通过（0 error，1 个既有 WindowsBase warning）；新包：`/home/admin/boardtool/win_native_pkg/out/MyAIErrorNotebook-1.1.5.msixbundle`。

### 回归结果（隔离服务 `tests/.artifacts/review7`）

- `security_review_test.py`：89/89
- `integration_test.py`：187/187
- `globalization_ui_test.js`：75/75（新增全语言 key/pattern 完整性与登录页 Store 链接断言）
- `sprint1_ui_test.js`：通过（含原生评分桥接 mock）
- `quick_ui.js`：通过
- Windows `.NET Release x64` 打包：成功

### 尚未执行（等待确认）

- 生产部署（`main.py`、`index.html`、19 个语言包、新的 1.1.5 msixbundle）
- Store 1.1.5 审核提交与 listing 文案/关键词更新
- Partner Center 支持网址、名称预留（如要换英文标题）与后续外部推广

---

## 5. 建议行动顺序

1. **立即**：确认后部署本轮修复到 `goodgoodstudy.cc`，把新的 1.1.5 包放到下载路由；提交 1.1.5 Store 审核（更新 release notes）。
2. **同一次 Store 提交前**：在 Partner Center 更新 listing（英文/中文高意图关键词、支持网址、无需注册体验说明），并让真实用户评分。
3. **1~2 周**：官网页脚/介绍页加 Store 徽章和演示视频/GIF；在至少 2 个外部渠道发一次真实使用分享；邀请首批用户评价。
4. **1 个月内**：评估移动端主渠道（PWA 打磨 / Android 包装 / 小程序），并决定是否继续投入 Windows Store 推广预算。
