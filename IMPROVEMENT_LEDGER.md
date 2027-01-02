# 24×7 持续改进台账

> 台账是循环的唯一任务真相源。每轮开始读这里，结束时更新状态、证据和下一步。
> 状态：`todo` / `doing` / `done` / `blocked` / `paused`。优先级：`P0` 事故安全支付数据 > `P1` AI 正确性 > `P2` 学习闭环/激活 > `P3` 体验/国际化/无障碍 > `P4` 架构/增长。
> 规则：一轮只做一个小而可验收的目标；必须同步补测试；完成后写证据（命令/报告/指标）。

## 当前迭代

| ID | 优先级 | 状态 | 任务 | 验收 / 证据 |
|---|---|---|---|---|
| C1-3 | P3 | doing | SQLite FTS5 搜索 + 多维筛选（旧库 LIKE 回退） | 代码/测试完成（commit `d9cdd22`）：`search_fts_test.py` 43 项（1100 题 FTS 中位 1.8ms）、`search_filter_ui_test.js` 14 项、integration 206/206、full 门禁全绿；**生产部署被权限门禁拦截，待用户确认后执行** |
| F1-1 | P3 | doing | WCAG 2.2 AA 自动化扫描（axe）+ 阻断项修复 | 代码/测试完成：`a11y_axe_test.js` 接入 axe-core 4.14.1（WCAG 2.0/2.1/2.2 A+AA），登录/首页/详情/OCR编辑/上传/导出/偏好/主题/AI反馈 11 个桌面+移动场景 serious/critical=0、全部 violations=0；修复登录页 aria-hidden 焦点、对比度（主色 `#0757cc`、提示/标签/访客副标题/外链 B 站底色）、图片 alt、主题卡嵌套控件与 24px 目标、label/name 不一致；`tests/a11y_axe_test.js` 13 项、full 门禁全绿（integration 206/206、security 91/91、globalization 75/75）；**生产部署与 C1-3 合并待用户确认** |
| F1-2 | P3 | doing | RTL 与 20 语言母语抽检清单 | 代码/测试/文档完成：阿拉伯语 RTL 逻辑属性修复（compare 滑块 LTR 数值映射、搜索/菜单 end 对齐、border/padding-inline、text-start）+ 账号菜单/搜索逻辑定位回归；新增 `tests/rtl_ui_test.js` 17 项（登录/首页桌面+移动、详情对比滑块、上传/导出弹窗无横向溢出，7 张截图存 `tests/.artifacts/rtl_ui_test/`）；新增 `ops/generate_i18n_glossary.py` 与 `I18N_GLOSSARY.md`（20 语言品牌策略、12 核心术语×20 语言、本地化规则、20 语言母语抽检清单）及 `i18n_glossary_test.py` 62 项；full 门禁全绿（integration 206/206、globalization 75/75、a11y 13、RTL 17）；**生产部署与 C1-3/F1-1 合并待用户确认** |
| E1-1 | P3 | todo | `main.py` 模块拆分第一批（storage/auth/ai_client） | 回归全绿；导入兼容 |

## 已完成

