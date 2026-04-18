# 常见问题解答

## 数据相关

### Q: 数据下载失败怎么办？

```bash
# 检查网络
python -m cli.data full --pool csi300 --verbose

# 查看详细日志
tail -f log/data_*.log
```

### Q: 如何重新下载数据？

```bash
# 删除现有数据
rm -rf C:/Users/Wilson/.qlib/qlib_data/cn_data

# 重新下载
python -m cli.data full --pool csi300
```

### Q: 数据增量更新频率？

建议每日收盘后运行一次：
```bash
python -m cli.data update
```

---

## 训练相关

### Q: 训练时间过长？

```bash
# 使用GPU加速
python -m cli.train cross-sectional --gpu

# 减少训练数据范围
python -m cli.train cross-sectional --train-start 2022-01-01
```

### Q: GPU显存不足？

```python
# 在训练前设置
import torch
torch.cuda.set_per_process_memory_fraction(0.5)
```

### Q: 模型训练失败？

```bash
# 查看详细日志
python -m cli.train cross-sectional --verbose 2>&1 | tee log/train.log

# 检查数据完整性
python -c "from trading_system.qlib_setup import init_qlib; init_qlib(); print('OK')"
```

---

## 因子相关

### Q: 如何添加自定义因子？

参考 `trading_system/factors/` 目录下的因子模板。

```python
from trading_system.factors.alpha_pulse import AlphaPulseGenerator

generator = AlphaPulseGenerator(price_df)
factors = generator.compute_all()
```

### Q: 因子评估在哪里查看？

评估报告输出到：
- CSV: `reports/factor_eval_*.csv`
- Markdown: `reports/factor_eval_*.md`

---

## 模型相关

### Q: 如何选择模型？

系统默认使用模型池寻优，可指定子集：

```bash
python -m cli.train cross-sectional --models LGBM XGB
```

### Q: 最佳因子组合？

根据历史测试：
- Alpha158 + AlphaPulse + QuantEdge
- RankIC 约 0.032

---

## 环境相关

### Q: Conda环境名称？

所有文档统一使用：

```bash
conda activate trading
```

### Q: 依赖包版本冲突？

```bash
# 重新安装
pip uninstall qlib -y
pip install qlib
```

---

## 更多信息

- 环境配置：[environment.md](./environment.md)
- 文档索引：[../index.md](../index.md)