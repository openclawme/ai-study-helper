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
