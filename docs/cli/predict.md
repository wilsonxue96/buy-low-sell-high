# predict - 预测

基于训练好的模型进行预测，生成股票排名和交易信号。

## 命令

### 排名预测

获取模型预测的股票排名：

```bash
python -m cli.predict rank --top 20
python -m cli.predict rank --top 50 --model ./model.pkl
```

### 信号生成

生成预测信号 CSV 文件：

```bash
python -m cli.predict signal
python -m cli.predict signal --output ./signals.csv
```

## 参数

### rank 子命令

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--top N` | 显示前 N 名股票 | 50 |
| `--model` | 模型文件路径 | ./model.pkl |

### signal 子命令

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--model` | 模型文件路径 | ./model.pkl |
| `--output` | 输出 CSV 路径 | ./signals/signal.csv |

## 输出格式

### rank

```
============================================================
        Prediction Ranking
============================================================

  Model: ./model.pkl
  Top 20 predictions

  Rank  Instrument       Score
  ----- --------------- ----------
      1 600519            0.082345
      2 000858            0.075678
      3 300750            0.071234
      4 600036            0.068901
      5 000333            0.065432
  ...
```

### signal

```
============================================================
        Prediction Signals
============================================================

  Model: ./model.pkl
  Saved 300 predictions to ./signals/signal.csv

  Top 10:
  Rank  Instrument       Score
  ----- --------------- ----------
      1 600519            0.082345
      2 000858            0.075678
      ...
```

## Signal CSV 格式

生成的 signal.csv 包含以下字段：

| 字段 | 说明 |
|------|------|
| instrument | 股票代码 |
| rank | 排名（1 为最高分） |
| score | 预测分数 |
| date | 预测日期 |

示例：

```csv
instrument,rank,score,date
600519,1,0.082345,2026-04-18
000858,2,0.075678,2026-04-18
300750,3,0.071234,2026-04-18
```

## 使用场景

### 每日收盘后更新排名

```bash
# 更新数据
python -m cli.data update

# 获取最新排名
python -m cli.predict rank --top 20

# 生成信号文件
python -m cli.predict signal --output ./signals/signal_$(date +%Y%m%d).csv
```

### 自定义模型预测

```bash
# 使用训练好的模型
python -m cli.predict rank --top 50 --model ./models/my_model.pkl

# 指定输出路径
python -m cli.predict signal --output ./output/signals.csv --model ./models/my_model.pkl
```

## 输出目录

Signal 文件默认保存到 `data/signals/signal.csv`，可在 config.py 中配置 `SIGNALS_OUTPUT`。

## 常见问题

**模型文件不存在**

需要先训练模型：

```bash
python -m cli.train cross-sectional --output ./model.pkl
```

**预测结果为空**

检查：

1. 数据是否已下载并转换
2. 模型文件是否有效
3. Qlib 数据目录是否配置正确

**Score 含义**

Score 越高，表示该股票未来上涨概率越大。Rank 1 表示模型认为最具上涨潜力的股票。
