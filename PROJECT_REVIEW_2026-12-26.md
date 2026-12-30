# 项目评审报告

- 评审日期：2026-12-26
- 评审对象：`/home/admin/gcl` 当前 `master` 分支（HEAD `69acdfa`）
- 评审方式：源码与配置审阅、只读静态检查、隔离环境集成/浏览器测试、临时数据库缺陷复现
- 说明：本次只新增本评审文件，没有修改任何代码、配置或真实数据
- **2026-12-30 更新**：仓库已推进到 HEAD `659943c`，首轮多数问题已修复；本文末尾已追加第二轮复核。首轮问题当前状态以“第二轮复核”一节为准。

## 总体结论

这个项目的产品方向清晰，安全隔离意识明显强于一般个人项目：账号归属过滤、私有媒体路由、动画 CSP sandbox、AI 独立复核、FSRS 复习调度、20 种语言和多套自动化回归都已经形成实际能力。隔离环境下 API 集成测试 `172/172`、快速浏览器测试 `19/19`、AI 质量测试 12 项、插图流水线 20 项、FSRS 自测均通过。

但按公网、收费、面向未成年人处理学习资料的标准，目前仍有发布阻断项：

1. **P0：Store 购买权益可被任意登录用户伪造请求直接获得。** 默认配置下，`/api/store/purchase` 接受客户端任意非空 token 并授予 Pro / Pro Max / 加量包；现有集成测试甚至把这一行为作为成功断言。
2. **P1：`--maintenance` 会删除仍被正常题目引用的不可变整页原图 `page_path`。** 已用隔离临时库复现，运行一次维护后正常题目的整页原图被当作孤儿文件删除，后续不规则重裁会失效。
3. **P1：个人注销与数据导出漏掉整页原图；无密码账号和体验账号无法按当前页面流程自助注销。** 与隐私政策“随时永久删除照片”的承诺不一致。
4. **P1：上传队列、后台 AI 任务和插图线程没有有界队列/并发上限，且正式账号额度耗尽后服务端继续放行。** 存在磁盘/内存耗尽、外部 API 费用失控和全站阻塞风险。
5. **P1：离线待上传队列没有按账号隔离，换账号登录后可能把上一位用户的照片补传到下一位用户账号。**
6. **P1：生产服务当前仍以 root 运行，同时用户上传文档交给 LibreOffice、模型生成 SVG 交给带 `--no-sandbox --allow-file-access-from-files` 的 Chromium 处理。** 应在上正式收费环境前移除这种组合。

建议：**先修复 P0 和 P1，再继续正式收费推广。** 如果目前仅用于可信内测，也应优先处理购买绕过、离线队列串号和整页原图问题。

## 问题分级

| 级别 | 含义 |
|---|---|
| P0 | 可立即造成商业权益损失或严重安全后果，发布前必须修复 |
| P1 | 高概率数据丢失、隐私泄露、成本失控或远程处理攻击面，应在本迭代修复 |
| P2 | 可靠性、性能、运维或合规风险，应纳入近期计划 |
| P3 | 可维护性、可访问性与工程体验改进 |

## 问题清单

| ID | 级别 | 主题 | 主要位置 |
|---|---|---|---|
| P0-1 | P0 | Store 购买回调可伪造并直接开通权益 | `main.py:10786-10954`、`STORE.md:140-157`、`tests/integration_test.py:591` |
| P1-1 | P1 | 定时维护误删活跃题目的 `page_path` | `main.py:14304-14356`、`ops/README.md:28` |
| P1-2 | P1 | 注销/导出漏整页原图；无密码账号无法自助注销 | `main.py:10544-10635`、`main.py:10645-10745`、`index.html:3284-3297` |
| P1-3 | P1 | 上传队列、绘图复核线程和上传体无有界资源控制 | `main.py:4824-4849`、`main.py:12647`、`main.py:12812-12854` |
| P1-4 | P1 | 正式账号额度耗尽后仍无限调用 AI，服务端没有硬上限 | `main.py:829-870`、`index.html:5610-5617` |
| P1-5 | P1 | root + 无沙箱 Chromium/LibreOffice 处理不可信输入 | `main.py:2095-2119`、`main.py:4459-4460`、`main.py:5913-5914`、`ops/README.md:33` |
| P1-6 | P1 | IndexedDB 离线队列未按账号隔离，存在跨账号补传 | `index.html:4593-4677`、`index.html:5668-5714`、`index.html:5941-5946` |
| P1-7 | P1 | Windows 壳允许非 HTTP(S) 内部导航并对外部 URI 直接 ShellExecute；易耗品先履约后入账 | `winapp/MyAIErrorNotebook/Program.cs:184-196`、`537-551`、`459` |
| P2-1 | P2 | 邮件发送缺少按 IP 上限，验证码/发送节流存在并发竞态 | `main.py:7008-7030`、`main.py:7329-7378`、`main.py:9574-9590` |
| P2-2 | P2 | 每个请求都跑建表/索引/迁移并 `UPDATE`，SQLite 未启用 WAL/外键 | `main.py:280-432` |
| P2-3 | P2 | 密码下限 6 位、仅按 IP 内存限流、登录/验证码尝试非原子 | `main.py:6205`、`main.py:7388-7405`、`main.py:9461`、`main.py:9718-9730` |
| P2-4 | P2 | 外部检索内容直接拼进系统提示，且 Tavily 等处理方未同步到隐私政策 | `main.py:6824-6871`、`main.py:8899-8913`、`static/privacy.html:82-93` |
| P2-5 | P2 | 管理后台存储统计漏算 `page_*` 与 `figure/`；真实数据文件权限过宽 | `main.py:11703-11740`、当前 `mistakes.db=644`、媒体文件多为 `664` |
| P2-6 | P2 | 部署文档与代码漂移，缺少 Chromium/LibreOffice 安装项 | `README.md:76-77`、`README.md:240-246`、`DEPLOY.md:45-85` |
| P2-7 | P2 | 单文件巨石、宽泛异常吞噬、无 CI/锁文件/类型门禁 | `main.py` 14,432 行、`index.html` 8,945 行、422 个后端函数 |
| P3-1 | P3 | `.session_secret` 读取时 `strip()` 可能导致重启后密钥变化；每次 AI 调用新建客户端 | `main.py:6254-6265`、`main.py:1914-1915` |
| P3-2 | P3 | `--reclean` 命令行只处理 `user_id=0` 的老数据 | `main.py:14183-14197` |
| P3-3 | P3 | CSP 保留 `unsafe-inline`/`unsafe-eval`；i18n 依赖 DOM 文本替换；弹窗焦点管理不足 | `main.py:9353`、`static/i18n/i18n.js:275-433`、`index.html:3260-3301` |

## 关键问题详述

### P0-1 Store 购买权益可被伪造请求直接开通

位置：`main.py:10786-10954`；`STORE.md:140-157`；`tests/integration_test.py:591`。

当前逻辑是：

