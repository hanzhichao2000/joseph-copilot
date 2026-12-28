"""Frictionless ideal-portfolio evaluation delegated to the Mini experimental core."""
import csv
import json
from dataclasses import replace
from hashlib import sha256
from html import escape
from pathlib import Path

import numpy as np
import pandas as pd
from joseph_mini.experimental.analytics import evaluate_equal_weight as _core_equal_weight
from joseph_mini.experimental.analytics import evaluate_portfolio as _core_portfolio

from .strategy import StrategyEvaluation, evaluate_nav

METHODS = ("weights", "equal_weight")
_FILES = {
    "weights": ("weights.csv", "returns.csv"),
    "equal_weight": ("eligible.csv", "levels.csv"),
}
_MODE = "frictionless"
_STYLE = """
.portfolio-report{background:#f4f6f9;color:#173348;font:15px/1.65 system-ui,sans-serif;
 max-width:1080px;margin:auto;padding:2%;font-variant-numeric:tabular-nums}
.portfolio-report header,.portfolio-report section{background:white;border-radius:12px;padding:2%;margin-bottom:16px}
.portfolio-report header{background:#12394c;color:white}
.portfolio-report h1,.portfolio-report h2{margin:0 0 10px;color:inherit;font-weight:650;line-height:1.4}
.portfolio-report h2{font-size:20px}
.portfolio-report p{margin:10px 0;color:#465e70}
.portfolio-report strong{color:#8ce5d6;letter-spacing:1px}
.portfolio-report .scroll{overflow:auto;max-height:65vh}
.portfolio-report table{border-collapse:collapse;width:100%;white-space:nowrap;font-size:14px}
.portfolio-report th,.portfolio-report td{text-align:right;padding:9px;border-bottom:1px solid #e7edf1}
.portfolio-report th{position:sticky;top:0;color:#136a69;background:#eff8f7}
.portfolio-report svg{width:100%;display:block;min-width:520px}
"""


def _header(path):
    try:
        with path.open(newline="", encoding="utf-8-sig") as handle:
            header = next(csv.reader(handle), None)
    except UnicodeError as exc:
        raise ValueError(f"{path.name} 必须是 UTF-8 文本。") from exc
    if not header or not any(part.strip() for part in header):
        raise ValueError(f"{path.name} 为空或缺少表头；第一列必须是 date，后面是资产列。")
    if len(set(header)) != len(header):
        raise ValueError(f"{path.name} 表头存在重复列名。")
    if header[0] != "date":
        raise ValueError(f"{path.name} 的第一列必须是 date，收到 {header[0]!r}。")
    if len(header) < 2:
        raise ValueError(f"{path.name} 至少需要一个资产列。")
    return header


def _missing(path, label, method):
    hint = "--target portfolio" if method == "weights" else "--target portfolio --method equal_weight"
    raise ValueError(
        f"缺少 {label} 文件：{path}。理想组合需要配对的两个矩阵文件；请修正后重试 {hint}。"
    )


def _parse_dates(raw, label):
    text = raw.iloc[:, 0].astype("string")
    if text.isna().any() or (text.str.strip() == "").any():
        raise ValueError(f"{label} 的 date 列不能为空。")
    try:
        dates = pd.to_datetime(text, errors="raise", format="mixed")
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} 的 date 列无法解析为日期：{exc}") from exc
    if dates.isna().any():
        raise ValueError(f"{label} 的 date 列含缺失日期。")
    if dates.duplicated().any():
        raise ValueError(f"{label} 的 date 列有重复日期。")
    if not dates.is_monotonic_increasing:
        raise ValueError(f"{label} 的 date 列必须严格递增。")
    return pd.DatetimeIndex(dates)


def _read_numeric(path, label, method):
    path = Path(path)
    if not path.is_file():
        _missing(path, label, method)
    _header(path)
    try:
        raw = pd.read_csv(path, encoding="utf-8-sig")
    except pd.errors.ParserError as exc:
        raise ValueError(f"{label} 无法解析：{exc}") from exc
    dates = _parse_dates(raw, label)
    columns = {}
    for column in raw.columns[1:]:
        try:
            values = pd.to_numeric(raw[column], errors="raise").astype(float)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{label} 的列 {column!r} 含非数值：{exc}") from exc
        columns[column] = values.to_numpy()
    return pd.DataFrame(columns, index=dates)


