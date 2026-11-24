"""
[Thành viên 3] Constraint Programming formulations for Bandwidth Coloring Problem.

Implemented backends:
    - OR-Tools CP-SAT
    - IBM ILOG CPLEX CP Optimizer (DOcplex CP)

Mathematical model:
    minimize z_max
    s.t. |c(u) - c(v)| >= d(u, v)       for every edge {u, v} in E
         1 <= c(v) <= z_max <= H(G)     for every vertex v in V

The public solver classes follow BaseBCPSolver and return the shared SolverResult
schema so that they can be used by the project's benchmark/reporting pipeline.
"""
from __future__ import annotations

import glob
import math
from pathlib import Path
import shutil
import sys
import time
from typing import Dict, Optional, Tuple

from src.common.base_solver import BaseBCPSolver, SolverResult
from src.common.bounds import compute_initial_bounds
from src.common.graph_loader import BCPGraph, get_table3_group
from src.common.validator import validate_bcp_solution


Coloring = Dict[int, int]


def _make_result(
    graph: BCPGraph,
    *,
    method: str,
    backend: str,
    init_ub: int,
    best_lb: int,
    best_ub: int,
    solved_optimal: bool,
    encode_time: float,
    solve_time: float,
    total_time: float,
) -> SolverResult:
    """Build the project's common result record (CP has no CNF variables/clauses)."""
    return SolverResult(
        instance=graph.name,
        group=get_table3_group(graph.name),
        n_vertices=graph.n_vertices,
        n_edges=graph.n_edges,
        avg_weight=round(graph.avg_edge_weight, 2),
        method=method,
        mode="exact",
        solver_backend=backend,
        amo_type="none",
        n_vars=0,
        n_clauses=0,
        init_ub=init_ub,
        best_lb=best_lb,
        best_ub=best_ub,
        solved_optimal=solved_optimal,
        encode_time_sec=round(encode_time, 4),
        solve_time_sec=round(solve_time, 4),
        total_time_sec=round(total_time, 4),
    )


class OrToolsCPSatBCPSolver(BaseBCPSolver):
    """BCP solver using OR-Tools CP-SAT."""

    def __init__(self, timeout: float = 3600.0, num_workers: int = 8, log_search: bool = False):
        super().__init__(timeout=timeout)
        self.num_workers = max(1, int(num_workers))
        self.log_search = bool(log_search)

    def solve(self, graph: BCPGraph) -> Tuple[SolverResult, Optional[Coloring]]:
        try:
            from ortools.sat.python import cp_model
        except ImportError as exc:
            raise ImportError(
                "OR-Tools is required for OrToolsCPSatBCPSolver. "
                "Install it with `pip install ortools`."
            ) from exc

        t0 = time.perf_counter()
        lb, init_ub, greedy_coloring = compute_initial_bounds(graph)
        best_ub = init_ub
        best_coloring: Optional[Coloring] = dict(greedy_coloring)
        best_lb = lb
        encode_time = 0.0
        solve_time = 0.0

        t_encode = time.perf_counter()
        model = cp_model.CpModel()

        # c[v] is the integer color assigned to vertex v, in [1, H(G)].
        colors = {
            v: model.NewIntVar(1, init_ub, f"c_{v}")
            for v in range(graph.n_vertices)
        }
        z_max = model.NewIntVar(1, init_ub, "z_max")

        # Every edge must satisfy the minimum bandwidth distance.
        for u, v, distance in graph.edges:
            diff = model.NewIntVar(0, init_ub - 1, f"abs_diff_{u}_{v}")
            model.AddAbsEquality(diff, colors[u] - colors[v])
            model.Add(diff >= distance)

        # z_max bounds every assigned color; minimizing it minimizes the span.
        for v in range(graph.n_vertices):
            model.Add(colors[v] <= z_max)
        model.Minimize(z_max)
        encode_time = time.perf_counter() - t_encode

        remaining = self.timeout - (time.perf_counter() - t0)
        if remaining > 0:
            solver = cp_model.CpSolver()
            solver.parameters.max_time_in_seconds = max(0.001, remaining)
            solver.parameters.num_search_workers = self.num_workers
            solver.parameters.log_search_progress = self.log_search

            t_solve = time.perf_counter()
            status = solver.Solve(model)
            solve_time = time.perf_counter() - t_solve

            if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
                candidate = {
                    v: int(solver.Value(colors[v]))
                    for v in range(graph.n_vertices)
                }
                valid, span, _ = validate_bcp_solution(graph, candidate)
                if valid:
                    best_coloring = candidate
                    best_ub = span

            # BestObjectiveBound is a valid lower bound, including on timeout.
            if status in (cp_model.OPTIMAL, cp_model.FEASIBLE, cp_model.UNKNOWN):
                try:
                    bound = float(solver.BestObjectiveBound())
                    if math.isfinite(bound):
                        best_lb = max(best_lb, int(math.ceil(bound - 1e-6)))
                except (AttributeError, ValueError):
                    pass

            solved_optimal = status == cp_model.OPTIMAL
            if solved_optimal:
                # The optimal objective is integral and must match the validated span.
                best_lb = best_ub
        else:
            solved_optimal = False

        total_time = time.perf_counter() - t0
        result = _make_result(
            graph,
            method="CP-SAT",
            backend="ortools",
            init_ub=init_ub,
            best_lb=min(best_lb, best_ub),
            best_ub=best_ub,
            solved_optimal=solved_optimal,
            encode_time=encode_time,
            solve_time=solve_time,
            total_time=total_time,
        )
        return result, best_coloring


