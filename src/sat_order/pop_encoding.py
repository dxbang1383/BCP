"""
[Thành viên 2] Mã hóa SAT dựa trên thứ tự (Order / Partial-Ordering Encoding: POP-S-B và POPH-S-B).
"""
from typing import Dict, Tuple
from pysat.formula import CNF, IDPool
from src.common.graph_loader import BCPGraph


def build_pop_s_b_cnf(
    graph: BCPGraph, k: int
) -> Tuple[CNF, Dict[Tuple[int, int], int], IDPool]:
    """
    Xây dựng công thức CNF cho mô hình Order Encoding thuần (POP-S-B) với k màu (1..k).

    Ý nghĩa biến logic:
        y[(v, i)]: với đỉnh v (từ 0..n-1) và màu i (từ 1..k).
        y[(v, i)] = True KHI VÀ CHỈ KHI màu của đỉnh v LỚN HƠN i (tức c(v) > i).

    Các nhóm mệnh đề (Clauses):
        - ~y_{v,k} với mọi đỉnh v: Không đỉnh nào có màu lớn hơn k (chặn trên).
        - y_{v,i} v ~y_{v,i+1} với mọi đỉnh v, i = 1..k-1: Tính bắc cầu (nếu màu > i+1 thì chắc chắn > i).
        - ~y_{u,i-1} v y_{u,i} v ~y_{v,i-d(e)} v y_{v,i+d(e)-1} với mọi cạnh e={u,v}, màu i = 1..k:
            Ràng buộc khoảng cách cạnh: Nếu đỉnh u mang màu i thì đỉnh v phải <= i - d(e) hoặc >= i + d(e).
            (Quy ước biên: y_{w, idx} = True nếu idx < 1; y_{w, idx} = False nếu idx > k).
    """
    cnf = CNF()
    vpool = IDPool()
    y: Dict[Tuple[int, int], int] = {}

    # BƯỚC 1: TẠO BIẾN VÀ RÀNG BUỘC THỨ TỰ BẬC THANG CHO TỪNG ĐỈNH
    for v in range(graph.n_vertices):
        # Tạo biến y[(v, i)] cho từng màu từ 1 đến k
        for i in range(1, k + 1):
            y[(v, i)] = vpool.id(f"y_{v}_{i}")

        # (12a) Chặn trên: Màu của đỉnh v không được vượt quá k (y[v, k] phải bằng False)
        cnf.append([-y[(v, k)]])

        # (12b) Tính bắc cầu: Nếu màu > i+1 thì chắc chắn phải > i (y[v, i+1] => y[v, i])
        # Chuyển sang dạng mệnh đề: (y[v, i] OR NOT y[v, i+1])
        for i in range(1, k):
            cnf.append([y[(v, i)], -y[(v, i + 1)]])

    # BƯỚC 2: RÀNG BUỘC KHOẢNG CÁCH CẠNH BCP
    # Với mỗi cạnh e = {u, v} có khoảng cách yêu cầu d_e:
    # Nếu đỉnh u mang màu i, thì đỉnh v phải <= i - d_e HOẶC >= i + d_e.
    for u, v, d_e in graph.edges:
        # Trường hợp riêng khi màu i = 1:
        # Đỉnh u mang màu 1 thì đỉnh v phải >= 1 + d_e (tức màu đỉnh v > d_e - 1)
        clause_1 = [y[(u, 1)]]
        if d_e <= k:
            clause_1.append(y[(v, d_e)])
        cnf.append(clause_1)

        # Trường hợp các màu i từ 2 đến k:
        for i in range(2, k + 1):
            # Phần 1: "Đỉnh u KHÔNG mang màu i" <=> (~y[u, i-1] OR y[u, i])
            clause = [-y[(u, i - 1)], y[(u, i)]]

            # Phần 2: "Đỉnh v có màu <= i - d_e" <=> KHÔNG lớn hơn (i - d_e) <=> ~y[v, i - d_e]
            if i - d_e >= 1:
                clause.append(-y[(v, i - d_e)])

            # Phần 3: "Đỉnh v có màu >= i + d_e" <=> LỚN HƠN (i + d_e - 1) <=> y[v, i + d_e - 1]
            if i + d_e - 1 <= k:
                clause.append(y[(v, i + d_e - 1)])

            # Thêm mệnh đề vào thùng chứa CNF
            cnf.append(clause)

    return cnf, y, vpool


