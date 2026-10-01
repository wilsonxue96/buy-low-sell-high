# Breach-Only Concentration Guard Qualification v1

TASK_STATUS = `COMPLETE`
ConcentrationGuard_v1 = `NO_QUALIFIED_CONCENTRATION_GUARD`
DEPLOYMENT_FIT = `FAIL`
PRICE_LT_100_FILTER_STATUS = `BLOCKED`
promotion_recommendation = `Close execution-engineering route and separately preregister slower-horizon alpha/label research`

## A. Executive conclusion

C0 is the exact approved E1 replacement-only reference. C1 adds only the frozen breach-only 25% single-name / 50% top-three trims; proceeds remain cash. The final outcome is `NO_QUALIFIED_CONCENTRATION_GUARD`.

## B. Frozen prediction / selection audit

Prediction hash: `f7836e43274d7790f477cf39bd55d38802ad22e33e16a1a3c9cfd976c13daa54`; source: `experiment_store/training_window_concept_drift_v3_20260822_124946`; OOF RankIC: `0.04417811`. No factor, model, label, horizon, cadence, budget, or replacement decision changed.

## C. C0 reproduction

Status: `PASS`. C0 was compared with the approved E1 artifact on NAV, orders, metrics, replacement hash, and concentration metrics.

## D. Exact C1 definition

C1 uses the same replacement-only engine and decisions as C0. It detects only post-execution close valuation breaches, trims the minimum excess from the largest current name/top-three name, uses close prices for this post-valuation risk order, and leaves all proceeds in cash. No redistribution, deadband, scheduled rebalance, or alternative threshold was introduced.

## E. Replacement-decision identity

See `replacement_decision_hashes.json`; C0 and C1 hashes are identical.

## F. Concentration breaches

| strategy_id                   |   single_name_breach_count |   top3_breach_count |   unique_breach_dates |   risk_trim_order_count |   risk_trim_notional |   risk_trim_transaction_cost |   same_name_repeat_trim_within_5_trading_days |   same_name_repeat_trim_within_10_trading_days | MICRO_TRIM_CHATTER   |   event_count |
|:------------------------------|---------------------------:|--------------------:|----------------------:|------------------------:|---------------------:|-----------------------------:|----------------------------------------------:|-----------------------------------------------:|:---------------------|--------------:|
| C0_REPLACEMENT_ONLY_REFERENCE |                        923 |                1100 |                  1110 |                       0 |             0.000000 |                     0.000000 |                                             0 |                                              0 | FALSE                |             0 |
| C1_BREACH_ONLY_GUARD          |                         26 |                  69 |                    87 |                      94 |      19298016.890430 |                 44414.760848 |                                            55 |                                             64 | TRUE                 |            95 |

## G. Risk-trim activity

| strategy_id                   |   single_name_breach_count |   top3_breach_count |   unique_breach_dates |   risk_trim_order_count |   risk_trim_notional |   risk_trim_transaction_cost |   same_name_repeat_trim_within_5_trading_days |   same_name_repeat_trim_within_10_trading_days | MICRO_TRIM_CHATTER   |   event_count |
|:------------------------------|---------------------------:|--------------------:|----------------------:|------------------------:|---------------------:|-----------------------------:|----------------------------------------------:|-----------------------------------------------:|:---------------------|--------------:|
| C0_REPLACEMENT_ONLY_REFERENCE |                        923 |                1100 |                  1110 |                       0 |             0.000000 |                     0.000000 |                                             0 |                                              0 | False                |             0 |
| C1_BREACH_ONLY_GUARD          |                         26 |                  69 |                    87 |                      94 |      19298016.890430 |                 44414.760848 |                                            55 |                                             64 | True                 |            95 |

Micro-trim chatter and monthly buckets are in `risk_guard_summary.csv` and `risk_trim_ledger.csv`.

## H. Deployment activity

| Execution                     |   Avg Orders/Mo |   Median |   % Months <=4 |   % Months <=6 |   Risk Trims/Mo |   Unique Names/Mo | Fit   |
|:------------------------------|----------------:|---------:|---------------:|---------------:|----------------:|------------------:|:------|
| C0_REPLACEMENT_ONLY_REFERENCE |        4.000000 | 4.000000 |       1.000000 |       1.000000 |        0.000000 |          4.000000 | PASS  |
| C1_BREACH_ONLY_GUARD          |        5.355932 | 4.000000 |       0.644068 |       0.745763 |        1.593220 |          4.101695 | FAIL  |

