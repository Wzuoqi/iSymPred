"""Command-line entry point for the lab framework.

Usage::

    venv/bin/python -m lab <verb> [options]

Verbs:
    status      Show / check / rewrite the direction registry in lab/README.md
    new         Scaffold a new candidate direction from lab/_template/
    splits      Build DOI-blocked folds + fold-filtered record_db (Step B1)
    baselines   Run the four fixed baseline score tables (Step B2)
    eval        Score tables -> metrics.json (Step B1)
    scoreboard  Render lab/results/scoreboard.md (Step B1)

Only the standard library is used so the CLI runs in any environment;
pandas/scipy/sklearn imports happen inside the Step B1 verbs.
"""

from __future__ import annotations

import argparse
import sys
import time
from typing import List, Optional

from lab import DATA_LAB_ROOT, LAB_ROOT, REPO_ROOT, RESULTS_DIR
from lab.common import registry, scaffold


def cmd_status(args: argparse.Namespace) -> int:
    """Handle ``lab status``: print, --check or --write the registry."""
    directions = registry.scan_directions(LAB_ROOT)
    if args.write:
        registry.write_registry(directions)
        problems = registry.check_sync(directions)
        if problems:
            for p in problems:
                print(f"[WARN] {p}", file=sys.stderr)
            return 1
        print(f"OK: 已重新生成登记表（{len(directions)} 个方向），登记表与目录一致。")
        return 0
    if args.check:
        problems = registry.check_sync(directions)
        if problems:
            for p in problems:
                print(f"[FAIL] {p}", file=sys.stderr)
            return 1
        print(f"OK: {len(directions)} 个方向，登记表与目录一致。")
        return 0
    print(registry.render_registry(directions, LAB_ROOT))
    print(
        "\n提示: --check 校验一致性（提交前跑）; --write 重新生成; "
        "状态含义: proposed -> active -> promoted / parked / killed"
    )
    return 0


def cmd_new(args: argparse.Namespace) -> int:
    """Handle ``lab new``: scaffold one direction directory."""
    deps = [d.strip() for d in args.deps.split(",")] if args.deps else []
    try:
        dest = scaffold.create_direction(
            lab_root=LAB_ROOT,
            dir_id=args.id,
            title=args.title,
            proposal=args.proposal,
            deps=deps,
            needs_gpu=args.gpu,
            weeks=args.weeks,
        )
    except ValueError as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 1
    print(f"已创建 {dest}")
    print("下一步:")
    print("  1. 填写 STATUS.md 第 3/4 节（成功判据 / 止损判据）——转 active 前必填")
    print("  2. 运行: venv/bin/python -m lab status --write")
    return 0


def cmd_splits(args: argparse.Namespace) -> int:
    """Handle ``lab splits``: build DOI-blocked folds (currently the only
    implemented protocol is doi_blocked_v1)."""
    from lab.common.assets import (
        build_function_universe,
        default_asset_paths,
        load_function_tag,
        load_labels,
        load_record_db,
        sha256_of_file,
    )
    from lab.common.splits import PROTOCOL_DCI, generate_doi_blocked_splits

    if args.protocol != PROTOCOL_DCI:
        print(
            f"[FAIL] 协议 {args.protocol!r} 尚未实现；当前仅有 {PROTOCOL_DCI}",
            file=sys.stderr,
        )
        return 1

    paths = default_asset_paths(REPO_ROOT)
    splits_dir = DATA_LAB_ROOT / "splits" / args.protocol
    if splits_dir.exists() and any(splits_dir.iterdir()) and not args.force:
        print(f"[FAIL] 已存在: {splits_dir}（--force 覆盖）", file=sys.stderr)
        return 1

    import shutil

    if splits_dir.exists():
        shutil.rmtree(splits_dir)

    record_db = load_record_db(paths.record_db)
    universe = build_function_universe(record_db)
    labels = load_labels(paths.labels)
    from lab.common.assets import build_sample_index

    sample_index = build_sample_index(paths.standardized_dirs)
    print(
        f"输入: record_db {len(record_db)} 行 | 标注 {len(labels)} 行 | "
        f"可评估样本 {len(sample_index)} | 功能全集 {len(universe)}"
    )
    print(f"输出: {splits_dir}  (k={args.k})")

    result = generate_doi_blocked_splits(
        record_db=record_db,
        labels=labels,
        sample_index=sample_index,
        out_dir=splits_dir,
        k=args.k,
        function_tag_src=paths.function_tag,
        function_universe=universe,
        input_hashes={
            "record_db.tsv": sha256_of_file(paths.record_db),
            "function_tag.tsv": sha256_of_file(paths.function_tag),
            "labels260331.tab": sha256_of_file(paths.labels),
        },
    )
    for line in result.audit:
        print(f"  {line}")
    print("切分完成。下一步: venv/bin/python -m lab baselines（Step B2）")
    return 0


