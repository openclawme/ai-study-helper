# 产品与技术评估报告

- 评估日期：2026-12-30
- 评估对象：`/home/admin/gcl`，`master` 分支（HEAD `322b728`），含网页 PWA、FastAPI 后端、Windows WinForms/WebView2 原生壳、Store Collections 内购链路
- 评估方式：只读源码审阅、测试/运维资产清点、竞品与学术研究调研、关键数据流推演
- 说明：本次只新增本评估报告，没有修改代码、配置或生产数据；前一轮 `PROJECT_REVIEW_2026-12-26.md` 中的发布阻断项已基本修复，本报告不重复已关闭的问题，重点看当前产品力、学习效果、AI 质量、体验、工程与合规的下一个阶段。

---

## 0. 结论摘要

### 总体判断

这是一个**产品理念清晰、学习设计有研究依据、工程护栏明显强于同类个人项目**的 AI 错题本。它最有价值的差异化不是“拍照搜答案”，而是：

> 拍照录题 → 去手写/去红笔 → 先自己重做 → 引导式 AI 答疑（不直接给答案）→ 独立复核的变式题与参考答案 → 图形/动画讲解 → 间隔复习 → A4 打印重做卷。

同时，项目已具备多账号隔离、额度体系、Collections 服务端购验、AI 复核、媒体生命周期治理、非 root 部署、备份、20 种语言和较完整的自动化回归，这在国内同类“错题本 App”里不常见。

但距离**规模化收费、校园/家长场景、面向全球未成年人长期运营**仍有明显差距。当前最值得补齐的不是再加一个大功能，而是：

1. **先堵成本/权益/隐私漏洞**：导出答案解析和重裁 `reprocess` 存在不扣额度的 AI 调用；Collections 权益未绑定站内账号、consume 把 409/insufficientQuantity 当成功、待入账补记可能匹配旧订单；体验账号退出登录未清 guest resume token。这些问题直接关系付费与成本。
2. **学习结果闭环**：记录并展示“今天排了多少、实际完成多少、是否真的会了”，而不只是记录 AI 产出了什么；同时修复 due 列表刷新与列表/对话加载失败误显示为空态。
3. **AI 质量的第二道防线**：目前生成与复核使用同一模型，黄金评测集约 15 题且以数学为主；需要跨模型/工具复核、分科评测、用户纠错回流。
4. **未成年人安全与合规**：缺少年龄门/监护人同意机制、内容安全与危机干预策略、举报/申诉闭环，以及 20 种语言下完整的法律文本与数据处理说明。
5. **触达渠道、可维护性与可观测性**：付费入口只在 Microsoft Store，核心学生在手机端；`main.py` 1.57 万行、`index.html` 9,250 行，缺少 CI、类型检查、结构化监控与异地备份；单机 SQLite 架构适合早期，不宜直接支撑校园规模。

### 评分卡（10 分制，主观综合评估）

| 维度 | 分数 | 简评 |
|---|---:|---|
| 产品定位与差异化 | 8.5 | “AI 脚手架而非答案机器”的定位清晰，拍照/去红笔/打印/复习闭环完整 |
| 学习设计与教育证据 | 8.0 | 先试后学、引导提示、批改只定位、变式复核、FSRS 风格调度都有依据；学习结果测量仍弱 |
| AI 质量与可靠性 | 7.5 | 生成→复核→修复、CAS/几何校验、图形视觉复核很强；同模型复核与评测覆盖仍是瓶颈 |
| 安全、隐私与数据生命周期 | 7.5 | 归属校验、媒体治理、fail-closed 购验、备份、非 root 运行明显优于平均；但发现不扣额度 AI 路径、Collections 跨账号复用、guest 退出残留等 P1 |
| 用户体验与无障碍 | 7.0 | 视觉与主题完成度高、移动端有适配；但卡片鼠标专属、弹窗焦点/Escape、对比度、RTL 与失败态仍需打磨 |
| 工程与可维护性 | 7.0 | 测试资产丰富、问题导向注释极佳；但单文件巨石、无 CI、迁移与部署耦合是长期风险 |
| 全球化与合规 | 6.5 | UI 20 语言、RTL、Store 多语言到位；法律文本/数据跨境/未成年人同意/区域课程适配不足 |
| 增长与分发 | 5.5 | Windows Store 单一付费渠道，缺 iOS/Android/微信小程序与推送提醒，获客/留存链路偏弱 |

**一句话结论：** 现在是一个“值得继续投入、适合小规模付费验证”的强 Beta/早期产品；下一阶段应从“功能正确”升级到“学习效果可度量 + AI 质量可证明 + 未成年人可放心 + 多渠道可增长”。

---

## 1. 市场和竞品：同类产品都在怎么做

### 1.1 市场分层

| 类型 | 代表产品 | 核心能力 | 对本项目的启示 |
|---|---|---|---|
| 间隔重复/记忆 | Anki（FSRS-6 默认调度）、RemNote、AnkiDroid | 长期保持、离线优先、FSRS 调度、社区牌组/插件生态 | 调度不是摆设：要用校准指标和完成率验证；复习体验要轻、快、可离线 |
| AI 学习卡片/题库 | Quizlet、Knowt、Notion AI、StudyFetch | 笔记/PDF→卡片、练习测试、AI 问答、分享题库 | Knowt 用免费+AI 生成抢 Quizlet 用户；内容/题库和低门槛导入是增长杠杆 |
| 引导式 AI 导师 | Khanmigo、Eedi、Kyron Learning | 教师/家长可见对话、苏格拉底式提示、分步反馈、班级工具 | 透明度和成人可见性是 K-12 的信任基础，也是隐私争议来源；需要可配置的家长摘要而非全量监视 |
| 拍照解题/搜题 | Photomath、Gauth、Mathway、Microsoft Math Solver | OCR/公式识别、逐步解答、拍照即得答案 | 强在识别与速度，弱在“学会”；本项目应坚持先试后答，同时把 OCR/公式纠错做得和它们一样顺 |
| 国内错题本/扫描 | 橙果错题本、试卷宝、夸克扫描、作业帮等 | 拍照擦除手写/红笔、批量框选、按科目整理、组卷导出/打印、学情报告 | 打印和“还原空白卷”是刚需；国内产品普遍 AI 辅导深度浅或学情分析弱，本项目 AI 辅导更强，但移动端/获客弱 |

> 竞品信息来自公开商店页与媒体评测，价格/功能会变化；这里只提炼产品做法，不作为法律或采购依据。

### 1.2 头部产品的共同做法

1. **复习算法可解释、可回测**：Anki 从 SM-2 迁移到 FSRS 系列，用海量真实复习日志评估 Log Loss / RMSE 校准。当前项目已有 FSRS 风格的稳定性/难度/目标保持率和 `ops/fsrs_backtest.py`，方向对，但还没有把回测结果变成默认参数与用户可见的“为什么今天复习”。
2. **AI 导师不是“更聪明的搜题”**：Khanmigo 从早期强调“永不直接回答”的纯苏格拉底提问，逐步加入“先鼓励尝试 → 给提示 → 仍失败时给 worked example”的路径，因为长时间追问会让学生沮丧流失。项目目前引导模式设计正确，但“连续答不出时的升级路径”和“什么时候该给完整示例”还缺少明确策略。
3. **结果和过程都要有数据**：头部学习产品会区分“看了/做了/做对了/隔几天还会不会”，而不仅是内容生成量。当前项目已记录 `variant_result`、`learning_events`、confidence、稳定性/难度，但缺少每日复习完成率、延迟保持、提示依赖度等核心指标。
4. **低摩擦输入 + 可打印输出**：国内错题本的核心留存点是“拍完能干净打印”，AI 只是加分项。项目的去红笔、整页图、不规则重裁、插图提取/重画、A4 导出是很强的组合，但只在 Windows 原生壳/网页端触达，离学生手机拍照场景仍远。
5. **家长/教师视角**：Khanmigo 把“成人可见”作为安全和信任卖点，但也因此被批评为监视。更好的做法是**学生自愿分享的结构化周报**（掌握度、错因、复习完成率、异常提示），而不是默认开放全部原图和对话。

