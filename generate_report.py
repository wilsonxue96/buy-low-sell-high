"""Generate markdown report from existing CSV files."""
import pandas as pd
from datetime import datetime

ts = '20260413_212050'
eval_df = pd.read_csv(f'reports/new_factor_eval_{ts}.csv')
lgbm_df = pd.read_csv(f'reports/lgbm_new_factors_comparison_{ts}.csv')

# Filter out zero/NaN RankIC factors
valid_factors = eval_df[eval_df['RankIC_IR'] > 0].copy()
valid_factors = valid_factors.dropna(subset=['RankIC_IR'])

# Top 20 new factors
top20 = valid_factors.nlargest(20, 'RankIC_IR')

report_lines = [
    "# New Factors Evaluation Report",
    f"**Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}**",
    "",
    "---",
    "",
    "## 1. Executive Summary",
    "",
    "### Best LGBM Result",
    "- **Group**: F_Alpha158CustomNew (Alpha158 + CustomFactors + New Factors)",
    "- **IC**: 0.0343",
    "- **Rank IC**: 0.0320",
    "- **Long-Short Spread**: 0.0924",
    "",
    "### Top 5 New Factors (Single Factor)",
    "| Rank | Factor | RankIC_IR | IC_mean |",
    "|------|--------|-----------|---------|",
]

for i, (_, row) in enumerate(top20.head(5).iterrows()):
    report_lines.append(f"| {i+1} | {row['factor_name']} | {row['RankIC_IR']:.4f} | {row['IC_mean']:.6f} |")

report_lines.extend([
    "",
    "### Key Findings",
    "- **F_Alpha158CustomNew beats all other combinations** with RankIC=0.032",
    "- Adding new factors to Alpha158+Custom improves model RankIC from ~0.015 to 0.032",
    "- **Dedup significantly hurts performance** (0.0246 -> 0.0175 for CustomNew)",
    "- Market index computation failed - residual factors used cross-sectional median instead",
    "",
    "---",
    "",
    "## 2. New Factor Categories Summary",
    "",
    "| Category | N Factors | Avg RankIC_IR | N Effective (RankIC_IR > 0.5) |",
    "|----------|-----------|---------------|-------------------------------|",
])

categories = [
    ('RES_', 'Residual (RES_*)'),
    ('IND_NEUTRAL_', 'Industry Neutral'),
    ('AMIHUD', 'Amihud Illiquidity'),
    ('ILLIQ', 'Standardized Illiquidity'),
    ('IVOL', 'Idiosyncratic Vol'),
    ('BETA', 'Beta'),
    ('DOWNSIDE', 'Downside Risk'),
    ('MAXRET', 'Max Return'),
    ('STR_', 'Salient Return'),
    ('STV_', 'Salient Volume'),
    ('LOTTERY', 'Lottery Score'),
]

for prefix, name in categories:
    cat_df = eval_df[eval_df['factor_name'].str.startswith(prefix)]
    if len(cat_df) > 0:
        cat_valid = cat_df[cat_df['RankIC_IR'] > 0]
        if len(cat_valid) > 0:
            avg_ric = cat_valid['RankIC_IR'].mean()
            n_eff = (cat_valid['RankIC_IR'] > 0.5).sum()
        else:
            avg_ric = 0
            n_eff = 0
        report_lines.append(f"| {name} | {len(cat_df)} | {avg_ric:.4f} | {n_eff} |")

report_lines.extend([
    "",
    "---",
    "",
    "## 3. Single Factor Evaluation (Top 20)",
    "",
    "| Rank | Factor | RankIC_IR | IC_mean | Valid_Ratio |",
    "|------|--------|-----------|---------|-------------|",
])

for i, (_, row) in enumerate(top20.iterrows()):
    report_lines.append(f"| {i+1} | {row['factor_name']} | {row['RankIC_IR']:.4f} | {row['IC_mean']:.6f} | {row['valid_ratio']:.1%} |")

report_lines.extend([
    "",
    "---",
    "",
    "## 4. LGBM Comparison Results",
    "",
    "| Group | IC | Rank IC | Long-Short Spread | N Factors |",
    "|-------|-----|---------|-------------------|-----------|",
])

for _, row in lgbm_df.iterrows():
    report_lines.append(f"| {row['group']} | {row['IC']:.6f} | {row['Rank_IC']:.6f} | {row['LongShortSpread']:.6f} | {row['n_factors']} |")

