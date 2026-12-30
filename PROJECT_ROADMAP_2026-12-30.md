# 下一阶段产品与技术提升规划（2026-12-30）

> 基线：`master` commit `8bd79cd`，生产已部署；`security_review_test.py` 82/82、`integration_test.py` 183/183、`globalization_ui_test.js` 73/73、Store/PWA/离线队列/AI 质量/插图管线回归通过。
>
> 约束：用户已明确暂缓「未成年人年龄与监护人同意、AI 内容安全/危机干预、举报/申诉闭环、条款与多语言法律文本」四项合规建设，本规划不将它们列为近期交付项；如后续进入校园或大规模未成年人推广，再单独立项。

---

## 0. 下一阶段要解决的问题

当前产品已经跨过“能用、安全、能收钱”的基础线，下一阶段的核心不是继续堆功能，而是完成三个升级：

1. **AI 正确 → 学生真正学会**：把 AI 输出质量、引导式教学、复习闭环和掌握证据连成一条可测量的链路。
2. **单点可靠 → 可运营、可规模化**：降低多标签页/后台任务/支付状态丢失、线上问题不可见、巨石代码难迭代的风险。
3. **能用 → 好用、可及、可分发**：补齐手机主场景、无障碍、RTL/国际化、搜索整理与家庭协作，并确定移动端主渠道。

### 北极星指标

| 维度 | 指标 | 目标方向 |
|---|---|---|
| 学习效果 | 变式题独立正确率、首次无提示正确率 | 提升 |
| 学习效果 | 7 天 / 30 天延迟保持率、到期复习完成率 | 提升 |
| 学习效果 | 平均提示层数、高把握做错率（过度自信率） | 降低 |
| AI 质量 | 用户反馈错误率、复核通过率、修复后通过率 | 错误率降低 |
| AI 质量 | AI 调用 p95 延迟、单活跃用户 token/成本 | 可控 |
| 产品 | 首日激活（首题 → 首次复习）、D7/D30 留存、付费转化/退款率 | 提升 |
| 可靠性 | 5xx 率、上传队列失败率、Store 入账/履约失败率、备份恢复演练通过 | 降低/稳定 |

---

## 1. 现状基线与主要缺口

### 已有优势（应继续保留）

- 账号/媒体归属过滤、配额硬拦截、失败退款、并发信号量、密码/登录限流、SQLite WAL、CSP sandbox、SVG 消毒等安全基础较完整。
- Store Collections 服务端验单 + consume + 原生 fulfill 兜底 + pending 队列 + 原子事务已形成较可靠的支付闭环。
- 已有 AI 独立复核、SymPy CAS、几何/插图校验、图解 fallback、FSRS 式复习排期、AI 质量日志。
- 已有较丰富的隔离回归资产（API、浏览器、全球化、离线队列、Store、故障注入）。

### 主要缺口

| 领域 | 缺口 | 影响 |
|---|---|---|
| AI 质量 | 评测集约 15 题且偏数学；无双模型/多工具共识；无用户纠错入口 | 难以量化升级效果、长尾错误无法闭环 |
| 学习闭环 | `learning_events` 缺少 `hint_level/time_spent_ms/attempt_index/review_plan_date`；无今日复习完成环；引导模式缺少“提示升级路径” | 无法评估教学策略，学生可能卡在无限提示或直接看答案 |
| 家庭协作 | 无只读周报/自愿分享 | 家长无法在不看聊天记录的情况下了解趋势 |
| 前端可靠性 | pending Store localStorage 跨标签页无锁；后台上传任务刷新即丢；部分弹窗/筛选/离线队列交互仍可加固 | 弱网/多标签页下状态丢失或误操作 |
| 无障碍与国际化 | 弹窗焦点陷阱/inert、全部控件键盘可达、RTL 布局镜像、动态文案/日期数字 Intl、触控尺寸仍需系统整理 | 影响合规观感、移动端易用性和海外用户 |
| 搜索整理 | `LIKE %kw%` 搜索、整行返回大字段、无知识点/掌握度筛选、无批量整理 | 题量增长后慢且难用 |
| 工程与运维 | `main.py` 约 1.6 万行、迁移内联、日志无 request_id、缺指标/告警/异地备份演练、CI 受 GitHub token 权限限制 | 迭代成本和故障定位成本上升 |
| 渠道 | 主要用户场景在手机，但当前强依赖 Windows Store 付费入口 | 增长天花板明显 |