| ID | 完成日 | 任务 | 证据 |
|---|---|---|---|
| G1-1 | 2027-01-03 | Store 支持网址/WebView2/ARM64 评估与 20 语言 listing 优化方案 | 新增 `reports/STORE_OPTIMIZATION_PLAN_2027-01-03.md`：支持页 `/support` `/support/en` 路由与 10 条中英 FAQ 草案、Partner Center `SupportUris` 核对与 payload 改动清单、WebView2 缺失预检+下载引导方案（`GetAvailableBrowserVersionString`/本地化按钮/不打包固定 Runtime/listing 系统要求）、ARM64 可行性评估与 `win-arm64` 构建/验证/决策步骤、20 语言 listing 关键词/短描述/描述/截图/release notes/评分节奏优化与提交前确认清单；`store_plan_test.py` 16 项纳入 static 门禁、quick 全绿；仅方案文档，未提交 Store/未改 listing，提审前需用户确认 |
| D2-1b | 2027-01-03 | 异地加密备份脚本与本地演练 | 新增 `ops/offsite_backup.py`：选最新/指定 DB 或媒体备份→`restore_db.inspect_backup`/tar.gz 校验→GPG 对称 AES256（口令文件必须 600、不落日志）→解密校验 SHA-256 后原子发布到 `--dest`→按保留天数只清理旧 `.gpg`→状态文件（成功/失败脱敏）；失败非 0 退出；本地 1500 题备份演练：720,896B→77,007B `.gpg`、校验通过、耗时 1,540ms，独立 gpg 解密与原库 SHA-256 一致；`offsite_backup_test.py` 15 项、`ops/README.md` runbook；static/quick 门禁全绿；无需应用部署（生产异地目标/口令保管待用户确认） |
| D2-1a | 2027-01-03 | 数据库恢复脚本 + 发布回滚脚本 + 本地演练（RTO/RPO 记录） | 新增 `ops/restore_db.py`（`--verify-only` integrity/表列校验；恢复前自动安全快照、原子替换、清旧 WAL/SHM、失败自动回滚、`--service` 停/启与 `--owner` 归属保持、可选 `--yes` 确认）与 `ops/rollback_release.py`（白名单代码文件、`main.py` 语法预检、dry-run、安全快照、`--service` 重启失败自动还原、未知/符号链接文件忽略）；`ops/README.md` 增补 runbook；本地合成 1500 题库演练恢复 27ms、回滚 3ms，损坏备份/缺表/语法错误均拒绝且目标不变；`restore_rollback_test.py` 21 项纳入 static/quick 门禁；详见 `reports/BACKUP_RESTORE_DRILL_2027-01-03.md`；本轮仅运维脚本/文档/测试，无需部署 |
| C1-2 | 2027-01-02 | OCR 文本可编辑重分析 + 上传失败保留/恢复回归 | 新增 `POST /api/mistakes/{mid}/ocr-text`（`clean_text` 1~10000 字，`reanalyze` 可选）：保存校正题干并清空答案解析/变式题/插图缓存与插图文件；重分析走纯文本 `call_text_reanalyze`（`reanalyze` 观测类型、JSON 重试、`q` 额度扣费与失败退款、批改模式只保存不重算）；纯净题 tab 新增编辑/保存并重新分析/仅保存文字/确认提示与 20 语言 9 条文案；上传部分失败时仅保留失败图片在弹窗中可重试，离线失败入 IndexedDB 队列并回归补传；`ocr_text_test.py` 26 项、`ocr_upload_recovery_ui_test.js` 20 项、integration 201/201、full 门禁全绿；已部署生产（main.py `d31c3bf1…c5d430`、index.html `0390f6c3…9741c`、admin.html `7c6ab010…e1d92`、20 语言词表逐文件哈希一致，备份 `code-20270102-225053`，smoke 10/10，健康巡检 ok，10 分钟观察 10/10 ok） |
| C1-1 | 2027-01-02 | 首日激活漏斗埋点与管理看板 | 新增管理员只读 `GET /api/admin/activation-funnel?days=`：按注册日 cohort（含游客体验账号）统计 24 小时内上传首题、首次求助、首次复习人数及首题→首次复习转化率，另给累计口径与口径说明；仅聚合计数、无账号明细，永久删除账号/错题后记录随之移除；`admin.html` 新增首日激活漏斗卡片与按日明细；`activation_funnel_test.py` 20 项、integration 197/197（含未登录 404 与聚合校验）、full 门禁全绿；已部署生产（main.py `58efb97a…b1669327`、admin.html `cd069b70…a0f7a044`，备份 `/opt/cuoti-backups/code-20270102-214204`，哈希一致，smoke 10/10，健康巡检 ok，未登录访问漏斗接口 404、后台页面含漏斗区块，10 分钟观察 10/10 ok） |
| W0-1 | 2027-01-02 | Wave 0：提交推送上一轮 Store 审计改动 | commit `31b03f5`，`origin/master` 同步 |
| W0-2 | 2027-01-02 | 24×7 巡检脚本 + 5 分钟 crontab + 单实例状态目录 | `ops/improvement/health_check.py`；`health_latest.json` ok |
| W0-3 | 2027-01-02 | 门禁脚本（static/quick/full）+ 隔离端口修复 | `ops/improvement/run_gates.sh full` 全绿；`GCL_TEST_VERIFY_PORT=8032` |
| W0-4 | 2027-01-02 | 完整回归基线 | security 89/89，integration 187/187，quick/sprint1 通过，globalization 75/75 |
| W0-5 | 2027-01-02 | AI 评测基线（smoke + full） | smoke 19/20（1 个归一化假阴性）；full 55/61（6 个均为归一化假阴性） |
| W0-6 | 2027-01-02 | 生产健康基线 | 登录 200/597ms；`cuoti`/`caddy` active；备份 8.4h；磁盘 10%；证书剩 67 天 |
| W1-1 | 2027-01-02 | 修复 AI eval 归一化假阴性并补离线回归 | `tests/ai_eval.py` 支持 dfrac/百分号/化学下标/xlongequal/空格双形态/中文标点；`ai_eval_normalize_test.py` 16 项 + 61 条基线答案全过；`run_gates.sh quick` 全绿 |
| B1-2 | 2027-01-02 | 引导提示升级路径（提示层数→worked example→同结构变式→已看解析） | 新增 `_guide_state` 状态机与 `GET /api/mistakes/{mid}/guide/state`、`POST /guide/worked-example`（`WORKED_EXAMPLE_SYSTEM`）、`POST /guide/variant`（复用独立复核变式）；`learning_events` 记录 `guide_message/guide_worked_example/guide_variant/guide_reveal_solution`（source=guide、hint_level/attempt_index/prompt_version）；完整讲解聊天自动标记“已看解析”；聊天区升级面板（换方式/看例题/做同类题/看完整解析/已看解析）+ 20 语言 5 条文案；AI eval 增至 179 题（新增 worked_example 模式与 3 条升级路径用例）；`guide_escalation_test.py` 17 项、`guide_escalation_ui_test.js` 14 项；full 门禁全绿；已部署生产（main.py `c6c3bfb1…7daa713`、index.html `555548de…f5147aa3`、20 语言词表聚合 `e6431ffd…5cbdcf`，备份 `code-20270102-204557`，哈希一致，smoke 10/10，健康巡检 ok，10 分钟观察 10/10 ok） |
| B1-1 | 2027-01-02 | 今日复习沉浸视图 + 首页完成环 | 新增 `review_sessions` 表、`GET /api/review/today`（计划/已完成/跳过/剩余/进度 + 待做队列）、`POST /api/review-sessions/today/complete`（收尾快照）；`/api/stats` 增加 `review_today`；首页完成环读取今日完成/计划并支持点击打开沉浸视图，今日条新增“开始今日复习”；沉浸视图支持先做→把握自评→做对/做错→反馈与解析折叠→下一题 / 跳过→收尾总结、ESC/焦点陷阱/移动端适配；20 语言新增 8 条文案；`today_review_test.py` 14 项、`today_review_ui_test.js` 18 项、security 91/91、integration 195/195、full 门禁全绿；已部署生产（main.py `3d90ed9f…43ce1217`、index.html `1fedd39f…d283042c5`、20 语言词表聚合 `2a887166…6a2f1fc13`，备份 `code-20270102-194437`，哈希一致，smoke 10/10，健康巡检 ok，10 分钟观察 10/10 ok） |
| D1-2 | 2027-01-02 | 管理员系统指标接口 | 新增 `request_log` 脱敏请求指标表（中间件写入）；`GET /api/admin/metrics` 汇总请求总量/4xx/5xx/P50/P95/P99/延迟/按路径/按天、API 子集、AI 观测、上传任务队列与上传请求、Store 订单聚合（无 token/raw）、备份新鲜度（`ops/cuoti-backup.sh` 写 `.backup_status.json`，>36h 过期）；`admin.html` 展示卡片；仅管理员可访问；`admin_metrics_test.py` 13 项、integration 195/195、full 门禁全绿；已部署生产（main.py `fcf65992…7048e9fc`、admin.html `91cbfc4d…dea1c653`、备份脚本 `6f9624d6…635e080`，备份 `code-20270102-184019`，哈希一致，smoke 10/10，健康巡检 ok，已运行新备份脚本生成 `.backup_status.json` 并验证 cuoti 可读，10 分钟观察 10/10 ok） |
| D1-1 | 2027-01-02 | `request_id` 中间件 + 结构化脱敏日志 | `main.py` 新增 `_request_id_ctx`/`_new_request_id`/`_log_structured` 与最外层 `request_context_middleware`：校验/生成 `X-Request-ID` 并回写响应头、记录脱敏 `http_request` JSON（method/路由模板/status/latency_ms/uid/error_type，无 query/header/body/raw error）、未处理异常返回 500 JSON+request_id；AI 调用写入关联 `ai_call` JSON；默认关闭 uvicorn 原始 access log（环境变量可恢复）；`request_logging_test.py` 12 项（含错误注入）与 integration 192/192、full 门禁全绿；隔离服务日志验证 1119 条 JSON、无敏感字段；已部署生产 main.py `f4908bd4…4de5a45a`，备份 `code-20270102-173840`，哈希一致，smoke 10/10，健康巡检 ok，生产 `/var/log/cuoti.log` 实测 request_id 关联日志，10 分钟观察 10/10 ok |
| W1-6 | 2027-01-02 | AI 纠错反馈归因与待复现清单 | `ai_feedback` 新增 `model_version/prompt_version` 并自动从 `ai_quality_log`/默认 prompt 捕获；`/api/admin/ai-feedback` 增加 by_model/by_prompt/by_target_reason/new_count/repro_queue/export_url；新增 `/api/admin/ai-feedback/export` CSV（防公式注入）与 admin.html 展示/导出；新增 `ops/improvement/feedback_triage.py`（DB/CSV/JSON → state/feedback/latest.md/json 待复现清单）；`LOOP_PROMPT.md` 增加每轮检查 `feedback_inbox.csv`；`ai_feedback_triage_test.py` 20 项；full 门禁全绿（security 90/90、integration 190/190）；本轮无新反馈导出文件；已部署生产（main.py `066ea966…17d95230`、admin.html `e131281b…595d4a7a`，备份 `code-20270102-163918`，哈希一致，smoke 10/10，健康巡检 ok，10 分钟观察 10/10 ok） |
| W1-5 | 2027-01-02 | AI 调用可观测性 | `ai_call_log` 表 + `_ai_chat_create` 统一封装 12 处 AI 调用：记录 kind/model/attempt/stream/ok/error_type(枚举)/latency_ms/prompt/completion/reasoning/total tokens/estimated_cost；不存 prompt/响应/异常原文；流式代理捕获最终 usage；管理端 `/api/admin/ai-observability` + `/api/admin/llm.observability` 聚合（p50/p95/失败分类/重试/成本）+ admin.html 展示；账号合并/删除清理；`ai_observability_test.py` 32 项、security 90/90、integration 189/189、full 门禁全绿；真实探针 4 条调用日志验证 token/延迟/成本；已部署生产（main.py `a6a064c8…743770`、admin.html `4023fcb0…e8a54ac`，备份 `code-20270102-154135`，哈希一致，smoke 10/10，健康巡检 ok，10 分钟观察 10/10 ok） |
| W1-4 | 2027-01-02 | 三态复核模型与“待核对”提示 | `main.py` 新增 `review_status=verified/needs_review/rejected`：低置信/分歧且有答案时返回 `needs_review`（`verified=false`，不隐藏不伪装），确定性硬伤/复核残缺仍隐藏；`parse_solution_json`/`_solution_usable` 兼容旧 verified 缓存；导出/讲解页与详情页增加“待核对”警告并替换误导性免责声明；20 语言词表补齐；`ai_quality_test.py` 新增状态/导出测试，新增 `review_status_ui_test.js` 16 项；full 门禁全绿；真实探针 2/2；已部署生产（main.py/index.html/export_render.js/20 语言词表，备份 `code-20270102-144240`，哈希一致，smoke 10/10，健康巡检 ok，10 分钟观察 10/10 ok） |
| W1-3 | 2027-01-02 | 确定性校验扩展：单位量纲 + 化学配平/元素守恒 | `main.py` 新增 `_unit_solution_issues` 与 `_chem_solution_issues`；`SOLUTION_VERSION=5`；`deterministic_checks_test.py` 30 项、`ai_quality_test.py` 全过；真实探针 4/4；full 门禁全绿；已部署生产 main.py sha256 `454c562d…f6310dea4`，备份 `code-20270102-134223`，smoke 10/10，健康巡检 ok，10 分钟观察 10/10 ok |
| W1-2 | 2027-01-02 | AI 评测集扩到 176 题并支持多模式评测 | 新增 115 题（9 学科/7 输入类型/10 模式/中英日阿/3 个提示注入对抗）；`ai_eval.py` 支持 full/chat/chat10/hint1-3/grade/locate/error_step 与 locale 上下文、`--coverage-json`；`ai_eval_dataset_test.py` 通过；9 题真实探针 9/9；覆盖率报告已存 |

