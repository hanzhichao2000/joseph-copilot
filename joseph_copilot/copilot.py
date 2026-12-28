"""Offline Joseph Copilot entry point for forecasts and paired labels."""

import argparse
import json
import sys
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory


_RETRY_OUTPUT = "若已生成部分文件，请保留它们并指定新的 --output 目录，按原目标重试。"


def _distribution_version(name):
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version(name)
    except PackageNotFoundError:
        return None


def _install_command(extra):
    if extra == "mini":
        return 'pip install "git+https://github.com/hanzhichao2000/joseph-copilot.git"'
    return f'pip install "joseph-copilot[{extra}] @ git+https://github.com/hanzhichao2000/joseph-copilot.git"'


def _doctor():
    """Report the free path and core/optional capabilities without importing optional packages."""
    from . import generic, signal_report

    mini_version = _distribution_version("joseph-mini")
    capabilities = [
        {"capability": "paired_evaluation", "available": callable(generic.run),
         "operations": ["evaluate --demo", "evaluate predictions.csv --labels labels.csv"]},
        {"capability": "signal_report", "available": callable(signal_report.render_signal_report),
         "operations": ["report.html"]},
        {"capability": "joseph-mini", "core": True, "installed": mini_version is not None,
         "version": mini_version, "available": mini_version is not None,
         "operation": "evaluate <Mini batch 结果目录> --target mini"},
    ]
    optional = []
    for dist, extra, operation in (
        ("joseph-dal", "dal", "通过 joseph-dal CLI 查询已缓存行情"),
    ):
        installed = _distribution_version(dist)
        entry = {"capability": dist, "installed": installed is not None, "operation": operation}
        if installed is None:
            entry["impact"] = f"{operation} 不可用；免费路径不受影响"
            entry["install"] = _install_command(extra)
        optional.append(entry)
    return {"free_path": all(item["available"] for item in capabilities),
            "capabilities": capabilities, "optional": optional}


def _missing_labels(snapshot):
    from .generic import _read

    data = _read(snapshot)
    duplicates = int(data.duplicated(["symbol", "horizon", "date", "model_id"]).sum())
    raise ValueError(
        "缺少 labels，无法评分，仅输出输入诊断："
        f"{len(data)} 条信号，{data.model_id.nunique()} 个模型，{data.symbol.nunique()} 个品种，"
        f"{data.horizon.nunique()} 种期限，{data.date.nunique()} 个信号日"
        f"（{data.date.min().date()} — {data.date.max().date()}），重复键 {duplicates} 条。"
        "请提供属于同一系列的配对 labels.csv（--labels PATH，或放在 signals.csv 同目录）后重试；"
        "标签缺失时不给出分数、排名或绩效报告。"
    )


def _external(args):
    source = args.signals
    directory = source.is_dir()
    path = source / "signals.csv" if directory else source
    root = path.parent
    labels = args.labels or root / "labels.csv"
    if directory and not path.is_file():
        raise ValueError(f"Missing {path}. Supply a signals.csv and labels.csv pair.")
    raw = path.read_bytes()
    label_digest = None
    # Evaluate the exact bytes identified by the report, even if the source changes.
    with TemporaryDirectory() as tmp:
        snapshot = Path(tmp) / "signals.csv"
        snapshot.write_bytes(raw)
        if args.labels or directory or labels.exists():
            from .generic import run

            if not labels.is_file():
                raise ValueError(f"Missing {labels}; provide matching labels via --labels PATH, and use neighboring labels only if the user confirms they belong to the same series.")
            label_bytes = labels.read_bytes()
            label_digest = sha256(label_bytes).hexdigest()
            target = Path(tmp) / "labels.csv"
            target.write_bytes(label_bytes)
            result = run(snapshot, target)
        else:
            _missing_labels(snapshot)
    return result, sha256(raw).hexdigest(), label_digest


def _demo_result():
    from .demo import synthetic_pair
    from .generic import run

    signals, labels = synthetic_pair()
    with TemporaryDirectory() as tmp:
        signals_path = Path(tmp) / "signals.csv"
        labels_path = Path(tmp) / "labels.csv"
        signals.to_csv(signals_path, index=False)
        labels.to_csv(labels_path, index=False)
        result = run(signals_path, labels_path)
    return result


