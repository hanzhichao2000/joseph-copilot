import subprocess
import sys

import pandas as pd
import pytest

from joseph_copilot import generic
from joseph_copilot.signal_report import render_signal_report


def test_report_charts_handle_long_model_names_and_single_month(tmp_path):
    dates = pd.to_datetime(["2025-01-02", "2025-01-03", "2025-01-06", "2025-01-07"])
    labels = pd.DataFrame(
        {
            "date": dates,
            "symbol": "X",
            "horizon": 1,
            "entry": dates + pd.Timedelta(days=1),
            "exit": dates + pd.Timedelta(days=2),
            "actual": [-0.02, 0.03, 0.01, -0.04],
        }
    )
    model = "a-very-long-model-name-that-should-not-be-truncated"
    signals = labels[["date", "symbol", "horizon"]].assign(
        available_at="", score=[0.1, 0.2, 0.3, 0.4], model_id=model, fold="2025-W01"
    )
    directory = tmp_path / "inputs"
    directory.mkdir()
    signals.to_csv(directory / "signals.csv", index=False)
    labels.to_csv(directory / "labels.csv", index=False)
    result = generic.run(directory / "signals.csv", directory / "labels.csv")
    report = render_signal_report(result, demo=False, source_sha256="0" * 64)
    assert model in report
    assert report.count("<svg") == 5
    assert "SYNTHETIC — workflow check only" not in report
    assert "<script" not in report


def _paired_inputs(tmp_path, dates, model_dates):
    labels = pd.DataFrame(
        {
            "date": dates,
            "symbol": "X",
            "horizon": 1,
            "entry": dates + pd.Timedelta(days=1),
            "exit": dates + pd.Timedelta(days=2),
            "actual": [((i % 7) - 3) / 100 for i in range(len(dates))],
        }
    )
    rows = []
    for model, covered in model_dates.items():
        for i, day in enumerate(covered):
            score = ((i * (2 if model.endswith("A") else 3)) % 11 - 5) / 10
            rows.append(
                {
                    "date": day,
                    "symbol": "X",
                    "horizon": 1,
                    "available_at": "",
                    "score": score,
                    "model_id": model,
                    "fold": "2025-W01",
                }
            )
    signals = pd.DataFrame(rows)
    directory = tmp_path / "inputs"
    directory.mkdir()
    signals.to_csv(directory / "signals.csv", index=False)
    labels.to_csv(directory / "labels.csv", index=False)
    result = generic.run(directory / "signals.csv", directory / "labels.csv")
    return result, render_signal_report(result, demo=False, source_sha256="0" * 64)


def _figure(report, caption):
    for chunk in report.split('<figure class="chart">')[1:]:
        figure = chunk.split("</figure>", 1)[0]
        if caption in figure:
            return figure
    raise AssertionError(f"missing chart: {caption}")


def test_scatter_sampling_keeps_every_model(tmp_path):
    dates = pd.date_range("2024-01-01", periods=601, freq="D")
    result, report = _paired_inputs(tmp_path, dates, {"modelA": dates, "modelB": dates})
    assert (result["metrics"]["n"] == 601).all()
    scatter = _figure(report, "信号值与未来收益散点")
    assert "modelA" in scatter and "modelB" in scatter
    assert 'fill="#136a69"' in scatter and 'fill="#c2703d"' in scatter
    assert "每个日期保留全部模型" in scatter


def test_charts_use_common_sample_and_show_short_coverage_model(tmp_path):
    dates = pd.date_range("2025-01-01", periods=20, freq="D")
    result, report = _paired_inputs(
        tmp_path, dates, {"modelA": dates, "modelB": dates[:10]}
    )
    assert (result["metrics"]["n"] == 10).all()
    scatter = _figure(report, "信号值与未来收益散点")
    assert scatter.count("<circle") == 20
    timeseries = _figure(report, "信号与未来收益时间序列")
    assert "modelA" in timeseries and "modelB" in timeseries
    assert 'stroke="#136a69"' in timeseries and 'stroke="#c2703d"' in timeseries
    assert timeseries.count("<polyline") == 3


