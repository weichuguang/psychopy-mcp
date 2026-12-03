"""Generate a human-readable experiment protocol document."""
from __future__ import annotations

import csv

from .. import envelope
from ..config import Settings
from ..security import (
    SecurityError,
    atomic_write_text,
    read_yaml,
    resolve_project_path,
)

PARADIGM_LABEL = {
    "auditory_oddball": "Auditory Oddball",
    "visual_oddball": "Visual Oddball",
    "stroop": "Colour-word Stroop",
    "go_nogo": "Go/No-Go",
    "nback": "N-back",
}


def generate_documentation(settings: Settings, project_path: str) -> dict:
    try:
        project = resolve_project_path(project_path, settings)
        config = read_yaml(project / "experiment.yaml")
        if not config:
            raise SecurityError("CONFIG_NOT_FOUND", f"No experiment.yaml in {project}")
        conditions = project / "conditions.csv"
        rows = []
        if conditions.is_file():
            with conditions.open("r", encoding="utf-8-sig", newline="") as fh:
                rows = list(csv.DictReader(fh))
        counts: dict[str, int] = {}
        for row in rows:
            counts[row.get("condition", "")] = counts.get(row.get("condition", ""), 0) + 1
        event_lines = "\n".join(
            f"| {name} | {code} |" for name, code in sorted(config["events"].items(), key=lambda kv: kv[1])
        )
        params = config.get("parameters", {})
        param_lines = "\n".join(f"- `{k}`: {v}" for k, v in params.items())
        md = f"""# {config['experiment_name']}

## 1. 实验目的
{config.get('description') or '（未填写实验目的；请在正式使用前补充。）'}

## 2. 实验范式
- 范式：{PARADIGM_LABEL.get(config['experiment_type'], config['experiment_type'])}
- 设计：{config['blocks']} 个 block × 每 block {config['trials_per_block']} 试次，共 {config['blocks'] * config['trials_per_block']} 试次
- 随机种子：`{config['randomization']['seed']}`，随机化方式：`{config['randomization']['method']}`

## 3. 实验流程
1. 读取 `conditions.csv` 中固定的试次顺序。
2. 每个试次呈现刺激，并在刺激起始时写入事件标记。
3. 需要反应的试次在反应窗内采集按键与反应时。
4. 试次之间按设置的 ISI 间隔；每个 block 开始与结束写入事件标记。
5. 结束时写入 `trials.csv`、`responses.tsv`、`events.tsv`、`experiment.log` 与 `run_metadata.json`。

## 4. 刺激参数
- 刺激持续时间：{config['timing']['stimulus_duration_s']} s
- ISI 范围：{config['timing']['isi_min_s']}–{config['timing']['isi_max_s']} s
- 反应窗：{config['timing']['response_window_s']} s
- 反应键：{config['response']['keys']}
- 需要反应的条件：`{config['response']['response_condition']}`
{param_lines}

## 5. 条件分布
| 条件 | 试次数 |
|---|---|
""" + "\n".join(f"| {k} | {v} |" for k, v in sorted(counts.items())) + f"""

## 6. 事件标记表
| 事件名称 | 事件码 |
|---|---|
{event_lines}

事件码由 `event_mapping.yaml` 统一管理。生成脚本只引用该映射，不在不同模块中硬编码事件码。

## 7. 数据文件说明
- `runs/<run_id>/events.tsv`：事件记录，含计划时间、软件时间戳、试次与条件。
- `runs/<run_id>/responses.tsv`：按键反应记录。
- `runs/<run_id>/trials.csv`：逐试次记录。
- `runs/<run_id>/experiment.log`：运行日志。
- `runs/<run_id>/run_metadata.json`：环境、配置、版本与校验值。
- `runs/<run_id>/qc_report.md` / `qc_report.json`：由质量控制工具生成。

## 8. 运行方法
```bash
python scripts/experiment.py --subject 001 --session 001 --run 001
```

自动化冒烟测试（虚拟被试、短流程、无声音）：
```bash
python scripts/experiment.py --subject smoke --session 001 --run 001 --smoke --no-audio
```

## 9. 注意事项
- PsychoPy 记录的是软件时间戳，不等于经过独立硬件测量的物理刺激起始时间。
- 若要用于 EEG/MEG/fNIRS，必须另行验证事件发送延迟、设备时钟与物理刺激起始时刻。
- 本文件由模板自动生成；修改实验参数后应重新生成并重新检查。
"""
        out = project / "docs" / "experiment_documentation.md"
        atomic_write_text(out, md)
        return envelope.success(
            "generate_experiment_documentation",
            {"documentation_path": str(out), "conditions": counts, "event_codes": config["events"]},
            artifact_list=[envelope.artifact(out, "experiment_documentation")],
            interpretation_limits=[
                "The document describes the configuration and generated files; it is not a substitute for a methods review.",
            ],
        )
    except SecurityError as exc:
        return envelope.failure(exc.code, exc.message, hint=exc.hint, action="generate_experiment_documentation")