- `STORE_VERIFY_URL` 默认空；未配置时 `_verify_store_purchase_external()` 返回 `None`。
- `store_purchase()` 只在返回值为 `False` 时拒绝，`None` 继续入账。
- 因此任意已登录用户向 `/api/store/purchase` 提交 `{sku: "gcl_pro_max_monthly", token: "任意非空值", source: "native"}` 即可获得 31 天会员；加量包同理。
- `/api/store/sync` 只要求历史表里有同一 SKU 的流水，而该流水可以由上述接口伪造，所以无法形成第二道防线。
- 现有集成测试明确断言“伪造 token 会授予 Pro”，等于把漏洞固化成了回归预期。

隔离复现结果：在临时库中关闭外部验证，用自造的 token 调用 `store_purchase`，返回额度计划为 `pro_max`。

影响：可以直接绕过收费；普通课程账号既能免费使用全部高阶额度，也能伪造任意加量包。该问题与“额度不硬拦截”叠加后，商业权益和 DeepSeek 成本均失去控制。

建议：

1. 配置缺失时默认 **fail closed**。在真正实现服务端收据核验前，购买接口返回 503/403，不授予任何权益。
2. 接入 Microsoft Store Collections/Reporting 等官方服务端校验，绑定已验证的 Microsoft 用户与本站用户，保存不可伪造的唯一交易标识；不要接受客户端自造时间戳 token。
3. 订单先写 `pending`，只有服务端验证通过才变 `granted`；同步接口只能核对已有已验证订单。
4. 修正集成测试：任意 token、重放伪造订单、伪造 `listPurchases` 都必须返回拒绝且额度不变。

### P1-1 定时维护误删活跃题目的整页原图

位置：`main.py:14304-14356`；整页原图写入点见 `main.py:2470-2475`、`main.py:13330-13338`；定时任务见 `ops/README.md:28`。

`maintenance_cleanup()` 构造 `active_paths` 时只加入 `orig_path` 和 `clean_path`，没有加入 `page_path`，随后对 `ORIGIN_DIR` 执行扫除。因为 `page_path` 正是 `origin/page_{id}.jpg`，任何存在超过一小时的整页原图都会被当作孤儿文件删除。

隔离复现结果：同一道题同时引用 `origin/original_1.jpg`、`clean/clean_1.jpg`、`origin/page_1.jpg`，仅把三个文件时间调到两小时前，再执行维护；结果前两者保留，`origin/page_1.jpg` 被删除。

影响：正常题目的“不规则重裁”源文件丢失；后续重裁报“原图文件不存在”。每日维护一旦运行，这个功能会在用户无感知的情况下逐步损坏。

建议：把 `page_path` 加入 `active_paths`；将媒体引用收集写成单一函数并复用；给维护清理增加“有引用必保留”的测试。

### P1-2 注销、导出和隐私承诺不一致

位置：`main.py:10544-10635`、`main.py:10645-10745`、`main.py:10476-10508`、`index.html:3284-3297`。

存在三项相关问题：

1. `_delete_own_account()` 只查询并删除 `orig_path`、`clean_path`、缩略图、动画和插图裁剪，没有删除 `page_path`。隔离复现后，注销成功但 `origin/page_1.jpg` 仍留在磁盘。只有在之后维护扫孤儿时才可能删除；若维护未运行，会长期保留整页原卷影像。
2. `/api/account/export` 也没有把 `page_path` 加入媒体清单，用户无法完整导出自己的全部照片。
3. 快速注册账号和体验账号的 `pw_hash` 为空。当前注销接口强制 `verify_password()`，体验账号又不能通过 `/api/password` 设密码，页面注销框也强制输入当前密码，所以这类用户无法在应用内自助注销。

影响：与 `static/privacy.html` 中“随时永久删除账号、题目、照片、对话、动画”的说明不一致；对未成年人数据的删除权控制不完整。

建议：

- 将账号删除、错题彻底删除、维护清理统一到一套媒体清单，必须覆盖 `orig_path`、`clean_path`、`page_path`、缩略图、插图、动画及未来新增字段。
- 数据导出同样覆盖 `page_path`。
- 为无密码账号提供“用户名 + 新短信/邮件验证码”或短期再认证确认；体验账号允许在明确二次确认后删除。
- 清理该账号关联的 `login:*`、`reset:*` 手机/邮箱验证码和 `gbind:{uid}` 记录；`mail_log` 可保留为反滥用日志，但要公布保留期限。
- 文件删除失败时应返回可追踪任务，而不是一次性响应后丢失清单。

### P1-3 后台任务与上传资源没有硬上限

位置：`main.py:4824-4849`、`main.py:12647`、`main.py:12741-12766`、`main.py:12812-12854`、`main.py:12870-12890`。

当前存在多重无界资源：

- 照片上传使用无界 `queue.Queue()` 和单工作线程。正式账号额度不硬拦截，攻击者或故障客户端可以持续堆积 40MB 上传任务；所有用户共享一个消费者的速度，容易造成全局排队与磁盘占满。
- `await file.read()` 在校验大小前把上限 40MB 的文件整体读入内存；超过上限的请求仍会先占用内存。图片解码也没有显式设置像素上限/关闭 decompression bomb 风险。
- 文档单次上限为 30 页，每页最多拆 12 题，共可产生 360 条题目；每条题干含“如图”等关键词时会调用 `_spawn_figure_extraction()` 直接新建原始线程。没有全局信号量或线程池上限，可能瞬间并发数百个外部 AI 请求。
- 上传任务和重裁任务只存在进程内字典中，重启即丢失，前端轮询会得到 404；临时上传文件缺少启动时清理。

建议：

1. 使用有界队列和全局/每用户并发上限，队列满时返回 429；把任务、重试和状态持久化到 SQLite 任务表或独立任务系统。
2. 上传流式写入临时文件并在写入过程中累计大小，达到限制立即中止；显式设置 Pillow 最大像素、`Image.verify()` 与异常尺寸检查。
3. 插图提取放入统一有界工作池，按用户和全局限流；同一批文档不要为每条题创建无限线程。
4. 增加 `/tmp/gcl_upload_*`、导出 ZIP 临时文件的启动清理与定期清扫。

### P1-4 额度只是提示，没有真正控制成本

位置：`main.py:829-870`、`main.py:12495`、`main.py:12824`、`main.py:13885`、`main.py:13929`、`index.html:5610-5617`。

对于非体验账号，`quota_take()` 在免费、会员、加量包都用完后返回 `{"source": "over"}`，不是 `None`。所有端点只判断返回值是否为空，因此调用照常执行。前端也明确写着“正式账号额度用完不拦截”。

如果这是产品上有意选择的“软付费墙”，应在产品、定价页和 Store 文案里讲清楚，避免用户误解购买额度具有约束力。但从服务可靠性和成本安全看，至少需要：

- 会员/免费额度之外设置不可绕过的熔断上限（例如每账号每日/每小时 AI 调用数）；
- 触发上限时返回 429/402，并给出明确提示；
- 对动画生成、答案复核等高成本调用使用更严格上限；
- 在后台暴露每个账号和全站的调用成本与异常增长告警。

### P1-5 root + 无沙箱浏览器/文档转换器处理不可信文件

