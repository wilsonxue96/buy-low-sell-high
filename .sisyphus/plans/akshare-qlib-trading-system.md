# A股量化信号输出系统 (AkShare + Qlib)

## TL;DR

> **Quick Summary**: 在已有 trading conda 环境中补装缺失依赖，编写 4 个 Python 脚本实现"数据下载 → 格式转换 → 模型训练 → 信号输出"闭环。基于 AkShare 获取沪深300日线数据，Qlib Alpha158 特征库 + LightGBM 模型，输出 Top-50 选股信号。
>
> **Deliverables**:
> - `check_env.py` — 环境验证脚本
> - `data_pipeline.py` — AkShare 下载 + Qlib 格式转换
> - `train_model.py` — Alpha158 + LightGBM 训练
> - `generate_signals.py` — 预测信号输出
> - `signals_output.csv` — 最终选股信号文件
>
> **Estimated Effort**: Medium (4 Phases，增量开发)
> **Parallel Execution**: NO — 用户要求逐 Phase 确认后推进
> **Critical Path**: 环境 → 数据 → 训练 → 信号

---

## Context

### Original Request
构建一个完全本地化的 Python 系统（Windows），使用 AkShare 获取中国 A 股免费日线数据，转换为 Qlib 格式，利用 Alpha158 + LightGBM 训练，输出下一个交易日的"选股预测信号"排名。不涉及自动交易和回测可视化。增量开发，每 Phase 完成后确认。

### Interview Summary
**Key Discussions**:
- 用户已有 `trading` conda 环境 (Python 3.10.18, pandas 2.3.3, akshare 1.17.63)，需补装 qlib/lightgbm/scikit-learn
- CUDA 12.6 已装（可选 GPU），Windows 平台需注意 Qlib C++ 编译兼容性
- 严格增量开发：Phase 1 完成确认 → Phase 2 → Phase 3 → Phase 4

**Research Findings**:
- AkShare API: `index_stock_cons(symbol="000300")` 获取沪深300成分股；`stock_zh_a_hist()` 获取日线数据（列名中文需转换）
- Qlib dump_bin: 每只股票一个 CSV，文件名=股票代码（SH600000.csv），列=date/symbol/open/close/high/low/volume
- Qlib Windows: 用 `pip install pyqlib`（预编译 wheel），num_threads 设 4-8
- 已知坑: numpy 版本兼容、dump_bin 内存需求、日期格式需 YYYY-MM-DD

---

## Work Objectives

### Core Objective
完成 4 个 Phase 的完整闭环：环境验证 → 数据管道 → 模型训练 → 信号输出

### Concrete Deliverables
1. `check_env.py` — 导入验证
2. `data_pipeline.py` — 完整数据管道（下载+清洗+转换）
3. `train_model.py` — 模型训练脚本
4. `generate_signals.py` — 信号生成脚本
5. `~/.qlib/qlib_data/cn_data/` — Qlib 二进制数据目录
6. `model.pkl` — 训练好的模型文件
7. `signals_output.csv` — Top-50 选股信号

### Definition of Done
- [ ] `check_env.py` 运行无报错，打印所有库版本
- [ ] `data_pipeline.py` 完成后 `~/.qlib/qlib_data/cn_data/` 目录存在且包含 calendars/instruments/features
- [ ] `train_model.py` 完成后生成 `model.pkl`，IC 指标可查
- [ ] `generate_signals.py` 输出 `signals_output.csv`，包含 50 行数据（股票代码+预测分数+排名）

### Must Have
- 使用已有 trading conda 环境，不新建
- AkShare 下载含 `time.sleep()` 防限流
- 股票代码格式: `SH600000`/`SZ000001`（大写带后缀）
- Qlib 数据目录: `~/.qlib/qlib_data/cn_data`
- Alpha158 特征库 + LightGBM 模型
- 标签: `Ref($close, -2)/Ref($close, -1) - 1`（未来2天收益率）
- Top-50 信号输出到 CSV

### Must NOT Have (Guardrails)
- 不实现自动交易对接
- 不实现回测可视化页面
- 不新建 conda 环境（复用现有 trading 环境）
- 不使用 AkShare 以外的数据源
- 不引入 Web 框架或数据库

