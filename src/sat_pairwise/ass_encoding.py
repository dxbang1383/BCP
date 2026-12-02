"""
Mã hóa bài toán Tô màu Băng thông (Bandwidth Coloring Problem) sang SAT
theo phương pháp Gán màu trực tiếp (Assignment-based SAT - ký hiệu ASS-S-B).

Ý tưởng cốt lõi:
- Giả sử ta có tối đa `maximum_colors` màu (đánh số từ 1 đến `maximum_colors`).
- Với mỗi đỉnh `vertex` và mỗi màu `color`, ta tạo một biến logic Đúng/Sai `x_(vertex, color)`:
    + Nếu `x_(vertex, color)` = True  (Đúng) -> Đỉnh đó ĐƯỢC tô màu `color`.
    + Nếu `x_(vertex, color)` = False (Sai)  -> Đỉnh đó KHÔNG tô màu `color`.

Để phép tô màu hợp lệ, ta cần 3 nhóm điều kiện (mệnh đề logic):
    1. At-Least-One (Ít nhất một màu): Mỗi đỉnh phải được tô ít nhất 1 màu.
    2. At-Most-One  (Nhiều nhất một màu): Mỗi đỉnh không được nhận cùng lúc 2 màu khác nhau.
       Sử dụng 5 cách mã hóa At-Most-One:
           - Pairwise (So sánh từng cặp)
           - Sequential Counter (Bộ đếm tuần tự)
           - Binary (Mã hóa nhị phân)
           - Commander (Chia nhóm bầu nhóm trưởng)
           - Product (Xếp bảng 2 chiều hàng & cột)
    3. Bandwidth Edge Constraint (Khoảng cách màu trên cạnh):
       Hai đỉnh nối với nhau bởi cạnh có trọng số `edge_distance` phải có màu cách nhau
       ít nhất `edge_distance` đơn vị: |color_1 - color_2| >= edge_distance.
"""

import math
from typing import Dict, List, Tuple

from pysat.card import CardEnc, EncType
from pysat.formula import CNF, IDPool

from src.common.graph_loader import BCPGraph


# Bảng ánh xạ tên phương pháp sang hằng số có sẵn của thư viện PySAT (dùng khi mở rộng)
PYSAT_ENCODING_TYPE_MAP = {
    "pairwise": EncType.pairwise,
    "seqcounter": EncType.seqcounter,
    "binary": EncType.bitwise,
    "bitwise": EncType.bitwise,
    "ladder": EncType.ladder,
    "totalizer": EncType.totalizer,
    "mtotalizer": EncType.mtotalizer,
    "kmtotalizer": EncType.kmtotalizer,
    "sortnetwrk": EncType.sortnetwrk,
    "cardnetwrk": EncType.cardnetwrk,
}


# PHẦN 1: CÁC HÀM MÃ HÓA ALO & AMO


def encode_at_least_one(variable_list: List[int]) -> List[int]:
    """
    Mã hóa điều kiện At-Least-One (Ít nhất 1 biến trong danh sách phải bằng True).
    """
    return list(variable_list)


def encode_at_most_one_pairwise(variable_list: List[int]) -> List[List[int]]:
    """
    Mã hóa At-Most-One bằng phương pháp Pairwise (So sánh từng cặp).
    """
    clauses: List[List[int]] = []
    n = len(variable_list)

    for i in range(n):
        for j in range(i + 1, n):
            # Không cho phép cả hai biến cùng nhận giá trị True
            clauses.append([-variable_list[i], -variable_list[j]])

    return clauses


def encode_at_most_one_sequential_counter(
    variable_list: List[int],
    variable_pool: IDPool,
) -> List[List[int]]:
    """
    Mã hóa At-Most-One bằng Sequential Counter (Bộ đếm tuần tự).
    """
    n = len(variable_list)

    # Nếu chỉ có 0 hoặc 1 biến thì hiển nhiên không thể có 2 biến cùng True
    if n <= 1:
        return []

    # Nếu chỉ có đúng 2 biến thì chỉ cần 1 mệnh đề cấm cả 2 cùng True
    if n == 2:
        return [[-variable_list[0], -variable_list[1]]]

    # Tạo (n - 1) biến phụ làm các lá cờ báo hiệu
    counter_variables: List[int] = []
    for _ in range(n - 1):
        new_auxiliary_variable = variable_pool.id()
        counter_variables.append(new_auxiliary_variable)

    clauses: List[List[int]] = []

    # Nếu chọn biến đầu tiên -> bật lá cờ đầu tiên
    clauses.append([-variable_list[0], counter_variables[0]])

    for index in range(1, n - 1):
        current_variable = variable_list[index]
        previous_flag = counter_variables[index - 1]
        current_flag = counter_variables[index]

        # Nếu chọn biến hiện tại -> bật cờ hiện tại: (NOT current_variable OR current_flag)
        clauses.append([-current_variable, current_flag])

        # Nếu cờ trước đã bật -> cờ hiện tại cũng phải bật: (NOT previous_flag OR current_flag)
        clauses.append([-previous_flag, current_flag])

        # Nếu cờ trước đã bật -> CẤM chọn biến hiện tại: (NOT current_variable OR NOT previous_flag)
        clauses.append([-current_variable, -previous_flag])

    # Nếu cờ áp chót đã bật -> CẤM chọn biến cuối cùng
    last_variable = variable_list[n - 1]
    last_flag = counter_variables[n - 2]
    clauses.append([-last_variable, -last_flag])

    return clauses