位置：`main.py:2095-2119`、`main.py:3423-3468`、`main.py:4411-4467`、`main.py:5893-5927`、`main.py:6085-6111`、`ops/README.md:33`。

当前生产说明明确写着 systemd 服务仍以 root 运行。用户上传的 Word/RTF/ODT 会交给 LibreOffice 无头转换；AI 生成的 SVG 会交给 Chromium 渲染成 PNG，PDF 导出也启动 Chromium。Chromium 参数包含 `--no-sandbox` 和 `--allow-file-access-from-files`。

此外，服务端 SVG 过滤是正则黑名单式实现，实测以下输入不会被去掉：

- `<a href=javascript:alert(1)>`（未加引号的 `href`）；
- `<a xlink:href=javascript:alert(1)>`；
- `<rect style=background:url(https://example.com/...)>`（未加引号的 style）。

浏览器端通常还有 DOMPurify 第二道过滤，但在 `_render_figure_candidate_png()` 中，过滤后的 SVG 会直接写入本地 HTML 并由 Chromium 打开，没有第二次 DOMPurify。对 root 进程、文件访问开启、网络未完全隔离的浏览器来说，这是不必要的攻击面。

建议：

1. 先把线上服务迁到独立低权限用户和 systemd 沙箱；`ReadWritePaths` 只开放数据目录，源码目录应只读。
2. 去掉 `--no-sandbox`，为每次渲染使用独立临时 profile，关闭网络/文件系统外读能力；必要时在容器、bubblewrap 或独立 worker 中执行。
3. Chromium 导出不要依赖 `--allow-file-access-from-files`：把 CSS/JS/字体以 data URI 或受控本地 HTTP 服务注入。
4. SVG 使用成熟白名单净化器（例如服务端 DOM/HTML parser + 属性白名单，或固定转成安全图元），不要只靠正则黑名单；服务端渲染前再执行一次白名单。
5. LibreOffice 转换在低权限、无网络、资源受限的独立进程/容器中运行，并限制输出文件大小与页数。

### P1-6 离线上传队列存在跨账号串号

位置：`index.html:4593-4677`、`index.html:5668-5714`、`index.html:5941-5946`。

IndexedDB 数据库 `gcl-offline` 是浏览器全局的；队列项只保存图片 Blob、subject、mode、single 和时间，没有保存所属用户。退出登录只删服务端 Cookie，不清空队列。下一次任一账号登录后，初始化逻辑会自动执行 `drainOfflineQueue()`，把队列里的所有图片上传到当前登录账号。

典型场景：用户 A 离线时将照片加入队列，因网络或额度原因暂未补传；退出后用户 B 在同一浏览器登录，系统会把 A 的照片上传到 B 的账号。

建议：队列项写入创建时的 `uid`/账号标识；补传前只取当前会话 uid 匹配的项；切换账号时提示保留或清除，绝不跨用户补传；注销账号时同步清理对应队列。补充“账号 A 离线入队 -> 退出 -> 账号 B 登录”的浏览器回归测试。

### P1-7 Windows 壳的协议边界与易耗品履约顺序

位置：`winapp/MyAIErrorNotebook/Program.cs:184-196`、`537-551`、`459`。

- `IsInternalNavigation()` 对无法解析的 URI 和非 `http/https` 协议统一返回 `true`，所以 `file:`、`data:`、`javascript:` 或其他自定义协议不会被取消。
- `OnNewWindowRequested()` 对外部 URI 直接 `Process.Start(UseShellExecute=true)`，没有协议白名单，网页中的恶意链接可以触发本机注册的任意协议处理器或打开本地文件。
- 加量包在调用微软 `ReportConsumableFulfillmentAsync()` 后才把凭证交给后端；如果后端随后拒绝或网络失败，微软侧已标记履约完成，而本站未必入账，容易产生“钱已扣但权益丢失”的争议。

建议：

- 只允许精确的 `https://goodgoodstudy.cc` 主站导航；其他 HTTP(S) 外链只允许在系统浏览器打开；所有非 HTTP(S) 协议一律拒绝。
- 若需要 `mailto:`，单独加入精确白名单。
- 加量包建立可恢复的“购买 -> 服务端/本地账本确认 -> 微软履约确认”状态机，并记录微软 tracking id；不要先做不可逆履约再依赖客户端保存凭证。

## 中低优先级问题

### P2-1 邮件发送限流缺口与验证码并发竞态

`mail_throttle()` 只按调用方传入的 key 限流，通常就是目标邮箱；邮件发送路径没有按 IP、网站全局的发送上限（`main.py:7008-7030`、`main.py:9574-9590`）。攻击者可从单一 IP 向大量不同邮箱触发验证码，造成垃圾邮件和 SMTP 配额消耗。

`mail_throttle()`、`sms_throttle()` 都是先 `SELECT` 再 `INSERT`，没有 `BEGIN IMMEDIATE` 或唯一窗口约束；并发请求可同时通过检查。`sms_throttle_undo()` 会删除最近 15 秒内同 IP/手机号/全局的记录，可能顺带抹掉另一个并发成功请求的节流行。验证码 `attempts` 检查也不是原子消费。

建议：数据库内用原子事务/唯一约束或 Redis 滑动窗口；补齐邮件按 IP/全局上限；验证码验证使用类似 `UPDATE ... SET attempts=attempts+1 WHERE id=? AND attempts<5` 并检查 `rowcount`；不要通过删除节流记录来实现失败回滚，改为预占后显式释放。

### P2-2 SQLite 连接开销和锁竞争

`get_conn()` 在每个请求上查询表数量、执行多组 `CREATE TABLE/INDEX IF NOT EXISTS`、检查列并执行 `UPDATE mistakes SET subject=...`，最后 `commit()`（`main.py:280-432`）。认证中间件也会为每个已登录请求调用它。即使数据和索引已存在，仍会带来无谓的 schema 查询、写锁和磁盘同步；当前也没有启用 WAL、外键或显式 `busy_timeout`。

建议：迁移只在启动时执行，使用 `schema_migrations` 版本表；运行期连接只配置 `journal_mode=WAL`、`foreign_keys=ON`、`busy_timeout`；数据迁移不要放在连接工厂里。

### P2-3 口令与登录防护

密码最小长度只有 6 位（`main.py:9461`）；登录失败只按 IP 记在进程内存中（`main.py:7388-7405`），没有按账号的失败计数，也没有持久化。多个 IP 可对已知用户名分布式尝试，服务重启会清零。PBKDF2 120,000 轮对 2026 年公网服务也偏低，且没有密码强度/泄露密码检查。

建议：提高到至少 10–12 位（体验账号除外），加入弱口令拒绝；按账号 + IP 双桶限流并持久化；评估升级 PBKDF2 轮数并支持登录时渐进升级；为管理员会话增加主动失效全部设备的能力。

### P2-4 外部检索与隐私政策/提示注入

`search_material()` 会把学生问题发送给 DeepSeek 搜索和可选的 Tavily（`main.py:6824-6871`），而线上隐私政策第三方表没有列 Tavily；政策仍列出 CDN Tailwind/jsDelivr，但主站资源实际全部自托管。若启用 `STORE_VERIFY_URL`，用户名、用户 ID、SKU 和购买 token 也会发送给该外部服务，同样应在隐私政策中披露。

