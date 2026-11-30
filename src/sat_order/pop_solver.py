"""
[Thành viên 2] Bộ điều phối giải SAT cho mô hình POP-S-B và POPH-S-B (Hỗ trợ Multi-shot SAT và Incremental SAT).
Tài liệu tham khảo: Faber và cộng sự (SAT 2024), Mục 4.1 & Bảng 3, Bảng 5.
"""
from typing import Callable, Dict, Optional, Tuple
import multiprocessing as mp
import time
from pysat.solvers import Solver
from src.common.base_solver import BaseBCPSolver, SolverResult
from src.common.bounds import compute_initial_bounds
from src.common.graph_loader import BCPGraph, get_table3_group
from src.common.validator import validate_bcp_solution
from .pop_encoding import build_pop_s_b_cnf, build_poph_s_b_cnf


def extract_pop_coloring(
    graph: BCPGraph, k: int, y_vars: Dict[Tuple[int, int], int], model_set: set
) -> Dict[int, int]:
    """
    Giải mã nghiệm (Decode) từ các biến thứ tự y_{v, i} sang màu cụ thể của từng đỉnh (đánh số 1..k).

    Nguyên lý bậc thang:
        Biến y[(v, i)] = True nghĩa là màu c(v) > i.
        Do đó, ta duyệt màu i từ 1 đến k:
        Vị trí màu i đầu tiên mà y[(v, i)] = False (tức KHÔNG nằm trong model_set)
        chính là màu được gán cho đỉnh v!
    """
    coloring: Dict[int, int] = {}
    for v in range(graph.n_vertices):
        assigned = k  # Mặc định là k nếu tất cả y_{v, i} đều True
        for i in range(1, k + 1):
            if y_vars[(v, i)] not in model_set:
                assigned = i  # Tìm thấy điểm rơi False đầu tiên -> chính là màu của đỉnh v
                break
        coloring[v] = assigned
    return coloring


def _pop_search_worker(
    solver_instance: "PopSatBCPSolver",
    graph: BCPGraph,
    time_budget_seconds: float,
    lb: int,
    init_ub: int,
    best_coloring: Dict[int, int],
    conn,
) -> None:
    """Top-level worker function so multiprocessing works with both 'fork' (Linux/macOS) and 'spawn' (Windows)."""
    def _send(c_lb, c_ub, c_col, c_nv, c_nc, c_et, c_st, done):
        try:
            conn.send((c_lb, c_ub, c_col, c_nv, c_nc, c_et, c_st, done))
        except Exception:
            pass

    try:
        worker_t0 = time.perf_counter()
        solver_instance.timeout = max(0.0, time_budget_seconds)
        solver_instance._run_search(graph, worker_t0, lb, init_ub, best_coloring, _send)
    finally:
        conn.close()


