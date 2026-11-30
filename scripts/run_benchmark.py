#!/usr/bin/env python3
"""
Benchmark runner for Bandwidth Coloring Problem (BCP) on the 33 GEOM instances.
Usage examples:
    python3 scripts/run_benchmark.py --check-dataset
    python3 scripts/run_benchmark.py --task ass --timeout 300
    python3 scripts/run_benchmark.py --task pop --timeout 300
    python3 scripts/run_benchmark.py --task baselines --timeout 300
    python3 scripts/run_benchmark.py --task all --timeout 300
    python3 scripts/run_benchmark.py --method POP-S-B --mode incremental --limit 5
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

TASK_OUTPUT_FILES = {
    "ass": "results/raw_logs/benchmark_ass.csv",
    "pop": "results/raw_logs/benchmark_pop.csv",
    "baselines": "results/raw_logs/benchmark_baselines.csv",
}


def get_task_for_method(method: str) -> str:
    """Ánh xạ tên phương pháp về nhóm nhiệm vụ tương ứng ('ass', 'pop', hoặc 'baselines')."""
    if method == "ASS-S-B":
        return "ass"
    if method in ("POP-S-B", "POPH-S-B"):
        return "pop"
    return "baselines"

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
    all_modes = ["multi-shot", "incremental"]
    all_amos = ["pairwise", "seqcounter", "binary", "commander", "product"]
    all_ilp_backends = ["gurobi", "cplex-mip"]

    modes = all_modes if args.mode == "all" else [args.mode]
    amos = all_amos if args.amo == "all" else [args.amo]
    ilp_backends = all_ilp_backends if args.ilp_backend == "all" else [args.ilp_backend]

    configs: list[tuple[str, str, str, str]] = []

    def _add_sat(sat_methods: list[str], use_modes: list[str], use_amos: list[str]) -> None:
        for sm in sat_methods:
            for mode in use_modes:
                if sm == "ASS-S-B":
                    for amo in use_amos:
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

    # Nếu truyền --task (ass, pop, baselines, hoặc all), tự động lấy trọn bộ cấu hình của nhóm nhiệm vụ đó
    if args.task:
        if args.task in ("ass", "all"):
            _add_sat(["ASS-S-B"], all_modes, all_amos)
        if args.task in ("pop", "all"):
            _add_sat(["POP-S-B", "POPH-S-B"], all_modes, all_amos)
        if args.task in ("baselines", "all"):
            _add_ilp(ILP_METHODS, all_ilp_backends)
            _add_cp(CP_METHODS)
        return configs

    m = args.method
    m_lower = m.lower()

    if m in SAT_METHODS:
        _add_sat([m], modes, amos)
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
        _add_sat(SAT_METHODS, modes, amos)
    elif m_lower == "all-ilp":
        _add_ilp(ILP_METHODS, ilp_backends)
    elif m_lower == "all-cp":
        _add_cp(CP_METHODS)
    elif m_lower == "all-baselines":
        _add_ilp(ILP_METHODS, ilp_backends)
        _add_cp(CP_METHODS)
    elif m_lower == "all":
        _add_sat(SAT_METHODS, modes, amos)
        _add_ilp(ILP_METHODS, ilp_backends)
        _add_cp(CP_METHODS)

    return configs


def main() -> None:
    parser = argparse.ArgumentParser(description="Run BCP benchmarks on 33 GEOM instances.")
    parser.add_argument("--check-dataset", action="store_true", help="Verify all 33 GEOM instances and Greedy UB")
    parser.add_argument(
        "--task",
        type=str,
        default="",
        choices=["", "ass", "pop", "baselines", "all"],
        help=(
            "Run full benchmark for a specific task group and automatically write to its own CSV: "
            "ass (ASS-S-B -> benchmark_ass.csv), "
            "pop (POP-S-B/POPH-S-B -> benchmark_pop.csv), "
            "baselines (ILP/CP baselines -> benchmark_baselines.csv), "
            "all (all 3 tasks into 3 separate CSV files)"
        ),
    )
    parser.add_argument(
        "--split-by-task",
        action="store_true",
        help="Automatically route output rows into separate per-task CSV files in results/raw_logs/",
    )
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
    parser.add_argument("--timeout", type=float, default=300.0, help="Timeout per instance in seconds (default: 60)")
    parser.add_argument("--limit", type=int, default=0, help="Max number of instances to run (0 = all 33)")
    parser.add_argument("--out", type=str, default="", help="Output CSV path (default: results/raw_logs/benchmark.csv, or per-task CSV when using --task / --split-by-task)")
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

    split_by_task = bool(args.split_by_task or args.task)
    explicit_out = args.out.strip()

    def _resolve_out_path(method: str) -> Path:
        # Nếu dùng --task (ass, pop, baselines) kèm --out tùy chỉnh thì ưu tiên --out;
        # còn nếu không truyền --out (hoặc dùng --task all / --split-by-task) thì tách file theo từng nhiệm vụ.
        if explicit_out and not (args.task == "all" or args.split_by_task):
            p = Path(explicit_out)
            return p if p.is_absolute() else ROOT_DIR / p
        if split_by_task:
            task_name = get_task_for_method(method)
            return ROOT_DIR / TASK_OUTPUT_FILES[task_name]
        p = Path(explicit_out or "results/raw_logs/benchmark.csv")
        return p if p.is_absolute() else ROOT_DIR / p

    # Đọc dữ liệu cũ trong từng file CSV đích (nếu có và không bật --overwrite) để gộp/cập nhật chứ không ghi đè mất dữ liệu
    def _row_key(r: dict) -> tuple:
        return (
            str(r.get("instance", "")),
            str(r.get("method", "")),
            str(r.get("mode", "")),
            str(r.get("solver_backend", "")),
            str(r.get("amo_type", "")),
        )

    records_by_file: dict[Path, dict[tuple, dict]] = {}
    fieldnames_by_file: dict[Path, list[str]] = {}
    updated_counts_by_file: dict[Path, int] = {}

    def _ensure_file_loaded(target_path: Path) -> None:
        if target_path in records_by_file:
            return
        target_path.parent.mkdir(parents=True, exist_ok=True)
        records: dict[tuple, dict] = {}
        cols: list[str] = []
        if target_path.exists() and not args.overwrite:
            with target_path.open("r", newline="", encoding="utf-8") as f_in:
                reader = csv.DictReader(f_in)
                if reader.fieldnames:
                    cols = list(reader.fieldnames)
                for existing_row in reader:
                    records[_row_key(existing_row)] = existing_row
        records_by_file[target_path] = records
        fieldnames_by_file[target_path] = cols
        updated_counts_by_file[target_path] = 0

    def _save_file(target_path: Path) -> None:
        records = records_by_file[target_path]
        if not records:
            return
        cols = fieldnames_by_file[target_path] or list(next(iter(records.values())).keys())
        with target_path.open("w", newline="", encoding="utf-8") as f_out:
            writer = csv.DictWriter(f_out, fieldnames=cols)
            writer.writeheader()
            writer.writerows(records.values())

    total_runs = len(configs) * len(files)
    run_idx = 0

    for method, backend, mode, amo in configs:
        target_path = _resolve_out_path(method)
        _ensure_file_loaded(target_path)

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
            if not fieldnames_by_file[target_path]:
                fieldnames_by_file[target_path] = list(row.keys())
            records_by_file[target_path][_row_key(row)] = row
            updated_counts_by_file[target_path] += 1
            _save_file(target_path)

            print(
                f"[{run_idx}/{total_runs}] [{res.method} | {res.solver_backend} | {res.mode} | amo={res.amo_type}] "
                f"{res.instance:<10} UB={res.best_ub} (Optimal={res.solved_optimal}) "
                f"Vars={res.n_vars} Clauses={res.n_clauses} Time={res.total_time_sec:.3f}s -> {target_path.name}"
            )

    for target_path, updated_count in updated_counts_by_file.items():
        total_in_file = len(records_by_file[target_path])
        print(f"Updated {updated_count} records (Total in file: {total_in_file}) -> {target_path}")


if __name__ == "__main__":
    main()