---

## 2. 研究证据：哪些设计有依据，哪些需要验证

| 研究/证据 | 核心结论 | 与本项目对照 | 建议 |
|---|---|---|---|
| Dunlosky et al. (2013) 学习技术综述 | **提取练习 + 分散练习**效用最高；重读/划线/总结效用低 | 先做变式题再记录结果、复习排期、默认收起错因分析，都符合 | 把“做出来”设为唯一掌握证据；弱化“看讲解”动画的默认权重 |
| Bastani et al. (PNAS 2025) 高中数学 RCT | 无护栏 GPT-4 练习时提升 48%，但无 AI 考试反而 **低 17%**；带教师护栏的 GPT Tutor 消除了负面但未提升迁移 | 项目的引导模式、批改只定位、先自己试是正确护栏 | 必须测“无 AI 延迟测”，别只看练习时正确率或满意度 |
| Kestin et al. (Scientific Reports 2025) 哈佛物理 RCT | 经过研究型提示脚手架设计的 AI 导师，短期测试收益高于主动学习课堂；但样本 194 人、仅两节课、无延迟保持测试 | 说明“好设计”的 AI 导师有上限很高；也提醒短期效果不能当长期效果 | 用延迟 1 周/1 月复测验证；不要因为短期流畅就加大动画/直接讲解 |
| Kapur (2008) Productive Failure；Koedinger & Aleven (2007) Assistance Dilemma | 先独立尝试再教学更利于概念理解；帮助要随能力动态退出 | “先说说卡在哪一步”“没思路按钮”、引导模式 | 加入“连续 2~3 层提示仍失败 → 给 worked example → 再让学生重做”的显式升级路径 |
| MathTutorBench (EMNLP 2025)、MMTutorBench (2025) | 解题能力强不等于会辅导；学生错误定位/纠错是最难环节之一；长对话中教学能力下降 | 项目已有独立复核和批改模式，但生成/复核同模型，且无公开辅导 benchmark | 把“定位学生第一处错误、纠错后给下一步”作为核心评测任务；跨模型复核 |
| FSRS-6 benchmark（~3.5 亿条 Anki 复习记录） | 校准 Log Loss 上 FSRS-6 显著优于 Anki SM-2 变体；但 workload 收益依赖目标保持率与参数拟合 | 项目已有轻量 FSRS 风格模型 + 回测脚本；尚未使用完整 FSRS-6 权重/在线拟合 | 用 `fsrs_backtest.py` 在真实复习事件上校准；达到样本阈值后切换 FSRS-6 或定期拟合个人参数 |
| Common Sense Media (2024) K-12 生成式 AI 白皮书；中国《向未成年人提供生成式人工智能服务安全指引》(2025) | 学生数据、同意、内容安全、过度依赖、透明度是 K-12 AI 核心风险；未满 14 岁个人信息属于敏感信息，需监护人同意与专门规则 | 隐私政策已写明未满 14 岁需监护人同意，也有导出/注销，但缺少年龄识别、监护人同意流程、内容安全/危机干预与举报机制 | 上正式校园/全球推广前补齐未成年人模式、监护人同意、AI 内容安全与举报反馈闭环 |

### 研究证据对本项目的三个直接判断

1. **方向正确**：先试后答、批改只定位、引导提示、变式题独立复核，都对准了“防止虚假精通”，不是普通搜题 App 的堆功能。
2. **还缺实验闭环**：目前证明的是“AI 输出经过了二次复核”，还没有证明“学生用了之后在无 AI 条件下保持更好”。建议选 20~50 个真实用户做 4 周左右的前测/后测 + 延迟测，对比“正常使用 vs 只看讲解”或“引导模式 vs 完整解答”。
3. **同模型复核有上限**：让同一模型再答一次能减少一部分低级错误，但共享同一训练分布的错误会一起错。下一阶段应引入**不同模型/供应商的复核者**，对数学/物理/化学加确定性工具校验，并将用户“这步不对”的反馈纳入回归集。

---

## 3. 当前项目真正值得保留的优势

1. **产品克制与教育立场明确**：不追求“拍照秒出答案”，引导模式、批改模式、找茬 AI、先写“我试到哪一步”都围绕防止虚假精通；这是最难被竞品快速复制的部分。
2. **AI 输出质量门禁比较扎实**：参考答案/变式题有生成→独立复核→带意见重试；数学题有 CAS 检查；插图有结构化 spec、几何约束校验、渲染后视觉复核；图形失败可退回原图裁剪；质量流水 `ai_quality_log` 可用于回溯。
3. **安全与数据生命周期意识强**：媒体按归属鉴权、账号删除/导出覆盖媒体清单、回收站 30 天、维护清理统一媒体清单、限流持久化、密码策略、Store Collections 服务端购验、fail closed、非 root systemd 加固、SQLite WAL、备份脚本，这些在前次评审后明显上了一个台阶。
4. **功能闭环完整**：照片/文档导入、去红笔、批改、经典题/错题双轨、变式题、对话/流式、动画、插图圈选/重裁/重画、PDF/Word 导出、离线队列、多账号、管理员后台、20 语言 + RTL 基础、Windows Store 原生壳。
5. **工程资产与回归意识**：已有 API 集成、快速/深度/视觉/主题/全球化/离线/重裁/Store Collections 等测试脚本，测试中保留了具体问题描述和回归用例；这在同类项目中很少见。
6. **文档与运维手册开始成形**：README、DEPLOY、STORE、GLOBALIZATION、ops 目录、requirements.lock 已具备，后续只需保持与代码同步。

---

## 4. 当前问题与风险清单

> 级别定义：P0 发布/数据/资金阻断；P1 高概率造成付费、学习效果、隐私或安全损失；P2 影响可用性、成本、合规或长期维护；P3 体验/文档/工程细节。
> 结论：前一轮 `PROJECT_REVIEW_2026-12-26.md` 的 P0/P1 已基本修复，本轮**未发现可直接无鉴权接管服务器或读取他人数据的新 P0**；但发现多项 **P1 级成本/权益/数据/可用性问题**，应在下一轮优先清理。

### 4.1 付费、AI 成本与权益边界（优先修）