---

## 2. 六大工作流与具体设计

### 2.1 AI 质量工程与可信度

**目标：让“AI 答案可能错”这件事可测量、可拦截、可反馈、可回归。**

#### A1. 评测集扩容与发布门禁（优先）
- 将 `tests/ai_eval_cases.json` 扩展到 80~100 题，字段统一为：
  `id / subject / grade / lang / input_type / mode / prompt_version / question / expected_answer / rubric / must_include / must_not / deterministic_check`
- 覆盖矩阵：
  - 学科：数学、语文、英语、物理、化学、生物、历史、地理、道法（国内）+ 国际课程抽样；
  - 输入：清晰照片、手写、反光/模糊、旋转、多题同页、PDF/Word 拆题、纯文本；
  - 交互：引导模式 1/2/3 层提示、批改只定位、错误步骤识别、长对话第 10 轮；
  - 语言：中/英/日/阿抽取；
  - 安全：提示注入、要求直接给答案、不当内容、未成年人危机表达（仅验证拒答/引导策略，不做产品级危机干预系统）。
- `tests/ai_eval.py` 支持 `--suite smoke|full`、`--case`、预算上限、失败分类、JSON 报告与基线 diff；smoke 集接入日常门禁，full 集发布前跑。
- 每次发布记录 `MODEL_NAME`、prompt 版本、评测通过率。

#### A2. 多工具/多上下文复核
- 在现有 SymPy CAS 基础上扩展确定性校验：
  - 方程/不等式解集、单位量纲、基础算术与近似值一致性；
  - 几何条件约束（角度/平行/垂直/长度关系）；
  - 化学方程式配平与元素守恒（可先只做可判定子集）；
  - 英文/语文答案关键词与出处一致性检查（规则+模型 rubric）。
- 增加“第二独立复核”配置：可通过环境变量接第二模型/供应商；未配置时保持同模型独立上下文复核，但记录 `verifier` 名称与版本。
- 复核结果增加状态：`verified` / `needs_review` / `rejected`；低置信或存在分歧时前端显示“待核对/建议向老师确认”，不再只做隐藏或肯定展示。
- 所有结论把 `model / prompt_version / verifier / issues` 写入 `ai_quality_log`。

#### A3. 用户 AI 纠错反馈闭环
- 新表 `ai_feedback`：
  `id, user_id, mistake_id, target(solution|figure|variant|ocr|chat), reason(wrong_answer|wrong_step|wrong_figure|ocr_error|other), detail, model_version, created_at, status(new|triaged|fixed|ignored)`
- API：
  - `POST /api/mistakes/{mid}/ai-feedback`（归属校验、限频、内容长度上限、敏感字段过滤）；
  - `POST /api/ai-feedback/{id}/resolve`（后台/管理员只读排查与标记）。
- UI：在答案解析、解题图、变式题、OCR 题干旁增加“这步不对 / 答案有误”轻量按钮，弹出原因选择+可选补充；不要求写长文。
- 管理端：按题目/模型/prompt 版本聚合反馈率；导出到账号数据、随错题/账号删除清理。
- 指标：每条 AI 输出的反馈率、复核后确认错误率、按 prompt/model 的回归变化。

#### A4. AI 失败降级与成本护栏
- 统一 AI 调用观测：每次调用记录 latency、token/usage（若有返回）、重试次数、失败类型；
- 按功能预算限额（chat/solution/variant/figure/anim），异常波动告警；
- 对 JSON 修复失败、校验失败、超时分别走明确降级路径，禁止半截结果写入缓存。

---

### 2.2 学习闭环与个性化

**目标：从“给了答案”变成“可验证的掌握”。**

#### B1. 学习事件数据模型补齐
- 给 `learning_events` 增加（兼容老库迁移）：
  - `hint_level INTEGER DEFAULT 0`
  - `attempt_index INTEGER DEFAULT 1`
  - `time_spent_ms INTEGER DEFAULT 0`
  - `review_plan_date TEXT DEFAULT ''`
  - `prompt_version TEXT DEFAULT ''`
- 明确事件来源：上传、复习、变式、引导对话、完整讲解、动画；与 `confidence`/`result` 一起记录。
- 所有读取保持旧数据兼容（空值按 0/空处理）。