class PopSatBCPSolver(BaseBCPSolver):
    """
    Bộ giải SAT cho bài toán BCP dựa trên mã hóa thứ tự Order / Partial-Ordering.
    Hỗ trợ 2 chiến lược tìm kiếm:
        1. 'incremental': Tạo solver 1 lần duy nhất, mỗi lần hạ k chỉ nạp thêm mệnh đề cấm (kế thừa trí nhớ).
        2. 'multi-shot': Mỗi lần thử một ngưỡng k là tạo mới SAT solver và giải lại từ đầu.
    """

    def __init__(
        self,
        model_type: str = "POP-S-B",
        solver_name: str = "cadical153",
        mode: str = "incremental",
        timeout: float = 3600.0,
    ):
        super().__init__(timeout=timeout)
        self.model_type = model_type      # Loại mô hình: 'POP-S-B' hoặc 'POPH-S-B'
        self.solver_name = solver_name    # Bộ giải SAT backend của PySAT (mặc định cadical153)
        self.mode = mode                  # Chiến lược giải: 'incremental' hoặc 'multi-shot'

    def _build_cnf(self, graph: BCPGraph, k: int):
        """
        Hàm điều phối: Tùy theo self.model_type mà gọi hàm sinh CNF tương ứng:
        - 'POPH-S-B': Gọi mô hình lai (rút gọn mệnh đề cạnh xuống 3 biến)
        - 'POP-S-B': Gọi mô hình Order Encoding thuần (4 biến)
        """
        if self.model_type == "POPH-S-B":
            cnf, y_vars, x_vars, _ = build_poph_s_b_cnf(graph, k)
            return cnf, y_vars
        else:
            cnf, y_vars, _ = build_pop_s_b_cnf(graph, k)
            return cnf, y_vars

    def _run_search(
        self,
        graph: BCPGraph,
        t0: float,
        lb: int,
        init_ub: int,
        best_coloring: Dict[int, int],
        on_update: Callable,
    ) -> None:
        best_ub = init_ub
        encode_time = 0.0
        solve_time = 0.0
        n_vars, n_clauses = 0, 0

        # =========================================================================
        # CHIẾN LƯỢC 1: INCREMENTAL SAT (GIẢI TĂNG DẦN / KẾ THỪA TRẠNG THÁI)
        # =========================================================================
        if self.mode == "incremental":
            t_enc = time.perf_counter()
            cnf, y_vars = self._build_cnf(graph, init_ub)
            encode_time += time.perf_counter() - t_enc
            n_vars, n_clauses = cnf.nv, len(cnf.clauses)
            on_update(lb, best_ub, best_coloring, n_vars, n_clauses, encode_time, solve_time, False)

            with Solver(name=self.solver_name, bootstrap_with=cnf) as solver:
                k = best_ub - 1

                while k >= lb and (time.perf_counter() - t0) < self.timeout:
                    for v in range(graph.n_vertices):
                        solver.add_clause([-y_vars[(v, k)]])

                    t_sol = time.perf_counter()
                    sat = solver.solve()
                    solve_time += time.perf_counter() - t_sol

                    if not sat:
                        lb = k + 1
                        on_update(lb, best_ub, best_coloring, n_vars, n_clauses, encode_time, solve_time, False)
                        break

                    model_set = set(solver.get_model())
                    coloring = extract_pop_coloring(graph, k, y_vars, model_set)
                    valid, span, _ = validate_bcp_solution(graph, coloring)
                    if valid:
                        best_ub = span
                        best_coloring = coloring
                        k = span - 1
                        on_update(lb, best_ub, best_coloring, n_vars, n_clauses, encode_time, solve_time, False)
                    else:
                        break

        # =========================================================================
        # CHIẾN LƯỢC 2: MULTI-SHOT SAT (GIẢI NHIỀU LẦN TỪ ĐẦU)
        # =========================================================================
        else:
            k = best_ub - 1
            while k >= lb and (time.perf_counter() - t0) < self.timeout:
                t_enc = time.perf_counter()
                cnf, y_vars = self._build_cnf(graph, k)
                encode_time += time.perf_counter() - t_enc
                if n_vars == 0:
                    n_vars, n_clauses = cnf.nv, len(cnf.clauses)
                on_update(lb, best_ub, best_coloring, n_vars, n_clauses, encode_time, solve_time, False)

                with Solver(name=self.solver_name, bootstrap_with=cnf) as solver:
                    t_sol = time.perf_counter()
                    sat = solver.solve()
                    solve_time += time.perf_counter() - t_sol

                    if not sat:
                        lb = k + 1
                        on_update(lb, best_ub, best_coloring, n_vars, n_clauses, encode_time, solve_time, False)
                        break

                    model_set = set(solver.get_model())
                    coloring = extract_pop_coloring(graph, k, y_vars, model_set)
                    valid, span, _ = validate_bcp_solution(graph, coloring)
                    if valid:
                        best_ub = span
                        best_coloring = coloring
                        k = span - 1
                        on_update(lb, best_ub, best_coloring, n_vars, n_clauses, encode_time, solve_time, False)
                    else:
                        break

        on_update(lb, best_ub, best_coloring, n_vars, n_clauses, encode_time, solve_time, True)

    def solve(self, graph: BCPGraph) -> Tuple[SolverResult, Optional[Dict[int, int]]]:
        t0 = time.perf_counter()

        lb, init_ub, best_coloring = compute_initial_bounds(graph)
        best_ub = init_ub
        encode_time = 0.0
        solve_time = 0.0
        n_vars, n_clauses = 0, 0

        start_method = "fork" if "fork" in mp.get_all_start_methods() else "spawn"
        ctx = mp.get_context(start_method)
        parent_conn, child_conn = ctx.Pipe(duplex=False)

        remaining_budget = max(0.0, self.timeout - (time.perf_counter() - t0))
        proc = ctx.Process(
            target=_pop_search_worker,
            args=(self, graph, remaining_budget, lb, init_ub, best_coloring, child_conn),
        )
        proc.start()
        child_conn.close()

        finished = False
        while not finished:
            elapsed = time.perf_counter() - t0
            remaining = self.timeout - elapsed
            if remaining <= 0:
                break
            if parent_conn.poll(min(remaining, 0.1)):
                try:
                    msg = parent_conn.recv()
                    lb, best_ub, best_coloring, n_vars, n_clauses, encode_time, solve_time, finished = msg
                except EOFError:
                    break

        if proc.is_alive():
            proc.kill()
            proc.join()
            total_elapsed = time.perf_counter() - t0
            solve_time = max(solve_time, total_elapsed - encode_time)
        else:
            proc.join()

        parent_conn.close()

        # Đóng gói toàn bộ kết quả thực nghiệm vào đối tượng SolverResult
        total_time = time.perf_counter() - t0
        res = SolverResult(
            instance=graph.name,
            group=get_table3_group(graph.name),
            n_vertices=graph.n_vertices,
            n_edges=graph.n_edges,
            avg_weight=round(graph.avg_edge_weight, 2),
            method=self.model_type,
            mode=self.mode,
            solver_backend=self.solver_name,
            amo_type="order",
            n_vars=n_vars,
            n_clauses=n_clauses,
            init_ub=init_ub,
            best_lb=lb,
            best_ub=best_ub,
            solved_optimal=(lb == best_ub),    # Đã chứng minh tối ưu nếu LB chạm UB
            encode_time_sec=round(encode_time, 4),
            solve_time_sec=round(solve_time, 4),
            total_time_sec=round(total_time, 4),
        )
        return res, best_coloring
