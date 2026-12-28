"""Script-free inline SVG charts for the offline signal report."""

from __future__ import annotations

import math
from html import escape

_W, _H = 760, 250
_LEFT, _RIGHT, _TOP, _BOTTOM = 58, 18, 16, 42
_PALETTE = ("#136a69", "#c2703d", "#5b5ea6", "#8a6d1f", "#9c3d54", "#3c7a3f")
_LOW_COLOR, _HIGH_COLOR = "#6b8ea3", "#c2703d"
_MAX_POINTS = 1200


def _finite(value) -> bool:
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def _color(index: int) -> str:
    return _PALETTE[index % len(_PALETTE)]


def _bounds(values, *, include_zero: bool, pad: float) -> tuple[float, float]:
    numbers = [float(v) for v in values if _finite(v)]
    if include_zero:
        numbers.append(0.0)
    if not numbers:
        return -1.0, 1.0
    scale = max(abs(v) for v in numbers) or 1.0
    if scale < 1e-200:
        low, high = min(numbers), max(numbers)
        if high - low < 1e-12:
            low, high = low - 0.5, high + 0.5
        span = (high - low) * pad
        return low - span, high + span
    low = min(v / scale for v in numbers)
    high = max(v / scale for v in numbers)
    if high - low < 1e-12:
        delta = max(0.5 / scale, 1e-12)
        low, high = low - delta, high + delta
    span = (high - low) * pad
    return (low - span) * scale, (high + span) * scale


def _fraction(value: float, low: float, high: float) -> float:
    scale = max(abs(low), abs(high))
    if scale == 0.0:
        return 0.5
    lo, hi = low / scale, high / scale
    span = hi - lo
    return 0.5 if span == 0.0 else (value / scale - lo) / span


def _y(value: float, low: float, high: float) -> float:
    return _H - _BOTTOM - _fraction(value, low, high) * (_H - _TOP - _BOTTOM)


def _x(index: int, count: int) -> float:
    return _LEFT + (_W - _LEFT - _RIGHT) * (index + 0.5) / max(1, count)


def _fmt(value: float, kind: str) -> str:
    if kind == "pct":
        if abs(value) >= 1e6:
            return f"{value:.3g}×100%"
        return f"{value * 100:.3g}%" if abs(value) >= 1e4 else f"{value * 100:.2f}%"
    return f"{value:.3g}" if abs(value) >= 1e6 else f"{value:.2f}"


def _y_axis(low: float, high: float, kind: str) -> str:
    scale = max(abs(low), abs(high)) or 1.0
    lo, hi = low / scale, high / scale
    step = (hi - lo) / 4
    out = []
    for i in range(5):
        position = lo + step * i
        value = position * scale
        if lo < 0 < hi and abs(position) < step * 0.35:
            continue
        y = _y(value, low, high)
        out.append(
            f'<path d="M{_LEFT} {y:.1f}H{_W - _RIGHT}" stroke="#e2eaee"/>'
            f'<text x="{_LEFT - 6}" y="{y + 4:.1f}" text-anchor="end" font-size="11">'
            f"{escape(_fmt(value, kind))}</text>"
        )
    if low < 0 < high:
        y = _y(0.0, low, high)
        out.append(
            f'<path d="M{_LEFT} {y:.1f}H{_W - _RIGHT}" stroke="#9fb3c0"/>'
            f'<text x="{_LEFT - 6}" y="{y + 4:.1f}" text-anchor="end" font-size="11">'
            f"{escape(_fmt(0.0, kind))}</text>"
        )
    return "".join(out)


def _x_labels(labels, positions, *, max_labels: int = 10) -> str:
    step = max(1, math.ceil(len(labels) / max_labels))
    y = _H - _BOTTOM + 18
    out = []
    for i, (label, x) in enumerate(zip(labels, positions)):
        if i % step != 0 and i != len(labels) - 1:
            continue
        anchor = "end" if x > _W - _RIGHT - 10 else "middle"
        out.append(
            f'<text x="{x:.1f}" y="{y}" text-anchor="{anchor}" font-size="11">{escape(str(label))}</text>'
        )
    return "".join(out)


def _legend(items) -> str:
    return (
        '<div class="legend">'
        + "".join(f'<span style="color:{color}">● {escape(str(label))}</span>' for label, color in items)
        + "</div>"
    )


