"""
[Thành viên 1] Bộ giải SAT cho mô hình Gán màu trực tiếp (ASS-S-B).

Nguyên lý tìm số màu nhỏ nhất (Descending Linear Search - Tìm kiếm giảm dần):
    SAT solver vốn chỉ trả lời được câu hỏi Đúng/Sai:
        "Đồ thị này có thể tô hợp lệ bằng tối đa `current_max_colors` màu hay không?"
    Vì vậy, để tìm số màu NHỎ NHẤT:
        - Bước 1: Dùng thuật toán tham lam (Greedy) để có ngay một phương án tô màu ban đầu
                  với `initial_upper_bound` màu.
        - Bước 2: Thử hỏi SAT solver với số màu giảm xuống: `current_max_colors = best_upper_bound - 1`.
                  + Nếu SAT trả lời ĐƯỢC (Satisfiable): Ta cập nhật kỷ lục mới tốt hơn rồi lại giảm tiếp!
                  + Nếu SAT trả lời KHÔNG ĐƯỢC (Unsatisfiable): Nghĩa là không thể giảm thêm nữa,
                    kỷ lục hiện tại chính là đáp án TỐI ƯU TUYỆT ĐỐI!

Hai chế độ giải được hỗ trợ:
    1. "multi-shot" (Giải độc lập nhiều lần):
       Mỗi lần giảm `current_max_colors`, ta xây lại công thức SAT mới và tạo bộ giải mới từ đầu.
    2. "incremental" (Giải tăng trưởng / kế thừa bộ nhớ):
       Chỉ xây công thức SAT 1 lần duy nhất ở `initial_upper_bound`. Mỗi lần hạ trần màu,
       ta giữ nguyên bộ giải cũ (để tận dụng các tri thức nó đã học được) và chỉ thêm các
       mệnh đề cấm dùng các màu lớn hơn `current_max_colors`.
"""

import multiprocessing
import time
from typing import Callable, Dict, Optional, Set, Tuple

from pysat.solvers import Solver

from src.common.base_solver import BaseBCPSolver, SolverResult
from src.common.bounds import compute_initial_bounds
from src.common.graph_loader import BCPGraph, get_table3_group
from src.common.validator import validate_bcp_solution
from .ass_encoding import build_assignment_sat_formula


def decode_vertex_colors_from_sat_model(
    graph: BCPGraph,
    maximum_colors: int,
    assignment_variables: Dict[Tuple[int, int], int],
    true_variables_set: Set[int],
) -> Dict[int, int]:
    """
    Đọc kết quả nghiệm từ SAT solver và đổi sang bảng màu `{vertex: color}` dễ hiểu.

    Giải thích:
        SAT solver trả về một danh sách số nguyên. Nếu ID của biến `x_(vertex, color)`
        nằm trong tập các số dương `true_variables_set`, nghĩa là đỉnh `vertex` được tô màu `color`.
    """
    coloring: Dict[int, int] = {}

    for vertex in range(graph.n_vertices):
        for color in range(1, maximum_colors + 1):
            variable_id = assignment_variables[(vertex, color)]
            if variable_id in true_variables_set:
                coloring[vertex] = color
                break

    return coloring


def execute_search_worker_process(
    solver_instance: "AssignmentBasedSatSolver",
    graph: BCPGraph,
    time_budget_seconds: float,
    lower_bound: int,
    initial_upper_bound: int,
    initial_coloring: Dict[int, int],
    child_connection,
) -> None:
    """
    Hàm chạy trong tiến trình con (subprocess) để thực hiện vòng lặp giải SAT.
    Hỗ trợ cả chế độ `fork` (Linux/macOS) lẫn `spawn` (Windows):
    - Đặt ở cấp module (top-level) để Windows có thể pickle được khi `spawn`.
    - Khởi tạo mốc `worker_start_time = time.perf_counter()` ngay trong tiến trình con
      thay vì truyền mốc đồng hồ từ tiến trình cha (vì tiến trình `spawn` trên Windows có gốc
      đồng hồ `perf_counter()` riêng).
    """

    def send_progress_update(
        current_lower_bound: int,
        current_best_upper_bound: int,
        current_best_coloring: Dict[int, int],
        number_of_variables: int,
        number_of_clauses: int,
        encoding_time_seconds: float,
        solving_time_seconds: float,
        is_completed: bool,
    ) -> None:
        try:
            child_connection.send(
                (
                    current_lower_bound,
                    current_best_upper_bound,
                    current_best_coloring,
                    number_of_variables,
                    number_of_clauses,
                    encoding_time_seconds,
                    solving_time_seconds,
                    is_completed,
                )
            )
        except Exception:
            pass

    try:
        worker_start_time = time.perf_counter()
        solver_instance.timeout = max(0.0, time_budget_seconds)
        solver_instance.run_descending_linear_search(
            graph=graph,
            start_time=worker_start_time,
            initial_lower_bound=lower_bound,
            initial_upper_bound=initial_upper_bound,
            initial_coloring=initial_coloring,
            progress_callback=send_progress_update,
        )
    finally:
        child_connection.close()