---

## Verification Strategy

> **ZERO HUMAN INTERVENTION** — 所有验证均通过运行脚本完成。

### Test Decision
- **Infrastructure exists**: NO (无测试框架)
- **Automated tests**: None (通过脚本直接运行验证)
- **Agent-Executed QA**: 每个 Phase 通过运行对应脚本验证输出

### QA Policy
- Phase 1: 运行 `check_env.py`，检查输出无报错
- Phase 2: 运行 `data_pipeline.py`，检查 Qlib 数据目录结构
- Phase 3: 运行 `train_model.py`，检查 model.pkl 生成
- Phase 4: 运行 `generate_signals.py`，检查 signals_output.csv 内容

---

## Execution Strategy

### Sequential Execution (用户要求增量开发)

```
Phase 1 (环境准备):
├── Task 1: 安装缺失依赖 (qlib, lightgbm, scikit-learn)
└── Task 2: 编写 check_env.py 并验证

Phase 2 (数据管道) — 用户确认 Phase 1 后:
├── Task 3: 编写 data_pipeline.py - CSI300 成分股获取 + 日线下载
├── Task 4: 编写 data_pipeline.py - 数据清洗与 Qlib CSV 转换
└── Task 5: 运行 dump_bin 生成 Qlib 二进制数据

Phase 3 (模型训练) — 用户确认 Phase 2 后:
├── Task 6: 编写 train_model.py - Qlib 初始化 + Alpha158 数据集配置
└── Task 7: 编写 train_model.py - LGBModel 训练 + 模型保存

Phase 4 (信号输出) — 用户确认 Phase 3 后:
└── Task 8: 编写 generate_signals.py - 加载模型、预测、输出 Top-50 CSV
```

---

## TODOs

---

- [ ] 1. 安装缺失依赖到 trading conda 环境

  **What to do**:
  - 在 `C:\Users\Wilson\.conda\envs\trading` 环境中安装: `pyqlib`, `lightgbm`, `scikit-learn`
  - 优先使用 `pip install pyqlib`（预编译 wheel，避免 Windows C++ 编译问题）
  - 如果 pyqlib 安装失败，尝试 `pip install pyqlib --no-cache-dir` 或 conda-forge
  - 验证安装: 分别 import 检查版本号

  **Must NOT do**:
  - 不新建 conda 环境
  - 不修改已有 pandas/numpy 版本（除非与 qlib 冲突才处理）

  **Recommended Agent Profile**:
  - **Category**: `quick`
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: NO
  - **Sequential**: Phase 1 先行任务
  - **Blocks**: Task 2
  - **Blocked By**: None

  **References**:
  - Qlib PyPI: `https://pypi.org/project/pyqlib/` — 最新版本和安装说明
  - LightGBM PyPI: `https://pypi.org/project/lightgbm/`
  - 用户环境: `C:\Users\Wilson\.conda\envs\trading` (Python 3.10.18)
  - 已知问题: Qlib Windows 安装可能需 numpy<=1.23.5（旧版本），最新版 0.9.7+ 支持 Python 3.8-3.12

  **Acceptance Criteria**:
  - [ ] pip install 命令执行成功（无 ERROR）
  - [ ] python -c "import qlib; print(qlib.__version__)" 输出版本号
  - [ ] python -c "import lightgbm; print(lightgbm.__version__)" 输出版本号
  - [ ] python -c "import sklearn; print(sklearn.__version__)" 输出版本号

  **QA Scenarios**:

  ```
  Scenario: 验证所有依赖包可导入
    Tool: Bash
    Preconditions: trading conda 环境已激活
    Steps:
      1. 运行: C:\Users\Wilson\.conda\envs\trading\python.exe -c "import qlib, lightgbm, sklearn, pandas, akshare; print('ALL OK')"
    Expected Result: 输出 "ALL OK" 无报错
    Failure Indicators: ModuleNotFoundError 或 ImportError
    Evidence: .sisyphus/evidence/task-1-dep-check.txt

  Scenario: 验证 qlib 版本兼容
    Tool: Bash
    Preconditions: qlib 已安装
    Steps:
      1. 运行: C:\Users\Wilson\.conda\envs\trading\python.exe -c "import qlib; assert qlib.__version__ >= '0.9', f'Qlib too old: {qlib.__version__}'; print(f'Qlib {qlib.__version__} OK')"
    Expected Result: 输出 "Qlib X.X.X OK"
    Failure Indicators: AssertionError 或旧版本
    Evidence: .sisyphus/evidence/task-1-qlib-version.txt
  ```

  **Commit**: NO

