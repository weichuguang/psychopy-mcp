# Auditory Oddball 80/20

## 1. 实验目的
Standard 500 Hz and deviant 1500 Hz tones; respond to deviants.

## 2. 实验范式
- 范式：Auditory Oddball
- 设计：2 个 block × 每 block 10 试次，共 20 试次
- 随机种子：`20261202`，随机化方式：`within_block`

## 3. 实验流程
1. 读取 `conditions.csv` 中固定的试次顺序。
2. 每个试次呈现刺激，并在刺激起始时写入事件标记。
3. 需要反应的试次在反应窗内采集按键与反应时。
4. 试次之间按设置的 ISI 间隔；每个 block 开始与结束写入事件标记。
5. 结束时写入 `trials.csv`、`responses.tsv`、`events.tsv`、`experiment.log` 与 `run_metadata.json`。

## 4. 刺激参数
- 刺激持续时间：0.1 s
- ISI 范围：0.8–1.0 s
- 反应窗：1.2 s
- 反应键：['space']
- 需要反应的条件：`deviant`
- `standard_frequency_hz`: 500
- `deviant_frequency_hz`: 1500
- `standard_probability`: 0.8
- `deviant_probability`: 0.2
- `tone_amplitude`: 0.6
- `max_consecutive_deviants`: 3

## 5. 条件分布
| 条件 | 试次数 |
|---|---|
| deviant | 4 |
| standard | 16 |

## 6. 事件标记表
| 事件名称 | 事件码 |
|---|---|
| STD_ONSET | 1 |
| DEV_ONSET | 2 |
| RESPONSE | 3 |
| BLOCK_START | 10 |
| BLOCK_END | 20 |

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
