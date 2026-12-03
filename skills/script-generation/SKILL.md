---
name: script-generation
description: Generate a standalone PsychoPy Coder experiment from a validated configuration using the fixed PsychoPy-MCP template.
---

# PsychoPy 程序生成

## 适用场景

配置与条件文件已经验证，需要生成可独立运行的 `scripts/experiment.py`。

## 输入要求

- 已通过验证的 `experiment.yaml`。
- 已生成的 `conditions.csv`（固定试次顺序）。
- 已确认的事件映射与事件输出接口。
- 已存在的刺激文件；听觉 oddball 的 tone WAV 由服务器生成。

## 标准操作流程

1. 调用 `psychopy_validate_experiment_config`，确认无 FAIL。
2. 调用 `psychopy_generate_stimulus_manifest`，确认刺激文件与 SHA-256。
3. 调用 `psychopy_generate_psychopy_script`。
4. 调用 `psychopy_validate_psychopy_script`。
5. 调用 `psychopy_inspect_experiment_logic`。
6. 调用 `psychopy_generate_experiment_documentation`。
7. 报告脚本路径、模板、验证结果与限制。

## MCP Tools 调用顺序

```
psychopy_validate_experiment_config
→ psychopy_generate_stimulus_manifest
→ psychopy_generate_psychopy_script
→ psychopy_validate_psychopy_script
→ psychopy_inspect_experiment_logic
→ psychopy_generate_experiment_documentation
```

## 常见错误

- 配置未通过校验仍强行生成。
- `conditions.csv` 不存在。
- 试图把模型自由编写的代码拼进脚本。
- 生成后未重新校验就启动运行。
- 修改配置后忘记重新生成脚本（嵌入的 `CONFIG` 会过期）。

## 质量检查标准

- `validate_psychopy_script` 为 PASS。
- `inspect_experiment_logic` 无 FAIL。
- 脚本含 `CONFIG`、`EVENT_OUTPUT`、窗口、时钟、事件日志、trials/responses 写入、`try/finally`、`win.close`。
- 事件码与 `event_mapping.yaml` 完全一致。

## 输出格式

给出：脚本路径、大小、模板名、验证检查摘要、下一步（preflight / smoke test）。明确声明“生成成功 ≠ 实验可运行或时序有效”。
