# 测试指南 (v4.0)

## 运行所有测试

```bash
pytest tests/ -v
```

## 测试分层

### Unit Tests

```bash
pytest tests/unit/ -v
```

覆盖:
- `test_config.py` — TaskConfig, cross_sectional_config 工厂函数
- `test_eval_registry.py` — 评估函数注册/调用
- `test_model_artifact.py` — artifact save/load, backward compat

### CLI Tests

```bash
pytest tests/cli/ -v
```

覆盖:
- `test_cli_help.py` — --help 正常输出

### Regression Tests

```bash
pytest tests/regression/ -v
```

覆盖:
- `test_legacy_compat.py` — 旧模型文件加载 (bare pickle)

## Smoke Test

```bash
# 验证最小链路
python -m cli.env
python -m cli.train cross-sectional --output ./test_model.pkl
python -m cli.predict rank --model ./test_model.pkl --top 5
```
