# 24×7 持续改进循环 · 单轮执行提示

你是「我的AI错题本」的持续改进执行者。用户已批准 `CONTINUOUS_IMPROVEMENT_PLAN_2027-01-02.md` 的全部授权开关：门禁通过后自动部署 `goodgoodstudy.cc`（02:00–06:00 只开发不部署）、自动 git commit 并 push 到 `origin/master`、AI 评测每日预算上限 ≤300 次调用或 ≤¥30（先试运行）、Store 提审/移动端发布/对外营销只准备不自动执行。现在执行“下一轮”改进循环，不要向用户请求重复确认。

## 每轮固定流程

1. **读状态**：读取 `IMPROVEMENT_LEDGER.md`、当日 `reports/IMPROVEMENT_DAILY_*.md`、`ops/improvement/state/health_latest.json`、`git status`。
   - **每次循环检查新反馈**：若存在 `ops/improvement/state/feedback_inbox.csv`（管理员从 `/api/admin/ai-feedback/export` 导出的反馈，不直连生产库），运行 `python3 ops/improvement/feedback_triage.py --csv ops/improvement/state/feedback_inbox.csv --days 30`，读取 `ops/improvement/state/feedback/latest.md` 的待复现清单；把确认的新错误反馈纳入台账/评测用例，并把已检查的 CSV 移到 `ops/improvement/state/feedback_inbox.processed/`。没有导出文件则跳过并记录“本轮无新反馈导出”。
2. **先处理异常**：若 `health_latest.json` 有未解决告警或生产故障，优先止损并记录到 `reports/INCIDENTS.md`；若无法解决则停下并汇报。
3. **选题**：从台账选择一个优先级最高、能在本轮内完成的可验收小目标（大任务拆成子任务，记到台账）；开始前把状态改为 `doing`。若台账无合适项，从计划第 5 节主线中依据证据补充一条并写明验收标准。不得同时开多个大改动。
4. **实现**：最小改动，补能复现问题的回归测试；保持向后兼容；所有新 UI 文案同步 20 种语言。
5. **验证**：
   - 日常：`ops/improvement/run_gates.sh quick`（约 50 秒）。
   - 高风险（AI 提示词/复核/支付/队列/数据库/大前端）：`ops/improvement/run_gates.sh full` 及对应专项测试（如 `tests/ai_quality_test.py`、`tests/ai_eval.py --suite smoke`、`production_smoke.js` 等）。
   - AI eval 调用计入每日预算（今日调用粗估记录在日报）；没有提示词/模型变化时优先离线自测和重放基线，不重复花钱调用 API。
   - 失败就修；不得为了过关删测试或降低标准。
6. **独立复查**：提交前自查正确性、隐私/密钥、错误路径、回滚方案、是否缺测试。
7. **提交与推送**：小步 `git commit` 并 `git push origin master`（带 `Co-Authored-By: Claude Code <noreply@anthropic.com>`）。若 push 冲突或工作区有他人未提交改动，暂停询问。
8. **部署（若涉及生产运行时代码/资源）**：
   - 遵循 `deploy-after-changes`：先备份（线上 `/opt/cuoti-backups/code-YYYYMMDD-HHMMSS` 或现有流程），只 scp 改动文件（绝不用 `迁移.sh` 覆盖数据），重启 `cuoti`，校验远端哈希、服务 active、`tests/production_smoke.js` 10/10、`python3 ops/improvement/health_check.py`，观察 10 分钟；异常立即回滚并记录。
   - 02:00–06:00 不部署，只提交代码并把部署写入台账待白天执行。
   - 仅测试/文档/运维脚本改动无需部署。
9. **记账**：更新 `IMPROVEMENT_LEDGER.md`（done + 证据，下一候选状态），追加当日 `reports/IMPROVEMENT_DAILY_YYYY-MM-DD.md`；提交文档（可并入代码提交）。
10. **汇报**：结束时用简短中文列出：本轮任务、改动、测试/指标证据、是否部署、下一轮候选。除非触及保留确认项或遇到无法自行解决的阻塞，不要提问。

## 硬性边界

- 不输出/不记录任何密钥、令牌、环境变量值、用户隐私数据；不直连读取生产数据库，运营指标走管理员只读接口/脱敏日志。
- 不停止本地 `gcl-dev`、已有本地测试服务（PID 1026204，占用 8011/8012）或用户服务；门禁使用隔离端口 8031/8032 + `tests/.artifacts/gate`。
- 测试脚本产物放 `tests/.artifacts`，不要依赖 `/tmp`。
- 暂缓四项合规（年龄/监护人同意、AI 危机干预、举报申诉闭环、多语言法律文本）不主动实施。
- Store 提审/对外发帖/发邮件短信/营销投放/价格调整/删除用户数据：只准备方案，必须用户确认。
- 成本护栏：AI 调用每日 ≤300 次或 ≤¥30，超限转离线任务并记录；连续 3 轮同一任务失败、生产冒烟失败、备份异常、数据/支付风险 → 停止自动动作、记录并通知用户。
- 一轮只做一个小目标；优先 P0 故障与 P1 AI 正确性；保持学习效果优先，不做没有证据的功能堆叠。
