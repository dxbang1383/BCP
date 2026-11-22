"""
[Thành viên 3] ILP Formulations for the Bandwidth Coloring Problem (BCP).

Implemented formulations from Faber, Jabrayilov, and Mutzel (SAT 2024):
    * ASS-I-B: assignment formulation, Equations (3a)-(3d)
    * POP-I-B: partial-ordering formulation, Equations (4a)-(4f), (17)
    * POPH-I-B: hybrid partial-ordering formulation, Equations (4a)-(4b),
      (4e)-(4f), (5a)-(5b), and (18)

Backends:
    * Gurobi (gurobipy)
    * IBM ILOG CPLEX MIP (cplex)

The module only imports a backend when that backend is selected, so importing
this file does not require both commercial solver packages to be installed.
"""

from __future__ import annotations

import math
import time
from typing import Dict, List, Optional, Tuple, Any

from src.common.base_solver import BaseBCPSolver, SolverResult
from src.common.bounds import compute_initial_bounds
from src.common.graph_loader import BCPGraph, get_table3_group
from src.common.validator import validate_bcp_solution


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

_FORMULATIONS = {"ASS-I-B", "POP-I-B", "POPH-I-B"}
_BACKENDS = {"gurobi", "cplex-mip"}


def _validate_model_type(model_type: str) -> str:
    normalized = model_type.upper().replace("_", "-")
    if normalized not in _FORMULATIONS:
        raise ValueError(
            f"Unknown ILP formulation {model_type!r}. Choose one of "
            f"{sorted(_FORMULATIONS)}."
        )
    return normalized


def _validate_backend(backend: str) -> str:
    normalized = backend.lower().replace("_", "-")
    if normalized in {"cplex", "cplex-mip", "ibm-cplex"}:
        return "cplex-mip"
    if normalized in {"gurobi", "grb"}:
        return "gurobi"
    raise ValueError("backend must be 'gurobi' or 'cplex-mip'.")


def _initial_solution(graph: BCPGraph):
    lb, ub, coloring = compute_initial_bounds(graph)
    valid, span, message = validate_bcp_solution(graph, coloring)
    if not valid:
        raise RuntimeError(f"The Greedy initial coloring is invalid: {message}")
    return lb, ub, coloring, span


def _decode_assignment(
    graph: BCPGraph, H: int, values: Dict[Tuple[int, int], float]
) -> Optional[Dict[int, int]]:
    coloring: Dict[int, int] = {}
    for v in range(graph.n_vertices):
        selected = [i for i in range(1, H + 1) if values.get((v, i), 0.0) > 0.5]
        if len(selected) != 1:
            return None
        coloring[v] = selected[0]
    valid, _, _ = validate_bcp_solution(graph, coloring)
    return coloring if valid else None


def _decode_order(
    graph: BCPGraph, H: int, values: Dict[Tuple[int, int], float]
) -> Optional[Dict[int, int]]:
    """Decode y[v,i] = 1 iff color i is strictly smaller than c(v)."""
    coloring: Dict[int, int] = {}
    for v in range(graph.n_vertices):
        color = 1
        for i in range(1, H + 1):
            if values.get((v, i), 0.0) < 0.5:
                color = i
                break
        else:
            # y[v,H] is fixed to zero, so this branch is only defensive.
            color = H
        coloring[v] = color
    valid, _, _ = validate_bcp_solution(graph, coloring)
    return coloring if valid else None


def _round_lower_bound(value: Optional[float], fallback: int) -> int:
    if value is None or not math.isfinite(value):
        return fallback
    # The optimum is integral for all three formulations. Ceil the solver's
    # valid dual bound, with a small tolerance for floating-point noise.
    return max(fallback, int(math.ceil(value - 1e-6)))


