"""Paired time-series diagnostics on independent, user-supplied decimal returns."""
import csv
from pathlib import Path

import numpy as np
import pandas as pd

from .factor import evaluate_factor
from .metrics import icir

_SERIES = ["symbol", "horizon"]
_SIGNAL = ["date", "available_at", "symbol", "score", "horizon", "model_id", "fold"]
_LABEL = ["date", "entry", "exit", "actual"]
_PROVENANCE = ["return_definition", "label_version"]


def _read(path, *, series=None):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        try:
            header = next(reader, [])
            rows = list(reader)
        except csv.Error as exc:
            raise ValueError(f"malformed CSV: {exc}") from exc
    if not rows or not header or len(header) != len(set(header)) or any(len(r) != len(header) for r in rows):
        raise ValueError("expected nonempty CSV with distinct columns and consistent row width")
    data = pd.DataFrame(rows, columns=header)
    if series is None:
        columns, value = _SIGNAL, "score"
    else:
        columns, value = _LABEL + _SERIES, "actual"
        if "label_version" in header or "return_definition" in header:
            columns += _PROVENANCE
        if set(header) == set(columns) - set(_SERIES):
            if len(series) != 1:
                raise ValueError("labels require symbol and horizon for multiple series")
            for field in _SERIES:
                data[field] = str(series.iloc[0][field])
    if set(data.columns) != set(columns):
        raise ValueError(f"expected columns {columns}")
    for field in ("symbol", "model_id", "fold", *_PROVENANCE):
        if field in data and not data[field].map(lambda x: bool(x) and x == x.strip() and x.isprintable()).all():
            raise ValueError(f"expected nonempty printable {field} without surrounding whitespace")
    if not data.horizon.str.fullmatch("[1-9][0-9]*").all():
        raise ValueError("expected positive integer horizon")
    data["horizon"] = pd.to_numeric(data.horizon)
    for field in ("date", "entry", "exit"):
        if field in data:
            valid = data[field].str.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
            if not valid.all():
                bad = data.loc[~valid, [field]].head(5)
                raise ValueError(f"expected YYYY-MM-DD for {field}; offending rows: "
                                 + str(bad.to_dict("index")))
            try:
                data[field] = pd.to_datetime(data[field], format="%Y-%m-%d")
            except ValueError:
                mask = pd.to_datetime(data[field], format="%Y-%m-%d", errors="coerce").isna()
                bad = data.loc[mask, [field]].head(5)
                raise ValueError(f"invalid calendar date for {field}; offending rows: "
                                 + str(bad.to_dict("index"))) from None
    data[value] = pd.to_numeric(data[value]).astype(float)
    if not np.isfinite(data[value]).all():
        raise ValueError(f"expected finite {value}")
    keys = _SERIES + ["date"]
    if series is None:
        keys.append("model_id")
        times = data.available_at.replace("", pd.NA)
        if not times.str.fullmatch(r".+[T ][0-9]{2}:[0-9]{2}.*(?:Z|[+-][0-9]{2}:?[0-9]{2})", na=True).all():
            raise ValueError("available_at requires ISO timestamps with a timezone or blank")
        data["available_at"] = pd.to_datetime(times, format="ISO8601", utc=True)
    elif not ((data.date < data.entry) & (data.entry < data.exit)).all():
        bad = data.loc[~((data.date < data.entry) & (data.entry < data.exit)), ["date", "entry", "exit"]]
        raise ValueError("expected date < entry < exit; offending rows: "
                         + str(bad.head(5).astype(str).to_dict("records")))
    if data.duplicated(keys).any():
        offenders = data.loc[data.duplicated(keys, keep=False), keys].drop_duplicates()
        raise ValueError(f"duplicate {value} keys {keys}: "
                         + str(offenders.head(5).astype(str).to_dict("records")))
    data = data.sort_values(keys, ignore_index=True)
    if series is not None:
        grouped = data.groupby(_SERIES)
        if "label_version" in data and (grouped[_PROVENANCE].nunique() > 1).any().any():
            raise ValueError("inconsistent return_definition or label_version in a series")
        if (grouped[["entry", "exit"]].diff() <= pd.Timedelta(0)).any().any():
            mask = (grouped[["entry", "exit"]].diff() <= pd.Timedelta(0)).any(axis=1)
            bad = data.loc[mask, ["symbol", "horizon", "date", "entry", "exit"]].head(5)
            raise ValueError("out-of-order label entry or exit; offending rows: "
                             + str(bad.astype(str).to_dict("records")))
    return data


