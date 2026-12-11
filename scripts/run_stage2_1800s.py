#!/usr/bin/env python3
"""
Stage 2 Academic Benchmark Runner (1800s timeout) for Bandwidth Coloring Problem (BCP).

Runs the 8 selected representative configurations across all 33 DIMACS GEOM instances:
  1. POP-S-B   (CaDiCaL, Incremental)       [Order SAT - Stage 1 champion]
  2. POP-S-B   (CaDiCaL, Multi-shot)        [Order SAT - direct Faber et al. SAT 2024 comparison]
  3. POPH-S-B  (CaDiCaL, Incremental)       [Hybrid Order SAT - 3-CNF vs 4-CNF check]
  4. ASS-S-B   (CaDiCaL, Incremental, Cmd)  [Pairwise SAT - best AMO encoding]
  5. CP-SAT    (OR-Tools)                   [Open-source CP baseline]
  6. CPLEX-CP  (IBM CP Optimizer)           [Commercial CP baseline]
  7. ASS-I-B   (Gurobi)                     [Commercial ILP baseline #1]
  8. ASS-I-B   (IBM CPLEX MIP)              [Commercial ILP baseline #2]

Features:
  - Dedicated output CSV (results/raw_logs_1800s/benchmark_stage2_1800s.csv) so Stage 1 (120s)
    logs are never overwritten.
  - Automatic resume: skips any (instance, method, mode, solver_backend, amo_type) already
    recorded in the output CSV (unless --no-resume is passed).
  - Atomic CSV writes after every single instance + gc.collect() between runs for 16 GB RAM safety.
  - Built-in --preflight check to verify Python packages & Gurobi/CPLEX Academic Licenses before
    starting a long overnight run.

Usage examples:
    python scripts/run_stage2_1800s.py --group sat --preflight
    python scripts/run_stage2_1800s.py --group sat --dry-run
    python scripts/run_stage2_1800s.py --group sat --timeout 1800
    python scripts/run_stage2_1800s.py --group sat --timeout 3600 --out results/raw_logs_3600s/benchmark_stage2_sat_3600s.csv
    python scripts/run_stage2_1800s.py --group all --timeout 1800 --workers 8
"""
import argparse
import csv
import gc
import platform
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from src.common.graph_loader import list_geom_instances, load_geom_instance

# Ordered from fastest to slowest so high-value SAT results finish first
STAGE2_CONFIGS: list[tuple[str, str, str, str, str]] = [
    # (group, method, backend, mode, amo)
    ("sat", "POP-S-B",  "cadical153", "incremental", "order"),
    ("sat", "POP-S-B",  "cadical153", "multi-shot",  "order"),
    ("sat", "POPH-S-B", "cadical153", "incremental", "order"),
    ("sat", "POPH-S-B", "cadical153", "multi-shot",  "order"),
    ("sat", "ASS-S-B",  "cadical153", "incremental", "commander"),
    ("cp",  "CP-SAT",   "ortools",    "exact",       "none"),
    ("cp",  "CPLEX-CP", "cplex-cp",   "exact",       "none"),
    ("ilp", "ASS-I-B",  "gurobi",     "exact",       "none"),
    ("ilp", "ASS-I-B",  "cplex-mip",  "exact",       "none"),
]

DEFAULT_OUT = "results/raw_logs_1800s/benchmark_stage2_1800s.csv"


def _row_key(r: dict) -> tuple[str, str, str, str, str]:
    return (
        str(r.get("instance", "")),
        str(r.get("method", "")),
        str(r.get("mode", "")),
        str(r.get("solver_backend", "")),
        str(r.get("amo_type", "")),
    )


