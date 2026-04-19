# 常见问题

## 数据相关

### Q: 数据下载失败怎么办？

```bash
python -m cli.data update --pool csi300
```

### Q: 如何重新下载数据？

```bash
# 删除现有数据
rm -rf C:/Users/Wilson/.qlib/qlib_data/cn_data

# 重新下载
python -m cli.data full --pool csi300
```

### Q: 数据更新频率？

建议每日收盘后运行一次：
```bash
python -m cli.data update --pool csi300
```

## 训练相关

### Q: 训练时间过长？

减少数据范围：
```bash
python run_backtest.py --train-start 2022-01-01
```

## 因子相关

### Q: 如何选择因子配置？

| 场景 | 推荐 |
|------|------|
| 快速测试 | `alpha158` |
| 日常使用 | `custom`（默认） |
| 最高收益 | `custom_combo` |

### Q: 因子评估在哪里查看？

评估报告输出到 `experiment_store/latest/report.md`。

## 环境相关

### Q: Conda 环境名称？

```bash
conda activate trading
```

## 更多信息

- 快速开始：[QUICK_START.md](../QUICK_START.md)
- 文档索引：[../index.md](../index.md)
