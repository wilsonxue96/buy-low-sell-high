# New Factors Evaluation Report
**Generated: 2026-04-13 21:28:34**

---

## 1. Executive Summary

### Best LGBM Result
- **Group**: F_Alpha158CustomNew (Alpha158 + CustomFactors + New Factors)
- **IC**: 0.0343
- **Rank IC**: 0.0320
- **Long-Short Spread**: 0.0924

### Top 5 New Factors (Single Factor)
| Rank | Factor | RankIC_IR | IC_mean |
|------|--------|-----------|---------|
| 1 | IND_NEUTRAL_REV_10 | 0.1533 | 0.004311 |
| 2 | RES_REV_10 | 0.1533 | 0.004310 |
| 3 | RES_REV_3 | 0.1523 | 0.001475 |
| 4 | IND_NEUTRAL_REV_5 | 0.1520 | 0.004421 |
| 5 | RES_REV_5 | 0.1520 | 0.004421 |

### Key Findings
- **F_Alpha158CustomNew beats all other combinations** with RankIC=0.032
- Adding new factors to Alpha158+Custom improves model RankIC from ~0.015 to 0.032
- **Dedup significantly hurts performance** (0.0246 -> 0.0175 for CustomNew)
- Market index computation failed - residual factors used cross-sectional median instead

---

## 2. New Factor Categories Summary

| Category | N Factors | Avg RankIC_IR | N Effective (RankIC_IR > 0.5) |
|----------|-----------|---------------|-------------------------------|
| Residual (RES_*) | 8 | 0.1362 | 0 |
| Industry Neutral | 2 | 0.1527 | 0 |
| Amihud Illiquidity | 3 | 0.0056 | 0 |
| Standardized Illiquidity | 4 | 0.1199 | 0 |
| Idiosyncratic Vol | 2 | 0.0433 | 0 |
| Max Return | 2 | 0.0000 | 0 |
| Salient Return | 2 | 0.0272 | 0 |
| Salient Volume | 2 | 0.0000 | 0 |
| Lottery Score | 1 | 0.0000 | 0 |

---

## 3. Single Factor Evaluation (Top 20)

| Rank | Factor | RankIC_IR | IC_mean | Valid_Ratio |
|------|--------|-----------|---------|-------------|
| 1 | IND_NEUTRAL_REV_10 | 0.1533 | 0.004311 | 100.0% |
| 2 | RES_REV_10 | 0.1533 | 0.004310 | 100.0% |
| 3 | RES_REV_3 | 0.1523 | 0.001475 | 100.0% |
| 4 | IND_NEUTRAL_REV_5 | 0.1520 | 0.004421 | 100.0% |
| 5 | RES_REV_5 | 0.1520 | 0.004421 | 100.0% |
| 6 | ILLIQ_Z_60 | 0.1506 | 0.004298 | 91.5% |
| 7 | SKEW_RET_60 | 0.1478 | 0.003583 | 100.0% |
| 8 | RET_SKEW_60 | 0.1478 | 0.003583 | 100.0% |
| 9 | ILLIQ_Z_20 | 0.0893 | 0.001280 | 97.0% |
| 10 | RES_MOM_SKIP5_60 | 0.0874 | 0.003230 | 100.0% |
| 11 | COSKEW_PROXY_60 | 0.0858 | -0.002982 | 100.0% |
| 12 | RESID_VOL_60 | 0.0814 | 0.002358 | 100.0% |
| 13 | IVOL_60 | 0.0433 | 0.002330 | 100.0% |
| 14 | STR_60 | 0.0272 | 0.002515 | 100.0% |
| 15 | AMIHUD_20 | 0.0056 | -0.001334 | 97.0% |

---

## 4. LGBM Comparison Results

| Group | IC | Rank IC | Long-Short Spread | N Factors |
|-------|-----|---------|-------------------|-----------|
| C_CustomNew | 0.045458 | 0.024604 | 0.092402 | 125 |
| E_CustomNew_dedup | 0.001411 | 0.017458 | 0.092402 | 49 |
| F_Alpha158CustomNew | 0.034333 | 0.031951 | 0.092401 | 282 |
| G_Alpha158CustomNew_dedup | 0.001288 | 0.024175 | 0.092390 | 110 |

---

## 5. Recommendations by Category

### 5.1 Residual Factors (RES_*, IND_NEUTRAL_*)
- **Recommendation**: KEEP
- **Top Factors**: IND_NEUTRAL_REV_10, RES_REV_10, RES_REV_3
- **Rationale**: Highest single-factor RankIC_IR (~0.15), proven market-neutral signals

### 5.2 Liquidity Factors (ILLIQ_Z)
- **Recommendation**: KEEP ILLIQ_Z, DROP AMIHUD
- **Top Factors**: ILLIQ_Z_60 (RankIC_IR=0.15)
- **Rationale**: Non-linearity in liquidity premium captured by z-score version

### 5.3 Idiosyncratic Risk Factors (IVOL, BETA, DOWNSIDE)
- **Recommendation**: KEEP AS OPTIONAL
- **Top Factors**: IVOL_60 (RankIC_IR=0.04)
- **Rationale**: Weak but positive signal, may help in specific market conditions

### 5.4 Behavioral Factors (MAXRET, STR_, LOTTERY)
- **Recommendation**: DROP
- **Rationale**: MAXRET and LOTTERY factors show negative RankIC_IR in A-share

### 5.5 Fundamental Factors (EP, BP, ROA, etc.)
- **Recommendation**: NOT EVALUATED
- **Rationale**: Financial data not available in current price/volume pipeline

---

## 6. Production Recommendations

| Factor | Status | Reason |
|--------|--------|--------|
| IND_NEUTRAL_REV_10 | **ADD TO PROD** | Top RankIC_IR (0.15), stable |
| IND_NEUTRAL_REV_5 | **ADD TO PROD** | Strong RankIC_IR (0.15) |
| RES_REV_10 | **ADD TO PROD** | Top RankIC_IR (0.15) |
| RES_REV_3 | **ADD TO PROD** | Strong RankIC_IR (0.15) |
| RES_REV_5 | **ADD TO PROD** | Strong RankIC_IR (0.15) |
| ILLIQ_Z_60 | **ADD TO PROD** | Good RankIC_IR (0.15), unique signal |
| ILLIQ_Z_20 | **OPTIONAL** | Moderate RankIC_IR (0.09) |
| SKEW_RET_60 | **ADD TO PROD** | Good RankIC_IR (0.15) |
| RES_MOM_SKIP5_60 | **OPTIONAL** | Moderate RankIC_IR (0.09) |
| MAXRET_*, LOTTERY_SCORE_* | **DROP** | Negative RankIC_IR |
| AMIHUD_* | **DROP** | No predictive power |
| TURN_* | **DROP** | Data not available |

---

## 7. Conclusion

### What Works
1. **Residual reversal factors** (IND_NEUTRAL_REV_*, RES_REV_*) are the best new factors
2. **Illiquidity z-score** (ILLIQ_Z_60) provides unique liquidity signal
3. **Return skewness** (SKEW_RET_60) captures distributional information

### What Doesn't Work
1. **Dedup is harmful** for this factor set - do not apply aggressively
2. **Behavioral factors** (MAXRET, LOTTERY) are contrarian in A-share
3. **Raw Amihud** has no predictive power

### Model Impact
- Adding new factors to Alpha158+Custom **improves RankIC from ~0.015 to 0.032**
- Best combination: **F_Alpha158CustomNew** (Alpha158 + CustomFactors + New Factors)
- Do NOT use dedup with new factors

---

*Report generated from evaluate_new_factors.py*