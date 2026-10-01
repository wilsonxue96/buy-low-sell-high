# 模型训练接口

最终 T3 模型已保存在 `model_store/t3_final/`。仅在历史冻结矩阵与标签可用、需要重新拟合时运行：

```bash
python -m cli.t3 train --source experiment_store/training_window_concept_drift_v3_20260822_124946 \
  --model model_store/t3_final
```

模型元数据记录因子列、训练日期、参数、种子、原始文件哈希与模型哈希。日常评分使用 `python -m cli.t3 score`。

旧 `python -m cli.train --help` 保留作研究兼容接口，不会更新 T3 最终模型。通用产物模型接口见 [架构文档](../pipeline/factor_library_model_strategy_architecture.md)。
