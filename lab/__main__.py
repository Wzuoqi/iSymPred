"""Command-line entry point for the lab framework.

Usage::

    venv/bin/python -m lab <verb> [options]

Verbs:
    status      Show / check / rewrite the direction registry in lab/README.md
    new         Scaffold a new candidate direction from lab/_template/
    splits      (Step B) build evaluation fold manifests
    baselines   (Step B) run the three fixed baselines
    eval        (Step B) score tables -> metrics.json
    scoreboard  (Step B) render lab/results/scoreboard.md

Only the standard library is used so the CLI runs in any environment.
"""

from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from lab import LAB_ROOT
from lab.common import registry, scaffold

STEP_B_HINT = (
    "该命令属于 Step B（评估基建），尚未实现。当前进度与计划见 lab/README.md。"
)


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


def _step_b_stub(args: argparse.Namespace) -> int:  # noqa: ARG001 (unused args)
    print(f"[未实现] {STEP_B_HINT}", file=sys.stderr)
    return 2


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

    for verb, help_text in (
        ("splits", "(Step B) 生成评估切分与折清单"),
        ("baselines", "(Step B) 运行三条固定基线"),
        ("eval", "(Step B) 打分表 -> metrics.json"),
        ("scoreboard", "(Step B) 汇总生成 lab/results/scoreboard.md"),
    ):
        p = sub.add_parser(verb, help=help_text)
        p.add_argument("-p", "--protocol", default="doi_blocked_v1", help=argparse.SUPPRESS)
        p.set_defaults(func=_step_b_stub)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
