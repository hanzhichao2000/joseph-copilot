"""Offline Mini evaluation report shared by the CLI and notebook."""
import argparse
import json
import math
from html import escape
from pathlib import Path

import pandas as pd

from joseph_mini.experimental.strategy_evaluation import evaluate_batch

from .strategy import _wrap

_STYLE = """
.mini-report{background:#f4f6f9;color:#173348;font:15px/1.65 system-ui,sans-serif;
 max-width:1190px;margin:auto;padding:2%;font-variant-numeric:tabular-nums}
.mini-report header,.mini-report section{background:white;border-radius:12px;padding:2%;margin-bottom:16px}
.mini-report header{background:#12394c;color:white}
.mini-report h1,.mini-report h2{margin:0 0 10px;color:inherit;font-weight:650;line-height:1.4}
.mini-report h2{font-size:20px}
.mini-report p{margin:10px 0;color:#465e70}
.mini-report strong{color:#8ce5d6;letter-spacing:1px}
.mini-report .scroll{overflow:auto;max-height:65vh}
@media print{.mini-report .scroll{max-height:none;overflow:visible}.mini-report table{font-size:8pt}}
.mini-report table{border-collapse:collapse;width:100%;white-space:nowrap;font-size:14px}
.mini-report th,.mini-report td{text-align:right;padding:9px;border-bottom:1px solid #e7edf1}
.mini-report th{position:sticky;top:0;color:#136a69;background:#eff8f7}
.mini-report tr:hover{background:#f5fafc}
.mini-report svg{width:100%;display:block;min-width:520px}
.mini-report span{display:inline-block;margin-right:1.4em;font-weight:600}
"""


def _source(batch):
    providers = {item["provider"] for instance in batch.manifest["instances"]
                 for item in instance.get("provenance", []) if isinstance(item.get("provider"), str) and item["provider"]}
    plugins = batch.run.get("configuration", {}).get("plugins", [])
    if "test_rows" in providers or (isinstance(plugins, list) and "batch_fixture" in plugins and "fixture" in providers):
        label = "含合成数据 · 仅供测试"
    else:
        label = "样本性质待核实"
    return label + " ｜ " + escape(" · ".join(sorted(providers)) or "未记录提供方")


def _warnings(batch):
    descriptions = {
        "window_end_open_positions": "期末仍有未平仓头寸",
        "execution_source_continuity_unverified": "成交数据来源的连续性未经核实",
    }
    items = []
    for name, instance in batch.instances.items():
        for warning in instance.summary.get("warnings", []):
            code = str(warning.get("code") or "unknown")
            message = descriptions.get(code, "请核对原始实例摘要")
            items.append(f"<li>{escape(name)} · {message}（{escape(code)}）</li>")
    return f"<section><h2>Mini 警告</h2><ul>{''.join(items)}</ul></section>" if items else ""


def _timing(manifest):
    timings = {item.get("decision_timing") or "未知" for item in manifest["instances"]}
    text = "决策时点设置　" + escape("、".join(sorted(timings)) or "未知")
    if "next_open" in timings:
        text += "（next_open 指下一根开盘）"
    if "next_close" in timings:
        text += "（next_close 指下一根收盘）"
    if "same_close" in timings or "未知" in timings:
        text += "。请核对信号的可用时间，使用当根收盘价生成信号并按同一收盘价成交存在前视风险。"
    return text


def _cell(value, spec):
    if pd.isna(value) or not math.isfinite(value):
        return "—"
    return format(value, spec)


def _table(frame, labels, **formats):
    data = frame[list(labels)].copy()
    for key, spec in formats.items():
        data[key] = data[key].map(lambda v, spec=spec: _cell(v, spec))
    html = data.rename(columns=labels).to_html(index=False, border=0, na_rep="—")
    return f'<div class="scroll">{html}</div>'


def _chart(curves):
    lines = curves[curves["mode"] == "as_booked"].pivot(index="date", columns="name", values="nav")
    low, high = min(1., lines.min().min()), max(1., lines.max().max())
    pad = max(.001, (high - low) * .12)
    low, high = low - pad, high + pad

    def y(value):
        return 230 - (value - low) / (high - low) * 210

    grid, paths, legend = [], [], []
    for value in (high, 1., low):
        pos = y(value)
        grid.append(f'<path d="M70 {pos}h870" stroke="#cedbe2"/>'
                    f'<text x="4" y="{pos+5}">{value:.4f}</text>')
    for i, (name, series) in enumerate(lines.items()):
        color = f"hsl({173 + 137 * i},72%,33%)"
        points = " ".join(f"{70 + j * 870 / max(1, len(lines)-1):.1f},{y(v):.2f}"
                          for j, v in enumerate(series) if pd.notna(v))
        legend.append(f'<span style="color:{color}">● {escape(str(name))}</span>')
        if len(lines) == 1:
            paths.append(f'<circle cx="70" cy="{y(series.iloc[0])}" r="4" fill="{color}"/>')
        paths.append(f'<polyline points="{points}" stroke="{color}" stroke-width="2.5" fill="none"/>')
    start, end = (pd.Timestamp(lines.index[i]).date() for i in (0, -1))
    return (f'{"".join(legend)}<div class="scroll"><svg viewBox="0 0 960 270" fill="#405c70" '
            f'role="img" aria-label="按入账口径的净值曲线">{"".join(grid + paths)}'
            f'<text x="70" y="258">{start}</text><text x="940" text-anchor="end" y="258">{end}</text>'
            '</svg></div>')


