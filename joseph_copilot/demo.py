"""Deterministic synthetic forecast/label pair for the offline demo.

The demo runs the same paired evaluation as user-supplied data, on signals and
labels built here from a fixed sine/cosine price series. No market data, no
randomness, no optional dependency: reruns produce identical inputs.
"""
import numpy as np
import pandas as pd


def synthetic_pair():
    """Return (signals, labels) as CSV-ready frames for two lagged demo models."""
    days = pd.bdate_range("2025-03-03", periods=66)
    t = np.arange(len(days))
    prices = 2500 + 24 * np.sin(t / 5) + 15 * np.cos(t / 2)
    dates = days[:-6]
    labels = pd.DataFrame({
        "date": dates.strftime("%Y-%m-%d"),
        "entry": days[1:-5].strftime("%Y-%m-%d"),
        "exit": days[6:].strftime("%Y-%m-%d"),
        "actual": (prices[6:] - prices[1:-5]) / prices[1:-5],
    })
    trend = pd.Series(prices).pct_change(3).fillna(0).iloc[:-6]
    signals = pd.DataFrame({
        "date": dates.strftime("%Y-%m-%d"),
        "available_at": (dates.tz_localize("Asia/Shanghai") + pd.Timedelta(hours=18)).astype(str),
        "symbol": "DEMO",
        "score": trend.to_numpy(),
        "horizon": 5,
        "model_id": "demo_trend",
        "fold": dates.to_period("W-SUN").astype(str),
    })
    signals = pd.concat(
        [signals, signals.assign(model_id="demo_reversal", score=-signals.score)],
        ignore_index=True,
    )
    return signals, labels