---

- [ ] 2. 编写 check_env.py 环境验证脚本

  **What to do**:
  - 创建 `check_env.py`，导入所有核心依赖并打印版本号
  - 检查清单: Python 版本、pandas、numpy、akshare、qlib、lightgbm、sklearn
  - 打印 Qlib 默认数据目录路径
  - 可选: 测试 AkShare 网络连通性（获取一只股票数据验证）

  **Must NOT do**:
  - 不下载大量数据（仅验证性请求）
  - 不修改环境配置

  **Recommended Agent Profile**:
  - **Category**: `quick`
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: NO
  - **Sequential**: Phase 1 最后一步
  - **Blocks**: 用户确认进入 Phase 2
  - **Blocked By**: Task 1

  **References**:
  - 已有包版本: pandas 2.3.3, akshare 1.17.63, Python 3.10.18
  - AkShare 测试 API: `ak.stock_zh_a_hist(symbol="000001", period="daily", start_date="20240101", end_date="20240110")`

  **Acceptance Criteria**:
  - [ ] `check_env.py` 文件存在于项目根目录
  - [ ] 运行 `python check_env.py` 输出所有库版本号
  - [ ] 运行无 ImportError 或 ModuleNotFoundError

  **QA Scenarios**:

  ```
  Scenario: 运行 check_env.py 验证环境完整性
    Tool: Bash
    Preconditions: Task 1 完成，trading 环境依赖已装
    Steps:
      1. 运行: C:\Users\Wilson\.conda\envs\trading\python.exe check_env.py
      2. 检查输出包含: Python, pandas, numpy, akshare, qlib, lightgbm, sklearn 的版本号
    Expected Result: 所有库输出版本号，无报错
    Failure Indicators: ImportError, ModuleNotFoundError
    Evidence: .sisyphus/evidence/task-2-check-env.txt
  ```

  **Commit**: YES
  - Message: `feat(env): add check_env.py for dependency verification`
  - Files: `check_env.py`

---