def test_charts_survive_large_finite_scores(tmp_path):
    dates = pd.date_range("2025-02-01", periods=4, freq="D")
    labels = pd.DataFrame(
        {
            "date": dates,
            "symbol": "X",
            "horizon": 1,
            "entry": dates + pd.Timedelta(days=1),
            "exit": dates + pd.Timedelta(days=2),
            "actual": [-0.02, 0.03, 0.01, -0.04],
        }
    )
    signals = labels[["date", "symbol", "horizon"]].assign(
        available_at="",
        score=[-1e155, 1e155, -0.5e155, 0.5e155],
        model_id="huge",
        fold="2025-W05",
    )
    directory = tmp_path / "inputs"
    directory.mkdir()
    signals.to_csv(directory / "signals.csv", index=False)
    labels.to_csv(directory / "labels.csv", index=False)
    result = generic.run(directory / "signals.csv", directory / "labels.csv")
    report = render_signal_report(result, demo=False, source_sha256="0" * 64)
    assert report.count("<svg") == 5
    assert "inf" not in report.lower() and "nan" not in report.lower()


def test_cli_survives_constant_and_spanning_large_scores(tmp_path):
    dates = pd.date_range("2025-03-01", periods=4, freq="D")
    cases = {
        "constant": ([1e155] * 4, 2),
        "spanning": ([-1e308, -3e307, 3e307, 1e308], 5),
    }
    for name, (scores, svgs) in cases.items():
        directory = tmp_path / name
        directory.mkdir()
        labels = pd.DataFrame(
            {
                "date": dates,
                "symbol": "X",
                "horizon": 1,
                "entry": dates + pd.Timedelta(days=1),
                "exit": dates + pd.Timedelta(days=2),
                "actual": [-0.02, 0.03, 0.01, -0.04],
            }
        )
        signals = labels[["date", "symbol", "horizon"]].assign(
            available_at="", score=scores, model_id="huge", fold="2025-W09"
        )
        signals.to_csv(directory / "signals.csv", index=False)
        labels.to_csv(directory / "labels.csv", index=False)
        out = directory / "out"
        result = subprocess.run(
            [sys.executable, "-m", "joseph_copilot.copilot", "evaluate",
             str(directory / "signals.csv"), "--labels", str(directory / "labels.csv"),
             "--output", str(out)],
            capture_output=True, text=True,
        )
        assert result.returncode == 0, result.stderr
        assert (out / "metrics.csv").is_file()
        report = (out / "report.html").read_text(encoding="utf-8")
        assert report.count("<svg") == svgs
        scatter = _figure(report, "信号值与未来收益散点")
        assert scatter.count("<circle") == 4
        assert "nan" not in report.lower() and "inf" not in report.lower()


@pytest.mark.parametrize("damage", ["missing", "wrong_day"])
def test_report_uses_core_exclusions_and_detects_inconsistent_tables(tmp_path, damage):
    dates = pd.date_range("2025-01-01", periods=5)
    result, _ = _paired_inputs(tmp_path, dates, {"modelA": dates, "modelB": dates[:3]})
    excluded = result["exclusions"]
    if damage == "missing":
        result["exclusions"] = excluded.iloc[:0]
    else:
        # Both models still have three points, but on different dates.
        mask = (excluded.reason == "unpaired") & (excluded.date == dates[3])
        assert mask.sum() == 1
        excluded.loc[mask, "date"] = dates[2]
    with pytest.raises(ValueError, match="exclusions"):
        render_signal_report(result, demo=False, source_sha256="0" * 64)


def test_nonfinite_pairs_and_month_diagnostics_are_distinct(tmp_path):
    dates = pd.to_datetime(["2025-01-29", "2025-01-30", "2025-01-31", "2025-02-03"])
    _paired_inputs(tmp_path, dates, {"modelA": dates, "modelB": dates})
    source = tmp_path / "inputs" / "signals.csv"
    frame = pd.read_csv(source)
    frame.loc[0, "score"] = float("inf")
    frame.to_csv(source, index=False)
    result = generic.run(source, source.with_name("labels.csv"))
    assert {"non_finite_pair", "unpaired", "insufficient_samples"} <= set(result["exclusions"].reason)
    assert result["metrics"].n.tolist() == [3, 3]
    report = render_signal_report(result, demo=False, source_sha256="0" * 64)
    assert _figure(report, "信号值与未来收益散点").count("<circle") == 6