外部网页摘要被直接拼进系统提示（`main.py:8899-8913`）。虽然提示要求“不要念答案”，但外部内容仍可能包含提示注入，诱导模型忽略教学约束。建议使用明确的数据边界标记、将外部资料降权为引用而非指令、回答显示来源，并在高风险场景禁用检索；同步更新隐私政策第三方清单和保留说明。

此外，应用面向未成年人，但注册流程没有年龄声明或监护人同意流程，仅在隐私政策里写明“未满 14 周岁请在监护人同意下使用”。若正式进入相关市场，需要产品、法务共同补足。

### P2-5 数据权限和管理后台统计

当前工作区中真实数据库 `mistakes.db` 权限为 `644`，部分真实媒体文件权限为 `664`，本机其他用户可读。虽然文件已被 `.gitignore` 排除且未进入版本库，但生产环境仍应使用服务专用用户和 `umask 077`，数据库设 `600`，媒体目录设 `700`/文件设 `600`。

`_scan_static_by_owner()` 的文件名正则只识别 `original_*`、`clean_*`、`thumb_*`、`anim_*`，不含 `origin/page_*` 和 `figure/*`（`main.py:11703-11740`）。因此管理后台的“本应用占用/每账号占用/孤儿文件”统计会系统性低估真实磁盘占用。

### P2-6 部署文档和真实依赖不一致

- `README.md:76-77` 仍说启动会生成 `password.txt`，但当前代码没有写入或读取该口令文件；`README.md:1139` 的 `APP_PASSWORD` 也已失效。
- `README.md:240` 仍要求手工修改 `main.py` 里的 `secure=True`，实际已由环境变量 `COOKIE_SECURE` 控制。
- `DEPLOY.md` 的 apt 依赖没有安装 Chromium 和 LibreOffice；Word 上传和全新题 PDF/插图渲染依赖这两个外部程序，缺装时自动降级或直接失败。
- README 仍包含“直接把 TCP 8000 对 0.0.0.0/0 开放”的早期操作指引，和当前 HTTPS/Caddy 方案的默认安全目标冲突。

建议把 README 收缩为当前有效说明，把历史过程迁移到 `docs/history/`；部署手册增加依赖检测命令和启动前自检。

### P2-7 架构与工程门禁

`main.py` 14,432 行、422 个函数，`index.html` 8,945 行；多个核心函数 100–240 行，大量 `except Exception: pass` 会吞掉真实错误。前端没有构建步骤，依靠浏览器内 Tailwind 和 Vue 全局包，页面共 460KB 级文档源。

建议按以下边界拆分：`config`、`db/migrations`、`auth/security`、`media/storage`、`ai/providers`、`ai/prompts`、`figures`、`export`、`admin`、`jobs`；前端拆成组件并采用稳定语义 key 的 i18n。建立 CI：Python 编译、单元测试、集成测试、JS 检查、依赖审计和至少一套无头浏览器 smoke；Python 使用约束文件，前端锁定包版本，并把 vendored JS 的版本、来源、许可证和哈希登记到 SBOM。

### P3 其他改进

- `_load_secret()` 生成原始随机的 32 字节后写入文件，重启时却读取并 `.strip()`；若随机密钥首尾恰好是空白字节，重启后密钥会变化，导致全员掉线。应使用 base64url 文本格式，或读取原始字节绝不裁剪，并采用 `O_CREAT|O_EXCL` + `write` + `fsync` + 原子替换。
- `_client()` 每次请求都创建新的 OpenAI 客户端；应复用一个带连接池的客户端，并在 lifespan 关闭。
- `reclean_all()` 的 SQL 使用 `current_uid()`，命令行下默认是 0，只会处理旧的无主数据；CLI 维护命令不应按当前请求用户过滤。
- CSP 当前允许 `unsafe-inline` 和 `unsafe-eval`（`main.py:9353`）。建议把脚本外置并改用 nonce/hash，确认 Tailwind/Vue 构建产物不需要 `unsafe-eval` 后移除。
- i18n 通过全 DOM `MutationObserver` 替换文本节点，复杂且对流式问答有额外遍历成本；建议逐步迁移到 Vue 响应式 key。
- 多个弹窗缺少完整焦点陷阱和关闭后焦点恢复；语言选择器也没有 Escape 关闭和焦点管理，建议补齐 WCAG 基础行为。

## 亮点与做得好的部分

- **隔离意识强**：照片、动画、插图都按 `user_id` 鉴权，错误统一 404；管理员与用户使用独立 Cookie 和独立 HMAC 域。
- **AI 质量门禁可信**：答案、变式题、插图都有独立复核和确定性几何校验，并有离线反对照样例。
- **动画安全模型正确**：不透明源 `sandbox allow-scripts` 阻断 Cookie 与同源 API，且前端 iframe 也重复设置 sandbox。
- **测试意识高于同类项目**：API 集成、浏览器响应式、主题、离线队列、国际化、AI 质量和 FSRS 回测都有实际脚本，且在隔离数据库运行。
- **数据生命周期已有基础**：回收站、定时清理、热备份、数据导出、管理员审计和账号删除框架都已存在，问题主要是清单复用不足。
- **多语言覆盖完整**：20 种语言词表结构一致，有词表生成与浏览器回归；RTL 和时区也已有处理。
- **注释解释了很多踩坑原因**：尤其会话版本、IP 代理、媒体鉴权和 AI 复核部分，对后续维护很有帮助。

## 验证结果

本次未修改代码，执行结果如下：

| 检查 | 结果 |
|---|---|
| Python 语法编译 | 通过 |
| 项目内 JS `node --check` | 通过 |
| 词表/配置 JSON 解析 | 通过 |
| `tests/ai_quality_test.py` | 12 项全部通过 |
| `tests/figure_pipeline_test.py` | 20 项全部通过（含真实 Chromium） |
| `ops/fsrs_backtest.py --self-test` | 通过 |
| 隔离 API 集成测试 `tests/integration_test.py` | `172/172` 通过 |
| 隔离浏览器快速回归 `tests/quick_ui.js` | `19/19` 通过 |
| 临时库复现维护清理缺陷 | 已复现：活跃题目的 `page_path` 被删 |
| 临时库复现个人注销缺陷 | 已复现：注销成功后 `page_path` 残留 |
| 临时库复现购买绕过 | 已复现：任意非空 token 直接获得 `pro_max` |

需要注意：测试全部通过不代表可发布。特别是集成测试把“伪造 Store token 可直接授予 Pro”写成了成功条件，且当前测试没有覆盖维护清理、账号切换后的离线队列、无密码账号注销、验证码并发、上传资源上限和 Windows 协议边界。

## 建议修复顺序

### 发布阻断（立即）

1. 关闭 Store 无验证入账路径；未配置可靠服务端验证时拒绝购买入账。
2. 修复 `page_path` 在维护清理、个人注销和数据导出中的遗漏。
3. 为正式账号额度增加服务端硬上限，给上传/重裁/插图任务加有界并发与队列上限。
4. 给离线队列增加账号维度，退出/切号时禁止跨用户补传。

