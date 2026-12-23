"""Retrospective signal interchange independent of training and execution."""
import numpy as np
import pandas as pd
import pytest

from joseph_copilot.generic import run


@pytest.fixture
def forecasts():
    dates = pd.to_datetime(["2025-01-08", "2025-01-09", "2025-02-12", "2025-02-13", "2025-03-04"])
    labels = pd.DataFrame(dict(date=dates, symbol="0001", horizon=3, entry=dates + pd.Timedelta(days=1),
                               exit=dates + pd.Timedelta(days=4), actual=[-.02, .03, .05, -.06, .08]))
    signals = labels[["date", "symbol", "horizon"]].assign(
        available_at="", score=labels.actual, model_id="NA", fold="2025-Q1")
    return pd.concat([signals, signals.assign(model_id="Unseen", score=-signals.score)], ignore_index=True), labels


def evaluate(path, signals, labels):
    path.mkdir(parents=True, exist_ok=True)
    signals.to_csv(path / "signals.csv", index=False)
    labels.to_csv(path / "labels.csv", index=False)
    return run(path / "signals.csv", path / "labels.csv")


def test_unfamiliar_models_symbols_terms(tmp_path, forecasts):
    signals, labels = forecasts
    data = pd.concat([signals, signals.assign(symbol="Index A"), signals.assign(horizon=9)])
    targets = pd.concat([labels, labels.assign(symbol="Index A"),
                         labels.assign(horizon=9, exit=labels.exit + pd.Timedelta(days=6), actual=-labels.actual)])
    result = evaluate(tmp_path, data.sample(frac=1, random_state=42), targets)
    metrics = result["metrics"].set_index(["symbol", "horizon", "model_id"])
    assert len(metrics) == 6
    for key in [("0001", 3, "NA"), ("Index A", 3, "NA"), ("0001", 9, "Unseen")]:
        row = metrics.loc[key]
        assert row.rank_ic == row.hit_rate == 1
        assert row.mae == 0 and row.n == 5 and row.known_times == 0
        assert row.monthly_ic == {"2025-01": 1, "2025-02": 1}
        assert row.factor_return == pytest.approx(.08)
        assert np.isnan(row.icir)
    assert metrics.loc[("0001", 3, "Unseen")].rank_ic == -1
    assert set(result["exclusions"].reason) == {"insufficient_samples"}
    assert result["coverage"].excluded_months.eq(1).all()
    assert all(result[name].empty for name in ["trades", "equity", "summary", "annual"])


def test_factor_returns_weight_valid_months_equally(tmp_path):
    dates = pd.to_datetime(['2025-01-02', '2025-01-03', '2025-02-03', '2025-02-04', '2025-02-05', '2025-02-06'])
    labels = pd.DataFrame(dict(date=dates, symbol='X', horizon=1, entry=dates + pd.Timedelta(days=1),
                               exit=dates + pd.Timedelta(days=2), actual=[1., 3., 10., 20., 30., 40.]))
    signals = labels[['date', 'symbol', 'horizon']].assign(
        available_at='', score=[1., 2., 100., 200., 300., 400.], model_id='A', fold='f')
    row = evaluate(tmp_path, signals, labels)['metrics'].iloc[0]
    assert row.low_return == pytest.approx(8.)
    assert row.high_return == pytest.approx(19.)
    assert row.factor_return == pytest.approx(11.)


def test_group_counts_exclude_incomplete_months(tmp_path):
    dates = pd.to_datetime(["2025-01-02", "2025-01-03", "2025-02-03", "2025-02-04",
                            "2025-02-05", "2025-02-06"])
    labels = pd.DataFrame(dict(date=dates, symbol="X", horizon=1, entry=dates + pd.Timedelta(days=1),
                               exit=dates + pd.Timedelta(days=2), actual=[1., 3., 10., 20., 30., 40.]))
    signals = labels[["date", "symbol", "horizon"]].assign(
        available_at="", score=[1., 2., 1., 1., 1., 2.], model_id="A", fold="f")
    result = evaluate(tmp_path, signals, labels)
    groups = result["groups"].set_index("group")
    assert groups.loc["low", "n"] == groups.loc["high", "n"] == 1
    assert groups.loc["low", "mean_return"] == 1.
    assert groups.loc["high", "mean_return"] == 3.
    assert result["metrics"].iloc[0].factor_return == 2.


