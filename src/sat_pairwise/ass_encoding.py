"""
[Thành viên 1] Mã hóa bài toán Tô màu Băng thông (Bandwidth Coloring Problem) sang SAT
theo phương pháp Gán màu trực tiếp (Assignment-based SAT - ký hiệu ASS-S-B trong bài báo).

Ý tưởng cốt lõi (dành cho người mới bắt đầu):
- Giả sử ta có tối đa `maximum_colors` màu (đánh số từ 1 đến `maximum_colors`).
- Với mỗi đỉnh `vertex` và mỗi màu `color`, ta tạo một biến logic Đúng/Sai `x_(vertex, color)`:
    + Nếu `x_(vertex, color)` = True  (Đúng) -> Đỉnh đó ĐƯỢC tô màu `color`.
    + Nếu `x_(vertex, color)` = False (Sai)  -> Đỉnh đó KHÔNG tô màu `color`.

Để phép tô màu hợp lệ, ta cần 3 nhóm điều kiện (mệnh đề logic):
    1. At-Least-One (Ít nhất một màu): Mỗi đỉnh phải được tô ít nhất 1 màu.
    2. At-Most-One  (Nhiều nhất một màu): Mỗi đỉnh không được nhận cùng lúc 2 màu khác nhau.
       File này cài đặt đầy đủ 5 cách mã hóa At-Most-One kinh điển:
           - Pairwise (So sánh từng cặp)
           - Sequential Counter (Bộ đếm tuần tự - Sinz 2005)
           - Binary (Mã hóa nhị phân)
           - Commander (Chia nhóm bầu nhóm trưởng - Klieber & Kwon 2007)
           - Product (Xếp bảng 2 chiều hàng & cột - Chen 2010)
    3. Bandwidth Edge Constraint (Khoảng cách màu trên cạnh):
       Hai đỉnh nối với nhau bởi cạnh có trọng số `edge_distance` phải có màu cách nhau
       ít nhất `edge_distance` đơn vị: |color_1 - color_2| >= edge_distance.

Tài liệu tham khảo:
    Daniel Faber, Adalat Jabrayilov, Petra Mutzel (SAT 2024),
    Mục 2.2, Công thức (8a), (9a)-(9d), và (11).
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


# ==============================================================================
# PHẦN 1: CÁC HÀM MÃ HÓA ĐIỀU KIỆN CHỌN MÀU CHO MỘT ĐỈNH
# Lưu ý cách biểu diễn trong thư viện PySAT:
#   - Số nguyên dương  `5` nghĩa là biến số 5 mang giá trị True  (x_5)
#   - Số nguyên âm    `-5` nghĩa là biến số 5 mang giá trị False (NOT x_5)
#   - Một danh sách `[1, -2, 3]` biểu diễn phép HOẶC (OR): (x_1 OR (NOT x_2) OR x_3)
# ==============================================================================


def encode_at_least_one(variable_list: List[int]) -> List[int]:
    """
    Mã hóa điều kiện At-Least-One (Ít nhất 1 biến trong danh sách phải bằng True).

    Ví dụ với 3 màu [x_1, x_2, x_3]:
        Trả về mệnh đề: [x_1, x_2, x_3]  (nghĩa là: x_1 OR x_2 OR x_3).
    """
    return list(variable_list)


def encode_at_most_one_pairwise(variable_list: List[int]) -> List[List[int]]:
    """
    Cách 1: Mã hóa At-Most-One bằng phương pháp Pairwise (So sánh từng cặp).

    Ý tưởng:
        Cứ lấy ra bất kỳ 2 biến nào trong danh sách, cấm chúng cùng bằng True.
        Muốn cấm (x_first VÀ x_second) cùng đúng, ta viết: (NOT x_first) OR (NOT x_second).

    Ví dụ với [x_1, x_2, x_3]:
        Sinh ra 3 mệnh đề: [-x_1, -x_2], [-x_1, -x_3], [-x_2, -x_3].
    """
    clauses: List[List[int]] = []
    number_of_variables = len(variable_list)

    for first_index in range(number_of_variables):
        for second_index in range(first_index + 1, number_of_variables):
            first_variable = variable_list[first_index]
            second_variable = variable_list[second_index]
            # Không cho phép cả hai biến cùng nhận giá trị True
            clauses.append([-first_variable, -second_variable])

    return clauses


def encode_at_most_one_sequential_counter(
    variable_list: List[int],
    variable_pool: IDPool,
) -> List[List[int]]:
    """
    Cách 2: Mã hóa At-Most-One bằng Sequential Counter (Bộ đếm tuần tự - Công thức 9a-9d).

    Ý tưởng dễ hiểu:
        Hãy tưởng tượng bạn đi kiểm tra lần lượt từng màu từ trái sang phải và cầm theo
        các lá cờ báo hiệu `counter_variables`:
        - Lá cờ thứ `index` bật lên True có nghĩa là: "Từ đầu danh sách đến vị trí `index`
          ĐÃ CÓ một màu được chọn rồi!".
        - Quy tắc 1 (9a): Nếu chọn màu ở vị trí `index`, phải bật lá cờ `index` lên.
        - Quy tắc 2 (9b): Nếu lá cờ trước đó (`index - 1`) đã bật, thì lá cờ hiện tại (`index`)
                          cũng bắt buộc phải bật theo (truyền tín hiệu đi tiếp sang phải).
        - Quy tắc 3 (9c, 9d): Nếu lá cờ trước đó (`index - 1`) đã bật (tức là trước đó đã chọn màu rồi),
                              thì CẤM chọn thêm màu ở vị trí `index`!
    """
    number_of_variables = len(variable_list)

    # Nếu chỉ có 0 hoặc 1 biến thì hiển nhiên không thể có 2 biến cùng True
    if number_of_variables <= 1:
        return []

    # Nếu chỉ có đúng 2 biến thì chỉ cần 1 mệnh đề cấm cả 2 cùng True
    if number_of_variables == 2:
        return [[-variable_list[0], -variable_list[1]]]

    # Tạo (number_of_variables - 1) biến phụ làm các lá cờ báo hiệu
    counter_variables: List[int] = []
    for _ in range(number_of_variables - 1):
        new_auxiliary_variable = variable_pool.id()
        counter_variables.append(new_auxiliary_variable)

    clauses: List[List[int]] = []

    # Vị trí đầu tiên (chỉ số 0): Nếu chọn biến đầu tiên -> bật lá cờ đầu tiên (Công thức 9a)
    # (x_0 => flag_0) viết dưới dạng OR là: (NOT x_0 OR flag_0)
    clauses.append([-variable_list[0], counter_variables[0]])

    # Các vị trí ở giữa (từ chỉ số 1 đến number_of_variables - 2)
    for index in range(1, number_of_variables - 1):
        current_variable = variable_list[index]
        previous_flag = counter_variables[index - 1]
        current_flag = counter_variables[index]

        # (9a) Nếu chọn biến hiện tại -> bật cờ hiện tại: (NOT current_variable OR current_flag)
        clauses.append([-current_variable, current_flag])

        # (9b) Nếu cờ trước đã bật -> cờ hiện tại cũng phải bật: (NOT previous_flag OR current_flag)
        clauses.append([-previous_flag, current_flag])

        # (9c) Nếu cờ trước đã bật -> CẤM chọn biến hiện tại: (NOT current_variable OR NOT previous_flag)
        clauses.append([-current_variable, -previous_flag])

    # Vị trí cuối cùng (chỉ số number_of_variables - 1):
    # (9d) Nếu cờ áp chót đã bật -> CẤM chọn biến cuối cùng
    last_variable = variable_list[number_of_variables - 1]
    last_flag = counter_variables[number_of_variables - 2]
    clauses.append([-last_variable, -last_flag])

    return clauses


def convert_number_to_binary_digits(number: int, number_of_digits: int) -> List[int]:
    """
    Hàm phụ trợ: Đổi một số nguyên không âm `number` sang danh sách các chữ số nhị phân (0 hoặc 1)
    bằng phép chia 2 lấy phần dư quen thuộc.

    Ví dụ:
        number = 5, number_of_digits = 3  -->  trả về [1, 0, 1] (vì 5 = 1*2^0 + 0*2^1 + 1*2^2).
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
    Cách 3: Mã hóa At-Most-One bằng phương pháp Binary (Mã số nhị phân).

    Ý tưởng dễ hiểu:
        Giả sử có 4 biến ở vị trí 0, 1, 2, 3. Ta chỉ cần tạo 2 biến phụ `bit_variables = [bit_0, bit_1]`:
            - Vị trí 0 ứng với mã nhị phân (0, 0)
            - Vị trí 1 ứng với mã nhị phân (1, 0)
            - Vị trí 2 ứng với mã nhị phân (0, 1)
            - Vị trí 3 ứng với mã nhị phân (1, 1)
        Nếu một biến ở vị trí `variable_index` bằng True, nó sẽ ÉP các biến `bit_variables`
        phải nhận đúng mã nhị phân của vị trí đó.
        Vì `bit_variables` chỉ có thể mang MỘT bộ giá trị 0/1 duy nhất tại một thời điểm,
        nên không thể có 2 biến ở 2 vị trí khác nhau cùng bằng True!
    """
    number_of_variables = len(variable_list)
    if number_of_variables <= 1:
        return []

    # Số lượng chữ số nhị phân cần dùng để đánh mã phân biệt hết các vị trí: ceil(log2(N))
    number_of_bits = math.ceil(math.log2(number_of_variables))

    bit_variables: List[int] = []
    for _ in range(number_of_bits):
        bit_variables.append(variable_pool.id())

    clauses: List[List[int]] = []

    for variable_index in range(number_of_variables):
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
    Cách 4: Mã hóa At-Most-One bằng phương pháp Commander (Chia tổ và bầu Tổ trưởng).

    Ý tưởng dễ hiểu:
        Thay vì bắt tất cả mọi người so sánh đôi một với nhau (rất tốn mệnh đề khi đông người),
        ta chia danh sách thành từng tổ nhỏ (mỗi tổ 3 biến):
            1. Trong nội bộ từng tổ 3 biến: dùng Pairwise để tối đa 1 người được chọn.
            2. Cử ra 1 biến phụ làm "Tổ trưởng" (`commander_variable`) đại diện cho cả tổ:
               - Có thành viên trong tổ được chọn <=> Tổ trưởng phải bật True.
            3. Sau đó gom tất cả các Tổ trưởng lại thành danh sách mới ngắn hơn rồi tiếp tục
               chia tổ cho đến khi chỉ còn tối đa 3 người ở cấp cao nhất!
    """
    clauses: List[List[int]] = []
    current_level_variables = list(variable_list)

    while len(current_level_variables) > group_size:
        next_level_variables: List[int] = []

        # Duyệt qua danh sách theo từng cụm có độ dài `group_size`
        for start_index in range(0, len(current_level_variables), group_size):
            current_group = current_level_variables[start_index : start_index + group_size]

            # Nếu tổ cuối cùng lẻ ra chỉ có 1 biến thì đưa thẳng biến đó lên cấp tiếp theo
            if len(current_group) == 1:
                next_level_variables.append(current_group[0])
                continue

            # Tạo biến Tổ trưởng đại diện cho tổ hiện tại
            commander_variable = variable_pool.id()
            next_level_variables.append(commander_variable)

            # Luật 1: Trong cùng 1 tổ, tối đa 1 thành viên được bằng True
            clauses.extend(encode_at_most_one_pairwise(current_group))

            # Luật 2: Nếu bất kỳ thành viên nào = True thì Tổ trưởng bắt buộc = True
            for member_variable in current_group:
                clauses.append([-member_variable, commander_variable])

            # Luật 3: Ngược lại, nếu Tổ trưởng = True thì ít nhất 1 thành viên trong tổ phải = True
            clauses.append([-commander_variable] + current_group)

        # Chuyển lên cấp các Tổ trưởng để lặp tiếp
        current_level_variables = next_level_variables

    # Ở cấp cao nhất (chỉ còn <= group_size biến), áp dụng Pairwise lần cuối
    clauses.extend(encode_at_most_one_pairwise(current_level_variables))
    return clauses


