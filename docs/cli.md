# CLI 命令参考 (v4.0)

## 环境

```bash
python -m cli.env
```

## 数据

```bash
python -m cli.data update              # 增量更新
python -m cli.data full                # 全量下载
python -m cli.data download            # 仅下载
python -m cli.data transform           # 仅转换 CSV
python -m cli.data dump                # 仅生成二进制
```

参数: `--pool`, `--start`, `--end`, `--raw-dir`, `--csv-dir`, `--qlib-dir`, `--skip-binary`

默认数据起始日期为 2016 年。如需指定：

```bash
python -m cli.data full --start 20160101
```

## 训练

```bash
python -m cli.train cross-sectional              # 截面选股 (默认 rank_ic_ir)
python -m cli.train cross-sectional --gpu        # GPU 加速
python -m cli.train cross-sectional --label 5    # 5 日收益标签
python -m cli.train cross-sectional --eval rank_ic  # 用 Rank IC 评估
python -m cli.train cross-sectional --report     # 生成所有模型的 CSV/Markdown 报告
python -m cli.train compare                      # 模型对比
python -m cli.train compare --report             # 对比并生成报告
```

参数: `--gpu`, `--label N` (预测 N 天后收益), `--eval` (ic/ic_ir/rank_ic/rank_ic_ir/mse), `--output`, `--report`, `--report-dir`

## 模型分数报告

使用 `--report` 参数可在训练完成后自动生成所有模型的详细分数报告：

```bash
python -m cli.train compare --report                    # 生成报告到默认目录 ./reports
python -m cli.train compare --report --report-dir ./output  # 自定义输出目录
```

输出包含两项：
- **CSV 文件** (`reports/model_scores_YYYYMMDD_HHMMSS.csv`)：包含 model, type, params, score, IC, IC IR, RankIC, RankIC IR, time_s
- **Markdown 文件** (`reports/model_scores_YYYYMMDD_HHMMSS.md`)：按 score 排序的排名表，最佳模型用 * 标注

## 预测

```bash
python -m cli.predict rank --top 20              # Top 20 排名
python -m cli.predict rank --model my_model.pkl  # 指定模型
python -m cli.predict signal                     # 生成预测 CSV
python -m cli.predict signal --output out.csv    # 指定输出路径
```

参数: `--top`, `--model`, `--output`

## 旧命令迁移

| 旧命令 | 新命令 |
|--------|--------|
| `python -m cli.model_cli train` | `python -m cli.train cross-sectional` |
| `python -m cli.model_cli pick` | `python -m cli.predict rank` |
| `python -m cli.model_cli predict` | `python -m cli.predict signal` |
| `python -m cli.automl_train train` | `python -m cli.train cross-sectional` |