def build_poph_s_b_cnf(
    graph: BCPGraph, k: int
) -> Tuple[CNF, Dict[Tuple[int, int], int], Dict[Tuple[int, int], int], IDPool]:
    """
    Xây dựng công thức CNF cho mô hình lai (POPH-S-B) kết hợp Order và Assignment.

    Ý nghĩa biến logic:
        y[(v, i)]: True iff màu của đỉnh v LỚN HƠN i (c(v) > i).
        x[(v, i)]: True iff màu của đỉnh v BẰNG ĐÚNG i (c(v) == i).

    Mục tiêu:
        Rút ngắn mệnh đề khoảng cách cạnh từ 4 biến xuống CÒN 3 BIẾN:
        ~x_{u,i} v ~y_{v,i-d(e)} v y_{v,i+d(e)-1}
    """
    cnf = CNF()
    vpool = IDPool()
    y: Dict[Tuple[int, int], int] = {}
    x: Dict[Tuple[int, int], int] = {}

    # BƯỚC 1: TẠO BIẾN CHO TỪNG ĐỈNH
    for v in range(graph.n_vertices):
        for i in range(1, k + 1):
            y[(v, i)] = vpool.id(f"y_{v}_{i}")
            x[(v, i)] = vpool.id(f"x_{v}_{i}")

        # (12a) Chặn trên: Không đỉnh nào có màu > k
        cnf.append([-y[(v, k)]])

        # (12b) Tính bắc cầu bậc thang cho biến y
        for i in range(1, k):
            cnf.append([y[(v, i)], -y[(v, i + 1)]])

        # BƯỚC 2: MÓC NỐI (CHANNELING) GIỮA BIẾN x VÀ BIẾN y
        # Với màu 1: Đỉnh v mang màu 1 <=> Màu đỉnh v KHÔNG lớn hơn 1 (x_{v,1} <=> ~y_{v,1})
        cnf.append([x[(v, 1)], y[(v, 1)]])
        cnf.append([-x[(v, 1)], -y[(v, 1)]])

        # Với màu i từ 2..k: Đỉnh v mang màu i <=> (Màu > i-1 VÀ Màu KHÔNG > i)
        # x_{v,i} <=> (y_{v,i-1} ^ ~y_{v,i}) (Công thức 16c, 16d, 16e bài báo)
        for i in range(2, k + 1):
            cnf.append([-x[(v, i)], y[(v, i - 1)]])
            cnf.append([-x[(v, i)], -y[(v, i)]])
            cnf.append([x[(v, i)], -y[(v, i - 1)], y[(v, i)]])

    # BƯỚC 3: RÀNG BUỘC KHOẢNG CÁCH CẠNH RÚT GỌN 3 BIẾN
    # ~x_{u,i} v ~y_{v,i-d_e} v y_{v,i+d_e-1}
    # Vì dùng biến x có hướng (đỉnh này ảnh hưởng đỉnh kia), ta duyệt cả 2 chiều: u -> v và v -> u
    for u, v, d_e in graph.edges:
        for src, dst in [(u, v), (v, u)]:
            for i in range(1, k + 1):
                clause = [-x[(src, i)]]

                # Nếu màu i - d_e hợp lệ (>= 1): Đỉnh dst phải <= i - d_e <=> ~y[dst, i - d_e]
                if i - d_e >= 1:
                    clause.append(-y[(dst, i - d_e)])

                # Nếu màu i + d_e - 1 hợp lệ (<= k): Đỉnh dst phải >= i + d_e <=> y[dst, i + d_e - 1]
                if i + d_e - 1 <= k:
                    clause.append(y[(dst, i + d_e - 1)])

                cnf.append(clause)

    return cnf, y, x, vpool