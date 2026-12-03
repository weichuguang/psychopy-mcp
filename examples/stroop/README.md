# Colour-word Stroop

- 范式：色词 Stroop
- 说明：一致/不一致条件各约 50%；按墨水颜色 r/g/b/y。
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