def _make_result(
    graph: BCPGraph,
    model_type: str,
    backend: str,
    init_ub: int,
    best_lb: int,
    best_ub: int,
    encode_time: float,
    solve_time: float,
    total_time: float,
    n_vars: int,
    optimal: bool,
) -> SolverResult:
    best_lb = min(best_lb, best_ub)
    return SolverResult(
        instance=graph.name,
        group=get_table3_group(graph.name),
        n_vertices=graph.n_vertices,
        n_edges=graph.n_edges,
        avg_weight=round(graph.avg_edge_weight, 2),
        method=model_type,
        mode="exact",
        solver_backend=backend,
        amo_type="none",
        n_vars=n_vars,
        # This field is SAT-specific; ILP rows are not CNF clauses.
        n_clauses=0,
        init_ub=init_ub,
        best_lb=best_lb,
        best_ub=best_ub,
        solved_optimal=bool(optimal or best_lb == best_ub),
        encode_time_sec=round(encode_time, 4),
        solve_time_sec=round(solve_time, 4),
        total_time_sec=round(total_time, 4),
    )


def _y_index_or_constant(
    y_vars: Dict[Tuple[int, int], Any], vertex: int, color_index: int, H: int
):
    """Paper convention for POP BCP: y[v,i]=1 for i<1 and 0 for i>H."""
    if color_index < 1:
        return None, 1.0
    if color_index > H:
        return None, 0.0
    return y_vars[(vertex, color_index)], 0.0


# ---------------------------------------------------------------------------
# Public solver class
# ---------------------------------------------------------------------------

