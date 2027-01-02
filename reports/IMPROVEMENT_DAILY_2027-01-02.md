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

## 下一轮候选

1. **W1-2**：AI 评测集从 61 题扩到 150+，补齐输入类型（照片/手写/反光/旋转/多题/文档）、交互模式（引导 1/2/3 层、批改、定位、错步、长对话）、语言与提示注入对抗用例；不改弱既有用例。
2. W1-4：复核状态模型与前端“待核对”提示。
3. W1-5：AI 调用延迟/token/失败分类可观测性。