def render_report(result_dir):
    """Return a self-contained HTML document for one completed Mini run."""
    return _batch(result_dir)[0]


def write_batch_report(result_dir, output):
    """Use the same evaluation as the notebook, retaining a machine-readable receipt."""
    html, info = _batch(result_dir)
    output.mkdir(mode=0o700, parents=True)
    info["report"] = str(output / "report.html")
    (output / "report.html").write_text(html, encoding="utf-8")
    (output / "run.json").write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n",
                                     encoding="utf-8")
    return info


def _batch(result_dir):
    from joseph_mini.batch_results import read_results

    batch = read_results(Path(result_dir))
    result = _wrap(evaluate_batch(batch))
    manifest = batch.manifest
    info = {"replay": "batch", "start": manifest["start"], "end": manifest["end"],
            "instances": len(manifest["instances"])}
    modes = {"as_booked": "按入账", "add_back_fees": "加回手续费"}
    metrics = result.metrics.replace({"mode": modes})
    performance = _table(metrics, {
        "name": "账户", "mode": "口径", "days": "观测日", "total": "累计收益",
        "cagr": "年化收益", "vol": "年化波动", "sharpe": "Sharpe", "sortino": "Sortino",
        "max_drawdown": "最大回撤", "max_drawdown_days": "最长回撤日数", "calmar": "Calmar",
    }, total=".4%", cagr=".2%", vol=".2%", sharpe=".2f", sortino=".2f", max_drawdown=".2%", calmar=".2f")
    costs = _table(metrics[metrics["mode"] == "按入账"],
                   {"name": "账户", "capital": "初始资金", "fees_booked": "已入账手续费", "fills": "成交笔数"},
                   capital=",.2f", fees_booked=",.2f", fills=",.0f")
    annual = _table(result.annual.replace({"mode": modes}),
                    {"name": "账户", "mode": "口径", "year": "年份", "total": "年内样本收益"},
                    total=".4%")
    excluded = ""
    if result.excluded_instances:
        excluded = f"<p>以下实例涉及资金划拨或初始资金为零，未单独评分，仍计入组合：{escape('、'.join(result.excluded_instances))}</p>"
    if result.fractional_fills:
        costs += f"<p>组合中有 {result.fractional_fills} 笔非整数手成交，尚未验证整数手约束下的表现。</p>"
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Mini 策略评估</title><style>{_STYLE}</style></head><body>
<main class="mini-report"><header><strong>JOSEPH MINI　/　{_source(batch)}</strong>
<h1>策略评估</h1>回放区间　{escape(manifest['start'])} 至 {escape(manifest['end'])}</header>
{_warnings(batch)}
<section><h2>完整策略 · 累计净值</h2>{_chart(result.curves)}
<p>按入账口径，初始净值为 1，横轴按观测日等距排列。Portfolio 表示组合。</p>{excluded}</section>
<section><h2>收益与风险</h2>{performance}
<p>年化收益按实际日历跨度复利计算，短样本年化结果可能失真。波动率、Sharpe 与 Sortino 按每年 252 个交易日计算，
无风险利率取 0。最长回撤日数包含期末尚未恢复的区间。— 表示指标不可用。</p></section>
<section><h2>成交与成本</h2><p>{_timing(manifest)}</p>{costs}
<p>加回手续费仅将已入账手续费累计加回，成交价格和滑点保持原样。历史回放中的成交与成本均来自模拟，不代表实盘执行。</p></section>
<section><h2>分年表现</h2>{annual}</section>
<section><h2>风险与限制</h2><p>最大回撤是净值从历史高点的最大跌幅。回放依赖样本、成交与成本假设；
合成数据仅验证流程，历史回放不能证明未来或实盘表现。</p></section></main></body></html>""", info


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("result_dir", type=Path)
    parser.add_argument("--output", required=True, type=Path, help="Output HTML file")
    args = parser.parse_args(argv)
    report = render_report(args.result_dir)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(report, encoding="utf-8")


if __name__ == "__main__":
    main()