def test_common_months_and_missing_pairs(tmp_path, forecasts):
    signals, labels = forecasts
    signals.loc[[5, 6], "score"] = 0.
    result = evaluate(tmp_path, signals.drop(9), labels)
    assert result["metrics"].valid_months.tolist() == [1, 1]
    assert result["metrics"].n.tolist() == [4, 4]
    assert set(result["exclusions"].reason) == {
        "constant_score", "peer_constant_score", "missing_signal", "unpaired"}
    assert result["coverage"].missing_signal.sum() == 1
    result = evaluate(tmp_path, signals, labels.drop(4))
    assert result["coverage"].missing_label.sum() == 2
    assert result["metrics"].n.tolist() == [4, 4]


def test_short_labels_and_availability(tmp_path, forecasts):
    signals, labels = forecasts
    signals.loc[0, "available_at"] = "2025-01-08T12:34:56+03:00"
    labels = labels.drop(columns=["symbol", "horizon"])
    result = evaluate(tmp_path, signals, labels)
    assert result["metrics"].known_times.sum() == 1
    assert result["summary"].empty
    with pytest.raises(ValueError, match="multiple series"):
        evaluate(tmp_path, pd.concat([signals, signals.assign(symbol="I2")]), labels)


def test_definition_and_version(tmp_path, forecasts):
    signals, labels = forecasts
    labels = labels.assign(label_version="v1", return_definition="open/open")
    assert evaluate(tmp_path, signals, labels)["labels"].label_version.eq("v1").all()
    labels.loc[0, "label_version"] = "v2"
    with pytest.raises(ValueError, match="inconsistent"):
        evaluate(tmp_path, signals, labels)


@pytest.mark.parametrize("side,column,value", [
    (0, "score", "not-a-number"), (0, "horizon", 0), (0, "model_id", " "),
    (0, "fold", ""), (0, "available_at", "2025-01-08T18:00:00"),
    (1, "actual", "bad-text"), (1, "exit", "2025-01-08"),
    (1, "entry", "2025-01-10"), (1, "date", "2025-02-30"),
])
def test_bad_cell(tmp_path, forecasts, side, column, value):
    forecasts[side][column] = forecasts[side][column].astype(object)
    forecasts[side].loc[0, column] = value
    with pytest.raises(ValueError):
        evaluate(tmp_path, *forecasts)


@pytest.mark.parametrize("side,column,value", [
    (0, "score", np.nan), (0, "score", np.inf), (0, "score", -np.inf),
    (1, "actual", np.nan), (1, "actual", np.inf),
])
def test_nonfinite_values_drop_with_exclusions(tmp_path, forecasts, side, column, value):
    signals, labels = forecasts
    clean_signals = signals.copy()
    clean_labels = labels.copy()
    if side == 0:
        signals.loc[0, "score"] = value
    else:
        labels.loc[0, "actual"] = value
    result = evaluate(tmp_path, signals, labels)
    assert "icir" in result["metrics"]
    assert result["metrics"].rank_ic.notna().all()
    nonfinite = result["exclusions"].query("reason == 'non_finite_pair'")
    expected_models = {"NA"} if side == 0 else {"NA", "Unseen"}
    assert set(nonfinite.model_id) == expected_models
    assert (nonfinite.date == signals.date.iloc[0]).all()
    assert len(nonfinite) == len(expected_models)
    day = signals.date.iloc[0]
    clean = evaluate(tmp_path / "clean", clean_signals.loc[clean_signals.date != day].reset_index(drop=True),
                     clean_labels.loc[clean_labels.date != day].reset_index(drop=True))
    for key in ("n", "mae", "hits", "hit_rate", "rank_ic", "low_return", "high_return"):
        np.testing.assert_allclose(result["metrics"][key], clean["metrics"][key], equal_nan=True)
    assert result["metrics"].n.tolist() == [4, 4]


