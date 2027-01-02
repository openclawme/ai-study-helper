# 测试脚本

这些脚本用于本项目的**隔离环境**回归测试，不会读写真实的错题数据库、照片或线上服务。

## 环境

```bash
python3 -m pip install requests pillow
mkdir -p tests/.artifacts
```

浏览器测试需要 Node.js、Puppeteer 和 Chromium：

```bash
cd tests
npm install
export CHROME_PATH=/path/to/chrome-or-chromium
```

## 1. 启动隔离测试服务

新开一个终端，在仓库根目录执行：

```bash
mkdir -p tests/.artifacts
python3 tests/api_test_server.py > tests/.artifacts/server.log 2>&1 &
```

测试服务监听 `127.0.0.1:8011`，使用：

- `tests/.artifacts/api.db`
- `tests/.artifacts/static/`（从仓库 `static/` 复制出的空媒体目录 + 页面资源）
- 假 AI、假邮件、mock 短信

不会调用真实 DeepSeek，也不会给真实手机号/邮箱发验证码。

## 2. 默认：快速 UI 回归

日常小改只跑这一套，约 20–40 秒，覆盖桌面首页、书桌、主题切换、详情、手机首页、手机搜索和前端报错。

```bash
python3 tests/seed_ui_user.py
cd tests
node quick_ui.js
```

报告写入 `tests/.artifacts/quick-report.json`。

> 只有明确要求“完整回归 / 全功能测试”时，才继续跑下面的 API、完整 UI、主题和线上冒烟。

## 3. 全功能 API 测试

```bash
python3 tests/integration_test.py
```

覆盖登录、手机/邮箱注册、改密/重置、绑定手机、图片/文档上传、筛选统计、变式题、复习排期、对话/流式对话/动画、PDF 导出、回收站、跨用户隔离、Store、管理员、注销和静态资源等。

报告写入：

```text
tests/.artifacts/integration-report.json
```

如果重复运行，请先停掉测试服务、清空 `tests/.artifacts/` 后重新启动；测试脚本假定是全新数据库。

## 4. 桌面 / 手机 UI 测试

先给隔离数据库造一个 UI 演示账号：

```bash
python3 tests/seed_ui_user.py
```

然后：

```bash
cd tests
node visual_test.js
```

默认账号 `uitest / TestPass123!`，可用环境变量覆盖：

```bash
GCL_TEST_USER=... GCL_TEST_PASS=... node visual_test.js
```

覆盖桌面 `1366×850`、手机 `390×844`、`360×760`、`320×760`、英文界面、账号菜单、上传弹窗、管理模式、详情滚动复位、吸顶 tab、登录页密码显示等。

截图和报告写入：

```text
tests/.artifacts/desktop-1366.png
tests/.artifacts/mobile-390.png
tests/.artifacts/test-report.json
...
```

## 5. 十六套主题检查

```bash
cd tests
node theme_audit.js
```

会逐套截图并检查背景、卡片、文字、主色是否随主题变化，以及是否出现横向溢出。报告：

```text
tests/.artifacts/theme-audit.json
```

## 6. 线上冒烟测试

只访问公开页面，不创建账号、不修改数据：

```bash
cd tests
node production_smoke.js
```

默认访问 `https://goodgoodstudy.cc`，可用 `GCL_PROD_BASE` 覆盖。

## 7. AI 答案质量门禁测试

离线单元测试（不调用真实 API，验证独立复核、失败重算、拒绝未复核答案等门禁逻辑）：

```bash
python3 tests/ai_quality_test.py
```

真实模型黄金评测（需要 `DEEPSEEK_API_KEY`，会调用 DeepSeek 并产生少量费用）：

```bash
python3 tests/ai_eval.py --dry-run
python3 tests/ai_eval.py --dry-run --suite full --coverage-json tests/.artifacts/ai_eval/coverage.json
python3 tests/ai_eval.py --suite smoke
python3 tests/ai_eval.py --only linear_equation
python3 tests/ai_eval.py --max-cases 200   # 全量 170+ 题需显式提高成本护栏
```

