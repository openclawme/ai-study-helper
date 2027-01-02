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
