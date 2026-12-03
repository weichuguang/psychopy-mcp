---
name: event-synchronization
description: Design a unified event map, configure an event-output adapter and verify the event log without overstating hardware synchronisation.
---

# 实验事件标记与同步

## 适用场景

需要为 PsychoPy 实验定义 trigger/event 码、配置 LSL/串口/并口/文件输出、核验事件日志，或为 EEG/MEG/fNIRS 准备事件信息。

## 输入要求

- 范式与事件角色（标准/偏差/响应/block 起止等）。
- 设备要求：代码范围、电平、脉宽、LSL 流名/类型、串口参数。
- 是否存在独立采集系统。
- 是否完成过硬件回环/光电二极管/时钟对齐验证。

## 标准操作流程

1. 调用 `psychopy_validate_event_mapping` 检查现有映射。
2. 需要时用 `psychopy_create_event_mapping` 建立统一映射（名称/码唯一，0–255）。
3. 用 `psychopy_configure_event_output` 写 `event_output.yaml`；读取 `capability_available` 与 `hardware_verified`。
4. 用 `psychopy_send_event(dry_run=true)` 做接口测试；除非用户明确授权且有物理设备，不要 `dry_run=false`。
5. 运行实验后调用 `psychopy_validate_event_log`。
6. 需要时调用 `psychopy_export_bids_events`，并明确 onset 是软件时钟。
7. 向用户报告：映射表、接口状态、事件核验结果、未验证的硬件项。

## MCP Tools 调用顺序

```
psychopy_validate_event_mapping
→ psychopy_create_event_mapping (可选)
→ psychopy_configure_event_output
→ psychopy_send_event (dry_run=true)
→ [实验运行]
→ psychopy_validate_event_log
→ psychopy_export_bids_events
```

## 常见错误

- 事件码重复或超出 0–255。
- 视觉事件在 flip 之后才发送，产生一帧以上偏移。
- 把 `sound.play()` 返回时间当作声学起始时间。
- 把 LSL push 时间当作放大器时间。
- 把响应遗漏当作 trigger 缺失。
- 用“模块可导入”证明外部设备已收到事件。

## 质量检查标准

- 事件名称/码唯一，映射与配置一致。
- 预期确定性事件无缺失/多余/重复，顺序与时间戳合理。
- 响应事件数不超过响应机会数。
- 硬件时序与外部接收明确标记为 `not_verified`，除非有独立验证证据。

## 输出格式

给出事件映射表、接口与能力、事件核验摘要、BIDS 导出路径、未验证项清单与下一步验证建议。