评测集现有 170+ 题，覆盖 9 学科、7 种输入类型、10 种交互/对抗模式（`solution/full/chat/chat10/hint1-3/grade/locate/error_step`）与中/英/日/阿语言；`tests/ai_eval_dataset_test.py` 校验覆盖矩阵与 `reference_answer` 一致性。

报告写入 `tests/.artifacts/ai_eval/report.json`，使用独立临时库，不读写生产库。

## 8. 离线队列 / 学习功能 / 调度回测

```bash
# 依赖隔离测试服务 + seed_ui_user.py
node tests/offline_queue_test.js      # 断网保存 → 联网自动补传
node tests/learning_ui_test.js        # 错因标签、自评把握、数据导出入口
python3 ops/fsrs_backtest.py --self-test
python3 ops/fsrs_backtest.py --db /path/to/mistakes.db   # 只读回测并给出 FSRS_* 建议
```

## 注意

- 生产/真实数据只在 `static/origin`、`static/clean`、`static/thumb`、`static/anim` 与 `mistakes.db` 中；测试服务全部指向 `tests/.artifacts/`。
- 测试管理员口令只是测试环境默认值，不要用于线上。
- 若测试失败，先看 `tests/.artifacts/server.log`。

## 9. 体验账号 / 简化注册 / 验证码登录

```bash
node tests/guest_ui_test.js   # 一键体验 → 绑定邮箱；快速注册；验证码登录
```

前提同样是隔离测试服务 + `seed_ui_user.py`。

## 原生 Store 支付 UI 回归

```bash
python3 tests/seed_ui_user.py
cd tests
CHROME_PATH=/path/to/chrome node native_store_ui_test.js
```

用 mock 的 `window.__gclNativeStore` 覆盖原生商品加载、购买入账、入账失败后本地凭证补记、
恢复购买；不会调用真实 Microsoft Store。

## 10. 无头浏览器深度回归（真实交互链路）

```bash
python3 tests/seed_ui_user.py
cd tests
CHROME_PATH=/path/to/chrome node deep_ui_test.js
```

覆盖真实登录表单、搜索/科目/题型/排序/今日复习、浏览器上传→列表→详情→AI 对话、
导出弹窗、回收站恢复/彻底删除、账号菜单/改密弹窗/退出登录、移动端 320/390 原生付费墙、
管理后台登录退出、可见控件无障碍名称/标签/重复 id 扫描与全流程控制台错误检查。
报告写入 `tests/.artifacts/deep-report.json`，截图在 `tests/.artifacts/deep/`。

## 11. 全球化 / 国际化回归

```bash
python3 tests/seed_ui_user.py
cd tests
CHROME_PATH=/path/to/chrome node globalization_ui_test.js
```

覆盖 20 种界面语言（zh、zh-TW、en、es、pt、fr、de、it、nl、pl、ru、tr、ar、hi、id、ms、ja、ko、th、vi）逐一加载、系统语言自动决定界面（旧 Cookie 不锁死）、不支持语言与缺失词条回退英文、阿拉伯语 RTL、语言选择器、按语言切换科目目录（中文保留语文/道法，国际语言使用数学/英语/物理/化学/生物/历史/地理/信息技术，繁体台湾用國文/公民與社會）、中性手机号文案、英文界面弹窗无残留中文、服务端错误/验证邮件/PWA manifest/离线页本地化、国际手机号绑定校验、付费墙兜底不显示人民币、时间戳时区偏移。词表由 `ops/translate_locales.py` 从 `static/i18n/locales/en-US.json` 生成并校验占位符；科目目录与导出标签由 `ops/translate_meta.py` 生成；测试数据与截图工具在 `ops/store_localize.py`、`ops/generate_store_screenshots.py`。
报告写入 `tests/.artifacts/globalization-report.json`。
