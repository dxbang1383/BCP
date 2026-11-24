#!/usr/bin/env python3
"""
Benchmark runner for Bandwidth Coloring Problem (BCP) on the 33 GEOM instances.
Usage examples:
    python3 scripts/run_benchmark.py --check-dataset
    python3 scripts/run_benchmark.py --method POP-S-B --mode incremental --limit 5
    python3 scripts/run_benchmark.py --method ASS-S-B --mode multi-shot --amo seqcounter --limit 5
"""
import argparse
import csv
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from src.common.bounds import compute_initial_bounds
from src.common.graph_loader import (
    TABLE5_OPTIMAL,
    get_table3_group,
    list_geom_instances,
    load_geom_instance,
)
from src.common.validator import validate_bcp_solution


def inspect_dataset(data_dir: str = "data/GEOM") -> None:
    files = list_geom_instances(ROOT_DIR / data_dir)
    print(f"Found {len(files)} GEOM instances in '{data_dir}':")
    print(
        f"{'Instance':<10} {'Group':<16} {'|V|':>5} {'|E|':>6} {'avg(d)':>7} "
        f"{'Init LB':>8} {'Greedy UB':>10} {'Paper Opt':>10} {'Valid?':>7}"
    )
    print("-" * 86)
    for fpath in files:
        g = load_geom_instance(fpath)
        lb, ub, col = compute_initial_bounds(g)
        ok, _, _ = validate_bcp_solution(g, col)
        ref_lb, ref_ub, is_opt = TABLE5_OPTIMAL.get(g.name, (-1, -1, False))
        opt_str = str(ref_ub) if is_opt else f"[{ref_lb},{ref_ub}]"
        print(
            f"{g.name:<10} {get_table3_group(g.name):<16} {g.n_vertices:>5} {g.n_edges:>6} "
            f"{g.avg_edge_weight:>7.2f} {lb:>8} {ub:>10} {opt_str:>10} {str(ok):>7}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run BCP benchmarks on 33 GEOM instances.")
    parser.add_argument("--check-dataset", action="store_true", help="Verify all 33 GEOM instances and Greedy UB")
    parser.add_argument(
        "--method",
        type=str,
        default="POP-S-B",
        choices=["ASS-S-B", "POP-S-B", "POPH-S-B", "all"],
        help="Method to run ('all' runs ASS-S-B, POP-S-B, and POPH-S-B)",
    )
    parser.add_argument(
        "--mode",
        type=str,
        default="incremental",
        choices=["multi-shot", "incremental", "all"],
        help="Solving mode ('all' runs both multi-shot and incremental)",
    )
    parser.add_argument("--solver", type=str, default="cadical153", help="PySAT solver name")
    parser.add_argument(
        "--amo",
        type=str,
        default="seqcounter",
        choices=["pairwise", "seqcounter", "binary", "commander", "product", "all"],
        help="AMO encoding for ASS-S-B ('all' runs all 5 AMO encodings)",
    )
    parser.add_argument(
        "--instance",
        type=str,
        default="",
        help="Optional path to a single .col file or directory (default: data/GEOM)",
    )
    parser.add_argument("--timeout", type=float, default=60.0, help="Timeout per instance in seconds")
    parser.add_argument("--limit", type=int, default=0, help="Max number of instances to run (0 = all 33)")
    parser.add_argument("--out", type=str, default="results/raw_logs/benchmark.csv", help="Output CSV path")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite output CSV instead of appending/updating")
    args = parser.parse_args()

    if args.check_dataset:
        inspect_dataset()
        return

    from src.sat_order.pop_solver import PopSatBCPSolver
    from src.sat_pairwise.ass_solver import AssSatBCPSolver

    # Xác định danh sách file dữ liệu cần chạy
    if args.instance:
        inst_path = Path(args.instance)
        if not inst_path.is_absolute():
            inst_path = ROOT_DIR / inst_path
        if inst_path.is_file():
            files = [inst_path]
        else:
            files = list_geom_instances(inst_path)
    else:
        files = list_geom_instances(ROOT_DIR / "data/GEOM")

    if args.limit > 0:
        files = files[: args.limit]

    # Xây dựng danh sách các cấu hình (method, mode, amo) cần chạy
    methods = ["ASS-S-B", "POP-S-B", "POPH-S-B"] if args.method == "all" else [args.method]
    modes = ["multi-shot", "incremental"] if args.mode == "all" else [args.mode]
    amos = ["pairwise", "seqcounter", "binary", "commander", "product"] if args.amo == "all" else [args.amo]

    configs: list[tuple[str, str, str]] = []
    for method in methods:
        for mode in modes:
            if method == "ASS-S-B":
                for amo in amos:
                    configs.append((method, mode, amo))
            else:
                # POP-S-B và POPH-S-B không dùng tham số amo
                configs.append((method, mode, "-"))

    out_path = ROOT_DIR / args.out
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Đọc dữ liệu cũ trong file CSV (nếu có và không bật --overwrite) để gộp/cập nhật chứ không ghi đè mất dữ liệu
    def _row_key(r: dict) -> tuple:
        return (
            str(r.get("instance", "")),
            str(r.get("method", "")),
            str(r.get("mode", "")),
            str(r.get("solver_backend", "")),
            str(r.get("amo_type", "")),
        )

    records_by_key: dict[tuple, dict] = {}
    fieldnames: list[str] = []
    if out_path.exists() and not args.overwrite:
        with out_path.open("r", newline="", encoding="utf-8") as f_in:
            reader = csv.DictReader(f_in)
            if reader.fieldnames:
                fieldnames = list(reader.fieldnames)
            for existing_row in reader:
                records_by_key[_row_key(existing_row)] = existing_row

    def _save_all() -> None:
        if not records_by_key:
            return
        cols = fieldnames if fieldnames else list(next(iter(records_by_key.values())).keys())
        with out_path.open("w", newline="", encoding="utf-8") as f_out:
            writer = csv.DictWriter(f_out, fieldnames=cols)
            writer.writeheader()
            writer.writerows(records_by_key.values())

    new_count = 0
    total_runs = len(configs) * len(files)
    run_idx = 0

    for method, mode, amo in configs:
        for fpath in files:
            run_idx += 1
            g = load_geom_instance(fpath)
            if method == "ASS-S-B":
                runner = AssSatBCPSolver(
                    solver_name=args.solver, mode=mode, amo_type=amo, timeout=args.timeout
                )
            else:
                runner = PopSatBCPSolver(
                    model_type=method, solver_name=args.solver, mode=mode, timeout=args.timeout
                )
            res, _ = runner.solve(g)
            row = res.to_dict()
            if not fieldnames:
                fieldnames = list(row.keys())
            records_by_key[_row_key(row)] = row
            new_count += 1
            _save_all()

            print(
                f"[{run_idx}/{total_runs}] [{res.method} | {res.mode} | amo={res.amo_type}] {res.instance:<10} "
                f"UB={res.best_ub} (Optimal={res.solved_optimal}) "
                f"Vars={res.n_vars} Clauses={res.n_clauses} Time={res.total_time_sec:.3f}s"
            )

    print(f"Updated {new_count} records (Total in file: {len(records_by_key)}) -> {out_path}")


if __name__ == "__main__":
    main()