def convert_number_to_binary_digits(number: int, number_of_digits: int) -> List[int]:
    """
    Hàm phụ trợ: Đổi một số nguyên không âm  sang danh sách các chữ số nhị phân (0 hoặc 1)
    bằng phép chia 2 lấy phần dư quen thuộc.
    """
    binary_digits: List[int] = []
    remaining_value = number

    for _ in range(number_of_digits):
        remainder = remaining_value % 2
        binary_digits.append(remainder)
        remaining_value = remaining_value // 2

    return binary_digits


def encode_at_most_one_binary(
    variable_list: List[int],
    variable_pool: IDPool,
) -> List[List[int]]:
    """
    Mã hóa At-Most-One bằng phương pháp Binary (Mã số nhị phân).
    """
    n = len(variable_list)
    if n <= 1:
        return []

    number_of_bits = math.ceil(math.log2(n))

    bit_variables: List[int] = []
    for _ in range(number_of_bits):
        bit_variables.append(variable_pool.id())

    clauses: List[List[int]] = []

    for variable_index in range(n):
        current_variable = variable_list[variable_index]
        binary_digits = convert_number_to_binary_digits(variable_index, number_of_bits)

        for bit_position in range(number_of_bits):
            target_bit_variable = bit_variables[bit_position]
            digit_value = binary_digits[bit_position]

            if digit_value == 1:
                # Nếu current_variable = True thì bit này bắt buộc = True
                clauses.append([-current_variable, target_bit_variable])
            else:
                # Nếu current_variable = True thì bit này bắt buộc = False
                clauses.append([-current_variable, -target_bit_variable])

    return clauses


def encode_at_most_one_commander(
    variable_list: List[int],
    variable_pool: IDPool,
    group_size: int = 3,
) -> List[List[int]]:
    """
    Mã hóa At-Most-One bằng phương pháp Commander.

    """
    clauses: List[List[int]] = []
    current_level_variables = list(variable_list)

    while len(current_level_variables) > group_size:
        next_level_variables: List[int] = []

        for start_index in range(0, len(current_level_variables), group_size):
            current_group = current_level_variables[start_index : start_index + group_size]

            if len(current_group) == 1:
                next_level_variables.append(current_group[0])
                continue

            commander_variable = variable_pool.id()
            next_level_variables.append(commander_variable)

            clauses.extend(encode_at_most_one_pairwise(current_group))

            for member_variable in current_group:
                clauses.append([-member_variable, commander_variable])

            clauses.append([-commander_variable] + current_group)

        current_level_variables = next_level_variables

    clauses.extend(encode_at_most_one_pairwise(current_level_variables))
    return clauses


def encode_at_most_one_product(
    variable_list: List[int],
    variable_pool: IDPool,
) -> List[List[int]]:
    """
    Mã hóa At-Most-One bằng phương pháp Product.
    """
    n = len(variable_list)
    if n <= 1:
        return []

    number_of_rows = math.ceil(math.sqrt(n))
    number_of_columns = math.ceil(n / number_of_rows)

    row_variables: List[int] = []
    for _ in range(number_of_rows):
        row_variables.append(variable_pool.id())

    column_variables: List[int] = []
    for _ in range(number_of_columns):
        column_variables.append(variable_pool.id())

    clauses: List[List[int]] = []

    clauses.extend(encode_at_most_one_pairwise(row_variables))
    clauses.extend(encode_at_most_one_pairwise(column_variables))

    for variable_index in range(n):
        current_variable = variable_list[variable_index]
        row_index = variable_index // number_of_columns
        column_index = variable_index % number_of_columns

        clauses.append([-current_variable, row_variables[row_index]])
        clauses.append([-current_variable, column_variables[column_index]])

    return clauses