def run_preflight(group: str = "all") -> bool:
    """Verify dataset, Python libraries, and (when needed) Gurobi/CPLEX Academic Licenses."""
    print("=" * 72)
    print(f"PREFLIGHT CHECK (group={group}) | Host: {platform.node()} | OS: {platform.platform()}")
    print(f"Python: {sys.version.split()[0]}  |  CPU: {platform.processor()}")
    print("=" * 72)
    all_ok = True

    # 1. Dataset
    files = list_geom_instances(ROOT_DIR / "data/GEOM")
    if len(files) == 33:
        print(f"[OK] Dataset: found all {len(files)} GEOM instances in data/GEOM")
    else:
        print(f"[FAIL] Dataset: expected 33 GEOM instances, found {len(files)}")
        all_ok = False

    # 2. PySAT + CaDiCaL
    if group in ("all", "sat"):
        try:
            from pysat.solvers import Solver
            with Solver(name="cadical153") as s:
                s.add_clause([1, 2])
                assert s.solve() is True
            print("[OK] PySAT (cadical153): ready")
        except Exception as exc:
            print(f"[FAIL] PySAT (cadical153): {exc}")
            all_ok = False

    # 3. OR-Tools CP-SAT & IBM CPLEX CP
    if group in ("all", "cp"):
        try:
            from ortools.sat.python import cp_model
            m = cp_model.CpModel()
            x = m.NewBoolVar("x")
            m.Add(x == 1)
            solver = cp_model.CpSolver()
            assert solver.Solve(m) == cp_model.OPTIMAL
            print("[OK] Google OR-Tools CP-SAT: ready")
        except Exception as exc:
            print(f"[FAIL] Google OR-Tools CP-SAT: {exc}")
            all_ok = False

        try:
            from docplex.cp.model import CpoModel
            mdl = CpoModel()
            v = mdl.integer_var(0, 1, "v")
            mdl.add(v == 1)
            sol = mdl.solve(LogVerbosity="Quiet")
            assert sol is not None
            print("[OK] IBM CPLEX CP Optimizer (cpoptimizer): ready")
        except Exception as exc:
            print(f"[FAIL] IBM CPLEX CP Optimizer: {exc}")
            print("       -> Hint: Ensure CPLEX Studio cpoptimizer binary is in PATH")
            all_ok = False

    # 4. Gurobi & IBM CPLEX MIP
    if group in ("all", "ilp"):
        try:
            import gurobipy as gp
            env = gp.Env(empty=True)
            env.setParam("OutputFlag", 0)
            env.start()
            m = gp.Model(env=env)
            m.addVars(2500, vtype=gp.GRB.BINARY)
            m.optimize()
            m.dispose()
            env.dispose()
            print("[OK] Gurobi Optimizer: full/Academic license verified (>2000 vars)")
        except Exception as exc:
            print(f"[FAIL] Gurobi Optimizer: {exc}")
            print("       -> Hint: Install Gurobi Academic License (grbgetkey) or set GRB_LICENSE_FILE")
            all_ok = False

        try:
            import cplex
            cpx = cplex.Cplex()
            cpx.set_log_stream(None)
            cpx.set_results_stream(None)
            cpx.variables.add(names=[f"x{i}" for i in range(1500)], types=["B"] * 1500)
            cpx.solve()
            cpx.end()
            print("[OK] IBM CPLEX MIP: full/Academic license verified (>1000 vars)")
        except Exception as exc:
            print(f"[FAIL] IBM CPLEX MIP: {exc}")
            print("       -> Hint: Install IBM ILOG CPLEX Optimization Studio (Academic) and its Python API")
            all_ok = False

    print("=" * 72)
    if all_ok:
        print(f"ALL CHECKS PASSED for group='{group}'! Machine is ready.")
    else:
        print("SOME CHECKS FAILED! Fix the [FAIL] items above before running Stage 2.")
    print("=" * 72)
    return all_ok


def load_existing_records(out_path: Path) -> tuple[dict[tuple, dict], list[str]]:
    records: dict[tuple, dict] = {}
    fieldnames: list[str] = []
    if out_path.exists():
        with out_path.open("r", newline="", encoding="utf-8") as f_in:
            reader = csv.DictReader(f_in)
            if reader.fieldnames:
                fieldnames = list(reader.fieldnames)
            for row in reader:
                records[_row_key(row)] = row
    return records, fieldnames


def save_records_atomic(out_path: Path, records: dict[tuple, dict], fieldnames: list[str]) -> None:
    if not records:
        return
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cols = fieldnames or list(next(iter(records.values())).keys())
    tmp_path = out_path.with_suffix(out_path.suffix + ".tmp")
    with tmp_path.open("w", newline="", encoding="utf-8") as f_out:
        writer = csv.DictWriter(f_out, fieldnames=cols)
        writer.writeheader()
        writer.writerows(records.values())
    tmp_path.replace(out_path)


def format_duration(seconds: float) -> str:
    sec = int(max(0, seconds))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}h{m:02d}m{s:02d}s"


