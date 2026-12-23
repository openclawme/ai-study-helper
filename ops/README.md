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

## 日志轮转

```bash
install -m 644 ops/cuoti.logrotate /etc/logrotate.d/cuoti
logrotate -d /etc/logrotate.d/cuoti
```

## 定时维护（清理孤儿文件）

```cron
47 4 * * * root cd /opt/cuoti && /opt/cuoti/.venv/bin/python main.py --maintenance >> /var/log/cuoti.log 2>&1
```

## 非 root 运行（建议）

当前 `cuoti.service` 以 root 运行。建议迁移到独立系统账号 `cuoti`：

1. 新建用户：`useradd --system --home-dir /opt/cuoti --shell /usr/sbin/nologin cuoti`
2. 复制应用到 `/opt/cuoti`，把原 `~/.cuoti.env` 复制为 `/opt/cuoti/.cuoti.env`（`chown cuoti:cuoti && chmod 600`）。
3. 确保 Chromium 可在非 root 下执行（`CHROME_PATH=/usr/bin/chromium` 或可读的缓存路径）。
4. 更新 `/usr/local/bin/cuoti-start` 和 systemd：`User=cuoti`、`WorkingDirectory=/opt/cuoti`、`ReadWritePaths=/opt/cuoti /opt/cuoti/static /opt/cuoti/backups`。
5. 参考 `ops/cuoti.service.example` 更新 unit（含 `NoNewPrivileges`、`PrivateTmp`、`ProtectSystem=strict` 等加固项），确认 `/var/log/cuoti.log` 可由 `cuoti` 或 journald 写入。
6. `systemctl daemon-reload && systemctl restart cuoti`，验证上传、PDF 导出、AI 接口和媒体访问。

切换前请先在测试环境验证，避免线上停服。

## 复习调度回测（FSRS 风格）

只读生产/测试库，评估当前复习调度的预测校准并给出参数建议：

```bash
python3 ops/fsrs_backtest.py --db /opt/cuoti/mistakes.db
python3 ops/fsrs_backtest.py --self-test
```

脚本不会修改数据库；输出 /opt/cuoti/.cuoti.env 可用的 `FSRS_*` 建议值，确认有足够样本后再手动应用。