def encode_at_most_one_constraint(
    variable_list: List[int],
    variable_pool: IDPool,
    at_most_one_method: str = "seqcounter",
) -> List[List[int]]:
    """
    Gọi đúng phương pháp mã hóa At-Most-One theo tên được truyền vào.
    """
    normalized_method = (at_most_one_method or "seqcounter").lower()

    if normalized_method == "none" or len(variable_list) <= 1:
        return []
    if normalized_method == "pairwise":
        return encode_at_most_one_pairwise(variable_list)
    if normalized_method == "seqcounter":
        return encode_at_most_one_sequential_counter(variable_list, variable_pool)
    if normalized_method in ("binary", "bitwise"):
        return encode_at_most_one_binary(variable_list, variable_pool)
    if normalized_method == "commander":
        return encode_at_most_one_commander(variable_list, variable_pool)
    if normalized_method == "product":
        return encode_at_most_one_product(variable_list, variable_pool)

    # Nếu truyền tên mã hóa mở rộng khác có sẵn trong PySAT (như ladder, totalizer)
    pysat_encoding = PYSAT_ENCODING_TYPE_MAP.get(normalized_method, EncType.seqcounter)
    cardinality_clauses = CardEnc.atmost(
        lits=variable_list,
        bound=1,
        vpool=variable_pool,
        encoding=pysat_encoding,
    )
    return cardinality_clauses.clauses


# PHẦN 2: HÀM XÂY DỰNG TOÀN BỘ CÔNG THỨC SAT CHO MÔ HÌNH ASS-S-B


def build_assignment_sat_formula(
    graph: BCPGraph,
    maximum_colors: int,
    at_most_one_method: str = "seqcounter",
) -> Tuple[CNF, Dict[Tuple[int, int], int], IDPool]:
    """
    Xây dựng công thức SAT (dạng mệnh đề chuẩn CNF) cho bài toán Tô màu Băng thông
    với số lượng màu tối đa là `maximum_colors` (các màu đánh số từ 1 đến `maximum_colors`).

    Tham số đầu vào:
        - graph: Đồ thị cần tô màu (các đỉnh đánh số từ 0 đến graph.n_vertices - 1).
        - maximum_colors: Số màu tối đa cho phép sử dụng.
        - at_most_one_method: Phương pháp mã hóa At-Most-One ("pairwise", "seqcounter",
                              "binary", "commander", "product").

    Giá trị trả về:
        - formula: Đối tượng CNF chứa toàn bộ các mệnh đề ràng buộc.
        - assignment_variables: Từ điển tra cứu ID biến từ cặp `(vertex, color)`.
        - variable_pool: Bộ cấp phát ID biến của PySAT.
    """
    formula = CNF()
    variable_pool = IDPool()
    assignment_variables: Dict[Tuple[int, int], int] = {}

    # Tạo biến màu cho từng đỉnh và ép mỗi đỉnh nhận đúng 1 màu
    for vertex in range(graph.n_vertices):
        vertex_color_variables: List[int] = []

        for color in range(1, maximum_colors + 1):
            variable_id = variable_pool.id(f"x_{vertex}_{color}")
            assignment_variables[(vertex, color)] = variable_id
            vertex_color_variables.append(variable_id)

        # At-Least-One: Đỉnh phải có ít nhất 1 màu
        formula.append(encode_at_least_one(vertex_color_variables))

        # At-Most-One: Đỉnh có nhiều nhất 1 màu
        at_most_one_clauses = encode_at_most_one_constraint(
            variable_list=vertex_color_variables,
            variable_pool=variable_pool,
            at_most_one_method=at_most_one_method,
        )
        formula.extend(at_most_one_clauses)

    # BƯỚC 2: Ràng buộc khoảng cách màu trên từng cạnh của đồ thị
    # Với mỗi cạnh nối `first_vertex` và `second_vertex` có độ dài băng thông `edge_distance`:
    # Nếu `first_vertex` tô màu `first_color`, thì `second_vertex` BỊ CẤM nhận mọi màu
    # `second_color` nằm quá gần (tức là |first_color - second_color| < edge_distance).
    for first_vertex, second_vertex, edge_distance in graph.edges:
        for first_color in range(1, maximum_colors + 1):
            minimum_forbidden_color = max(1, first_color - edge_distance + 1)
            maximum_forbidden_color = min(maximum_colors, first_color + edge_distance - 1)

            for second_color in range(minimum_forbidden_color, maximum_forbidden_color + 1):
                first_variable = assignment_variables[(first_vertex, first_color)]
                second_variable = assignment_variables[(second_vertex, second_color)]

                formula.append([-first_variable, -second_variable])

    return formula, assignment_variables, variable_pool