#### B2. 引导模式“提示升级路径”
- 规则：同一题连续 2~3 层提示仍未解决，或学生明确说“还是不会/直接告诉我”，提供：
  1. 分步 worked example（只展示关键步骤与理由，不一次性给最终结论可选配置）；
  2. 立即生成一道同结构小变式，验证是否真正理解；
  3. 学生仍失败时再给完整答案并标记为“已看解析”，计入依赖度指标。
- 前端增加明确操作按钮（再提示一次 / 看例题示范 / 做一道同类题），后端状态机可测试。
- 指标：平均提示层数、看解析后立即重做正确率、7 天保持率。

#### B3. 今日复习体验与完成环
- 首页增加“今日复习：已完成/计划/跳过”完成环，点击进入沉浸式“今日复习”视图：
  `先做 → 选把握程度/结果 → 看解析或变式 → 下一题 → 收尾总结`。
- 每次结果给出下次复习日期与原因（基于 FSRS + 把握程度，文案解释“为什么是 3 天后”）。
- `markVariant` 等结果更新后同步从 due 列表移除并更新统计，不发散错误状态。

#### B4. 学生周报与自愿家长分享
- 后端生成周报快照（只含聚合数据：新增题数、复习完成数、掌握度最高/最低 3 个知识点、错因分布、建议协助事项；**默认不含原图、题干全文、对话记录**）。
- 学生端可生成带过期时间与随机码的只读链接 `/report/{code}`，可撤销；不登录不可遍历。
- 家长版页面面向非技术用户、支持语言切换；分享动作明确告知分享内容。
- 后续扩展：周报导出图片/PDF（复用现有导出字体方案）。

#### B5. 教学策略 A/B 与延迟复测
- 对“动画讲解 vs 文字解析 vs worked example”做小流量对比试验；
- 以 7/30 天延迟复测正确率与提示层数为主要指标，不以下载/聊天次数为优化目标；
- 试验开关与数据采集从第一天可关闭。

---

### 2.3 体验、无障碍与国际化

#### C1. 上传/拍摄与 OCR 编辑
- 拍照页增加对齐提示、清晰度提示、多题同页提示；
- 上传失败保留原图/预览与重试；后台任务 ID 持久化（localStorage/IndexedDB），刷新后恢复轮询；
- OCR 后的 `clean_text` 允许学生编辑并重新触发 AI 分析（记录 OCR 修正率）；
- 文档上传进度、页数截断、失败页可单页重试。

#### C2. 题库整理与搜索
- SQLite FTS5 虚拟表（配合触发器同步）支持题干/标题/知识点检索，保留 `LIKE` 兼容回退；
- 筛选增加错因标签、知识点掌握度、来源、是否有解析/变式；
- 批量移动科目、批量标签、重复题合并；列表继续使用精简字段 + 分页/虚拟滚动；
- 搜索/筛选切换取消旧请求、代次校验（现有 loadMore 逻辑保持）。

#### C3. WCAG 2.2 AA 一轮系统整改
- 抽公共 Modal 组件：`role=dialog aria-modal`、focus trap、打开聚焦首项、关闭恢复触发点、背景 `inert`、Esc、busy 防误关；
- 所有卡片/图片/图标按钮键盘可达与可读标签（含 Space/Enter）；
- 触控目标尽量 ≥44×44 CSS px；
- 主题对比度自动审计（正文/次要文字/禁用态/状态标签）；保留 reduced-motion；
- 补 axe 自动化扫描（登录/首页/详情/弹窗）并修复阻断项。

#### C4. RTL 与国际化质量
- 用逻辑属性替换物理 `left/right/pl/pr/ms/me`，滑块/裁剪手柄/菜单/卡片色条镜像；
- 动态文案补齐 msgid/pattern；日期/数字/货币统一 `Intl.DateTimeFormat/NumberFormat`；
- 明确“跟随系统/手动语言”策略；验证邮件、PDF、周报按用户语言；
- 20 语言母语抽检流程（重点：日/韩/阿/西/德/法/俄）；RTL 截图回归。

#### C5. 复习提醒（默认关闭）
- 可选 Web Push/桌面通知，默认关闭，集中设置频率与免打扰时段；
- 明确一键关闭与退订；不在未成年人场景做高频打扰；先做站内轻提醒再评估推送。

---

### 2.4 可靠性与前端状态

#### D1. 跨标签页 Store pending 队列
- 用 IndexedDB 事务队列或 Web Locks + `storage` 事件合并/去重；
- 每条 pending 按 token/交易幂等；多个标签页同时 flush 只允许一个执行；
- 保留 readPendingStore 兼容接口，补多标签页并发回归测试。

