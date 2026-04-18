# Pipeline v3.0 升级报告

**日期**: 2026-04-08  
**项目**: A-share LGBM 因子策略升级

---

## 一、功能升级清单

### 1. 新增配置选项 (`config.py`)

| 选项 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `factor_source` | str | None | 因子来源: latest, selected, custom |
| `preprocess` | bool | False | 启用预处理 |
| `winsorize` | bool | True | Winsorize 异常值裁剪 |
| `zscore` | bool | True | Z-score 标准化 |
| `neutralize_market_cap` | bool | True | 市值中性化 |
| `neutralize_industry` | bool | True | 行业中性化 |
| `objective` | str | "regression" | LGBM 目标: regression, lambdarank, rank_xendcg |
| `rank_bins` | int | 5 | 排序标签分箱数 |

### 2. 新增模块

#### `trading_system/models/ranker.py`
- `RankLGBModel`: 支持 lambdarank 和 rank_xendcg 排序目标
- 内部使用 LightGBM 的 `lambdarank` 和 `rank_xendcg` objectives
- 支持 NDCG@5/10/20 评估

#### `trading_system/factors/state.py`
- `MarketStateClassifier`: 市场状态分类器
  - Trend: up / down / sideways (基于20日收益)
  - Volatility: high_vol / low_vol (基于60%分位)
  - Turnover: high_turnover / low_turnover
- `StateFlipper`: 状态依赖因子翻转

#### `trading_system/factors/dedup.py`
- `IncrementalDedup`: 两阶段去重
  - Stage 1: 相关性去重 (corr > threshold)
  - Stage 2: 增量贡献筛选 (ΔRankIC_IR > threshold)

### 3. CLI 参数 (`cli/pipeline.py`)

```bash
# 因子源选择
--factor-source {latest,selected,custom,None}
--factors FACTORS [FACTORS ...]

# 预处理选项
--preprocess
--no-winsorize
--no-zscore
--no-neutralize-size
--no-neutralize-industry

# 排序目标
--objective {regression,lambdarank,rank_xendcg}
--rank-bins RANK_BINS
```

---

## 二、修复的问题

### 1. eval_metric 属性访问 (`pipeline.py`)
**问题**: `EvalMetric` 枚举在某些情况下 `.value` 属性访问失败  
**修复**: 添加类型检查
```python
eval_metric=(
    self.task.eval_metric.value 
    if hasattr(self.task.eval_metric, 'value') 
    else str(self.task.eval_metric)
),
```

### 2. NDCG 计算错误 (`pipeline.py`)
**问题**: NDCG 计算使用原始收益值，导致结果为 0  
**修复**: 改用百分位排名作为相关性分数
```python
# 转换收益为相关性分数 (0-1)
relevance = rankdata(l_day) / len(l_day)
# DCG/IDCG 计算基于排名相关性
```

### 3. 函数调用方式 (`pipeline.py`)
**问题**: `_compute_ndcg` 和 `_compute_long_short_spread` 被错误调用为实例方法  
**修复**: 改为模块级函数调用

---

## 三、性能对比

### Alpha158 vs CustomFactors (LGBM)

| 指标 | Alpha158 | CustomFactors | 提升 |
|------|----------|---------------|------|
| 因子数量 | 158 | 102 | -35% |
| **IC** | 0.0173 | 0.0485 | **+180%** |
| **Rank IC** | 0.0089 | 0.0318 | **+257%** |
| **MSE** | 0.000675 | 0.000667 | -1.2% |

**结论**: CustomFactors 在所有指标上全面胜出

### LambdaRank 模型结果

```
  Ranking Model Results:
    IC: 0.0050, IC_IR: 0.0256
    RankIC: -0.0144, RankIC_IR: -0.0745
    NDCG@10: 0.4703
    Long-Short Spread: 7.30%
```

---

## 四、已知限制

1. **特征过滤**: Qlib Alpha158 不支持 `fields_group` 参数，实际训练仍使用 158 特征
2. **预处理**: 当前仅日志输出，实际预处理需集成到数据加载流程
3. **部分模型失败**: DoubleEnsemble、Linear、MLP 有已知问题

---

## 五、使用示例

```bash
# 使用选中因子 + LambdaRank 排序目标 + 预处理
python -m cli.pipeline train \
  --factor-source selected \
  --objective lambdarank \
  --rank-bins 5 \
  --preprocess \
  --eval rank_ic

# 使用自定义因子列表
python -m cli.pipeline train \
  --factor-source custom \
  --factors MOM5 ROC5 VOL5 \
  --objective rank_xendcg
```

---

## 六、文件变更清单

### 修改的文件
- `trading_system/config.py` - 新增配置选项
- `trading_system/pipeline.py` - 修复 bug，添加排序模型支持
- `trading_system/qlib_setup.py` - 移除不支持的参数
- `trading_system/factors/dedup.py` - 新增 IncrementalDedup
- `cli/pipeline.py` - 新增 CLI 参数

### 新增的文件
- `trading_system/models/ranker.py` - 排序模型
- `trading_system/models/__init__.py` - 模型导出
- `trading_system/factors/state.py` - 状态依赖翻转
- `docs/pipeline_v3_README.md` - 文档

---

*报告生成时间: 2026-04-08*