def _paired(data, target, identity, exclusions, coverage):
    """Pair within a series only. Retain an audit trail for each missing key."""
    scores = data.pivot(index="date", columns="model_id", values="score")
    common = scores.dropna().index.intersection(target.index)
    actual = target.actual.reindex(common)
    monthly, samples = {}, {}
    for model, values in scores.items():
        key = dict(identity, model_id=model)
        dates = values.dropna().index
        missing = dates.difference(target.index)
        absent = target.index.difference(dates)
        unpaired = dates.intersection(target.index).difference(common)
        for reason, gaps in (("missing_label", missing), ("missing_signal", absent), ("unpaired", unpaired)):
            exclusions.extend(dict(key, date=day, reason=reason) for day in gaps)
        coverage.append(dict(key, n_signals=len(dates), n_labels=len(target), n_paired=len(common),
                             missing_label=len(missing), missing_signal=len(absent), unpaired=len(unpaired),
                             excluded_months=0))
        if common.empty:
            continue
        sample = pd.DataFrame({"timestamp": common, "score": values.loc[common], "forward_return": actual})
        samples[model] = sample
        _, periods = evaluate_factor(sample, mode="time_series")
        monthly[model] = periods.set_index("period").rank_ic
    if not samples:
        return
    ic = pd.DataFrame(monthly)
    valid = ic.dropna()
    for item in coverage[-len(samples):]:
        item["excluded_months"] = len(ic) - len(valid)
    for model, sample in samples.items():
        key = dict(identity, model_id=model)
        for month in ic.index.difference(valid.index):
            rows = sample.loc[sample.timestamp.dt.strftime("%Y-%m") == month]
            if len(rows) < 2:
                reason = "insufficient_samples"
            elif rows.forward_return.nunique() < 2:
                reason = "constant_label"
            elif rows.score.nunique() < 2:
                reason = "constant_score"
            else:
                reason = "peer_constant_score"
            exclusions.append(dict(key, date=rows.timestamp.iloc[0], reason=reason))
        yield key, sample.score, actual, valid[model]


def run(signals_path, labels_path):
    """Evaluate matched dates per series using descriptive within-month score groups."""
    signals = _read(signals_path)
    labels = _read(labels_path, series=signals[_SERIES].drop_duplicates())
    targets = {key: rows.set_index("date") for key, rows in labels.groupby(_SERIES)}
    metrics, groups, coverage, exclusions = [], [], [], []
    for pair, data in signals.groupby(_SERIES):
        identity = dict(zip(_SERIES, pair, strict=True))
        target = targets.pop(pair, None)
        if target is None:
            target = labels.iloc[:0].set_index("date")
        known = data.pivot(index="date", columns="model_id", values="available_at")
        for key, scores, actual, monthly in _paired(data, target, identity, exclusions, coverage):
            model = key["model_id"]
            n = len(actual)
            period = actual.index.strftime("%Y-%m")
            valid = pd.Series(period, index=actual.index).isin(monthly.index)
            grouped = scores.groupby(period)
            midpoint = (grouped.transform("size") + 1) / 2
            low = actual.where(valid & (grouped.rank(method="max") < midpoint))
            high = actual.where(valid & (grouped.rank(method="min") > midpoint))
            low_month = low.groupby(period).mean()
            high_month = high.groupby(period).mean()
            complete = low_month.notna() & high_month.notna()
            low_return = low_month[complete].mean()
            high_return = high_month[complete].mean()
            for name, returns, mean in (("low", low, low_return), ("high", high, high_return)):
                groups.append(dict(key, group=name, n=int(returns[complete.reindex(period).to_numpy()].count()),
                                   mean_return=mean))
            hits = int(((scores > 0) == (actual > 0)).sum())
            timed = int(known.loc[actual.index, model].count())
            metrics.append(dict(key, n=n, known_times=timed, diagnostic=True,
                                mae=(scores - actual).abs().mean(), hits=hits, hit_rate=hits / n,
                                valid_months=len(monthly), rank_ic=monthly.mean(),
                                monthly_ic=monthly.to_dict(), icir=icir(monthly.to_dict()),
                                low_return=low_return, high_return=high_return,
                                factor_return=high_return - low_return))
    for (symbol, horizon), target in targets.items():
        exclusions.extend(dict(symbol=symbol, horizon=horizon, model_id="", date=day, reason="no_signal_series")
                          for day in target.index)
    if not metrics:
        raise ValueError("no matching labels on common model dates; check date, symbol and horizon")
    return {
        "metrics": pd.DataFrame(metrics), "groups": pd.DataFrame(groups), "signals": signals,
        "labels": labels, "coverage": pd.DataFrame(coverage),
        "exclusions": pd.DataFrame(exclusions, columns=[*_SERIES, "date", "model_id", "reason"]),
        **{name: pd.DataFrame() for name in ("trades", "equity", "summary", "annual")},
    }