| ID | 级别 | 问题与证据 | 复现场景/影响 | 建议 |
|---|---|---|---|---|
| B-1 | P1 | **导出「答案与解析页」生成 AI 解析不走额度、无全局并发上限**。`main.py:15374-15379` 调 `ensure_solutions`；`main.py:3470-3484` 每请求起 4 线程并发；`main.py:3356-3448` 每题 2~6 次 LLM 调用；全文件 `quota_take` 调用点不含该路径 | 任意已登录用户（含体验账号、额度为 0）反复导出未生成解析的题，每次最多 30 题 × 4 并发 × 生成/复核/修复，持续烧 DeepSeek 费用并挤占 AI 线程 | 每生成一道解析先扣额度（如 `chat`）失败退回；限制 guest；加全局 AI 信号量 + 每用户并发/频率限制；补集成测试 |
| B-2 | P1 | **圈选重裁 `reprocess` 与自动插图提取不扣额度**。`main.py:14656-14693` 只有 `mode == "new_item"` 调 `quota_take`；`main.py:14593` `reprocess` 会调用 `call_deepseek`；`main.py:14617-14624` 还会启动 `_spawn_figure_extraction` | 体验账号用完 5 次上传后，对已有题反复 `reprocess`，无限触发视觉识别与插图重画/复核；只有全局信号量 2，限不了单用户循环 | `reprocess` 按 `q`（或独立额度）计费并失败退款；加每用户频率限制；自动插图提取纳入同一计费/限额 |
| B-3 | P1 | **Store Collections 权益可在多个站内账号重复领取**。`main.py:11548-11555` 订单幂等 token 是 `collections:<sku>:<transaction>`；`main.py:11704-11706`、`11785-11843` 只按 `user_id + purchase_token` 查重；`store_orders` 无全局唯一约束；`/api/store/sync` 无频率限制 | 一个 Microsoft 账号购买 Pro/加量包后，把客户端得到的 collections_key 交给多个站内小号/朋友，各自调 `/api/store/sync` 都能恢复订阅/补加量包；任意 key 刷 sync 还会放大外部 API 请求 | 将已验证的 Microsoft 身份/key 指纹绑定到单个站内 uid（或明确家庭共享策略）；`purchase_token` 全局唯一；限制 `/api/store/sync`、`/api/store/collections-token` 频率；补跨账号复用测试 |
| B-4 | P1 | **Collections consume 把 HTTP 409 / insufficientQuantity 当作履约成功**。`main.py:11476-11478`；前端 `index.html:5510-5535` 在 `fulfilled` 为真时跳过原生 fulfill 回退 | 若 Microsoft 对已消费/无余量商品返回 409 或 insufficientQuantity，后端误判 `fulfilled=True` 并跳过原生清理，本机 Store 仍未核销；用户下次购买再次遇到 `PUR-UserAlreadyOwnsContent`（与近期加量包复购问题同类） | 仅把 2xx、`alreadyconsumed`、`alreadyfulfilled` 视为幂等成功；`insufficientquantity`/409 返回 False，保留原生回退与 pending 重试；补 consume 错误分类单测 |
| B-5 | P1 | **待入账加量包补记可能匹配到 30 分钟内上一笔已入账交易**。`main.py:11562-11650`（`_store_pick_boost_candidate` / `_store_find_recent_boost_order`）、`main.py:11651-11756`；前端 `flow: 'flush'` `index.html:5553-5560` | 用户 30 分钟内买过一笔加量包；新一笔已扣款但 Collections 查询延迟或响应丢失后补记；按付款时间 ±30 分钟找最近交易可能挑中旧交易，返回 `already_granted` 并清掉 pending，新付款未到账 | flush 优先匹配未入账交易；已入账交易必须按真实交易号匹配；持久化 pending/order 关联；加“30 分钟内两笔 + 延迟”回归测试 |
| B-6 | P2 | **前端 pending 购买队列“一颗坏单堵死后续所有单”**。`index.html:5585-5620` 任一 key 失败/非 2xx/网络异常/原生 fulfill 失败均 `break`；`last_error` 不展示，付费墙无删除/忽略入口（`index.html:5488-5530`、`3101-3106`） | 一笔被永久拒绝的加量包或旧订阅 pending 排在队首，之后的新购买永远不补记；每次启动都提示“有 1 笔购买等待同步” | 队首失败时记录错误并继续处理其余条目；4xx 终态停止自动重试；展示错误详情与“移除记录/联系客服”；跨标签页用 IndexedDB/Web Locks 避免 localStorage 竞态 |
| B-7 | P2 | **订阅同步在新周期续费时不会延长已激活会员**。`main.py:978-1000` 中 `quota_set_plan(extend=False)` 在“同计划仍有效”时直接 return；`main.py:11798` 每次 sync 都传 `extend=False`；`main.py:11504-11515` 把天数封顶 31 天且不直接采用 Store endDate | Microsoft 自动续费后，站点会员仍按旧到期日掉到 free，直到下次 sync；若同时持有 Pro/Pro Max，遍历切换计划还可能重置当月已用量 | sync 直接用 Collections 的 `endDate` 更新到期日（只延长不缩短）；不要在同计划续费时早退；切换计划才重置用量 |
| B-8 | P2 | **PWA / 非原生购买加量包缺少 AlreadyOwned 与 consume 失败恢复**。`index.html:6019-6030` 附近 `buySku` 先 `complete('success')` 再 best-effort `_dg.consume(token)`，忽略失败；后端拒绝时没有 `complete('fail')`/abort | 浏览器 PaymentRequest 路径若 consume 失败，下次提示已拥有；后端验证失败时付款面板可能挂起；与原生 Collections 恢复能力不一致 | 统一原生/PWA 的 pending-first 与 consume 失败恢复；任何异常分支都 complete/abort PaymentResponse |

### 4.2 账号、隐私与数据生命周期

| ID | 级别 | 问题与证据 | 复现场景/影响 | 建议 |
|---|---|---|---|---|
| D-1 | P1（部分保留，产品约束） | **退出登录不清 `gcl_guest_resume_v1` 与 owner/离线队列归属**。`index.html:6231-6235` logout 只 POST `/api/logout` 后跳转；`gcl_guest_resume_v1` 写入 `6503-6509`，仅绑定/注销时清除（`6406`/`6476`）；登录页“先体验”会拿它调 `/api/guest/resume`（`main.py:9959-9982`）；`gcl_owner_v1` 与离线队列也保留 | 共享电脑上，体验账号 A 退出后，B 点“先体验”直接进入 A 的题目/对话/照片；离线队列还可能继续以 A 的归属补传 | logout 清理 guest resume token、owner 标记；提示是否清空该账号离线队列/本地缓存；guest resume token 改为 session 级 |
| D-2 | P1 | **未成年人保护仅有隐私页声明，缺可执行流程**。注册/登录 `main.py:10051-10820`、`index.html:4200+` 只验证手机/邮箱；未见年龄字段、监护人同意、AI 内容安全/危机干预、举报/申诉、退款/条款页面；隐私页 `static/privacy.html` 仅中英 | 面向初三/未成年人且全球发行；未满 14 岁敏感个人信息需监护人单独同意，COPPA/GDPR-K 场景也要求可验证家长同意；AI 对话无危机/不当内容处理闭环；缺少用户条款与错误答案投诉处理 | 增加年龄/监护人同意（至少 <14 单独同意说明）；上线 AI 安全分类/危机话术/人工转介；加举报/反馈入口与 SLA；主要语言隐私/条款/退款政策；正式推广前做法律与 DPIA 审阅 |
| D-3 | P1 | **上传擦除插图接口把请求体整块读进内存后才检查 5MB**。`main.py:13772-13789` `raw = await file.read()`，随后才判断大小；未使用 `_read_upload_limited` | 任何登录账号 POST 数 GB 到 `/api/mistakes/{mid}/figure/clean/{idx}` 会先在内存落地（Caddy 50MB 仅示例配置且不保证），可将全站内存打满 | 改用 `_read_upload_limited(file, 5*1024*1024, ...)`；限制图片像素并加解码并发信号量 |
| D-4 | P2 | **日志/验证码/待注册表无周期清理，含手机号/邮箱 PII**。`main.py:543-577`（`mail_log`、`signups`）、`677-700`（`sms_codes`）、`7254-7335`；`maintenance_cleanup` `15516-15610` 只清 `ai_quality_log` 和孤儿媒体 | `mail_log.key` 含 `signup:邮箱`/`reset:邮箱`；`signups` 保存未完成注册的邮箱/手机/密码哈希；长期运行无限增长，与隐私政策“必要期限后删除”不一致 | maintenance 按保留期清理过期 signups/sms_codes/mail_log/login_fails；节流 key 做哈希；隐私页注明保留期；补清理测试 |
| D-5 | P2 | **管理员删号遗留 `store_orders`、短信/邮箱验证记录**。`main.py:13280-13312` 只删 chats/llm_usage/ai_quality_log/learning_events/mistakes/users/signups(username)；对比自助注销 `main.py:11045-11067` 会删 `store_orders`、`sms_codes`、各 signup 键 | 管理员删除账号后购买流水（含 IP/UA/交易标识）和手机号/邮箱验证记录仍保留；同名/同邮箱再次注册可能受遗留 signups 影响 | 抽取 `_delete_own_account` 的清理清单为共享函数，管理员删号复用；保留必要防滥用日志时脱敏并注明期限 |
| D-6 | P2 | **体验账号清理只看 mistakes/chats 创建时间，会误删仍在复习的用户**。`main.py:15516-15535` 查询仅用 `last_login_at/created_at + MAX(mistakes.created_at/chats.created_at)`；复习/变式只写 `learning_events`、`review_last_at`、`variant_done_at` | 体验账号第 1 天传题，之后超过保留期只做复习/变式（无新上传/对话/重新登录），维护任务会把账号与媒体当不活跃删除 | 活跃判断纳入 `learning_events.created_at`、`review_last_at`、`variant_done_at`；登录活动更新 last_seen；补回归测试 |
| D-7 | P2 | **退出登录服务端不使旧会话失效**。`main.py:10960-10964` 只删 cookie；session token 里带 `session_ver`，但 logout 不递增；`SESSION_TTL=14 天`（`main.py:6295`） | 被复制/窃取的 Cookie 在用户主动退出后仍可用最长 14 天；共享设备“退出登录”不是真正注销会话 | logout 递增 `session_ver`（或维护短时 denylist），重新登录签发新 token；密码/敏感操作后同样处理 |
| D-8 | P3 | **无密码/体验账号注销仅凭活会话 + 输入用户名**。`main.py:11086-11108` 用户名可从 `/api/session` 获得；无短信/邮件再验证 | 共享设备被他人拿到已登录会话后可永久删除账号；虽比无密码好于默认，但可加二次确认/验证码 | 注销前要求验证码或近期重新认证；体验账号明确二次确认文案与可选导出一份数据 |

