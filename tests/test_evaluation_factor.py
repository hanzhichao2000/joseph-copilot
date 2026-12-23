import pickle
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from joseph_copilot.factor import evaluate_factor, forward_returns


@pytest.mark.parametrize("minutes", [5, 15, 30, 60])
def test_next_open_and_nth_close(minutes):
    index = pd.date_range("2020-01-02 09:35", periods=13, freq="5min", tz="Asia/Shanghai")
    bars = pd.DataFrame({"open": np.arange(99, 112), "close": np.arange(100, 113)},
                        index=index.tz_convert("UTC"))
    returns = forward_returns(bars, minutes)
    n = minutes // 5
    assert returns.index.equals(bars.index)
    assert returns.iloc[0] == pytest.approx(n / 100)
    assert returns.iloc[-n:].isna().all()


def test_gap_lunch_overnight_and_duplicate_bars():
    index = pd.to_datetime(["2020-01-02 " + t for t in
                            ["11:15", "11:20", "11:30", "13:05", "14:55", "15:00"]]
                           + ["2020-01-03 09:35"])
    bars = pd.DataFrame({"open": 100, "close": 101}, index=index)
    assert forward_returns(bars, 5).notna().tolist() == [True, False, False, False, True, False, False]
    assert forward_returns(bars, 15).isna().all()
    with pytest.raises(ValueError):
        forward_returns(pd.concat([bars, bars]), 5)
    with pytest.raises(ValueError):
        forward_returns(bars, 10)


def test_event_strength_signed_labels_and_missing_pairs():
    samples = pd.DataFrame({"timestamp": pd.date_range("2020-01-01", periods=5),
                                "score": [-1, -2, -3, np.nan, -5], "direction": -1,
                                "forward_return": [-.01, -.03, -.06, .02, np.nan]})
    summary, periods = evaluate_factor(samples, mode="event_strength")
    assert summary["events"] == 3
    assert summary["valid_periods"] == 1
    assert summary["rank_ic"] == pytest.approx(1)
    assert np.isnan(summary["icir"])
    assert summary["directional_bps"] == pytest.approx(1000 / 3)
    assert periods.iloc[0].spread_bps == pytest.approx(500)
    with pytest.raises(ValueError):
        evaluate_factor(samples.assign(direction=0), mode="event_strength")


def test_time_series_constant_month_and_ties_crossing_middle():
    samples = pd.DataFrame({"timestamp": pd.to_datetime(["2020-01-30", "2020-01-31",
                                                         "2020-02-01", "2020-02-02", "2020-02-03",
                                                         "2020-03-01", "2020-03-02"]),
                                "score": [-1, 1, 1, 2, 2, 1, 1],
                                "forward_return": [-.01, .01, .03, .01, .02, .10, .20]})
    summary, periods = evaluate_factor(samples, mode="time_series")
    expected = np.array([1, -np.sqrt(3) / 2])
    assert summary["valid_periods"] == 2
    assert summary["rank_ic"] == pytest.approx(expected.mean())
    assert summary["icir"] == pytest.approx(expected.mean() / expected.std(ddof=1))
    assert periods.spread_bps.isna().tolist() == [False, True, True]
    assert periods.iloc[0].directional_bps == pytest.approx(100)
    with pytest.raises(ValueError):
        evaluate_factor(samples.assign(symbol=list("ABBBBBB")), mode="time_series")


def test_cross_sectional_pairs_by_timestamp():
    samples = pd.DataFrame({"timestamp": ["2020-01-01"] * 2 + ["2020-01-02"] * 2,
                                "symbol": ["A", "B"] * 2, "score": [1, 2, 1, 2],
                                "forward_return": [.01, .02, .05, .02]})
    summary, periods = evaluate_factor(samples, mode="cross_sectional")
    assert periods.rank_ic.tolist() == pytest.approx([1, -1])
    assert summary["spread_bps"] == pytest.approx(-100)
    assert summary["icir"] == pytest.approx(0)
    with pytest.raises(ValueError):
        evaluate_factor(samples.assign(symbol="A"), mode="cross_sectional")
    empty, periods = evaluate_factor(samples.assign(score=np.nan), mode="cross_sectional")
    assert empty["events"] == 0 and periods.empty and np.isnan(empty["rank_ic"])


def test_empty_event_set():
    samples = pd.DataFrame(columns=["timestamp", "score", "direction", "forward_return"])
    summary, periods = evaluate_factor(samples, mode="event_strength")
    assert periods.empty and summary["events"] == summary["valid_periods"] == 0
    assert np.isnan(summary["directional_bps"]) and np.isnan(summary["icir"])


