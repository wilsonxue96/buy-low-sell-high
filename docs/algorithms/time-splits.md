# 时间切分 (Time Splits)

> 当前版本: v4.1 | 模块: `trading_system.config`

---

## 概览

系统采用固定时间切分策略，将数据划分为三个不重叠的时间段：

| 阶段 | 时间范围 | 时长 | 用途 |
|------|---------|------|------|
| **Train** | 2016-01-04 ~ 2022-12-30 | ~7 年 | 模型参数学习 |
| **Valid** | 2023-01-03 ~ 2024-12-31 | ~2 年 | 模型选择与调参 |
| **Test** | 2025-01-02 ~ 2026-12-31 | ~2 年 | 最终性能评估 |

---

## 时间配置

### TimeConfig 类

```python
from trading_system.config import time_config

print(time_config.TRAIN_START)  # "2016-01-04"
print(time_config.TRAIN_END)    # "2022-12-30"
print(time_config.VALID_START)   # "2023-01-03"
print(time_config.VALID_END)     # "2024-12-31"
print(time_config.TEST_START)    # "2025-01-02"
print(time_config.TEST_END)      # "2026-12-31"
```

### TaskConfig 中的时间参数

```python
from trading_system.config import TaskConfig

task = TaskConfig(
    train_start="2016-06-01",
    train_end="2023-12-29",
    valid_start="2024-01-02",
    valid_end="2024-12-31",
    test_start="2025-01-02",
    test_end="2025-12-31",
)
```

### cross_sectional_config 默认值

```python
from trading_system.config import cross_sectional_config

# 使用默认时间切分
task = cross_sectional_config()

# 默认值:
# train_start="2016-06-01"
# train_end="2023-12-29"
# valid_start="2024-01-02"
# valid_end="2024-12-31"
# test_start="2025-01-02"
# test_end="2025-12-31"
```

---

## 为什么这样切分

### 1. 训练集：2016-2022（~7年）

**选择依据**:

- **数据可用性**: 沪深 300 成分股从 2016 年开始有较完整的高频因子数据
- **市场周期覆盖**: 包含牛市（2014-2015）、熊市（2018）、震荡市（2019-2021）等完整周期
- **样本量充足**: ~280 只股票 × 1700+ 交易日 = ~48 万样本
- **避免未来信息**: 使用历史数据预测未来，符合量化策略基本原则

**潜在问题**:

- 2016 之前的数据质量不稳定
- 部分因子（如 VOL20）在早期缺失较多

### 2. 验证集：2023-2024（~2年）

**选择依据**:

- **独立性**: 与训练集完全独立（无数据泄漏）
- **时间 gap**: 训练集结束于 2022-12-30，验证集从 2023-01-03 开始，中间有周末 gap
- **代表性**: 2023-2024 包含以下市场特征：
  - 2023: 经济复苏预期 + AI 题材炒作
  - 2024: 降息周期 + 地缘风险
- **长度适中**: 1-2 年的验证集足够检测过拟合

**为什么不用更短（如 1 年）?**

- 太短的验证集可能导致选择偏差
- 1 年可能只经历单一市场状态

**为什么不用更长（如 3 年）?**

- 更长的验证集意味着更短的训练集
- 验证集过长可能导致信息泄漏（验证集数据被模型间接学习）

### 3. 测试集：2025-2026（~2年）

**选择依据**:

- **模拟真实部署**: 测试集代表"未来未知数据"
- **避免数据窥探**: 测试集不参与任何模型选择过程
- **评估泛化能力**: 验证集上表现好的模型，测试集上未必好

**更新频率建议**:

```python
# 每年更新一次测试集（滚动窗口）
# 2025-12-31 后，将验证集滚动前移：
# train: 2018-01-01 ~ 2025-12-31
# valid: 2026-01-01 ~ 2027-12-31
# test:  2028-01-01 ~ 2029-12-31
```

---

## 可视化时间线

```
2016-01                    2023-01                    2025-01                    2027-01
   |                          |                          |                          |
   |========== TRAIN ==========|======== VALID ==========|========== TEST ==========|
   |        (~7 years)        |       (~2 years)        |       (~2 years)        |
   |                          |                          |                          |
2022-12-30            2024-12-31            2026-12-31
   |                          |                          |
 [数据截止]              [当前验证期]              [当前测试期]

实际数据范围: 2016-01-04 ~ 2026-03-26（基于最新下载）
```

---

## 切分原则

### 时间序列切分 vs 滚动窗口

| 策略 | 说明 | 适用场景 |
|------|------|---------|
| **固定切分** | Train/Valid/Test 互不重叠 | 快速原型、一次性评估 |
| **滚动窗口** | 每次用最新数据替换旧数据 | 长期运行、策略实盘 |
| **扩展窗口** | 每次增加新数据，不丢弃旧数据 | 数据稀缺场景 |

> 系统当前使用**固定切分**策略，暂不支持滚动/扩展窗口。

### 防止数据泄漏

```mermaid
flowchart LR
    A[特征 F] -->|+1天| B[Label L]
    A -->|+N天| C[Label L+N]

    style A fill:#e1f5fe
    style B fill:#fff3e0
    style C fill:#fff3e0

    subgraph "训练集时间边界"
        D[train_end]
    end

    subgraph "验证集时间边界"
        E[valid_start]
    end

    D -->|无重叠| E
```

**关键原则**:

1. 特征时间 <= Label 时间（禁止使用未来数据）
2. 训练集/验证集/测试集时间严格不重叠
3. 验证集和测试集用于评估，**不参与训练**

---

## 常见问题

### Q: 训练集太短怎么办？

如果历史数据不足 5 年，可以考虑：

```python
# 使用扩展窗口（每次增加数据）
task = TaskConfig(
    train_start="2016-01-04",
    train_end="2020-12-31",  # 缩短
    valid_start="2021-01-04",
    valid_end="2022-12-31",
    test_start="2023-01-03",
    test_end="2024-12-31",
)
```

### Q: 如何处理交易日缺失？

系统使用 Qlib 内置交易日历，自动处理节假日、停牌等因素。

```python
# 查看可用交易日
from qlib.data import D

calendar = D.calendar(start_time="2023-01-01", end_time="2023-12-31")
print(f"2023 年交易日: {len(calendar)} 天")
```

### Q: 数据更新频率？

建议每月更新一次数据，将窗口向前滚动：

```bash
# 每月运行数据下载
python -m cli.data update --end 2026-04-30

# 每年重新训练模型
python -m cli.train cross-sectional --output ./model_v2.pkl
```

---

## resolve_time_config 工具函数

将 TaskConfig 转换为 Qlib 所需的 segments 格式：

```python
from trading_system.config import resolve_time_config, TaskConfig

task = TaskConfig(
    train_start="2016-06-01",
    train_end="2023-12-29",
    valid_start="2024-01-02",
    valid_end="2024-12-31",
    test_start="2025-01-02",
    test_end="2025-12-31",
)

segments = resolve_time_config(task)
# {
#     'train': ('2016-06-01', '2023-12-29'),
#     'valid': ('2024-01-02', '2024-12-31'),
#     'test':  ('2025-01-02', '2025-12-31'),
# }
```
