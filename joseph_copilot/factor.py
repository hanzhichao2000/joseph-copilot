"""Retrospective factor diagnostics. All returns are fractions before costs."""
import numpy as np
import pandas as pd
from joseph_mini.experimental.factor_evaluation import evaluate_factor as _core_evaluate_factor

_PERIOD_COLUMNS = ["period", "events", "directional_bps", "rank_ic", "spread_bps"]


def _local(index):
    if index.hasnans:
        raise ValueError("missing timestamps")
    if index.tz is not None:
        return index.tz_convert("Asia/Shanghai").tz_localize(None)
    return index


def forward_returns(bars, minutes):
    """Single-symbol 5-minute bars stamped at close, Shanghai local or aware.

    Enter at the next open and mark at the Nth close. Incomplete horizons,
    missing prices and session boundaries yield NaN on the original index.
    """
    if minutes not in (5, 15, 30, 60):
        raise ValueError("expected 5, 15, 30 or 60 minutes")
    if not isinstance(bars.index, pd.DatetimeIndex):
        raise TypeError("expected a DatetimeIndex")
    times = _local(bars.index)
    if not times.is_unique or not times.is_monotonic_increasing:
        raise ValueError("expected unique, increasing bar timestamps")
    if "symbol" in bars and bars.symbol.nunique(dropna=False) > 1:
        raise ValueError("expected one symbol")
    if not times.equals(times.floor("5min")):
        raise ValueError("expected bars on a 5-minute grid")
    minute = times.hour * 60 + times.minute
    in_session = ((575 <= minute) & (minute <= 690)) | ((785 <= minute) & (minute <= 900))
    prices = bars[["open", "close"]].astype(float)
    valid = pd.Series(in_session, index=prices.index) & (
        (prices > 0) & np.isfinite(prices)
    ).all(axis=1)
    n = int(minutes // 5)
    # On a strictly increasing grid, exact elapsed time rules out any missing bar.
    stamp = pd.Series(times, index=prices.index)
    complete = stamp.shift(-n) - stamp == pd.Timedelta(minutes=minutes)
    complete &= valid.rolling(n + 1).sum().shift(-n).eq(n + 1)
    return (prices.close.shift(-n) / prices.open.shift(-1) - 1).where(complete).rename("forward_return")


def evaluate_factor(samples, *, mode):
    """Return a summary dict and per-period DataFrame via the mini factor core.

    Supply timestamp, score and forward_return. Cross sections require symbol.
    Time series and event strengths use one symbol and Shanghai calendar months.
    Events require direction (+1/-1) and rank absolute strength against signed
    returns. Nonfinite score/return pairs are dropped and counted by the core.
    ICIR uses unannualized sample deviation with a 1e-12 noise floor.
    """
    result = _core_evaluate_factor(samples, mode=mode)
    periods = pd.DataFrame(result.periods, columns=_PERIOD_COLUMNS)
    if periods.empty:
        periods = periods.astype({
            "period": "datetime64[us]" if mode == "cross_sectional" else "str",
            "events": "int64", "directional_bps": "float64",
            "rank_ic": "float64", "spread_bps": "float64",
        })
    return dict(result.summary), periods