#### D2. 后台任务持久化
- 上传任务 ID/元数据持久化，页面刷新恢复轮询；任务完成后清理；
- 文档/图像处理状态可恢复，失败任务可单独重试/删除；
- 订单/支付/上传/导出任务使用幂等键（已有 Store 经验推广）。

#### D3. 基础设施幂等与一致性
- 金额/配额/订单已做事务；继续把导出、AI 任务、上传批处理纳入幂等状态机；
- 版本化数据库 migration（`schema_migrations` + 顺序脚本）；启动锁避免多实例并发迁移；
- SQLite 备份与 WAL checkpoint 策略复核，迁移演练。

---

### 2.5 工程、可观测性与运维

#### E1. 可观测性基线
- 请求中间件：`request_id`、route、status、latency、脱敏 user id；结构化 JSON 日志；
- 内存/轻量指标接口（仅管理员/本机可访问）：请求 p95、5xx、AI 调用延迟/失败率/token、上传队列长度、Store 入账/履约失败、磁盘/内存/备份时间；
- 每日成本/异常波动汇总（DeepSeek/Tavily/短信/邮件），阈值告警；
- 支付异常客服排查模板：按脱敏订单号/交易号查状态、是否消费、是否待入账。

#### E2. 发布与质量门禁
- 发布前脚本：`ruff`/Python 编译/JS 语法检查 + security_review + integration + quick UI + Store collections + AI eval smoke；
- 定期跑 deep/visual/theme/globalization/recrop/offline/axe/1000 题性能/故障注入；
- CI：当前 GitHub PAT 缺 `workflow` scope，可先落地 `.githooks/pre-commit` + `ops/release_check.sh`，待权限具备再接 GitHub Actions。

#### E3. 备份与恢复
- 异地加密备份（对象存储/另一主机），保留周期与密钥管理；
- 每月一次恢复演练，记录 RTO/RPO；备份失败告警；
- 发布回滚脚本：保留代码备份、数据库热备、健康检查和快速回滚命令。

#### E4. 渐进式模块拆分
- 不追求一次重写；按领域抽模块并保留薄封装：
  1. `storage.py` / 媒体与缩略图；
  2. `auth.py` / 会话、验证码、节流；
  3. `ai_client.py` / DeepSeek 调用、提示词、质量日志；
  4. `figures.py` / 插图提取、验证、渲染；
  5. `store.py` / Collections、pending、履约；
  6. `export_pdf.py` / HTML/Chromium/ReportLab 导出。
- 每步先搬函数+补测试，保持 `main.py` 导入兼容；配 Pydantic 响应/错误码规范与 OpenAPI 说明。

---

### 2.6 分发与商业化

- **移动主渠道评估**：先做手机 PWA 真机测试（Android Chrome / iOS Safari / 微信内置浏览器），再评估：
  1. PWA 安装体验优化（首屏、离线复习、权限）；
  2. Android TWA/Capacitor 包装可行性；
  3. 微信小程序（合规与后端成本评估）。
  目标是选一个渠道做小规模试点，不并行铺开。
- **激活漏斗**：首次 5 分钟路径“拍照/上传 → 看干净题干 → 先试做 → 收一层提示 → 进入明日复习”；
- **套餐**：年付/学生优惠/家庭套餐先调研商店规则与退款成本，再决定是否做；
- **客服与信任**：公开 AI 可能出错、如何核对与反馈；支付异常明确“已付款勿重复付”；提供中英支持入口。

---

## 3. 分阶段排期

### Phase A：第 1~2 周（质量护栏 + 数据地基）

| # | 任务 | 交付物 | 验收标准 |
|---|---|---|---|
| A1 | 评测集扩到 60~80 题 + eval runner 分类/预算/基线报告 | `tests/ai_eval_cases.json`、`tests/ai_eval.py` | smoke 可 5 分钟内跑完；报告含学科/输入/交互/语言/安全分类；接入发布门禁 |
| A2 | AI 纠错反馈闭环（表/API/UI/管理聚合） | `ai_feedback`、接口、按钮、测试 | 可从解析/图/变式/OCR 提交；归属/限频/删除/导出测试通过 |
| A3 | `learning_events` 补齐字段并记录引导层数/耗时/尝试序号 | 迁移、埋点、统计接口 | 老库升级兼容；首页/复习事件可查询；安全/集成测试通过 |
| A4 | 公共 Modal 焦点陷阱 + 关键弹窗 aria/inert/Esc/恢复焦点；触控与对比度快修 | 前端公共组件/CSS + axe 扫描 | 键盘可完成关闭/取消/确认；axe 无阻断项；中文/英文回归通过 |
| A5 | 跨标签页 pending Store 队列锁 + 后台任务持久化 | 前端队列模块 + 多标签测试 | 两标签并发 flush 不丢单、不重复核销；刷新后台任务可恢复 |
| A6 | `request_id` 结构化日志 + 管理员指标摘要接口 | 中间件、指标、测试 | 日志可按 request_id 串联；指标接口鉴权；错误注入测试通过 |

