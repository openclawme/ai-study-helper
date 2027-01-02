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
