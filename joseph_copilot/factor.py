"""Retrospective factor diagnostics. All returns are fractions before costs."""
import csv
import json
from hashlib import sha256
from html import escape
from pathlib import Path

import numpy as np
import pandas as pd
from joseph_mini.experimental.factor_evaluation import evaluate_factor as _core_evaluate_factor

MODES = ("cross_sectional", "time_series", "event_strength")
_PERIOD_COLUMNS = ["period", "events", "directional_bps", "rank_ic", "spread_bps"]
_SUMMARY_COLUMNS = ["events", "valid_periods", "rank_ic", "icir", "spread_bps", "directional_bps"]
_REQUIRED = {"timestamp", "score", "forward_return"}
_MODE_LABELS = {
    "cross_sectional": "横截面：同一时点多个品种按评分排序",
    "time_series": "时间序列：单一品种按自然月比较评分与未来收益",
    "event_strength": "事件强度：按方向调整后比较绝对评分与带符号收益",
}
_STYLE = """
.factor-report{background:#f4f6f9;color:#173348;font:15px/1.65 system-ui,sans-serif;
 max-width:1080px;margin:auto;padding:2%;font-variant-numeric:tabular-nums}
.factor-report header,.factor-report section{background:white;border-radius:12px;padding:2%;margin-bottom:16px}
.factor-report header{background:#12394c;color:white}
.factor-report h1,.factor-report h2{margin:0 0 10px;color:inherit;font-weight:650;line-height:1.4}
.factor-report h2{font-size:20px}
.factor-report p{margin:10px 0;color:#465e70}
.factor-report strong{color:#8ce5d6;letter-spacing:1px}
.factor-report .scroll{overflow:auto;max-height:65vh}
.factor-report table{border-collapse:collapse;width:100%;white-space:nowrap;font-size:14px}
.factor-report th,.factor-report td{text-align:right;padding:9px;border-bottom:1px solid #e7edf1}
.factor-report th{position:sticky;top:0;color:#136a69;background:#eff8f7}
"""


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


def load_factor_samples(path, mode):
    """Read and validate a factor sample CSV before delegating to the core."""
    if mode not in MODES:
        raise ValueError(
            "因子评估需要 --mode cross_sectional、time_series 或 event_strength；"
            "请补充或修正 --mode 后以 --target factor 重试。"
        )
    path = Path(path)
    if not path.is_file():
        raise ValueError(
            f"因子评估需要样本 CSV 文件，不是目录：{path} 不存在或不是文件；"
            f"请传入样本 CSV 并指定 --target factor --mode {mode} 重试。"
        )
    required = set(_REQUIRED)
    if mode == "cross_sectional":
        required.add("symbol")
    if mode == "event_strength":
        required.add("direction")
    try:
        with path.open(newline="", encoding="utf-8-sig") as handle:
            header = next(csv.reader(handle), None)
    except UnicodeError as exc:
        raise ValueError("因子样本 CSV 必须是 UTF-8 文本。") from exc
    if not header or not any(name.strip() for name in header):
        raise ValueError("因子样本 CSV 为空或缺少表头；第一行必须是列名。")
    if len(set(header)) != len(header):
        raise ValueError("因子样本 CSV 表头存在重复列名。")
    missing = required - set(header)
    if missing:
        raise ValueError(
            f"因子样本 CSV 缺少列：{', '.join(sorted(missing))}；"
            f"{mode} 模式需要列 {', '.join(sorted(required))}。"
        )
    try:
        samples = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
    except (pd.errors.ParserError, UnicodeError) as exc:
        raise ValueError(f"因子样本 CSV 无法解析：{exc}") from exc
    if "direction" in samples.columns:
        try:
            direction = pd.to_numeric(samples["direction"], errors="raise")
        except (TypeError, ValueError) as exc:
            raise ValueError(f"direction 列必须是 +1 或 -1：{exc}") from exc
        samples = samples.assign(direction=direction)
    return samples


def _period_text(value):
    if isinstance(value, str):
        return value
    return pd.Timestamp(value).isoformat()


def _fmt(value, spec):
    return "—" if pd.isna(value) else format(value, spec)


