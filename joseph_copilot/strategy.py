"""Offline daily strategy evaluation delegated to the Mini experimental core."""

from dataclasses import dataclass
from pathlib import Path

import pandas as pd
from joseph_mini.experimental import strategy_evaluation as _core


@dataclass(frozen=True)
class StrategyEvaluation:
    metrics: pd.DataFrame
    annual: pd.DataFrame
    curves: pd.DataFrame
    excluded_instances: tuple[str, ...] = ()
    fractional_fills: int | None = None


def _wrap(result):
    curves = pd.DataFrame(result.curves)
    if not curves.empty:
        curves["date"] = pd.to_datetime(curves["date"])
    annual = pd.DataFrame(result.annual)
    if not annual.empty:
        annual["year"] = annual["year"].astype("int32")
    return StrategyEvaluation(
        pd.DataFrame(result.metrics),
        annual,
        curves,
        tuple(result.excluded_instances),
        result.fractional_fills,
    )


def _evaluate(nav, years, name, mode, capital=None, fees_booked=None, fills=None):
    """Transition delegate to core evaluate_series."""
    result = _core.evaluate_series(
        list(nav.to_numpy(dtype=float)),
        list(nav.index),
        years=years,
        name=name,
        mode=mode,
        capital=capital,
        fees_booked=fees_booked,
        fills=fills,
    )
    return _wrap(result)


def evaluate_nav(
    nav: pd.Series, *, years: float | None = None, name="Portfolio"
) -> StrategyEvaluation:
    """Evaluate daily closes after a virtual starting NAV of 1 via the mini core."""
    return _evaluate(nav, years, name, "as_booked")


def _reconcile_ledger(ledger, fills, daily):
    """Transition delegate to core ledger reconciliation."""
    _core.reconcile_ledger(
        ledger.to_dict("records"),
        fills.to_dict("records"),
        list(daily.index),
        list(daily.equity),
    )


def _aligned(left, right, left_name, right_name):
    if not left.index.equals(right.index):
        raise ValueError(f"{left_name} 与 {right_name} 的日期索引必须一致。")
    if not left.columns.is_unique or not right.columns.is_unique:
        raise ValueError(f"{left_name} 与 {right_name} 的资产列名不得重复。")
    if set(left.columns) != set(right.columns):
        raise ValueError(f"{left_name} 与 {right_name} 的资产列必须一致。")
    return right[list(left.columns)]


def evaluate_portfolio(
    weights: pd.DataFrame, returns: pd.DataFrame, *, name="Ideal portfolio"
) -> StrategyEvaluation:
    """Frictionless unit NAV from closing weights and next-close returns via the Mini core."""
    from joseph_mini.experimental.analytics import evaluate_portfolio as _core_portfolio

    aligned = _aligned(weights, returns, "weights", "returns")
    nav = _core_portfolio(weights.to_numpy(dtype=float), aligned.to_numpy(dtype=float))
    return _evaluate(pd.Series(nav, index=weights.index, name=name), None, name, "frictionless")


def evaluate_equal_weight(
    eligible: pd.DataFrame, levels: pd.DataFrame, *, name="Equal-weight ideal"
) -> StrategyEvaluation:
    """Frictionless equal-weight NAV reset on eligible rows via the Mini core."""
    from joseph_mini.experimental.analytics import evaluate_equal_weight as _core_equal_weight

    aligned = _aligned(eligible, levels, "eligible", "levels")
    values = eligible.to_numpy()
    if values.dtype != bool:
        if not pd.api.types.is_integer_dtype(values.dtype) or not ((values == 0) | (values == 1)).all():
            raise ValueError("eligible 必须是布尔矩阵（true/false 或 0/1）。")
        values = values.astype(bool)
    nav = _core_equal_weight(values, aligned.to_numpy(dtype=float))
    return _evaluate(pd.Series(nav, index=eligible.index, name=name), None, name, "frictionless")


def evaluate_strategy(result_dir: str | Path) -> StrategyEvaluation:
    """Aggregate single-account Mini sleeves via the mini batch strategy core."""
    return _wrap(_core.evaluate_batch_result(Path(result_dir)))
