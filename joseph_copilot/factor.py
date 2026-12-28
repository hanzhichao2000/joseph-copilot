"""Retrospective factor diagnostics. All returns are fractions before costs."""
import csv
import json
from hashlib import sha256
from html import escape
from pathlib import Path

import numpy as np
import pandas as pd
from joseph_mini.experimental.factor_evaluation import evaluate_factor as _core_evaluate_factor

from .report import _STYLE, _table

_PERIOD_COLUMNS = ["period", "events", "directional_bps", "rank_ic", "spread_bps"]
_SUMMARY_COLUMNS = ["events", "valid_periods", "rank_ic", "icir", "spread_bps", "directional_bps"]
_MODE_LABELS = {
    "cross_sectional": "横截面：同一时点多个品种按评分排序",
    "time_series": "时间序列：单一品种按自然月比较评分与未来收益",
    "event_strength": "事件强度：按方向调整后比较绝对评分与带符号收益",
}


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


def _read_samples(path, mode):
    if not path.is_file():
        raise ValueError(
            f"因子评估需要样本 CSV 文件，不是目录：{path} 不存在或不是文件；"
            f"请传入样本 CSV 并以 --target factor --mode {mode} 重试。"
        )
    try:
        with path.open(newline="", encoding="utf-8-sig") as stream:
            header = next(csv.reader(stream), [])
        samples = pd.read_csv(path, encoding="utf-8-sig")
    except UnicodeError as exc:
        raise ValueError("因子样本 CSV 必须是 UTF-8 文本。") from exc
    except (pd.errors.EmptyDataError, pd.errors.ParserError) as exc:
        raise ValueError(f"因子样本 CSV 无法解析：{exc}") from exc
    if len(header) != len(set(header)):
        raise ValueError("因子样本 CSV 表头存在重复列名。")
    if "direction" in samples:
        samples["direction"] = pd.to_numeric(samples["direction"], errors="coerce")
    return samples


def _report(mode, summary, periods, digest):
    summary_table = _table(
        pd.DataFrame([summary], columns=_SUMMARY_COLUMNS),
        {"events": "有效事件数", "valid_periods": "有效周期数", "rank_ic": "Rank IC 均值",
         "icir": "ICIR", "spread_bps": "高低分组价差 (bps)", "directional_bps": "方向收益 (bps)"},
        events=".0f", valid_periods=".0f", rank_ic=".4f", icir=".3f",
        spread_bps=".1f", directional_bps=".1f",
    )
    detail = "<p>没有可用的有限评分/收益配对，分周期表为空。</p>" if periods.empty else _table(
        periods,
        {"period": "周期", "events": "事件数", "directional_bps": "方向收益 (bps)",
         "rank_ic": "Rank IC", "spread_bps": "高低分组价差 (bps)"},
        events=".0f", directional_bps=".1f", rank_ic=".4f", spread_bps=".1f",
    )
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>因子评估</title><style>{_STYLE}</style></head><body class="mini-report">
<header><strong>JOSEPH COPILOT　/　第 1 层 · 信号与因子</strong>
<h1>因子评估</h1>模式 {escape(mode)}　{escape(_MODE_LABELS[mode])}<br>输入 SHA-256 {escape(digest)}</header>
<section><h2>汇总指标</h2>{summary_table}<p>事件数与周期数只统计有限的评分/收益配对；
ICIR 使用未年化的样本标准差（ddof=1），标准差不超过 1e-12 时不可用。收益与价差单位为基点（1 bp = 0.01%）。</p></section>
<section><h2>分周期结果</h2>{detail}</section>
<section><h2>风险与限制</h2><p>因子诊断只回答第 1 层问题：评分与未来收益在样本中的排序关系。
它不计交易成本、整手或资金约束，不能当作组合或账户收益，也不能证明未来预测能力。</p></section>
</body></html>"""


def run_factor(path, mode, output):
    """Evaluate one factor sample CSV through the Mini core and write tables, report and receipt."""
    path = Path(path)
    samples = _read_samples(path, mode)
    digest = sha256(path.read_bytes()).hexdigest()
    try:
        summary, periods = evaluate_factor(samples, mode=mode)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"因子样本校验失败：{exc}；请修正后以 --target factor --mode {mode} 重试。"
        ) from exc
    periods = periods.assign(period=periods["period"].astype(str))
    output = Path(output)
    output.mkdir(mode=0o700, parents=True)
    pd.DataFrame([summary], columns=_SUMMARY_COLUMNS).to_csv(output / "summary.csv", index=False)
    periods.to_csv(output / "periods.csv", index=False)
    (output / "report.html").write_text(_report(mode, summary, periods, digest), encoding="utf-8")
    info = {
        "target": "factor",
        "mode": mode,
        "report": str(output / "report.html"),
        "input_sha256": digest,
        "events": int(summary["events"]),
        "valid_periods": int(summary["valid_periods"]),
        "non_finite_dropped": int(len(samples) - int(summary["events"])),
        "periods": len(periods),
    }
    (output / "run.json").write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return info
