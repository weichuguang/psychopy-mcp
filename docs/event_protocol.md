# 事件标记与设备同步规范

## 1. 统一事件映射

每个项目只有一份 `event_mapping.yaml`，由 `psychopy_create_event_mapping` / `psychopy_create_experiment_config` 生成。配置与脚本引用同一份映射；事件码不得在不同模块中硬编码。

示例：

```yaml
schema_version: "1.0"
events:
  STD_ONSET: 1
  DEV_ONSET: 2
  RESPONSE: 3
  BLOCK_START: 10
  BLOCK_END: 20
device_interface: file
description: Unified event mapping for Auditory Oddball 80/20
```

约束：

- 事件名称唯一。
- 事件码为 0–255 的整数（并口通常只用 1–255）。
- 每个范式有必需事件（见 README 的范式表）。
- 映射必须与 `experiment.yaml` 的 `events` 完全一致，否则拒绝。

## 2. 事件发送位置

- **视觉刺激**：在 `win.callOnFlip` 回调中写入事件，使标记与同一次屏幕刷新关联。
- **听觉刺激**：在 `sound.play()` 调用后写入事件，并记录软件时间；但**播放函数返回时间不等于声学起始时间**。
- **BLOCK_START / BLOCK_END**：在 block 开始与结束时写入。
- **RESPONSE**：在按键被接受时写入，`extra` 字段保存 `key`、`rt`、`correct`。

事件日志 `events.tsv` 的字段：

| 字段 | 含义 |
|---|---|
| `event_name` | 事件名称 |
| `event_code` | 事件码 |
| `trial_index` | 试次编号（block 事件为空） |
| `block` | block 编号 |
| `condition` | 条件 |
| `planned_time` | 计划起始时间（实验时钟，秒） |
| `software_timestamp` | 写入事件时的软件时间 |
| `onset_time` | 刺激起始的软件时间 |
| `frame` | 窗口帧计数（可获取时） |
| `output_method` | file/lsl/serial/parallel |
| `output_status` | file/lsl_sent/serial_sent/parallel_sent/output_error |
| `extra` | 额外 JSON（响应 key、RT、正确性等） |

## 3. 输出接口

`psychopy_configure_event_output` 写入 `event_output.yaml`：

- `file`：内置 TSV 日志，始终可用。
- `lsl`：需要 `pylsl`；创建 `StreamInfo`（1 通道、int32、名义采样率 0）并 `push_sample([code])`。
- `serial`：需要 `pyserial`；写一个字节。
- `parallel`：需要 `psychopy.parallel`；写数据、保持脉宽、归零。

**重要边界：**

- 可导入性不等于设备可用性；配置工具会返回 `capability_available`，但 `hardware_verified` 始终为 `false`。
- 没有做 LSL 接收端、串口设备、并口设备或放大器时钟的端到端验证。
- 不同设备的触发电平、脉宽和协议可能不同；不得假设相同。
- 对严格时序的 EEG/MEG 实验，必须使用光电二极管、麦克风回环、硬件 trigger 监测或放大器事件日志进行独立验证。

## 4. 事件日志核验

`psychopy_validate_event_log` 比较：

- 预期确定性事件（每个已执行试次的刺激事件 + 每个已执行 block 的 START/END）与实际事件。
- 事件码是否与映射一致。
- 是否存在未知事件、重复事件、试次顺序错误、时间戳非单调。
- 响应事件数量与响应机会数量的关系。

响应遗漏是行为遗漏，不是 trigger 缺失；核验报告会区分两者。对被停止的运行，缺少 block 结束事件应被解释为不完整运行，而不是脚本错误。

## 5. BIDS 风格导出

`psychopy_export_bids_events` 生成：

- `sub-<id>_task-<task>_events.tsv`
- `sub-<id>_task-<task>_events.json`

TSV 主要列：`onset`、`duration`、`trial_type`、`response_time`、`event_code`、`trial_index`、`block`、`condition`、`response_key`、`correct`、`onset_source`、`hardware_verified`。

Sidecar 明确写入：

```json
{
  "TimeSource": "PsychoPy software clock (not hardware verified)",
  "BIDSCompliance": "Partial: columns follow BIDS events conventions, but the dataset is not a complete BIDS dataset."
}
```

`onset` 以实验开始为原点，单位秒；它**不是**采集系统时间。除非完成时钟对齐和事件对应验证，否则不得把该值当作 EEG/MEG/fNIRS 的采集端事件时间。

## 6. 同步检查清单

- [ ] 事件语义已由研究者确认。
- [ ] 事件码与设备要求一致（范围、电平、脉宽）。
- [ ] 视觉事件在 flip 回调中发送。
- [ ] 听觉起始已用回环/麦克风验证。
- [ ] LSL/串口/并口接收端已确认收到正确代码。
- [ ] 放大器/采集系统与 PsychoPy 的时钟关系已测量。
- [ ] 事件日志与外部记录逐事件对齐。
- [ ] 任何未验证项在 QC 报告中保留为 `not_verified`。
