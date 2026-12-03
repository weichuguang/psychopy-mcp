---
name: experiment-design
description: Turn a psychology experiment description into a validated PsychoPy-MCP configuration and condition plan.
---

# PsychoPy 实验设计

## 适用场景

用户用自然语言描述一个实验范式（oddball、Stroop、Go/No-Go、N-back 等），需要形成结构化、可验证的实验配置。

## 输入要求

- 范式类型与目的。
- 条件/刺激定义、概率或比例。
- 每个 block 的试次数与 block 数。
- 刺激持续时间、ISI、反应窗、反应键。
- 事件码或事件角色。
- 随机化与可复现性要求（seed）。

缺失时先询问，不要自行编造关键参数。

## 标准操作流程

1. 调用 `psychopy_get_psychopy_environment`，报告实际版本与缺失模块。
2. 列出/读取已有项目，避免覆盖。
3. 调用 `psychopy_create_experiment_project`。
4. 用 `psychopy_create_experiment_config` 建立 `experiment.yaml` 与 `event_mapping.yaml`。
5. 调用 `psychopy_validate_experiment_config`；FAIL 时修正后重试，不要跳过。
6. 调用 `psychopy_generate_condition_file`；检查条件计数与事件计数。
7. 调用 `psychopy_generate_stimulus_manifest`；核对真实文件、SHA-256 与条件关联。
8. 必要时调用 `psychopy_generate_experiment_documentation`。
9. 向用户汇报：设计摘要、条件分布、事件表、未决问题。

## MCP Tools 调用顺序

```
psychopy_get_psychopy_environment
→ psychopy_list_experiment_projects / psychopy_get_experiment_project
→ psychopy_create_experiment_project
→ psychopy_create_experiment_config
→ psychopy_validate_experiment_config
→ psychopy_generate_condition_file
→ psychopy_generate_stimulus_manifest
→ psychopy_generate_experiment_documentation
```

## 常见错误

- 概率和不等于 1。
- oddball 标准/偏差频率相同。
- 事件码重复或超出 0–255。
- block × trials_per_block 与想要的总试次数不一致。
- 将 N-back 序列在运行时再次随机化。

## 质量检查标准

- 配置 `overall` 为 PASS 或明确的 WARNING。
- 条件分布与设计比例一致；每个 block 有足够试次。
- 事件名称/码唯一且与范式匹配。
- 条件顺序由 seed 固定并可复现。

## 输出格式

用简洁表格给出：范式、block/试次数、条件与概率、时序、反应规则、事件映射、条件文件路径、仍需用户确认的事项。
