# 数据获取与转换 (Data)

## 文档目的

描述如何从 AkShare 获取 A 股行情数据，并转换为 Qlib 二进制格式供后续 Pipeline 使用。

---

## 数据来源

| 项目 | 说明 |
|------|------|
| **数据源** | AkShare - 中国 A 股日线数据 |
| **股票池** | CSI300 (沪深300指数成分股) |
| **数据字段** | open, high, low, close, volume, amount, vwap |
| **时间范围** | 2016-01-04 至今 |
| **存储格式** | Qlib 二进制格式 (.bin) |

---

## 数据流图

```mermaid
flowchart TB
    A[AkShare API<br/>行情数据接口] --> B[原始 CSV<br/>日线数据]
    B --> C[数据清洗<br/>字段标准化]
    C --> D[CSV to Bin<br/>Qlib格式转换]
    D --> E[~/.qlib/qlib_data/cn_data<br/>二进制存储]
```

---

## CLI 命令

### 全量数据下载

```bash
# 下载 CSI300 日线数据并转换为 Qlib 格式
python -m cli.data full --pool csi300
```

### 增量更新

```bash
# 只更新最新交易日数据
python -m cli.data update --pool csi300

# 指定日期范围
python -m cli.data update --pool csi300 --start 2025-01-01 --end 2025-04-18
```

### 仅转换格式

```bash
# 已有 CSV 文件，仅转换格式
python -m cli.data convert --input ./data/raw/csi300.csv --pool csi300
```

---

## 命令行参数

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--pool` | 股票池 (csi300/sh000300) | csi300 |
| `--start` | 开始日期 | 2016-01-04 |
| `--end` | 结束日期 | 今天 |
| `--provider` | 数据提供者 | ak |
| `--force` | 强制重新下载 | False |

---

## 输出路径

```
~/.qlib/qlib_data/cn_data/
├── instruments/
│   └── csi300.txt           # 股票列表
├── csv/
│   └── csi300/              # CSV 原始数据
│       ├── SH600000.csv
│       └── ...
└── bin/
    └── csi300/              # Qlib 二进制格式
        ├── SH600000.day
        └── ...
```

---

## 输出字段

| 字段 | 类型 | 说明 |
|------|------|------|
| $open | float | 开盘价 |
| $high | float | 最高价 |
| $low | float | 最低价 |
| $close | float | 收盘价 |
| $volume | float | 成交量 |
| $amount | float | 成交额 |
| $vwap | float | 成交量加权平均价 |

---

## Label 定义

```python
# 收益率计算
label = Ref($close, -N) / Ref($close, -1) - 1

# N 默认值: 1 (次日收益)
# 可选: 5 (5日收益), 10 (10日收益)
```

| 标签 | 说明 | 信噪比 |
|------|------|--------|
| label_1 | 次日收益率 | 低 |
| label_5 | 5日收益率 | 中 |
| label_10 | 10日收益率 | 高 |

---

## 注意事项

### 1. 首次运行

首次运行需要下载完整历史数据（约 2400+ 交易日），建议：
- 使用 `--start 2020-01-01` 先行测试
- 确保网络稳定

### 2. 数据更新频率

建议每日收盘后更新一次数据：
```bash
# 设置定时任务
0 18 * * 1-5 python -m cli.data update --pool csi300
```

### 3. 存储空间

完整 CSI300 数据约占用：
- CSV 格式: ~500 MB
- Bin 格式: ~300 MB

### 4. 交易日历

系统自动使用 A 股交易日历，过滤非交易日数据。

---

## 相关文档

- [概览](./overview.md) - Pipeline 完整流程
- [02-因子生成](./02-factors.md) - 因子体系
- [因子优化指南](../factor_optimization.md) - 因子评估详情
