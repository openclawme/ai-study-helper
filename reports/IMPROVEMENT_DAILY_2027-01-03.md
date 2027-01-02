# 持续改进日报 · 2027-01-03

## 第 14 轮（D2-1a）：数据库恢复脚本 + 发布回滚脚本 + 本地演练

> 背景：第 13 轮 C1-3（FTS5 搜索 + 多维筛选）代码与 full 门禁已完成并推送，但生产部署被 Claude Code 权限门禁拦截（待用户明确确认部署目标 `goodgoodstudy.cc` / `cuoti`）。本轮选择不依赖生产写入的 P3 运维韧性任务，避免继续堆积未部署的运行时改动。

**目标**：提供可安全执行的数据库备份校验/恢复与代码发布回滚工具，完成本地演练并记录 RTO/RPO 与失败保护。

**改动**：
- `ops/restore_db.py`：`--verify-only` 只读校验（SQLite `integrity_check` + `users`/`mistakes` 必要表/列，immutable 只读避免产生 sidecar）；恢复流程要求 `--yes`、可选 `--service cuoti` 停/启、恢复前自动安全快照（SQLite backup API，保留旧 WAL 数据）、临时文件 staging + 原子替换、清理旧 `-wal/-shm`、替换后复核、`--owner cuoti:cuoti` 保持服务账号可读写、任一步失败自动从安全快照还原并尝试拉起服务；仅输出大小/计数/耗时，不含用户数据。
- `ops/rollback_release.py`：从 `code-YYYYMMDD-HHMMSS` 备份目录回滚白名单代码文件（`main.py`/`index.html`/`admin.html`/`static` 前端文本/`static/i18n/locales/*.json`），拒绝备份缺 `main.py` 或语法错误、跳过符号链接与未知文件；`--dry-run`、`--yes`、当前文件安全快照 `.rollback_safety_*`、临时文件 staging + 原子替换、保留原文件属主/支持 `--owner`、`--service` 重启失败（含 `is-active` 检查）自动恢复旧文件并重启。
- `ops/README.md`：增补备份校验/恢复/回滚 runbook 与告警说明。
- `tests/restore_rollback_test.py`（21 项）：覆盖校验/恢复/安全快照/WAL 清理/权限/损坏备份拒绝/缺表缺列/确认门禁/回滚文件集/未知文件忽略/语法错误拒绝/临时目录清理/无数据泄露；已加入 `run_gates.sh` static。

**演练证据**（本地合成库，无生产访问）：
- 1500 道错题 / 1 账号 SQLite（720,896 字节）备份校验通过；恢复耗时 **27ms**（含安全快照/替换/复核），旧数据安全快照保留，旧 WAL/SHM 清除，权限 600。
- 代码回滚（`main.py`、`index.html`、locale JSON）耗时 **3ms**，旧版本快照写入 `.rollback_safety_*`。
- 损坏备份 `--verify-only` 返回非 0（`file is not a database`）；缺表/缺列/缺 main.py/语法错误/未带 `--yes` 全部拒绝且目标不变。
- 详见 `reports/BACKUP_RESTORE_DRILL_2027-01-03.md`；RPO ≤24h（每日 03:17 热备，>36h 告警）；生产真实演练待用户确认窗口后补充实测 RTO。

**验证**：
- `ops/improvement/run_gates.sh static` 全绿（含新测试 21 项、search_fts 43 项等）。
- `ops/improvement/run_gates.sh quick` 全绿（security 91/91、全部 UI 测试通过）。
- 本轮无新增 AI API 调用；仅运维脚本/文档/测试，无需部署。

**提交**：见本轮 git commit（`ops/restore_db.py`、`ops/rollback_release.py`、`ops/README.md`、`tests/restore_rollback_test.py`、演练报告及台账/日报）。

**部署**：无需部署（未改应用运行时）。第 13 轮 `main.py`/`index.html`（FTS5 + 多维筛选）仍在等待用户确认部署到 `goodgoodstudy.cc` 的 `/opt/cuoti` 并重启 `cuoti`。

**下一轮候选**：用户确认后先部署 C1-3；否则推进 D2-1b 异地加密备份（配置驱动 + 本地演练），或 F1-1 WCAG axe 扫描（代码可先做、部署待确认）。

## 第 15 轮（D2-1b）：异地加密备份脚本与本地演练