def cmd_eval(args: argparse.Namespace) -> int:
    """Handle ``lab eval``: score tables -> metrics.json."""
    from lab.common import evaluate
    from lab.common.baselines import LEAKAGE_BY_METHOD

    methods: List[str]
    if args.method == "all-baselines":
        found = evaluate.find_method_score_dirs(args.protocol, DATA_LAB_ROOT)
        if not found:
            print(
                f"[FAIL] {DATA_LAB_ROOT / 'scores'} 下没有可评估的方法；先运行 lab baselines",
                file=sys.stderr,
            )
            return 1
        methods = sorted(found)
    else:
        methods = [args.method]

    ctx = evaluate.EvalContext.build(
        DATA_LAB_ROOT / "splits" / args.protocol, _asset_paths(), REPO_ROOT
    )
    failures = 0
    for method in methods:
        scores_dir = (
            evaluate.find_method_score_dirs(args.protocol, DATA_LAB_ROOT).get(method)
            if args.scores_dir is None
            else DATA_LAB_ROOT / "scores" / method / args.protocol
        )
        if scores_dir is None or not scores_dir.is_dir():
            print(f"[FAIL] 找不到 {method} 的打分表目录", file=sys.stderr)
            failures += 1
            continue
        leakage = args.leakage or LEAKAGE_BY_METHOD.get(method, "CLEAN")
        out_path = (
            args.output
            if args.output
            else evaluate.default_output_path(method, args.protocol, REPO_ROOT)
        )
        payload = evaluate.evaluate_method(
            method,
            scores_dir,
            ctx,
            out_path,
            leakage=leakage,
        )
        row_ap = payload["summary"].get("row_average_precision")
        sample_auprc = payload["summary"].get("sample_auprc")
        print(
            f"  {method}: Row AP {row_ap['mean']:.3f}±{row_ap['std']:.3f} | "
            f"Sample AUPRC {sample_auprc['mean']:.3f}±{sample_auprc['std']:.3f} "
            f"| {payload['leakage_status']} -> {out_path}"
        )
    return 1 if failures else 0


def _asset_paths():
    from lab.common.assets import default_asset_paths

    return default_asset_paths(REPO_ROOT)


def cmd_scoreboard(args: argparse.Namespace) -> int:
    """Handle ``lab scoreboard``: render lab/results/scoreboard.md."""
    from lab.common import scoreboard

    out_path = args.output if args.output else RESULTS_DIR / "scoreboard.md"
    records = scoreboard.collect_metrics(args.protocol, LAB_ROOT)
    if not records:
        print(
            f"[FAIL] {args.protocol} 还没有任何 metrics.json（先运行 lab eval）",
            file=sys.stderr,
        )
        return 1
    path = scoreboard.write_scoreboard(args.protocol, out_path, LAB_ROOT)
    print(f"已生成 {path}（{len(records)} 个方法）")
    return 0


