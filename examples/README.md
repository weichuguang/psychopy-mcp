# 可运行示例项目

五个示例都由 PsychoPy-MCP 生成并通过了静态检查与 smoke test（虚拟被试、缩短时序、无音频）。每个目录包含：

- `experiment.yaml` — 实验配置
- `conditions.csv` — 固定顺序的条件文件
- `event_mapping.yaml` — 统一事件映射
- `stimuli/` — 刺激文件（听觉 oddball 含 500/1500 Hz WAV）
- `scripts/experiment.py` — 固定模板生成的独立 PsychoPy Coder 脚本
- `docs/experiment_documentation.md` — 实验说明
- `stimulus_manifest.json/.csv` — 文件大小与 SHA-256

## 示例一览

| 目录 | 范式 | 条件 | 默认反应 |
|---|---|---|---|
| `auditory_oddball/` | Auditory Oddball | 80% 500 Hz / 20% 1500 Hz | 偏差音按空格 |
| `visual_oddball/` | Visual Oddball | 80% 蓝色圆 / 20% 橙色方块 | 偏差刺激按空格 |
| `stroop/` | Colour-word Stroop | 一致/不一致 | 按墨水颜色 r/g/b/y |
| `go_nogo/` | Go/No-Go | 70% Go / 30% No-Go | Go 按空格，No-Go 抑制 |
| `nback/` | N-back | 2-back target/nontarget | target 按空格 |

## 运行一个示例

```bash
cd E:\PsychoPy-MCP
.venv\Scripts\python.exe examples\auditory_oddball\scripts\experiment.py ^
  --subject 001 --session 001 --run 001 --no-audio
```

冒烟模式（小窗口、缩短时序、虚拟被试、无音频）：

```bash
.venv\Scripts\python.exe examples\auditory_oddball\scripts\experiment.py ^
  --subject smoke --session 001 --run 900 --smoke --no-audio
```

通过 MCP 的推荐流程见仓库根目录 `README.md` 与 `docs/user_guide.md`。

## 边界

示例通过的是**软件流程**验证；显示刷新、音频起始、LSL/串口/并口交付和放大器时钟均未做外部硬件验证。任何 EEG/MEG/fNIRS 使用都需要独立时序验证。