def _read_eligible(path, label, method):
    path = Path(path)
    if not path.is_file():
        _missing(path, label, method)
    _header(path)
    try:
        raw = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except pd.errors.ParserError as exc:
        raise ValueError(f"{label} 无法解析：{exc}") from exc
    dates = _parse_dates(raw, label)
    allowed = {"true": True, "false": False, "1": True, "0": False}
    columns = {}
    for column in raw.columns[1:]:
        text = raw[column].astype(str).str.strip().str.lower()
        bad = ~text.isin(allowed.keys())
        if bad.any():
            value = raw.loc[bad, column].iloc[0]
            raise ValueError(f"{label} 的列 {column!r} 只能是 true 或 false，收到 {value!r}。")
        columns[column] = text.map(allowed).to_numpy(dtype=bool)
    return pd.DataFrame(columns, index=dates)


def _align(first, second, first_name, second_name):
    if not first.index.equals(second.index):
        raise ValueError(f"{first_name} 与 {second_name} 的 date 必须完全一致（顺序与数量相同）。")
    if set(first.columns) != set(second.columns):
        only_first = sorted(set(first.columns) - set(second.columns))
        only_second = sorted(set(second.columns) - set(first.columns))
        raise ValueError(
            f"{first_name} 与 {second_name} 的资产列必须一致；"
            f"仅 {first_name} 有 {only_first}，仅 {second_name} 有 {only_second}。"
        )
    return first, second[list(first.columns)]


def _finish(nav, index, name):
    if not isinstance(index, pd.DatetimeIndex) or index.hasnans or not index.is_unique \
            or not index.is_monotonic_increasing:
        raise ValueError("理想组合矩阵必须使用唯一且严格递增的 DatetimeIndex 日期索引。")
    series = pd.Series(np.asarray(nav, dtype=float), index=index, name=name)
    try:
        evaluation = evaluate_nav(series, name=name)
    except ValueError as exc:
        raise ValueError(f"理想组合净值无效：{exc}。请检查权重、收益、市值和日期输入。") from exc
    modes = {"as_booked": _MODE}
    return replace(
        evaluation,
        metrics=evaluation.metrics.replace({"mode": modes}),
        annual=evaluation.annual.replace({"mode": modes}),
        curves=evaluation.curves.replace({"mode": modes}),
    )


def evaluate_portfolio(weights: pd.DataFrame, returns: pd.DataFrame, *,
                       name="Ideal portfolio") -> StrategyEvaluation:
    """Frictionless unit NAV from long-only closing weights and close-to-close returns.

    Row t weights earn row t+1 returns; unallocated capital earns zero and
    returns of unheld assets may be missing. Fractional exposure is allowed and
    no costs, lots or cash constraints apply.
    """
    if not isinstance(weights, pd.DataFrame) or not isinstance(returns, pd.DataFrame):
        raise TypeError("expected DataFrame weights and returns")
    weights, returns = _align(weights, returns, "weights", "returns")
    try:
        nav = _core_portfolio(weights.to_numpy(dtype=float), returns.to_numpy(dtype=float))
    except ValueError as exc:
        raise ValueError(
            f"理想组合权重/收益输入无效：{exc}。"
            "请修正后重试 --target portfolio。"
        ) from exc
    return _finish(nav, weights.index, name)


def evaluate_equal_weight(eligible: pd.DataFrame, levels: pd.DataFrame, *,
                          name="Equal-weight ideal") -> StrategyEvaluation:
    """Frictionless unit NAV reset to equal weight at nonempty eligible rows.

    Rows are closing sessions; levels are total-return levels. Holdings drift
    between reviews; missing or non-positive marks are rejected.
    """
    if not isinstance(eligible, pd.DataFrame) or not isinstance(levels, pd.DataFrame):
        raise TypeError("expected DataFrame eligible and levels")
    eligible, levels = _align(eligible, levels, "eligible", "levels")
    try:
        nav = _core_equal_weight(eligible.to_numpy(), levels.to_numpy(dtype=float))
    except ValueError as exc:
        raise ValueError(
            f"理想组合等权输入无效：{exc}。"
            "请修正后重试 --target portfolio --method equal_weight。"
        ) from exc
    return _finish(nav, eligible.index, name)