def _table(frame, labels, **formats):
    data = frame[list(labels)].copy()
    for key, spec in formats.items():
        data[key] = data[key].map(lambda value, spec=spec: _fmt(value, spec))
    html = data.rename(columns=labels).to_html(index=False, border=0, na_rep="—", escape=True)
    return f'<div class="scroll">{html}</div>'


def _factor_report(mode, summary, periods, digest):
    summary_frame = pd.DataFrame([[summary[key] for key in _SUMMARY_COLUMNS]], columns=_SUMMARY_COLUMNS)
    summary_table = _table(
        summary_frame,
        {"events": "有效事件数", "valid_periods": "有效周期数", "rank_ic": "Rank IC 均值",
         "icir": "ICIR", "spread_bps": "高低分组价差 (bps)", "directional_bps": "方向收益 (bps)"},
        events=".0f", valid_periods=".0f", rank_ic=".4f", icir=".3f",
        spread_bps=".1f", directional_bps=".1f",
    )
    if periods.empty:
        detail = "<p>没有可用的有限评分/收益配对，分周期表为空，汇总指标不可用。</p>"
    else:
        detail = _table(
            periods, {"period": "周期", "events": "事件数", "directional_bps": "方向收益 (bps)",
                      "rank_ic": "Rank IC", "spread_bps": "高低分组价差 (bps)"},
            events=".0f", directional_bps=".1f", rank_ic=".4f", spread_bps=".1f",
        )
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>因子评估</title><style>{_STYLE}</style></head><body>
<main class="factor-report"><header><strong>JOSEPH COPILOT　/　第 1 层 · 信号与因子</strong>
<h1>因子评估</h1>模式 {escape(mode)}　{escape(_MODE_LABELS[mode])}<br>输入 SHA-256 {escape(digest)}</header>
<section><h2>汇总指标</h2>{summary_table}
<p>事件数与周期数只统计有限的评分/收益配对；非有限配对在计分前被剔除。ICIR 使用未年化的样本标准差（ddof=1），
标准差不超过 1e-12 时不可用。收益与价差单位：directional_bps 与 spread_bps 为基点（1 bp = 0.01%）。— 表示指标不可用。</p></section>
<section><h2>分周期结果</h2>{detail}
<p>横截面模式按时间戳分组，时间序列与事件强度模式按上海自然月分组。事件强度模式的 direction 为 +1 或 -1，
按 |score| 排序并与带方向调整的收益比较。</p></section>
<section><h2>风险与限制</h2><p>本报告只回答第 1 层信号/因子诊断问题：评分与未来收益在历史样本中的排序关系。
它不计交易成本、整手约束或资金约束，不能当作理想组合或资金账户收益，也不能证明未来预测能力。
重叠标签会让这些描述性指标看起来比独立证据更确定。</p></section></main></body></html>"""


def run_factor(path, mode, output):
    """Evaluate a factor sample CSV and write the report, tables and receipt."""
    path = Path(path)
    samples = load_factor_samples(path, mode)
    raw = path.read_bytes()
    summary, periods = evaluate_factor(samples, mode=mode)
    periods = periods.copy()
    periods["period"] = (periods["period"].map(_period_text) if len(periods)
                         else periods["period"].astype("str"))
    digest = sha256(raw).hexdigest()
    output = Path(output)
    output.mkdir(mode=0o700, parents=True)
    summary_frame = pd.DataFrame([[summary[key] for key in _SUMMARY_COLUMNS]], columns=_SUMMARY_COLUMNS)
    summary_frame.to_csv(output / "summary.csv", index=False)
    periods.to_csv(output / "periods.csv", index=False)
    (output / "report.html").write_text(_factor_report(mode, summary, periods, digest), encoding="utf-8")
    info = {
        "target": "factor",
        "mode": mode,
        "report": str(output / "report.html"),
        "input_sha256": digest,
        "events": int(summary["events"]),
        "valid_periods": int(summary["valid_periods"]),
        "non_finite_dropped": int(len(samples) - int(summary["events"])),
        "periods": int(len(periods)),
    }
    (output / "run.json").write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return info
