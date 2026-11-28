#!/usr/bin/env python3
"""
Benchmark runner for Bandwidth Coloring Problem (BCP) on the 33 GEOM instances.
Usage examples:
    python3 scripts/run_benchmark.py --check-dataset
    python3 scripts/run_benchmark.py --method POP-S-B --mode incremental --limit 5
    python3 scripts/run_benchmark.py --method ASS-S-B --mode multi-shot --amo seqcounter --limit 5
    python3 scripts/run_benchmark.py --method all-baselines --timeout 20
    python3 scripts/run_benchmark.py --method gurobi --timeout 20
    python3 scripts/run_benchmark.py --method cplex-mip --timeout 20
    python3 scripts/run_benchmark.py --method CP-SAT --timeout 20
    python3 scripts/run_benchmark.py --method CPLEX-CP --timeout 20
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

SAT_METHODS = ["ASS-S-B", "POP-S-B", "POPH-S-B"]
ILP_METHODS = ["ASS-I-B", "POP-I-B", "POPH-I-B"]
CP_METHODS = ["CP-SAT", "CPLEX-CP"]

METHOD_CHOICES = (
    SAT_METHODS
    + ILP_METHODS
    + CP_METHODS
    + [
        "gurobi",
        "cplex-mip",
        "cp-sat",
        "cplex-cp",
        "all-sat",
        "all-ilp",
        "all-cp",
        "all-baselines",
        "all",
    ]
)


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


def build_run_configs(args: argparse.Namespace) -> list[tuple[str, str, str, str]]:
    """
    Trả về danh sách các bộ cấu hình (method, backend, mode, amo) cần chạy.
    """
    modes = ["multi-shot", "incremental"] if args.mode == "all" else [args.mode]
    amos = ["pairwise", "seqcounter", "binary", "commander", "product"] if args.amo == "all" else [args.amo]
    ilp_backends = ["gurobi", "cplex-mip"] if args.ilp_backend == "all" else [args.ilp_backend]

    m = args.method
    m_lower = m.lower()

    configs: list[tuple[str, str, str, str]] = []

    def _add_sat(sat_methods: list[str]) -> None:
        for sm in sat_methods:
            for mode in modes:
                if sm == "ASS-S-B":
                    for amo in amos:
                        configs.append((sm, args.solver, mode, amo))
                else:
                    configs.append((sm, args.solver, mode, "order"))

    def _add_ilp(ilp_methods: list[str], backends: list[str]) -> None:
        for backend in backends:
            for im in ilp_methods:
                configs.append((im, backend, "exact", "none"))

    def _add_cp(cp_methods: list[str]) -> None:
        for cm in cp_methods:
            backend = "ortools" if cm == "CP-SAT" else "cplex-cp"
            configs.append((cm, backend, "exact", "none"))

    if m in SAT_METHODS:
        _add_sat([m])
    elif m in ILP_METHODS:
        _add_ilp([m], ilp_backends)
    elif m_lower == "cp-sat":
        _add_cp(["CP-SAT"])
    elif m_lower == "cplex-cp":
        _add_cp(["CPLEX-CP"])
    elif m_lower == "gurobi":
        _add_ilp(ILP_METHODS, ["gurobi"])
    elif m_lower == "cplex-mip":
        _add_ilp(ILP_METHODS, ["cplex-mip"])
    elif m_lower == "all-sat":
        _add_sat(SAT_METHODS)
    elif m_lower == "all-ilp":
        _add_ilp(ILP_METHODS, ilp_backends)
    elif m_lower == "all-cp":
        _add_cp(CP_METHODS)
    elif m_lower == "all-baselines":
        _add_ilp(ILP_METHODS, ilp_backends)
        _add_cp(CP_METHODS)
    elif m_lower == "all":
        _add_sat(SAT_METHODS)
        _add_ilp(ILP_METHODS, ilp_backends)
        _add_cp(CP_METHODS)

    return configs


def main() -> None:
    parser = argparse.ArgumentParser(description="Run BCP benchmarks on 33 GEOM instances.")
    parser.add_argument("--check-dataset", action="store_true", help="Verify all 33 GEOM instances and Greedy UB")
    parser.add_argument(
        "--method",
        type=str,
        default="POP-S-B",
        choices=METHOD_CHOICES,
        help=(
            "Method or solver group to run: "
            "SAT (ASS-S-B, POP-S-B, POPH-S-B, all-sat), "
            "ILP (ASS-I-B, POP-I-B, POPH-I-B, gurobi, cplex-mip, all-ilp), "
            "CP (CP-SAT, CPLEX-CP, all-cp), "
            "all-baselines (ILP + CP), or all (SAT + ILP + CP)"
        ),
    )
    parser.add_argument(
        "--mode",
        type=str,
        default="incremental",
        choices=["multi-shot", "incremental", "all"],
        help="SAT solving mode ('all' runs both multi-shot and incremental)",
    )
    parser.add_argument("--solver", type=str, default="cadical153", help="PySAT solver name for SAT methods")
    parser.add_argument(
        "--ilp-backend",
        type=str,
        default="all",
        choices=["gurobi", "cplex-mip", "all"],
        help="Backend for ILP methods ASS-I-B/POP-I-B/POPH-I-B (default: 'all' -> both gurobi and cplex-mip)",
    )
    parser.add_argument(
        "--amo",
        type=str,
        default="seqcounter",
        choices=["pairwise", "seqcounter", "binary", "commander", "product", "all"],
        help="AMO encoding for ASS-S-B ('all' runs all 5 AMO encodings)",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=8,
        help="Number of search workers for OR-Tools CP-SAT (default: 8)",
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

    configs = build_run_configs(args)

    # Chỉ import các module cần thiết tương ứng với các cấu hình được chọn
    need_sat = any(m in SAT_METHODS for m, _, _, _ in configs)
    need_ilp = any(m in ILP_METHODS for m, _, _, _ in configs)
    need_cp = any(m in CP_METHODS for m, _, _, _ in configs)

    if need_sat:
        from src.sat_order.pop_solver import PopSatBCPSolver
        from src.sat_pairwise.ass_solver import AssignmentBasedSatSolver
    if need_ilp:
        from src.exact_baselines.ilp_solvers import ILPBCPSolver
    if need_cp:
        from src.exact_baselines.cp_solvers import CplexCPBCPSolver, OrToolsCPSatBCPSolver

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

    for method, backend, mode, amo in configs:
        for fpath in files:
            run_idx += 1
            g = load_geom_instance(fpath)
            if method == "ASS-S-B":
                runner = AssignmentBasedSatSolver(
                    solver_name=backend,
                    solving_mode=mode,
                    at_most_one_method=amo,
                    timeout=args.timeout,
                )
            elif method in ("POP-S-B", "POPH-S-B"):
                runner = PopSatBCPSolver(
                    model_type=method, solver_name=backend, mode=mode, timeout=args.timeout
                )
            elif method in ILP_METHODS:
                runner = ILPBCPSolver(
                    model_type=method, backend=backend, timeout=args.timeout
                )
            elif method == "CP-SAT":
                runner = OrToolsCPSatBCPSolver(
                    timeout=args.timeout, num_workers=args.workers
                )
            elif method == "CPLEX-CP":
                runner = CplexCPBCPSolver(timeout=args.timeout)
            else:
                raise ValueError(f"Unsupported method: {method}")

            res, _ = runner.solve(g)
            row = res.to_dict()
            if not fieldnames:
                fieldnames = list(row.keys())
            records_by_key[_row_key(row)] = row
            new_count += 1
            _save_all()

            print(
                f"[{run_idx}/{total_runs}] [{res.method} | {res.solver_backend} | {res.mode} | amo={res.amo_type}] "
                f"{res.instance:<10} UB={res.best_ub} (Optimal={res.solved_optimal}) "
                f"Vars={res.n_vars} Clauses={res.n_clauses} Time={res.total_time_sec:.3f}s"
            )

    print(f"Updated {new_count} records (Total in file: {len(records_by_key)}) -> {out_path}")


if __name__ == "__main__":
    main()
