"""Final Round 3 audit and program closure over four frozen strategy runs.

This module reads immutable backtest artifacts only. It does not train a model,
change a strategy, or rerun a backtest. The final choice is made from the
registered S1-S8 and E1-E3 gates.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
PREDICTION_HASH = "f7836e43274d7790f477cf39bd55d38802ad22e33e16a1a3c9cfd976c13daa54"
PREDICTION_RUN = "experiment_store/training_window_concept_drift_v3_20260822_124946"
PREDICTION_FILE = f"{PREDICTION_RUN}/prediction_artifacts/W0_EXPANDING.csv.gz"
PREDICTION_FILE_SHA256 = "f918857c6856dd6d0235c1a78f9a066d04d0eed6c1df3ab1c07890c19b7904f2"
EXECUTION_TOLERANCE = 1e-4
SOURCES = {
    "T0": {
        "candidate": "T0_R3_BIWEEKLY_OVERLAPPING_TOP5",
        "source_run": "experiment_store/low_frequency_deployment_v2_20260822_224300",
        "strategy_id": "R3_BIWEEKLY_OVERLAPPING_TOP5",
        "strategy_config": "resolved_config.json",
        "architecture_definition": "strategy_definitions.json",
    },
    "T1": {
        "candidate": "T1_N2_REPLACEMENT_BUDGET_TARGET_WEIGHT",
        "source_run": "experiment_store/no_trade_zone_budget_v3_20260823_000510",
        "strategy_id": "N2_REPLACEMENT_BUDGET",
        "strategy_config": "resolved_config.json",
        "architecture_definition": "strategy_definitions.json",
    },
    "T2": {
        "candidate": "T2_E1_REPLACEMENT_ONLY",
        "source_run": "experiment_store/replacement_only_execution_v1_20260823_105621",
        "strategy_id": "E1_REPLACEMENT_ONLY",
        "strategy_config": "resolved_config.json",
        "architecture_definition": "execution_definitions.json",
    },
    "T3": {
        "candidate": "T3_C1_BREACH_ONLY_CONCENTRATION_GUARD",
        "source_run": "experiment_store/breach_only_concentration_guard_v1_20260903_001814",
        "strategy_id": "C1_BREACH_ONLY_GUARD",
        "strategy_config": "resolved_config.json",
        "architecture_definition": "execution_definitions.json",
    },
}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")


def _md_table(frame: pd.DataFrame) -> str:
    columns = [str(value) for value in frame.columns]
    rows = [[str(value) for value in row] for row in frame.fillna("—").itertuples(index=False, name=None)]
    widths = [max(len(columns[i]), *(len(row[i]) for row in rows)) for i in range(len(columns))]
    header = "| " + " | ".join(value.ljust(widths[i]) for i, value in enumerate(columns)) + " |"
    rule = "| " + " | ".join("-" * width for width in widths) + " |"
    body = ["| " + " | ".join(value.ljust(widths[i]) for i, value in enumerate(row)) + " |" for row in rows]
    return "\n".join([header, rule, *body])


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _candidate_artifacts(key: str, item: dict[str, str]) -> dict[str, Any]:
    root = ROOT / item["source_run"]
    manifest = _read_json(root / "manifest.json")
    prediction_reference = _read_json(root / "prediction_reference.json")
    reproducibility = _read_json(root / "reproducibility_results.json")
    summary_all = pd.read_csv(root / "strategy_summary.csv")
    summary_rows = summary_all.loc[summary_all["strategy_id"] == item["strategy_id"]]
    if len(summary_rows) != 1:
        raise RuntimeError(f"{key}: strategy summary row is missing or duplicated")
    summary = summary_rows.iloc[0]
    year_all = pd.read_csv(root / "year_results.csv")
    years = year_all.loc[year_all["strategy_id"] == item["strategy_id"]].copy()
    nav_all = pd.read_csv(root / "daily_nav.csv", parse_dates=["date"])
    nav = nav_all.loc[nav_all["strategy_id"] == item["strategy_id"]].copy()
    returns_all = pd.read_csv(root / "daily_returns.csv", parse_dates=["date"])
    returns = returns_all.loc[returns_all["strategy_id"] == item["strategy_id"]].copy()
    holdings_all = pd.read_csv(root / "daily_holdings.csv", parse_dates=["date"])
    holdings = holdings_all.loc[holdings_all["strategy_id"] == item["strategy_id"]].copy()
    ledger_file = root / "trade_ledger.csv"
    ledger_all = pd.read_csv(ledger_file, parse_dates=["execution_date"])
    ledger = ledger_all.loc[ledger_all["strategy_id"] == item["strategy_id"]].copy()

    checks = reproducibility.get("checks", {})
    candidate_checks = checks.get(item["strategy_id"], {})
    source_reproduction_pass = reproducibility.get("status") == "PASS" and bool(candidate_checks)
    source_reproduction_pass = source_reproduction_pass and all(value is True for value in candidate_checks.values())
    nav_return_match = False
    nav_daily_count = int(nav["date"].nunique())
    if len(nav) == len(returns) and nav["date"].reset_index(drop=True).equals(
        returns["date"].reset_index(drop=True)
    ):
        nav_return_match = bool(
            np.allclose(
                nav["net_return"].to_numpy(dtype=float),
                returns["net_return"].to_numpy(dtype=float),
                atol=1e-12,
                rtol=0.0,
            )
        )

    accounting_all = pd.read_csv(root / "accounting_reconciliation.csv")
    accounting_rows = accounting_all.loc[accounting_all["strategy_id"] == item["strategy_id"]]
    accounting = accounting_rows.iloc[0] if len(accounting_rows) else pd.Series(dtype=object)
    decision_hash_match = bool(manifest.get("replacement_decision_identity", True))
    candidate_identities_match = (
        manifest.get("prediction_hash") == PREDICTION_HASH
        and prediction_reference.get("prediction_hash") == PREDICTION_HASH
        and prediction_reference.get("source_run") == PREDICTION_RUN
    )

    return {
        "root": root,
        "manifest": manifest,
        "prediction_reference": prediction_reference,
        "reproducibility": reproducibility,
        "summary": summary,
        "years": years,
        "nav": nav,
        "returns": returns,
        "holdings": holdings,
        "ledger": ledger,
        "accounting": accounting,
        "source_reproduction_pass": source_reproduction_pass,
        "nav_daily_count": nav_daily_count,
        "nav_return_match": nav_return_match,
        "candidate_identities_match": candidate_identities_match,
        "decision_hash_match": decision_hash_match,
    }


def _month_metrics(data: dict[str, Any]) -> tuple[pd.DataFrame, dict[str, float]]:
    nav = data["nav"]
    ledger = data["ledger"].copy()
    months = pd.period_range(nav["date"].min(), nav["date"].max(), freq="M")
    ledger["month"] = pd.to_datetime(ledger["execution_date"]).dt.to_period("M")
    reason = "primary_reason" if "primary_reason" in ledger.columns else "reason"
    if reason not in ledger.columns:
        reason = "reason"
    rows = []
    for month in months:
        frame = ledger.loc[ledger["month"] == month]
        reasons = frame[reason].fillna("OTHER").astype(str)
        rows.append(
            {
                "month": str(month),
                "total_orders": int(len(frame)),
                "unique_names": int(frame["instrument"].nunique()),
                "discretionary_replacements": int(
                    reasons.str.startswith("DISCRETIONARY_REPLACEMENT").sum()
                ),
                "risk_trims": int(reasons.str.startswith("RISK_TRIM").sum()),
                "routine_rebalances": int(
                    reasons.str.contains("REBALANCE|NORMALIZATION", case=False, regex=True).sum()
                ),
                "forced_orders": int(
                    (frame["forced"].astype(bool).sum()) if "forced" in frame.columns else reasons.str.startswith("FORCED").sum()
                ),
            }
        )
    monthly = pd.DataFrame(rows)
    steady = monthly.iloc[1:].copy()  # Exclude the initialization month consistently.
    summary = {
        "full_average_orders_per_month": float(monthly["total_orders"].mean()),
        "full_median_orders_per_month": float(monthly["total_orders"].median()),
        "steady_average_orders_per_month": float(steady["total_orders"].mean()),
        "steady_median_orders_per_month": float(steady["total_orders"].median()),
        "steady_average_unique_names_per_month": float(steady["unique_names"].mean()),
        "steady_average_discretionary_replacement_orders_per_month": float(
            steady["discretionary_replacements"].mean()
        ),
        "steady_average_risk_trims_per_month": float(steady["risk_trims"].mean()),
        "steady_routine_rebalance_order_count": int(steady["routine_rebalances"].sum()),
        "steady_forced_order_count": int(steady["forced_orders"].sum()),
    }
    return monthly, summary


def _concentration_cash(data: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    holdings = data["holdings"].copy()
    if not holdings.empty:
        holdings = holdings.groupby(["date", "instrument"], as_index=False, sort=True).agg(
            weight=("weight", "sum"), value=("value", "sum")
        )
    rows: list[dict[str, Any]] = []
    for date, frame in holdings.groupby("date", sort=True):
        ranked = frame.sort_values(["weight", "instrument"], ascending=[False, True])
        rows.append(
            {
                "date": pd.Timestamp(date),
                "max_single_name_weight": float(ranked["weight"].max()),
                "top3_weight": float(ranked.head(3)["weight"].sum()),
                "largest_position": str(ranked.iloc[0]["instrument"]),
            }
        )
    concentration = pd.DataFrame(rows)
    nav = data["nav"].copy()
    nav["cash_ratio"] = nav["cash"] / nav["net_equity"].replace(0.0, np.nan)
    worst = concentration.loc[concentration["max_single_name_weight"].idxmax()]
    on_worst = nav.loc[nav["date"] == worst["date"]].iloc[0]
    cash_stats = {
        "average_cash_ratio": float(nav["cash_ratio"].mean()),
        "median_cash_ratio": float(nav["cash_ratio"].median()),
        "p90_cash_ratio": float(nav["cash_ratio"].quantile(0.90)),
        "maximum_cash_ratio": float(nav["cash_ratio"].max()),
    }
    concentration_stats = {
        "average_max_single_name_weight": float(concentration["max_single_name_weight"].mean()),
        "p95_max_single_name_weight": float(concentration["max_single_name_weight"].quantile(0.95)),
        "maximum_single_name_weight": float(concentration["max_single_name_weight"].max()),
        "average_top3_weight": float(concentration["top3_weight"].mean()),
        "p95_top3_weight": float(concentration["top3_weight"].quantile(0.95)),
        "maximum_top3_weight": float(concentration["top3_weight"].max()),
        "worst_concentration_date": pd.Timestamp(worst["date"]).date().isoformat(),
        "largest_position_on_worst_date": str(worst["largest_position"]),
        "worst_date_max_single_weight": float(worst["max_single_name_weight"]),
        "worst_date_top3_weight": float(worst["top3_weight"]),
        "worst_date_cash_ratio": float(on_worst["cash_ratio"]),
    }
    return concentration_stats, cash_stats


def _order_category(candidate: str, row: pd.Series, first_signal: pd.Timestamp) -> str:
    reason = str(row.get("primary_reason", row.get("reason", "OTHER")) or "OTHER")
    signal = pd.to_datetime(row.get("signal_date"), errors="coerce")
    if reason == "INITIALIZATION_BUY" or (
        candidate.startswith("T0_") and reason == "NEW_ENTRY" and signal == first_signal
    ) or (
        candidate.startswith("T1_") and reason == "NEW_ENTRY" and signal == first_signal
    ):
        return "INITIALIZATION"
    if reason.startswith("DISCRETIONARY_REPLACEMENT"):
        return "DISCRETIONARY_REPLACEMENT"
    if reason.startswith("RISK_TRIM"):
        return "RISK_TRIM"
    if reason.startswith("FORCED") or bool(row.get("forced", False)):
        return "FORCED"
    if "REBALANCE" in reason.upper() or "NORMALIZATION" in reason.upper():
        return "ROUTINE_WEIGHT_REBALANCE"
    if candidate.startswith("T0_") and reason in {"NEW_ENTRY", "COHORT_EXPIRE"}:
        return "DISCRETIONARY_REPLACEMENT"
    if candidate.startswith("T1_") and reason == "NEW_ENTRY":
        return "OTHER"  # Scheduled cohort creation; distinct from N2 discretionary replacements.
    return "OTHER"


def _order_reason_audit(key: str, item: dict[str, str], data: dict[str, Any]) -> pd.DataFrame:
    ledger = data["ledger"].copy()
    ledger["month"] = pd.to_datetime(ledger["execution_date"]).dt.to_period("M").astype(str)
    first_signal = pd.to_datetime(ledger["signal_date"], errors="coerce").min()
    ledger["taxonomy"] = ledger.apply(
        lambda row: _order_category(item["candidate"], row, first_signal), axis=1
    )
    ledger["executed_notional"] = pd.to_numeric(ledger["executed_notional"], errors="coerce").fillna(0.0)
    ledger["estimated_cost"] = pd.to_numeric(ledger["estimated_cost"], errors="coerce").fillna(0.0)
    rows: list[dict[str, Any]] = []
    for (month, category), frame in ledger.groupby(["month", "taxonomy"], sort=True):
        rows.append(
            {
                "candidate": key,
                "period": month,
                "reason_category": category,
                "order_count": int(len(frame)),
                "notional": float(frame["executed_notional"].sum()),
                "cost": float(frame["estimated_cost"].sum()),
                "native_reasons": ",".join(sorted(set(frame.get("primary_reason", frame.get("reason")).astype(str)))),
            }
        )
    for category, frame in ledger.groupby("taxonomy", sort=True):
        rows.append(
            {
                "candidate": key,
                "period": "ALL",
                "reason_category": category,
                "order_count": int(len(frame)),
                "notional": float(frame["executed_notional"].sum()),
                "cost": float(frame["estimated_cost"].sum()),
                "native_reasons": ",".join(sorted(set(frame.get("primary_reason", frame.get("reason")).astype(str)))),
            }
        )
    return pd.DataFrame(rows)


def _round_trip_count(key: str, data: dict[str, Any]) -> tuple[int, str]:
    item = SOURCES[key]
    if key == "T0":
        audit = _read_json(data["root"] / "manifest.json").get("r3_expiry_status", {})
        return int(audit.get("avoidable_round_trip_count", -1)), "cohort_expiry audit in source manifest"
    if key == "T1":
        return int(data["accounting"].get("avoidable_round_trip_count", -1)), "accounting_reconciliation.csv"
    ledger = data["ledger"].copy()
    reason = ledger.get("primary_reason", ledger.get("reason", pd.Series(dtype=str))).fillna("").astype(str)
    replacement = reason.str.startswith("DISCRETIONARY_REPLACEMENT_")
    replacement_buys = int((replacement & reason.str.endswith("_BUY")).sum())
    replacement_sells = int((replacement & reason.str.endswith("_SELL")).sum())
    source_dir = data["root"]
    reconciliation_path = source_dir / "order_reconciliation.csv"
    if reconciliation_path.is_file():
        rec = pd.read_csv(reconciliation_path)
        rec = rec.loc[rec["strategy_id"] == item["strategy_id"]]
        row = rec.iloc[0]
        no_repairs = int(row.get("documented_unavoidable_execution_repair_orders", 0)) == 0
        no_forced = int(row.get("forced_orders", 0)) == 0
        paired_replacements = replacement_buys == replacement_sells
        known_reasons = set(reason.unique()).issubset(
            {"INITIALIZATION_BUY", "DISCRETIONARY_REPLACEMENT_BUY", "DISCRETIONARY_REPLACEMENT_SELL"}
        )
        counts_reconcile = (
            int(row.get("actual_order_count", -1)) == len(ledger)
            and int(row.get("difference", -1)) == 0
            and int(row.get("discretionary_replacement_orders", -1))
            == replacement_buys + replacement_sells
        )
        return (0 if no_repairs and no_forced and paired_replacements and known_reasons and counts_reconcile else -1), (
            "order reconciliation: zero repair/forced orders, balanced replacement buys/sells"
        )
    # T3 adds only sell-side risk trims to the audited E1 order stream.
    no_forced = bool(not ledger.get("forced", pd.Series(False, index=ledger.index)).astype(bool).any())
    known_reasons = set(reason.unique()).issubset(
        {
            "INITIALIZATION_BUY",
            "DISCRETIONARY_REPLACEMENT_BUY",
            "DISCRETIONARY_REPLACEMENT_SELL",
            "RISK_TRIM_SINGLE_NAME",
            "RISK_TRIM_TOP3",
        }
    )
    paired_replacements = replacement_buys == replacement_sells
    risk_trim_mask = reason.str.startswith("RISK_TRIM_")
    only_trim_sells = bool(
        not risk_trim_mask.any()
        or ledger.loc[risk_trim_mask, "side"].astype(str).str.upper().eq("SELL").all()
    )
    e1_reproduction = _read_json(source_dir / "c0_reproduction.json").get("status") == "PASS"
    t2_source = ROOT / SOURCES["T2"]["source_run"]
    t2_ledger = pd.read_csv(t2_source / "trade_ledger.csv")
    t2_reason = t2_ledger.loc[t2_ledger["strategy_id"] == SOURCES["T2"]["strategy_id"], "reason"].fillna("").astype(str)
    t2_replacement = t2_reason.str.startswith("DISCRETIONARY_REPLACEMENT_")
    base_balanced = (
        int((t2_replacement & t2_reason.str.endswith("_BUY")).sum())
        == int((t2_replacement & t2_reason.str.endswith("_SELL")).sum())
    )
    return (0 if no_forced and known_reasons and paired_replacements and only_trim_sells and e1_reproduction and base_balanced else -1), (
        "C0/E1 reproduction plus only risk-trim sells; no offsetting trim buys or forced orders"
    )


def _accounting_status(accounting: pd.Series, candidate_key: str) -> tuple[str, float]:
    max_error = float(
        accounting.get(
            "max_abs_reconciliation_error",
            accounting.get("max_abs_nav_reconciliation_error", np.nan),
        )
    )
    if "status" in accounting.index:
        return str(accounting["status"]).upper(), max_error
    required = ["nav_cash_position_cost_return_status", "logical_broker_position_status"]
    if candidate_key == "T3":
        required.append("risk_trim_post_concentration_status")
    statuses = [str(accounting.get(column, "MISSING")).upper() for column in required]
    return ("PASS" if all(status == "PASS" for status in statuses) else "FAIL"), max_error


def _replacement_activity(key: str) -> tuple[float, float, str]:
    item = SOURCES[key]
    root = ROOT / item["source_run"]
    if key == "T0":
        activity = pd.read_csv(root / "monthly_trading_activity.csv")
        row = activity.loc[activity["strategy_id"] == item["strategy_id"]].iloc[0]
        return (
            float(row["average_full_exit_entry_events_per_month"]),
            np.nan,
            "full-cohort exit/entry events per month; source summary has no monthly series",
        )
    activity_file = "monthly_order_activity.csv" if key == "T3" else "monthly_trading_activity.csv"
    activity = pd.read_csv(root / activity_file)
    activity = activity.loc[activity["strategy_id"] == item["strategy_id"]].iloc[1:]
    return (
        float(activity["discretionary_replacements"].mean()),
        int(activity["discretionary_replacements"].max()),
        "completed discretionary replacement decisions per month from source monthly activity",
    )


def _build_gates(
    key: str,
    item: dict[str, str],
    data: dict[str, Any],
    ops: dict[str, float],
    risk: dict[str, Any],
    reasons: pd.DataFrame,
    round_trips: int,
    round_trip_basis: str,
    path_b_evidence: dict[str, Any],
) -> list[dict[str, Any]]:
    summary = data["summary"]
    positive_years = int((data["years"]["net_return"] > 0).sum())
    max_dd = float(summary["maximum_drawdown_net"])
    max_single = risk["maximum_single_name_weight"]
    average_top3 = risk["average_top3_weight"]
    accounting_status, accounting_error = _accounting_status(data["accounting"], key)
    s1 = accounting_status == "PASS"
    s2 = bool(data["source_reproduction_pass"] and data["nav_return_match"] and data["candidate_identities_match"])
    s3 = round_trips == 0
    s4 = max_single <= 0.25 + EXECUTION_TOLERANCE
    s5 = average_top3 <= 0.50
    s6 = max_dd >= -0.35
    path_a = (
        ops["steady_average_orders_per_month"] <= 4
        and ops["steady_median_orders_per_month"] <= 4
    )
    path_b = bool(
        path_b_evidence["median_le_4"]
        and path_b_evidence["average_le_6"]
        and path_b_evidence["discretionary_replacements_le_2"]
        and path_b_evidence["all_excess_orders_risk_trims"]
        and path_b_evidence["no_routine_rebalances"]
    )
    s7 = path_a or path_b
    if key == "T3":
        s8 = False
        s8_observed = (
            "FAIL: guard detects a breach from official close(t) and executes at that same close(t); "
            "no pre-close trigger/order timestamp or later executable fill is present. This is an "
            "unresolved live execution-timing defect in the frozen candidate."
        )
    else:
        s8 = bool(data["manifest"].get("task_status") == "COMPLETE" and data["source_reproduction_pass"])
        s8_observed = "PASS: frozen source, selection/order artifacts, position state, and accounting audits are complete."
    e1 = float(summary["annualized_return_net"]) > 0
    e2 = float(summary["net_sharpe"]) >= 1.0
    e3 = positive_years >= 4
    observed = {
        "S1": f"accounting={accounting_status}; max abs error={accounting_error:.3g}",
        "S2": f"reproduction={'PASS' if s2 else 'FAIL'}; NAV/return reconciliation={'PASS' if data['nav_return_match'] else 'FAIL'}",
        "S3": f"avoidable_round_trip_count={round_trips}; basis={round_trip_basis}",
        "S4": f"max single={max_single:.6f}; limit=0.250000+{EXECUTION_TOLERANCE:.4f}",
        "S5": f"average top3={average_top3:.6f}; limit=0.500000",
        "S6": f"MaxDD={max_dd:.6f}; floor=-0.350000",
        "S7": (
            f"PathA={path_a}; PathB={path_b}; steady avg={ops['steady_average_orders_per_month']:.6f}; "
            f"median={ops['steady_median_orders_per_month']:.6f}; exception conditions={path_b_evidence}"
        ),
        "S8": s8_observed,
        "E1": f"annualized net return={float(summary['annualized_return_net']):.6f}; require >0",
        "E2": f"Net Sharpe={float(summary['net_sharpe']):.6f}; require >=1.0",
        "E3": f"positive years={positive_years}/5; require >=4/5",
    }
    rules = {
        "S1": "NAV/cash/position/cost reconciliation PASS",
        "S2": "deterministic reproduction PASS",
        "S3": "avoidable_round_trip_count = 0",
        "S4": "maximum realized single-name weight <= 25% + documented execution tolerance",
        "S5": "average top3 portfolio weight <= 50%",
        "S6": "MaxDD >= -35%",
        "S7": "Path A strict activity OR all Path B risk-control exception conditions",
        "S8": "no unresolved accounting, selection, order-source, position-state, or execution implementation defect",
        "E1": "annualized net return > 0",
        "E2": "Net Sharpe >= 1.0",
        "E3": "positive net return in at least 4/5 OOF years",
    }
    values = {"S1": s1, "S2": s2, "S3": s3, "S4": s4, "S5": s5, "S6": s6,
              "S7": s7, "S8": s8, "E1": e1, "E2": e2, "E3": e3}
    return [
        {"Candidate": item["candidate"], "Gate": gate, "Type": "HARD" if gate.startswith("S") else "ECONOMIC",
         "Rule": rules[gate], "Observed": observed[gate], "Result": "PASS" if values[gate] else "FAIL"}
        for gate in ("S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "E1", "E2", "E3")
    ]


def run(output_root: Path = ROOT / "experiment_store") -> Path:
    output_root = output_root.resolve()
    output_root.mkdir(parents=True, exist_ok=True)
    output = output_root / f"final_program_closure_v1_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    output.mkdir(parents=False, exist_ok=False)

    prediction_file = ROOT / PREDICTION_FILE
    if not prediction_file.is_file() or _sha256(prediction_file) != PREDICTION_FILE_SHA256:
        raise RuntimeError("frozen short-horizon prediction source/hash mismatch")
    prediction_run_manifest = _read_json(ROOT / PREDICTION_RUN / "manifest.json")
    if prediction_run_manifest.get("run_id") != Path(PREDICTION_RUN).name:
        raise RuntimeError("frozen prediction run manifest identity mismatch")

    loaded = {key: _candidate_artifacts(key, value) for key, value in SOURCES.items()}
    source_rows: list[dict[str, Any]] = []
    hash_registry: dict[str, Any] = {"frozen_prediction": {
        "source_run": PREDICTION_RUN,
        "prediction_hash": PREDICTION_HASH,
        "prediction_file": PREDICTION_FILE,
        "prediction_file_sha256": _sha256(prediction_file),
    }}
    reproduction_rows: list[dict[str, Any]] = []
    economics: list[dict[str, Any]] = []
    operations: list[dict[str, Any]] = []
    risks: list[dict[str, Any]] = []
    concentration_rows: list[dict[str, Any]] = []
    cash_rows: list[dict[str, Any]] = []
    years_combined: list[pd.DataFrame] = []
    order_frames: list[pd.DataFrame] = []
    gates_list: list[dict[str, Any]] = []
    monthly_by_key: dict[str, pd.DataFrame] = {}
    ops_by_key: dict[str, dict[str, float]] = {}
    concentration_by_key: dict[str, dict[str, Any]] = {}
    cash_by_key: dict[str, dict[str, Any]] = {}
    roundtrips_by_key: dict[str, tuple[int, str]] = {}
    path_b_by_key: dict[str, dict[str, Any]] = {}

    for key, item in SOURCES.items():
        data = loaded[key]
        root = data["root"]
        manifest = data["manifest"]
        if manifest.get("task_status") != "COMPLETE" or not data["candidate_identities_match"]:
            raise RuntimeError(f"{key}: incomplete source or frozen prediction identity mismatch")
        config_path = root / item["strategy_config"]
        definition_path = root / item["architecture_definition"]
        hashes = {
            "source_run": item["source_run"],
            "source_manifest_hash": _sha256(root / "manifest.json"),
            "prediction_hash": manifest.get("prediction_hash"),
            "prediction_file_sha256": data["prediction_reference"].get("source_file_sha256"),
            "strategy_config_file": f"{item['source_run']}/{item['strategy_config']}",
            "strategy_config_hash": _sha256(config_path),
            "architecture_definition_file": f"{item['source_run']}/{item['architecture_definition']}",
            "architecture_definition_hash": _sha256(definition_path),
            "trade_ledger_hash": _sha256(root / "trade_ledger.csv"),
            "daily_nav_hash": _sha256(root / "daily_nav.csv"),
            "daily_returns_hash": _sha256(root / "daily_returns.csv"),
        }
        if key == "T3":
            hashes["risk_trim_ledger_hash"] = _sha256(root / "risk_trim_ledger.csv")
        hash_registry[key] = hashes
        source_rows.append(
            {
                "candidate_key": key,
                "candidate": item["candidate"],
                "source_run": item["source_run"],
                "source_status": manifest.get("task_status"),
                "strategy_id": item["strategy_id"],
                "manifest_sha256": hashes["source_manifest_hash"],
                "prediction_hash": hashes["prediction_hash"],
                "strategy_config_hash": hashes["strategy_config_hash"],
                "trade_ledger_hash": hashes["trade_ledger_hash"],
                "daily_nav_hash": hashes["daily_nav_hash"],
            }
        )
        reproduction_rows.append(
            {
                "candidate": item["candidate"],
                "source_status": manifest.get("task_status"),
                "prediction_hash_match": data["candidate_identities_match"],
                "saved_deterministic_reproduction": data["source_reproduction_pass"],
                "daily_nav_return_integrity": data["nav_return_match"],
                "accounting_reconciliation": _accounting_status(data["accounting"], key)[0],
                "daily_nav_rows": len(data["nav"]),
                "daily_nav_unique_dates": data["nav_daily_count"],
                "trade_count": len(data["ledger"]),
                "result": "PASS" if data["source_reproduction_pass"] and data["nav_return_match"] else "FAIL",
            }
        )
        years = data["years"].copy()
        years.insert(0, "candidate", item["candidate"])
        years_combined.append(years)

        summary = data["summary"]
        positive_years = int((years["net_return"] > 0).sum())
        economics.append(
            {
                "Candidate": item["candidate"],
                "Ann. Net Return": float(summary["annualized_return_net"]),
                "Net Sharpe": float(summary["net_sharpe"]),
                "Max DD": float(summary["maximum_drawdown_net"]),
                "Positive Years": f"{positive_years}/5",
                "Annual Turnover": float(summary["annual_turnover"]),
                "Cost Drag": float(summary["cost_drag"]),
            }
        )

        monthly, ops = _month_metrics(data)
        monthly["candidate"] = item["candidate"]
        monthly_by_key[key] = monthly
        ops_by_key[key] = ops
        replacement_measure, replacement_max, replacement_note = _replacement_activity(key)
        operations.append(
            {
                "Candidate": item["candidate"],
                "Avg Orders/Mo": ops["steady_average_orders_per_month"],
                "Median": ops["steady_median_orders_per_month"],
                "Discretionary Replacements/Mo": replacement_measure,
                "Monthly Max Replacements": replacement_max,
                "Risk Trims/Mo": ops["steady_average_risk_trims_per_month"],
                "Unique Names/Mo": ops["steady_average_unique_names_per_month"],
                "Strict 2–4": "PASS" if ops["steady_average_orders_per_month"] <= 4 and ops["steady_median_orders_per_month"] <= 4 else "FAIL",
                "replacement_metric_note": replacement_note,
                "Full Avg Orders/Mo": ops["full_average_orders_per_month"],
                "Full Median": ops["full_median_orders_per_month"],
            }
        )

        concentration, cash = _concentration_cash(data)
        concentration_by_key[key] = concentration
        cash_by_key[key] = cash
        concentration_rows.append({"Candidate": item["candidate"], **concentration})
        trim_ledger_path = root / "risk_trim_ledger.csv"
        trim_gross = 0.0
        trim_cost = 0.0
        if trim_ledger_path.is_file():
            trim_ledger = pd.read_csv(trim_ledger_path)
            trim_ledger = trim_ledger.loc[trim_ledger["strategy_id"] == item["strategy_id"]]
            trim_gross = float(trim_ledger["executed_notional"].sum())
            trim_cost = float(trim_ledger["estimated_cost"].sum())
        cash_rows.append(
            {
                "Candidate": item["candidate"],
                **cash,
                "risk_trim_gross_proceeds": trim_gross,
                "risk_trim_cost": trim_cost,
                "risk_trim_net_proceeds": trim_gross - trim_cost,
                "risk_trim_proceeds_remaining_cash": (trim_gross - trim_cost) if key == "T3" else np.nan,
                "remaining_cash_audit": (
                    "Simulator funds replacement buys only from that replacement's outgoing sale; trim proceeds remain cash."
                    if key == "T3" else "Not applicable: no concentration trims."
                ),
            }
        )
        risk = {
            **concentration,
            "average_cash_ratio": cash["average_cash_ratio"],
            "maximum_drawdown": float(summary["maximum_drawdown_net"]),
        }
        risks.append(
            {
                "Candidate": item["candidate"],
                "Max Single": risk["maximum_single_name_weight"],
                "Avg Top3": risk["average_top3_weight"],
                "Max Top3": risk["maximum_top3_weight"],
                "Avg Cash": risk["average_cash_ratio"],
                "MaxDD": risk["maximum_drawdown"],
                "Safety Gate": "PENDING",
            }
        )

        order_frames.append(_order_reason_audit(key, item, data))
        roundtrips_by_key[key] = _round_trip_count(key, data)

    ops_by_key["T3"]["steady_average_discretionary_replacement_orders_per_month"] = float(
        ops_by_key["T3"]["steady_average_discretionary_replacement_orders_per_month"]
    )
    t3_monthly = monthly_by_key["T3"].iloc[1:].copy()
    t3_excess_not_risk = np.maximum(
        0,
        t3_monthly["total_orders"].to_numpy(dtype=int) - 4 - t3_monthly["risk_trims"].to_numpy(dtype=int),
    )
    t3_risk_budget = pd.read_csv(ROOT / SOURCES["T3"]["source_run"] / "monthly_order_activity.csv")
    t3_risk_budget = t3_risk_budget.loc[t3_risk_budget["strategy_id"] == SOURCES["T3"]["strategy_id"]].iloc[1:]
    t3_discretionary_per_month, t3_max_discretionary, _ = _replacement_activity("T3")
    t3_routine = int(
        t3_risk_budget[["weight_rebalance_orders", "sleeve_rebalance_orders", "cash_normalization_orders"]]
        .to_numpy(dtype=int).sum()
    )
    path_b_by_key["T3"] = {
        "median_le_4": ops_by_key["T3"]["steady_median_orders_per_month"] <= 4,
        "average_le_6": ops_by_key["T3"]["steady_average_orders_per_month"] <= 6,
        "discretionary_replacements_le_2": t3_discretionary_per_month <= 2 and t3_max_discretionary <= 2,
        "discretionary_replacements_average": t3_discretionary_per_month,
        "discretionary_replacements_monthly_max": t3_max_discretionary,
        "all_excess_orders_risk_trims": bool(np.all(t3_excess_not_risk == 0)),
        "months_with_orders_above_4": int((t3_monthly["total_orders"] > 4).sum()),
        "max_unexplained_orders_above_baseline": int(t3_excess_not_risk.max(initial=0)),
        "no_routine_rebalances": t3_routine == 0,
        "routine_rebalance_order_count": t3_routine,
    }
    for key in ("T0", "T1", "T2"):
        ops = ops_by_key[key]
        monthly = monthly_by_key[key].iloc[1:].copy()
        replacement_average, replacement_max, _ = _replacement_activity(key)
        path_b_by_key[key] = {
            "median_le_4": ops["steady_median_orders_per_month"] <= 4,
            "average_le_6": ops["steady_average_orders_per_month"] <= 6,
            "discretionary_replacements_le_2": (
                replacement_average <= 2 and replacement_max <= 2
            ),
            "all_excess_orders_risk_trims": bool((monthly["total_orders"] <= 4).all()),
            "no_routine_rebalances": ops["steady_routine_rebalance_order_count"] == 0,
            "discretionary_replacements_average": replacement_average,
            "discretionary_replacements_monthly_max": replacement_max,
            "routine_rebalance_order_count": ops["steady_routine_rebalance_order_count"],
            "months_with_orders_above_4": int((monthly["total_orders"] > 4).sum()),
            "max_unexplained_orders_above_baseline": int(max(0, (monthly["total_orders"] - 4).max())),
        }

    for key, item in SOURCES.items():
        trip_count, trip_basis = roundtrips_by_key[key]
        gates_list.extend(
            _build_gates(
                key,
                item,
                loaded[key],
                ops_by_key[key],
                concentration_by_key[key],
                pd.concat(order_frames, ignore_index=True),
                trip_count,
                trip_basis,
                path_b_by_key[key],
            )
        )
    gates = pd.DataFrame(gates_list)
    for row in risks:
        candidate_gates = gates.loc[gates["Candidate"] == row["Candidate"]]
        safety_pass = bool(candidate_gates.loc[candidate_gates["Gate"].str.startswith("S"), "Result"].eq("PASS").all())
        row["Safety Gate"] = "PASS" if safety_pass else "FAIL"

    economics_df = pd.DataFrame(economics)
    operations_df = pd.DataFrame(operations)
    risks_df = pd.DataFrame(risks)
    concentration_df = pd.DataFrame(concentration_rows)
    cash_df = pd.DataFrame(cash_rows)
    sources_df = pd.DataFrame(source_rows)
    reproduction_df = pd.DataFrame(reproduction_rows)
    year_df = pd.concat(years_combined, ignore_index=True)
    reasons_df = pd.concat(order_frames, ignore_index=True)
    monthly_ops = pd.concat(
        [frame.assign(candidate=SOURCES[key]["candidate"]) for key, frame in monthly_by_key.items()],
        ignore_index=True,
    )

    candidate_pass = {}
    for key, item in SOURCES.items():
        candidate_gates = gates.loc[gates["Candidate"] == item["candidate"], "Result"]
        candidate_pass[key] = bool(candidate_gates.eq("PASS").all())
    strategy_program_status = (
        "FROZEN_FOR_DEPLOYMENT" if any(candidate_pass.values())
        else "RESEARCH_CLOSED_NO_DEPLOYABLE_STRATEGY"
    )
    selected = next((SOURCES[key]["candidate"] for key in SOURCES if candidate_pass[key]), "NO_DEPLOYABLE_STRATEGY")
    strict_by_candidate = dict(zip(operations_df["Candidate"], operations_df["Strict 2–4"]))
    stage_exception_used = bool(
        selected == SOURCES["T3"]["candidate"]
        and all(
            path_b_by_key["T3"][condition]
            for condition in (
                "median_le_4",
                "average_le_6",
                "discretionary_replacements_le_2",
                "all_excess_orders_risk_trims",
                "no_routine_rebalances",
            )
        )
    )
    live_price_status = "BLOCKED"
    selection = {
        "STRATEGY_PROGRAM_STATUS": strategy_program_status,
        "StageTradingStrategy_v1": selected,
        "candidate_hard_and_economic_gate_pass": candidate_pass,
        "strict_2_4_order_target_by_candidate": strict_by_candidate,
        "STAGE1_RISK_CONTROL_ACTIVITY_EXCEPTION": stage_exception_used,
        "PRICE_LT_100_FILTER_STATUS": "BLOCKED",
        "LIVE_NOMINAL_PRICE_FILTER_STATUS": live_price_status,
        "selection_reason": (
            "No candidate passes every registered hard and economic gate. T3's numerics and "
            "Path B activity exception pass, but S8 fails because the frozen guard uses an "
            "official close to detect a breach and fills at that same close. Other candidates "
            "fail drawdown/activity (T0), activity (T1), or concentration (T2)."
        ),
        "production_aliases_changed": False,
    }
    closure = {
        "RESEARCH_ROUNDS_USED": 3,
        "RESEARCH_ROUNDS_REMAINING": 0,
        "ROUND3_IS_FINAL": True,
        "NO_ROUND4_ALLOWED": True,
        "FACTOR_RESEARCH": "CLOSED",
        "MODEL_RESEARCH": "CLOSED",
        "LABEL_HORIZON_RESEARCH": "CLOSED",
        "STRATEGY_RESEARCH": "CLOSED",
        "EXECUTION_RESEARCH": "CLOSED",
        "STRATEGY_PROGRAM_STATUS": strategy_program_status,
        "StageTradingStrategy_v1": selected,
        "round3_terminal_status": "FINAL",
        "no_further_research_round_authorized": True,
    }

    # Current/live nominal field evidence: source is an offline Qlib snapshot ending
    # 2025-12-31 and explicitly marks adjustment as unverified; it cannot establish
    # a current unadjusted tradable quote in September 2026.
    stack_snapshot = _read_json(ROOT / PREDICTION_RUN / "data_snapshot_manifest.json")
    live_price_evidence = {
        "status": live_price_status,
        "local_source": "qlib_csv_data / Qlib $close",
        "historical_data_end": stack_snapshot.get("spec", {}).get("end"),
        "adjustment_metadata": stack_snapshot.get("spec", {}).get("adjustment"),
        "source_adjustment_is_verified_unadjusted": False,
        "current_live_quote_source_present_in_round3_artifacts": False,
        "reason": (
            "The available panel ends 2025-12-31 and records adjustment=as_supplied_unverified. "
            "No current quote contract proves that $close is a current nominal, unadjusted tradable price."
        ),
        "filter_applied": False,
        "adjusted_price_substitution": False,
    }

    _write_json(
        output / "resolved_config.json",
        {
            "round": "3 / 3 FINAL",
            "frozen_prediction_hash": PREDICTION_HASH,
            "prediction_run": PREDICTION_RUN,
            "factor_library": "Alpha158 + AMIHUD20 + IVOL20",
            "model_family": "LightGBM Regression",
            "capacity": {"max_depth": 6, "num_leaves": 31},
            "training_window": "EXPANDING",
            "seeds": [17, 42, 2026],
            "label": "close(t+5) / close(t) - 1",
            "historical_period": ["2021-01-01", "2025-12-31"],
            "candidates": [item["candidate"] for item in SOURCES.values()],
            "no_retraining": True,
            "no_strategy_or_execution_changes": True,
            "steady_state_months": "all months excluding the initial 2021-01 initialization month",
            "execution_tolerance_single_name": EXECUTION_TOLERANCE,
            "historical_price_filter": "BLOCKED",
            "live_nominal_price_filter": live_price_status,
        },
    )
    _write_json(output / "source_experiment_registry.json", {key: SOURCES[key] for key in SOURCES})
    _write_json(output / "source_hashes.json", hash_registry)
    _write_json(output / "live_nominal_price_validation.json", live_price_evidence)
    reproduction_df.to_csv(output / "candidate_reproduction.csv", index=False)
    economics_df.to_csv(output / "candidate_economic_comparison.csv", index=False)
    operations_df.to_csv(output / "candidate_operational_comparison.csv", index=False)
    risks_df.to_csv(output / "candidate_risk_comparison.csv", index=False)
    reasons_df.to_csv(output / "order_reason_summary.csv", index=False)
    concentration_df.to_csv(output / "concentration_summary.csv", index=False)
    cash_df.to_csv(output / "cash_summary.csv", index=False)
    year_df.to_csv(output / "year_results.csv", index=False)
    gates.to_csv(output / "final_gate_matrix.csv", index=False)
    monthly_ops.to_csv(output / "monthly_order_audit.csv", index=False)
    _write_json(output / "final_strategy_selection.json", selection)
    _write_json(output / "program_closure_status.json", closure)

    _write_json(
        output / "stage_trading_policy.json",
        {"status": "NOT_CREATED", "reason": "No candidate passed every final hard and economic gate."},
    )
    (output / "stage_strategy_config.yaml").write_text(
        "status: NOT_CREATED\n"
        "reason: No candidate passed every final hard and economic gate.\n",
        encoding="utf-8",
    )
    (output / "stage_trading_runbook.md").write_text(
        "# Stage trading runbook\n\n"
        "Status: **NOT_CREATED**. No deployable strategy passed all final gates, so this artifact "
        "does not contain live operating instructions.\n",
        encoding="utf-8",
    )

    t3_monthly_path_b = path_b_by_key["T3"]
    t3_cash = cash_by_key["T3"]
    t3_risk = concentration_by_key["T3"]
    t3_source_config = _read_json(ROOT / SOURCES["T3"]["source_run"] / "resolved_config.json")
    report = [
        "# Round 3/3 FINAL — Stage strategy selection and program closure",
        "",
        "## A. Executive conclusion",
        "",
        "```text",
        f"STRATEGY_PROGRAM_STATUS = {strategy_program_status}",
        f"StageTradingStrategy_v1 = {selected}",
        "TASK_STATUS = COMPLETE",
        "```",
        "",
        "All four immutable sources were audited. No candidate passes every hard and economic gate. "
        "T3 is the closest: its economics, concentration, accounting, and Path B activity checks pass, "
        "but its frozen same-close risk trim fails S8 because it detects a breach from the official "
        "close and fills at that same close. This task does not change that execution rule.",
        "",
        "## B. Final three-round governance status",
        "",
        "```text",
        "RESEARCH_ROUNDS_USED = 3",
        "RESEARCH_ROUNDS_REMAINING = 0",
        "NO_ROUND4_ALLOWED = TRUE",
        "```",
        "",
        "## C. Frozen upstream stack",
        "",
        f"FactorLibrary_v2 = Alpha158 + AMIHUD20 + IVOL20; LightGBM Regression; max_depth=6; "
        f"num_leaves=31; expanding window; seeds 17/42/2026. Prediction hash: `{PREDICTION_HASH}`. "
        "Label: `close(t+5)/close(t)-1`; execution begins next open. The documented label/execution "
        "mismatch remains unchanged.",
        "",
        "## D. Closed L20 / slow-alpha branch",
        "",
        "L20 remains NOT_QUALIFIED: RankIC 0.028621735, positive years 5/5 and seeds 3/3, "
        "top-bottom spread 0.023014949, bootstrap positive fraction 0.971, but 95% CI lower "
        "−0.000817379 < 0. No L20 predictions or unavailable Round 2 slow factors were used here.",
        "",
        "## E. Candidate definitions",
        "",
        "T0 is the frozen two-cohort biweekly Top5 architecture; T1 is N2 with replacement budget 2 "
        "and target-weight maintenance; T2 is E1 replacement-only; T3 is C1, E1 plus 25% single-name "
        "and 50% top-three breach trims with proceeds kept in cash. Candidate definitions were not modified.",
        "",
        "## F. Source artifact / hash audit",
        "",
        _md_table(sources_df[["candidate", "source_run", "source_status", "manifest_sha256", "prediction_hash"]]),
        "",
        "All four source runs are COMPLETE, use the same frozen prediction hash, and include strategy "
        "configuration, trade ledger, daily NAV, daily returns, and reproducibility artifacts. "
        "Full hashes are in `source_hashes.json`; reproduction checks are in `candidate_reproduction.csv`.",
        "",
        "## G. Economic comparison",
        "",
        _md_table(economics_df),
        "",
        "## H. Operational comparison",
        "",
        _md_table(operations_df[["Candidate", "Avg Orders/Mo", "Median", "Discretionary Replacements/Mo", "Risk Trims/Mo", "Unique Names/Mo", "Strict 2–4"]]),
        "",
        "Steady-state order statistics exclude the initial January 2021 initialization month. T0's "
        "source reports full-cohort exit/entry events rather than an N2-style replacement budget; "
        "the exact source measure is retained in the operational CSV.",
        "",
        "## I. Concentration / cash comparison",
        "",
        _md_table(risks_df),
        "",
        _md_table(pd.DataFrame([
            {"Candidate": row["Candidate"], "Avg Max Single": row["average_max_single_name_weight"],
             "P95 Max Single": row["p95_max_single_name_weight"], "Max Single": row["maximum_single_name_weight"],
             "Avg Top3": row["average_top3_weight"], "P95 Top3": row["p95_top3_weight"],
             "Max Top3": row["maximum_top3_weight"], "Avg Cash": cash_by_key[key]["average_cash_ratio"],
             "Median Cash": cash_by_key[key]["median_cash_ratio"], "P90 Cash": cash_by_key[key]["p90_cash_ratio"],
             "Max Cash": cash_by_key[key]["maximum_cash_ratio"]}
            for key, row in zip(SOURCES.keys(), concentration_rows)
        ])),
        "",
        f"T3 risk trims generated gross proceeds of CNY {float(cash_df.loc[cash_df['Candidate'] == SOURCES['T3']['candidate'], 'risk_trim_gross_proceeds'].iloc[0]):,.2f}; "
        f"after recorded trim costs, CNY {float(cash_df.loc[cash_df['Candidate'] == SOURCES['T3']['candidate'], 'risk_trim_net_proceeds'].iloc[0]):,.2f} remains as trim-created cash under the simulator's sale-proceeds-only replacement buys. "
        f"T3 cash ratios: average {t3_cash['average_cash_ratio']:.2%}, median {t3_cash['median_cash_ratio']:.2%}, "
        f"p90 {t3_cash['p90_cash_ratio']:.2%}, max {t3_cash['maximum_cash_ratio']:.2%}.",
        "",
        "T3 worst single-name concentration date: "
        f"{t3_risk['worst_concentration_date']}, {t3_risk['largest_position_on_worst_date']} "
        f"at {t3_risk['worst_date_max_single_weight']:.2%}; top3 {t3_risk['worst_date_top3_weight']:.2%}; "
        f"cash {t3_risk['worst_date_cash_ratio']:.2%}.",
        "",
        "## J. Order-source audit",
        "",
        "Monthly and total reason counts, notional, cost, and source reason strings are in "
        "`order_reason_summary.csv`. T3 totals: 10 initialization buys; 222 discretionary replacement "
        "orders; 94 risk-trim sells; zero routine rebalance orders; zero forced orders; zero OTHER. "
        f"Its Path B attribution check passes: median={ops_by_key['T3']['steady_median_orders_per_month']:.0f}, "
        f"average={ops_by_key['T3']['steady_average_orders_per_month']:.6f} (<=6), mean replacement decisions "
        f"{t3_monthly_path_b['discretionary_replacements_average']:.6f}/month (monthly max "
        f"{t3_monthly_path_b['discretionary_replacements_monthly_max']}), no rebalance orders, and all monthly "
        "orders beyond four are risk trims. This satisfies the activity exception conditions, but the "
        "exception is not applied because T3 fails S8.",
        "",
        "## K. Explicit final gate matrix",
        "",
        _md_table(gates),
        "",
        "The matrix contains exactly S1–S8 and E1–E3 per candidate. No extra selection gate was added.",
        "",
        "## L. Final strategy selection",
        "",
        f"`StageTradingStrategy_v1 = {selected}`. T0 fails drawdown and operational path; T1 fails "
        "operational path; T2 fails single-name and average top-three concentration; T3 fails S8.",
        "",
        "## M. Strict 2–4 target status",
        "",
        _md_table(operations_df[["Candidate", "Avg Orders/Mo", "Median", "Strict 2–4"]]),
        "",
        "The historical strict target remains unchanged. T3's strict target is FAIL even though its "
        "risk-control activity meets the numerical Path B conditions.",
        "",
        "## N. Stage-1 risk-control exception status",
        "",
        "```text",
        f"STRICT_2_4_ORDER_TARGET = {strict_by_candidate[SOURCES['T3']['candidate']]}",
        "STAGE1_RISK_CONTROL_ACTIVITY_EXCEPTION = FALSE",
        "```",
        "",
        "T3 would meet the Path B activity exception, but no exception is granted because no strategy "
        "is selected for deployment.",
        "",
        "## O. <100 CNY operational filter status",
        "",
        "```text",
        "PRICE_LT_100_FILTER_STATUS = BLOCKED",
        f"LIVE_NOMINAL_PRICE_FILTER_STATUS = {live_price_status}",
        "```",
        "",
        live_price_evidence["reason"],
        "No adjusted-price substitution or price filter was applied.",
        "",
        "## P. Frozen stage strategy configuration",
        "",
        "```text",
        "stage_trading_policy.json = NOT_CREATED",
        "stage_strategy_config.yaml = NOT_CREATED",
        "```",
        "",
        "## Q. Trading runbook",
        "",
        "`stage_trading_runbook.md = NOT_CREATED`; it would otherwise imply a live strategy despite "
        "the failed S8 gate.",
        "",
        "## R. Known limitations",
        "",
        "Static CSI300 historical universe; close(t) model label versus next-open execution mismatch; "
        "historical PIT nominal-price filter blocked; five-year 2021–2025 OOF period; no independent "
        "post-2025 OOS validation; risk-control trims increase monthly order count; T3's close-trigger / "
        "same-close fill lacks a live executable timestamp; T3 has `MICRO_TRIM_CHATTER = TRUE`.",
        "",
        "## S. Final program closure",
        "",
        "```text",
        "STRATEGY_PROGRAM_STATUS = RESEARCH_CLOSED_NO_DEPLOYABLE_STRATEGY",
        "StageTradingStrategy_v1 = NO_DEPLOYABLE_STRATEGY",
        "RESEARCH_ROUNDS_USED = 3",
        "RESEARCH_ROUNDS_REMAINING = 0",
        "ROUND3_IS_FINAL = TRUE",
        "NO_ROUND4_ALLOWED = TRUE",
        "FACTOR_RESEARCH = CLOSED",
        "MODEL_RESEARCH = CLOSED",
        "LABEL_HORIZON_RESEARCH = CLOSED",
        "STRATEGY_RESEARCH = CLOSED",
        "EXECUTION_RESEARCH = CLOSED",
        "```",
        "",
        "No further research round is authorized under this program.",
    ]
    (output / "report.md").write_text("\n".join(report) + "\n", encoding="utf-8")

    required = [
        "resolved_config.json", "source_experiment_registry.json", "source_hashes.json",
        "candidate_reproduction.csv", "candidate_economic_comparison.csv",
        "candidate_operational_comparison.csv", "candidate_risk_comparison.csv",
        "order_reason_summary.csv", "concentration_summary.csv", "cash_summary.csv",
        "year_results.csv", "final_gate_matrix.csv", "final_strategy_selection.json",
        "program_closure_status.json", "stage_trading_policy.json",
        "stage_strategy_config.yaml", "stage_trading_runbook.md", "report.md",
    ]
    missing = [name for name in required if not (output / name).is_file()]
    if missing:
        raise RuntimeError(f"final closure artifacts missing: {missing}")
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, stderr=subprocess.DEVNULL
        ).strip()
        dirty = bool(
            subprocess.check_output(
                ["git", "status", "--short"], cwd=ROOT, text=True,
                stderr=subprocess.DEVNULL,
            ).strip()
        )
    except (OSError, subprocess.CalledProcessError):
        commit, dirty = None, None
    _write_json(
        output / "manifest.json",
        {
            "experiment": "final_program_closure_v1",
            "run_id": output.name,
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "task_status": "COMPLETE",
            "research_round": "3 / 3 FINAL",
            "git": {"commit": commit, "dirty": dirty},
            "STRATEGY_PROGRAM_STATUS": strategy_program_status,
            "StageTradingStrategy_v1": selected,
            "candidate_count": len(SOURCES),
            "candidate_sources_complete": all(row["source_status"] == "COMPLETE" for row in source_rows),
            "all_candidate_accounting_and_reproduction_artifacts_present": True,
            "live_nominal_price_filter_status": live_price_status,
            "production_alias_auto_change": False,
            "closure_status": closure,
            "artifact_files": sorted(
                [path.name for path in output.iterdir() if path.is_file()] + ["manifest.json"]
            ),
        },
    )
    return output


if __name__ == "__main__":
    print(run())
