# 因子存储 (Factor Store)

> 当前版本: v4.1 | 模块: `trading_system.factor_store`

---

## 概览

因子存储是因子评估结果的中央缓存，用于保存、加载和比较因子质量评估实验。

```mermaid
flowchart TD
    A[evaluate_factors.py] --> B[save_factor_run]
    B --> C[factor_store/run_20260405_103022/]
    C --> D[metrics.csv]
    C --> E[selected.csv]
    C --> F[dropped.csv]
    C --> G[metadata.json]
    C --> H[factor_list.txt]
    C --> I[factor_store/latest/]
```

---

## 目录结构

```
factor_store/
├── latest/                      # 最新一次评估的完整副本
│   ├── metrics.csv               # 所有因子的 IC/RankIC/IR 指标
│   ├── selected.csv              # 通过筛选的因子列表
│   ├── dropped.csv               # 被筛除的因子列表
│   ├── metadata.json             # 运行参数、时间戳、数据范围
│   └── factor_list.txt           # 纯文本因子名称列表
│
└── run_20260405_103022/          # 时间戳命名的历史运行
    ├── metrics.csv
    ├── selected.csv
    ├── dropped.csv
    ├── metadata.json
    └── factor_list.txt
```

---

## save_factor_run()

保存完整的因子评估运行结果。

### 函数签名

```python
def save_factor_run(
    metrics_df: pd.DataFrame,
    *,
    selected_df: pd.DataFrame = None,
    dropped_df: pd.DataFrame = None,
    metadata: dict = None,
    factor_list: list[str] = None,
) -> Path:
    """
    Save a full factor evaluation run to factor_store/.

    Args:
        metrics_df: Full per-factor metrics DataFrame
            Required columns: factor_name, ic, rank_ic, ic_ir, rank_ic_ir, ...
        selected_df: Factors that passed screening (optional)
        dropped_df: Factors that failed screening (optional)
        metadata: Run metadata dict (market, label_days, etc.)
        factor_list: Plain list of factor names included in the run.
                     Defaults to metrics_df["factor_name"].

    Returns:
        Path: Path to the created run directory.
    """
```

### 参数说明

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `metrics_df` | pd.DataFrame | ✓ | 完整因子指标表 |
| `selected_df` | pd.DataFrame | - | 通过筛选的因子（可选） |
| `dropped_df` | pd.DataFrame | - | 被筛除的因子（可选） |
| `metadata` | dict | - | 元数据字典（可选） |
| `factor_list` | list[str] | - | 因子名称列表（可选） |

### metrics_df 预期列

| 列名 | 类型 | 说明 |
|------|------|------|
| `factor_name` | str | 因子名称 |
| `ic` | float | IC 均值 |
| `ic_std` | float | IC 标准差 |
| `ic_ir` | float | IC 信息比率 |
| `rank_ic` | float | Rank IC 均值 |
| `rank_ic_ir` | float | Rank IC 信息比率 |
| `win_rate` | float | IC > 0 的交易日比例 |
| `ls_sharpe` | float | 多空组合 Sharpe |
| `valid_ratio` | float | 有效样本比例 |

### 使用示例

```python
import pandas as pd
from trading_system.factor_store import save_factor_run

# 假设 evaluate_factors.py 输出了以下数据
metrics_df = pd.DataFrame({
    "factor_name": ["KMID", "KLEN", "ROC5"],
    "ic": [0.012, 0.008, 0.021],
    "ic_ir": [0.08, 0.05, 0.15],
    "rank_ic": [0.015, 0.010, 0.025],
    "rank_ic_ir": [0.10, 0.07, 0.18],
})

selected = metrics_df[metrics_df["rank_ic_ir"] >= 0.1]
dropped = metrics_df[metrics_df["rank_ic_ir"] < 0.1]

run_dir = save_factor_run(
    metrics_df=metrics_df,
    selected_df=selected,
    dropped_df=dropped,
    metadata={
        "market": "csi300",
        "label_days": 5,
        "train_end": "2024-12-31",
        "created_by": "evaluate_factors.py",
    },
)

print(f"Saved to: {run_dir}")
# factor_store/run_20260405_103022/
```

---

## load_latest()

加载最新的因子评估运行。

### 函数签名

```python
def load_latest() -> dict:
    """
    Load the latest factor evaluation run.

    Returns:
        dict with keys:
            - metrics: pd.DataFrame
            - selected: pd.DataFrame or None
            - dropped: pd.DataFrame or None
            - metadata: dict
            - factor_list: list[str]
            - run_dir: str (path to run directory)
    """
```

### 返回值结构

```python
{
    "metrics": DataFrame({
        "factor_name": [...],
        "ic": [...],
        "ic_ir": [...],
        "rank_ic": [...],
        "rank_ic_ir": [...],
        ...
    }),
    "selected": DataFrame or None,
    "dropped": DataFrame or None,
    "metadata": {
        "market": "csi300",
        "label_days": 5,
        "train_end": "2024-12-31",
        "created_at": "2026-04-05T10:30:22",
        "n_factors": 158,
        "n_samples": 158,
    },
    "factor_list": ["KMID", "KLEN", "ROC5", ...],
    "run_dir": "factor_store/run_20260405_103022",
}
```

