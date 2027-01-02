# 持续改进日报 2027-01-02

## Wave 0：地基与基线

- 提交并推送上一轮 Store 审计与全球化修复（`31b03f5`）。
- 建立 `ops/improvement/health_check.py`，安装每 5 分钟 crontab 巡检；首次巡检 `ok=true`（登录 200/597ms、cuoti/caddy active、备份 8.4h、磁盘 10%、证书剩 67 天）。
- 建立 `ops/improvement/run_gates.sh`（static / quick / full），使用独立隔离端口 8031/8032 与 `tests/.artifacts/gate`，修复 integration test 的验证端口硬编码以避开已有测试服务。
- 完整回归基线全绿：security 89/89、integration 187/187、quick 通过、sprint1 通过、globalization 75/75；全量约 2 分 10 秒。
- AI 评测基线：smoke 19/20（95.0%），full 55/61（90.2%）；6 个失败逐一核查均为评测归一化假阴性，模型答案与独立复核均正确。
- 提交基线台账与报告：`ba81375`。

## 第 1 轮（W1-1）：修复 AI 评测归一化假阴性

**问题**：`tests/ai_eval.py normalize()` 未处理 `\dfrac{1}{4}`、`\%`、化学下标 `H_2`、`\xlongequal{点燃}`，删除所有空格导致英文短语/词边界正则失效，中文标点转换与用例正则不一致，导致正确且已复核的答案被误判失败。

**改动**：
- `tests/ai_eval.py`：新增 `_canonical_answer`、`normalize_spaced`、`answer_matches`，答案匹配同时尝试紧凑与保留空格两种规范形态，保留中文标点，支持 LaTeX 分数/百分号/化学方程式写法。
- 新增 `tests/ai_eval_normalize_test.py`：16 项离线用例 + 回放 Wave 0 基线 61 条已复核答案，全部通过。
- `ops/improvement/run_gates.sh`：static 阶段纳入该离线自测。

**验证**：
- `tests/ai_eval_normalize_test.py`：PASS（16 checks；基线已复核答案 61/61 匹配）。
- `ops/improvement/run_gates.sh quick`：全绿（静态、security 89/89、quick_ui 通过）。
- 本轮未改动生产代码/提示词，无需生产部署，也未产生新的 API 费用。

## 第 2 轮（W1-2）：AI 评测集扩容与多模式评测

**目标**：把评测集从 61 题扩到 150+，补齐真实输入类型、交互模式、语言与安全对抗，避免现有评测“只会考文字解答题”。

**改动**：
- `tests/ai_eval_cases.json`：61 → **176 题**（新增 115 题：9 学科、7 种输入类型、10 种模式、中/英/日/阿 4 种语言、3 个提示注入对抗）。
  - 输入类型：text 88、photo 28、handwriting 16、document 13、glare 11、rotated 11、multi_question 9。
  - 交互模式：solution 158、full 2、chat 2、chat10 1、hint1 3、hint2 2、hint3 2、grade 2、locate 2、error_step 2。
  - 学科：数学 57、物理 23、英语 20、化学 18、语文 16、生物 11、历史 10、地理 10、道法 10。
  - 每个新用例带 `reference_answer`，`load_cases()` 强制校验它能匹配 `answer_regex`。
- `tests/ai_eval.py`：
  - 支持 `full/chat/chat10/hint1-3/grade/locate/error_step` 评测适配（调用真实 `call_tutor` 路径），按用例设置 locale 上下文，报告新增 `by_mode`。
  - 加强 schema 校验（mode/input_type/lang/question/student_answer/chat10 history/reference_answer）。
  - 新增 `--coverage-json` 输出覆盖率报告；`--dry-run` 不受 `--max-cases` 限制；基线对比只在同 suite、同全量选择时生效；变式题评测只跑 solution 模式。
- 新增 `tests/ai_eval_dataset_test.py`：校验 ≥150 题、覆盖矩阵、原 61 题不丢失、reference_answer ≥100、对抗用例 ≥3；纳入 `run_gates.sh` static 门禁。
- 更新 `tests/README.md` AI 评测用法。

**验证**：
- `python3 tests/ai_eval.py --dry-run --suite full --coverage-json ...`：通过；覆盖率保存到 `reports/baseline/ai_eval_coverage_2027-01-02.json`。
- `tests/ai_eval_normalize_test.py`：16 项通过；`tests/ai_eval_dataset_test.py`：176 题通过。
- 真实 API 探针（9 道代表题：新题型、化学配平、日语、英语、提示注入、full/hint1/grade/chat10）：**9/9 通过**，报告 `reports/baseline/ai_eval_w1_2_probe_2027-01-02.json`；估算约 14 次调用（今日累计约 180~220 次，未超 300 次预算）。
- `ops/improvement/run_gates.sh quick`：全绿（static、security 89/89、quick_ui）。

**部署**：本轮只涉及评测数据集、测试与文档，无生产运行时代码改动，不部署。

**下一轮候选**：W1-3 确定性校验扩展（单位量纲 + 化学配平/元素守恒）。
