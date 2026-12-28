import pandas as pd

from joseph_copilot import generic
from joseph_copilot.signal_report import render_signal_report


def test_report_charts_handle_long_model_names_and_single_month(tmp_path):
    dates = pd.to_datetime(["2025-01-02", "2025-01-03", "2025-01-06", "2025-01-07"])
    labels = pd.DataFrame({
        "date": dates, "symbol": "X", "horizon": 1,
        "entry": dates + pd.Timedelta(days=1), "exit": dates + pd.Timedelta(days=2),
        "actual": [-.02, .03, .01, -.04],
    })
    model = "a-very-long-model-name-that-should-not-be-truncated"
    signals = labels[["date", "symbol", "horizon"]].assign(
        available_at="", score=[.1, .2, .3, .4], model_id=model, fold="2025-W01")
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
