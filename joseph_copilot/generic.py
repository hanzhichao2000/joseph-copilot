"""Paired time-series diagnostics on independent, user-supplied decimal returns."""
import csv
from pathlib import Path

import pandas as pd
from joseph_mini.experimental.signal_evaluation import TABLE_COLUMNS, evaluate_signals

_SERIES = ["symbol", "horizon"]
_SIGNAL = ["date", "available_at", "symbol", "score", "horizon", "model_id", "fold"]
_LABEL = ["date", "entry", "exit", "actual"]
_PROVENANCE = ["return_definition", "label_version"]


def _csv_frame(stream, *, line_numbers=None):
    """Read rectangular CSV without inferring an index or coercing identifiers."""
    reader = csv.reader(stream, strict=True)
    try:
        header = next(reader, [])
        rows = []
        start = reader.line_num + 1
        for row in reader:
            rows.append(row)
            if line_numbers is not None:
                line_numbers.append(start)
                start = reader.line_num + 1
    except csv.Error as exc:
        raise ValueError(f"malformed CSV: {exc}") from exc
    if not rows or not header or len(header) != len(set(header)) or any(len(r) != len(header) for r in rows):
        raise ValueError("expected nonempty CSV with distinct columns and consistent row width")
    return pd.DataFrame(rows, columns=header)


# Transition adapter wrapper; external callers migrate in a later group.
def _read(path, *, series=None):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        lines = []
        data = _csv_frame(stream, line_numbers=lines)
    header = data.columns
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
    # Preserve missing observations for Mini's common-date exclusion audit.
    values = data[value].replace("NaN", "")
    try:
        data[value] = pd.to_numeric(values).astype(float)
    except ValueError:
        for line, token in zip(lines, values, strict=True):
            try:
                pd.to_numeric([token])
            except ValueError:
                raise ValueError(
                    f"{Path(path).name} line {line}, column {value}: invalid number {token[:60]!r}"
                ) from None
        raise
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


def _table(records, columns):
    frame = pd.DataFrame(records, columns=columns)
    if frame.empty:
        return frame
    for col in ("date", "entry", "exit"):
        if col in frame:
            frame[col] = pd.to_datetime(frame[col]).astype("datetime64[us]")
    if "available_at" in frame:
        frame["available_at"] = pd.to_datetime(frame["available_at"], utc=True)
    return frame


def run(signals_path, labels_path, *, grouping="equal_month"):
    """Evaluate matched dates per series via the mini signal core."""
    signals = _read(signals_path)
    labels = _read(labels_path, series=signals[_SERIES].drop_duplicates())
    core = evaluate_signals(signals, labels, grouping=grouping)
    result = {}
    for name in ("metrics", "groups", "signals", "labels", "coverage", "exclusions"):
        columns = list(signals.columns) if name == "signals" else (
            list(labels.columns) if name == "labels" else TABLE_COLUMNS[name]
        )
        result[name] = _table(core[name], columns)
    for name in ("trades", "equity", "summary", "annual"):
        result[name] = pd.DataFrame()
    result["groups"].attrs["grouping"] = grouping
    return result
