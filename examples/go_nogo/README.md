# Go/No-Go 70/30

- 范式：Go/No-Go
- 说明：Go 70%，No-Go 30%；Go 按空格，No-Go 抑制。
- 事件映射：见 `event_mapping.yaml`
- 条件文件：`conditions.csv`（顺序固定，seed 记录在 `experiment.yaml`）

## 直接运行

```bash
python scripts/experiment.py --subject 001 --session 001 --run 001
```

## 冒烟测试

```bash
python scripts/experiment.py --subject smoke --session 001 --run 900 --smoke --no-audio
```

smoke 模式使用虚拟被试和缩短时序，只验证软件流程，不代表真实实验或硬件时序验证。
