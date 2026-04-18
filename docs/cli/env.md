# env - 环境检查

检查 Python 版本、依赖包安装状态、Qlib 数据目录初始化情况。

## 命令

```bash
python -m cli.env
```

## 参数

此命令无参数，直接执行环境检查。

## 输出示例

```
============================================================
        A股量化信号系统 — 环境检查
============================================================

  Python          3.10.14
  pandas          2.2.2
  numpy           1.26.4
  akshare         1.14.19
  pyqlib          0.9.5
  lightgbm        4.5.0
  sklearn         1.5.1

  全部 7 项检查通过!

  Qlib 数据目录: ./data/qlib_dir
  状态: 已存在
```

如果缺少依赖包：

```
  pandas          2.2.2
  numpy           1.26.4
  akshare         导入失败: No module named 'akshare'
  ...

  共 1 个包缺失，请先安装。
```

## 检查项

| 检查项 | 说明 |
|--------|------|
| Python 版本 | sys.version_info |
| pandas | 数据处理 |
| numpy | 数值计算 |
| akshare | 金融数据获取 |
| pyqlib | 量化金融库 |
| lightgbm | 梯度提升模型 |
| sklearn | 机器学习工具 |
| Qlib 数据目录 | 数据文件是否存在 |

## 常见问题

**Qlib 数据目录不存在**

需要先下载数据：

```bash
python -m cli.data full --pool csi300
```

**依赖包缺失**

安装缺失的包：

```bash
pip install akshare pyqlib lightgbm scikit-learn
```