**目标**：补齐 D2-1 的异地加密备份环节；源备份先校验、GPG 对称加密、解密回读校验 SHA-256 后才发布到异地目录，失败可告警。

**改动**：
- `ops/offsite_backup.py`：默认选 `--backup-dir` 中最新 `mistakes_*.db`（忽略符号链接），也可 `--source` 指定 DB 或 `media_*.tar.gz`；DB 复用 `restore_db.inspect_backup` 校验完整性/表列，媒体校验 tar.gz 可读；GPG 对称 AES256（`--pinentry-mode loopback --passphrase-file`，口令文件必须 `chmod 600` 且非空，路径/内容不进日志）；加密后立刻解密到临时目录比对源 SHA-256，通过才原子 `os.replace` 到 `--dest`（权限 600）；按 `--keep-days`（默认 30）仅清理旧的 `mistakes_*.db.gpg`/`media_*.tar.gz.gpg`；写脱敏状态文件（耗时/大小/哈希，无口令）；`--dry-run` 不写任何文件；任何失败非 0 退出并写失败状态。
- `ops/README.md`：新增异地加密备份 runbook（口令生成、dry-run、实际运行、cron 示例、解密+`restore_db.py` 恢复流程）。
- `tests/offsite_backup_test.py`（15 项）：dry-run 无写入、最新真实备份选择（忽略符号链接）、状态/哈希记录、输出与状态无口令泄露、独立 gpg 解密与源库 SHA-256 一致、保留清理只删旧加密备份、媒体归档加密、损坏 DB/损坏媒体/缺失备份/缺失口令/权限过宽口令/空口令/缺目标均拒绝并写失败状态。

**演练证据**（本地合成 1500 题备份，无生产访问）：
- 源备份 720,896 字节 → 加密 `mistakes_20270103_003753.db.gpg` **77,007 字节**，加密+解密校验耗时 **1,540ms**，`verified=true`，`sha256_source=69bb5c8c…` / `sha256_encrypted=0b4d7d84…` 记录在脱敏状态文件。
- 独立 gpg 解密回原库后数据/哈希一致（测试 15/15 通过）。
- 失败路径（损坏备份、权限过宽/空/缺失口令、损坏媒体、无本地备份、缺目标）全部非 0 退出、无残留 `.tmp-*`。

**验证**：
- `ops/improvement/run_gates.sh static` 全绿（含 `offsite_backup_test.py` 15 项）。
- `ops/improvement/run_gates.sh quick` 全绿（security 91/91、全部 UI 测试通过）。
- 本轮无新增 AI API 调用；仅运维脚本/文档/测试，无需部署。

**提交**：见本轮 git commit。

**部署**：无需应用部署；生产启用异地备份需用户确认异地挂载目标与口令文件保管方式（脚本不读取/不保存生产口令）。C1-3（`main.py`/`index.html`）仍待用户明确确认部署到 `goodgoodstudy.cc` 的 `/opt/cuoti` 并重启 `cuoti`。

**下一轮候选**：用户确认后先部署 C1-3；否则 F1-1 WCAG 2.2 AA axe 扫描与阻断项修复（代码可离线完成，部署继续待确认）。

## 第 16 轮（F1-1）：WCAG 2.2 AA 自动化扫描（axe）+ 阻断项修复

**目标**：引入 axe-core 自动化无障碍扫描，修复登录/首页/详情/弹窗的严重/致命问题，达到这些核心场景无 serious/critical 违规。

**改动**：
- 测试基建：`tests/package.json` / `package-lock.json` 增加 devDependency `axe-core@4.14.1`；新增 `tests/a11y_axe_test.js`（13 项）：注入 axe，按 `wcag2a/wcag2aa/wcag21a/wcag21aa/wcag22aa` 扫描登录（桌面+移动）、首页（桌面+移动）、详情、纯净题编辑、上传、导出、偏好、主题、AI 反馈弹窗；断言每个场景 serious/critical 为 0，同时记录 minor/moderate。纳入 `run_gates.sh quick/full`。
- 登录页 `main.py`：
  - 移除 `#promoDots` 的 `aria-hidden`（避免隐藏可聚焦按钮），并把分页圆点改为 24×24 可点击区域（视觉圆点用 `::before` 保持原样），解决 WCAG 2.2 target-size。
  - 调整对比度：登录页 `--primary`/主色 `#0a6cff → #0757cc`、`--muted #647787 → #566a7c`、`.hint/.tip #7f92a3 → #5b6f82`、页签未选中 `#63788a → #566a7c`、访客按钮副标题 `#6366f1 → #4338ca`。