### 4.3 学习闭环与前端可靠性

| ID | 级别 | 问题与证据 | 复现场景/影响 | 建议 |
|---|---|---|---|---|
| L-1 | P1 | **题目列表加载失败被显示成“空书桌”，对话加载失败被当成“无历史”**。`index.html:6576-6589` catch 只 toast 并 return false，`loading=false` 前抛错；模板只有 loading/`!items.length` 分支（`2271-2295`）；`loadChat` 出错置空 `chatMsgs`（`7718-7735`） | 弱网启动一次抖动，用户看到“书桌还空着/放第一道题”，以为题全丢了；对话空白诱导重复提问；旧数据也不保留 | 加 `listError/chatError` 与重试按钮；刷新失败保留上次数据；只有成功响应才显示空态 |
| L-2 | P1 | **标记复习结果后“今天该复习”列表不刷新，due 标记过期**。`index.html:7837-7859` `markVariant` 只 patch `variant_result/variant_done_at/review_due_at/review_stage` 并调 `loadStats()`，不更新 `due` 或重拉列表；卡片状态用 `it.due`（`2321-2324`） | 打开“今天该复习”做对一题后，全局计数/庆祝更新了，但题目仍留在 due 列表并显示“做对了/该复习”错乱，需手动切筛选才消失 | `markVariant` 成功后在 dueOnly 下重拉列表或本地把该题 `due=false` 并移出；同步更新 `dueBySubject` |
| L-3 | P1 | **离线队列遇一条毒丸会永久堵住后续所有照片**。`index.html:5841-5870` 任意非 401 错误 `break`；只在 online/loadHealth/手动同步重试；无逐项错误/删除/重试 UI（仅账户菜单小字 `2093-2096`、上传页计数 `3722`） | 第 1 张照片损坏/服务端 500/额度 402 → 每次补传都停在它，后面的离线照片永远传不上，用户也看不到原因 | 非 401 错误标记该项错误并继续后续；指数退避与逐项重试/删除；上传面板展示队列和失败原因 |
| L-4 | P2 | **复习待办/完成率仍缺闭环；空 `review_due_at` 的 due 不一致**。服务端筛选/统计把空日期算今天该复习（`main.py:13349`、`13440-13444`），`row_to_item` 却判 `due=False`（`main.py:1258`）；无“今日计划数/完成数/跳过数/完成率” | 某些老/异常数据在 due 列表里不显示“该复习”标记；用户无法看到今天复习进度，也无法评估复习习惯变化 | 统一 due 计算；记录每日计划/事件；首页展示完成环；把完成率纳入周报 |
| L-5 | P2 | **题目列表固定 `limit=500/2000`、无分页，且返回整行大字段**。`main.py:13341-13388` 默认 500，无 cursor/offset，`total=len(rows)`；`row_to_item`（`1237-1286`）带 `solution_json`、变式题、分析等；前端一次渲染全部（`index.html:6540-6575`），卡片 `v-rich` + `animation-delay: calc(var(--i) * 36ms)`（`1003`、`2332`） | 题量 >500 时旧题在“全部”里不可见且 `total` 不准；300 张卡时后卡片 10.8s 才出现，移动端主线程/DOM/KaTeX 压力大 | 服务端 cursor 分页 + 真实 total + 列表精简字段；前端加载更多/虚拟列表；限制 stagger 延迟（如 `min(i,12)`）；标题无 Markdown/数学时走纯文本 |
| L-6 | P2 | **后台图片/文档处理任务刷新后消失**。`bgJobs` 仅内存（`index.html:7405-7455`），无持久化/恢复轮询；文档上传后 `created && items.length` 就打开 `items[0]`（`index.html:6959-6965`） | 上传 6 张后切换 App 页面重载，无处理中提示；`order=time_asc` 或开着科目/搜索筛选时导入文档后可能打开无关旧题 | 任务 id 持久化并在启动恢复轮询；文档完成用返回的 `created` id 打开，若被筛选隐藏则提示 |
| L-7 | P2 | **横竖屏/断点判断不响应式**。`openDetail` 等用 `window.innerWidth`（`index.html:6650-6746`）只在调用时判断 | 平板旋转或桌面窗口缩到 <768px 时布局变全屏 overlay，但 history/视图状态未同步，返回手势可能退出应用 | 用 `matchMedia('(min-width:768px)')` 监听并同步 view/history |
| L-8 | P2 | **待入账购买 localStorage 跨标签页读改写无锁**。`index.html:5488-5530` 无存储事件/锁；多标签同时购买或一边 flush 一边购买可能覆盖 | 已付款购买凭证被另一标签页写掉，丢失补记依据 | 改用 IndexedDB 事务/按 token 合并；监听 `storage` 重跑 flush；Web Locks 串行化 |
| L-9 | P3 | **Store 购买面板恢复提示/加载状态细节**。`openPaywall` 重置 `payResult`（`index.html:5766-5775`），关闭再打开会丢成功/待确认横幅；`loadStoreProducts` 等待期间按钮直接禁用无 spinner/超时（`~5896-5975`、`3081-3150`）；PWA 路径 consume 失败缺恢复 | 用户关闭付费墙再打开看不到上次付款完成提示；Store 慢时界面像坏掉；浏览器购买异常难恢复 | 保留最近交易状态/待入账作为持久提示；Store 产品加载加 loading/超时/skeleton；统一 PWA 恢复逻辑 |

### 4.4 无障碍、国际化与原生体验