class _LogWriter:
    """Print to stdout and append to a UTF-8 log file simultaneously."""

    def __init__(self, log_path: Path | None):
        self.log_path = log_path
        if self.log_path is not None:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, msg: str) -> None:
        print(msg, flush=True)
        if self.log_path is not None:
            with self.log_path.open("a", encoding="utf-8") as f:
                f.write(msg + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Stage 2 (1800s) BCP Benchmark Runner (8 configs).")
    parser.add_argument("--preflight", action="store_true", help="Check packages and licenses, then exit")
    parser.add_argument("--dry-run", action="store_true", help="Print planned runs and resume status, then exit")
    parser.add_argument(
        "--group",
        type=str,
        default="all",
        choices=["all", "sat", "cp", "ilp"],
        help="Run all 8 configs or a specific paradigm group (default: all)",
    )
    parser.add_argument("--timeout", type=float, default=1800.0, help="Timeout per instance in seconds (default: 1800)")
    parser.add_argument("--workers", type=int, default=8, help="Worker threads for OR-Tools CP-SAT (default: 8)")
    parser.add_argument("--out", type=str, default=DEFAULT_OUT, help=f"Output CSV path (default: {DEFAULT_OUT})")
    parser.add_argument("--no-resume", action="store_true", help="Re-run even if already present in output CSV")
    args = parser.parse_args()

    if args.preflight:
        ok = run_preflight(args.group)
        sys.exit(0 if ok else 1)

    selected_configs = [
        (grp, m, b, mode, amo)
        for (grp, m, b, mode, amo) in STAGE2_CONFIGS
        if args.group == "all" or grp == args.group
    ]

    files = list_geom_instances(ROOT_DIR / "data/GEOM")
    out_path = Path(args.out)
    if not out_path.is_absolute():
        out_path = ROOT_DIR / out_path

    records, fieldnames = load_existing_records(out_path)
    total_planned = len(selected_configs) * len(files)

    # Count how many are already completed
    already_done = 0
    for _, method, backend, mode, amo in selected_configs:
        for fpath in files:
            key = (fpath.stem, method, mode, backend, amo)
            if not args.no_resume and key in records:
                already_done += 1

    print("=" * 78)
    print(f"STAGE 2 BENCHMARK | timeout={args.timeout:.0f}s | workers={args.workers} | group={args.group}")
    print(f"Output CSV        | {out_path}")
    print(f"Progress          | {already_done}/{total_planned} already completed, {total_planned - already_done} remaining")
    print("=" * 78)
    for idx, (grp, method, backend, mode, amo) in enumerate(selected_configs, 1):
        done_cfg = sum(
            1
            for fpath in files
            if (not args.no_resume) and ((fpath.stem, method, mode, backend, amo) in records)
        )
        print(f"  {idx}. [{grp.upper():<3}] {method:<9} | {backend:<10} | {mode:<11} | amo={amo:<9} ({done_cfg}/{len(files)} done)")
    print("=" * 78)

    if args.dry_run:
        return

    # Lazy-import only required solver modules
    need_sat = any(grp == "sat" for grp, *_ in selected_configs)
    need_cp = any(grp == "cp" for grp, *_ in selected_configs)
    need_ilp = any(grp == "ilp" for grp, *_ in selected_configs)

    if need_sat:
        from src.sat_order.pop_solver import PopSatBCPSolver
        from src.sat_pairwise.ass_solver import AssignmentBasedSatSolver
    if need_cp:
        from src.exact_baselines.cp_solvers import CplexCPBCPSolver, OrToolsCPSatBCPSolver
    if need_ilp:
        from src.exact_baselines.ilp_solvers import ILPBCPSolver

    session_start = time.perf_counter()
    completed_this_session = 0
    failed_runs: list[str] = []
    run_idx = 0
    logger = _LogWriter(out_path.with_suffix(".log"))
    logger.write(
        f"=== SESSION START {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | "
        f"host={platform.node()} | group={args.group} | timeout={args.timeout:.0f}s ==="
    )

    for grp, method, backend, mode, amo in selected_configs:
        for fpath in files:
            run_idx += 1
            inst_name = fpath.stem
            key = (inst_name, method, mode, backend, amo)

            if not args.no_resume and key in records:
                continue

            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            logger.write(
                f"[{now_str}] START [{run_idx}/{total_planned}] "
                f"{method} | {backend} | {mode} | amo={amo} | {inst_name} ..."
            )

            try:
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
                        model_type=method,
                        solver_name=backend,
                        mode=mode,
                        timeout=args.timeout,
                    )
                elif method == "ASS-I-B":
                    runner = ILPBCPSolver(
                        model_type=method,
                        backend=backend,
                        timeout=args.timeout,
                    )
                elif method == "CP-SAT":
                    runner = OrToolsCPSatBCPSolver(
                        timeout=args.timeout,
                        num_workers=args.workers,
                    )
                elif method == "CPLEX-CP":
                    runner = CplexCPBCPSolver(timeout=args.timeout)
                else:
                    raise ValueError(f"Unsupported method: {method}")

                res, _ = runner.solve(g)
                row = res.to_dict()
                if not fieldnames:
                    fieldnames = list(row.keys())
                records[_row_key(row)] = row
                save_records_atomic(out_path, records, fieldnames)
                completed_this_session += 1

                elapsed = time.perf_counter() - session_start
                logger.write(
                    f"  -> DONE  [{run_idx}/{total_planned}] {res.instance:<10} "
                    f"UB={res.best_ub} Optimal={res.solved_optimal} "
                    f"Time={res.total_time_sec:.2f}s (Session elapsed: {format_duration(elapsed)})"
                )
            except KeyboardInterrupt:
                logger.write("\n[INTERRUPTED] Saved all completed runs safely. Re-run the same command to resume.")
                sys.exit(130)
            except Exception as exc:
                err_tag = f"{method}|{backend}|{mode}|{amo}|{inst_name}: {exc}"
                failed_runs.append(err_tag)
                logger.write(f"  -> [ERROR] {err_tag}")
            finally:
                gc.collect()

    total_elapsed = time.perf_counter() - session_start
    logger.write("=" * 78)
    logger.write(f"STAGE 2 FINISHED | Completed this session: {completed_this_session} | Total in CSV: {len(records)}")
    logger.write(f"Elapsed time     | {format_duration(total_elapsed)}")
    logger.write(f"Saved to         | {out_path}")
    if failed_runs:
        logger.write(f"Failed runs ({len(failed_runs)}):")
        for err in failed_runs:
            logger.write(f"  - {err}")
    logger.write("=" * 78)


if __name__ == "__main__":
    main()