class ILPBCPSolver(BaseBCPSolver):
    """Solve one of ASS-I-B, POP-I-B, POPH-I-B with Gurobi or CPLEX MIP.

    Example:
        runner = ILPBCPSolver("ASS-I-B", backend="gurobi", timeout=3600)
        result, coloring = runner.solve(graph)

    ``model_type`` may be ``ASS-I-B``, ``POP-I-B`` or ``POPH-I-B``.
    ``backend`` may be ``gurobi`` or ``cplex-mip``.
    """

    def __init__(
        self,
        model_type: str = "ASS-I-B",
        backend: str = "gurobi",
        timeout: float = 3600.0,
        log_output: bool = False,
        mip_gap: Optional[float] = None,
    ):
        super().__init__(timeout=timeout)
        self.model_type = _validate_model_type(model_type)
        self.backend = _validate_backend(backend)
        self.log_output = bool(log_output)
        self.mip_gap = mip_gap

    def solve(self, graph: BCPGraph) -> Tuple[SolverResult, Optional[Dict[int, int]]]:
        t0 = time.perf_counter()
        lb, init_ub, greedy_coloring, greedy_span = _initial_solution(graph)
        best_lb = lb
        best_ub = greedy_span
        best_coloring: Optional[Dict[int, int]] = dict(greedy_coloring)

        # The greedy solution is a valid fallback even if a solver has no
        # incumbent before the time limit or the backend is unavailable.
        encode_time = 0.0
        solve_time = 0.0
        n_vars = 0
        optimal = (best_lb == best_ub)

        if not optimal and self.timeout > 0:
            if self.backend == "gurobi":
                outcome = self._solve_gurobi(graph, init_ub, greedy_coloring, t0)
            else:
                outcome = self._solve_cplex(graph, init_ub, greedy_coloring, t0)

            if outcome is not None:
                candidate, solver_lb, solver_ub, enc, sol, vars_count, is_optimal = outcome
                encode_time += enc
                solve_time += sol
                n_vars = vars_count
                best_lb = max(best_lb, solver_lb)
                if candidate is not None:
                    valid, span, _ = validate_bcp_solution(graph, candidate)
                    if valid and span <= best_ub:
                        best_coloring = candidate
                        best_ub = span
                optimal = is_optimal

        total_time = time.perf_counter() - t0
        result = _make_result(
            graph=graph,
            model_type=self.model_type,
            backend=self.backend,
            init_ub=init_ub,
            best_lb=best_lb,
            best_ub=best_ub,
            encode_time=encode_time,
            solve_time=solve_time,
            total_time=total_time,
            n_vars=n_vars,
            optimal=optimal,
        )
        return result, best_coloring

    # ------------------------------------------------------------------
    # Gurobi implementation
    # ------------------------------------------------------------------

    def _solve_gurobi(self, graph, H, greedy_coloring, t0):
        try:
            import gurobipy as gp
            from gurobipy import GRB
        except ImportError as exc:
            raise ImportError(
                "Gurobi backend selected, but gurobipy is not installed. "
                "Install it with `pip install gurobipy` and configure a license."
            ) from exc

        t_encode = time.perf_counter()
        model = gp.Model(f"BCP_{self.model_type}_{graph.name}")
        model.Params.OutputFlag = 1 if self.log_output else 0
        if self.mip_gap is not None:
            model.Params.MIPGap = float(self.mip_gap)

        n = graph.n_vertices
        x: Dict[Tuple[int, int], Any] = {}
        y: Dict[Tuple[int, int], Any] = {}
        yq: Dict[int, Any] = {}
        z = None

        if self.model_type == "ASS-I-B":
            x = {
                (v, i): model.addVar(vtype=GRB.BINARY, name=f"x_{v}_{i}")
                for v in range(n)
                for i in range(1, H + 1)
            }
            z = model.addVar(lb=0.0, ub=float(H), vtype=GRB.CONTINUOUS, name="z_max")
            model.setObjective(z, GRB.MINIMIZE)
            for v in range(n):
                model.addConstr(gp.quicksum(x[v, i] for i in range(1, H + 1)) == 1)
                for i in range(1, H + 1):
                    model.addConstr(z >= i * x[v, i])
            for u, v, d in graph.edges:
                for i in range(1, H + 1):
                    lo, hi = max(1, i - d + 1), min(H, i + d - 1)
                    for j in range(lo, hi + 1):
                        model.addConstr(x[u, i] + x[v, j] <= 1)
            for (v, i), var in x.items():
                var.Start = 1.0 if greedy_coloring[v] == i else 0.0
            z.Start = float(max(greedy_coloring.values()))
            n_vars = n * H + 1

        elif self.model_type == "POP-I-B":
            y = {
                (v, i): model.addVar(
                    vtype=GRB.BINARY,
                    ub=0.0 if i == H else 1.0,
                    name=f"y_{v}_{i}",
                )
                for v in range(n)
                for i in range(1, H + 1)
            }
            yq = {
                i: model.addVar(
                    vtype=GRB.BINARY,
                    ub=0.0 if i == H else 1.0,
                    name=f"y_q_{i}",
                )
                for i in range(1, H + 1)
            }
            model.setObjective(1 + gp.quicksum(yq[i] for i in range(1, H + 1)), GRB.MINIMIZE)
            for v in range(n):
                for i in range(1, H):
                    model.addConstr(y[v, i] >= y[v, i + 1])
            for i in range(1, H):
                model.addConstr(yq[i] >= yq[i + 1])
                for v in range(n):
                    model.addConstr(yq[i] >= y[v, i])
            for u, v, d in graph.edges:
                for i in range(1, H + 1):
                    # y[u,i-1] - y[u,i] + y[v,i-d] - y[v,i+d-1] <= 1
                    yu_prev, cu_prev = _y_index_or_constant(y, u, i - 1, H)
                    yu_now, cu_now = _y_index_or_constant(y, u, i, H)
                    yv_lo, cv_lo = _y_index_or_constant(y, v, i - d, H)
                    yv_hi, cv_hi = _y_index_or_constant(y, v, i + d - 1, H)
                    lhs = cu_prev - cu_now + cv_lo - cv_hi
                    expr = lhs
                    if yu_prev is not None:
                        expr += yu_prev
                    if yu_now is not None:
                        expr -= yu_now
                    if yv_lo is not None:
                        expr += yv_lo
                    if yv_hi is not None:
                        expr -= yv_hi
                    model.addConstr(expr <= 1.0)
            for (v, i), var in y.items():
                var.Start = 1.0 if greedy_coloring[v] > i else 0.0
            max_color = max(greedy_coloring.values())
            for i, var in yq.items():
                var.Start = 1.0 if max_color > i else 0.0
            n_vars = n * H + H

        else:  # POPH-I-B
            x = {
                (v, i): model.addVar(vtype=GRB.BINARY, name=f"x_{v}_{i}")
                for v in range(n)
                for i in range(1, H + 1)
            }
            y = {
                (v, i): model.addVar(
                    vtype=GRB.BINARY,
                    ub=0.0 if i == H else 1.0,
                    name=f"y_{v}_{i}",
                )
                for v in range(n)
                for i in range(1, H + 1)
            }
            yq = {
                i: model.addVar(
                    vtype=GRB.BINARY,
                    ub=0.0 if i == H else 1.0,
                    name=f"y_q_{i}",
                )
                for i in range(1, H + 1)
            }
            model.setObjective(1 + gp.quicksum(yq[i] for i in range(1, H + 1)), GRB.MINIMIZE)
            for v in range(n):
                model.addConstr(x[v, 1] + y[v, 1] == 1)
                for i in range(2, H + 1):
                    model.addConstr(x[v, i] == y[v, i - 1] - y[v, i])
                for i in range(1, H):
                    model.addConstr(y[v, i] >= y[v, i + 1])
            for i in range(1, H):
                model.addConstr(yq[i] >= yq[i + 1])
                for v in range(n):
                    model.addConstr(yq[i] >= y[v, i])
            for u, v, d in graph.edges:
                for i in range(1, H + 1):
                    yv_lo, cv_lo = _y_index_or_constant(y, v, i - d, H)
                    yv_hi, cv_hi = _y_index_or_constant(y, v, i + d - 1, H)
                    expr = x[u, i] + cv_lo - cv_hi
                    if yv_lo is not None:
                        expr += yv_lo
                    if yv_hi is not None:
                        expr -= yv_hi
                    model.addConstr(expr <= 1.0)
            for (v, i), var in x.items():
                var.Start = 1.0 if greedy_coloring[v] == i else 0.0
            for (v, i), var in y.items():
                var.Start = 1.0 if greedy_coloring[v] > i else 0.0
            max_color = max(greedy_coloring.values())
            for i, var in yq.items():
                var.Start = 1.0 if max_color > i else 0.0
            n_vars = 2 * n * H + H

        model.update()
        encode_time = time.perf_counter() - t_encode
        remaining = self.timeout - (time.perf_counter() - t0)
        solve_time = 0.0
        candidate = None
        solver_lb = 0
        solver_ub = math.inf
        is_optimal = False

        if remaining > 0:
            model.Params.TimeLimit = max(0.001, remaining)
            t_solve = time.perf_counter()
            model.optimize()
            solve_time = time.perf_counter() - t_solve

            if model.SolCount > 0:
                if self.model_type == "ASS-I-B":
                    values = {(v, i): x[v, i].X for v in range(n) for i in range(1, H + 1)}
                    candidate = _decode_assignment(graph, H, values)
                else:
                    values = {(v, i): y[v, i].X for v in range(n) for i in range(1, H + 1)}
                    candidate = _decode_order(graph, H, values)
                solver_ub = float(model.ObjVal)

            if model.Status in (GRB.OPTIMAL, GRB.INFEASIBLE):
                is_optimal = model.Status == GRB.OPTIMAL
            try:
                # Gurobi's objective expression includes the +1 constant in
                # POP/POPH, so ObjBound is already on the max-color scale.
                solver_lb = _round_lower_bound(float(model.ObjBound), 0)
            except (AttributeError, TypeError, ValueError):
                solver_lb = 0

        # For POP/POPH the model objective is max_color (1 + sum y_q).
        return (
            candidate,
            solver_lb,
            solver_ub,
            encode_time,
            solve_time,
            n_vars,
            is_optimal,
        )

    # ------------------------------------------------------------------
    # CPLEX MIP implementation (native cplex Python API)
    # ------------------------------------------------------------------

    def _solve_cplex(self, graph, H, greedy_coloring, t0):
        try:
            import cplex
        except ImportError as exc:
            raise ImportError(
                "CPLEX MIP backend selected, but the 'cplex' Python package is not installed. "
                "Install IBM ILOG CPLEX Optimization Studio / its Python API."
            ) from exc

        t_encode = time.perf_counter()
        cpx = cplex.Cplex()
        if not self.log_output:
            cpx.set_log_stream(None)
            cpx.set_error_stream(None)
            cpx.set_warning_stream(None)
            cpx.set_results_stream(None)
        if self.mip_gap is not None:
            cpx.parameters.mip.tolerances.mipgap.set(float(self.mip_gap))
        cpx.objective.set_sense(cpx.objective.sense.minimize)

        n = graph.n_vertices
        x: Dict[Tuple[int, int], int] = {}
        y: Dict[Tuple[int, int], int] = {}
        yq: Dict[int, int] = {}
        z_idx: Optional[int] = None
        var_names: List[str] = []
        var_types: List[str] = []
        var_lbs: List[float] = []
        var_ubs: List[float] = []
        var_obj: List[float] = []

        def add_var(name: str, vtype: str, lb: float, ub: float, obj: float = 0.0) -> int:
            idx = len(var_names)
            var_names.append(name)
            var_types.append(vtype)
            var_lbs.append(lb)
            var_ubs.append(ub)
            var_obj.append(obj)
            return idx

        if self.model_type == "ASS-I-B":
            for v in range(n):
                for i in range(1, H + 1):
                    x[v, i] = add_var(f"x_{v}_{i}", "B", 0.0, 1.0)
            z_idx = add_var("z_max", "C", 0.0, float(H), 1.0)
        elif self.model_type == "POP-I-B":
            for v in range(n):
                for i in range(1, H + 1):
                    y[v, i] = add_var(f"y_{v}_{i}", "B", 0.0, 0.0 if i == H else 1.0)
            for i in range(1, H + 1):
                yq[i] = add_var(f"y_q_{i}", "B", 0.0, 0.0 if i == H else 1.0, 1.0)
        else:  # POPH-I-B
            for v in range(n):
                for i in range(1, H + 1):
                    x[v, i] = add_var(f"x_{v}_{i}", "B", 0.0, 1.0)
            for v in range(n):
                for i in range(1, H + 1):
                    y[v, i] = add_var(f"y_{v}_{i}", "B", 0.0, 0.0 if i == H else 1.0)
            for i in range(1, H + 1):
                yq[i] = add_var(f"y_q_{i}", "B", 0.0, 0.0 if i == H else 1.0, 1.0)

        cpx.variables.add(
            names=var_names,
            types="".join(var_types),
            lb=var_lbs,
            ub=var_ubs,
            obj=var_obj,
        )

        # Rows are accumulated and sent in batches to reduce Python/API overhead.
        row_ind: List[List[int]] = []
        row_val: List[List[float]] = []
        row_sense: List[str] = []
        row_rhs: List[float] = []
        row_names: List[str] = []
        row_counter = 0

        def add_row(terms: Dict[int, float], sense: str, rhs: float):
            nonlocal row_counter
            cleaned = [(idx, coeff) for idx, coeff in terms.items() if abs(coeff) > 1e-12]
            row_ind.append([idx for idx, _ in cleaned])
            row_val.append([coeff for _, coeff in cleaned])
            row_sense.append(sense)
            row_rhs.append(float(rhs))
            row_names.append(f"r_{row_counter}")
            row_counter += 1
            if len(row_ind) >= 5000:
                flush_rows()

        def flush_rows():
            if not row_ind:
                return
            pairs = [cplex.SparsePair(ind=ind, val=val) for ind, val in zip(row_ind, row_val)]
            cpx.linear_constraints.add(
                lin_expr=pairs,
                senses="".join(row_sense),
                rhs=row_rhs,
                names=row_names,
            )
            row_ind.clear()
            row_val.clear()
            row_sense.clear()
            row_rhs.clear()
            row_names.clear()

        def add_y_term(terms: Dict[int, float], vertex: int, color_index: int, coeff: float):
            idx, constant = _y_index_or_constant(y, vertex, color_index, H)
            if idx is None:
                return constant * coeff
            terms[idx] = terms.get(idx, 0.0) + coeff
            return 0.0

        if self.model_type == "ASS-I-B":
            for v in range(n):
                add_row({x[v, i]: 1.0 for i in range(1, H + 1)}, "E", 1.0)
                for i in range(1, H + 1):
                    add_row({z_idx: 1.0, x[v, i]: -float(i)}, "G", 0.0)
            for u, v, d in graph.edges:
                for i in range(1, H + 1):
                    for j in range(max(1, i - d + 1), min(H, i + d - 1) + 1):
                        add_row({x[u, i]: 1.0, x[v, j]: 1.0}, "L", 1.0)

        elif self.model_type == "POP-I-B":
            for v in range(n):
                for i in range(1, H):
                    add_row({y[v, i]: 1.0, y[v, i + 1]: -1.0}, "G", 0.0)
            for i in range(1, H):
                add_row({yq[i]: 1.0, yq[i + 1]: -1.0}, "G", 0.0)
                for v in range(n):
                    add_row({yq[i]: 1.0, y[v, i]: -1.0}, "G", 0.0)
            for u, v, d in graph.edges:
                for i in range(1, H + 1):
                    terms: Dict[int, float] = {}
                    const = 0.0
                    const += add_y_term(terms, u, i - 1, 1.0)
                    const += add_y_term(terms, u, i, -1.0)
                    const += add_y_term(terms, v, i - d, 1.0)
                    const += add_y_term(terms, v, i + d - 1, -1.0)
                    add_row(terms, "L", 1.0 - const)

        else:  # POPH-I-B
            for v in range(n):
                add_row({x[v, 1]: 1.0, y[v, 1]: 1.0}, "E", 1.0)
                for i in range(2, H + 1):
                    add_row(
                        {x[v, i]: 1.0, y[v, i - 1]: -1.0, y[v, i]: 1.0},
                        "E",
                        0.0,
                    )
                for i in range(1, H):
                    add_row({y[v, i]: 1.0, y[v, i + 1]: -1.0}, "G", 0.0)
            for i in range(1, H):
                add_row({yq[i]: 1.0, yq[i + 1]: -1.0}, "G", 0.0)
                for v in range(n):
                    add_row({yq[i]: 1.0, y[v, i]: -1.0}, "G", 0.0)
            for u, v, d in graph.edges:
                for i in range(1, H + 1):
                    terms = {x[u, i]: 1.0}
                    const = 0.0
                    const += add_y_term(terms, v, i - d, 1.0)
                    const += add_y_term(terms, v, i + d - 1, -1.0)
                    add_row(terms, "L", 1.0 - const)

        flush_rows()
        encode_time = time.perf_counter() - t_encode

        # Submit a complete feasible MIP start corresponding to the Greedy UB.
        start_indices: List[int] = []
        start_values: List[float] = []
        if self.model_type == "ASS-I-B":
            for v in range(n):
                for i in range(1, H + 1):
                    start_indices.append(x[v, i])
                    start_values.append(1.0 if greedy_coloring[v] == i else 0.0)
            start_indices.append(z_idx)
            start_values.append(float(max(greedy_coloring.values())))
        else:
            for v in range(n):
                if self.model_type == "POPH-I-B":
                    for i in range(1, H + 1):
                        start_indices.append(x[v, i])
                        start_values.append(1.0 if greedy_coloring[v] == i else 0.0)
                for i in range(1, H + 1):
                    start_indices.append(y[v, i])
                    start_values.append(1.0 if greedy_coloring[v] > i else 0.0)
            max_color = max(greedy_coloring.values())
            for i in range(1, H + 1):
                start_indices.append(yq[i])
                start_values.append(1.0 if max_color > i else 0.0)
        try:
            cpx.MIP_starts.add(
                cplex.SparsePair(ind=start_indices, val=start_values),
                cpx.MIP_starts.effort_level.auto,
                "greedy_initial_solution",
            )
        except Exception:
            # The heuristic coloring remains a valid fallback even if this
            # CPLEX version rejects the optional MIP start.
            pass

        remaining = self.timeout - (time.perf_counter() - t0)
        solve_time = 0.0
        candidate = None
        solver_lb = 0
        solver_ub = math.inf
        is_optimal = False

        if remaining > 0:
            cpx.parameters.timelimit.set(max(0.001, float(remaining)))
            t_solve = time.perf_counter()
            try:
                cpx.solve()
            except Exception:
                # Preserve the Greedy incumbent if CPLEX cannot complete solve.
                solve_time = time.perf_counter() - t_solve
            else:
                solve_time = time.perf_counter() - t_solve
                try:
                    status_text = cpx.solution.get_status_string().lower()
                    is_optimal = "optimal" in status_text
                except Exception:
                    status_text = ""
                try:
                    if cpx.solution.is_primal_feasible():
                        vals = cpx.solution.get_values()
                        if self.model_type == "ASS-I-B":
                            decoded_values = {
                                (v, i): vals[x[v, i]]
                                for v in range(n)
                                for i in range(1, H + 1)
                            }
                            candidate = _decode_assignment(graph, H, decoded_values)
                        else:
                            decoded_values = {
                                (v, i): vals[y[v, i]]
                                for v in range(n)
                                for i in range(1, H + 1)
                            }
                            candidate = _decode_order(graph, H, decoded_values)
                        solver_ub = float(cpx.solution.get_objective_value())
                        if self.model_type != "ASS-I-B":
                            solver_ub += 1.0
                except Exception:
                    candidate = None
                try:
                    bound = float(cpx.solution.MIP.get_best_objective())
                    solver_lb = _round_lower_bound(bound, 0)
                    # CPLEX stores only sum(y_q,i) in the objective; the paper's
                    # objective is 1 + sum(y_q,i), so shift its dual bound by 1.
                    if self.model_type != "ASS-I-B":
                        solver_lb += 1
                except Exception:
                    solver_lb = 0

        return (
            candidate,
            solver_lb,
            solver_ub,
            encode_time,
            solve_time,
            len(var_names),
            is_optimal,
        )


# Convenience wrappers for callers that prefer backend-specific class names.
class GurobiILPBCPSolver(ILPBCPSolver):
    def __init__(self, model_type: str = "ASS-I-B", timeout: float = 3600.0, **kwargs):
        super().__init__(model_type=model_type, backend="gurobi", timeout=timeout, **kwargs)


class CplexILPBCPSolver(ILPBCPSolver):
    def __init__(self, model_type: str = "ASS-I-B", timeout: float = 3600.0, **kwargs):
        super().__init__(model_type=model_type, backend="cplex-mip", timeout=timeout, **kwargs)


# Backwards-friendly spelling aliases.
CPLEXILPBCPSolver = CplexILPBCPSolver
GurobiBCPSolver = GurobiILPBCPSolver
CplexMIPBCPSolver = CplexILPBCPSolver