class AssignmentBasedSatSolver(BaseBCPSolver):
    """
    Bộ giải bài toán Tô màu Băng thông sử dụng mô hình Gán màu trực tiếp (ASS-S-B).
    Kế thừa từ lớp cơ sở chung `BaseBCPSolver` của nhóm.
    """

    def __init__(
        self,
        solver_name: str = "cadical153",
        solving_mode: str = "multi-shot",
        at_most_one_method: str = "seqcounter",
        timeout: float = 3600.0,
    ):
        super().__init__(timeout=timeout)
        self.solver_name = solver_name
        self.solving_mode = solving_mode
        self.at_most_one_method = at_most_one_method

    def run_incremental_search(
        self,
        graph: BCPGraph,
        start_time: float,
        initial_lower_bound: int,
        initial_upper_bound: int,
        initial_coloring: Dict[int, int],
        progress_callback: Callable,
    ) -> None:
        """
        Chiến lược 1: Giải SAT Tăng trưởng (Incremental SAT).
        - Chỉ xây dựng công thức SAT đúng 1 lần với `initial_upper_bound` màu.
        - Giữ nguyên đối tượng `sat_solver` xuyên suốt vòng lặp.
        - Khi muốn thử giảm xuống `target_colors` màu, ta thêm các mệnh đề đơn `[-variable_id]`
          để khóa (cấm sử dụng) tất cả các màu lớn hơn `target_colors`.
        """
        lower_bound = initial_lower_bound
        best_upper_bound = initial_upper_bound
        best_coloring = initial_coloring
        encoding_time_seconds = 0.0
        solving_time_seconds = 0.0

        # Bước 1: Mã hóa công thức SAT một lần duy nhất ở cận trên ban đầu
        encode_start = time.perf_counter()
        formula, assignment_variables, _ = build_assignment_sat_formula(
            graph=graph,
            maximum_colors=initial_upper_bound,
            at_most_one_method=self.at_most_one_method,
        )
        encoding_time_seconds += time.perf_counter() - encode_start

        number_of_variables = formula.nv
        number_of_clauses = len(formula.clauses)

        progress_callback(
            lower_bound,
            best_upper_bound,
            best_coloring,
            number_of_variables,
            number_of_clauses,
            encoding_time_seconds,
            solving_time_seconds,
            False,
        )

        # Bước 2: Khởi tạo SAT solver một lần và hạ dần số màu cho phép
        with Solver(name=self.solver_name, bootstrap_with=formula) as sat_solver:
            highest_unlocked_color = initial_upper_bound
            target_colors = best_upper_bound - 1

            while target_colors >= lower_bound and (time.perf_counter() - start_time) < self.timeout:
                # Khóa tất cả các màu từ (target_colors + 1) đến highest_unlocked_color
                for forbidden_color in range(target_colors + 1, highest_unlocked_color + 1):
                    for vertex in range(graph.n_vertices):
                        forbidden_variable = assignment_variables[(vertex, forbidden_color)]
                        sat_solver.add_clause([-forbidden_variable])

                highest_unlocked_color = target_colors

                # Gọi SAT solver kiểm tra tính thỏa mãn
                solve_start = time.perf_counter()
                is_satisfiable = sat_solver.solve()
                solving_time_seconds += time.perf_counter() - solve_start

                if not is_satisfiable:
                    # Không thể tô bằng `target_colors` màu -> Kỷ lục `target_colors + 1` là tối ưu!
                    lower_bound = target_colors + 1
                    progress_callback(
                        lower_bound,
                        best_upper_bound,
                        best_coloring,
                        number_of_variables,
                        number_of_clauses,
                        encoding_time_seconds,
                        solving_time_seconds,
                        False,
                    )
                    break

                # Nếu giải được (Satisfiable): Đọc bảng màu mới và kiểm tra tính hợp lệ
                true_variables_set = set(sat_solver.get_model())
                candidate_coloring = decode_vertex_colors_from_sat_model(
                    graph=graph,
                    maximum_colors=target_colors,
                    assignment_variables=assignment_variables,
                    true_variables_set=true_variables_set,
                )

                is_valid, color_span, _ = validate_bcp_solution(graph, candidate_coloring)
                if is_valid:
                    best_upper_bound = color_span
                    best_coloring = candidate_coloring
                    target_colors = color_span - 1
                    progress_callback(
                        lower_bound,
                        best_upper_bound,
                        best_coloring,
                        number_of_variables,
                        number_of_clauses,
                        encoding_time_seconds,
                        solving_time_seconds,
                        False,
                    )
                else:
                    break

        progress_callback(
            lower_bound,
            best_upper_bound,
            best_coloring,
            number_of_variables,
            number_of_clauses,
            encoding_time_seconds,
            solving_time_seconds,
            True,
        )

    def run_multi_shot_search(
        self,
        graph: BCPGraph,
        start_time: float,
        initial_lower_bound: int,
        initial_upper_bound: int,
        initial_coloring: Dict[int, int],
        progress_callback: Callable,
    ) -> None:
        """
        Chiến lược 2: Giải SAT Độc lập nhiều lần (Multi-shot SAT).
        - Ở mỗi mốc `target_colors`, ta xây mới hoàn toàn công thức SAT chỉ gồm đúng `target_colors` màu,
          khởi tạo một SAT solver mới tinh và giải lại từ đầu.
        """
        lower_bound = initial_lower_bound
        best_upper_bound = initial_upper_bound
        best_coloring = initial_coloring
        encoding_time_seconds = 0.0
        solving_time_seconds = 0.0
        number_of_variables = 0
        number_of_clauses = 0

        target_colors = best_upper_bound - 1

        while target_colors >= lower_bound and (time.perf_counter() - start_time) < self.timeout:
            # 1. Tạo mới công thức SAT cho đúng `target_colors` màu
            encode_start = time.perf_counter()
            formula, assignment_variables, _ = build_assignment_sat_formula(
                graph=graph,
                maximum_colors=target_colors,
                at_most_one_method=self.at_most_one_method,
            )
            encoding_time_seconds += time.perf_counter() - encode_start

            # Lưu lại số biến và số mệnh đề của lần mã hóa đầu tiên để ghi vào báo cáo
            if number_of_variables == 0:
                number_of_variables = formula.nv
                number_of_clauses = len(formula.clauses)

            progress_callback(
                lower_bound,
                best_upper_bound,
                best_coloring,
                number_of_variables,
                number_of_clauses,
                encoding_time_seconds,
                solving_time_seconds,
                False,
            )

            # 2. Tạo SAT solver mới và giải
            with Solver(name=self.solver_name, bootstrap_with=formula) as sat_solver:
                solve_start = time.perf_counter()
                is_satisfiable = sat_solver.solve()
                solving_time_seconds += time.perf_counter() - solve_start

                if not is_satisfiable:
                    lower_bound = target_colors + 1
                    progress_callback(
                        lower_bound,
                        best_upper_bound,
                        best_coloring,
                        number_of_variables,
                        number_of_clauses,
                        encoding_time_seconds,
                        solving_time_seconds,
                        False,
                    )
                    break

                true_variables_set = set(sat_solver.get_model())
                candidate_coloring = decode_vertex_colors_from_sat_model(
                    graph=graph,
                    maximum_colors=target_colors,
                    assignment_variables=assignment_variables,
                    true_variables_set=true_variables_set,
                )

                is_valid, color_span, _ = validate_bcp_solution(graph, candidate_coloring)
                if is_valid:
                    best_upper_bound = color_span
                    best_coloring = candidate_coloring
                    target_colors = color_span - 1
                    progress_callback(
                        lower_bound,
                        best_upper_bound,
                        best_coloring,
                        number_of_variables,
                        number_of_clauses,
                        encoding_time_seconds,
                        solving_time_seconds,
                        False,
                    )
                else:
                    break

        progress_callback(
            lower_bound,
            best_upper_bound,
            best_coloring,
            number_of_variables,
            number_of_clauses,
            encoding_time_seconds,
            solving_time_seconds,
            True,
        )

    def run_descending_linear_search(
        self,
        graph: BCPGraph,
        start_time: float,
        initial_lower_bound: int,
        initial_upper_bound: int,
        initial_coloring: Dict[int, int],
        progress_callback: Callable,
    ) -> None:
        """
        Chọn chạy chiến lược Incremental hoặc Multi-shot tùy theo cấu hình `self.solving_mode`.
        """
        if self.solving_mode == "incremental":
            self.run_incremental_search(
                graph=graph,
                start_time=start_time,
                initial_lower_bound=initial_lower_bound,
                initial_upper_bound=initial_upper_bound,
                initial_coloring=initial_coloring,
                progress_callback=progress_callback,
            )
        else:
            self.run_multi_shot_search(
                graph=graph,
                start_time=start_time,
                initial_lower_bound=initial_lower_bound,
                initial_upper_bound=initial_upper_bound,
                initial_coloring=initial_coloring,
                progress_callback=progress_callback,
            )

    def solve(self, graph: BCPGraph) -> Tuple[SolverResult, Optional[Dict[int, int]]]:
        """
        Hàm chính giải bài toán BCP trên đồ thị `graph` trong giới hạn thời gian `self.timeout`.
        """
        start_time = time.perf_counter()

        # Bước 1: Tính cận dưới (lower_bound) và cận trên tham lam (initial_upper_bound)
        lower_bound, initial_upper_bound, best_coloring = compute_initial_bounds(graph)
        best_upper_bound = initial_upper_bound
        encoding_time_seconds = 0.0
        solving_time_seconds = 0.0
        number_of_variables = 0
        number_of_clauses = 0

        # Bước 2: Chạy vòng lặp tìm kiếm trong tiến trình con để đảm bảo dừng đúng giờ (hard timeout).
        # Tự động chọn "fork" trên Linux/macOS và chuyển sang "spawn" trên Windows.
        start_method = "fork" if "fork" in multiprocessing.get_all_start_methods() else "spawn"
        process_context = multiprocessing.get_context(start_method)
        parent_connection, child_connection = process_context.Pipe(duplex=False)

        remaining_budget_seconds = max(0.0, self.timeout - (time.perf_counter() - start_time))
        worker_process = process_context.Process(
            target=execute_search_worker_process,
            args=(
                self,
                graph,
                remaining_budget_seconds,
                lower_bound,
                initial_upper_bound,
                best_coloring,
                child_connection,
            ),
        )
        worker_process.start()
        child_connection.close()

        # Bước 3: Lắng nghe kết quả cập nhật từ tiến trình con cho đến khi xong hoặc hết giờ
        is_search_completed = False
        while not is_search_completed:
            elapsed_seconds = time.perf_counter() - start_time
            remaining_seconds = self.timeout - elapsed_seconds
            if remaining_seconds <= 0:
                break

            wait_interval = min(remaining_seconds, 0.1)
            if parent_connection.poll(wait_interval):
                try:
                    progress_message = parent_connection.recv()
                    (
                        lower_bound,
                        best_upper_bound,
                        best_coloring,
                        number_of_variables,
                        number_of_clauses,
                        encoding_time_seconds,
                        solving_time_seconds,
                        is_search_completed,
                    ) = progress_message
                except EOFError:
                    break

        # Nếu hết giờ mà tiến trình C++ SAT vẫn đang chạy, ngắt ngay lập tức
        if worker_process.is_alive():
            worker_process.kill()
            worker_process.join()
            total_elapsed_seconds = time.perf_counter() - start_time
            solving_time_seconds = max(
                solving_time_seconds,
                total_elapsed_seconds - encoding_time_seconds,
            )
        else:
            worker_process.join()

        parent_connection.close()

        # Bước 4: Đóng gói kết quả vào đối tượng `SolverResult` chuẩn của dự án
        total_time_seconds = time.perf_counter() - start_time
        solver_result = SolverResult(
            instance=graph.name,
            group=get_table3_group(graph.name),
            n_vertices=graph.n_vertices,
            n_edges=graph.n_edges,
            avg_weight=round(graph.avg_edge_weight, 2),
            method="ASS-S-B",
            mode=self.solving_mode,
            solver_backend=self.solver_name,
            amo_type=self.at_most_one_method,
            n_vars=number_of_variables,
            n_clauses=number_of_clauses,
            init_ub=initial_upper_bound,
            best_lb=lower_bound,
            best_ub=best_upper_bound,
            solved_optimal=(lower_bound == best_upper_bound),
            encode_time_sec=round(encoding_time_seconds, 4),
            solve_time_sec=round(solving_time_seconds, 4),
            total_time_sec=round(total_time_seconds, 4),
        )
        return solver_result, best_coloring