### 第一周

1. 将生产服务迁移到非 root；限制 systemd 写路径；为 Chromium/LibreOffice 加沙箱/网络限制。
2. 替换正则 SVG 净化，保护所有服务端浏览器渲染入口。
3. 修复 Windows 壳协议白名单和易耗品履约顺序。
4. 补齐邮件 IP/全局限流、原子验证码尝试和节流回滚。

### 两周内

1. SQLite 迁移改为版本化启动任务，启用 WAL/外键，减少每请求写锁。
2. 拆分后端与前端模块，加入 CI、依赖锁定、类型/静态检查和覆盖率门槛。
3. 编写新回归：维护保留 `page_path`、完整注销/导出、跨账号离线队列、伪造购买拒绝、并发节流、超大/高像素上传、Windows 导航拒绝测试。
4. 清理 README/DEPLOY/STORE 的历史说明，补充 Chromium、LibreOffice、权限和备份恢复演练。

## 建议验收标准

- 任意伪造 Store token 或 `listPurchases` 返回时，账号计划、额度和订单状态均不变化。
- 运行 `python3 main.py --maintenance` 后，所有未删除题目的 `orig_path`、`clean_path`、`page_path` 仍可正常访问。
- 普通账号、快速注册账号、体验账号都能完成二次确认后自助注销，且数据库和全部媒体文件无残留。
- 账号 A 离线入队后退出，账号 B 登录不会自动上传 A 的图片。
- 上传队列达到上限时返回明确 429；单次 30 页/360 题文档不会触发无界线程和外部请求。
- 生产进程为非 root；Chromium 不允许无沙箱运行，LibreOffice 无外网且资源受限。
- CI 中上述回归和现有 172 项 API 测试全部通过。

---

## 第二轮复核（2026-12-30，HEAD `659943c`）

### 复核结论

首轮列出的主要发布阻断项已经得到实质修复：Store 默认 fail closed 并接入 Collections 服务端购验；`page_path` 已纳入统一媒体生命周期；正式账号额度改为硬拦截；上传队列、文档、重裁、插图提取已有并发上限；离线队列按 `owner_uid` 隔离；密码策略、PBKDF2、SQLite WAL、原子限流、SVG 清洗和 Windows 协议白名单均已落地。

但第二轮仍发现几项值得在下一迭代优先修复的边界问题，其中最严重的是两处支付权益一致性问题：

1. **订单落库与权益发放不在同一事务。** 订单提交后若进程崩溃或用户额度更新失败，重试会返回 `already_granted=True`，但会员/加量包实际上没有到账。隔离环境中已用故障注入复现 `boost_q=0`。
2. **注销账号没有清理 `store_key_bindings`。** 账号删除后，同一 Microsoft Store 用户凭证仍绑定到已删除的 uid；该用户重新注册后再次使用同一 key 会被 409 拒绝。隔离环境已复现。
3. **文档上传在扣额度前就执行重解析/转换。** 额度已耗尽的账号仍能反复触发 LibreOffice/PDFium 转换并占住全局文档信号量；照片上传也会在队列/额度检查前把最多 40MB 数据完整读入内存。
4. **英文界面聊天区出现中文 UI 标签。** 因 i18n 将整个 `.chat-msg-item` 跳过，思考过程、展开/收起、动画预览等界面文字不再翻译；已在真实浏览器复现。

本轮未发现新的“无需登录接管服务器或直接读取他人照片”漏洞；除上述支付一致性和资源边界外，其余新发现主要是兼容路径、分页竞态、迁移和纵深防御问题。

### 首轮问题状态

| 首轮 ID | 当前状态 | 复核说明 |
|---|---|---|
| P0-1 购买绕过 | **已关闭** | 无验证器返回 503，Collections 查询与交易唯一约束已接入；伪造 token 不再开通权益 |
| P1-1 维护误删 `page_path` | **已关闭** | 统一媒体清单已覆盖并进入安全回归测试 |
| P1-2 注销/导出遗漏 | **基本关闭** | `page_path`、插图、缩略图、无密码账号注销均已补齐；但 Store key 绑定仍残留，见 R2-2 |
| P1-3 无界任务/上传 | **部分关闭** | 队列、信号量、临时文件、像素上限已补；仍有读取/转换早于配额检查及旧 IndexedDB 条目迁移问题，见 R2-3、R2-10 |
| P1-4 额度不硬拦截 | **已关闭（主要路径）** | 正式账号额度耗尽返回 402；导出答案与重裁已计费；文档转换仍有额度前重活，见 R2-3 |
| P1-5 root/浏览器处理 | **部分关闭** | 已要求非 root、增加 CSP/LibreOffice rlimit；仍保留 `--no-sandbox`、源码可写和 `preexec_fn` 风险，见 R2-8 |
| P1-6 离线队列串号 | **已关闭（新数据）** | 新条目带 `owner_uid`；升级前无 owner 的旧条目被隐藏且无法清理，见 R2-10 |
| P1-7 Windows 协议/履约 | **基本关闭** | 协议白名单与后端入账后再履约已实现；主站 host 校验未限定端口，见 R2-9 |
| P2-1 邮件限流/竞态 | **已关闭** | 邮箱/IP/全站限额与 `BEGIN IMMEDIATE` 原子预留已实现 |
| P2-2 SQLite 每请求迁移 | **已关闭** | 初始化改为首次执行，WAL/外键/busy_timeout 已开启；尚无版本化 migration 表 |
| P2-3 密码策略 | **已关闭** | 最低 10 位、弱口令拒绝、310k 轮 PBKDF2、双桶登录限流已实现 |
| P2-4 外部检索/隐私 | **基本关闭** | 外部资料边界已加、隐私政策已补来源；未成年人同意流程仍暂缓 |
| P2-5 存储统计/权限 | **已关闭** | 统计纳入 `page_*`/`figure`；目录收紧到 700、新文件受 `umask 077` 保护 |
| P2-6 文档漂移 | **基本关闭** | README/DEPLOY/ops 已更新；仍建议增加启动自检 |
| P2-7 巨石/CI | **未关闭** | `main.py` 增至 15,929 行、`index.html` 9,441 行；仍无仓库内 CI 工作流 |
| P3-1 secret/客户端复用 | **已关闭** | base64url secret 与 OpenAI 客户端缓存已实现 |
| P3-2 `--reclean` | **已关闭** | CLI 已不再按 `current_uid()` 过滤 |
| P3-3 CSP/i18n/无障碍 | **部分关闭** | 无障碍和 i18n 性能有改进；新增聊天区翻译回归，CSP 仍含 `unsafe-eval`，见 R2-4、R2-11 |

## 第二轮新发现问题