def _figure(title, description, aria, body, legend="", note="") -> str:
    svg = f'<svg viewBox="0 0 {_W} {_H}" fill="#405c70" role="img" aria-label="{escape(aria)}">{body}</svg>'
    tail = f'<p class="chart-note">{escape(note)}</p>' if note else ""
    return (
        f'<figure class="chart"><figcaption><strong>{escape(title)}</strong>'
        f"<span>{escape(description)}</span></figcaption>{legend}{svg}{tail}</figure>"
    )


def _monthly_values(metrics) -> dict[str, dict[str, float]]:
    values = {}
    for row in metrics.itertuples():
        mapping = row.monthly_ic if isinstance(row.monthly_ic, dict) else {}
        values[row.model_id] = {str(k): float(v) for k, v in mapping.items() if _finite(v)}
    return values


def _monthly_bars(metrics, models, months) -> str:
    values = _monthly_values(metrics)
    low, high = _bounds((v for m in values.values() for v in m.values()), include_zero=True, pad=0.1)
    colors = {model: _color(i) for i, model in enumerate(models)}
    band = (_W - _LEFT - _RIGHT) / max(1, len(months))
    width = min(44.0, band * 0.8 / max(1, len(models)))
    body = [_y_axis(low, high, "num")]
    for j, month in enumerate(months):
        start = _LEFT + band * (j + 0.5) - width * len(models) / 2
        for k, model in enumerate(models):
            value = values.get(model, {}).get(month)
            if value is None:
                continue
            top, bottom = _y(value, low, high), _y(0.0, low, high)
            body.append(
                f'<rect x="{start + k * width:.1f}" y="{min(top, bottom):.1f}" '
                f'width="{max(1.0, width - 2):.1f}" height="{abs(bottom - top):.1f}" '
                f'fill="{colors[model]}" rx="2"/>'
            )
    positions = [_LEFT + band * (j + 0.5) for j in range(len(months))]
    body.append(_x_labels(months, positions))
    legend = _legend([(model, colors[model]) for model in models])
    return _figure(
        "月度 Rank IC 柱状图",
        "每根柱是一个有效月份在共同样本上的 Rank IC；某模型缺失的月份不补零。",
        "月度 Rank IC 柱状图",
        "".join(body),
        legend,
    )


def _cumulative_ic(metrics, models, months) -> str:
    values = _monthly_values(metrics)
    series = {}
    for model in models:
        total, points = 0.0, []
        for j, month in enumerate(months):
            if month in values.get(model, {}):
                total += values[model][month]
                points.append((j, total))
        if points:
            series[model] = points
    if not series:
        return ""
    low, high = _bounds((v for pts in series.values() for _, v in pts), include_zero=True, pad=0.12)
    colors = {model: _color(i) for i, model in enumerate(models)}
    body = [_y_axis(low, high, "num")]
    for model, points in series.items():
        coords = " ".join(f"{_x(j, len(months)):.1f},{_y(v, low, high):.1f}" for j, v in points)
        body.append(f'<polyline points="{coords}" fill="none" stroke="{colors[model]}" stroke-width="2.5"/>')
        for j, v in points:
            body.append(
                f'<circle cx="{_x(j, len(months)):.1f}" cy="{_y(v, low, high):.1f}" r="3" '
                f'fill="{colors[model]}"/>'
            )
    body.append(_x_labels(months, [_x(j, len(months)) for j in range(len(months))]))
    legend = _legend([(model, colors[model]) for model in models if model in series])
    return _figure(
        "累计 Rank IC 曲线",
        "按有效月份顺序把月度 Rank IC 逐月相加，仅用于观察方向与稳定性，不是年化指标或交易收益。",
        "累计 Rank IC 曲线",
        "".join(body),
        legend,
    )