- [ ] 3. 编写 data_pipeline.py — CSI300 成分股获取与日线数据下载

  **What to do**:
  - 创建 `data_pipeline.py`，实现第一阶段：获取沪深300成分股列表 + 下载5年日线数据
  - 使用 `ak.index_stock_cons(symbol="000300")` 获取成分股代码列表
  - 使用 `ak.stock_zh_a_hist(symbol=code, period="daily", start_date="20210101", end_date="20260326", adjust="qfq")` 逐只下载
  - 每只股票下载后 `time.sleep(random.uniform(0.5, 1.5))` 防限流
  - 下载失败重试机制：最多重试3次，失败后记录日志继续
  - 原始数据保存到 `./raw_stock_data/` 目录（每只股票一个 CSV）

  **Must NOT do**:
  - 不进行数据格式转换（那是 Task 4 的事）
  - 不修改 AkShare 默认列名
  - 不跳过 rate limiting

  **Recommended Agent Profile**:
  - **Category**: `unspecified-high` (涉及网络请求、大量数据下载、异常处理)
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: NO
  - **Sequential**: Phase 2 第一步
  - **Blocks**: Task 4
  - **Blocked By**: 用户确认 Phase 1 完成

  **References**:
  - AkShare `index_stock_cons`: 获取指数成分股，参数 `symbol="000300"` 返回 DataFrame，列: 品种代码, 品种名称, 纳入日期
  - AkShare `stock_zh_a_hist`: 获取个股日线，参数 `symbol`（6位代码）、`period="daily"`、`start_date/end_date`（YYYYMMDD格式）、`adjust="qfq"`（前复权）
  - 返回列: 日期,开盘,收盘,最高,最低,成交量,成交额,振幅,涨跌幅,涨跌额,换手率
  - Rate limiting 模式: `time.sleep(random.uniform(0.5, 1.5))` + 错误时 `time.sleep(5)`

  **Acceptance Criteria**:
  - [ ] `raw_stock_data/` 目录下有约 300 个 CSV 文件
  - [ ] 每个 CSV 文件包含: 日期,开盘,收盘,最高,最低,成交量 等列
  - [ ] 脚本运行过程中有进度打印（如 `[50/300] 000001: 1200 rows`）

  **QA Scenarios**:

  ```
  Scenario: 运行 data_pipeline 下载阶段验证
    Tool: Bash
    Preconditions: trading 环境已激活，网络连通
    Steps:
      1. 运行: C:\Users\Wilson\.conda\envs\trading\python.exe data_pipeline.py --download-only
      2. 检查 ./raw_stock_data/ 目录是否存在
      3. 检查文件数量是否接近 300
      4. 抽查一个文件: 读取 SH600519.csv 检查列名和行数
    Expected Result: 目录存在，约 300 文件，每个文件包含日期/开盘/收盘/最高/最低/成交量列
    Failure Indicators: 文件缺失、列名错误、网络超时
    Evidence: .sisyphus/evidence/task-3-download.txt

  Scenario: 验证单只股票数据完整性
    Tool: Bash
    Preconditions: 下载完成
    Steps:
      1. 运行: C:\Users\Wilson\.conda\envs\trading\python.exe -c "import pandas as pd; df=pd.read_csv('./raw_stock_data/600519.csv'); print(df.columns.tolist()); print(f'Rows: {len(df)}'); print(df.head(3))"
    Expected Result: 列名包含 日期/开盘/收盘/最高/最低/成交量，行数 > 1000
    Failure Indicators: 列名缺失或行数过少
    Evidence: .sisyphus/evidence/task-3-single-stock.txt
  ```

  **Commit**: YES (与 Task 4 合并提交)
  - Message: `feat(data): add AkShare data download pipeline for CSI300`

---

- [ ] 4. 编写 data_pipeline.py — 数据清洗与 Qlib CSV 格式转换

  **What to do**:
  - 在 `data_pipeline.py` 中添加数据清洗与格式转换功能
  - 列名映射: 日期→date, 开盘→open, 收盘→close, 最高→high, 最低→low, 成交量→volume
  - 股票代码格式化: 6开头→SH600000, 其他→SZ000001
  - 日期格式化: 转为 YYYY-MM-DD
  - 处理缺失值: 删除全空行，其余用前值填充 (ffill)
  - 处理停牌: 保留停牌期间的行但成交量填 0
  - 输出到 `./qlib_csv_data/` 目录，文件名如 `SH600000.csv`
  - CSV 列顺序: date, open, close, high, low, volume, symbol

  **Must NOT do**:
  - 不修改价格数据（只做格式转换）
  - 不删除停牌日数据（Qlib 需要完整日历）

  **Recommended Agent Profile**:
  - **Category**: `unspecified-high`
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: NO
  - **Sequential**: Phase 2 第二步
  - **Blocks**: Task 5
  - **Blocked By**: Task 3

  **References**:
  - AkShare 返回列名: 日期,开盘,收盘,最高,最低,成交量,成交额,振幅,涨跌幅,涨跌额,换手率
  - Qlib CSV 格式: date(YYYY-MM-DD), symbol(SH600000), open, close, high, low, volume
  - 股票代码判断规则: 6开头=上海(SH), 0/3开头=深圳(SZ)
  - Qlib dump_bin 期望: 每只股票一个 CSV 文件，文件名=symbol

  **Acceptance Criteria**:
  - [ ] `qlib_csv_data/` 目录下有约 300 个 CSV 文件
  - [ ] 文件名格式: `SH600519.csv` / `SZ000001.csv`
  - [ ] CSV 列名: date, open, close, high, low, volume, symbol
  - [ ] 日期格式: YYYY-MM-DD
  - [ ] 无全空行，缺失值已处理

  **QA Scenarios**:

  ```
  Scenario: 验证 Qlib CSV 格式正确性
    Tool: Bash
    Preconditions: raw_stock_data/ 已下载
    Steps:
      1. 运行 data_pipeline.py 的转换阶段
      2. 检查 qlib_csv_data/ 目录文件数
      3. 读取 SH600519.csv 验证列名和格式
      4. 检查 date 列格式是否为 YYYY-MM-DD
    Expected Result: 约 300 文件，列名正确，日期格式正确
    Failure Indicators: 文件名无 SH/SZ 前缀，列名中文未转换
    Evidence: .sisyphus/evidence/task-4-qlib-csv.txt

  Scenario: 验证缺失值处理
    Tool: Bash
    Preconditions: 转换完成
    Steps:
      1. 运行: C:\Users\Wilson\.conda\envs\trading\python.exe -c "import pandas as pd, os; f=[f for f in os.listdir('./qlib_csv_data') if f.endswith('.csv')][:5]; [print(f, pd.read_csv(f'./qlib_csv_data/{f}').isnull().sum().sum()) for f in f]"
    Expected Result: 每个文件的 NaN 数量为 0 或极少
    Failure Indicators: 大量 NaN 值
    Evidence: .sisyphus/evidence/task-4-null-check.txt
  ```

  **Commit**: YES (与 Task 3 合并)
  - Message: `feat(data): add AkShare data download + Qlib CSV transformation`