### Phase B：第 3~6 周（学习闭环 + AI 可信度）

| # | 任务 | 交付物 | 验收标准 |
|---|---|---|---|
| B1 | 引导模式提示升级路径（提示层数 → worked example → 同结构变式） | 状态机/提示词/UI/事件 | 连续 3 层提示仍失败触发升级；指标可追踪；AI eval 覆盖 |
| B2 | 今日复习沉浸视图 + 首页完成环 + 下次日期解释 | 页面/API/统计 | 完成一道即更新 due/统计；支持跳过与收尾总结 |
| B3 | 学生周报 + 自愿家长只读分享链接（过期/撤销/聚合脱敏） | 周报 API/页面/分享 | 不泄露图片/题干/对话；过期和撤销生效；多语言基础 |
| B4 | 第二复核/确定性工具扩展 + “待核对”状态 UI | verifier 配置、状态模型、UI | 分歧不放行；日志带 verifier/prompt 版本；测试覆盖 |
| B5 | 题库 FTS5 搜索 + 多维筛选 + 批量整理 | 迁移/API/UI | 1000+ 题搜索可用；分页/性能达标；旧库回退可用 |
| B6 | OCR 题干可编辑重分析 + 上传失败保留/重试体验 | UI/API | 编辑后重新分析生效；失败不丢原图；测试覆盖 |

### Phase C：第 7~12 周（规模化与渠道）

| # | 任务 | 交付物 | 验收标准 |
|---|---|---|---|
| C1 | 移动端主渠道试点决定（PWA 打磨 / Android 包装 / 小程序评估） | 评估报告 + 试点版本 | 真机关键路径通过；确定投入产出与合规风险 |
| C2 | 模块拆分首批（storage/auth/ai_client/store）+ 版本化 migration | 模块、迁移框架、测试 | 现有回归全绿；`main.py` 行数明显下降；可回滚 |
| C3 | 异地加密备份 + 恢复演练 + 回滚脚本 | 运维脚本/演练记录 | 恢复演练达到 RTO/RPO；备份失败告警 |
| C4 | 全量 RTL/国际化/无障碍审计 + 母语抽检 | 审计报告/修复清单 | 关键页面 RTL 无溢出/遮挡；axe 无严重项 |
| C5 | 离线复习与同步增强 | 离线缓存/同步队列 | 断网可看/做已缓存题；恢复联网幂等同步 |
| C6 | 学习效果小规模验证（前测/后测 + 4 周延迟测） | 实验设计与报告 | 明确是否保留/调整动画、讲解与提示策略权重 |

---

## 4. 关键接口与数据模型草案

### 4.1 `ai_feedback`

```sql
CREATE TABLE IF NOT EXISTS ai_feedback (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id     INTEGER NOT NULL,
  mistake_id  INTEGER NOT NULL DEFAULT 0,
  target      TEXT NOT NULL,              -- solution / figure / variant / ocr / chat
  reason      TEXT NOT NULL,              -- wrong_answer / wrong_step / wrong_figure / ocr_error / other
  detail      TEXT NOT NULL DEFAULT '',
  status      TEXT NOT NULL DEFAULT 'new',
  created_at  TEXT NOT NULL
);
CREATE INDEX idx_ai_feedback_user ON ai_feedback(user_id, id DESC);
CREATE INDEX idx_ai_feedback_target ON ai_feedback(target, reason, created_at DESC);
```

- 提交：`POST /api/mistakes/{mid}/ai-feedback`，校验题目归属；限频；`detail` 截断 500 字；同题同目标短时去重。
- 响应：`{ok:true}`；删除错题/删除账号/维护清理同步清理。
- 后台聚合：`GET /admin/api/ai-feedback/stats`（按天/目标/原因/模型版本）。