def _group_bars(metrics, groups, models) -> str:
    lookup = {}
    for row in groups.itertuples():
        if row.group in ("low", "high") and _finite(row.mean_return):
            lookup[(row.model_id, row.group)] = float(row.mean_return)
    if not lookup:
        return ""
    low, high = _bounds(lookup.values(), include_zero=True, pad=0.16)
    band = (_W - _LEFT - _RIGHT) / max(1, len(models))
    width = min(70.0, band * 0.3)
    body = [_y_axis(low, high, "pct")]
    for j, model in enumerate(models):
        center = _LEFT + band * (j + 0.5)
        for offset, group, color in ((-1, "low", _LOW_COLOR), (1, "high", _HIGH_COLOR)):
            value = lookup.get((model, group))
            if value is None:
                continue
            cx = center + offset * (width / 2 + 3)
            top, bottom = _y(value, low, high), _y(0.0, low, high)
            body.append(
                f'<rect x="{cx - width / 2:.1f}" y="{min(top, bottom):.1f}" width="{width:.1f}" '
                f'height="{abs(bottom - top):.1f}" fill="{color}" rx="2"/>'
            )
            label_y = _y(value, low, high) + 14 if value < 0 else top - 6
            body.append(
                f'<text x="{cx:.1f}" y="{label_y:.1f}" text-anchor="middle" font-size="11">'
                f"{value * 100:+.2f}%</text>"
            )
    labels = [str(model) for model in models]
    body.append(_x_labels(labels, [_LEFT + band * (j + 0.5) for j in range(len(models))], max_labels=8))
    factors = []
    for row in metrics.itertuples():
        if _finite(row.factor_return):
            factors.append(f"{row.model_id} {float(row.factor_return) * 100:+.3f}%")
    note = "高减低：" + " ｜ ".join(factors) if factors else ""
    legend = _legend([("低组（信号弱）", _LOW_COLOR), ("高组（信号强）", _HIGH_COLOR)])
    return _figure(
        "高 / 低信号组平均收益对比",
        "按预测值分组后的平均实际收益；柱顶为组均值，高减低为两组之差。",
        "高低信号组平均收益对比柱状图",
        "".join(body),
        legend,
        note,
    )


def _paired_points(pairs):
    columns = ["date", "model_id", "score", "actual"]
    if pairs is None or pairs.empty:
        return pairs
    data = pairs[columns].copy()
    for column in ("score", "actual"):
        data[column] = data[column].astype(float)
    return data[data.score.map(_finite) & data.actual.map(_finite)]


def _common_points(pairs, models):
    """Keep only dates where every model has a finite paired sample."""
    data = _paired_points(pairs)
    if data is None or data.empty or not models:
        return data
    data = data[data.model_id.isin(models)]
    common = None
    for model in models:
        dates = set(data.loc[data.model_id == model, "date"])
        common = dates if common is None else common & dates
        if not common:
            return data.iloc[0:0]
    return data[data.date.isin(common)].sort_values(["date", "model_id"], kind="stable")