def encode_at_most_one_product(
    variable_list: List[int],
    variable_pool: IDPool,
) -> List[List[int]]:
    """
    Cách 5: Mã hóa At-Most-One bằng phương pháp Product (Xếp vào bảng 2 chiều Hàng & Cột).

    Ý tưởng dễ hiểu:
        Xếp các biến vào các ô của một bảng chữ nhật gồm `number_of_rows` hàng và `number_of_columns` cột
        (kích thước mỗi chiều xấp xỉ căn bậc hai của tổng số biến).
        Ví dụ 6 biến xếp vào bảng 3 hàng x 2 cột:
            - Tạo 3 biến đại diện cho 3 Hàng và 2 biến đại diện cho 2 Cột.
            - Nếu một ô ở (Hàng r, Cột c) được chọn (= True), nó sẽ bật cả biến Hàng r = True
              lẫn biến Cột c = True.
            - Ta chỉ cần ép: "Có nhiều nhất 1 Hàng được bật" VÀ "Có nhiều nhất 1 Cột được bật".
              Giao của 1 Hàng và 1 Cột chỉ có duy nhất 1 ô, nên tối đa chỉ 1 biến bằng True!
    """
    number_of_variables = len(variable_list)
    if number_of_variables <= 1:
        return []

    number_of_rows = math.ceil(math.sqrt(number_of_variables))
    number_of_columns = math.ceil(number_of_variables / number_of_rows)

    row_variables: List[int] = []
    for _ in range(number_of_rows):
        row_variables.append(variable_pool.id())

    column_variables: List[int] = []
    for _ in range(number_of_columns):
        column_variables.append(variable_pool.id())

    clauses: List[List[int]] = []

    # Nhiều nhất 1 hàng được chọn và nhiều nhất 1 cột được chọn
    clauses.extend(encode_at_most_one_pairwise(row_variables))
    clauses.extend(encode_at_most_one_pairwise(column_variables))

    # Gắn mỗi biến vào đúng tọa độ (row_index, column_index) trên bảng
    for variable_index in range(number_of_variables):
        current_variable = variable_list[variable_index]
        row_index = variable_index // number_of_columns
        column_index = variable_index % number_of_columns

        # Nếu chọn ô này -> phải bật biến Hàng tương ứng và biến Cột tương ứng
        clauses.append([-current_variable, row_variables[row_index]])
        clauses.append([-current_variable, column_variables[column_index]])

    return clauses


