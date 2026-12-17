"""Offline daily strategy evaluation from Mini results or unit-based NAV."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class StrategyEvaluation:
    metrics: pd.DataFrame
    annual: pd.DataFrame
    curves: pd.DataFrame
    excluded_instances: tuple[str, ...] = ()
    fractional_fills: int | None = None


def _dates(index):
    if pd.api.types.is_numeric_dtype(index.dtype):
        raise ValueError("Expected trading dates")
    dates = pd.DatetimeIndex(index).normalize()
    if dates.empty or dates.hasnans or not dates.is_unique or not dates.is_monotonic_increasing:
        raise ValueError("Expected nonempty, unique, increasing trading dates")
    return dates


def _evaluate(nav, years, name, mode, capital=None, fees_booked=None, fills=None):
    dates = _dates(nav.index)
    values = np.r_[1.0, nav.to_numpy(dtype=float)]
    if not np.isfinite(values).all() or (values <= 0).any():
        raise ValueError("NAV must be finite and positive")
    if years is None:
        years = ((dates[-1].date() - dates[0].date()).days + 1) / 365.2425
    if not np.isfinite(years) or years <= 0:
        raise ValueError("years must be finite and positive")

    returns = np.diff(values) / values[:-1]
    cagr = values[-1] ** (1 / years) - 1
    vol = returns.std(ddof=1) * np.sqrt(252) if len(returns) > 1 else np.nan
    # Dividing rounded NAVs can leave machine noise even for constant returns.
    if vol < 1e-12:
        vol = 0.0
    downside = np.sqrt(252 * np.mean(np.minimum(returns, 0) ** 2))
    drawdowns = values / np.maximum.accumulate(values) - 1
    worst = drawdowns.min()
    peaks = np.flatnonzero(drawdowns == 0)
    duration = np.diff(np.r_[peaks, len(values)]).max() - 1
    key = {"name": name, "mode": mode}
    metrics = dict(
        **key,
        days=len(nav),
        years=years,
        capital=capital,
        fees_booked=fees_booked,
        fills=fills,
        total=values[-1] - 1,
        cagr=cagr,
        vol=vol,
        sharpe=returns.mean() * 252 / vol if vol > 0 else np.nan,
        sortino=returns.mean() * 252 / downside if downside > 0 else np.nan,
        max_drawdown=worst,
        max_drawdown_days=duration,
        calmar=cagr / -worst if worst < 0 else np.nan,
    )
    ends = pd.Series(values[1:], index=dates.year).groupby(level=0).last()
    annual = pd.DataFrame(dict(**key, year=ends.index, total=ends / ends.shift(fill_value=1.0) - 1))
    curves = pd.DataFrame(dict(**key, date=dates, nav=values[1:]))
    return StrategyEvaluation(pd.DataFrame([metrics]), annual.reset_index(drop=True), curves)


def evaluate_nav(
    nav: pd.Series, *, years: float | None = None, name="Portfolio"
) -> StrategyEvaluation:
    """Evaluate daily closes after a virtual starting NAV of 1, including day-one costs.

    CAGR uses inclusive calendar days / 365.2425 unless given a fixed horizon in years.
    Annual returns include partial years. Sharpe uses sample volatility and Sortino
    uses RMS negative returns over all observations, both at zero target and 252
    days/year. Drawdown is signed. Duration counts the longest consecutive run
    below a peak in observed days, including any unfinished run. Undefined ratios
    and unknown cash costs are missing.
    """
    return _evaluate(nav, years, name, "as_booked")


def _reconcile_ledger(ledger, fills, daily):
    """Verify each recorded fee and daily closing balance within one Mini sleeve."""
    # Daily totals alone would accept fees accidentally assigned to the wrong contract.
    keys = ["trading_date", "symbol", "fill_id"]
    if fills[keys].isna().any().any() or fills.fill_id.duplicated().any():
        raise ValueError("Missing fill identity or duplicate fill_id")
    fees = fills.set_index(keys).fee
    postings = ledger.rename(columns={"source_id": "fill_id"}).set_index(keys)
    commissions = postings.loc[postings.entry_type == "COMMISSION", "amount"]
    realized = postings.loc[postings.entry_type == "FILL_PNL"]
    if (
        not commissions.index.is_unique
        or len(commissions) != len(fees)
        or not np.allclose(-commissions.reindex(fees.index), fees, atol=1e-7, rtol=0)
        or not realized.index.isin(fees.index).all()
    ):
        raise ValueError("Ledger COMMISSION or FILL_PNL disagrees with individual fills")

    days = pd.DatetimeIndex(ledger.trading_date)
    if (
        ledger.empty or ledger.entry_type.iloc[0] != "INIT"
        or not days.is_monotonic_increasing or not days.isin(daily.index).all()
        or not np.isfinite(ledger[["amount", "balance_after"]]).all().all()
        or not np.allclose(ledger.amount.cumsum(), ledger.balance_after, atol=1e-6, rtol=0)
    ):
        raise ValueError("Invalid ledger sequence or balance")
    closing = ledger.groupby(days).balance_after.last().reindex(daily.index).ffill()
    if not np.allclose(closing, daily.equity, atol=1e-6, rtol=0):
        raise ValueError("Daily equity disagrees with ledger closing balance")


def _read_instance(instance):
    tables = instance.tables
    daily = tables["daily"].to_pandas().set_index("trading_date")
    daily.index = _dates(daily.index)
    daily = daily[["equity", "fees", "fill_count"]]
    if not np.isfinite(daily).all().all() or not np.isclose(
        daily.equity.iloc[-1], instance.summary["terminal_equity"], atol=1e-6, rtol=0
    ):
        raise ValueError("Invalid daily records or inconsistent terminal equity")

    fills = tables["fills"].to_pandas()
    booked = fills.groupby("trading_date").fee.agg(["sum", "size"])
    booked.index = pd.DatetimeIndex(booked.index)
    booked = booked.reindex(daily.index, fill_value=0)
    if (
        not np.isfinite(fills.fee).all()
        or len(fills) != instance.summary["fill_count"]
        or booked["size"].sum() != len(fills)
        or not np.array_equal(booked["size"], daily.fill_count)
        or not np.allclose(booked["sum"], daily.fees, rtol=0, atol=1e-7)
    ):
        raise ValueError("Daily fees or fill counts disagree with fills")

    if not np.isclose(daily.fees.sum(), instance.summary["total_fees"], atol=1e-7, rtol=0):
        raise ValueError("Daily fees disagree with total_fees")
    quantity = fills.fill_quantity
    if not np.isfinite(quantity).all() or (quantity <= 0).any():
        raise ValueError("Invalid fill quantity")
    fractional = int(((quantity - quantity.round()).abs() > 1e-9).sum())

    ledger = tables["ledger"].to_pandas()
    _reconcile_ledger(ledger, fills, daily)
    initial = ledger.loc[ledger.entry_type == "INIT", "amount"].item()
    if (
        not np.isfinite(initial)
        or initial < 0
        or not ledger.entry_type.isin(
            ["INIT", "FILL_PNL", "COMMISSION", "SETTLEMENT", "PORTFOLIO_TRANSFER"]
        ).all()
    ):
        raise ValueError("Invalid capital or unsupported ledger entries")
    transfers = ledger.loc[ledger.entry_type == "PORTFOLIO_TRANSFER"]
    return initial, daily, transfers, fractional


def evaluate_strategy(result_dir: str | Path) -> StrategyEvaluation:
    """Aggregate single-account Mini sleeves by summing equity and initial capital.

    Transfers must net to zero each day. Transferred or zero-capital sleeves
    contribute to the portfolio but are excluded from standalone performance.
    Each fill is matched by day, contract and fill ID to its booked commission.
    Ledger balances must reconcile at every close. Fee add-back holds recorded
    fills fixed and does not estimate slippage.
    Annualization and drawdowns follow evaluate_nav.
    """
    from joseph_mini.batch_results import read_results

    batch = read_results(Path(result_dir))
    if batch.run is None:
        raise ValueError("Mini v1 lacks run configuration needed to verify initial capital")
    configuration = batch.run.get("configuration") if isinstance(batch.run, dict) else None
    if not isinstance(configuration, dict):
        raise ValueError("Missing or invalid run configuration")
    portfolio = configuration.get("portfolio")
    if portfolio is not None and not isinstance(portfolio, dict):
        raise ValueError("Invalid portfolio configuration")
    if "accounts" in configuration and isinstance(portfolio, dict) and "accounts" in portfolio:
        raise ValueError("ambiguous account representations")
    accounts = configuration.get("accounts") if "accounts" in configuration else (
        portfolio.get("accounts") if isinstance(portfolio, dict) else None
    )
    if not isinstance(accounts, list) or len(accounts) != 1 or not batch.instances or "Portfolio" in batch.instances:
        raise ValueError("Expected a single account with distinct strategy names")
    account = accounts[0]
    configured_capital = account.get("initial_capital") if isinstance(account, dict) else None
    if isinstance(configured_capital, bool) or not isinstance(configured_capital, (int, float)) or not np.isfinite(configured_capital):
        raise ValueError("Invalid or missing initial capital")
    fractional_fills = 0
    capital = 0.0
    combined = None
    transfers = []
    excluded = []
    series = {}
    for name, instance in batch.instances.items():
        initial, daily, movements, fractional = _read_instance(instance)
        fractional_fills += fractional
        if combined is not None and not combined.index.equals(daily.index):
            raise ValueError("Instance trading dates disagree")
        combined = daily if combined is None else combined + daily
        capital += initial
        if not movements.empty:
            transfers.append(movements)
        if initial == 0 or not movements.empty:
            excluded.append(name)
        else:
            series[name] = (initial, daily)
    if capital <= 0 or not np.isclose(capital, configured_capital, atol=1e-6, rtol=0):
        raise ValueError("Initial capital does not reconcile")
    if transfers and not np.allclose(
        pd.concat(transfers).groupby("trading_date").amount.sum(), 0, atol=1e-6
    ):
        raise ValueError("Portfolio transfers do not balance by day")
    series["Portfolio"] = (capital, combined)
    reports = []
    for name, (initial, daily) in series.items():
        costs = {
            "capital": initial,
            "fees_booked": daily.fees.sum(),
            "fills": daily.fill_count.sum(),
        }
        nav = daily.equity / initial
        reports.append(_evaluate(nav, None, name, "as_booked", **costs))
        adjusted = nav + daily.fees.cumsum() / initial
        reports.append(_evaluate(adjusted, None, name, "add_back_fees", **costs))
    return StrategyEvaluation(
        pd.concat([r.metrics for r in reports], ignore_index=True),
        pd.concat([r.annual for r in reports], ignore_index=True),
        pd.concat([r.curves for r in reports], ignore_index=True),
        tuple(excluded),
        fractional_fills,
    )
