"""
[Thành viên 1] Bộ giải SAT cho mô hình ASS-S-B với 2 chiến lược tìm kiếm tuyến tính giảm dần
(Descending Linear Search: thử k = H(G)-1, H(G)-2, ... cho đến khi UNSAT):
    1. Multi-shot SAT (Giải SAT nhiều lần độc lập):
       Mỗi khi giảm k, xây dựng lại công thức CNF mới và khởi tạo SAT solver mới.
    2. Incremental SAT (Giải SAT tăng trưởng):
       Chỉ xây dựng CNF đúng 1 lần ở cận trên H(G) ban đầu. Khi giảm k, giữ nguyên
       SAT solver (tận dụng các mệnh đề học được - learned clauses) và chỉ thêm các
       mệnh đề đơn (unit clauses) [-x_{v, c}] để khóa các màu c > k.
"""
import multiprocessing as mp
import time
from typing import Callable, Dict, Optional, Set, Tuple
from pysat.solvers import Solver
from src.common.base_solver import BaseBCPSolver, SolverResult
from src.common.bounds import compute_initial_bounds
from src.common.graph_loader import BCPGraph, get_table3_group
from src.common.validator import validate_bcp_solution
from .ass_encoding import build_ass_s_b_cnf


def extract_ass_coloring(
    graph: BCPGraph, k: int, x_vars: Dict[Tuple[int, int], int], model_set: Set[int]
) -> Dict[int, int]:
    """
    Giải mã nghiệm SAT (danh sách các biến True/False) thành màu của từng đỉnh.
    - Với mỗi đỉnh v (0 .. n-1), tìm màu i (1 .. k) sao cho biến x_{v, i} nhận giá trị Dương (True)
      trong `model_set`.
    """
    coloring: Dict[int, int] = {}
    for v in range(graph.n_vertices):
        for i in range(1, k + 1):
            if x_vars[(v, i)] in model_set:
                coloring[v] = i
                break
    return coloring