- 应用 `index.html`：
  - 默认「雾白」主题主色 `#0a6cff → #0757cc`（含主题预览色），使主色文字在主色浅底/卡片/选中态达到 AA 对比度。
  - 修复 label-content-name-mismatch：移除手机扫码按钮/账号菜单按钮/首页复习环与主题卡的冗余 `aria-label`，让无障碍名称包含可见文本；主题卡去掉 `aria-label` 并加 `aria-pressed`，收藏星标从 `<span role=button>` 改为与选择按钮平级的原生 `<button>`（消除 nested-interactive），尺寸 20px→28px（满足 24px 目标）。
  - 详情页原图/去红笔图补 `alt`（`image-alt` critical 清零）；B 站搜索按钮底色 `#fb7299 → #c2416b`（白字对比度 4.9:1）。
  - 同步更新旧 UI 测试中依赖 `button[aria-label="账号菜单"]` 的选择器为 `.avatar-button`（sprint1 焦点恢复断言改为检查 `.avatar-button`）。

**验证**：
- `ops/improvement/run_gates.sh full`：全绿（static、security 91/91、integration 206/206、quick、sprint1、globalization 75/75、review UI 16、today review UI 18、guide escalation UI 14、OCR/upload UI 20、search/filter UI 14、axe a11y 13）；`quick` 同样全绿。
- axe 扫描结果：11 个场景（登录桌面/移动、首页桌面/移动、详情、纯净题编辑、上传/导出/偏好/主题/AI 反馈弹窗）**serious=0、critical=0，moderate/minor 也为 0**。
- 本轮无新增 AI API 调用。

**提交**：见本轮 git commit（`main.py`、`index.html`、`tests/a11y_axe_test.js`、`tests/package*.json` 等）。

**部署**：本轮涉及 `main.py` 登录页与 `index.html`，与第 13 轮 C1-3 合并待部署；生产部署仍被 Claude Code 权限门禁拦截（需用户明确确认 `goodgoodstudy.cc` / `cuoti` 服务），尚未改动生产。

**下一轮候选**：确认后先部署 C1-3 + F1-1；否则推进 F1-2 RTL 与 20 语言母语抽检清单。

## 第 17 轮（F1-2）：RTL 回归 + 20 语言术语表与母语抽检清单

**目标**：确保阿拉伯语 RTL 页面在桌面/移动端无横向溢出并修复物理方向问题；建立 20 语言术语表与可执行的母语抽检清单。

**改动**：
- `index.html` RTL 细节：
  - `.compare-range { direction: ltr; }`：对比滑块数值映射与 overlay/divider 的物理 left% 计算保持一致，避免 RTL 下拖动方向相反。
  - 物理方向改逻辑属性：`kbd` 快捷键 `right-3 → end-3`、移动搜索清除 `right-2 → end-2`、账号菜单 `right-0 → end-0`、搜索红点 `inset-inline-end`、`.rich` 列表/引用 `padding/border-inline-start`、题目卡片左侧色带 `inset-inline-start`、分析卡片色条、详情旋转按钮 `border-inline-end`、主题星标/勾选 `inset-inline-start/end`、徽标/计数 `margin-inline-start`、`.lamp-whisper` 圆点 `margin-inline-end`、聊天列 `margin-inline:auto`。
  - 模板中内容对齐 `text-left → text-start`（保留 URL 代码块的 LTR 对齐）。
- 术语与抽检：
  - 新增 `ops/generate_i18n_glossary.py`（离线确定性生成器）与 `I18N_GLOSSARY.md`：20 语言品牌名策略（zh-CN/zh-TW 本地化名，其余 18 语言统一英文品牌）、12 个核心术语 × 20 语言对照表（题目与内容 6 项、学习流程与操作 6 项）、本地化写作规则（占位符/LaTeX/无中文残留/RTL/Intl）、自动化覆盖现状、20 语言母语抽检清单（每语言 8 项页面检查 + 状态/抽检人/问题记录栏位）与维护流程。