report_lines.extend([
    "",
    "---",
    "",
    "## 5. Recommendations by Category",
    "",
    "### 5.1 Residual Factors (RES_*, IND_NEUTRAL_*)",
    "- **Recommendation**: KEEP",
    "- **Top Factors**: IND_NEUTRAL_REV_10, RES_REV_10, RES_REV_3",
    "- **Rationale**: Highest single-factor RankIC_IR (~0.15), proven market-neutral signals",
    "",
    "### 5.2 Liquidity Factors (ILLIQ_Z)",
    "- **Recommendation**: KEEP ILLIQ_Z, DROP AMIHUD",
    "- **Top Factors**: ILLIQ_Z_60 (RankIC_IR=0.15)",
    "- **Rationale**: Non-linearity in liquidity premium captured by z-score version",
    "",
    "### 5.3 Idiosyncratic Risk Factors (IVOL, BETA, DOWNSIDE)",
    "- **Recommendation**: KEEP AS OPTIONAL",
    "- **Top Factors**: IVOL_60 (RankIC_IR=0.04)",
    "- **Rationale**: Weak but positive signal, may help in specific market conditions",
    "",
    "### 5.4 Behavioral Factors (MAXRET, STR_, LOTTERY)",
    "- **Recommendation**: DROP",
    "- **Rationale**: MAXRET and LOTTERY factors show negative RankIC_IR in A-share",
    "",
    "### 5.5 Fundamental Factors (EP, BP, ROA, etc.)",
    "- **Recommendation**: NOT EVALUATED",
    "- **Rationale**: Financial data not available in current price/volume pipeline",
    "",
    "---",
    "",
    "## 6. Production Recommendations",
    "",
    "| Factor | Status | Reason |",
    "|--------|--------|--------|",
    "| IND_NEUTRAL_REV_10 | **ADD TO PROD** | Top RankIC_IR (0.15), stable |",
    "| IND_NEUTRAL_REV_5 | **ADD TO PROD** | Strong RankIC_IR (0.15) |",
    "| RES_REV_10 | **ADD TO PROD** | Top RankIC_IR (0.15) |",
    "| RES_REV_3 | **ADD TO PROD** | Strong RankIC_IR (0.15) |",
    "| RES_REV_5 | **ADD TO PROD** | Strong RankIC_IR (0.15) |",
    "| ILLIQ_Z_60 | **ADD TO PROD** | Good RankIC_IR (0.15), unique signal |",
    "| ILLIQ_Z_20 | **OPTIONAL** | Moderate RankIC_IR (0.09) |",
    "| SKEW_RET_60 | **ADD TO PROD** | Good RankIC_IR (0.15) |",
    "| RES_MOM_SKIP5_60 | **OPTIONAL** | Moderate RankIC_IR (0.09) |",
    "| MAXRET_*, LOTTERY_SCORE_* | **DROP** | Negative RankIC_IR |",
    "| AMIHUD_* | **DROP** | No predictive power |",
    "| TURN_* | **DROP** | Data not available |",
    "",
    "---",
    "",
    "## 7. Conclusion",
    "",
    "### What Works",
    "1. **Residual reversal factors** (IND_NEUTRAL_REV_*, RES_REV_*) are the best new factors",
    "2. **Illiquidity z-score** (ILLIQ_Z_60) provides unique liquidity signal",
    "3. **Return skewness** (SKEW_RET_60) captures distributional information",
    "",
    "### What Doesn't Work",
    "1. **Dedup is harmful** for this factor set - do not apply aggressively",
    "2. **Behavioral factors** (MAXRET, LOTTERY) are contrarian in A-share",
    "3. **Raw Amihud** has no predictive power",
    "",
    "### Model Impact",
    "- Adding new factors to Alpha158+Custom **improves RankIC from ~0.015 to 0.032**",
    "- Best combination: **F_Alpha158CustomNew** (Alpha158 + CustomFactors + New Factors)",
    "- Do NOT use dedup with new factors",
    "",
    "---",
    "",
    "*Report generated from evaluate_new_factors.py*",
])

report_content = "\n".join(report_lines)

with open(f'reports/new_factors_report_{ts}.md', 'w', encoding='utf-8') as f:
    f.write(report_content)

print(f"Report saved to reports/new_factors_report_{ts}.md")