def encode_at_most_one_constraint(
    variable_list: List[int],
    variable_pool: IDPool,
    at_most_one_method: str = "seqcounter",
) -> List[List[int]]:
    """
    Hàm điều phối: Gọi đúng phương pháp mã hóa At-Most-One theo tên được truyền vào.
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

    # Nếu người dùng truyền tên mã hóa mở rộng khác có sẵn trong PySAT (như ladder, totalizer)
    pysat_encoding = PYSAT_ENCODING_TYPE_MAP.get(normalized_method, EncType.seqcounter)
    cardinality_clauses = CardEnc.atmost(
        lits=variable_list,
        bound=1,
        vpool=variable_pool,
        encoding=pysat_encoding,
    )
    return cardinality_clauses.clauses


# ==============================================================================
# PHẦN 2: HÀM XÂY DỰNG TOÀN BỘ CÔNG THỨC SAT CHO MÔ HÌNH ASS-S-B
# ==============================================================================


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

    # --------------------------------------------------------------------------
    # BƯỚC 1: Tạo biến màu cho từng đỉnh và ép mỗi đỉnh nhận ĐÚNG 1 màu
    # --------------------------------------------------------------------------
    for vertex in range(graph.n_vertices):
        vertex_color_variables: List[int] = []

        for color in range(1, maximum_colors + 1):
            variable_id = variable_pool.id(f"x_{vertex}_{color}")
            assignment_variables[(vertex, color)] = variable_id
            vertex_color_variables.append(variable_id)

        # Điều kiện 1.1 (At-Least-One - Công thức 8a): Đỉnh phải có ít nhất 1 màu
        formula.append(encode_at_least_one(vertex_color_variables))

        # Điều kiện 1.2 (At-Most-One - Công thức 9): Đỉnh có nhiều nhất 1 màu
        at_most_one_clauses = encode_at_most_one_constraint(
            variable_list=vertex_color_variables,
            variable_pool=variable_pool,
            at_most_one_method=at_most_one_method,
        )
        formula.extend(at_most_one_clauses)

    # --------------------------------------------------------------------------
    # BƯỚC 2: Ràng buộc khoảng cách màu trên từng cạnh của đồ thị (Công thức 11)
    # Với mỗi cạnh nối `first_vertex` và `second_vertex` có độ dài băng thông `edge_distance`:
    # Nếu `first_vertex` tô màu `first_color`, thì `second_vertex` BỊ CẤM nhận mọi màu
    # `second_color` nằm quá gần (tức là |first_color - second_color| < edge_distance).
    # --------------------------------------------------------------------------
    for first_vertex, second_vertex, edge_distance in graph.edges:
        for first_color in range(1, maximum_colors + 1):
            # Tính đoạn màu [minimum_forbidden_color .. maximum_forbidden_color] bị cấm ở đỉnh thứ hai
            minimum_forbidden_color = max(1, first_color - edge_distance + 1)
            maximum_forbidden_color = min(maximum_colors, first_color + edge_distance - 1)

            for second_color in range(minimum_forbidden_color, maximum_forbidden_color + 1):
                first_variable = assignment_variables[(first_vertex, first_color)]
                second_variable = assignment_variables[(second_vertex, second_color)]

                # Cấm đồng thời (first_vertex nhận first_color) VÀ (second_vertex nhận second_color)
                formula.append([-first_variable, -second_variable])

    return formula, assignment_variables, variable_pool