- 测试：
  - 新增 `tests/rtl_ui_test.js`（17 项）：阿拉伯语登录桌面/移动、首页桌面/移动、详情对比滑块、上传/导出弹窗、移动搜索面板——断言 `dir=rtl`、无横向溢出、搜索图标/清除按钮/账号菜单按逻辑方向定位、compare 滑块 `direction=ltr` 且 divider/clip 与 25% 对齐、无页面/控制台错误；截图 7 张保存 `tests/.artifacts/rtl_ui_test/`。
  - 新增 `tests/i18n_glossary_test.py`（62 项）：报告与词表同步、20 语言完整、品牌行/术语值均出现且非空、非中日繁体核心术语无中文残留、抽检清单 20 行、RTL 说明与维护流程。
  - `run_gates.sh` static 纳入 `i18n_glossary_test.py`，quick/full 纳入 `rtl_ui_test.js`。

**验证**：
- `ops/improvement/run_gates.sh full`：全绿（static、security 91/91、integration 206/206、quick、sprint1、globalization 75/75、review UI 16、today review UI 18、guide escalation UI 14、OCR/upload UI 20、search/filter UI 14、a11y axe 13、RTL UI 17）。
- `quick` 同样全绿（含 RTL 17 项与术语表 62 项）。
- 本轮无新增 AI API 调用。

**提交**：见本轮 git commit（`index.html`、`ops/generate_i18n_glossary.py`、`I18N_GLOSSARY.md`、`tests/rtl_ui_test.js`、`tests/i18n_glossary_test.py`、`run_gates.sh`）。

**部署**：本轮 `index.html` RTL 改动与第 13 轮 C1-3、第 16 轮 F1-1 合并待部署；生产部署仍被工具权限门禁拦截，尚未改动生产。

**下一轮候选**：确认后先合并部署 C1-3 + F1-1 + F1-2；否则推进 E1-1 `main.py` 模块拆分第一批（storage/auth/ai_client）或 G1-1 Store 方案文档。

## 第 18 轮（G1-1）：Store 支持网址 / WebView2 / ARM64 评估与 Listing 优化方案

**目标**：把 Store 支持网址、WebView2 依赖、ARM64 扩展和 20 语言 listing 优化整理为可执行方案；只准备不提交 Store。

**产出**：
- `reports/STORE_OPTIMIZATION_PLAN_2027-01-03.md`：
  - 支持网址：拟新增公开页 `/support`（中文）/`/support/en`（英文）与 10 条中英 FAQ 草案（无需注册体验、WebView2 启动失败、AI 可能出错、付费退款、额度、导出与注销、语言、手机使用、联系支持）；列出 Partner Center `SupportUris` 核对与 `prepare_store_submission.py`/`store_listings_20.json` 改动清单。
  - WebView2：对比预检+下载引导 / Evergreen Bootstrapper / 固定版本打包 / 仅文案；推荐预检 `CoreWebView2Environment.GetAvailableBrowserVersionString()` + 20 语言弹窗与官方下载按钮（不打包固定 Runtime），补充 listing 系统要求与验证步骤。
  - ARM64：确认仅依赖 .NET 8 WinForms + WebView2、无本地 x64-only 原生库；给出 `win-arm64` 条件构建、打包、验证矩阵（ARM64 真机/VM + x64 回归）与“先看商店设备分布再决定是否构建”的决策建议。
  - Listing 优化：20 语言关键词（保持 7 个，en-US/zh-CN 具体候选）、短描述与描述结构、5 张截图重排与描述、zh-TW 标题改名需先预留名称、release notes 模板与评分引导节奏；提交前检查清单与“必须用户明确确认后才提交”门禁。
- 新增 `tests/store_plan_test.py`（16 项）检查文档关键章节/支持 URL/FAQ/WebView2/ARM64/listing/确认门禁与文件引用，已纳入 `run_gates.sh static`。

**验证**：
- `ops/improvement/run_gates.sh static` 全绿（含 `store_plan_test.py` 16 项）。
- `ops/improvement/run_gates.sh quick` 全绿（security 91/91、a11y 13、RTL 17 等）。
- 本轮无新增 AI API 调用；未修改 Store 提交 payload/listing，未执行任何 Store 或外部主动作。

**提交**：见本轮 git commit（方案文档、测试、gate、台账/日报）。

**部署**：无需部署（纯方案文档）。C1-3 + F1-1 + F1-2 运行时改动仍待用户明确确认后合并部署到 `goodgoodstudy.cc` / `cuoti`；Store 相关实施与提审另行确认。

**下一轮候选**：E1-1 `main.py` 模块拆分第一批（storage/auth/ai_client，代码可离线做、部署继续待确认）。
