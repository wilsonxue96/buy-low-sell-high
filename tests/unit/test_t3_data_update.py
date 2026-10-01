"""Regression checks for the daily incremental data path."""

from __future__ import annotations

import pandas as pd

from trading_system import data_fetcher


def test_incremental_download_keeps_history_and_other_symbols(tmp_path, monkeypatch) -> None:
    for code in ("600000", "000001"):
        pd.DataFrame({"date": ["2026-09-28"], "close": [10.0]}).to_csv(
            tmp_path / f"{code}.csv", index=False,
        )
    requested: list[tuple[str, str]] = []

    def fake_daily(*, symbol: str, start_date: str, end_date: str, adjust: str) -> pd.DataFrame:
        requested.append((symbol, start_date))
        return pd.DataFrame({"date": ["2026-09-28", "2026-09-29"],
                             "close": [9.5, 11.0]})

    monkeypatch.setattr(data_fetcher.ak, "stock_zh_a_daily", fake_daily)
    monkeypatch.setattr(data_fetcher.time, "sleep", lambda seconds: None)
    data_fetcher.download_all(
        ["600000", "000001"], str(tmp_path), "20260101", "20260929", incremental=True,
    )
    assert [start for _, start in requested] == ["20260101", "20260101"]
    for code in ("600000", "000001"):
        result = pd.read_csv(tmp_path / f"{code}.csv")
        assert result["date"].tolist() == ["2026-09-28", "2026-09-29"]
        assert result["close"].tolist() == [9.5, 11.0]