class CplexCPBCPSolver(BaseBCPSolver):
    """BCP solver using IBM ILOG CPLEX CP Optimizer through DOcplex CP."""

    def __init__(self, timeout: float = 3600.0, log_output: bool = False):
        super().__init__(timeout=timeout)
        self.log_output = bool(log_output)

    def solve(self, graph: BCPGraph) -> Tuple[SolverResult, Optional[Coloring]]:
        try:
            from docplex.cp.model import CpoModel
        except ImportError as exc:
            raise ImportError(
                "DOcplex CP is required for CplexCPBCPSolver. "
                "Install `docplex` and configure an IBM ILOG CPLEX Optimization Studio "
                "CP Optimizer installation."
            ) from exc

        t0 = time.perf_counter()
        lb, init_ub, greedy_coloring = compute_initial_bounds(graph)
        best_ub = init_ub
        best_coloring: Optional[Coloring] = dict(greedy_coloring)
        best_lb = lb
        encode_time = 0.0
        solve_time = 0.0
        solved_optimal = False

        t_encode = time.perf_counter()
        model = CpoModel()

        colors = {
            v: model.integer_var(min=1, max=init_ub, name=f"c_{v}")
            for v in range(graph.n_vertices)
        }
        z_max = model.integer_var(min=1, max=init_ub, name="z_max")

        for u, v, distance in graph.edges:
            model.add(model.abs(colors[u] - colors[v]) >= distance)

        for v in range(graph.n_vertices):
            model.add(colors[v] <= z_max)

        model.minimize(z_max)
        encode_time = time.perf_counter() - t_encode

        # Tự động tìm file thực thi cpoptimizer trong PATH, .venv/bin, hoặc /opt/ibm/ILOG/
        execfile = shutil.which("cpoptimizer")
        if not execfile:
            venv_cpo = Path(sys.executable).resolve().parent / "cpoptimizer"
            if venv_cpo.is_file():
                execfile = str(venv_cpo)
        if not execfile:
            matches = sorted(glob.glob("/opt/ibm/ILOG/CPLEX_Studio*/cpoptimizer/bin/*/cpoptimizer"))
            if matches:
                execfile = matches[-1]

        remaining = self.timeout - (time.perf_counter() - t0)
        if remaining > 0:
            t_solve = time.perf_counter()
            solve_kwargs = {
                "TimeLimit": max(0.001, remaining),
                "LogVerbosity": "Normal" if self.log_output else "Quiet",
            }
            if execfile:
                solve_kwargs["execfile"] = execfile
            solution = model.solve(**solve_kwargs)
            solve_time = time.perf_counter() - t_solve

            if solution is not None:
                # A solution may be feasible without being proven optimal (e.g. timeout).
                try:
                    candidate = {
                        v: int(solution.get_value(colors[v]))
                        for v in range(graph.n_vertices)
                    }
                    valid, span, _ = validate_bcp_solution(graph, candidate)
                    if valid:
                        best_coloring = candidate
                        best_ub = span
                except (TypeError, ValueError, KeyError):
                    pass

                try:
                    solve_status = str(solution.get_solve_status()).lower()
                    solved_optimal = "optimal" in solve_status
                    if solved_optimal:
                        best_lb = best_ub
                    else:
                        # CPO exposes objective bounds in recent DOcplex versions.
                        bounds = solution.get_objective_bounds()
                        if bounds and bounds[0] is not None:
                            bound = float(bounds[0])
                            if math.isfinite(bound):
                                best_lb = max(best_lb, int(math.ceil(bound - 1e-6)))
                except (AttributeError, TypeError, ValueError):
                    # Keep the safe initial lower bound if this DOcplex version does
                    # not expose objective bounds/status through the same API.
                    pass

        total_time = time.perf_counter() - t0
        result = _make_result(
            graph,
            method="CPLEX-CP",
            backend="cplex-cp",
            init_ub=init_ub,
            best_lb=min(best_lb, best_ub),
            best_ub=best_ub,
            solved_optimal=solved_optimal,
            encode_time=encode_time,
            solve_time=solve_time,
            total_time=total_time,
        )
        return result, best_coloring


# Short aliases retained for convenient imports and backward compatibility.
ORToolsCPSatBCPSolver = OrToolsCPSatBCPSolver
OrToolsCPSatSolver = OrToolsCPSatBCPSolver
CPLEXCPBCPSolver = CplexCPBCPSolver
CplexCPSolver = CplexCPBCPSolver
