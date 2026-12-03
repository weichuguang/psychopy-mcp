---
name: experiment-runtime
description: Prepare, authorise, monitor and safely stop a PsychoPy experiment subprocess.
---

# PsychoPy 实验运行

## 适用场景

实验已生成并通过静态检查，用户准备进行 smoke test 或正式被试运行。

## 输入要求

- 通过验证的项目、脚本、条件、事件映射。
- 被试/会话/运行编号。
- 是否 fullscreen、是否 smoke、是否无音频。
- 用户对正式运行的明确授权。

## 标准操作流程

1. 调用 `psychopy_prepare_experiment_run`；检查 `ready=true`。
2. 调用 `psychopy_run_experiment_preflight_test`。
3. 调用 `psychopy_run_experiment_smoke_test`（虚拟被试、短流程、无音频）。
4. 向用户确认范式、被试、时序、刺激、事件映射和物理环境。
5. 只有用户明确同意后，调用 `psychopy_start_experiment(..., authorized=true)`。
6. 用 `psychopy_get_experiment_status` 轮询；用 `psychopy_get_experiment_log` 查看异常。
7. 需要停止时先调用 `psychopy_stop_experiment`；`force=true` 仅在最后手段。
8. 运行结束调用数据检查、事件核验与 QC。

## MCP Tools 调用顺序

```
psychopy_prepare_experiment_run
→ psychopy_run_experiment_preflight_test
→ psychopy_run_experiment_smoke_test
→ [用户确认]
→ psychopy_start_experiment(authorized=true)
→ psychopy_get_experiment_status / psychopy_get_experiment_log
→ psychopy_stop_experiment (需要时)
→ psychopy_inspect_experiment_data
```

## 常见错误

- 未经用户确认就启动正式实验。
- 在 MCP 服务器主进程里直接跑实验循环（本系统禁止）。
- 用已有 run_id 覆盖数据。
- 进程已退出但只看控制器状态。
- 直接 kill，丢失最后几个试次的数据。
- 把 smoke test 当作真实实验。

## 质量检查标准

- `prepare` 的 `ready=true`。
- 子进程 PID、启动时间、命令与日志路径已记录。
- 状态最终为 `finished`/`stopped`/`error`，且日志可解释。
- 不覆盖已有数据。
- 正式运行有用户授权记录。

## 输出格式

报告：run_id、run_dir、PID、状态流转、日志尾部、已写数据文件、是否需要人工干预。明确 smoke test 不是真实实验。