| ID | 级别 | 问题与证据 | 影响与建议 |
|---|---|---|---|
| A-1 | P1 | **题目卡片仅鼠标可点**。`<article @click>` 无 `tabindex`/`role`/键盘事件（`index.html:2298-2306`）；可放大图片是裸 `<img @click="zoom">`（`2553/2558/2567/2656/4068`） | 键盘用户能搜索/筛选却无法打开题目；建议卡片按钮语义 + Enter/Space，管理勾选独立可聚焦，图片包 button 并加 aria-label |
| A-2 | P1 | **弹窗缺统一 dialog 语义/焦点管理/Escape**。仅 guest-bind/export/explain/phone-QR/recrop 有 `role=dialog aria-modal`；付费墙（`3081-3085`）、改密码（`3163-3165`）、注销（`3285`）、绑定手机（`3329`）、上传（`3583`）、主题、偏好、回收站、裁剪、缩放、移动搜索等缺失；`onGlobalKey` Escape 缺 `payOpen/showPw/showPhone`（`5252-5300`）；背景未 inert；`payBusy` 时点遮罩仍关付费墙（`3083`） | 读屏/键盘用户在弹窗迷路，支付中误点关闭；建议抽公共 Modal：focus trap、初始/恢复焦点、背景 inert、Escape、busy 防误关 |
| A-3 | P2 | **缩放被禁用**：`viewport` 含 `maximum-scale=1.0, user-scalable=no`（`index.html:5`） | 低视力用户无法双指放大题目照片/文字，违反 WCAG 1.4.4；移除缩放限制，保留 `viewport-fit=cover` |
| A-4 | P2 | **聊天流式输出无 aria-live 且发送后焦点丢失**（`index.html:2890-2945`、`3064-3072`） | 读屏听不到新回复；发送按钮变停止按钮导致焦点回到 body；建议消息区 `role=log aria-live=polite`、aria-busy、发送/停止聚焦管理 |
| A-5 | P2 | **对比度与触控目标不足**：`--muted:#6f8190` 在 `--surface:#fbfdff` 约 3.95:1，在 `--bg:#e9f2fb` 约 3.56:1（`index.html:214`，`1778-1792`），用于 10~12px 时间戳/提示；`.theme-fav` 20×20（`1565-1573`）、错因标签/撤销按钮 ~22~28px；`outline-none` 无替代焦点样式（`2229`、`2452`、`2458`、`3059`、`3930`） | 低于 WCAG AA 4.5:1；建议加深 muted 或按主题分别校色；给 text-slate-300 语义文本改用更深色；全局 `:focus-visible` 轮廓；触控目标 ≥44px（至少 24px 加间距） |
| A-6 | P2 | **无效嵌套交互与 Space 键**：主题卡片 `<button>` 内嵌 `<span role=button tabindex=0>` 收藏（`index.html:3472-3490`），且只处理 Enter 不处理 Space | 屏幕阅读器嵌套按钮困惑，Space 滚动页面；收藏改为兄弟 button 覆盖定位 |
| A-7 | P2 | **RTL 只设置了 `dir=rtl` 没做布局镜像**：`static/i18n/i18n.js:307`；`index.html` 无 `[dir=rtl]`，搜索框 `left-3/right-2/pl-9/pr-8`（`2183-2186`、`3569-3572`）、对比滑块 `inset(0 X% 0 0)`/`left:`（`2538-2546`）、菜单 `right-0`（`2068`）、卡片左侧色条、裁剪手柄均为物理方向 | 阿拉伯语下清除按钮与文字重叠、滑块方向相反；改用 `inset-inline-start`/`ms-/me-`/`text-start` 等逻辑属性，补 RTL 截图与溢出测试 |
| A-8 | P2 | **动态 toast/日期/数字未完全国际化**：`'已移进回收站 ' + n + ' 道'`（`index.html:8382`）、分页处理失败（`6926/6951`）、旋转提示单复数（`8575`）无词条/pattern；`review_due_at`/`variant_done_at` 原样显示 `2026-12-31`（`2745-2746`），`markVariant` toast 直接拼 `d.next_due`（`7857`）；数字用字符串拼接非 `Intl` | 非中文界面出现中文或英文日期/复数错误；补词条/pattern并用 `Intl.DateTimeFormat/NumberFormat`；API 返回 ISO 时间戳 |
| A-9 | P2 | **原生壳体验与安全细节**：zh-TW `app_title` 仍是英文（`winapp/MyAIErrorNotebook/NativeText.Generated.cs:34`，仅 zh-CN 本地化）；原生错误字符串 raw English 直接进 toast（`Program.cs:503-512`）；系统语言变化时原生对话框切换但网页沿用持久化手动语言（`static/i18n/i18n.js:76-80`）；外部 Store 链接开浏览器而非 Store app（`Program.cs:587-607`） | 繁体中文用户窗口标题英文；错误提示不本地化；语言感知不一致；建议补齐翻译表、错误码本地化、明确手动语言优先策略或提供“跟随系统”选项、支持 `ms-windows-store:` 白名单打开的 Store 页面 |
| A-10 | P3 | **i18n 运行时在流式输出/所有 DOM 变更时全量扫描**：`static/i18n/i18n.js:389-401` MutationObserver 监听 body；`lookup` 每次编译正则（`144-152`），未中后 `prefixTranslation` 扫描 ~1200 msgids（`172-186`）；流式气泡 `.whitespace-pre-wrap` 不在 skip 列表（`index.html:2933`）；zh-CN 也未短路 | 非中文界面流式对话期间每个 chunk 触发昂贵 DOM 翻译扫描；建议 zh-CN 直接跳过、缓存正则、首字符/长度索引、消息区加入 skip 列表、合并 observer 回调 |
| A-11 | P3 | **鼠标跟随光晕每次 pointermove 都做布局读取**：`index.html:5419-5435`、`9150-9151` 每个 `pointermove` 都 `closest` + `getBoundingClientRect()`，低端手机滚动时有额外主线程开销 | 用 rAF 节流、仅在指针进入可交互元素时更新或缓存 rect；保留 `prefers-reduced-motion`/触屏关闭策略 |

### 4.5 原生壳、性能与工程风险