def _resolve_inputs(source, method, returns, levels):
    if returns is not None and levels is not None:
        raise ValueError(
            "--returns 与 --levels 不能同时使用；weights 方法使用 --returns，"
            "equal_weight 方法使用 --levels。请修正后重试 --target portfolio。"
        )
    source = Path(source)
    if source.is_dir():
        if returns is not None or levels is not None:
            raise ValueError(
                "目录输入时直接从目录读取配对矩阵，不接受 --returns 或 --levels；"
                "请移除该参数后重试 --target portfolio。"
            )
        if method is None:
            found = [key for key, files in _FILES.items()
                     if all((source / name).is_file() for name in files)]
            if len(found) > 1:
                raise ValueError(
                    "目录同时包含 weights.csv/returns.csv 与 eligible.csv/levels.csv；"
                    "请用 --method weights 或 --method equal_weight 指定后重试。"
                )
            if not found:
                raise ValueError(
                    "目录中缺少理想组合输入：weights 方法需要 weights.csv 与 returns.csv；"
                    "equal_weight 方法需要 eligible.csv 与 levels.csv。"
                    "请修正后重试 --target portfolio。"
                )
            method = found[0]
        primary, secondary = _FILES[method]
        return method, source / primary, source / secondary
    if not source.is_file():
        raise ValueError(
            f"理想组合输入不存在：{source}。请传入矩阵 CSV 文件或包含配对矩阵的目录，"
            "然后重试 --target portfolio。"
        )
    if levels is not None and method is None:
        method = "equal_weight"
    method = method or "weights"
    if method == "weights":
        if returns is None or levels is not None:
            raise ValueError(
                "weights 方法需要 --returns returns.csv（或传入包含 weights.csv 和 returns.csv 的目录）；"
                "请补充后重试 --target portfolio。"
            )
        return method, source, returns
    if levels is None or returns is not None:
        raise ValueError(
            "equal_weight 方法需要 --levels levels.csv（或传入包含 eligible.csv 和 levels.csv 的目录）；"
            "请补全 --method equal_weight 与 --levels 后重试。"
        )
    return method, source, levels


def _date_text(value):
    stamp = pd.Timestamp(value)
    return stamp.strftime("%Y-%m-%d") if stamp == stamp.normalize() else stamp.isoformat()


def _fmt(value, spec):
    return "—" if pd.isna(value) else format(value, spec)


def _table(frame, labels, **formats):
    data = frame[list(labels)].copy()
    for key, spec in formats.items():
        data[key] = data[key].map(lambda value, spec=spec: _fmt(value, spec))
    html = data.rename(columns=labels).to_html(index=False, border=0, na_rep="—", escape=True)
    return f'<div class="scroll">{html}</div>'


def _nav_chart(curves):
    series = curves["nav"].astype(float)
    low, high = min(1.0, float(series.min())), max(1.0, float(series.max()))
    pad = max(1e-4, (high - low) * 0.12)
    low, high = low - pad, high + pad

    def y(value):
        return 190 - (value - low) / (high - low) * 170

    count = len(series)
    points = " ".join(
        f"{60 + i * 860 / max(1, count - 1):.1f},{y(value):.2f}"
        for i, value in enumerate(series)
    )
    grid = "".join(
        f'<path d="M60 {y(value):.1f}h860" stroke="#d5e0e6"/>'
        f'<text x="4" y="{y(value) + 5:.1f}">{value:.4f}</text>'
        for value in (high, 1.0, low)
    )
    start, end = escape(_date_text(curves["date"].iloc[0])), escape(_date_text(curves["date"].iloc[-1]))
    dot = f'<circle cx="60" cy="{y(series.iloc[0]):.2f}" r="4" fill="#136a69"/>' if count == 1 else ""
    return (f'<div class="scroll"><svg viewBox="0 0 960 220" role="img" aria-label="理想组合净值曲线">'
            f'{grid}<polyline points="{points}" stroke="#136a69" stroke-width="2.5" fill="none"/>{dot}'
            f'<text x="60" y="212">{start}</text><text x="920" text-anchor="end" y="212">{end}</text>'
            '</svg></div>')