---

- [ ] 5. 运行 dump_bin 将 CSV 转换为 Qlib 二进制格式

  **What to do**:
  - 在 `data_pipeline.py` 中添加 dump_bin 调用逻辑
  - 使用 Qlib 内置的 `scripts/dump_bin.py dump_all` 命令
  - 参数: `--data_path ./qlib_csv_data --qlib_dir ~/.qlib/qlib_data/cn_data --freq day --date_field_name date --symbol_field_name symbol --exclude_fields date,symbol --max_workers 4`
  - Windows 路径处理: 使用 `os.path.expanduser("~/.qlib/qlib_data/cn_data")`
  - dump_bin 脚本路径: 需要找到 Qlib 安装目录下的 `scripts/dump_bin.py`
  - 备选方案: 如果 dump_bin 脚本找不到，使用 Python API `qlib.data.installer` 或手动实现二进制转换

  **Must NOT do**:
  - 不修改 dump_bin 脚本本身
  - 不跳过 calendar 生成（dump_bin 默认会生成）

  **Recommended Agent Profile**:
  - **Category**: `unspecified-high` (需要定位 Qlib 安装路径，处理 Windows 路径问题)
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: NO
  - **Sequential**: Phase 2 最后一步
  - **Blocks**: 用户确认进入 Phase 3
  - **Blocked By**: Task 4

  **References**:
  - dump_bin 命令格式: `python scripts/dump_bin.py dump_all --data_path <csv_dir> --qlib_dir <qlib_dir> --freq day --date_field_name date --symbol_field_name symbol --exclude_fields date,symbol --max_workers 4`
  - dump_bin 脚本位置: Qlib 包安装目录下 `scripts/dump_bin.py`，可通过 `python -c "import qlib; print(qlib.__file__)"` 找到包路径
  - 输出目录结构: `~/.qlib/qlib_data/cn_data/` 下包含 calendars/day.txt, instruments/all.txt, features/<symbol>/*.bin
  - Windows 注意: max_workers 设 4（避免内存不足），路径用 expanduser 处理

  **Acceptance Criteria**:
  - [ ] `~/.qlib/qlib_data/cn_data/calendars/day.txt` 文件存在且包含日期列表
  - [ ] `~/.qlib/qlib_data/cn_data/instruments/all.txt` 文件存在
  - [ ] `~/.qlib/qlib_data/cn_data/features/` 目录下有约 300 个子目录
  - [ ] 每个子目录下有 open.day.bin, close.day.bin 等二进制文件

  **QA Scenarios**:

  ```
  Scenario: 验证 Qlib 二进制数据目录结构
    Tool: Bash
    Preconditions: qlib_csv_data/ 已生成
    Steps:
      1. 运行 data_pipeline.py 的 dump_bin 阶段
      2. 检查 ~/.qlib/qlib_data/cn_data/calendars/day.txt 是否存在
      3. 检查 ~/.qlib/qlib_data/cn_data/instruments/all.txt 是否存在
      4. 统计 features/ 下子目录数量
      5. 抽查 features/SH600519/ 下的 bin 文件
    Expected Result: calendars 和 instruments 文件存在，features 约 300 个目录
    Failure Indicators: 目录结构不完整，bin 文件缺失
    Evidence: .sisyphus/evidence/task-5-dump-bin.txt

  Scenario: 验证 Qlib 可加载数据
    Tool: Bash
    Preconditions: dump_bin 完成
    Steps:
      1. 运行: C:\Users\Wilson\.conda\envs\trading\python.exe -c "import qlib; qlib.init(provider_uri=r'C:\Users\Wilson\.qlib\qlib_data\cn_data', region='cn'); from qlib.data import D; df=D.features(['SH600519'],['$close'], start_time='2024-01-01', end_time='2024-01-10'); print(df)"
    Expected Result: 输出包含 SH600519 的收盘价 DataFrame
    Failure Indicators: Qlib 初始化失败或数据为空
    Evidence: .sisyphus/evidence/task-5-qlib-load.txt
  ```

  **Commit**: YES
  - Message: `feat(data): convert CSV to Qlib binary format via dump_bin`

---

- [ ] 6. 编写 train_model.py — Qlib 初始化与 Alpha158 数据集配置

  **What to do**:
  - 创建 `train_model.py`，实现 Qlib 初始化和数据集配置
  - `qlib.init(provider_uri=os.path.expanduser("~/.qlib/qlib_data/cn_data"), region="cn")`
  - 数据集划分: train(2021-01-01 ~ 2023-12-31), valid(2024-01-01 ~ 2024-12-31), test(2025-01-01 ~ 2026-03-26)
  - 使用 `Alpha158` handler（158个特征）
  - 使用 `DatasetH` 组装 handler + segments
  - 打印数据集形状验证

  **Must NOT do**:
  - 不修改 Alpha158 默认特征集
  - 不自定义特征（避免引入 bug）
  - 不在此文件中进行训练（那是 Task 7）

  **Recommended Agent Profile**:
  - **Category**: `unspecified-high`
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: NO
  - **Sequential**: Phase 3 第一步
  - **Blocks**: Task 7
  - **Blocked By**: 用户确认 Phase 2 完成

  **References**:
  - Alpha158 handler: `from qlib.contrib.data.handler import Alpha158`，kwargs 包含 start_time, end_time, fit_start_time, fit_end_time, instruments
  - DatasetH: `from qlib.data.dataset import DatasetH`，handler 参数 + segments dict
  - 数据集 segments 格式: `{"train": ("start", "end"), "valid": ("start", "end"), "test": ("start", "end")}`
  - instruments 参数: `"csi300"` 使用 Qlib 内置的沪深300股票池
  - 默认标签: `LABEL0` = `Ref($close, -2)/Ref($close, -1) - 1`

  **Acceptance Criteria**:
  - [ ] `train_model.py` 中 Qlib 初始化成功
  - [ ] DatasetH 对象创建成功
  - [ ] 打印数据集 shape 信息（如训练集行数、特征数）

  **QA Scenarios**:

  ```
  Scenario: 验证 Qlib 初始化和数据集配置
    Tool: Bash
    Preconditions: Phase 2 完成，Qlib 二进制数据存在
    Steps:
      1. 运行 train_model.py 的初始化和数据集配置部分（不训练）
      2. 检查输出是否包含数据集 shape 信息
    Expected Result: 输出类似 "Train: X rows, 158 features"
    Failure Indicators: Qlib.init() 报错或 DatasetH 创建失败
    Evidence: .sisyphus/evidence/task-6-init.txt
  ```

  **Commit**: YES (与 Task 7 合并)
  - Message: `feat(model): add LightGBM training with Alpha158 features`

---

- [ ] 7. 编写 train_model.py — LightGBM 训练与模型保存

  **What to do**:
  - 在 `train_model.py` 中添加 LGBModel 训练逻辑
  - 模型配置: `LGBModel(loss="mse", learning_rate=0.05, max_depth=8, num_leaves=210, num_threads=4)`
  - 使用 `R.start(experiment_name="csi300_lgbm")` 进行实验追踪
  - `model.fit(dataset)` 训练
  - 训练完成后保存模型到 `model.pkl`（使用 pickle 或 Qlib recorder）
  - 打印训练完成信息和模型保存路径

  **Must NOT do**:
  - 不设置 num_threads > 8（Windows 兼容性）
  - 不跳过模型保存步骤

  **Recommended Agent Profile**:
  - **Category**: `unspecified-high`
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: NO
  - **Sequential**: Phase 3 第二步
  - **Blocks**: 用户确认进入 Phase 4
  - **Blocked By**: Task 6

  **References**:
  - LGBModel: `from qlib.contrib.model.gbdt import LGBModel`
  - 参数: loss="mse", colsample_bytree=0.8879, learning_rate=0.2, subsample=0.8789, lambda_l1=205.6999, lambda_l2=580.9768, max_depth=8, num_leaves=210, num_threads=4
  - 实验追踪: `from qlib.workflow import R; with R.start(experiment_name="csi300_lgbm"):`
  - 模型保存: `recorder = R.get_recorder(); pickle.dump(model, open("model.pkl", "wb"))` 或使用 recorder.save_object
  - 预测: `pred_score = model.predict(dataset)` 返回 MultiIndex Series (datetime, instrument)

  **Acceptance Criteria**:
  - [ ] 训练过程无报错（可能耗时较长，需等待）
  - [ ] `model.pkl` 文件生成
  - [ ] 打印训练完成信息

  **QA Scenarios**:

  ```
  Scenario: 验证模型训练和保存
    Tool: Bash
    Preconditions: Task 6 完成，数据集配置正确
    Steps:
      1. 运行完整 train_model.py（训练可能需要数分钟到数十分钟）
      2. 检查 model.pkl 是否生成
      3. 验证 model.pkl 可加载
    Expected Result: model.pkl 存在且大小 > 0，可被 pickle 加载
    Failure Indicators: 训练报错、内存溢出、model.pkl 未生成
    Evidence: .sisyphus/evidence/task-7-train.txt

  Scenario: 验证模型可进行预测
    Tool: Bash
    Preconditions: model.pkl 已生成
    Steps:
      1. 运行: C:\Users\Wilson\.conda\envs\trading\python.exe -c "import pickle; model=pickle.load(open('model.pkl','rb')); print(type(model)); print('Model loaded OK')"
    Expected Result: 输出模型类型，无报错
    Failure Indicators: pickle 加载失败
    Evidence: .sisyphus/evidence/task-7-model-load.txt
  ```

  **Commit**: YES (与 Task 6 合并)
  - Message: `feat(model): add LightGBM training with Alpha158 features`

---

- [ ] 8. 编写 generate_signals.py — 预测信号输出

  **What to do**:
  - 创建 `generate_signals.py`，加载训练好的模型并输出信号
  - 重新初始化 Qlib（与训练时相同的 provider_uri）
  - 重新创建与训练时相同配置的 DatasetH（必须匹配，否则预测会失败）
  - 加载 model.pkl
  - `pred_score = model.predict(dataset)` 获取预测分数
  - 提取最新交易日的分数（`pred_score.xs(latest_date, level='datetime')`）
  - 按分数降序排序，取 Top 50
  - 输出到 `signals_output.csv`，包含列: instrument, score, rank
  - 打印 Top 10 预览

  **Must NOT do**:
  - 不修改模型或重新训练
  - 不修改数据集配置（必须与训练时一致）
  - 不输出超过 50 只股票

  **Recommended Agent Profile**:
  - **Category**: `unspecified-high`
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: NO
  - **Sequential**: Phase 4 唯一任务
  - **Blocks**: 最终验证
  - **Blocked By**: 用户确认 Phase 3 完成

  **References**:
  - 模型加载: `pickle.load(open("model.pkl", "rb"))`
  - 预测: `pred_score = model.predict(dataset)` — 返回 pd.Series，MultiIndex: (datetime, instrument)
  - 取最新日期: `latest_date = pred_score.index.get_level_values('datetime').max()`
  - 取 Top N: `top_n = pred_score.xs(latest_date, level='datetime').nlargest(50)`
  - 输出 CSV: pd.DataFrame with columns [instrument, score, rank]

  **Acceptance Criteria**:
  - [ ] `signals_output.csv` 存在且包含 50 行数据
  - [ ] CSV 包含 instrument, score, rank 三列
  - [ ] score 列按降序排列
  - [ ] rank 列从 1 到 50
  - [ ] 终端打印 Top 10 预览

  **QA Scenarios**:

  ```
  Scenario: 验证信号输出文件格式和内容
    Tool: Bash
    Preconditions: model.pkl 已生成，Qlib 数据可用
    Steps:
      1. 运行: C:\Users\Wilson\.conda\envs\trading\python.exe generate_signals.py
      2. 检查 signals_output.csv 是否生成
      3. 读取 CSV 验证: 行数=50, 列名=instrument/score/rank
      4. 验证 score 列降序排列
    Expected Result: CSV 存在，50行，列名正确，score降序
    Failure Indicators: 文件缺失、行数不足、排序错误
    Evidence: .sisyphus/evidence/task-8-signals.txt

  Scenario: 验证预测分数合理性
    Tool: Bash
    Preconditions: signals_output.csv 已生成
    Steps:
      1. 运行: C:\Users\Wilson\.conda\envs\trading\python.exe -c "import pandas as pd; df=pd.read_csv('signals_output.csv'); print(df.head(10)); print(f'Score range: [{df.score.min():.4f}, {df.score.max():.4f}]')"
    Expected Result: 打印 Top 10，分数范围合理（非全0或全NaN）
    Failure Indicators: 全 NaN、全0、或极端异常值
    Evidence: .sisyphus/evidence/task-8-score-range.txt
  ```

  **Commit**: YES
  - Message: `feat(signals): add signal prediction and top-50 output`

---

## Final Verification Wave

- [ ] F1. **端到端验证** — 运行完整流程
  从 `check_env.py` 到 `generate_signals.py`，按顺序运行每个脚本，验证最终 `signals_output.csv` 存在且内容正确。检查所有中间产物（raw_stock_data/, qlib_csv_data/, model.pkl, ~/.qlib/qlib_data/cn_data/）。
  Output: `Env [PASS/FAIL] | Data [PASS/FAIL] | Train [PASS/FAIL] | Signals [50/50 rows] | VERDICT: APPROVE/REJECT`

- [ ] F2. **代码质量检查** — 检查所有脚本
  检查: 无语法错误、异常处理完善（尤其网络请求和文件I/O）、无硬编码路径（使用 os.path）、time.sleep 防限流。
  Output: `Scripts [4/4 valid] | Error handling [COMPLETE] | VERDICT`

---

## Commit Strategy

- **Phase 1**: `feat(env): install dependencies and add check_env.py`
- **Phase 2**: `feat(data): add data pipeline - download, transform, dump_bin`
- **Phase 3**: `feat(model): add Alpha158 + LightGBM training pipeline`
- **Phase 4**: `feat(signals): add signal prediction and top-50 output`

---

## Success Criteria

### Verification Commands
```bash
# Phase 1
C:\Users\Wilson\.conda\envs\trading\python.exe check_env.py
# Expected: All library versions printed, no errors

# Phase 2
C:\Users\Wilson\.conda\envs\trading\python.exe data_pipeline.py
# Expected: raw_stock_data/ and qlib_csv_data/ populated, Qlib binary data generated

# Phase 3
C:\Users\Wilson\.conda\envs\trading\python.exe train_model.py
# Expected: model.pkl generated

# Phase 4
C:\Users\Wilson\.conda\envs\trading\python.exe generate_signals.py
# Expected: signals_output.csv with 50 rows
```

### Final Checklist
- [ ] check_env.py 运行无报错
- [ ] data_pipeline.py 完成数据下载和格式转换
- [ ] Qlib 二进制数据目录结构完整
- [ ] train_model.py 完成训练并生成 model.pkl
- [ ] generate_signals.py 输出 signals_output.csv（50行）
- [ ] 所有脚本使用相对路径或 os.path，无硬编码