def cmd_baselines(args: argparse.Namespace) -> int:
    """Handle ``lab baselines``: produce the fixed baseline score tables."""
    from lab.common.assets import default_asset_paths
    from lab.common.baselines import ALL_METHODS, BaselineRunner, LEAKAGE_BY_METHOD
    from lab.common.splits import PROTOCOL_DCI

    if args.protocol != PROTOCOL_DCI:
        print(f"[FAIL] 协议 {args.protocol!r} 尚未实现；当前仅有 {PROTOCOL_DCI}", file=sys.stderr)
        return 1
    splits_dir = DATA_LAB_ROOT / "splits" / args.protocol
    if not splits_dir.is_dir():
        print(f"[FAIL] 切分不存在: {splits_dir}（先运行 lab splits）", file=sys.stderr)
        return 1

    selection = {
        "all": list(ALL_METHODS),
        "record": ["record_predictor"],
        "prob": ["record_probabilistic"],
        "pu-quick": ["pu_pretrained"],
        "pu-retrain": ["pu_retrained"],
    }.get(args.methods)
    if selection is None:
        print(f"[FAIL] -m/--methods 取值: all | record | prob | pu-quick | pu-retrain", file=sys.stderr)
        return 1

    runner = BaselineRunner(
        paths=default_asset_paths(REPO_ROOT),
        splits_dir=splits_dir,
        protocol=args.protocol,
        threads=args.threads,
        limit=args.limit,
    )
    started = time.time()
    for method in selection:
        print(f"=== {method} ({LEAKAGE_BY_METHOD.get(method, 'CLEAN')}) ===", flush=True)
        runner.run(method)
    if args.limit:
        print(
            f"\n计时探针模式（--limit {args.limit}）：打分表未写入。"
            "去掉 --limit 跑全量。"
        )
    print(f"总耗时 {(time.time() - started) / 60:.1f} min")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m lab",
        description="iSymPred 候选算法实验室（见 lab/README.md）",
    )
    sub = parser.add_subparsers(dest="verb", required=True)

    p_status = sub.add_parser("status", help="查看 / 校验 / 重新生成方向登记表")
    p_status.add_argument("--check", action="store_true", help="校验登记表与目录一致，不一致时退出码 1")
    p_status.add_argument("--write", action="store_true", help="按目录现状重新生成 lab/README.md 登记表")
    p_status.set_defaults(func=cmd_status)

    p_new = sub.add_parser("new", help="从 lab/_template/ 新建一个候选方向目录")
    p_new.add_argument("id", help="方向 ID，形如 d08_example")
    p_new.add_argument("--title", required=True, help="方向中文名称")
    p_new.add_argument("--proposal", default="", help="提案文档路径（logs/08_algorithm_proposals/...）")
    p_new.add_argument("--deps", default="", help="逗号分隔的额外依赖，如 'numpyro,pymc'")
    p_new.add_argument("--gpu", action="store_true", help="训练期需要 GPU")
    p_new.add_argument("--weeks", default="TBD", help="预估工作量（人周），如 '6-10'")
    p_new.set_defaults(func=cmd_new)

    p_splits = sub.add_parser("splits", help="生成 DOI-blocked 评估切分（折清单 + 折内过滤数据库）")
    p_splits.add_argument("-p", "--protocol", default="doi_blocked_v1", help="评估协议")
    p_splits.add_argument("-k", type=int, default=5, help="折数（默认 5）")
    p_splits.add_argument("--force", action="store_true", help="覆盖已存在的切分目录")
    p_splits.set_defaults(func=cmd_splits)

    p_eval = sub.add_parser("eval", help="打分表 -> metrics.json")
    p_eval.add_argument("-m", "--method", required=True, help="方法名（或 all-baselines）")
    p_eval.add_argument("-p", "--protocol", default="doi_blocked_v1", help="评估协议")
    p_eval.add_argument(
        "--leakage",
        choices=("CLEAN", "LEAKED"),
        default=None,
        help="泄漏状态标注（默认：pu_pretrained=LEAKED，其余 CLEAN）",
    )
    p_eval.add_argument("-s", "--scores-dir", default=None, help="打分表目录（默认 data/build/lab/scores/<m>/<p>/）")
    p_eval.add_argument("-o", "--output", default=None, help="metrics.json 输出路径")
    p_eval.set_defaults(func=cmd_eval)

    p_board = sub.add_parser("scoreboard", help="汇总生成 lab/results/scoreboard.md")
    p_board.add_argument("-p", "--protocol", default="doi_blocked_v1", help="评估协议")
    p_board.add_argument("-o", "--output", default=None, help="输出路径（默认 lab/results/scoreboard.md）")
    p_board.set_defaults(func=cmd_scoreboard)

    p_base = sub.add_parser("baselines", help="运行固定基线（record/prob/pu-quick/pu-retrain/all）")
    p_base.add_argument("-p", "--protocol", default="doi_blocked_v1", help="评估协议")
    p_base.add_argument(
        "-m", "--methods", default="all",
        help="all | record | prob | pu-quick | pu-retrain（默认 all）",
    )
    p_base.add_argument("-t", "--threads", type=int, default=8, help="并行 worker 数（默认 8）")
    p_base.add_argument(
        "--limit", type=int, default=None,
        help="计时探针：每折只跑前 N 个样本，不写打分表",
    )
    p_base.set_defaults(func=cmd_baselines)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