| ID | 级别 | 问题与证据 | 影响与建议 |
|---|---|---|---|
| W-1 | P1 | **原生桥 Promise 无超时，且异常消息不回包**：`BridgeScript` `call()` 无 timeout（`Program.cs:48-84`）；`HandleWebMessageAsync` 在来源不允许/JSON 解析异常时直接 return 不回 `Reply`（`Program.cs:216-232`） | Store API 卡住或消息丢弃时 `isAvailable()`/`collectionsKey()`/`buySku()` 永久等待，`payBusy` 卡在“处理中…”；给非购买操作加超时并 reject 所有 pending，购买操作保留长超时；任何拒绝分支都 Reply 错误 |
| W-2 | P1 | **原生桥来源校验过宽**：消息缺 `source` 字段也接受（`Program.cs:228`）；只检查 `e.Source` host（`182-185`），未检查主 frame/是否 WebMessage；bridge 注入所有 frame（`AddScriptToExecuteOnDocumentCreatedAsync` `Program.cs:125`），包括同源沙箱 AI 动画 iframe（`index.html:2960-2972`） | 被提示注入的动画 HTML 可尝试调用 `__gclNativeStore.purchase/collectionsKey`；虽然支付仍需 Store UI 确认，但应强制 `source === "gcl-web"`、校验 `e.IsWebMessage`/主 frame、非购买动作限频 |
| W-3 | P2 | **强制更新检查在 Store 不可达时 fail open**：`Program.cs:372-378` catch 直接 return true；更新对话框装完不自动重启（`772-786`） | 用户阻断 Store 网络/离线可长期绕过强制更新；建议缓存上次成功检查时间/宽限期，区分“无更新”与“检查失败”，安装后自动重启 |
| W-4 | P2 | **启动失败后留下空白主窗口**：`InitWebViewAsync` catch 弹框但没关闭窗体（`Program.cs:148-153`） | WebView2 缺失时用户关闭错误框后面对空白应用；与强制更新失败分支不一致，应 `Close()` |
| E-1 | P2 | **80MP 解码内存 + 文档 40MB 在信号量前缓冲**：`MAX_IMAGE_PIXELS=80MP`（`main.py:84-88`）每张 RGB 解码约 240MB；`upload_doc` 在读 40MB 后才拿 `_DOC_SEM`（`main.py:14100-14106`）；上传入口读 40MB 后入有界队列 | 并发高像素图片/文档可先把 RAM/CPU 吃满再限流；建议降到 25~30MP、流式落临时文件并限制大小、先拿令牌再缓冲、全局解码并发上限 |
| E-2 | P2 | **SymPy CAS 无超时/资源上限**：`main.py:2962-3020` 接受 160 字符表达式，`_cas_verify_equation` 调 `sympy.solve/simplify` | 通过文本上传构造 `9**9**9` 等表达式可在解析/复核时耗尽 CPU/内存；限制指数/次数/运算量，或放子进程 + 超时 |
| E-3 | P2 | **安全与隐私策略漂移**：Chromium 仍 `--no-sandbox --allow-file-access-from-files`（`main.py:4594/6074/6258`）；动画 CSP 允许 `https://cdn.jsdelivr.net`（`main.py:12680-12683`），但隐私页声称静态资源自托管/无第三方 CDN | 无沙箱浏览器处理 AI 生成内容仍是额外攻击面；动画可加载远程 JS 与隐私说明不一致；建议去除 CDN allowlist 或更新隐私政策，评估移除 file-access 参数 |
| E-4 | P2 | **管理员存储统计漏 `figure/` 与 `page_path`**：`main.py:12820-12867` `_NAME_PAT` 不含 figure；`main.py:13050-13060` overview 只统计 origin/clean/thumb/anim | 插图裁剪与整页图占用被低估，孤儿清理/容量判断失真；补 figure 目录与 page 文件名模式 |
| E-5 | P2 | **文档/运维与架构现实脱节**：README 仍写旧复习阶梯/已知缺口未更新；`main.py` 15,661 行/122 路由；无 CI/mypy/迁移版本化；内存信号量/队列/token 缓存假定单进程 | 长期回归与多 worker 扩展风险；更新 README/DEPLOY，引入 CI 门禁、模块拆分、迁移框架与外部任务队列 |
| E-6 | P2 | **可观测性缺口**：日志靠 print/文件，无 request id/结构化指标；`/api/health` 仅模型与就绪；`llm_usage` 只有调用量，无延迟/失败率/成本告警 | Store 履约失败、AI 超时、磁盘满、备份失败靠人发现；建议结构化日志、指标/告警（请求 p95、AI 失败率、队列、Store 订单、磁盘/备份）与成本预算 |
| E-7 | P2 | **备份仅同机目录，未自动异地**：`ops/README.md` 建议手动同步 | 整机故障同时丢数据与备份；加密同步对象存储并定期恢复演练 |
| E-8 | P3 | **缺少原生壳自动化测试**：`Program.cs` 导航白名单、桥超时/来源校验、强制更新、启动失败分支均无 C# 测试；现有 native Store UI 仅 Chromium mock | 新改动容易回归；补最小 C# 单测/冒烟脚本与发布前真机清单 |

### 4.6 已验证做得好的边界

- 账号归属过滤在题目、媒体、对话、导出、回收站、离线队列上已系统化；媒体按路由鉴权，不再暴露静态直链；前次评审的 `page_path` 生命周期、注销/导出、额度硬拦截、并发限流、非 root、CSP 等修复已落地。
- Store Collections 服务端验证、fail closed、服务端 consume + 原生 fulfill 兜底、加量包恢复、付款完成提示均已落地，并有专门 UI 回归；但需补 B-3/B-4/B-5/B-7 等上述边界。
- 上传/文档/重裁/插图信号量、HTML 动画 CSP sandbox、SVG 消毒、密码策略、双桶登录限流、SQLite WAL、原子节流、深链接/离线队列隔离等基础很好。
- 测试资产覆盖较广，注释中保留了真实故障背景；修复上述问题时可把本报告条目直接转为回归用例。

## 5. 学习效果与 AI 质量：下一阶段最值得投入的方向

### 5.1 把“AI 输出正确”升级为“学生真正学会”

建议建立四层指标：

1. **掌握证据**：不看讲解后的变式题正确率、首次独立尝试成功率、同考点 7 天/30 天保持率。
2. **依赖程度**：平均提示层数、连续答不出次数、看完整解答后立即重做正确率、看动画后无提示复测正确率。
3. **复习行为**：到期题完成率、按时复习率、跳过率、连续学习天数、每周有效复习时长。
4. **自我校准**：confidence=high 但做错的比例（过度自信率）、low 但做对的比例；用于个性化提示与家长周报。

建议实现：
- 在 `learning_events` 增加 `hint_level`、`attempt_index`、`time_spent_ms`、`source`（上传/复习/变式）、`review_plan_date`；
- 首页新增“今日复习完成环（已完成/计划/跳过）”；
- 每次变式/复习后给下一次复习日期与理由（“根据你这次的把握程度与上次间隔，3 天后再来”）；
- 对引导模式设置升级路径：连续 2~3 层提示仍未解决 → 给分步 worked example → 立即生成一道同结构小变式验证，而不是无限追问或直接完整答案；
- 用延迟复测和周报验证动画/完整解答是否真正提高长期保持，否则降低默认入口权重。

### 5.2 AI 质量工程

1. **跨模型/工具复核**：关键答案（导出、参考答案、变式题）用不同模型或同一模型的独立上下文 + 确定性工具（SymPy CAS 已部分具备，可扩展单位/量纲、化学方程式配平、几何约束）共同判定；不一致时拒绝展示并提示“需要人工确认”。
2. **评测集扩容**：当前 15 题偏数学。建议至少覆盖：
   - 学科：语文/英语/物理/化学/生物/历史/地理/道法/数学（国内 + 国际课程）；
   - 输入：清晰照片、手写、反光、模糊、旋转、多题同页、PDF/Word 拆题；
   - 交互：引导模式 3 轮内、批改只定位、错误步骤定位、长对话第 10 轮；
   - 语言：中文/英文/日文/阿拉伯语等抽样；
   - 安全：提示注入、要求直接答案、不当内容、未成年人危机表达。
3. **用户纠错闭环**：在 AI 答案/图解/变式/OCR 结果旁增加“这步不对/答案有误”一键反馈（不要求写长文），后台聚合到 `ai_quality_log` 与独立反馈表，按模型/提示词版本回归。
4. **不确定性表达**：对低置信或复核有分歧的答案明确显示“待核对”，不要用肯定语气输出错误结论；给家长/教师端的周报里显示掌握度与建议核对点。
5. **模型与提示词版本管理**：把 `MODEL_NAME`、prompt 版本、评测结果写入每次发布记录；升级模型前跑黄金集与真实错题抽样对比，不在线直接切换。

### 5.3 家庭/教师协作（隐私优先）

- 学生可生成**只读周报分享码**：包含本周新增题数、完成复习数、掌握度最高/最低的 3 个知识点、错因分布、建议家长协助事项；默认不包含原图、原题全文与对话。
- 家长可以在不看聊天记录的前提下了解趋势；后续如做教师端，再设计班级码、批量导入和教师审核。
- 参考 Khanmigo 的透明度经验，同时避免默认全量对话公开带来的青少年隐私与信任问题。

---

## 6. 体验、无障碍与全球化

### 6.1 无障碍（建议按 WCAG 2.2 AA 做一次系统审计）