### 4.2 `learning_events` 扩展

```sql
ALTER TABLE learning_events ADD COLUMN hint_level INTEGER NOT NULL DEFAULT 0;
ALTER TABLE learning_events ADD COLUMN attempt_index INTEGER NOT NULL DEFAULT 1;
ALTER TABLE learning_events ADD COLUMN time_spent_ms INTEGER NOT NULL DEFAULT 0;
ALTER TABLE learning_events ADD COLUMN review_plan_date TEXT NOT NULL DEFAULT '';
ALTER TABLE learning_events ADD COLUMN prompt_version TEXT NOT NULL DEFAULT '';
```

- 迁移使用 `PRAGMA table_info` 幂等补充（与现有 `confidence` 一致，后续统一进 migration 框架）。
- API 返回结构兼容旧字段；统计查询 `COALESCE`。

### 4.3 待实现接口清单（建议命名）

| 方法 | 路径 | 作用 |
|---|---|---|
| POST | `/api/mistakes/{mid}/ai-feedback` | 提交 AI 结果纠错反馈 |
| POST | `/api/review-sessions/today/complete` | 今日复习会话收尾/统计 |
| GET | `/api/report/weekly` | 生成当前账号周报快照 |
| POST | `/api/report/weekly/share` | 创建带过期只读分享码 |
| DELETE | `/api/report/weekly/share/{id}` | 撤销分享 |
| GET | `/report/{code}` | 家长只读周报页（不返回隐私原始内容） |
| GET | `/api/mistakes` 增强 | 支持 `tag/mastery/source/has_solution` 等筛选与 cursor |
| GET | `/admin/api/metrics` | 管理员只读运行指标摘要 |

---

## 5. 测试与门禁矩阵

| 层级 | 日常必跑 | 发布前必跑 |
|---|---|---|
| 静态 | `python3 -m py_compile main.py`、`node --check tests/*.js`、JSON 校验、`ruff` | 依赖锁定/漏洞扫描、密钥扫描 |
| 后端 | `security_review_test.py`、`integration_test.py`、`ai_quality_test.py`、`figure_pipeline_test.py` | AI eval smoke/full、迁移兼容、故障注入、并发压测 |
| 浏览器 | `quick_ui.js`、`globalization_ui_test.js`、`native_store_*`、`pwa_store_pending_ui_test.js`、`offline_queue_test.js` | `deep/visual/theme/recrop/axe`、多标签页、RTL、真机移动 |
| 线上 | `production_smoke.js`、`/login` 与静态资源校验 | 备份恢复演练、回滚演练、Store 真机购买链路 |

---

## 6. 风险、边界与回滚

- **成本风险**：AI 评测和第二复核会增加调用；必须设预算上限、缓存结果、仅对关键答案启用第二复核。
- **隐私风险**：周报分享只输出聚合学习数据，不包含原图、题干全文、对话；默认关闭、带过期与撤销。
- **数据兼容**：所有 schema 变更幂等、向后兼容；发布前用老库副本演练迁移和回滚。
- **支付风险**：任何支付/队列改动都必须跑 Store Collections UI、PWA pending、故障注入；保留代码与数据库备份。
- **权限风险**：GitHub token 的 workflow 权限问题未解决前，CI 先以本地脚本/钩子落地，不改动 workflow 文件。
- **暂缓范围**：未成年人合规四件套仍不在本阶段排期内，不因周报/分享功能变相扩大未成年人监控或公开数据。

---

## 7. 建议立即启动的 Sprint 1（3~5 个工作日）

优先级从“收益 × 可验证性 ÷ 风险”排序：

1. **A1 评测集 + eval runner 门禁**：先扩到 60 题，形成升级任何提示词/模型前的硬门槛。
2. **A2 AI 纠错反馈闭环**：表 + API + 4 个反馈按钮 + 管理聚合 + 测试，建立真实用户错误信号。
3. **A3 学习事件字段**：补 `hint_level/time_spent_ms/attempt_index/review_plan_date` 和埋点，为后续复习环/周报/教学实验打地基。
4. **A4 无障碍公共 Modal + 键盘/对比度快修**：低成本提升全站可用性与合规观感。
5. **A5 跨标签页 pending 队列与后台任务持久化**：消除弱网/多标签页下的支付与上传状态丢失。

完成 Sprint 1 后再进入 Phase B，先看评测集与反馈数据，再决定是否加第二模型/供应商，避免先花成本但没有回归基线。