def _portfolio_report(method, evaluation, assets):
    metrics = evaluation.metrics.replace({"mode": {_MODE: "无摩擦理想组合"}})
    performance = _table(
        metrics,
        {"name": "组合", "mode": "口径", "days": "观测日", "years": "年数", "total": "累计收益",
         "cagr": "年化收益", "vol": "年化波动", "sharpe": "Sharpe", "sortino": "Sortino",
         "max_drawdown": "最大回撤", "max_drawdown_days": "最长回撤日数", "calmar": "Calmar"},
        years=".3f", total=".4%", cagr=".2%", vol=".2%", sharpe=".2f", sortino=".2f",
        max_drawdown=".2%", calmar=".2f",
    )
    annual = ""
    if not evaluation.annual.empty:
        annual = "<section><h2>分年表现</h2>" + _table(
            evaluation.annual.replace({"mode": {_MODE: "无摩擦理想组合"}}),
            {"year": "年份", "total": "年内收益"}, total=".4%",
        ) + "</section>"
    if method == "weights":
        rule = ("按 weights 每个收盘日的目标权重计算：第 t 行权重获得第 t+1 行收益；未分配资金收益为 0；"
                "只允许多头且每行权重合计不超过 1；最后一行权重不产生收益。")
    else:
        rule = "在每个存在 eligible 资产的收盘日等权再平衡，其余日期持仓自然漂移。"
    first, last = _date_text(evaluation.curves["date"].iloc[0]), _date_text(evaluation.curves["date"].iloc[-1])
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>理想组合评估</title><style>{_STYLE}</style></head><body>
<main class="portfolio-report"><header><strong>JOSEPH COPILOT　/　第 2 层 · 理想组合</strong>
<h1>理想组合（无摩擦）</h1>方法 {escape(method)}　区间 {escape(first)} 至 {escape(last)}<br>
资产 {escape('、'.join(str(item) for item in assets))}</header>
<section><h2>累计净值</h2>{_nav_chart(evaluation.curves)}
<p>初始净值为 1，横轴按观测日等距排列。{escape(rule)}</p></section>
<section><h2>收益与风险</h2>{performance}
<p>年化收益按实际日历跨度复利计算，短样本年化结果可能失真。波动率、Sharpe 与 Sortino 按每年 252 个交易日计算，
无风险利率取 0。最长回撤日数包含期末尚未恢复的区间。— 表示指标不可用。</p></section>
{annual}
<section><h2>风险与限制</h2><p>这是第 2 层理想组合：允许小数份额、无手续费、无滑点、无整手与现金约束。
它不是资金账户收益，不能当作可实现绩效；资金账户请使用 --target mini 评估 Mini batch 结果。
历史回放与合成输入都不能证明未来表现。</p></section></main></body></html>"""


def run_portfolio(source, output, *, method=None, returns=None, levels=None):
    """Read ideal-portfolio matrix inputs, evaluate and write report, tables and receipt."""
    method, primary, secondary = _resolve_inputs(source, method, returns, levels)
    if method == "weights":
        weights = _read_numeric(primary, primary.name, method)
        returns_frame = _read_numeric(secondary, secondary.name, method)
        weights, returns_frame = _align(weights, returns_frame, primary.name, secondary.name)
        evaluation = evaluate_portfolio(weights, returns_frame)
        assets = list(weights.columns)
        index = weights.index
    else:
        eligible = _read_eligible(primary, primary.name, method)
        levels_frame = _read_numeric(secondary, secondary.name, method)
        eligible, levels_frame = _align(eligible, levels_frame, primary.name, secondary.name)
        evaluation = evaluate_equal_weight(eligible, levels_frame)
        assets = list(eligible.columns)
        index = eligible.index
    output = Path(output)
    output.mkdir(mode=0o700, parents=True)
    evaluation.metrics.to_csv(output / "metrics.csv", index=False)
    evaluation.annual.to_csv(output / "annual.csv", index=False)
    nav = evaluation.curves[["date", "nav"]].copy()
    nav["date"] = nav["date"].map(_date_text)
    nav.to_csv(output / "nav.csv", index=False)
    (output / "report.html").write_text(_portfolio_report(method, evaluation, assets), encoding="utf-8")
    row = evaluation.metrics.iloc[0]
    info = {
        "target": "portfolio",
        "method": method,
        "report": str(output / "report.html"),
        "start": _date_text(index[0]),
        "end": _date_text(index[-1]),
        "days": int(len(index)),
        "assets": [str(item) for item in assets],
        "primary_sha256": sha256(Path(primary).read_bytes()).hexdigest(),
        "secondary_sha256": sha256(Path(secondary).read_bytes()).hexdigest(),
        "total": float(row.total),
        "max_drawdown": float(row.max_drawdown),
        "synthetic": False,
    }
    (output / "run.json").write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return info
