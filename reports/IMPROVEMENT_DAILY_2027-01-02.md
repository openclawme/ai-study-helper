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

## 第 3 轮（W1-3）：确定性校验扩展（单位量纲 + 化学配平/元素守恒）

**目标**：在原有 SymPy 方程 CAS 之外，为大模型答案增加“不看模型也能拦截”的确定性硬校验；无法可靠判定的题目一律跳过，避免误杀。

**改动**：
- `main.py`：
  - 新增单位量纲校验 `_unit_expected_dim` / `_unit_extract_units` / `_unit_verify_answer` / `_unit_solution_issues`：识别题干所求物理量（体积/面积/速度/力/功/功率/压强/密度/电流/电压/电阻/热量/物质的量/摩尔质量/浓度/质量分数等）并检查答案紧跟数字的物理单位量纲；不匹配时进入现有复核失败/自动修正/隐藏流程，并写入 `ai_quality_log` 的 `solution_unit`。
  - 新增化学方程式校验 `_chem_trigger_given` / `_chem_normalize_answer` / `_chem_parse_formula` / `_chem_parse_equation` / `_chem_verify_answer` / `_chem_solution_issues`：对“配平 / 写出…化学方程式”类题目解析中性化学方程式（支持 LaTeX 箭头、`\xlongequal{}`、括号基团、整数/分数系数、沉淀/气体符号），核对反应前后各元素守恒；不守恒时拦截并写入 `solution_chem`；离子方程式等超出子集的情况跳过。
  - `SOLUTION_VERSION` 4 → 5，旧缓存强制重新生成并通过新的确定性校验。
- `tests/deterministic_checks_test.py`：新增 30 项独立单元测试（正确/错误单位、LaTeX 单位、功率/做功消歧、质量分数、密度、摩尔质量/浓度、化学配平、括号基团、分数系数、非触发题/无方程/离子方程式跳过等）。
- `tests/ai_quality_test.py`：版本断言更新为 5；新增 `test_deterministic_unit_and_chem_gate`，验证即使 AI 复核员误判通过，错误单位/未配平答案也会被拦截并触发失败流程。
- `ops/improvement/run_gates.sh`：static 阶段纳入 `deterministic_checks_test.py` 与 `ai_quality_test.py`。

**验证**：
- `tests/deterministic_checks_test.py`：PASS（30 checks）。
- `tests/ai_quality_test.py`：ALL PASSED（13 组测试，含新确定性门禁）。
- 离线重放：176 条评测用例的 115 条 `reference_answer` 中所有触发检查的 23 条 0 误判；Wave 0 基线 61 条 + W1-2 探针 9 条保存答案均 0 误判。
- 真实 API 探针（`math_cube_volume`、`phys_force_fma`、`chem_balance_methane`、`chem_balance_fe_o2`）：**4/4 通过**，报告 `reports/baseline/ai_eval_w1_3_probe_2027-01-02.json`；估算约 8~10 次调用，今日累计约 210~230 次，未超预算。
- `ops/improvement/run_gates.sh full`：全绿（static + deterministic + ai_quality + security 89/89 + integration 187/187 + quick + sprint1 + globalization 75/75）。

**部署**：涉及 `main.py` 生产运行时改动，已部署到 `goodgoodstudy.cc`。
- 备份：`/opt/cuoti-backups/code-20270102-134223/main.py`
- 远端 `/opt/cuoti/main.py` SHA-256：`454c562d5189411bb34e8737f0a9ebe684d3dce6d96cac4db8163c7f6310dea4`（与本地一致）
- `systemctl restart cuoti` 后 `cuoti` active，`NRestarts=0`；`production_smoke.js` **10/10**；健康巡检 `ok=true`（登录 206ms，备份 10.4h）
- 10 分钟上线观察完成：**10/10 次巡检 `ok=true`、0 告警**（登录页延迟 264~718ms，服务/备份/磁盘/证书均正常）。

**下一轮候选**：W1-4 复核状态模型 `verified/needs_review/rejected` 与前端“待核对”提示。
