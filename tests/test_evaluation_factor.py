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


def _synthetic_cases():
    samples = pd.DataFrame({"timestamp": pd.to_datetime(["2020-01-01", "2020-01-02"]),
                            "score": [1, 2], "forward_return": [.01, .02]})
    periods = pd.DataFrame({"period": ["2020-01"], "events": [2], "directional_bps": [150.0],
                            "rank_ic": [1.0], "spread_bps": [100.0]})
    summary = {"events": 2, "valid_periods": 1, "rank_ic": 1.0, "icir": np.nan,
               "spread_bps": 100.0, "directional_bps": 150.0}
    return [pytest.param({"samples": samples, "mode": "time_series",
                          "result": {"summary": summary, "periods": periods}}, id="synthetic"),
            pytest.param({"samples": samples, "mode": "invalid",
                          "result": {"error_type": "ValueError"}}, id="invalid-mode")]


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


@pytest.mark.parametrize("case", _synthetic_cases())
def test_factor_synthetic_expected_values(case):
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


@pytest.mark.parametrize("mode", ["time_series", "event_strength"])
def test_empty_factor_modes(mode):
    frame = pd.DataFrame(columns=["timestamp", "score", "direction", "forward_return"])
    summary, periods = evaluate_factor(frame, mode=mode)
    assert summary["events"] == summary["valid_periods"] == 0
    assert all(np.isnan(summary[k]) for k in ("rank_ic", "icir", "spread_bps", "directional_bps"))
    assert periods.empty


def test_cross_sectional_constant_singleton_and_nonfinite():
    frame = pd.DataFrame({"timestamp": ["2020-01-01"] * 3 + ["2020-01-02"],
                          "symbol": list("ABCA"), "score": [2., 2., 2., 1.],
                          "forward_return": [.01, .02, .03, .04]})
    summary, periods = evaluate_factor(frame, mode="cross_sectional")
    assert summary["events"] == 4 and summary["valid_periods"] == 0
    assert periods.events.tolist() == [3, 1]
    assert periods.rank_ic.isna().all()
    nonfinite = frame.assign(score=[1., np.nan, np.inf, 1.])
    summary, periods = evaluate_factor(nonfinite, mode="cross_sectional")
    assert summary["events"] == 2
    assert periods.events.tolist() == [1, 1]
    assert periods.rank_ic.isna().all()


def test_cross_sectional_timezone_and_key_validation():
    frame = pd.DataFrame({"timestamp": pd.to_datetime(["2020-01-01 16:00"] * 2, utc=True),
                          "symbol": ["A", "B"], "score": [1., 2.], "forward_return": [.01, .02]})
    summary, periods = evaluate_factor(frame, mode="cross_sectional")
    assert summary["events"] == 2 and summary["rank_ic"] == pytest.approx(1)
    assert periods.iloc[0].rank_ic == pytest.approx(1)
    for invalid in (pd.concat([frame, frame.iloc[:1]]), frame.assign(symbol=[None, "B"]),
                    frame.assign(timestamp=[pd.NaT, frame.timestamp.iloc[1]])):
        with pytest.raises(ValueError):
            evaluate_factor(invalid, mode="cross_sectional")


def test_time_series_single_symbol_duplicates_and_nonfinite():
    frame = pd.DataFrame({"timestamp": pd.date_range("2020-01-01", periods=4), "symbol": "A",
                          "score": [1., 2., np.inf, 2.], "forward_return": [.01, .02, .03, np.nan]})
    summary, periods = evaluate_factor(frame, mode="time_series")
    assert summary["events"] == 2 and summary["valid_periods"] == 1
    assert summary["rank_ic"] == pytest.approx(1)
    assert periods.events.tolist() == [2]
    with pytest.raises(ValueError):
        evaluate_factor(pd.concat([frame, frame.iloc[:1]]), mode="time_series")
    with pytest.raises(ValueError):
        evaluate_factor(frame.drop(columns="forward_return"), mode="time_series")


def test_event_ties_signed_directions_and_validation():
    frame = pd.DataFrame({"timestamp": pd.date_range("2020-01-01", periods=4, tz="UTC"),
                          "symbol": "A", "score": [-2., 2., -1., 1.],
                          "direction": [-1, -1, 1, 1], "forward_return": [-.02, -.02, .01, .01]})
    summary, periods = evaluate_factor(frame, mode="event_strength")
    assert summary["events"] == 4
    assert summary["directional_bps"] == pytest.approx(150)
    assert periods.events.tolist() == [4]
    for invalid in (frame.assign(direction=[-1, -1, 0, 1], score=[-2., 2., np.nan, 1.]),
                    frame.assign(direction=2), frame.assign(symbol=["A", "A", "B", "A"])):
        with pytest.raises(ValueError):
            evaluate_factor(invalid, mode="event_strength")


