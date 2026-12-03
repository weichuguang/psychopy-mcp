# 安装与配置

## 1. 已验证环境

| 组件 | 版本 |
|---|---|
| 操作系统 | Windows 11 Pro 10.0.22621 |
| Python | 3.10.11 |
| PsychoPy | 2025.1.1 |
| MCP Python SDK | 1.30.0 |
| 开发环境 | 从 PsychoPy 自带 Python 创建的 venv（`--system-site-packages`） |

PsychoPy 对 Python、图形后端和依赖版本有约束。**不要**为了安装 MCP 而升级/替换已有 PsychoPy 环境；应在独立 venv 中运行，或直接使用 PsychoPy 官方环境。

## 2. 安装

```bash
cd E:\PsychoPy-MCP
D:\PsychoPy2025\python.exe -m venv --system-site-packages .venv
.venv\Scripts\python.exe -m pip install -U pip
.venv\Scripts\python.exe -m pip install -e .
.venv\Scripts\python.exe -m pip install pytest ruff
```

说明：

- `--system-site-packages` 让 venv 继承 PsychoPy 自带的 `psychopy` 及其依赖。
- `pip install -e .` 安装 PsychoPy-MCP 本体；`psychopy` 本身作为可选依赖，不强制重新安装。
- 可选硬件依赖：`pip install -e .[lsl]`、`pip install -e .[serial]`；并口依赖 PsychoPy 的 `parallel` 模块和系统驱动。

## 3. 配置

编辑 `config/default.yaml`：

```yaml
paths:
  allowed_input_roots:
    - ../examples
    - ../outputs
  output_root: ../outputs
  log_root: ../outputs/logs

runtime:
  psychopy_python: ""          # 空 = 使用运行 MCP 的解释器
  timeout_seconds: 7200
  smoke_timeout_seconds: 180
  stop_grace_seconds: 10

science:
  min_isi_s: 0.05
  max_isi_s: 60.0
  min_response_window_s: 0.05
  max_response_window_s: 30.0
```

要求：

- 所有项目目录必须位于 `allowed_input_roots` 或 `output_root` 内。
- 新项目应创建在允许根目录下；服务器不会写到根目录之外。
- 若 MCP 服务器与 PsychoPy 不在同一解释器，必须把 `runtime.psychopy_python` 指向 PsychoPy 的 Python。

环境变量 `PSYCHOPY_MCP_CONFIG` 可覆盖默认配置文件路径。

## 4. MCP 客户端配置

```json
{
  "mcpServers": {
    "psychopy-mcp": {
      "command": "E:\\PsychoPy-MCP\\.venv\\Scripts\\python.exe",
      "args": ["-m", "psychopy_mcp.server"],
      "env": {
        "PSYCHOPY_MCP_CONFIG": "E:\\PsychoPy-MCP\\config\\default.yaml"
      }
    }
  }
}
```

不同 MCP 客户端的配置文件位置不同，但 `command`/`args`/`env` 的写法一致。

## 5. 启动检查

1. `psychopy_get_psychopy_environment`：确认 Python/PsychoPy、核心模块可导入。
2. `psychopy_list_experiment_projects`：确认允许根目录可读。
3. 用 `examples/auditory_oddball` 运行 `psychopy_run_experiment_preflight_test`。
4. 在图形会话中运行 `psychopy_run_experiment_smoke_test`。

## 6. 常见问题

### `psychopy` 无法导入
MCP 服务器运行在未继承 PsychoPy 的 Python 中。用 PsychoPy 自带 Python 创建 venv（`--system-site-packages`），或把 `runtime.psychopy_python` 指向 PsychoPy 的 Python；但服务器进程本身也需要能导入 `psychopy_mcp`。

### `PATH_NOT_ALLOWED`
项目或输入文件不在允许根目录内。修改 `config/default.yaml` 的 `allowed_input_roots`，或把项目创建到允许目录中。

### 窗口无法打开 / smoke test 失败
smoke test 会打开一个真实 PsychoPy 窗口。远程桌面、无显示服务、显卡驱动异常或窗口被其他程序占用时可能失败；请在交互式图形会话中运行。真实硬件时序仍不会被验证。

### 没有声音
smoke test 默认 `--no-audio`。真实听觉实验需要确认 PsychoPy 音频后端和输出设备；音频起始时间必须用回环或麦克风验证。

### 事件无法被外部设备接收
先运行 `psychopy_validate_event_mapping` 与 `psychopy_configure_event_output`；确认 `pylsl`/`pyserial`/并口驱动可用。工具只会报告“可导入”，不会证明外部设备收到事件。

### 运行目录已存在
系统不会覆盖已有 `trials.csv`。使用新的 `run_number` 或删除/归档旧运行目录（由用户决定；服务器不自动删除数据）。

## 7. 构建

```bash
.venv\Scripts\python.exe -m build
```

生成 `dist/psychopy_mcp-0.1.0.tar.gz` 与 wheel。
