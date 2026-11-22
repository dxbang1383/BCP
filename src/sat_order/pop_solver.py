"""
[Thành viên 2] Bộ điều phối giải SAT cho mô hình POP-S-B và POPH-S-B (Hỗ trợ Multi-shot SAT và Incremental SAT).
Tài liệu tham khảo: Faber và cộng sự (SAT 2024), Mục 4.1 & Bảng 3, Bảng 5.
"""
from typing import Dict, Optional, Tuple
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

    def solve(self, graph: BCPGraph) -> Tuple[SolverResult, Optional[Dict[int, int]]]:
        t0 = time.perf_counter()

        # Bước 1: Tính các mốc cận ban đầu bằng thuật toán tham lam Greedy
        # lb: cận dưới thô, init_ub: cận trên xuất phát, best_coloring: phương án tô màu tạm thời
        lb, init_ub, best_coloring = compute_initial_bounds(graph)
        best_ub = init_ub
        encode_time = 0.0
        solve_time = 0.0
        n_vars, n_clauses = 0, 0

        # =========================================================================
        # CHIẾN LƯỢC 1: INCREMENTAL SAT (GIẢI TĂNG DẦN / KẾ THỪA TRẠNG THÁI)
        # =========================================================================
        if self.mode == "incremental":
            # Tạo bộ công thức CNF nền tảng một lần duy nhất với số màu init_ub
            t_enc = time.perf_counter()
            cnf, y_vars = self._build_cnf(graph, init_ub)
            encode_time += time.perf_counter() - t_enc
            n_vars, n_clauses = cnf.nv, len(cnf.clauses)

            # Khởi tạo SAT Solver đúng một lần duy nhất
            with Solver(name=self.solver_name, bootstrap_with=cnf) as solver:
                k = best_ub - 1  # Bắt đầu thử ép giảm số màu từ best_ub - 1 xuống

                # Vòng lặp hạ dần số màu k cho đến khi chạm cận dưới lb hoặc hết giờ (timeout)
                while k >= lb and (time.perf_counter() - t0) < self.timeout:
                    # Ép không được dùng màu > k bằng cách thêm mệnh đề cấm: ~y_{v, k} cho mọi đỉnh v
                    for v in range(graph.n_vertices):
                        solver.add_clause([-y_vars[(v, k)]])

                    # Gọi SAT solver giải tiếp (solver kế thừa toàn bộ learned clauses từ trước)
                    t_sol = time.perf_counter()
                    sat = solver.solve()
                    solve_time += time.perf_counter() - t_sol

                    if not sat:
                        # UNSAT: Đã chứng minh không thể tô với <= k màu!
                        # Nghĩa là k + 1 chính là CẬN DƯỚI TỐI ƯU TUYỆT ĐỐI
                        lb = k + 1
                        break

                    # SAT: Tìm được cách tô hợp lệ với k màu
                    model_set = set(solver.get_model())
                    coloring = extract_pop_coloring(graph, k, y_vars, model_set)

                    # Kiểm tra lại tính hợp lệ của nghiệm
                    valid, span, _ = validate_bcp_solution(graph, coloring)
                    if valid:
                        best_ub = span                 # Cập nhật kỷ lục cận trên mới
                        best_coloring = coloring
                        k = span - 1                   # Nhảy cóc thông minh xuống span - 1
                    else:
                        break

        # =========================================================================
        # CHIẾN LƯỢC 2: MULTI-SHOT SAT (GIẢI NHIỀU LẦN TỪ ĐẦU)
        # =========================================================================
        else:
            k = best_ub - 1
            # Mỗi vòng lặp giảm k, ta xóa solver cũ và tạo mới solver từ đầu
            while k >= lb and (time.perf_counter() - t0) < self.timeout:
                # 1. Sinh lại toàn bộ công thức CNF từ đầu cho đúng k màu
                t_enc = time.perf_counter()
                cnf, y_vars = self._build_cnf(graph, k)
                encode_time += time.perf_counter() - t_enc
                if n_vars == 0:
                    n_vars, n_clauses = cnf.nv, len(cnf.clauses)

                # 2. Khởi tạo một SAT Solver mới tinh và nạp CNF vào
                with Solver(name=self.solver_name, bootstrap_with=cnf) as solver:
                    t_sol = time.perf_counter()
                    sat = solver.solve()
                    solve_time += time.perf_counter() - t_sol

                    if not sat:
                        # UNSAT: k màu vô nghiệm -> k + 1 là tối ưu tuyệt đối!
                        lb = k + 1
                        break

                    # SAT: Giải mã nghiệm và cập nhật kỷ lục
                    model_set = set(solver.get_model())
                    coloring = extract_pop_coloring(graph, k, y_vars, model_set)
                    valid, span, _ = validate_bcp_solution(graph, coloring)
                    if valid:
                        best_ub = span
                        best_coloring = coloring
                        k = span - 1
                    else:
                        break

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