def _independent_factor_expected(frame, mode):
    data = frame.copy()
    data["timestamp"] = pd.to_datetime(data.timestamp)
    if data.timestamp.dt.tz is not None:
        data["timestamp"] = data.timestamp.dt.tz_convert("Asia/Shanghai").dt.tz_localize(None)
    data = data[np.isfinite(data.score) & np.isfinite(data.forward_return)].copy()
    data["strength"] = data.score.abs() if mode == "event_strength" else data.score
    data["actual"] = data.forward_return * data.direction if mode == "event_strength" else data.forward_return
    data["signed"] = data.actual if mode == "event_strength" else np.sign(data.score) * data.actual
    data["period"] = data.timestamp if mode == "cross_sectional" else data.timestamp.dt.strftime("%Y-%m")
    rows = []
    for period, group in data.groupby("period", sort=True):
        ranks = group.strength.rank()
        ic = ranks.corr(group.actual.rank()) if len(group) > 1 and ranks.nunique() > 1 and group.actual.nunique() > 1 else np.nan
        midpoint = (len(group) + 1) / 2
        low = group.actual[group.strength.rank(method="max") < midpoint]
        high = group.actual[group.strength.rank(method="min") > midpoint]
        spread = (high.mean() - low.mean()) * 10000 if len(low) and len(high) else np.nan
        rows.append((period, len(group), group.signed.mean() * 10000, ic, spread))
    periods = pd.DataFrame(rows, columns=["period", "events", "directional_bps", "rank_ic", "spread_bps"])
    ics = periods.rank_ic.dropna()
    deviation = ics.std(ddof=1) if len(ics) > 1 else np.nan
    summary = {"events": len(data), "valid_periods": len(ics), "rank_ic": ics.mean(),
               "icir": ics.mean() / deviation if deviation > 1e-12 else np.nan,
               "spread_bps": periods.spread_bps.mean(), "directional_bps": data.signed.mean() * 10000}
    return summary, periods


def _assert_factor_independent(frame, mode):
    expected, expected_periods = _independent_factor_expected(frame, mode)
    actual, periods = evaluate_factor(frame, mode=mode)
    assert set(actual) == set(expected)
    for key in expected:
        assert actual[key] == pytest.approx(expected[key], nan_ok=True)
    pd.testing.assert_frame_equal(periods, expected_periods, check_dtype=False, rtol=1e-12, atol=1e-12)


@pytest.mark.parametrize("variant", ["ties", "constant_singleton", "nonfinite", "all_nan", "timezone", "singleton"])
def test_cross_sectional_full_independent_fields(variant):
    frame = pd.DataFrame({"timestamp": pd.to_datetime(["2020-01-01"] * 3 + ["2020-01-02"] * 3),
                          "symbol": list("ABCABC"), "score": [1., 2., 2., 3., 1., 2.],
                          "forward_return": [.01, .02, .03, -.02, .01, 0.]})
    if variant == "constant_singleton":
        frame = pd.concat([frame.iloc[:3].assign(score=5.), frame.iloc[3:4]])
    elif variant == "nonfinite":
        frame = frame.assign(score=[1., np.nan, 3., np.inf, 1., 2.], forward_return=[.01, .02, np.nan, -.02, .01, 0.])
    elif variant == "all_nan":
        frame = frame.assign(score=np.nan)
    elif variant == "timezone":
        frame.timestamp = frame.timestamp.dt.tz_localize("UTC") + pd.Timedelta(hours=16)
    elif variant == "singleton":
        frame = frame[frame.symbol == "A"]
    _assert_factor_independent(frame, "cross_sectional")


@pytest.mark.parametrize("variant", ["ties", "nonfinite", "symbol", "empty"])
def test_time_series_full_independent_fields(variant):
    frame = pd.DataFrame({"timestamp": pd.to_datetime(["2020-01-30", "2020-01-31", "2020-02-01", "2020-02-02", "2020-02-03", "2020-03-01", "2020-03-02"]),
                          "score": [-1., 1., 1., 2., 2., 1., 1.], "forward_return": [-.01, .01, .03, .01, .02, .1, .2]})
    if variant == "nonfinite":
        frame = pd.concat([frame, pd.DataFrame({"timestamp": pd.to_datetime(["2020-04-01", "2020-04-02", "2020-05-06"]), "score": [1., 1., np.inf], "forward_return": [.1, .2, .1]})])
    elif variant == "symbol":
        frame = frame.assign(symbol="A")
    elif variant == "empty":
        frame = frame.iloc[:0]
    _assert_factor_independent(frame, "time_series")


@pytest.mark.parametrize("variant", ["signed_nan", "ties", "empty"])
def test_event_full_independent_fields(variant):
    frame = pd.DataFrame({"timestamp": pd.date_range("2020-01-01", periods=6, tz="UTC"),
                          "symbol": "A", "score": [-1., -2., -3., 2., np.nan, -5.],
                          "direction": [-1, -1, -1, 1, 1, 1], "forward_return": [-.01, -.03, -.06, .02, .03, np.nan]})
    if variant == "ties":
        frame = pd.DataFrame({"timestamp": pd.date_range("2020-02-03", periods=8),
                              "score": [-2., 2., -1., 1., -3., 3., 0., 4.],
                              "direction": [-1, -1, 1, 1, -1, 1, 1, -1],
                              "forward_return": [.01, -.01, .02, -.02, .03, -.03, 0., .04]})
    elif variant == "empty":
        frame = frame.iloc[:0]
    _assert_factor_independent(frame, "event_strength")
