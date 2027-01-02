# 备份恢复与发布回滚演练记录 · 2027-01-03

> 范围：本地合成数据演练（未读写生产数据库，未改动生产主机/服务）。
> 新增工具：`ops/restore_db.py`、`ops/rollback_release.py`；回归测试：`tests/restore_rollback_test.py`（21 项）。

## 演练对象与结果

| 项目 | 演练内容 | 实测结果 |
|---|---|---|
| 数据库备份校验 | 合成 1 账号 / 1500 道错题的 SQLite 库（720,896 字节），经 `main.backup_database()` 生成 `mistakes_*.db` | `--verify-only` 退出码 0，`integrity_check=ok`，表/列检查通过，计数一致 |
| 数据库恢复 | 用上述备份替换含旧数据的 `mistakes.db`（含旧 `-wal/-shm` 残留） | 退出码 0，**本地恢复耗时 27ms**；数据完整恢复；旧目标自动保存为 `mistakes.db.pre-restore-*`；旧 WAL/SHM 清除；权限 600 |
| 数据库恢复失败保护 | 损坏备份（非 SQLite 字节）、空/缺表/缺列/不存在文件；不带 `--yes` | 全部非 0 退出；目标文件哈希不变；错误 JSON 仅含原因，不含用户数据 |
| 代码发布回滚 | 模拟 `main.py`/`index.html`/20 语言词表从 `code-*` 目录回滚；额外混入未知文件 | 退出码 0，**本地回滚耗时 3ms**；白名单文件恢复；当前版本自动快照到 `.rollback_safety_*`；未知文件被忽略且未被写入 |
| 回滚失败保护 | 备份缺 `main.py`、`main.py` 语法错误、应用目录不存在、不带 `--yes` | 全部非 0 退出；当前应用文件保持不变 |
| 失败告警 | 备份过期 / 恢复/回滚失败 | `health_check.py` 对最近 DB 备份 >36h 发出 `backup stale` 告警；恢复/回滚脚本失败返回非 0 + JSON error |

## RTO / RPO 记录

- **RPO（数据丢失窗口）**：生产数据库每日 03:17 热备份（SQLite 在线 backup，不锁服务），正常 RPO ≤ 24 小时；若备份超过 36 小时未更新，巡检会告警。媒体每周 03:23 备份，媒体 RPO ≤ 7 天。
- **RTO（恢复时间）**：
  - 实测（本地合成库 1500 题 / 720KB）：数据库校验+安全快照+恢复+复核 **27ms**；代码回滚（3 个文件）**3ms**。
  - 生产目标：数据库恢复含 `systemctl stop/start cuoti` 目标 < 5 分钟；代码回滚含重启目标 < 2 分钟。真实生产环境 RTO 待用户确认窗口后执行一次冷演练记录（当前工具权限门禁禁止自动写生产）。
- **回滚路径**：恢复/回滚都会先自动保存当前状态，任何步骤失败自动还原；恢复脚本支持 `--owner cuoti:cuoti` 保持服务账号可读写；回滚脚本默认保留目标文件原属主。

## 生产演练 runbook（需用户确认窗口）

```bash
# 1) 校验备份（只读）
python3 ops/restore_db.py --backup /opt/cuoti-backups/mistakes_YYYYMMDD_HHMMSS.db --verify-only

# 2) 恢复数据库（停服务→安全快照→替换→复核→拉起）
python3 ops/restore_db.py --backup /opt/cuoti-backups/mistakes_YYYYMMDD_HHMMSS.db \
  --target /opt/cuoti/mistakes.db --yes --service cuoti --owner cuoti:cuoti

# 3) 代码回滚（先 dry-run）
python3 ops/rollback_release.py --backup-dir /opt/cuoti-backups/code-YYYYMMDD-HHMMSS --dry-run
python3 ops/rollback_release.py --backup-dir /opt/cuoti-backups/code-YYYYMMDD-HHMMSS \
  --app-dir /opt/cuoti --yes --service cuoti --owner cuoti:cuoti
```

## D2-1b 异地加密备份本地演练（2027-01-03 补充）

- 工具：`ops/offsite_backup.py`；测试：`tests/offsite_backup_test.py`（15 项）。
- 对上述 1500 题合成备份加密：源 720,896 字节 → GPG AES256 输出 77,007 字节（`mistakes_20270103_003753.db.gpg`），加密后立即解密校验 SHA-256 通过，耗时 1,540ms；独立 gpg 解密与原库一致。
- 保留策略：只删除超过 `--keep-days` 的 `mistakes_*.db.gpg`/`media_*.tar.gz.gpg`，不触碰无关文件；口令文件权限过宽/空/缺失、损坏 DB/媒体均以非 0 退出并写脱敏失败状态。
- 生产启用前需用户确认异地挂载点与口令文件保管方式；口令与异地备份分开保管，本机不保存生产口令。

## 后续

- 首次生产恢复/回滚/异地备份演练安排在用户确认的低峰窗口，记录真实 RTO 并更新本文件。