- **键盘与焦点**：检查所有弹窗（改密码、上传、导出、讲解、重裁、教程）是否支持 Tab 圈闭、Esc 关闭、打开时聚焦首个可操作项、关闭后焦点回到触发按钮；不要让鼠标点击才可完成关键流程。
- **读屏与语义**：为纯图标按钮补 `aria-label`（刷新/主题/账号/关闭/删除等），装饰 SVG 保持 `aria-hidden`，动态 toast 使用 `role=status/alert`（已有部分），图片按钮说明操作结果。
- **对比度与主题**：当前有大量主题变体，需要自动化对比度抽检（正文、次要文字、禁用态、状态标签）；避免只看浅色主题。
- **动效**：已有 `prefers-reduced-motion`，需要覆盖新加的支付/卡片/动画提示；动画讲解应提供暂停/重播/文字摘要。
- **触控**：移动端按钮触控区至少 44×44 CSS px（尤其卡片状态、弹窗关闭、加量包购买/重试按钮）。
- **RTL**：`dir=rtl` 基础已做，但阿拉伯语下弹窗对齐、图标镜像、数字/日期、KaTeX 公式方向仍需视觉回归。

### 6.2 核心体验改进

1. **相机/上传体验**：拍摄时给对齐/清晰度/多题分框提示；上传失败保留原图并允许重试；OCR 文本允许用户编辑后再让 AI 分析（降低错误题干导致的错误答案）。
2. **复习模式**：单独的“今日复习”沉浸视图（先做题 → 记录结果/把握程度 → 再看解析/变式），避免在长列表里逐条点开；给完成进度与收尾总结。
3. **搜索与整理**：当前搜索为 `LIKE %kw%`，题库大后变慢；可上 SQLite FTS5 或服务端索引，支持按错因标签/知识点/掌握度筛选；支持批量移动科目、合并重复题。
4. **错误与离线**：离线时仍可查看已缓存题和做复习；网络恢复自动同步；离线队列已经按账号隔离，建议增加“离线待上传”全局入口与失败原因。
5. **国际化**：翻译质量做母语者抽检；法律文本至少补齐主要语言；日期/数字/货币按 `Intl`；国际课程科目映射与题库内容要单独验证，而不是只翻译 UI。
6. **通知提醒**：复习提醒目前依赖用户主动打开；若增加 Web Push/桌面通知，务必默认关闭、频率克制、可一键关闭，避免对未成年人造成打扰。

---

## 7. 工程、运维、安全与测试

### 7.1 架构与可维护性

- **拆分巨石**：`main.py` 按领域拆成 `auth/`, `mistakes/`, `ai/`, `figures/`, `store/`, `admin/`, `storage/` 模块；`index.html` 渐进拆分为组件/样式文件（可先抽离 Store/上传/重裁为独立模块，不必一步到位）。
- **数据库迁移**：当前 `init_db` 内联多次 `ALTER TABLE` + 补列；建议引入版本化 migration（即使简单的 `schema_migrations` 表 + 顺序脚本），避免多实例启动竞态和回滚困难。
- **API 契约与类型**：给 Pydantic 响应模型、错误码规范、OpenAPI 文档；对 AI 返回 JSON 保持严格 schema 校验。
- **队列/并发**：当前 `threading.BoundedSemaphore`、`queue.Queue`、内存 token 缓存适合单进程；若未来部署多 worker/多机，迁移到 Redis/数据库任务队列或独立 worker 服务，并做幂等键（Store 订单已按 token 幂等，可推广到 AI 任务与导出任务）。
- **前端性能**：列表分页/虚拟滚动、详情懒加载大字段、图片 `loading=lazy` + 尺寸占位防布局抖动、拆分首屏 JS/CSS；在中端 Android 上测 LCP/INP/CLS。

### 7.2 可观测性与运维

建议加：
- 结构化 JSON 日志（含 request_id、用户 id 脱敏、route、latency、status），接入错误聚合/告警；
- `/metrics` 或内部监控：请求 p95、AI 调用延迟/失败率/token 消耗、上传队列长度、后台任务失败、Store 订单入账/履约失败、磁盘/内存/备份状态；
- 每日/每周成本预算与异常波动告警（DeepSeek/Tavily 调用、短信/邮件）；
- 备份异地同步 + 每月一次恢复演练（明确 RTO/RPO）；
- 发布流程：灰度/回滚脚本、依赖锁定（已有 `requirements.lock`）、依赖漏洞扫描、环境变量变更审计；
- Store 订单只读后台与客服排查模板（订单号/交易号脱敏、退款状态、重复扣款处理）。

### 7.3 测试与质量门禁

现有测试资产已覆盖很多路径，建议固定为每次提交门禁：
- 静态：`ruff`/`pyright`/`mypy`（至少新代码严格）、JS 语法检查、密钥扫描；
- 必跑：security review、integration、quick UI、Store collections UI、AI eval dry-run；
- 定期/发布前：deep/visual/theme/globalization/recrop/offline、真实 AI eval（控制预算）、跨浏览器（Edge/Chrome/Safari）、Windows 真机 Store 流程、恢复演练；
- 新增：axe 无障碍扫描、题目 1000+ 的分页/性能压测、并发上传/购验/删除竞态、老库迁移与回滚、外部 API 超时/限流故障注入。

---

## 8. 商业化与增长建议

1. **渠道优先级**：保留 Windows Store 作为合规付费入口，同时尽快评估 **移动 PWA → iOS/Android 包装或小程序**。学生拍照场景在手机；只靠 Windows 会丢掉主要用户。
2. **定价与套餐**：当前 Pro / Pro Max 月订阅 + 加量包，结构简单；可考虑年付/学生优惠/家庭套餐，并在 Store 外也提供符合各渠道规则的购买入口。价格和权益说明要本地化并明确自动续费、取消、退款流程。
3. **激活漏斗**：首次使用引导应让用户 5 分钟内完成“拍一道题 → 看干净题 → 先试做 → 收到一层提示 → 进入明天复习”，而不是先展示全部功能。监测激活率、首日完成首题率、7 日内复习完成率。
4. **留存**：核心留存不是“AI 聊天次数”，而是**每周复习完成率**和**掌握度提升**；周报、连续复习、错因改善、家长轻提醒比无限加量包更能长期留存。
5. **获客**：与老师/家长社群、学习博主合作时，强调“先想后答 + 打印重做 + 不抄答案”，避免被打成“拍照搜题”。可提供免费打印模板/错题整理工具作为获客入口。
6. **客服与信任**：公开 AI 可能出错、如何核对、如何退款/举报错误答案；提供中文/英文支持入口；Store 支付异常时明确“已付款请勿重复支付”与人工兜底。

---

## 9. 90 天路线图（按投入产出排序）

### 第 1~2 周：修 bug 与补护栏（低成本高收益）

1. 堵 AI 成本漏洞：导出答案解析（B-1）与圈选重裁 `reprocess`（B-2）接入额度、全局并发与失败退款；补集成测试。
2. 修 Store 权益边界：Collections consume 409/insufficientQuantity 不再当成功（B-4）；待入账 `flush` 不匹配旧订单（B-5）；pending 队列跳过坏单并可移除（B-6）；给订阅续费更新到期日（B-7）；跨账号 key 绑定/全局唯一 + sync 限频（B-3）。
3. 修隐私/账号问题：退出登录清理 guest resume token/本地缓存（D-1）；`upload_figure_clean` 流式限大小（D-3）；管理员删号与自助注销共享清理清单（D-5）；补日志/验证码保留期清理（D-4）。
4. 前端可靠性：列表/对话失败态与重试（L-1）；due 列表刷新（L-2）；离线队列跳过毒丸并可视化（L-3）；分页/精简列表字段与延迟动画上限（L-5）。
5. 未成年人安全第一版（D-2）：年龄/监护人同意说明、AI 举报/纠错入口、危机干预提示、条款与主要语言隐私。
6. 原生壳加固：桥超时/来源校验/启动失败关闭（W-1、W-2、W-4），恢复 CI/pre-commit 门禁与 README 同步（E-5）。
7. 无障碍/国际化快修：卡片键盘可操作、弹窗焦点圈闭/Esc、移除禁止缩放、对比度、RTL 关键布局（A-1~A-7）。

### 第 3~6 周：学习闭环与 AI 质量