## 阻塞 / 观察

- 生产管理员口令已更换（环境变量口令 401），不直接读取生产库或密钥文件；运营指标后续通过新增只读指标接口与本地测试/用户反馈获取。
- 下一轮候选（E1-1）：`main.py` 模块拆分第一批（storage/auth/ai_client）；Store 优化方案待用户确认后实施（支持页/原生 WebView2 预检需与待部署批次一起上线，listing 更新与提审必须另行确认）。
- C1-3 说明：FTS5 使用 trigram tokenizer + external content 触发器同步；>=3 字走 FTS5 短语查询（双引号转义），短词/旧库缺表/索引异常自动回退 LIKE；新增筛选参数 tag/error_tag/has_solution/mastered/source/date_from/date_to，前端复用现有 20 语言文案。代码已推送，生产部署待用户确认。
- D2-1a 说明：恢复/回滚脚本已可通过 `ops/README.md` runbook 使用；真实生产恢复/回滚演练仍需用户确认生产窗口后再做。
- D2-1b 说明：异地加密备份脚本与本地演练已完成（`ops/offsite_backup.py`、`tests/offsite_backup_test.py`、README runbook）；生产启用前需用户确认异地目标（挂载盘/对象存储）与口令文件保管方式，本机不保存生产口令。C1-3 生产部署仍待用户明确确认 `goodgoodstudy.cc` / `cuoti`。
- C1-2 说明：重新分析仅在文字上做，只更新 tag/analysis/subject，不改 mistake/classic；批改模式（graded）不能从文字推断错因，只允许保存文字；任何题干修改都会清空旧的答案解析、变式题、插图与插图文件，避免陈旧缓存；AI 失败/异常/额度耗尽均不落库并退款。
- C1-1 说明：漏斗由现有不可变记录按注册日 cohort 聚合推导（无需新增写路径）：`users.created_at`、`mistakes.created_at`、`chats` 用户消息/引导事件、`learning_events` review_right/wrong（旧数据回退 `variant_done_at`），全部按注册后 24 小时内计首日激活；仅管理员接口可查。
- B1-2 说明：worked example 用独立提示词不给原题最终答案；变式题复用现有独立复核门禁；`guide_reveal_solution` 在用户通过完整讲解查看答案时记录（result=watched），用于依赖度指标。
- B1-1 说明：跳过仅当天隐藏待做队列、保留原复习到期日；完成/做错按既有 FSRS 风格排期更新 due；`review_sessions` 保存当日聚合并在注销/删号时清理。
- D1-2 说明：`request_log` 仅保存 request_id/method/路由模板/status/latency/uid/error_type，不存 query/header/body；Store 指标不返回 purchase_token/raw/user_id。
- D1-1 说明：`UVICORN_ACCESS_LOG=1` 可恢复 uvicorn 原始 access log；默认用结构化 `http_request` 日志替代，避免 query 泄露。
- W1-6 说明：每轮循环检查 `ops/improvement/state/feedback_inbox.csv`（管理员从 /api/admin/ai-feedback/export 导出；不直连生产库）；本轮检查时该文件不存在，已记录“无新反馈导出”。
- W1-5 说明：成本为按可配置单价（`AI_COST_INPUT_PER_M`/`AI_COST_OUTPUT_PER_M`，默认 2/8 元每百万 token）的估算值，不是账单金额；观测数据只存脱敏元数据。
- W1-4 说明：`needs_review` 解答会展示但带显著“待核对”警告和专用免责声明；`rejected`（确定性硬伤/复核残缺）继续隐藏。不会把 `needs_review` 标成 `verified`。
- W1-3 说明：`SOLUTION_VERSION` 从 4 升到 5，部署后旧缓存解析会在下次使用时重新生成并通过新的单位/化学确定性校验。
- 评测全量真实基线尚未重跑：新增 176 题中仅对 9 道代表题做了真 API 探针（9/9）；下一轮可在预算内跑新 smoke 基线或结合提示词改动统一跑 full。

