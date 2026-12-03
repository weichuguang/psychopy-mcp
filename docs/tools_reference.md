# MCP 工具参考

所有工具返回统一 JSON 信封（见 README）。`success=true` 只表示操作完成；请同时阅读 `warnings`、`errors`、`artifacts` 与 `interpretation_limits`。

## 项目管理

### `psychopy_create_experiment_project`
- 输入：`project_name`、`project_dir`、`experiment_type`、`description`
- 输出：项目路径、结构、`project.json`
- 约束：不覆盖已有项目；`project_dir` 必须在允许根目录内；名称只允许 `[A-Za-z0-9._-]`。

### `psychopy_get_experiment_project`
- 输入：`project_path`
- 输出：元数据、目录树、配置摘要、条件文件/脚本是否存在、运行列表。

### `psychopy_list_experiment_projects`
- 输入：`directory`（可空）
- 输出：允许根目录下的项目清单。

## 环境与配置

### `psychopy_get_psychopy_environment`
- 输入：无
- 输出：Python、PsychoPy 版本、平台、核心/可选模块可导入性、显示/音频探测状态。
- 注意：不打开窗口、不打开音频设备；显示/音频必须在 smoke test 或真实运行中验证。

### `psychopy_create_experiment_config`
- 输入：`project_path`、`experiment_name`、`experiment_type`、`description`、`parameters`、`timing`、`randomization`、`response`、`output`、`events`、`blocks`、`trials_per_block`、`overwrite`
- 输出：`experiment.yaml`、`event_mapping.yaml`、验证检查。
- 约束：未知参数被拒绝；概率、频率、形状、事件码、试次数等按范式校验。

### `psychopy_validate_experiment_config`
- 输入：`config_path_or_project`
- 输出：`overall`（PASS/WARNING/FAIL）与逐项检查；若已有 `conditions.csv`，同时核对行数。

### `psychopy_generate_condition_file`
- 输入：`project_path`、`seed`、`format`（csv/xlsx）
- 输出：`conditions.csv`（始终写入）、可选 `conditions.xlsx`、条件/事件计数。
- 约束：按 block 分配条件；记录 seed；oddball/Go-NoGo 有连续条件上限；N-back 保持序列顺序。

### `psychopy_generate_stimulus_manifest`
- 输入：`project_path`
- 输出：`stimulus_manifest.json/.csv`，含真实路径、大小、SHA-256、关联条件。
- 注意：听觉 oddball 会自动生成 500/1500 Hz（以配置为准）的带斜坡 16-bit WAV；不会猜测用户文件内容。

## 生成与检查

### `psychopy_generate_psychopy_script`
- 输入：`project_path`、`overwrite`
- 输出：`scripts/experiment.py`。
- 约束：配置必须通过校验；`conditions.csv` 必须存在；脚本由固定模板渲染，嵌入 `CONFIG` 与 `EVENT_OUTPUT`。

### `psychopy_validate_psychopy_script`
- 输入：`project_path`、`script_path`
- 输出：AST、pyflakes 未定义名、危险调用、关键 API、嵌入配置一致性、事件码唯一性、刺激文件存在性。
- 注意：静态 PASS 不代表实验设计正确，也不代表实际时序有效。

### `psychopy_inspect_experiment_logic`
- 输入：`project_path`、`script_path`
- 输出：试次/条件/事件覆盖、响应 key、无限循环、`try/finally`、响应日志、数据覆盖保护等检查。

### `psychopy_generate_experiment_documentation`
- 输入：`project_path`
- 输出：`docs/experiment_documentation.md`（目的、流程、刺激、条件、事件表、数据文件、运行方法、注意事项）。

## 事件管理

### `psychopy_create_event_mapping`
- 输入：`project_path`、`events`、`device_interface`、`description`、`overwrite`
- 输出：`event_mapping.yaml`。
- 约束：名称唯一、代码 0–255 且唯一；若与 `experiment.yaml` 不一致则拒绝。

### `psychopy_validate_event_mapping`
- 输入：`project_path`
- 输出：唯一性、范围、范式必需事件、与配置一致性、接口可导入性。

### `psychopy_configure_event_output`
- 输入：`project_path`、`interface`（file/lsl/serial/parallel）、LSL 流名/类型、串口参数、并口地址、脉宽。
- 输出：`event_output.yaml`、能力可用性与 `hardware_verified=false`。
- 注意：只写配置，不验证外部设备接收、延迟或时钟。

