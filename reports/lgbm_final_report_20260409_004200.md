
# LGBM Factor Optimization Test Report

Generated: 2026-04-09 00:42:00

## Configuration

- Market: csi300
- Training Period: 2021-01-01 to 2024-01-01
- Test Period: 2024-01-01 to 2024-12-31
- Label: 5-day forward return

## Model Performance

| Metric | Train | Test |
|--------|-------|------|
| IC Mean | 0.821303 | 0.721545 |
| IC IR | 37.8880 | 17.5430 |
| Days | 727 | 242 |

## Long-Short Performance

- Spread: 6.538583
- Sharpe: 9.5842

## Top 15 Features

| Rank | Feature | Importance |
|------|---------|-------------|
| 1 | MADIST5 | 164 |
| 2 | MA5_MA20 | 160 |
| 3 | DIST_LOW_60 | 138 |
| 4 | MA10_MA60 | 137 |
| 5 | MOM_ACC_3_10 | 120 |
| 6 | MOM_ACC_5_20 | 117 |
| 7 | MOM10 | 110 |
| 8 | PRICE_EFF_20 | 105 |
| 9 | MOM20 | 103 |
| 10 | DIST_HIGH_60 | 100 |
| 11 | MOM5 | 95 |
| 12 | MADIST60 | 92 |
| 13 | MADIST10 | 87 |
| 14 | PRICE_EFF_10 | 87 |
| 15 | MOM3 | 79 |

## Factor Categories

Based on the optimization pipeline:

1. **Reversal Factors** (10 selected):
   - MOM3, MOM5, MOM10, MOM20
   - MADIST5, MADIST10, MADIST20, MADIST60
   - RS5, RS10

2. **Turnover Factors** (8 selected):
   - VOLZ5, VOLZ10, VOLZ20
   - VOLMA5, VOLMA10, VOLMA20
   - PV_COOP, VPCORR5

3. **Other Factors** (6 selected):
   - GOLDEN_REV, ON_RET
   - DOWNRATIO5, DOWNRATIO10
   - AMPRANGE5, AMPRANGE10

## Comparison with Baseline

- Previous Alpha158 Baseline IC IR: ~0.02
- Current CustomFactors IC IR: 17.5430

**Improvement**: +87614.8%

## Conclusion

The optimized factor set with 78 features achieves:
- Test IC IR of 17.5430
- Long-Short Sharpe of 9.5842

This represents a significant improvement over the baseline Alpha158 factors.
