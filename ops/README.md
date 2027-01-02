# 服务器运维加固

## 定时备份

安装脚本（需要 root）：

```bash
install -m 755 ops/cuoti-backup.sh /usr/local/bin/cuoti-backup.sh
cat >/etc/cron.d/cuoti-backup <<'CRON'
17 3 * * * root /usr/local/bin/cuoti-backup.sh            # 每天备份数据库
23 3 * * 0 root /usr/local/bin/cuoti-backup.sh --media    # 每周备份图片媒体
CRON
chmod 644 /etc/cron.d/cuoti-backup
```

备份默认写到 `/opt/cuoti-backups/`，数据库保留 14 天、媒体保留 28 天。建议再把该目录同步到另一台机器或对象存储做异地备份。
脚本同时把最近成功备份时间/文件名/大小写入应用用户可读的 `$APP_DIR/.backup_status.json`（不含凭据/用户数据），供 `/api/admin/metrics` 展示备份新鲜度；状态文件超过 36 小时视为过期。

## 备份校验、恢复与发布回滚（D2-1a）

所有脚本默认不会动生产：先 `--verify-only` / `--dry-run`，确认后再加 `--yes`。
恢复/回滚前脚本会自动把当前文件快照到同目录（`*.pre-restore-*` 或 `.rollback_safety_*`），
失败时自动回滚；输出只含大小/计数/文件名，不含用户数据或文件内容。

```bash
# 1) 只读校验最近的数据库备份（integrity_check + 必要表/列）
python3 ops/restore_db.py --backup /opt/cuoti-backups/mistakes_YYYYMMDD_HHMMSS.db --verify-only

# 2) 恢复数据库：先停服务再替换，保留 cuoti 归属，最后自动拉起
python3 ops/restore_db.py --backup /opt/cuoti-backups/mistakes_YYYYMMDD_HHMMSS.db \
  --target /opt/cuoti/mistakes.db --yes --service cuoti --owner cuoti:cuoti

# 3) 代码发布回滚：从 code-YYYYMMDD-HHMMSS 备份目录恢复 main.py/index.html/locales 等
python3 ops/rollback_release.py --backup-dir /opt/cuoti-backups/code-YYYYMMDD-HHMMSS --dry-run
python3 ops/rollback_release.py --backup-dir /opt/cuoti-backups/code-YYYYMMDD-HHMMSS \
  --app-dir /opt/cuoti --yes --service cuoti --owner cuoti:cuoti
```

- 恢复只接受通过 `integrity_check` 且包含 `users`/`mistakes` 核心表的备份；损坏/空/缺表备份返回非 0，目标文件不变。
- 回滚只恢复白名单代码文件（`main.py`、`index.html`、`admin.html`、`static/*.js|json|css|html`、`static/i18n/locales/*.json`），不触碰数据库、上传图片与密钥。
- 备份过期告警：`ops/improvement/health_check.py` 对最近数据库备份超过 36 小时发出 `backup stale` 告警；恢复/回滚失败均以非 0 退出码和 JSON 错误返回。
- 本地恢复/回滚演练记录见 `reports/BACKUP_RESTORE_DRILL_2027-01-03.md`；自动化回归 `tests/restore_rollback_test.py` 已纳入 `run_gates.sh static`。

## 异地加密备份（D2-1b）

`ops/offsite_backup.py` 把已校验的本地备份（默认取 `--backup-dir` 中最新的 `mistakes_*.db`，也可用 `--source` 指定 DB 或 `media_*.tar.gz`）用 **GPG 对称 AES256** 加密，立刻解密到临时文件校验 SHA-256 通过后才原子发布到 `--dest`（挂载的异地盘 / NAS / 对象存储挂载点），并按 `--keep-days`（默认 30 天）只清理旧的 `mistakes_*.db.gpg` / `media_*.tar.gz.gpg`。

- 口令只从 `chmod 600` 的口令文件读取（`--passphrase-file` 或 `OFFSITE_GPG_PASSPHRASE_FILE`）；权限过宽/空文件会拒绝执行；脚本、日志、状态文件都不包含口令内容。
- 失败（源备份损坏、缺表/缺列、gpg 失败、解密校验不一致、目标不可写）以非 0 退出并写脱敏失败状态，便于 cron 告警。
- 口令文件与异地备份必须分开保管；丢失口令无法恢复备份。生产启用前需用户确认异地目标与口令保管方式。