def _sample_by_date(data):
    """Subsample whole dates so every model keeps points on the kept dates."""
    dates = list(dict.fromkeys(data["date"]))
    if len(data) <= _MAX_POINTS:
        return data, ""
    if len(dates) <= 1:
        return data, f"共 {len(data)} 个配对点，为保留每个模型全部显示。"
    per_date = len(data) / len(dates)
    keep = max(1, int(_MAX_POINTS // max(1.0, per_date)))
    step = math.ceil(len(dates) / keep)
    chosen = dates[::step]
    sample = data[data.date.isin(chosen)]
    note = (
        f"共同样本共 {len(data)} 个配对点、{len(dates)} 个日期；"
        f"图中按日期均匀抽取 {len(chosen)} 个日期、{len(sample)} 个点，每个日期保留全部模型。"
    )
    return sample, note


def _scatter(pairs, models) -> str:
    data = _common_points(pairs, models)
    if data is None or data.empty:
        return ""
    sample, note = _sample_by_date(data)
    low_x, high_x = _bounds(sample.score, include_zero=False, pad=0.08)
    low_y, high_y = _bounds(sample.actual, include_zero=True, pad=0.12)
    colors = {model: _color(i) for i, model in enumerate(models)}
    body = [_y_axis(low_y, high_y, "pct")]
    scale_x = max(abs(low_x), abs(high_x)) or 1.0
    for i in range(5):
        value = (low_x / scale_x * (4 - i) + high_x / scale_x * i) / 4 * scale_x
        x = _LEFT + (_W - _LEFT - _RIGHT) * i / 4
        body.append(
            f'<path d="M{x:.1f} {_TOP}V{_H - _BOTTOM}" stroke="#eef3f6"/>'
            f'<text x="{x:.1f}" y="{_H - _BOTTOM + 18}" text-anchor="middle" font-size="11">'
            f"{value:.3g}</text>"
        )
    if low_x < 0 < high_x:
        x = _LEFT + (_W - _LEFT - _RIGHT) * _fraction(0.0, low_x, high_x)
        body.append(f'<path d="M{x:.1f} {_TOP}V{_H - _BOTTOM}" stroke="#9fb3c0"/>')
    present = [model for model in models if (sample.model_id == model).any()]
    for model in present:
        rows = sample[sample.model_id == model]
        for row in rows.itertuples():
            cx = _LEFT + (_W - _LEFT - _RIGHT) * _fraction(row.score, low_x, high_x)
            body.append(
                f'<circle cx="{cx:.1f}" cy="{_y(row.actual, low_y, high_y):.1f}" r="3.2" '
                f'fill="{colors[model]}" fill-opacity="0.55"/>'
            )
    legend = _legend([(model, colors[model]) for model in present])
    return _figure(
        "信号值与未来收益散点",
        "每个点是一个模型在一个共同信号日的配对；横轴预测值，纵轴实际收益。仅用于观察相关形状，不构成交易策略。",
        "信号值与未来收益散点图",
        "".join(body),
        legend,
        note,
    )


def _zscores(values) -> list[float]:
    """Standardise values without squaring large magnitudes directly."""
    numbers = [float(v) for v in values]
    count = len(numbers)
    mean = sum(v / count for v in numbers)
    centered = [v - mean for v in numbers]
    peak = max(abs(v) for v in centered)
    if peak == 0.0:
        return [0.0] * count
    scaled = [v / peak for v in centered]
    variance = sum(v * v for v in scaled) / count
    if peak <= 1e150 and variance * peak * peak <= 1e-24:
        return [0.0] * count
    scale = math.sqrt(variance)
    if scale == 0.0:
        return [0.0] * count
    return [v / scale for v in scaled]


def _timeseries(pairs, models) -> str:
    data = _common_points(pairs, models)
    if data is None or data.empty:
        return ""
    table = data.pivot(index="date", columns="model_id", values="score").sort_index()
    actual = data.groupby("date")["actual"].mean().reindex(table.index)
    dates = list(table.index)
    if len(dates) < 2:
        return ""
    actual_z = _zscores(actual.tolist())
    lines: list[tuple[str, str, list[float], str | None]] = [("实际收益", "#7d8f9c", actual_z, "6 4")]
    for model in models:
        lines.append((model, _color(models.index(model)), _zscores(table[model].tolist()), None))
    y_low, y_high = _bounds((v for _, _, values, _ in lines for v in values), include_zero=True, pad=0.12)
    positions = [_LEFT + (_W - _LEFT - _RIGHT) * j / (len(dates) - 1) for j in range(len(dates))]
    body = [_y_axis(y_low, y_high, "num")]
    for label, color, values, dash in lines:
        coords = " ".join(f"{x:.1f},{_y(v, y_low, y_high):.1f}" for x, v in zip(positions, values))
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
        body.append(f'<polyline points="{coords}" fill="none" stroke="{color}" stroke-width="2"{dash_attr}/>')
    body.append(_x_labels([str(d)[:10] for d in dates], positions, max_labels=6))
    legend = _legend([(label, color) for label, color, _, _ in lines])
    return _figure(
        "信号与未来收益时间序列",
        "只使用所有模型都有预测和标签的共同日期，各模型均显示；各行先标准化为均值 0、标准差 1 再同轴比较，仅反映形状是否同步，不代表收益预测或实盘表现。",
        "信号与未来收益标准化时间序列",
        "".join(body),
        legend,
    )


def render_charts(metrics, groups, pairs) -> str:
    """Return the built-in chart block for one symbol and horizon group."""
    models = list(metrics.model_id)
    months = sorted(
        {str(month) for mapping in metrics.monthly_ic if isinstance(mapping, dict) for month in mapping}
    )
    charts = []
    if months:
        charts.append(_monthly_bars(metrics, models, months))
        charts.append(_cumulative_ic(metrics, models, months))
    if groups is not None and not groups.empty:
        charts.append(_group_bars(metrics, groups, models))
    if pairs is not None and not pairs.empty:
        charts.append(_scatter(pairs, models))
        charts.append(_timeseries(pairs, models))
    return "".join(charts)