class AssSatBCPSolver(BaseBCPSolver):
    """
    Lớp giải bài toán BCP bằng mô hình Assignment-based SAT (ASS-S-B).
    Hỗ trợ 2 chế độ (`mode`):
        - "multi-shot"  : Giải lại từ đầu cho mỗi giá trị k.
        - "incremental" : Giữ nguyên solver và khóa dần màu lớn nhất bằng unit clauses.
    """

    def __init__(
        self,
        solver_name: str = "cadical153",
        mode: str = "multi-shot",
        amo_type: str = "seqcounter",
        timeout: float = 3600.0,
    ):
        super().__init__(timeout=timeout)
        self.solver_name = solver_name
        self.mode = mode
        self.amo_type = amo_type

    def _run_search(
        self,
        graph: BCPGraph,
        t0: float,
        lb: int,
        init_ub: int,
        best_coloring: Dict[int, int],
        on_update: Callable,
    ) -> None:
        """
        Vòng lặp tìm kiếm tuyến tính giảm dần (Descending Linear Search).
        Mỗi khi tìm được cận mới hoặc cập nhật thống kê CNF, gọi `on_update(...)`
        để gửi kết quả về tiến trình cha (phòng trường hợp C++ SAT solver bị cắt ngang do hết giờ).
        """
        best_ub = init_ub
        encode_time = 0.0
        solve_time = 0.0
        n_vars, n_clauses = 0, 0

        # ======================================================================
        # CHẾ ĐỘ 1: INCREMENTAL SAT (Giải SAT tăng trưởng - Tái sử dụng solver)
        # ======================================================================
        if self.mode == "incremental":
            t_enc = time.perf_counter()
            cnf, x_vars, _ = build_ass_s_b_cnf(graph, init_ub, amo_type=self.amo_type)
            encode_time += time.perf_counter() - t_enc
            n_vars, n_clauses = cnf.nv, len(cnf.clauses)
            on_update(lb, best_ub, best_coloring, n_vars, n_clauses, encode_time, solve_time, False)

            with Solver(name=self.solver_name, bootstrap_with=cnf) as solver:
                locked_from_color = init_ub
                k = best_ub - 1

                while k >= lb and (time.perf_counter() - t0) < self.timeout:
                    # Khóa tất cả các màu c từ (k + 1) đến locked_from_color
                    # bằng cách thêm mệnh đề đơn: ~x_{v, c} (cấm đỉnh v nhận màu c)
                    for c_forbid in range(k + 1, locked_from_color + 1):
                        for v in range(graph.n_vertices):
                            solver.add_clause([-x_vars[(v, c_forbid)]])
                    locked_from_color = k

                    t_sol = time.perf_counter()
                    sat = solver.solve()
                    solve_time += time.perf_counter() - t_sol

                    if not sat:
                        # UNSAT: Không thể tô đồ thị bằng k màu => Nghiệm tối ưu là k + 1!
                        lb = k + 1
                        on_update(lb, best_ub, best_coloring, n_vars, n_clauses, encode_time, solve_time, False)
                        break

                    model_set = set(solver.get_model())
                    coloring = extract_ass_coloring(graph, k, x_vars, model_set)
                    valid, span, _ = validate_bcp_solution(graph, coloring)
                    if valid:
                        best_ub = span
                        best_coloring = coloring
                        k = span - 1
                        on_update(lb, best_ub, best_coloring, n_vars, n_clauses, encode_time, solve_time, False)
                    else:
                        break

        # ======================================================================
        # CHẾ ĐỘ 2: MULTI-SHOT SAT (Mỗi bước k tạo mới hoàn toàn CNF và Solver)
        # ======================================================================
        else:
            k = best_ub - 1
            while k >= lb and (time.perf_counter() - t0) < self.timeout:
                t_enc = time.perf_counter()
                cnf, x_vars, _ = build_ass_s_b_cnf(graph, k, amo_type=self.amo_type)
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
                    coloring = extract_ass_coloring(graph, k, x_vars, model_set)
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

        # Bước 1: Tính cận dưới ban đầu (lb) và cận trên tham lam H(G) (init_ub)
        lb, init_ub, best_coloring = compute_initial_bounds(graph)
        best_ub = init_ub
        encode_time = 0.0
        solve_time = 0.0
        n_vars, n_clauses = 0, 0

        # Bước 2: Chạy vòng lặp SAT trong tiến trình con (fork) để có thể ngắt cứng (hard timeout)
        # ngay lập tức khi C++ CaDiCaL bị kẹt ở một bước k khó quá thời gian self.timeout.
        ctx = mp.get_context("fork")
        parent_conn, child_conn = ctx.Pipe(duplex=False)

        def _worker(conn):
            def _send(c_lb, c_ub, c_col, c_nv, c_nc, c_et, c_st, done):
                try:
                    conn.send((c_lb, c_ub, c_col, c_nv, c_nc, c_et, c_st, done))
                except Exception:
                    pass

            try:
                self._run_search(graph, t0, lb, init_ub, best_coloring, _send)
            finally:
                conn.close()

        proc = ctx.Process(target=_worker, args=(child_conn,))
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
            # Nếu bị cắt ngang do timeout khi đang ở trong solver.solve(), cộng phần thời gian đó vào solve_time
            total_elapsed = time.perf_counter() - t0
            solve_time = max(solve_time, total_elapsed - encode_time)
        else:
            proc.join()

        parent_conn.close()

        # Bước cuối: Đóng gói kết quả chuẩn hóa vào SolverResult
        total_time = time.perf_counter() - t0
        res = SolverResult(
            instance=graph.name,
            group=get_table3_group(graph.name),
            n_vertices=graph.n_vertices,
            n_edges=graph.n_edges,
            avg_weight=round(graph.avg_edge_weight, 2),
            method="ASS-S-B",
            mode=self.mode,
            solver_backend=self.solver_name,
            amo_type=self.amo_type,
            n_vars=n_vars,
            n_clauses=n_clauses,
            init_ub=init_ub,
            best_lb=lb,
            best_ub=best_ub,
            solved_optimal=(lb == best_ub),
            encode_time_sec=round(encode_time, 4),
            solve_time_sec=round(solve_time, 4),
            total_time_sec=round(total_time, 4),
        )
        return res, best_coloring
