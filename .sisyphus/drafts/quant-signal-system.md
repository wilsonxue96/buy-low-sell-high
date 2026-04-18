# Draft: A 股量化信号输出系统规划

## 需求理解 (从 task.md)

### 核心目标
- 构建本地化 Python 系统，使用 AkShare 获取 A 股数据
- 转换为 Qlib 兼容格式，使用 Alpha158 因子库 + LightGBM 模型
- 输出下一个交易日的选股预测信号（Top 50）

### 技术栈
- Python 3.8-3.10
- AkShare (数据源)
- Qlib (量化框架)
- LightGBM (模型)
- pandas, numpy, scikit-learn

### 四个阶段
1. **Phase 1**: 环境配置（conda 环境 + 依赖安装 + 验证脚本）
2. **Phase 2**: 数据管道（AkShare -> Qlib 二进制格式）
3. **Phase 3**: 模型训练（Alpha158 特征 + LightGBM）
4. **Phase 4**: 信号预测输出

### 关键约束
- Win 系统，使用 conda 环境
- 增量开发：每个 Phase 完成后需确认再进行下一个
- 沪深 300 成分股作为股票池
- 5 年历史日线数据
- 防止 AkShare 限流（time.sleep）

## 用户偏好确认
- **Conda 环境**：我来帮你创建
- **数据路径**：项目目录下新建 data/ 文件夹
- **输出格式**：CSV (默认)

## 待澄清问题