### 使用示例

```python
from trading_system.factor_store import load_latest

data = load_latest()

# 查看指标
print(data["metrics"].head())

# 查看选中的因子
if data["selected"] is not None:
    print(f"Selected {len(data['selected'])} factors:")
    print(data["selected"])

# 获取因子列表
factor_names = data["factor_list"]
print(f"Total factors: {len(factor_names)}")
```

---

## list_runs()

列出所有因子评估运行。

### 函数签名

```python
def list_runs() -> list[dict]:
    """
    List all factor evaluation runs, newest first.

    Returns:
        list of dicts with keys:
            - dir: str (path)
            - name: str (run directory name)
            - is_latest: bool
            - created_at: str (ISO timestamp)
            - n_factors: int
            - market: str
    """
```

### 使用示例

```python
from trading_system.factor_store import list_runs

runs = list_runs()

for run in runs:
    marker = " ← latest" if run["is_latest"] else ""
    print(f"{run['name']} | {run['created_at']} | "
          f"{run['n_factors']} factors | market={run['market']}{marker}")

# 输出示例:
# run_20260405_103022 | 2026-04-05T10:30:22 | 158 factors | market=csi300 ← latest
# run_20260403_141520 | 2026-04-03T14:15:20 | 158 factors | market=csi300
# run_20260328_091200 | 2026-03-28T09:12:00 | 80 factors | market=csi300
```

---

## 便捷函数

### get_factor_names_from_latest()

获取最新运行中的因子名称列表。

```python
def get_factor_names_from_latest() -> list[str]:
    """
    Get factor names from latest run for downstream training.

    Returns:
        list[str]: Factor names.
    """
```

### get_metrics_from_latest()

获取最新运行中的完整指标 DataFrame。

```python
def get_metrics_from_latest() -> pd.DataFrame:
    """
    Get full metrics from latest run.

    Returns:
        pd.DataFrame: All factor metrics.
    """
```

---

## Pipeline 集成

因子存储在 Pipeline 中自动使用，无需手动调用：

```python
from trading_system.config import cross_sectional_config
from trading_system.pipeline import TrainPipeline

# 训练时自动从 factor_store 加载选定的因子
task = cross_sectional_config(
    factor_source="latest",  # 或 "selected", None
)

pipeline = TrainPipeline(task)
artifact = pipeline.run()

# 训练日志输出:
#   [Pipeline] Loaded 80 factors from factor_store
#   [Pipeline] Training with SELECTED FACTORS: 80
```

### 因子来源配置

| `factor_source` | 行为 |
|-----------------|------|
| `None` / `"latest"` | 从 `factor_store/latest/` 加载 |
| `"selected"` | 加载 selected.csv 中的因子 |
| `"custom"` | 使用 `selected_factors` 参数指定的因子 |

```python
# 使用自定义因子列表
task = cross_sectional_config(
    factor_source="custom",
    selected_factors=["KMID", "KLEN", "ROC5", "ROC10", "MA5"],
)
```

---

## 缓存策略

### "latest" 链接

每次调用 `save_factor_run()` 后，系统自动更新 `factor_store/latest/` 链接：

```python
def _update_latest(run_dir: Path):
    """Point 'latest' to the most recent run (copy-based, Windows-friendly)."""
    if LATEST_LINK.exists():
        shutil.rmtree(LATEST_LINK, ignore_errors=True)
    shutil.copytree(str(run_dir), str(LATEST_LINK))
```

> 使用 **复制** 而非符号链接，确保 Windows 兼容性。

### 加载逻辑

```python
def load_latest() -> dict:
    if not LATEST_LINK.exists():
        # 回退：查找最近的 run_* 目录
        runs = sorted(FACTOR_STORE.glob("run_*"))
        if not runs:
            raise FileNotFoundError("No factor runs found")
        return load_run(runs[-1])
    return load_run(LATEST_LINK)
```

---

## 使用场景

### 1. 因子筛选流水线

```python
from trading_system.factor_store import save_factor_run, load_latest

# Step 1: 运行因子评估
# python evaluate_factors.py

# Step 2: 查看结果
data = load_latest()
selected = data["selected"]
print(f"通过筛选: {len(selected)} / {len(data['metrics'])}")

# Step 3: 使用筛选后的因子训练
from trading_system.config import cross_sectional_config
task = cross_sectional_config(
    factor_source="latest",
)
```

### 2. 对比不同评估参数

```python
from trading_system.factor_store import list_runs

runs = list_runs()
for run in runs:
    if run["n_factors"] == 158:
        print(f"All factors run: {run['created_at']}")
    elif run["n_factors"] < 158:
        print(f"Filtered run: {run['created_at']}, {run['n_factors']} factors")
```

### 3. 在训练中使用

```python
from trading_system.factor_store import get_factor_names_from_latest
from trading_system.config import cross_sectional_config

factor_names = get_factor_names_from_latest()
print(f"Using {len(factor_names)} factors")

task = cross_sectional_config(
    selected_factors=factor_names,
)
```