## 循环记录

- 2027-01-02 11:43 Wave 0 完成；准备进入 24×7 循环。
- 2027-01-02 11:54 第 1 轮 W1-1 完成：AI 评测归一化器修复并通过离线基线 61/61 回归与 quick 门禁；下一轮建议 W1-2（评测集扩到 150+ 题）。
- 2027-01-02 12:38 第 2 轮 W1-2 完成：评测集 61→176，补齐输入类型/交互模式/语言/提示注入对抗；9 题真实探针 9/9；quick 门禁全绿；下一轮 W1-3 确定性校验扩展。
- 2027-01-02 13:41 第 3 轮 W1-3 完成：新增单位量纲与化学方程式元素守恒确定性校验、独立单元测试 30 项与 AI 质量门禁回归、真实探针 4/4、完整门禁全绿；下一轮 W1-4。
- 2027-01-02 14:41 第 4 轮 W1-4 完成：三态复核模型、详情/导出/讲解“待核对”提示、19 语言补齐、UI/API 回归与真实探针 2/2；下一轮 W1-5。
- 2027-01-02 15:40 第 5 轮 W1-5 完成：统一 AI 调用观测（延迟/token/失败分类/成本估算）、管理端只读指标接口与面板展示、脱敏与清理；full 门禁全绿、真实探针日志验证；下一轮 W1-6。
- 2027-01-02 16:38 第 6 轮 W1-6 完成：反馈版本归因、管理聚合/CSV 导出、待复现清单脚本与循环检查机制；full 门禁全绿；下一轮 D1-1。
- 2027-01-02 17:38 第 7 轮 D1-1 完成：request_id 中间件、结构化脱敏日志、错误注入测试；full 门禁全绿（integration 192/192）；下一轮 D1-2。
- 2027-01-02 18:39 第 8 轮 D1-2 完成：管理员系统指标接口（请求/p95/5xx/AI/上传/Store/备份）、备份状态文件、admin 面板展示；full 门禁全绿（integration 195/195）；下一轮 B1-1。
- 2027-01-02 19:43 第 9 轮 B1-1 完成：今日复习沉浸视图、首页完成环、review_sessions 收尾、跳过语义与 UI/API 回归；full 门禁全绿（security 91/91、integration 195/195）；下一轮 B1-2。
- 2027-01-02 20:45 第 10 轮 B1-2 完成：引导提示升级状态机（hint→worked example→同结构变式→已看解析）、事件追踪、前端升级面板与 AI eval 补充；full 门禁全绿；下一轮 C1-1。
- 2027-01-02 21:42 第 11 轮 C1-1 完成：首日激活漏斗输出接口（注册/游客 cohort、24h 首题→首次复习转化率与累计口径）、管理后台漏斗卡片、隐私聚合校验；full 门禁全绿（integration 197/197）；下一轮 C1-2。
- 2027-01-02 22:50 第 12 轮 C1-2 完成：OCR 题干可编辑重分析接口与纯净题编辑 UI、自动清理旧派生缓存、上传部分失败仅保留失败项可重试、离线队列恢复回归；20 语言文案补齐；full 门禁全绿（integration 201/201、新 UI 20 项）；下一轮 C1-3。
- 2027-01-02 23:45 第 13 轮 C1-3 代码与测试完成：FTS5 trigram 索引+触发器与 LIKE 回退、7 个多维筛选参数、前端三筛选与 1100 题性能/搜索回归；full 门禁全绿（integration 206/206）；已提交推送 `d9cdd22`；**生产部署被 Claude Code 权限门禁拦截，等待用户确认部署目标 goodgoodstudy.cc / cuoti 后执行**。
- 2027-01-03 00:40 第 14 轮 D2-1a 完成（运维/文档/测试，无需部署）：新增数据库校验/恢复脚本与代码发布回滚脚本，本地 1500 题恢复 27ms、回滚 3ms、异常全部安全拒绝；static/quick 门禁全绿；C1-3 生产部署仍等待用户确认目标 goodgoodstudy.cc / cuoti；下一轮候选 D2-1b 异地加密备份（或用户确认后先部署 C1-3）。
- 2027-01-03 01:40 第 15 轮 D2-1b 完成（运维/文档/测试，无需部署）：GPG AES256 加密异地备份脚本、解密校验、保留清理、失败状态；本地 1500 题演练加密 720,896B→77,007B 校验通过（1,540ms）；static/quick 门禁全绿；下一轮候选：用户确认后部署 C1-3，否则 F1-1 WCAG axe 扫描。
- 2027-01-03 02:47 第 16 轮 F1-1 代码与测试完成：axe-core WCAG 2.2 AA 自动扫描 11 个场景零违规，修复对比度/aria-hidden 焦点/图片 alt/主题卡嵌套控件与触控目标/标签名不一致；full 门禁全绿；已提交推送（待确认后与 C1-3 一并部署）。
- 2027-01-03 03:47 第 17 轮 F1-2 完成（代码/测试/文档，部署待确认）：阿拉伯语 RTL 无溢出截图回归（桌面+移动 7 场景）、逻辑属性与 compare 滑块方向修复、20 语言术语表与母语抽检清单；full 门禁全绿；已提交推送。
- 2027-01-03 04:39 第 18 轮 G1-1 完成（纯方案文档，无需部署/未提交 Store）：支持网址+FAQ、WebView2 预检引导、ARM64 构建验证评估、20 语言 listing 优化与确认门禁；`store_plan_test.py` 16 项、static/quick 全绿；下一轮候选 E1-1。
