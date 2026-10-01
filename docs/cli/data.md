# data - 历史数据管理接口

当前 T3 每日数据更新使用 `python -m cli.t3 update-data --date YYYY-MM-DD`，同时核对 Qlib 日历、CSI300 收盘指数和当日股票覆盖。下文 `cli.data` 命令保留供研究与数据维护；每日 T3 以 [操作手册](t3.md) 为准。

数据获取、转换和管理工具，支持增量更新、全量下载、格式转换。

## 命令

### 增量更新

增量更新已有数据，自动跳过已下载的数据：

```bash
python -m cli.data update --pool csi300
```

### 全量下载

从头下载全部历史数据：

```bash
python -m cli.data full --pool csi300
```

### 仅下载

仅下载原始数据，不进行转换：

```bash
python -m cli.data download --pool csi300
```

### 格式转换

将原始数据转换为 Qlib CSV 格式：

```bash
python -m cli.data transform
```

### 二进制转换

将 CSV 数据转换为 Qlib 二进制格式：

```bash
python -m cli.data dump
```

## 参数

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--pool` | 股票池，支持 csi300/etf/逗号分隔的代码/文件路径 | csi300,etf |
| `--start` | 开始日期（yyyymmdd） | 20160101 |
| `--end` | 结束日期（yyyymmdd），默认当天 | 今日 |
| `--raw-dir` | 原始数据目录 | ./data/raw |
| `--csv-dir` | CSV 输出目录 | ./data/csv_dir |
| `--qlib-dir` | Qlib 二进制目录 | ./data/qlib_dir |
| `--skip-binary` | 跳过二进制转换 | False |

## 子命令说明

### update（增量更新）

适用于日常数据更新，自动检测已有数据并只下载新增部分：

```bash
python -m cli.data update --pool csi300 --start 20260401 --end 20260418
```

### full（全量下载）

用于首次数据获取或重新获取全部历史数据：

```bash
python -m cli.data full --pool csi300 --start 20160101
```

### download（仅下载）

获取原始 CSV 文件，不进行任何转换：

```bash
python -m cli.data download --pool csi300
```

### transform（CSV 转换）

将原始数据转换为 Qlib 要求的 CSV 格式：

```bash
python -m cli.data transform --raw-dir ./data/raw --csv-dir ./data/csv_dir
```

### dump（二进制转换）

将 CSV 数据转换为二进制格式，生成 .bin 文件：

```bash
python -m cli.data dump --csv-dir ./data/csv_dir --qlib-dir ./data/qlib_dir
```

## 输出示例

### update

```
============================================================
        Incremental Data Update
============================================================

  Stock pool: csi300
  Start date: 20260401
  End date: 20260418
  Raw dir: ./data/raw
  CSV dir: ./data/csv_dir
  Qlib dir: ./data/qlib_dir

  Downloaded: 20260415, 20260416, 20260417, 20260418
  Transformed: 4 files
  Binary conversion successful
```

### full

```
============================================================
        Full Data Download
============================================================

  Stock pool: csi300
  Start date: 20160101
  End date: 20260418
  Raw dir: ./data/raw
  ...

  Downloading historical data...
  Progress: [███████░░░░] 70%
  ...
  Binary conversion successful
```

## 数据流程

```
download → transform → dump → Qlib binary files
   |           |          |
原始数据    CSV格式    二进制格式
```

## 股票池格式

`--pool` 参数支持多种格式：

| 格式 | 示例 |
|------|------|
| 单个代码 | `--pool csi300` |
| 逗号分隔 | `--pool csi300,etf` |
| 文件路径 | `--pool ./pools/my_pool.txt` |

文件格式（每行一个股票代码）：

```
600519
000858
300750
```

## 常见问题

**数据目录已存在**

update 命令会自动跳过已有文件，如需强制重下使用 full。

**二进制转换失败**

先跳过二进制转换，检查 CSV 文件：

```bash
python -m cli.data transform
# 检查 CSV 文件
python -m cli.data dump --skip-binary
```
