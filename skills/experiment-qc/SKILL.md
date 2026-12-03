---
name: experiment-qc
description: Inspect behavioural data, verify event integrity, compare design with output and produce an honest QC report.
---

# 实验数据质量控制

## 适用场景

实验已结束（或 smoke test 已完成），需要检查试次、条件、响应、事件、日志与设计-输出一致性，并生成报告。

## 输入要求

- `runs/<id>/trials.csv`、`events.tsv`、`responses.tsv`、`experiment.log`、`run_metadata.json`。
- `experiment.yaml`、`conditions.csv`、`event_mapping.yaml`。
- 是否做过硬件时序验证（默认没有）。

## 标准操作流程

1. 调用 `psychopy_inspect_experiment_data`。
2. 调用 `psychopy_validate_event_log`。
3. 调用 `psychopy_compare_experiment_spec_and_output`。
4. 调用 `psychopy_generate_experiment_qc_report`。
5. 汇总 FAIL/WARNING/not_verified；不要只报总状态。
6. 需要时调用 `psychopy_export_bids_events` 并说明时间来源。

## 检查内容

- 文件存在/可读、必填列、重复 trial_index。
- 试次与条件计数、响应完整性、正确率、RT 分布与异常值。
- 事件缺失/多余/重复、未知事件、错误代码、顺序、时间戳单调性。
- 事件输出错误状态。
- 计划 onset 与软件实际 onset 的偏差。
- 日志错误行、文件 SHA-256。
- 设计 vs 输出的试次/条件/事件/参数一致性。

## 常见错误

- 把响应遗漏当作事件缺失。
- 把 `success=true` 或 QC 报告存在当作数据有效。
- 忽略 smoke test 的缩短时序。
- 把软件时间戳当作物理刺激时间。
- 把缺少硬件验证的项标为 PASS。

## 质量检查标准

- 事件完整性无 FAIL；设计-输出对照无 FAIL。
- 所有 `not_verified` 项在报告中保留。
- QC 的 `overall` 在未做硬件验证时至少为 WARNING。
- 报告含 `checks_not_performed` 和 `verification_status=software_only`。

## 输出格式

1. 总状态与关键指标（试次、条件、响应、准确率、RT、事件）。
2. FAIL/WARNING/not_verified 逐项列表与可能原因。
3. 数据文件路径与 SHA-256。
4. 明确边界：行为日志 QC 不等于神经数据质量或物理时序验证。