| ID | 级别 | 主题 | 主要位置 |
|---|---|---|---|
| R2-1 | P1 | Store 订单与权益发放非原子，崩溃/失败会永久丢权益 | `main.py:11919-11932`、`main.py:12030-12046`、`main.py:12194-12210` |
| R2-2 | P1 | 注销后 `store_key_bindings` 残留，重注册被 409 拒绝且个人关联未清除 | `main.py:798-805`、`main.py:11085-11158`、`main.py:13527-13550` |
| R2-3 | P1 | 文档重转换和照片整包读取发生在额度/队列准入之前 | `main.py:14265-14283`、`main.py:14350-14353`、`main.py:14373-14396` |
| R2-4 | P2 | 英文聊天消息内所有 UI 标签保持中文 | `index.html:2921-3022`、`static/i18n/i18n.js:221` |
| R2-5 | P2 | “加载更多”缺少请求取消/筛选代次校验，切换筛选后可回填旧筛选数据 | `index.html:6691-6758` |
| R2-6 | P2 | 导出答案解析缺少额度预检，部分生成成功后仍返回 200；缓存写库失败时不会退款 | `main.py:3518-3571`、`main.py:15618-15638` |
| R2-7 | P2 | 旧 PWA `PaymentRequest` 购买路径仍缺少 pending 队列、失败 `complete` 和 consume 恢复 | `index.html:6135-6169` |
| R2-8 | P2 | 服务单元仍允许修改源码/环境文件；Chromium 仍为 `--no-sandbox`；LibreOffice 使用线程进程中的 `preexec_fn` | `ops/cuoti.service.example:25`、`main.py:2284`、`main.py:4670`、`main.py:6150`、`main.py:6334` |
| R2-9 | P2 | Windows 主站校验只检查 scheme+host，未限定默认端口 | `winapp/MyAIErrorNotebook/Program.cs:186-190` |
| R2-10 | P2 | 升级前 IndexedDB 条目无 `owner_uid` 后不可见且不清理；文档超 30 页静默截断；文档图片未走统一像素上限 | `index.html:4687-4780`、`main.py:2240`、`main.py:2317-2322` |
| R2-11 | P2 | 动画 CSP 仍放行 jsDelivr 子资源，模型生成的 HTML 可通过外部 URL 外传内容 | `main.py:8818-8820`、`main.py:12906-12915` |
| R2-12 | P3 | 退出登录会递增全局 `session_ver`，静默踢掉所有设备；与当前确认文案不符 | `main.py:11037-11052`、`index.html:6380-6386` |
| R2-13 | P3 | 邮件/短信节流的 thread-local 预留 ID 在成功路径不清理，常驻线程会缓慢积累映射 | `main.py:7372-7384`、`main.py:7787-7802` |

### R2-1 Store 订单与权益发放非原子

`_store_purchase_collections()` 先在事务中插入并提交 `store_orders`，随后才在另一个连接/事务里调用 `quota_set_plan()` 或 `quota_add_boost()`（`main.py:11919-11932`）。`_store_sync_collections()` 的加量包恢复同样是先提交订单，再执行 `quota_add_boost()`（`main.py:12030-12046`）。旧外部验证路径和 legacy 路径也有同样结构（`main.py:12194-12210`）。

如果进程在两次提交之间退出、磁盘写入失败或额度更新抛错：

- 订单已经是 `granted/verified=1`；
- 重试购买时命中已存在订单，直接返回 `already_granted=True`，不会再补加额度；
- 同步恢复场景下，若该加量包仍未履约，后续同步还会把它消费掉，进一步失去自动恢复机会。

隔离复现：模拟 `quota_add_boost()` 第一次抛错，再恢复函数并重试同一交易；第二次返回 `already_granted=True`，但账户 `boost_q=0`。

建议：把 `store_orders` 插入与用户计划/额度更新放进同一个 `BEGIN IMMEDIATE` 事务；或将 `store_orders` 作为唯一账本，由幂等的 `reconcile_entitlements()` 根据未应用订单补齐权益。恢复逻辑不能在发现订单已存在时直接跳过期，应依据 `entitlement_applied` 或账本对账保证最终一致。增加故障注入回归测试。

### R2-2 注销不清理 Store key 绑定

`store_key_bindings` 保存 SHA-256(key) 与 `user_id`（`main.py:798-805`）。自助注销和管理员删号都删除了 `store_orders`，但没有删除该表（`main.py:11135-11158`、`main.py:13527-13550`）。

隔离复现：用户 A 绑定 key 后注销，`store_key_bindings` 仍剩 1 行；随后新账号 B 使用同一 key 调用绑定，得到 409。若重置时拿到的是同一站内用户名/同一 Microsoft 身份，用户会既失去已购权益，又被自己的旧绑定挡住，无法恢复购买。即使 Microsoft 每次都签发新 key，表里仍残留与已删除 uid 的关联，不符合“删除账号及其个人数据”的说明。

同时要区分两类数据：

- `store_key_bindings` 应在注销/删号时删除；
- 已验证交易号可以按隐私政策中“安全审计/法律义务”保留为脱敏、不可关联个人的账本，避免同一交易被删除订单后重新领取。

建议为账号删除补齐 `store_key_bindings`，并设计保留期明确、不可逆哈希化的最小交易账本；增加“购买 -> 注销 -> 同 Microsoft 账号重注册 -> 恢复购买”的集成测试。

### R2-3 重处理发生在额度与队列准入之前

文档上传的上限和信号量只限制了并发数，没有先验证用户额度：

- `upload_doc()` 先占用全局 `_DOC_SEM`，再读取最多 40MB，再调用 `doc_to_pages()` 执行 PDFium 渲染或 LibreOffice 转换（`main.py:14350-14373`）；
- 直到进入 SSE 的逐页循环后才执行第一笔 `quota_take()`（`main.py:14396`）。

额度为 0 的账号仍能反复让服务器转换 30 页 Word/PDF。由于全站只有 2 个文档信号量，两个慢请求即可让所有用户暂时无法上传文档；若客户端保持慢速上传，信号量还会在文件读完前一直被占住。

照片上传则先 `_read_upload_limited()` 汇总为完整 `bytes`（`main.py:14265`），之后才检查每用户待处理数量、队列余量和 `quota_take()`（`main.py:14273-14283`）。并发请求可同时各分配最多 40MB 内存，再在准入处大量失败。

建议：

1. 在读取重型文件前做额度预占/预检，余额不足立即 402；转换完成的页数与首笔扣费建立明确对账。
2. 把“上传接收”和“文档转换”拆成不同信号量/时限，避免慢上传占住 CPU 信号量。
3. 照片上传先流式落到受控临时文件并预留队列槽位，再检查额度与解码，避免先在内存拼接 40MB。
4. 为并发上传/文档转换增加按用户限流，而不只限制全站总并发。

### R2-4 英文聊天区的 UI 控件未本地化

`static/i18n/i18n.js:221` 把整个 `.chat-msg-item` 加入 `SKIP_SELECTOR`，但 `index.html:2921-3022` 在同一容器里不仅渲染 AI 正文，还渲染“思考过程 · 进行中”“展开/收起”“小灯正在想…”“联网查了 N 次”“打开动画”“在页面内预览”等界面控件。

真实浏览器复现：在 `en-US` 下发送一条英文问题，聊天项中输出仍包含：