```bash
# 生成口令文件（只做一次；不要提交到 git，也不要和备份放在同一台机器）
openssl rand -base64 48 > /opt/cuoti/.offsite_passphrase && chmod 600 /opt/cuoti/.offsite_passphrase

# 手动校验（不加密）：确认目标路径可写且源备份健康
python3 ops/offsite_backup.py --backup-dir /opt/cuoti-backups --dest /mnt/offsite-backups \
  --passphrase-file /opt/cuoti/.offsite_passphrase --status-file /opt/cuoti/.offsite_backup_status.json --dry-run

# 实际加密发布
python3 ops/offsite_backup.py --backup-dir /opt/cuoti-backups --dest /mnt/offsite-backups \
  --passphrase-file /opt/cuoti/.offsite_passphrase --status-file /opt/cuoti/.offsite_backup_status.json --keep-days 30

# cron 示例（在每日本地备份完成后执行；失败 cron 会记录非 0 退出码/日志）
# 45 3 * * * root python3 /opt/cuoti/ops/offsite_backup.py --backup-dir /opt/cuoti-backups --dest /mnt/offsite-backups --passphrase-file /opt/cuoti/.offsite_passphrase --status-file /opt/cuoti/.offsite_backup_status.json >> /var/log/cuoti-offsite.log 2>&1

# 恢复：从异地取回 .gpg -> 用口令解密 -> 用 restore_db.py 校验并恢复
gpg --batch --pinentry-mode loopback --passphrase-file /opt/cuoti/.offsite_passphrase \
  --decrypt --output /tmp/mistakes_restore.db /mnt/offsite-backups/mistakes_YYYYMMDD_HHMMSS.db.gpg
python3 ops/restore_db.py --backup /tmp/mistakes_restore.db --target /opt/cuoti/mistakes.db \
  --yes --service cuoti --owner cuoti:cuoti
rm -f /tmp/mistakes_restore.db
```

本地演练与自动化测试：`tests/offsite_backup_test.py`（15 项，含独立 gpg 解密比对、保留清理、非法源/口令权限/损坏媒体拒绝）；已纳入 `run_gates.sh static`。

## 日志轮转

```bash
install -m 644 ops/cuoti.logrotate /etc/logrotate.d/cuoti
logrotate -d /etc/logrotate.d/cuoti
```

## 定时维护（清理孤儿文件）

```cron
47 4 * * * cuoti cd /opt/cuoti && /opt/cuoti/.venv/bin/python main.py --maintenance >> /var/log/cuoti.log 2>&1
```

## 非 root 运行（已落实，部署时必须保持）

生产 `cuoti.service` 必须使用独立系统账号 `cuoti`，禁止再以 root 运行：

1. `User=cuoti`、`Group=cuoti`、`WorkingDirectory=/opt/cuoti`；
2. `.cuoti.env`、`mistakes.db`、`.session_secret`、`.admin_pass` 使用 `chmod 600`；
   `static/origin`、`static/clean`、`static/thumb`、`static/figure`、`static/anim`
   使用 `chmod 700`；
3. systemd 加固项：`NoNewPrivileges=true`、`PrivateTmp=true`、`ProtectSystem=strict`、
   `ProtectHome=true`、`ReadWritePaths=/opt/cuoti`，并保留 `ReadOnlyPaths` 对
   `main.py`、`index.html`、`.cuoti.env`、`static/vendor`、`static/i18n` 的只读保护；
4. `COOKIE_SECURE=1`、`BIND_HOST=127.0.0.1`，由 Caddy/Nginx 终止 HTTPS；
5. 确保 Chromium 可在 `cuoti` 用户下执行（`CHROME_PATH` 指向可读二进制）；
6. 修改 `ops/cuoti.service.example` 或生产 unit 后执行
   `systemctl daemon-reload && systemctl restart cuoti`，验证上传、PDF 导出、AI 接口和媒体访问。

## 复习调度回测（FSRS 风格）

只读生产/测试库，评估当前复习调度的预测校准并给出参数建议：

```bash
python3 ops/fsrs_backtest.py --db /opt/cuoti/mistakes.db
python3 ops/fsrs_backtest.py --self-test
```

脚本不会修改数据库；输出 /opt/cuoti/.cuoti.env 可用的 `FSRS_*` 建议值，确认有足够样本后再手动应用。
