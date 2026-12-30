"""Offline signal report for Joseph Copilot."""
from html import escape

import pandas as pd

from .charts import render_charts
from .report import _STYLE, _table

_CSS = """
.mini-report header small{display:block;margin-top:1em;color:#d1f2fa}
.mini-report summary{cursor:pointer;color:#136a69;font-weight:600;padding:.55em 0}
.mini-report code{overflow-wrap:anywhere}
.mini-report label{display:inline-block;margin:0 .3em .6em 0;border-radius:7px;
  background:#eef4f6;cursor:pointer;padding:.4em 1em}
.mini-report input{position:absolute;opacity:0}
.mini-report input:checked+label{background:#136a69;color:white}
.mini-report input:focus-visible+label{outline:3px solid #e4aa55}
.mini-report article{display:none}
#base:checked~.base,#zero:checked~.zero,#double:checked~.double{display:block}
.mini-report .banner{background:#fff4d6;border:1px solid #e4aa55;color:#6b4500;
  border-radius:9px;padding:.7em 1em;margin-bottom:16px;font-weight:650}
.mini-report .banner p{margin:0;color:#6b4500}
.mini-report .table-flag{background:#fff4d6;border-left:4px solid #e4aa55;color:#6b4500;
  padding:.35em .7em;margin:.6em 0;font-weight:650}
.mini-report figure.chart{border:1px solid #e7edf1;border-radius:10px;padding:12px;margin:14px 0}
.mini-report figcaption{margin-bottom:6px;font-weight:650}
.mini-report figcaption span{display:block;margin-right:0;color:#5b6f7e;
  font-weight:400;font-size:13px}
.mini-report figure.chart svg{min-width:0;height:auto}
.mini-report .chart-note{margin:4px 0 0;font-size:13px}
.mini-report section strong{color:#173348;letter-spacing:0}
.mini-report .banner strong,.mini-report .table-flag strong{color:#6b4500}
@media print{.mini-report article{display:block}}
"""

_SYNTHETIC = "SYNTHETIC — workflow check only ｜ 合成数据，仅验证流程，不能推断模型表现"


def _diagnostics(metrics, groups, pairs, demo):
    scope = {"symbol": "品种"} if "symbol" in metrics else {}
    paired = "horizon" in metrics
    if paired:
        scope["horizon"] = "期限（日）"
    excluded = {"excluded": "排除日"} if "excluded" in metrics else {}
    flag = f'<p class="table-flag">{_SYNTHETIC}</p>' if demo else ""
    overview = _table(metrics, {
        **scope, **excluded,
        "model_id": "模型", "n": "样本", "known_times": "有时间戳", "mae": "平均绝对误差",
        "hit_rate": "方向命中率", "valid_months": "有效月", "rank_ic": "Rank IC",
        "icir": "ICIR", "factor_return": "高减低",
    }, mae=".4%", hit_rate=".2%", rank_ic=".3f", icir=".3f", factor_return=".3%")
    buckets = _table(groups.replace({"group": {"low": "低", "high": "高"}}),
                     {**scope, "model_id": "模型", "group": "信号组", "n": "样本", "mean_return": "平均收益" if paired else "五日平均收益"},
                     mean_return=".4%")
    monthly = pd.DataFrame([
        (getattr(row, "symbol", ""), getattr(row, "horizon", ""), row.model_id, month, value)
        for row in metrics.itertuples() for month, value in row.monthly_ic.items()
    ], columns=["symbol", "horizon", "model_id", "month", "ic"])
    months = _table(monthly, {**scope, "model_id": "模型", "month": "月份", "ic": "Rank IC"}, ic=".3f")
    charts = render_charts(metrics, groups, pairs)
    if monthly.empty:
        months = "<p>没有可比较的有效月份。</p>"
    comparison = "按标签给出的入场与退出区间比较收益。" if paired else "比较信号日后第一个开盘至第六个开盘的收益。"
    heading = "信号能否区分未来收益？" if paired else "01　信号能否区分未来收益？"
    grouping = groups.attrs.get("grouping") if paired else "pooled"
    group_note = {
        "equal_month": "有效月份内按预测值分组，保留高低组均有数据的月份，再对月份等权平均。",
        "pooled": "全样本按预测值分组，分别计算高低组的平均收益。",
    }.get(grouping, "请核对计算分组收益时使用的分组方式。")
    chart_block = f"<h3>图表</h3>{flag}{charts}" if charts else ""
    return f"""<section><h2>{heading}</h2>{flag}{overview}{chart_block}
    <h3>如何读这些数字</h3><p>MAE 是预测与实际收益的平均绝对误差；方向命中率是预测与实际方向一致的比例。
    分组收益是按预测排名分组后的平均实际收益。因子收益是高组减低组。</p>
    <h3>风险与限制</h3><p>重叠标签并非独立样本，样本范围和数据来源需要核实；合成数据仅验证流程。
    信号诊断不能证明交易表现，回放的回撤和成本基于模拟假设，不能证明实盘表现。</p>
    <p>{comparison}方向按正收益与非正收益区分。
    Rank IC 衡量每月预测排名与实际收益排名的相关性，再对有效月份等权平均。
    ICIR 为月度均值除以样本标准差。表中 — 表示指标不可用。</p>
    <details><summary>逐月查看有效 Rank IC</summary>{flag}{months}</details>
    <details open><summary>因子收益 · 按信号强弱分组</summary>{flag}{buckets}
    <p>{group_note}跨越中点的同分样本剔除。
    收益标签可能重叠，分组只供事后分析，不能直接作为交易收益。</p></details></section>"""