```text
思考过程 · 5 字
展开 ▼
```

其中 AI 生成内容可以保留原始语言，但这些固定 UI 标签应翻译。现有 globalization 测试只检查首页和弹窗，没有打开带消息的聊天区，因此 72 项全部通过仍未发现该回归。

建议：只对用户正文和 `.rich` AI 内容加 `data-no-i18n`，从跳过选择器中移除 `.chat-msg-item`；增加英文聊天“思考过程/联网检索/动画预览/错误态”回归用例。

### R2-5 分页“加载更多”与筛选切换存在竞态

`loadList()` 使用 `AbortController` 取消上一次列表请求，但 `loadMoreList()` 没有复用该控制器，也不校验当前筛选条件（`index.html:6691-6758`）。

场景：用户在“数学”列表点击“加载更多”，请求尚未返回时切到“英语”；`loadList()` 先完成并展示英语，随后旧的 `loadMoreList()` 返回，将数学题追加到当前英语列表。`seen` 只去重 ID，无法识别数据属于旧筛选。

建议：让 `loadMoreList()` 使用同一 AbortController 或记录请求代次/筛选签名；`loadList()` 启动时中止挂起的分页请求，响应到达时代次不一致则丢弃。增加延迟响应下的筛选切换测试。

### R2-6 答案解析导出的部分成功语义不清

`export_pdf()` 对缺失解析先执行 `ensure_solutions(items)`，但没有检查实际生成数量或余额是否足够（`main.py:15618-15638`）。每道题会在 `_ensure_one_solution()` 中独立扣一次 `chat` 额度；余额只够部分题时，会生成一部分并继续返回 200，其余题在 PDF 中显示“未生成”占位。PDF 内有说明，但 UI 没有提前告知本次会消耗多少额度、将缺少几题，也没有确认/退款路径。

此外，`call_solution()` 成功、`solution_json` 写入数据库失败时，`_ensure_one_solution()` 仍保留本次扣费并返回结果（`main.py:3534-3542`）；结果会用于本次导出，但下次导出会再次付费生成。

建议：导出前按可用额度计算可生成数量，余额不足时明确返回 402/409 或让用户确认“部分导出”；响应中返回 `solutions_generated/solutions_missing`；缓存写库失败时记录可重试缓存或退款。

### R2-7 旧 PWA PaymentRequest 购买分支仍不完整

保留的旧 Edge PWA 分支中（`index.html:6135-6169`）：

- 后端失败或缺少 token 时直接 `throw`，没有调用 `resp.complete('fail')`，支付面板可能悬挂；
- 先 `resp.complete('success')`，再 best-effort 执行 `_dg.consume(token)` 且忽略失败；
- 网络失败没有本地 pending 队列，也没有恢复入口。

1.1.4+ 原生 Collections 路径已解决这些问题，因此仅影响仍使用 1.0.x Edge PWA 包的旧安装。若仍需兼容，应统一到 pending-first 状态机，并在所有异常分支 complete 支付响应；若已决定停止支持，应在客户端禁用旧路径并引导升级。

### R2-8 服务与浏览器纵深防御仍有收缩空间

- `ops/cuoti.service.example:25` 的 `ReadWritePaths=/opt/cuoti /opt/cuoti/static /opt/cuoti/backups` 让运行用户同时可写源码、`.cuoti.env` 和数据库。建议源码/环境文件只读，数据迁移到 `/var/lib/cuoti` 或单独 data 目录写入。
- 三处 Chromium 调用仍使用 `--no-sandbox`（`main.py:4670`、`6150`、`6334`）。非 root 与 CSP 已明显降低风险，但处理模型生成的 SVG/HTML 时仍应使用独立低权限 worker/容器，或验证在 systemd 环境下启用 Chromium sandbox。
- `_soffice_convert()` 在已有多线程的进程中通过 `preexec_fn` 设置 rlimit（`main.py:2284`）。Python 明确不建议在线程环境中使用 `preexec_fn`，存在 fork 后死锁风险；应改用启动包装程序、systemd-run/cgroup 或 dedicated converter worker。
- LibreOffice 仍未进行网络命名空间隔离，恶意文档若触发外链/宏相关能力仍有风险。

### R2-9 Windows 主站校验未限制端口

`Program.cs:186-190` 的 `IsAllowedHost()` 只检查 `https` 和 host 等于 `goodgoodstudy.cc`，没有检查默认端口。因此 `https://goodgoodstudy.cc:8443/...` 会被当作主站：可被 WebView2 内部加载，且 `WebMessageReceived` 的来源校验也会通过。若同主机存在其他 HTTPS 服务，它将获得原生 Store bridge。

建议使用 `Uri.Compare`/`Uri.IsDefaultPort` 限定为精确 origin（默认 443），并增加端口不同拒绝的单元测试。

### R2-10 升级迁移与文档截断的数据完整性问题

1. **旧离线队列不可见**：`OfflineQueue.allFor(ownerUid)` 只返回有 `owner_uid` 的条目（`index.html:4758-4767`），IndexedDB 版本仍为 1，没有升级迁移。升级前已入队、无 owner 的照片会显示数量 0、永不补传、永不清除，也不提示用户。
2. **文档页数静默截断**：`pdf_to_page_images()` 只渲染前 30 页（`main.py:2240`），`upload_doc()` 把 `len(pages)` 当作总页数展示，没有提示“原文件超过 30 页，仅处理前 30 页”。Word 转 PDF 后同样如此。
3. **像素上限不一致**：`normalize_and_save()` 显式拒绝 `>80MP`（`main.py:1646`），但文档图片走 `add_ruler()`/`bytes_to_data_uri()` 解码，没有同样检查；Pillow 的全局 `MAX_IMAGE_PIXELS=80M` 对 80–160MP 仅发出 warning，不会抛异常，仍可能分配数百 MB 内存。

建议：增加 IndexedDB v2 迁移或“未归属离线文件”提示；解析文档返回 `(included_pages,total_pages,truncated)` 并明确提示；建立统一 `decode_image_checked()` 供所有入口复用。

### R2-11 动画 CSP 仍允许外部子资源

动画虽然使用不透明源 sandbox 且 `connect-src 'none'`，但 CSP 仍允许 `script-src/style-src/font-src https://cdn.jsdelivr.net`（`main.py:12906-12915`），提示词也明确允许 jsDelivr（`main.py:8818-8820`）。提示注入可能让模型输出带有学生题干片段的外部脚本 URL；浏览器加载该 URL 仍会把 query/path 传给 jsDelivr，`connect-src` 不能阻止子资源请求。

项目已经自托管 KaTeX。建议从动画 CSP 中移除 jsDelivr，并在动画提示中禁止一切外部资源；用同源 `/vendor/` 或内联代码实现确定性动画。

### R2-12 / R2-13 低优先级行为与内存