def _evaluate(args):

    output = (args.output or Path("demo-results" if args.demo else "signal-results")).absolute()
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"{output} already exists. Choose a new --output directory.")
    target = args.target
    if not args.demo and target is None:
        if args.labels or not args.signals.is_dir():
            target = "paired"
        else:
            raise ValueError("目录的评估目标不明确；请指定 --target paired 或 --target mini，然后重试同一任务。")
    if target == "mini":
        if args.labels:
            raise ValueError("Mini batch results do not accept --labels.")
        if not args.signals.is_dir():
            raise ValueError("Mini 目标需要 batch 目录；请修正输入后以 --target mini 重试。")
        for name in ("run.json", "manifest.json"):
            if not (args.signals / name).is_file():
                raise ValueError(f"Mini 目标缺少 {args.signals / name}；请修正输入后以 --target mini 重试。")
        try:
            from .report import write_batch_report

            return write_batch_report(args.signals, output)
        except ImportError as exc:
            raise ValueError(
                f"Mini 评估核心依赖 joseph-mini 加载失败，请重新安装：{_install_command('mini')}\n"
                "修复后请使用原目录和 --target mini 重试。") from exc
    from .signal_report import render_signal_report

    if args.demo:
        result = _demo_result()
        digest = sha256(result["signals"].to_csv(index=False).encode()).hexdigest()
        label_digest = None
    else:
        result, digest, label_digest = _external(args)
    synthetic = True if args.demo else None
    html = render_signal_report(result, demo=synthetic, source_sha256=digest, labels_sha256=label_digest)
    signals = result["signals"]
    strategy = result["summary"]
    mode = "signals_only" if strategy.empty else "assumed" if strategy.assumed.any() else "timed"
    info = {
        "report": str(output / "report.html"),
        "synthetic": synthetic,
        "signal_sha256": digest,
        "first_signal": str(signals.date.min().date()),
        "last_signal": str(signals.date.max().date()),
        "dates": signals.date.nunique(),
        "models": signals.model_id.unique().tolist(),
        "replay": mode,
        "missing_times": int(signals.available_at.isna().sum()),
        "scenarios": len(strategy),
    }
    if label_digest:
        info["labels_sha256"] = label_digest
        info["exclusions"] = len(result["exclusions"])
    info["symbols"] = sorted(signals.symbol.unique().tolist())
    info["horizons"] = sorted(signals.horizon.unique().tolist())
    output.mkdir(mode=0o700, parents=True)
    for name, frame in result.items():
        if name != "metadata" and len(frame.columns):
            if name == "metrics":
                frame = frame.assign(monthly_ic=frame.monthly_ic.map(json.dumps))
            # Keep user-supplied text inert when CSVs are opened in a spreadsheet.
            for key in ("model_id", "symbol", "fold", "return_definition", "label_version"):
                if key in frame:
                    values = frame[key].astype("string")
                    unsafe = values.str.lstrip().str.startswith(("=", "@", "+", "-", "'"), na=False)
                    if unsafe.any():
                        frame = frame.assign(**{key: values.mask(unsafe, "'" + values)})
            frame.to_csv(output / f"{name}.csv", index=False)
    (output / "report.html").write_text(html, encoding="utf-8")
    (output / "run.json").write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return info


def main(argv=None):
    parser = argparse.ArgumentParser(prog="joseph-copilot", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    doctor = commands.add_parser("doctor", help="Report the free path and core and optional capabilities")
    evaluate = commands.add_parser("evaluate", help="Write an offline signal report")
    source = evaluate.add_mutually_exclusive_group(required=True)
    source.add_argument("signals", nargs="?", type=Path,
                        help="Seven-column CSV, signals/labels directory or Mini batch result directory")
    source.add_argument("--demo", action="store_true", help="Evaluate built-in synthetic signals offline")
    evaluate.add_argument("--target", choices=("paired", "mini"), help="Explicit evaluation target; required for directories unless --labels specifies paired evaluation")
    evaluate.add_argument("--labels", type=Path, help="Independent returns CSV (default sibling labels.csv). "
                          "Supply matching labels for the same series.")
    evaluate.add_argument("--output", type=Path, help="New output directory (default demo-results or signal-results)")
    args = parser.parse_args(argv)
    if args.command == "evaluate" and args.demo and (args.labels or args.target):
        parser.error("--labels and --target require an external forecast file or directory")
    try:
        info = _doctor() if args.command == "doctor" else _evaluate(args)
    except ImportError as exc:
        detail = f"{exc}。请修复缺失的依赖，使用原输入和目标重试。"
        print(json.dumps({"error": detail}, ensure_ascii=False), file=sys.stderr)
        return 1
    except PermissionError:
        detail = ("文件读取或写入权限不足，评估操作无法完成。请检查输入文件的读取及目录遍历权限，"
                  "以及输出目录的写入权限，或选择可访问的输入和输出路径后重试。"
                  "可使用免费合成数据运行 joseph-copilot evaluate --demo，并指定可写的 --output 目录。" + _RETRY_OUTPUT)
        print(json.dumps({"error": detail}, ensure_ascii=False), file=sys.stderr)
        return 1
    except (OSError, ValueError) as exc:
        detail = str(exc)
        if isinstance(exc, OSError) and args.command == "evaluate":
            detail += " " + _RETRY_OUTPUT
        print(json.dumps({"error": detail}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(info, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