def test_grouping_options_and_unknown_option(tmp_path):
    dates = pd.to_datetime(["2025-01-02", "2025-01-03", "2025-02-03",
                            "2025-02-04", "2025-02-05", "2025-02-06"])
    labels = pd.DataFrame(dict(date=dates, symbol="AU", horizon=1, entry=dates + pd.Timedelta(days=1),
                               exit=dates + pd.Timedelta(days=2), actual=[1., 2., 10., 20., 30., 40.]))
    signals = labels[["date", "symbol", "horizon"]].assign(
        available_at="", score=[1., 2., 100., 200., 300., 400.], model_id="m", fold="f")
    eq = evaluate(tmp_path / "eq", signals, labels)
    signals_path = tmp_path / "signals.csv"
    labels_path = tmp_path / "labels.csv"
    signals.to_csv(signals_path, index=False)
    labels.to_csv(labels_path, index=False)
    from joseph_copilot.generic import run
    pooled = run(signals_path, labels_path, grouping="pooled")
    for key in ("rank_ic", "monthly_ic", "icir", "hit_rate", "mae"):
        left, right = eq["metrics"][key].iloc[0], pooled["metrics"][key].iloc[0]
        if key == "monthly_ic":
            assert left == right
        else:
            assert (np.isnan(left) and np.isnan(right)) or left == right
    assert (eq["metrics"].factor_return.iloc[0] != pooled["metrics"].factor_return.iloc[0]
            or eq["groups"].mean_return.iloc[0] != pooled["groups"].mean_return.iloc[0])
    with pytest.raises(ValueError, match="grouping"):
        run(signals_path, labels_path, grouping="tercile")


def test_wrong_keys_and_duplicates(tmp_path, forecasts):
    signals, labels = forecasts
    for left, right in [(pd.concat([signals, signals]), labels), (signals, pd.concat([labels, labels]))]:
        with pytest.raises(ValueError, match="duplicate"):
            evaluate(tmp_path, left, right)
    with pytest.raises(ValueError, match="no matching labels"):
        evaluate(tmp_path, signals, labels.assign(horizon=8))


def test_unmatched_entire_series_does_not_mask_other_results(tmp_path, forecasts):
    signals, labels = forecasts
    result = evaluate(tmp_path, pd.concat([signals, signals.assign(symbol="orphan")]),
                      pd.concat([labels, labels.assign(symbol="unused")]))
    assert len(result["metrics"]) == 2
    assert set(result["metrics"].symbol) == {"0001"}
    assert result["exclusions"].reason.value_counts().to_dict() == {
        "missing_label": 10, "no_signal_series": 5, "insufficient_samples": 2}
    assert result["coverage"].n_paired.tolist() == [5, 5, 0, 0]


def test_tied_scores_and_constant_targets(tmp_path, forecasts):
    signals, labels = forecasts
    signals.loc[[0, 1, 2], "score"] = 0.
    result = evaluate(tmp_path, signals, labels.assign(actual=0.))
    metrics = result["metrics"].set_index("model_id")
    assert metrics.valid_months.eq(0).all()
    assert metrics.rank_ic.isna().all() and metrics.icir.isna().all()
    assert metrics.loc["NA", "hits"] == 4
    assert result["groups"].query("model_id == 'NA'").n.tolist() == [0, 0]
    assert metrics.factor_return.isna().all()
    assert set(result["exclusions"].reason) == {"constant_label", "insufficient_samples"}


def test_disjoint_model_dates(tmp_path, forecasts):
    signals, labels = forecasts
    with pytest.raises(ValueError, match="common model dates"):
        evaluate(tmp_path, signals.iloc[[0, 1, 7, 8, 9]], labels)
