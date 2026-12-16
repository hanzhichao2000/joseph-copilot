"""Retrospective factor diagnostics. All returns are fractions before costs."""
import numpy as np
import pandas as pd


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
    """Return a summary dict and per-period DataFrame for one factor/horizon.

    Supply timestamp, score and forward_return. Cross sections require symbol.
    Time series and event strengths use one symbol and Shanghai calendar months.
    Events require direction (+1/-1) and rank absolute strength against signed
    returns. Other modes use raw returns for IC and spread, sign(score) for
    directional returns. Nonfinite score/return pairs are omitted.

    IC and high-minus-low spread average valid periods equally. ICIR uses the
    unannualized sample deviation. Directional means weight observations equally.
    """
    if mode not in ("cross_sectional", "time_series", "event_strength"):
        raise ValueError("unknown factor mode")
    cross = mode == "cross_sectional"
    event = mode == "event_strength"
    required = {"timestamp", "score", "forward_return"}
    if cross:
        required.add("symbol")
    if event:
        required.add("direction")
    if not samples.columns.is_unique or not required.issubset(samples):
        raise ValueError(f"expected columns {sorted(required)}")
    data = samples.reset_index(drop=True)
    data["timestamp"] = _local(pd.DatetimeIndex(data.timestamp))
    if "symbol" in data and (data.symbol.isna().any() or (not cross and data.symbol.nunique() > 1)):
        raise ValueError("expected known symbols and one symbol per series")
    if data.duplicated(["timestamp", "symbol"] if cross else ["timestamp"]).any():
        raise ValueError("duplicate observation")
    score = data.score.astype(float)
    actual = data.forward_return.astype(float)
    if event:
        if not data.direction.isin([-1, 1]).all():
            raise ValueError("expected direction +1 or -1")
        score = score.abs()
        actual = actual * data.direction.astype(float)
    period = data.timestamp if cross else data.timestamp.dt.strftime("%Y-%m")
    pairs = pd.DataFrame({"period": period, "score": score, "actual": actual,
                              "signed": actual if event else np.sign(score) * actual})
    pairs = pairs.loc[np.isfinite(score) & np.isfinite(actual)]
    groups = pairs.groupby("period")
    periods = groups.agg(events=("score", "size"), directional_bps=("signed", "mean"))
    periods["directional_bps"] *= 10000

    ranks = groups[["score", "actual"]].rank()
    centered = ranks - ranks.groupby(pairs.period).transform("mean")
    product = (centered.score * centered.actual).groupby(pairs.period).sum()
    squares = centered.pow(2).groupby(pairs.period).sum()
    periods["rank_ic"] = product / np.sqrt(squares.score * squares.actual)

    midpoint = (groups.score.transform("size") + 1) / 2
    low = pairs.actual.where(groups.score.rank(method="max") < midpoint)
    high = pairs.actual.where(groups.score.rank(method="min") > midpoint)
    periods["spread_bps"] = (high.groupby(pairs.period).mean() - low.groupby(pairs.period).mean()) * 10000
    ic = periods.rank_ic
    deviation = ic.std() if ic.nunique() > 1 else np.nan
    summary = {"events": len(pairs), "valid_periods": int(ic.count()), "rank_ic": ic.mean(),
                   "icir": ic.mean() / deviation if deviation > 0 else np.nan,
                   "spread_bps": periods.spread_bps.mean(), "directional_bps": pairs.signed.mean() * 10000}
    return summary, periods.reset_index()
