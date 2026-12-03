# 使用指南

## 1. 推荐对话流程

### 第一步：描述实验

示例：

> 我要做一个听觉 oddball：500 Hz 标准音占 80%，1500 Hz 偏差音占 20%，声音 100 ms，ISI 800–1000 ms，被试看到偏差音时按空格。两个 block，每个 10 试次。

### 第二步：创建项目与配置

```
psychopy_get_psychopy_environment
psychopy_create_experiment_project(
  project_name="auditory_oddball",
  project_dir="E:/PsychoPy-MCP/examples/auditory_oddball",
  experiment_type="auditory_oddball",
  description="80/20 auditory oddball"
)
psychopy_create_experiment_config(
  project_path="...",
  experiment_name="Auditory Oddball 80/20",
  experiment_type="auditory_oddball",
  parameters={"standard_frequency_hz": 500, "deviant_frequency_hz": 1500,
              "standard_probability": 0.8, "deviant_probability": 0.2},
  timing={"stimulus_duration_s": 0.1, "isi_min_s": 0.8, "isi_max_s": 1.0,
          "response_window_s": 1.2},
  randomization={"seed": 20261202},
  blocks=2, trials_per_block=10
)
psychopy_validate_experiment_config(config_path_or_project="...")
```

### 第三步：条件、刺激与程序

```
psychopy_generate_condition_file(project_path="...")
psychopy_generate_stimulus_manifest(project_path="...")
psychopy_generate_psychopy_script(project_path="...")
psychopy_validate_psychopy_script(project_path="...")
psychopy_inspect_experiment_logic(project_path="...")
psychopy_generate_experiment_documentation(project_path="...")
```

### 第四步：事件输出

```
psychopy_create_event_mapping(project_path="...")       # 若配置已生成，可省略
psychopy_validate_event_mapping(project_path="...")
psychopy_configure_event_output(project_path="...", interface="file")
# 或 interface="lsl" / "serial" / "parallel"（需相应依赖与设备）
```

### 第五步：运行前检查

```
psychopy_prepare_experiment_run(project_path="...", subject_id="001",
                                session_id="001", run_number="001")
psychopy_run_experiment_preflight_test(project_path="...")
psychopy_run_experiment_smoke_test(project_path="...")
```

smoke test 使用虚拟被试、缩短时序、无音频，验证完整软件流程；它不会验证显示/音频硬件时序。

### 第六步：正式运行

在确认范式、参数、刺激、事件映射、被试信息与物理环境后，由用户明确授权：

```
psychopy_start_experiment(project_path="...", subject_id="001",
                          session_id="001", run_number="001",
                          authorized=true)
psychopy_get_experiment_status(project_path="...")
psychopy_get_experiment_log(project_path="...")
psychopy_stop_experiment(project_path="...")   # 需要时
```

`authorized=true` 是给用户的确认，不是自动放行；不得在用户未确认时调用。

### 第七步：数据与 QC

```
psychopy_inspect_experiment_data(project_path="...")
psychopy_validate_event_log(project_path="...")
psychopy_compare_experiment_spec_and_output(project_path="...")
psychopy_generate_experiment_qc_report(project_path="...")
psychopy_export_bids_events(project_path="...", subject_id="001", task_name="oddball")
```

## 2. 如何解读返回结果

- `success=true`：请求完成。**不代表**实验有效、时序正确或数据可发表。
- `warnings`：需要研究者注意但不阻断的情况（如缺少响应、onset 偏差、事件硬件未验证）。
- `errors[].code`：可操作的错误码；按 `hint` 修复，不要盲目重试。
- `artifacts[].sha256`：用于归档、比对和复核。
- `interpretation_limits`：固定提示“成功 ≠ 结论成立”。

QC 的 `overall`：

| 状态 | 含义 |
|---|---|
| `PASS` | 软件日志内部一致，且没有未验证项（当前硬件时序总会使其至少为 WARNING） |
| `WARNING` | 有需要人工检查的问题，或硬件时序未验证 |
| `FAIL` | 存在明确的数据/事件/日志错误 |

`not_verified` 表示“没有做独立硬件验证”，不是“通过”。

## 3. 范式要点

### Auditory Oddball
- 标准/偏差频率必须不同；概率和必须为 1。
- 声音文件由配置自动生成（带 5 ms 斜坡），真实播放需验证音频设备。
- 事件：`STD_ONSET`/`DEV_ONSET`；默认只对偏差音要求按键。

### Visual Oddball
- 支持 circle/square/triangle/cross/diamond/rect。
- 视觉事件通过 `callOnFlip` 写入；仍需光电二极管验证物理呈现。

### Stroop
- 颜色、文字、RGB 与反应键必须一一对应；默认 r/g/b/y。
- 条件文件记录每个试次的文字、墨水颜色与正确键。

### Go/No-Go
- Go/No-Go 概率和必须为 1；默认对 Go 按键、No-Go 抑制。
- QC 报告响应遗漏与错误反应；不会把 No-Go 的抑制当作“缺失数据”。

### N-back
- `n_level` 为 1–4；字母池必须大于 n；序列顺序固定，不在运行时重新随机化。
- 条件文件标记 target/nontarget 与正确键。

## 4. 安全与合规

- 不覆盖已有项目/配置/脚本/运行数据。
- 正式实验前必须获得用户授权。
- 事件语义与设备协议由研究者确认。
- 不把软件时间戳宣称为硬件验证的物理时间。
- 不在没有独立验证的情况下宣称毫秒级同步。

## 5. 典型错误与处理

| 错误码 | 处理 |
|---|---|
| `PATH_NOT_ALLOWED` | 把项目/文件移到允许根目录，或修改配置 |
| `CONFIG_INVALID` | 查看 `checks` 中 fail 项，修正概率/频率/事件码/试次数 |
| `CONDITIONS_NOT_FOUND` | 先运行 `psychopy_generate_condition_file` |
| `SCRIPT_EXISTS` | 确认后再用 `overwrite=true` |
| `GATE_BLOCKED` | 修复门控项；只有用户明确要求才使用带理由的 override |
| `AUTHORIZATION_REQUIRED` | 用户确认后以 `authorized=true` 重试 |
| `RUN_NOT_PREPARED` | 先运行 `psychopy_prepare_experiment_run` |
| `RUN_DATA_EXISTS` | 使用新的 run_id，不覆盖已有数据 |
| `RUN_EXITED_EARLY` | 查看 `experiment.log`；常见原因：无图形会话、音频设备、语法/导入错误 |
| `PID_MISMATCH` | 停止保护：记录 PID 与脚本不匹配，拒绝终止；人工检查 |
| `SMOKE_TIMEOUT` | 检查窗口/显卡/其他阻塞进程；可缩短试次数或重试 |