Both full-sample and steady-state monthly detail is in `monthly_order_activity.csv`; the first calendar month is excluded from formal fit.

## I. Economic retention

| Execution                     |   Ann. Net Return |   Net Sharpe |    Max DD |   Return Retention |   Sharpe Retention |   Annual Turnover |   Cost Drag | Decision                         |
|:------------------------------|------------------:|-------------:|----------:|-------------------:|-------------------:|------------------:|------------:|:---------------------------------|
| C0_REPLACEMENT_ONLY_REFERENCE |          0.591632 |     1.691646 | -0.281634 |           1.000000 |           1.000000 |          4.990948 |    0.209534 | REFERENCE                        |
| C1_BREACH_ONLY_GUARD          |          0.473708 |     1.756090 | -0.233904 |           0.800680 |           1.038096 |          3.945913 |    0.129451 | NO_QUALIFIED_CONCENTRATION_GUARD |

## J. Cash / concentration diagnostics

| strategy_id                   |   average_cash_ratio |   median_cash_ratio |   p90_cash_ratio |   maximum_cash_ratio |   annual_average_cash_ratio |
|:------------------------------|---------------------:|--------------------:|-----------------:|---------------------:|----------------------------:|
| C0_REPLACEMENT_ONLY_REFERENCE |             0.006852 |            0.000117 |         0.003990 |             1.000000 |                    0.006836 |
| C1_BREACH_ONLY_GUARD          |             0.228713 |            0.255185 |         0.316996 |             1.000000 |                    0.228791 |

| Execution                     |   Max Single |   P95 Single Max |   Avg Top3 |   Max Top3 |   Avg Cash |   Risk Trim Count | Gate   |
|:------------------------------|-------------:|-----------------:|-----------:|-----------:|-----------:|------------------:|:-------|
| C0_REPLACEMENT_ONLY_REFERENCE |     0.615762 |         0.588033 |   0.701157 |   0.846007 |   0.006852 |                 0 | FAIL   |
| C1_BREACH_ONLY_GUARD          |     0.249993 |         0.242616 |   0.459099 |   0.507489 |   0.228713 |                94 | PASS   |

## K. Year-level robustness

See `year_results.csv` for 2021–2025 results, risk trims, cash, concentration, and C1-C0 deltas.

## L. PnL concentration dependence

| strategy_id                   |   c0_single_breach_dates |   c0_top3_breach_dates |   net_pnl_during_c0_single_breach_states |   net_pnl_during_c0_top3_breach_states |   c0_breach_state_net_pnl_share |
|:------------------------------|-------------------------:|-----------------------:|-----------------------------------------:|---------------------------------------:|--------------------------------:|
| C0_REPLACEMENT_ONLY_REFERENCE |                      923 |                   1100 |                          62350355.945133 |                        76720036.652440 |                        0.950240 |
| C1_BREACH_ONLY_GUARD          |                      923 |                   1100 |                          35220649.349890 |                        47973999.198024 |                        0.923427 |

Top instrument contributions are in `instrument_pnl_contribution.csv`; the C1 PnL concentration status is advisory.

## M. Return / cost attribution

| strategy_id                   |   gross_return |   net_return |   total_traded_notional |   transaction_cost |   cost_drag |   net_difference_vs_c0 |   gross_portfolio_weight_path_effect_vs_c0 |   transaction_cost_effect_vs_c0 |   decomposition_residual |
|:------------------------------|---------------:|-------------:|------------------------:|-------------------:|------------:|-----------------------:|-------------------------------------------:|--------------------------------:|-------------------------:|
| C0_REPLACEMENT_ONLY_REFERENCE |       8.524168 |     8.314634 |       1166272178.934646 |     2095339.854737 |    0.209534 |               0.000000 |                                   0.000000 |                        0.000000 |                 0.000000 |
| C1_BREACH_ONLY_GUARD          |       5.565843 |     5.436392 |        716259184.272933 |     1294512.224298 |    0.129451 |              -2.878242 |                                  -2.958325 |                        0.080083 |                 0.000000 |

## N. Cost stress / bootstrap