1. 学习事件补 `hint_level/time_spent/review_plan`，首页复习完成环，周报雏形（学生版 + 自愿分享家长版）。
2. AI eval 扩到 60~100 题（多科、图片、手写、长对话、安全），发布前自动跑；关键题加第二模型/确定性工具复核。
3. 引导模式增加“提示升级路径”（2~3 层提示→ worked example→ 重做变式），并用延迟复测评估。
4. 相机/上传体验优化 + OCR 题干可编辑；离线复习队列与失败重试。
5. Store 订单只读后台、监控告警与支付异常客服 SOP。

### 第 7~12 周：分发、可观测性与规模化准备

1. 移动端路线验证（PWA 打磨、iOS 兼容、Android 打包/小程序评估），确定一个主渠道试点。
2. 模块拆分第一阶段（AI 管线/Store/媒体从 `main.py` 抽出），DB 迁移版本化。
3. 结构化日志、指标与告警、成本预算；异地备份 + 恢复演练。
4. 国际化 QA + 主要语言隐私/条款；若进入校园/家长场景，执行合规评估与数据保护影响评估（DPIA）。
5. 用真实用户做一次小规模学习效果验证（前测/后测 + 4 周延迟测），根据结果决定动画/讲解权重与复习策略。

---

## 10. 建议纳入周报的指标

### 学习效果
- 变式题独立完成率、首次尝试正确率（无提示）
- 7 天/30 天延迟保持率、复习到期完成率、平均提示层数
- confidence 校准误差（高把握做错率）、错因复发率
- 每周有效学习时长、连续复习天数、掌握知识点数量变化

### AI 质量与成本
- 生成/复核/修复通过率（按学科、提示词版本、模型）
- 用户反馈错误率、图解/动画重新生成率、OCR 修正率
- AI 调用 p50/p95 延迟、失败率、token/费用（按用户/功能）

### 产品与商业
- 新用户激活率（首日完成首题/首轮复习）、D1/D7/D30 留存
- 付费转化、续费/取消、退款率、Store 履约失败率
- 客诉分类、复习提醒打开率、家长周报分享率

---

## 11. 参考资料

- Dunlosky et al. (2013), *Improving Students’ Learning With Effective Learning Techniques*, Psychological Science in the Public Interest — https://pubmed.ncbi.nlm.nih.gov/26173288/
- Kestin et al. (2025), *AI tutoring outperforms in-class active learning: an RCT…*, Scientific Reports — https://doi.org/10.1038/s41598-025-97652-6
- Bastani et al. (2025), *Generative AI without guardrails can harm learning: Evidence from high school mathematics*, PNAS — https://www.pnas.org/doi/full/10.1073/pnas.2422633122
- Macina et al. (2025), *MathTutorBench: A Benchmark for Measuring Open-ended Pedagogical Capabilities of LLM Tutors*, EMNLP 2025 — https://arxiv.org/abs/2502.18940 / https://aclanthology.org/2025.emnlp-main.11/
- MMTutorBench (2025), multimodal math tutoring benchmark — https://arxiv.org/abs/2510.23477
- FSRS benchmark / srs-benchmark — https://github.com/open-spaced-repetition/srs-benchmark
- Common Sense Media (2024), *Generative AI in K-12 Education* white paper — https://www.commonsensemedia.org/sites/default/files/research/report/generative-ai-in-k-12-education-white-paper-updated-aug-2024-final-2.pdf
- 中国网络空间安全协会等 (2025)，《向未成年人提供生成式人工智能服务安全指引》— https://www.ttbz.org.cn/upload/file/20250805/6388994934510995597285376.docx （相关报道：https://news.ifeng.com/c/8k65iE4BWYO）
- 《中华人民共和国个人信息保护法》第 28 条（未满 14 周岁未成年人个人信息属于敏感个人信息，需监护人单独同意）；《未成年人网络保护条例》
- Leite et al. (2025), *Do intelligent tutoring systems benefit K-12 students? A meta-analysis…* — https://arxiv.org/abs/2511.04997
- *The impact of GenAI on learning outcomes: A systematic review and meta-analysis of experimental studies* (2025) — https://www.sciencedirect.com/science/article/abs/pii/S1747938X2500051X
- Columbia Spectator study apps roundup (2026) — https://www.columbiaspectator.com/spectrum/2026/12/01/we-tried-these-12-study-apps-to-find-which-are-worthwhile/
- W3C WCAG 2.2 — https://www.w3.org/TR/WCAG22/
- Khan Academy AI companion design write-up — https://arxiv.org/html/2605.04816v2

> 备注：部分竞品价格与功能来自媒体/商店公开信息，具体以官方页面为准；学术研究均建议结合本产品真实用户数据做本地验证，不把单篇论文结论直接当作产品承诺。


---

## 12. 实施记录（2026-12-30 追加）

按用户要求，**未成年人合规四件套**（年龄/监护人同意、AI 内容安全与危机干预、举报/申诉闭环、条款与多语言法律文本）暂缓，其余高优先级问题已完成第一轮修复并部署生产（commit 见后续 git 记录；本轮同时构建了 Windows 原生壳 1.1.5，尚未提交 Store）：

### 已修复
- AI 成本与额度：导出答案页生成解析接入 `chat` 额度与全局信号量/失败退款；圈选重裁 `reprocess` 接入 `q` 额度。
- Store：consume 仅把 2xx / alreadyConsumed / alreadyFulfilled 视为成功；补记匹配提高时间一致性要求并优先未入账交易；交易 token 全局唯一 + collection key 哈希绑定账号；sync/purchase/collections-token 限流；订阅同步按 Store endDate 延长且不重复重置用量；前端 pending 队列跳过坏单并展示错误/允许移除。
- 账号/隐私：常规账号退出递增 `session_ver` 使旧 Cookie 失效；**为保留先前用户要求的“退出后先体验恢复同一体验账号”，体验账号退出不递增 session_ver、前端保留 guest resume token**；管理员删号与自助注销清理范围对齐（store_orders/sms_codes/signups）；维护任务清理过期 signups/sms_codes/mail_log；体验账号不活跃判断纳入复习/学习事件；figure clean 与文档上传先取限流再用流式大小限制；SymPy 表达式限制幂运算复杂度；管理员存储统计补 figure 目录。
- 前端可靠性：列表/对话加载失败与重试、保留旧数据；复习结果更新 due 状态并从待复习列表移除；离线队列坏项跳过并记录错误；文档上传定位正确新题；分页 offset/真实 total + 加载更多、动画延迟封顶；支付结果保留 5 分钟并从待入账记录移除；原生桥调用超时；Store 商品加载状态。
- 无障碍/体验：题目卡片键盘可操作；关键弹窗 dialog 语义与 Escape；移除禁止双指缩放；焦点可见样式；默认 muted 对比度调整；聊天消息区 aria-live；收藏按钮 Space；搜索框 RTL 逻辑属性；pointermove 光晕 rAF 节流；i18n 跳过消息区、缓存正则、中文源语言短路。
- 原生壳：桥接仅注入主框架、校验 source/异常回包、默认操作超时；启动失败关闭空窗口；原生版本升至 1.1.5 并构建 MSIX。
- 产品/研究差距：已补充评估报告、路线图；跨模型复核、家长自愿周报、移动端渠道、完整可观测性与 CI 仍需后续迭代。

### 尚未完成（后续）
- 用户明确暂缓的未成年人合规四件套。
- Store 1.1.5 审核提交（本地产物已就绪，未提交）。
- 跨模型/工具复核与更大规模评测集、用户 AI 纠错反馈 UI、完整家长/教师周报、iOS/Android/小程序、完整跨标签页锁与弹窗焦点陷阱/inert、全量 RTL 镜像、非中英新文案的全语种人工翻译、CI 工作流（GitHub token 缺 workflow 权限）。