def _generic_report(result, dates, source_sha256, labels_sha256, demo):
    signals, labels = result["signals"], result["labels"]
    exclusions = result["exclusions"]
    flag = f'<p class="table-flag">{_SYNTHETIC}</p>' if demo else ""
    coverage = flag + _table(result["coverage"], {
        "symbol": "品种", "horizon": "期限（日）", "model_id": "模型", "n_signals": "预测",
        "n_labels": "标签", "n_paired": "共同样本", "missing_label": "缺标签",
        "missing_signal": "缺预测", "unpaired": "未配对", "excluded_months": "无效月",
    })
    details = ""
    if not exclusions.empty:
        rows = _table(exclusions, {"symbol": "品种", "horizon": "期限（日）", "date": "日期",
                                   "model_id": "模型", "reason": "排除原因"})
        details = f"<details><summary>查看 {len(exclusions)} 条排除记录</summary>{rows}</details>"
    definitions = "<p>未提供收益定义和版本，请向数据提供者核对。</p>"
    if "return_definition" in labels:
        columns = {"symbol": "品种", "horizon": "期限（日）", "return_definition": "收益定义",
                   "label_version": "标签版本"}
        definitions = _table(labels[list(columns)].drop_duplicates(), columns)

    comparisons = []
    groups = result["groups"]
    keys = ["symbol", "horizon", "date"]
    pairs = signals[keys + ["model_id", "score"]].merge(
        labels[keys + ["actual"]], on=keys, validate="many_to_one")
    # Mini records both rejected observations and month-level IC diagnostics.
    # Only the former remove rows from the joined scatter and time series.
    if not exclusions.empty:
        rejected = exclusions.reason.isin(["non_finite_pair", "unpaired"])
        point = keys + ["model_id"]
        pairs = pairs.merge(exclusions.loc[rejected, point], on=point, how="left_anti")
    pairs = pairs.sort_values(["date", "model_id"], kind="stable")
    for (symbol, horizon), metrics in result["metrics"].groupby(["symbol", "horizon"]):
        subset = groups.loc[(groups.symbol == symbol) & (groups.horizon == horizon)]
        subset_pairs = pairs.loc[(pairs.symbol == symbol) & (pairs.horizon == horizon)]
        if subset_pairs.model_id.value_counts().to_dict() != metrics.set_index("model_id").n.to_dict():
            raise ValueError("图表样本与 Mini 记录不一致，请核对同一次评估的 metrics 和 exclusions。")
        expanded = "" if comparisons else " open"
        comparisons.append(f"""<details{expanded}><summary>{escape(str(symbol))}　·　{int(horizon)} 日
        ·　{len(metrics)} 个模型</summary>{_diagnostics(metrics, subset, subset_pairs, demo)}</details>""")
    origin = "合成演示 · 仅验证流程，不能推断模型表现" if demo else "外部数据 · 样本性质待核实"
    banner = ""
    if demo:
        banner = ('<div class="banner" role="note"><p><strong>SYNTHETIC — workflow check only</strong></p>'
                  '<p>本报告使用内置合成数据，仅用于验证安装与评估流程，不能说明真实预测能力或交易表现。</p></div>')
        note = ("<p><strong>本报告使用内置合成数据，仅用于验证安装与评估流程，"
                "不能说明真实预测能力或交易表现；请勿把表中数字当作模型有效性的证据。</strong></p>"
                "<p>下一步：把你自己的预测和标签 CSV 放在一起，运行 "
                "<code>joseph-copilot evaluate predictions.csv --labels outcomes.csv --output ./signal-results</code>，"
                "即可用同一套配对标准评估真实模型。</p>")
    else:
        note = ""
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Joseph Copilot · 信号评估</title><style>{_STYLE}{_CSS}</style></head>
    <body class="mini-report"><header><strong>JOSEPH COPILOT　/　{origin}</strong>
    <h1>预测信号与收益对照</h1>
    <small>{dates.min().date()} — {dates.max().date()}　·　{dates.nunique()} 个信号日
    ·　{signals.symbol.nunique()} 个品种　·　{signals.horizon.nunique()} 种期限
    ·　{signals.model_id.nunique()} 个模型　·　{len(signals)} 条预测</small></header>{banner}
    <section><h2>哪些数据进入比较？</h2>{note}<p>每个品种与期限独立评估，只比较组内所有模型都有预测和收益标签的日期。
    月度排名相关性要求当月实际收益和每个模型的预测均有变化，样本不足的月份排除。</p>
    {coverage}{details}</section>
    <section><h2>按品种和期限查看</h2>{''.join(comparisons)}</section>
    <section><h2>交易评估未运行</h2><p>缺少可用时间的预测共 {int(signals.available_at.isna().sum())} 条。
    仅凭预测与标签无法核实成交和成本，不计算仓位或净值。请核对训练截止时间、收益口径与数据版本。</p>
    {definitions}<details><summary>核对输入 SHA-256</summary><p>预测　<code>{escape(source_sha256)}</code></p>
    <p>标签　<code>{escape(labels_sha256 or '未记录')}</code></p></details></section></body></html>"""


def render_signal_report(result, *, demo: bool | None, source_sha256: str, labels_sha256: str | None = None) -> str:
    """Render a self-contained, script-free report from the validated result tables."""
    dates = pd.to_datetime(result["signals"].date)
    return _generic_report(result, dates, source_sha256, labels_sha256, demo=demo)
