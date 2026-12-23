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


def evaluate_strategy(result_dir: str | Path) -> StrategyEvaluation:
    """Aggregate single-account Mini sleeves via the mini batch strategy core."""
    return _wrap(_core.evaluate_batch_result(Path(result_dir)))
