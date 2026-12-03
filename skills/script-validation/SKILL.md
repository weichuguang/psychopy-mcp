---
name: script-validation
description: Statically and logically validate a generated PsychoPy experiment before it is allowed to run.
---

# PsychoPy 程序质控

## 适用场景

脚本已生成，需要在运行前发现语法、未定义名、危险调用、事件/响应/循环/覆盖等问题。

## 输入要求

- `scripts/experiment.py`。
- `experiment.yaml` 与 `conditions.csv`。
- 事件映射与刺激文件。

## 标准操作流程

1. 调用 `psychopy_validate_psychopy_script`。
2. 若 FAIL：逐项读取 `checks`，修正配置或重新生成脚本；不要用 `overwrite` 掩盖问题。
3. 调用 `psychopy_inspect_experiment_logic`。
4. 对警告项（如未验证硬件、未覆盖保护）向用户解释。
5. 只有两者均非 FAIL，才进入 `psychopy_prepare_experiment_run`。

## 检查内容

- Python AST 语法。
- pyflakes 未定义名（非致命警告单独列出）。
- `exec`/`eval`/`os.system`/`subprocess` 等危险调用。
- 关键 API：`visual.Window`、`core.Clock`、`waitKeys`、`events.tsv`、`trials.csv`、`responses.tsv`、`win.close`、`finally`。
- 嵌入 `CONFIG` 与 `experiment.yaml` 的一致性。
- 事件码唯一性、听觉刺激文件存在性。
- 逻辑：试次/条件覆盖、事件名映射、响应 key、无限循环、异常清理、响应日志、覆盖保护。

## 常见错误

- 手工编辑脚本后与配置不一致。
- 在模板外加入 `exec`/动态导入。
- `while True` 没有 break。
- 有响应试次但 `correct_key` 为空。
- 条件文件事件名不在映射中。

## 质量检查标准

- `validate_psychopy_script.overall == PASS`。
- `inspect_experiment_logic.overall` 为 PASS 或仅含可解释的 WARNING。
- 所有 FAIL 项都已修复并重新验证。

## 输出格式

列出 FAIL/WARNING 项、影响、修复建议；明确“静态检查通过不等于实验设计或时序正确”。
