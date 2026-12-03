# 架构说明

## 1. 设计目标

PsychoPy-MCP 的目标是把 PsychoPy 实验的设计、生成、检查、运行与质量控制纳入 MCP 工具链，同时保持三条底线：

1. **受控执行**：不向模型暴露任意 Python、shell 或设备控制接口。
2. **可复现**：配置、条件顺序、随机种子、脚本、事件映射、环境版本、数据哈希和日志均随运行保存。
3. **结论与执行分离**：`success=true` 只表示操作完成，不代表实验有效或时序达到硬件精度。

## 2. 分层结构

| 层 | 组成 | 职责 |
|---|---|---|
| 客户端层 | Codex、VS Code 等 MCP 客户端 | 自然语言需求、参数确认、结果解释 |
| MCP 服务层 | `server.py` | 注册 31 个工具；服务器级调用规则；统一信封 |
| 实验管理层 | `services/project_service.py`、`config_service.py`、`condition_service.py`、`documentation_service.py` | 项目、配置、条件文件、实验说明文档 |
| 生成与检查层 | `generation_service.py`、`validation_service.py`、`templates/*.j2` | 固定模板渲染；AST/pyflakes/危险调用/逻辑检查 |
| 事件层 | `event_service.py` | 统一事件映射；文件/LSL/串口/并口适配；事件日志核验；BIDS 风格导出 |
| 运行层 | `runtime_service.py` | 运行前准备；子进程启动；状态文件；协作停止；日志 |
| 数据/QC 层 | `data_service.py`、`test_service.py` | 数据检查；QC 报告；设计-输出对照；preflight/smoke test |
| 协议知识层 | `methodology.py`、`data/claims.json`、`data/methods.json` | 26 条协议声明、12 个方法配置、预检门控 |
| 外部运行时 | PsychoPy 2025.1.1 / Python 3.10.11 | 真实的窗口、声音、键盘、事件与数据写入 |

## 3. 一次实验生命周期的数据流

```
create_experiment_project
  project.json / stimuli / scripts / runs / docs
        │
create_experiment_config
  experiment.yaml + event_mapping.yaml
        │
generate_condition_file
  conditions.csv（固定顺序、记录 seed）
        │
generate_psychopy_script
  scripts/experiment.py（固定模板 + 嵌入 CONFIG/EVENT_OUTPUT）
        │
prepare_experiment_run
  runs/<id>/run_spec.json（静态检查 + 配置/脚本/条件哈希）
        │
start_experiment（authorized=true）
  subprocess.Popen → runs/<id>/controller.json
        │
子进程运行
  trials.csv / events.tsv / responses.tsv / experiment.log / run_state.json
        │
inspect_experiment_data → validate_event_log → generate_experiment_qc_report
  qc_report.json / qc_report.md
        │
export_bids_events
  sub-<id>_task-<task>_events.tsv/.json（标注软件时钟来源）
```

## 4. 生成的实验脚本

脚本由固定模板渲染，而不是由模型自由编写。它包含：

- 读取嵌入的 `CONFIG` 与 `EVENT_OUTPUT`。
- 读取 `conditions.csv`，按文件顺序执行；不在运行时重新随机化。
- 打开 PsychoPy 窗口（smoke 模式使用小窗口和缩短的时序）。
- 在每个试次开始时检查 `stop.request`，支持协作停止。
- 视觉试次使用 `win.callOnFlip` 在刷新回调中写入事件；听觉试次记录播放调用的软件时间。
- 逐试次写入 `trials.csv`、`events.tsv`、`responses.tsv`，并刷新文件。
- 写入 `run_state.json`，供 MCP 控制器查询进度。
- 结束时写 `event_check.json`、`run_metadata.json`，关闭窗口和文件。
- 异常时写 `experiment.log` 和 `run_state.json` 的错误状态。

## 5. 子进程与状态机

MCP 服务器不执行实验主循环。`RuntimeManager` 负责：

- `prepare`：静态检查并创建 `run_spec.json`，不启动子进程。
- `start`：要求 `authorized=true`；使用 `subprocess.Popen`；记录 PID、启动时间、命令、日志路径。
- `status`：读取 `controller.json` 与 `run_state.json`，使用 `psutil` 检查 PID 是否存活。
- `stop`：先写 `stop.request`，等待 `stop_grace_seconds`；子进程未退出时发送 terminate；只有 `force=true` 才 kill。
- `log`：返回 `experiment.log` 尾部与错误行。

子进程状态：`prepared → running → finished | stopped | error`。如果控制器认为进程在运行但 PID 已不存在，返回 `exited_without_final_state`，提示检查日志。

## 6. 统一返回信封

所有工具返回同一结构：

| 字段 | 含义 |
|---|---|
| `success` | 操作是否完成；不代表科学结论有效 |
| `action` | 工具动作 |
| `result` | 机器可读结果 |
| `warnings` | 不阻断但需要注意的情况 |
| `errors[]` | `code` / `message` / `hint` |
| `artifacts[]` | 路径、类型、字节数、SHA-256 |
| `provenance` | 工具版本、Python、平台、生成时间 |
| `runtime` | 实际耗时、运行目录 |
| `interpretation_limits` | 解释边界声明 |

## 7. 安全边界

- 所有路径先解析为真实路径，再检查是否位于 `allowed_input_roots` 或 `output_root`。
- 项目、运行目录、subject/session/run 标识均经过安全名称检查。
- 已有的项目、配置、脚本、运行数据默认不覆盖。
- 正式运行必须 `authorized=true`。
- 事件硬件只写配置并报告“可导入性”，不报告“已验证交付”。
- QC 将硬件时序固定标记为 `not_verified`，不会自动变成 `PASS`。

## 8. 已知边界

- 窗口刷新、音频设备与操作系统调度决定真实呈现时间；本系统只记录 PsychoPy 软件时间。
- LSL/串口/并口适配器没有在本机做端到端外部设备验证。
- 生成的脚本依赖 PsychoPy 的窗口后端；无图形会话时 smoke test 可能失败。
- 数据质量检查仅针对行为日志，不检查 EEG/MEG/fNIRS 信号质量。