- `api_logout()` 对正式账号递增全局 `session_ver`（`main.py:11037-11052`），会让同一账号在其他设备的 Cookie 同时失效；当前确认文案只表达当前设备退出。若这是有意的“退出全部设备”，应显式告知用户；否则应使用会话表按 token 撤销。
- `mail_throttle()` / `sms_throttle()` 将本次预留的 rowid 写入 `threading.local` 映射（`main.py:7372-7384`、`main.py:7787-7802`），成功发送后未移除。长驻线程池中的映射会随已发送目标数量缓慢增长。建议让 throttle 函数直接返回 receipt，由调用方在失败时撤销成功则丢弃。

## 第二轮验证结果

| 检查 | 结果 |
|---|---|
| `tests/security_review_test.py` | `66` 项全部通过 |
| `tests/ai_quality_test.py` | 全部通过 |
| `tests/figure_pipeline_test.py` | `20` 项全部通过 |
| `ops/fsrs_backtest.py --self-test` | 通过 |
| 隔离 API 集成 `tests/integration_test.py` | `182/182` 通过 |
| 隔离快速浏览器 `tests/quick_ui.js` | `19/19` 通过 |
| 全球化浏览器 `tests/globalization_ui_test.js` | `72/72` 通过 |
| Store Collections UI | 通过 |
| 离线队列跨账号浏览器测试 | 通过 |
| 隔离故障注入：Store 写订单后额度更新失败再重试 | 已复现：`already_granted=True` 但 `boost_q=0` |
| 隔离复现：Store 用户绑定后注销再重绑 | 已复现：绑定行残留，新账号得到 409 |
| 真实浏览器复现：英文聊天区 | 已复现：“思考过程 · 5 字 / 展开 ▼”未翻译 |

## 第二轮建议修复顺序

### 立即修复（支付与删除）

1. 将订单落库与计划/加量包发放改为单事务，或增加可恢复的幂等对账状态。
2. 注销/后台删号清理 `store_key_bindings`；明确已验证交易账本的匿名保留策略，防止删除后重复领取。

### 下一次发布前

1. 文档上传在转换前做额度预检；照片上传改为先预留槽位并流式落盘，避免读入整包内存。
2. 修复聊天区 i18n，并补英文聊天状态回归。
3. 修复 `loadMoreList` 的筛选竞态。
4. 为答案解析导出增加额度预检和 `solutions_generated/solutions_missing` 回执。

### 近期加固

1. 收紧 systemd 写路径、移除 Chromium `--no-sandbox`、替换线程环境中的 `preexec_fn`，为 LibreOffice 提供独立无网 worker。
2. Windows `IsAllowedHost` 限定默认端口；旧 PWA 购买路径统一 pending/complete 语义或禁用。
3. 增加 IndexedDB v2 迁移、文档超页/超像素提示和动画 CSP 去 CDN。
4. 将本轮故障注入和浏览器复现固化为回归测试，并纳入 CI。

## 第二轮修复落实记录（2026-12-30 修改后）

本轮已经按评审意见直接修改代码，并补齐自动化回归：

| 发现 | 状态 | 已实施修改 |
|---|---|---|
| R2-1 Store 订单/权益非原子 | **已修复** | 新增事务内 `_quota_set_plan_conn` / `_quota_add_boost_conn`，Collections 购买、恢复与外部队列均在订单同一事务内发放权益；故障注入验证订单回滚且重试正常到账 |
| R2-2 注销残留 Store key 绑定 | **已修复** | 自助注销与后台删号都删除 `store_key_bindings`；安全测试覆盖绑定后注销再重绑 |
| R2-3 重处理早于额度/队列准入 | **已修复** | 文档在读取与 LibreOffice/PDFium 转换前预占首页额度；照片先原子占用每用户 pending 名额和额度，再分块落盘并用 Pillow 解码，不再拼接 40MB 内存 |
| R2-4 英文聊天 UI 残留中文 | **已修复** | 从 i18n 跳过选择器移除 `.chat-msg-item`，仅给用户正文和 AI 生成内容标记 `data-no-i18n`；全球化 UI 测试新增英文聊天控件断言 |
| R2-5 加载更多筛选竞态 | **已修复** | `loadList` 会取消挂起的 `loadMoreList` 并递增代次；分页响应只在筛选代次未变化时追加 |
| R2-6 答案解析导出缺预检 | **已修复** | 导出前按可用 `chat` 额度预检，余额不足返回 402；响应增加生成/缺失计数头；缓存写库失败会退回本次额度 |
| R2-7 旧 PWA 购买路径 | **已修复** | 改为 pending-first；后端失败调用 `complete('fail')`；成功后才 `complete('success')`；核销失败保留 pending 并由同步重试 |
| R2-8 服务/浏览器加固 | **部分修复** | systemd 增加 `ReadOnlyPaths` 保护源码/环境/第三方资源；LibreOffice 改用 `prlimit` 包装，移除线程环境 `preexec_fn`。Chromium `--no-sandbox` 仍因当前宿主禁用 user namespace 保留，需继续做独立 worker/宿主沙箱配置 |
| R2-9 Windows 端口校验 | **已修复** | `IsAllowedHost` 增加 `Uri.IsDefaultPort`，仅接受 `https://goodgoodstudy.cc` 默认端口；.NET 构建通过 |
| R2-10 升级迁移/截断/像素 | **已修复** | IndexedDB 升级到 v2，旧无 owner 条目隔离展示并可手动清理；文档解析返回真实总页数并提示截断；所有图片解码入口统一检查像素上限 |
| R2-11 动画 CSP 外部子资源 | **已修复** | 动画 CSP 移除 jsDelivr 脚本/样式/字体来源；提示词同步禁止任何外部资源，README 已更新 |
| R2-12 退出所有设备提示 | **保留为产品决策** | 后端继续撤销正式账号全部会话；当前文案仍未明确提醒会退出其他设备，后续应统一文案或引入逐会话撤销 |
| R2-13 节流 thread-local 映射 | **已修复** | 新增 `mail_throttle_commit` / `sms_throttle_commit`，成功发送或未知账号占用后释放线程局部预留映射 |

### 修复后验证

| 检查 | 结果 |
|---|---|
| `tests/security_review_test.py` | `75` 项全部通过（新增原子回滚、绑定清理、导出预检、节流提交、文档截断、像素上限） |
| `tests/integration_test.py` | `183/183` 通过（新增零额度文档转换前拦截） |
| `tests/quick_ui.js` | `19/19` 通过 |
| `tests/globalization_ui_test.js` | `73/73` 通过（新增英文聊天控件本地化） |
| `tests/native_store_collections_ui_test.js` | 通过 |
| `tests/native_store_ui_test.js` | 通过 |
| `tests/offline_queue_test.js` | 通过（新增 v1 无 owner 队列隔离与清理） |
| `tests/ai_quality_test.py` / `tests/figure_pipeline_test.py` / FSRS 自测 | 全部通过 |
| Windows `.csproj` Release x64 构建 | 成功，0 error，1 个现有 WindowsBase 版本冲突 warning |
| 真实浏览器 PWA PaymentRequest pending/核销恢复 | 通过 |

当前仍保留的两项非阻断事项是：Chromium 宿主沙箱尚未迁入独立 worker（代码在无 user namespace 环境仍可运行），以及退出登录的“全部设备失效”应补充明确提示或改为逐会话撤销。