BASELINE_DIR = Path.home() / ".joseph/evidence/unify-generic-eval-baseline"


def _baseline_cases(name):
    path = BASELINE_DIR / name
    if not path.is_file():
        return [pytest.param(None, id="baseline-not-installed", marks=pytest.mark.skip(
            reason="pre-change baseline evidence not installed"))]
    return [pytest.param(case, id=case["name"]) for case in pickle.loads(path.read_bytes())]


def test_icir_delegation_and_noise_floor():
    from joseph_mini.experimental.signal_evaluation import icir as core_icir
    from joseph_copilot import metrics
    monthly = {"2025-01": 0.1, "2025-02": -0.1, "2025-03": 0.2}
    values = list(monthly.values())
    expected = np.mean(values) / np.std(values, ddof=1)
    assert metrics.icir is metrics._icir
    assert metrics.icir(monthly) == pytest.approx(expected)
    assert metrics.icir(monthly) == core_icir(monthly)
    assert np.isnan(metrics.icir({"a": 0.2, "b": 0.2 + 1e-13}))
    assert np.isnan(metrics.icir({"a": 0.5}))


@pytest.mark.parametrize("case", _baseline_cases("factor_baselines.pkl"))
def test_factor_baseline_parity(case):
    expected = case["result"]
    if "error_type" in expected:
        with pytest.raises(ValueError) as excinfo:
            evaluate_factor(case["samples"], mode=case["mode"])
        assert type(excinfo.value).__name__ == expected["error_type"]
        return
    summary, periods = evaluate_factor(case["samples"], mode=case["mode"])
    assert set(summary) == set(expected["summary"])
    assert set(summary) == {"events", "valid_periods", "rank_ic", "icir", "spread_bps", "directional_bps"}
    assert list(periods.columns) == ["period", "events", "directional_bps", "rank_ic", "spread_bps"]
    pd.testing.assert_series_equal(periods["period"], expected["periods"]["period"], check_names=False)
    for col in ("events", "directional_bps", "rank_ic", "spread_bps"):
        np.testing.assert_allclose(periods[col].to_numpy(dtype=float),
                                   expected["periods"][col].to_numpy(dtype=float),
                                   rtol=1e-12, atol=1e-15, equal_nan=True)
    for key, val in summary.items():
        ref = expected["summary"][key]
        if key == "icir":
            continue
        assert (np.isnan(val) and np.isnan(ref)) or np.isclose(val, ref, rtol=1e-12, atol=1e-15), key
    from joseph_mini.experimental.signal_evaluation import icir as core_icir
    ics = periods["rank_ic"].to_numpy(dtype=float)
    ics = ics[np.isfinite(ics)]
    expected_icir = core_icir(list(ics))
    assert (np.isnan(summary["icir"]) and np.isnan(expected_icir)) or summary["icir"] == expected_icir
    if expected["summary"]["icir"] is not None and not np.isnan(expected["summary"]["icir"]):
        if not np.isnan(summary["icir"]):
            assert summary["icir"] == pytest.approx(expected["summary"]["icir"], rel=1e-12, abs=1e-15)


@pytest.mark.parametrize("mode", ["cross_sectional", "time_series", "event_strength"])
def test_factor_direct_core_equivalence(mode):
    from joseph_mini.experimental.factor_evaluation import evaluate_factor as core_factor
    days = pd.date_range("2025-01-06", periods=3, tz="UTC")
    cross = mode == "cross_sectional"
    frame = pd.DataFrame({
        "timestamp": ([t for t in days for _ in range(3)] if cross else pd.date_range("2025-01-06", periods=9, freq="D")),
        "symbol": ["AU", "RB", "ES"] * 3 if cross else ["AU"] * 9,
        "score": [1.0, 2.0, 2.0, np.nan, 1.0, 3.0, -1.0, 0.0, 5.0],
        "forward_return": [0.01, -0.02, 0.03, 0.02, np.inf, -0.01, 0.01, 0.0, -0.02],
        "direction": [-1, 1, -1] * 3,
    })
    summary, periods = evaluate_factor(frame, mode=mode)
    core = core_factor(list(frame.to_dict("records")), mode=mode)
    assert set(summary) == set(core.summary)
    for key in summary:
        a, b = summary[key], core.summary[key]
        assert (np.isnan(a) and np.isnan(b)) or a == b
    pd.testing.assert_frame_equal(
        periods, pd.DataFrame(core.periods, columns=["period", "events", "directional_bps", "rank_ic", "spread_bps"])
    )
