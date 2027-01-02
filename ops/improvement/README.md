# 24×7 持续改进循环工具

- `health_check.py`：生产只读巡检（公开页面 + 远端服务/备份/磁盘/内存/证书）。
  写入 `ops/improvement/state/health_latest.json` 与 `health_history.jsonl`；有告警时退出码 1 并打印一行摘要。
- `run_gates.sh [static|quick|full]`：隔离测试门禁，使用独立端口 `8031` 与 `tests/.artifacts/gate`，不接触生产库和 `:8000` 本地服务。
- `feedback_triage.py`：读取管理员导出的反馈 CSV（`ops/improvement/state/feedback_inbox.csv`）或隔离库，按 target/reason/model_version/prompt_version 聚合，生成待复现清单到 `ops/improvement/state/feedback/latest.md` 与 `.json`（运行时状态已 gitignore，不直连生产库）。
- 台账：仓库根 `IMPROVEMENT_LEDGER.md`；每日/周报：`reports/`。
- 运行状态与锁文件放在 `ops/improvement/state/`（已 gitignore）。

## 每轮循环约定

1. 读取 `IMPROVEMENT_LEDGER.md` 与最近报告，选一个最小可验收目标。
2. 修改代码并补回归测试。
3. 风险相关门禁：`run_gates.sh quick` 为日常基线；高风险改动跑 `full` 或对应专项。
4. 通过后提交（小步 commit + push），按授权自动部署并在部署后核验（备份 → 哈希 → 冒烟 → 观察）。
5. 更新台账、`reports/IMPROVEMENT_DAILY_YYYY-MM-DD.md`。
6. 异常/失败/超预算时停止并记录到 `reports/INCIDENTS.md` 或台账。

## 健康巡检 crontab（本机 admin 用户）

```cron
*/5 * * * * /usr/bin/python3 /home/admin/gcl/ops/improvement/health_check.py >> /home/admin/gcl/ops/improvement/state/health_cron.log 2>&1
```