### `psychopy_send_event`
- 输入：`project_path`、`event_name`、`event_code`、`trial_index`、`condition`、`metadata`、`dry_run`、`confirm_hardware`
- 输出：测试日志或硬件发送尝试结果。
- 注意：这是接口测试；真实事件发送必须发生在生成的实验脚本内。非 dry-run 硬件发送需要 `confirm_hardware=true`。

### `psychopy_validate_event_log`
- 输入：`project_path`、`run_id`
- 输出：预期/实际事件、缺失/多余、未知事件、错误代码、重复、顺序、时间戳单调性。
- 注意：响应遗漏是行为问题，不当作缺失 trigger；停止的运行可能缺少 block 结束事件。

### `psychopy_export_bids_events`
- 输入：`project_path`、`run_id`、`subject_id`、`task_name`
- 输出：`sub-<id>_task-<task>_events.tsv/.json`。
- 注意：`onset` 来自 PsychoPy 软件时钟；sidecar 明确写入 `TimeSource` 与 `hardware_verified=false`。这不是完整 BIDS 数据集。

## 运行管理

### `psychopy_prepare_experiment_run`
- 输入：`project_path`、`subject_id`、`session_id`、`run_number`、`fullscreen`、`smoke`、`no_audio`
- 输出：`runs/<id>/run_spec.json`、`run_metadata.json`、检查结果与 `ready`。
- 注意：只做静态检查，不执行试次。

### `psychopy_start_experiment`
- 输入：同上 + `authorized`
- 输出：PID、启动时间、命令、日志路径、运行目录。
- 约束：真实运行必须 `authorized=true`；必须有 `run_spec.json`；不得覆盖已有 `trials.csv`；子进程独立运行。

### `psychopy_get_experiment_status`
- 输入：`project_path`、`run_id`
- 输出：`running`、状态、PID、当前试次、总试次、日志路径、更新时间。

### `psychopy_stop_experiment`
- 输入：`project_path`、`run_id`、`force`
- 输出：停止方法（协作/terminate/kill）。
- 约束：先协作停止；进程 PID/命令与记录不一致时拒绝操作；`force=true` 仅最后手段。

### `psychopy_get_experiment_log`
- 输入：`project_path`、`run_id`、`tail_chars`
- 输出：日志尾部与错误行。

## 数据与 QC

### `psychopy_inspect_experiment_data`
- 输入：`project_path`、`run_id`
- 输出：试次、条件、响应完整性、正确率、RT 分布、事件输出状态、软件 onset 误差、硬件验证状态。
- 注意：硬件时序固定为 `not_verified`。

### `psychopy_generate_experiment_qc_report`
- 输入：`project_path`、`run_id`、`format`
- 输出：`qc_report.json/.md`。
- 注意：总体在存在 `not_verified` 时至少为 WARNING；不会把缺少硬件验证标为 PASS。

### `psychopy_run_experiment_preflight_test`
- 输入：`project_path`
- 输出：静态检查；不打开窗口、不播放音频、不启动子进程。

### `psychopy_run_experiment_smoke_test`
- 输入：`project_path`
- 输出：虚拟被试、缩短时序、无音频的端到端运行结果，以及数据检查、事件核验、QC、设计-输出对照。
- 注意：这是集成测试，不是真实实验；需要图形会话；硬件时序仍未验证。

### `psychopy_compare_experiment_spec_and_output`
- 输入：`project_path`、`run_id`
- 输出：试次/条件/事件计数、顺序、刺激时长、ISI 范围与设计的一致性。

## 协议知识层

### `psychopy_method_catalog`
- 输入：`stage`
- 输出：12 个方法配置（参数、检查、引用声明、是否可执行）。

### `psychopy_protocol_claims`
- 输入：`topic`
- 输出：26 条协议声明（编号、正文、风险、来源定位）。

### `psychopy_method_preflight`
- 输入：`project_path`、`action`、`params`、`method`、`override_gate`、`override_reason`
- 输出：门控条目与 `gate_path`；阻断时不执行任何动作。
- 覆盖：理由至少 20 字符；理由、阻断项与时间写入 `docs/method_preflight_<action>.json`。覆盖不等于跳过检查。