| strategy_id                   |   cost_multiplier |   annualized_net_return |   net_sharpe |   maximum_drawdown |
|:------------------------------|------------------:|------------------------:|-------------:|-------------------:|
| C0_REPLACEMENT_ONLY_REFERENCE |          0.500000 |                0.595344 |     1.713846 |          -0.279246 |
| C0_REPLACEMENT_ONLY_REFERENCE |          1.000000 |                0.591632 |     1.691646 |          -0.281634 |
| C0_REPLACEMENT_ONLY_REFERENCE |          2.000000 |                0.584108 |     1.647049 |          -0.290400 |
| C1_BREACH_ONLY_GUARD          |          0.500000 |                0.476782 |     1.777009 |          -0.232762 |
| C1_BREACH_ONLY_GUARD          |          1.000000 |                0.473708 |     1.756090 |          -0.233904 |
| C1_BREACH_ONLY_GUARD          |          2.000000 |                0.467486 |     1.714038 |          -0.236208 |

| candidate            | baseline                      |   block_size |   n_bootstraps |     seed |   mean_daily_delta |   ci_lower |   ci_upper |   probability_mean_gt_zero |   n_days |
|:---------------------|:------------------------------|-------------:|---------------:|---------:|-------------------:|-----------:|-----------:|---------------------------:|---------:|
| C1_BREACH_ONLY_GUARD | C0_REPLACEMENT_ONLY_REFERENCE |           20 |           2000 | 20260815 |          -0.000397 |  -0.000755 |  -0.000043 |                   0.014500 |     1212 |

## O. Accounting / reproducibility

| strategy_id                   |   max_abs_reconciliation_error |   mean_abs_reconciliation_error | nav_cash_position_cost_return_status   | logical_broker_position_status   | risk_trim_post_concentration_status   |
|:------------------------------|-------------------------------:|--------------------------------:|:---------------------------------------|:---------------------------------|:--------------------------------------|
| C0_REPLACEMENT_ONLY_REFERENCE |                       0.000000 |                        0.000000 | PASS                                   | PASS                             | PASS                                  |
| C1_BREACH_ONLY_GUARD          |                       0.000000 |                        0.000000 | PASS                                   | PASS                             | PASS                                  |

Cohort integrity: `PASS`; deterministic reproduction: `PASS`.

## P. Gate matrix

| gate   | type   | rule                                          | observed                                                                                                                             | result   |
|:-------|:-------|:----------------------------------------------|:-------------------------------------------------------------------------------------------------------------------------------------|:---------|
| H1     | HARD   | C0 reproduction PASS                          | PASS                                                                                                                                 | True     |
| H2     | HARD   | replacement-decision hashes identical         | 09e743e5ab91353e58f3581c9ffe8a3f844c4da7b2e166b203b43ad8466c2193 == 09e743e5ab91353e58f3581c9ffe8a3f844c4da7b2e166b203b43ad8466c2193 | True     |
| H3     | HARD   | no routine weight/sleeve/cash rebalance in C1 | 0                                                                                                                                    | True     |
| H4     | HARD   | accounting/cohort reconciliation PASS         | True / PASS                                                                                                                          | True     |
| H5     | HARD   | max single-name weight gate PASS              | 0.2499928701652834                                                                                                                   | True     |
| H6     | HARD   | average top3 weight gate PASS                 | 0.45909913972363414                                                                                                                  | True     |
| H7     | HARD   | deployment fit PASS or qualifying NEAR        | FAIL                                                                                                                                 | False    |
| H8     | HARD   | Sharpe retention >= 0.80                      | 1.0380958041093402                                                                                                                   | True     |
| H9     | HARD   | Return retention >= 0.75                      | 0.8006797916902084                                                                                                                   | True     |
| H10    | HARD   | drawdown gate passes                          | 0.8305256803669484                                                                                                                   | True     |

## Q. PIT nominal-price limitation

`PRICE_LT_100_FILTER_STATUS = BLOCKED`; it was not applied or approximated.

## R. Final decision

`ConcentrationGuard_v1 = NO_QUALIFIED_CONCENTRATION_GUARD`
`DEPLOYMENT_FIT = FAIL`

## S. Limitations

Static CSI300 universe; blocked PIT nominal-price filter; one fixed guard timing; no minimum trim, deadband, redistribution, threshold search, or alternate budget/cadence.

## T. Next task

Close execution-engineering route and separately preregister slower-horizon alpha/label research. Do not execute the next task here.
