# 每日评分与选股

```bash
python -m cli.t3 score --date YYYY-MM-DD --output runtime/t3/scores.csv
python -m cli.t3 plan --date YYYY-MM-DD --scores runtime/t3/scores.csv \
  --output runtime/t3/plan.json
```

完整场景与输入约束见 [T3 操作手册](t3.md)。旧 `python -m cli.predict` 只用于复查旧研究模型；它不产出 T3 排名或交易计划。
