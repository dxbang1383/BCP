"""
[Thành viên 1] Mã hóa SAT theo hướng Gán màu (Assignment-based SAT Encoding - ASS-S-B)
và 5 phương pháp mã hóa Ràng buộc Nhiều-nhất-một (At-Most-One - AMO):
    1. Pairwise (So sánh từng cặp)
    2. Sequential Counter (Bộ đếm tuần tự Sinz 2005 - Công thức 9a-9d trong bài báo)
    3. Binary / Bitwise (Mã hóa nhị phân log2)
    4. Commander (Chia nhóm chỉ huy Klieber & Kwon 2007)
    5. Product (Mã hóa tích 2 chiều Chen 2010)

Tài liệu tham khảo:
    Daniel Faber, Adalat Jabrayilov, Petra Mutzel (SAT 2024),
    Mục 2.2, Công thức (8a), (9a)-(9d), và (11).
"""
import math
from typing import Dict, List, Tuple
from pysat.formula import CNF, IDPool
from pysat.card import CardEnc, EncType
from src.common.graph_loader import BCPGraph


# Bảng ánh xạ tên AMO sang hằng số có sẵn của thư viện PySAT (nếu dùng CardEnc)
PYSAT_AMO_MAP = {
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
# PHẦN 1: 5 HÀM MÃ HÓA AT-MOST-ONE (AMO) VIẾT TƯỜNG MINH, DỄ HIỂU
# Bài toán AMO: Cho danh sách k biến [x_1, x_2, ..., x_k],
#               đảm bảo có NHIỀU NHẤT 1 biến nhận giá trị True.
# ==============================================================================

def encode_amo_pairwise(lits: List[int]) -> List[List[int]]:
    """
    1. Mã hóa Pairwise (Từng cặp):
    - Ý tưởng: Trong mọi cặp 2 biến (x_i, x_j) với i < j, không được cùng bằng True.
    - Công thức: (~x_i OR ~x_j)
    - Số biến phụ: 0
    - Số mệnh đề: k * (k - 1) / 2  --> O(k^2)
    """
    clauses: List[List[int]] = []
    k = len(lits)
    for i in range(k):
        for j in range(i + 1, k):
            # Không thể đồng thời x_i = True và x_j = True
            clauses.append([-lits[i], -lits[j]])
    return clauses


def encode_amo_seqcounter(lits: List[int], vpool: IDPool) -> List[List[int]]:
    """
    2. Mã hóa Sequential Counter (Bộ đếm tuần tự - Công thức 9a-9d trong bài báo):
    - Ý tưởng: Tạo k-1 biến phụ s_1, s_2, ..., s_{k-1}.
      Trong đó s_i = True có nghĩa là "trong các màu từ 1 đến i đã có ít nhất 1 màu được chọn".
    - Công thức (9a)-(9d) trang 7 của bài báo:
        (9a) ~x_i OR s_i           với i = 1 .. k-1  (nếu chọn màu i thì bật cờ s_i)
        (9b) ~s_{i-1} OR s_i       với i = 2 .. k-1  (nếu cờ s_{i-1} đã bật thì s_i cũng phải bật)
        (9c) ~x_i OR ~s_{i-1}      với i = 2 .. k-1  (nếu trước đó đã chọn màu thì cấm chọn màu i)
        (9d) ~x_k OR ~s_{k-1}                        (nếu trước đó đã chọn màu thì cấm chọn màu cuối k)
      (Lưu ý: Ở công thức (9d) bản in bài báo có lỗi đánh máy thiếu dấu phủ định ở s_{v,k-1},
       công thức đúng của Sinz [20] là ~x_{v,k} OR ~s_{v,k-1}).
    - Số biến phụ: k - 1
    - Số mệnh đề: 3k - 4  --> O(k)
    """
    k = len(lits)
    if k <= 1:
        return []
    if k == 2:
        return [[-lits[0], -lits[1]]]

    # Tạo k - 1 biến phụ s_0, s_1, ..., s_{k-2} (tương ứng với s_1 .. s_{k-1} trong bài báo)
    s = [vpool.id() for _ in range(k - 1)]
    clauses: List[List[int]] = []

    # (9a): ~x_1 OR s_1 (cho phần tử đầu tiên i = 0)
    clauses.append([-lits[0], s[0]])

    # Với các vị trí giữa: i từ 1 đến k-2 (tương ứng màu 2 đến k-1)
    for i in range(1, k - 1):
        clauses.append([-lits[i], s[i]])       # (9a): x_i => s_i
        clauses.append([-s[i - 1], s[i]])      # (9b): s_{i-1} => s_i
        clauses.append([-lits[i], -s[i - 1]])  # (9c): s_{i-1} => ~x_i

    # (9d): Cho phần tử cuối cùng (màu k, chỉ số k-1)
    clauses.append([-lits[k - 1], -s[k - 2]])

    return clauses


def encode_amo_binary(lits: List[int], vpool: IDPool) -> List[List[int]]:
    """
    3. Mã hóa Binary / Bitwise (Nhị phân):
    - Ý tưởng: Dùng B = ceil(log2(k)) bit nhị phân [b_0, b_1, ..., b_{B-1}].
      Mỗi biến x_i (i = 0..k-1) được gán với mã nhị phân của số i.
      Nếu x_i = True thì các bit b_0..b_{B-1} bắt buộc phải khớp với các bit của số i.
      Vì dãy bit chỉ mang được 1 giá trị duy nhất nên chỉ có tối đa 1 biến x_i được bằng True.
    - Số biến phụ: ceil(log2(k))
    - Số mệnh đề: k * ceil(log2(k))  --> O(k log k)
    """
    k = len(lits)
    if k <= 1:
        return []

    num_bits = math.ceil(math.log2(k))
    bits = [vpool.id() for _ in range(num_bits)]
    clauses: List[List[int]] = []

    for idx, lit in enumerate(lits):
        for bit_pos in range(num_bits):
            # Kiểm tra bit thứ `bit_pos` của số `idx` là 1 hay 0
            bit_val = (idx >> bit_pos) & 1
            if bit_val == 1:
                # Nếu lit = True thì bit này phải bằng True: (~lit OR bits[bit_pos])
                clauses.append([-lit, bits[bit_pos]])
            else:
                # Nếu lit = True thì bit này phải bằng False: (~lit OR ~bits[bit_pos])
                clauses.append([-lit, -bits[bit_pos]])

    return clauses


def encode_amo_commander(lits: List[int], vpool: IDPool, group_size: int = 3) -> List[List[int]]:
    """
    4. Mã hóa Commander (Chia nhóm chỉ huy):
    - Ý tưởng: Chia danh sách biến thành các nhóm nhỏ (mỗi nhóm `group_size` = 3 biến).
      + Trong mỗi nhóm nhỏ: dùng Pairwise để chỉ chọn tối đa 1 biến.
      + Tạo 1 biến "Chỉ huy" (cmd_var) đại diện cho nhóm đó:
        Nếu có 1 biến trong nhóm = True thì cmd_var = True.
      + Gom tất cả các biến Chỉ huy lại và lặp lại quá trình phân tầng cho tới khi số biến <= 3.
    - Số biến phụ: ~ k / 2
    - Số mệnh đề: ~ 3.5 * k  --> O(k)
    """
    clauses: List[List[int]] = []
    current = list(lits)

    while len(current) > group_size:
        next_level: List[int] = []
        # Cắt danh sách `current` thành từng nhóm có kích thước `group_size`
        for idx in range(0, len(current), group_size):
            grp = current[idx : idx + group_size]
            if len(grp) == 1:
                next_level.append(grp[0])
                continue

            # Tạo biến chỉ huy cho nhóm này
            cmd_var = vpool.id()
            next_level.append(cmd_var)

            # 1) Trong cùng nhóm: áp dụng Pairwise và liên kết với biến chỉ huy
            for i in range(len(grp)):
                for j in range(i + 1, len(grp)):
                    clauses.append([-grp[i], -grp[j]])
                # Nếu grp[i] = True thì cmd_var phải = True
                clauses.append([-grp[i], cmd_var])

            # 2) Nếu cmd_var = True thì ít nhất 1 phần tử trong nhóm phải = True
            clauses.append([-cmd_var] + grp)

        current = next_level

    # Tầng trên cùng còn ít phần tử (<= group_size): dùng Pairwise
    for i in range(len(current)):
        for j in range(i + 1, len(current)):
            clauses.append([-current[i], -current[j]])

    return clauses


def encode_amo_product(lits: List[int], vpool: IDPool) -> List[List[int]]:
    """
    5. Mã hóa Product 2 chiều (Chen 2010):
    - Ý tưởng: Xếp k biến vào một bảng lưới 2 chiều kích thước p hàng x q cột (với p, q ~ sqrt(k)).
      + Tạo p biến hàng u_0..u_{p-1} và q biến cột v_0..v_{q-1}.
      + Nếu ô ở (hàng r, cột c) bằng True thì biến hàng u_r = True và biến cột v_c = True.
      + Chỉ cần ép: có tối đa 1 hàng được chọn (AMO trên u) và tối đa 1 cột được chọn (AMO trên v).
    - Số biến phụ: 2 * sqrt(k)
    - Số mệnh đề: 2k + k  --> O(k)
    """
    n = len(lits)
    if n <= 1:
        return []

    p = math.ceil(math.sqrt(n))  # Số hàng
    q = math.ceil(n / p)         # Số cột

    u_vars = [vpool.id() for _ in range(p)]  # Biến đại diện cho hàng
    v_vars = [vpool.id() for _ in range(q)]  # Biến đại diện cho cột
    clauses: List[List[int]] = []

    # Nhiều nhất 1 hàng được chọn (Pairwise trên p biến hàng)
    clauses.extend(encode_amo_pairwise(u_vars))
    # Nhiều nhất 1 cột được chọn (Pairwise trên q biến cột)
    clauses.extend(encode_amo_pairwise(v_vars))

    # Liên kết từng biến vào tọa độ (hàng r, cột c) của nó
    for idx, lit in enumerate(lits):
        r = idx // q
        c = idx % q
        clauses.append([-lit, u_vars[r]])  # lit => chọn hàng r
        clauses.append([-lit, v_vars[c]])  # lit => chọn cột c

    return clauses


# ==============================================================================
# PHẦN 2: HÀM XÂY DỰNG MÔ HÌNH CNF CHO ASS-S-B (BÀI TOÁN BCP VỚI k MÀU)
# ==============================================================================

def build_ass_s_b_cnf(
    graph: BCPGraph, k: int, amo_type: str = "seqcounter"
) -> Tuple[CNF, Dict[Tuple[int, int], int], IDPool]:
    """
    Xây dựng công thức SAT (dạng CNF) cho mô hình ASS-S-B với tối đa `k` màu (màu 1..k).

    Tham số:
        - graph: Đồ thị BCPGraph (các đỉnh đánh số 0 .. n-1).
        - k: Số màu tối đa được phép dùng (nhãn màu từ 1 đến k).
        - amo_type: Loại mã hóa AMO ("pairwise", "seqcounter", "binary", "commander", "product",
                    hoặc các kiểu khác trong PySAT như "totalizer", "ladder", "cardnetwrk").

    Trả về:
        - cnf: Đối tượng CNF chứa toàn bộ các mệnh đề.
        - x: Từ điển ánh xạ (đỉnh v, màu i) -> ID biến nguyên dương trong SAT.
        - vpool: Bộ quản lý cấp phát ID biến.
    """
    cnf = CNF()
    vpool = IDPool()
    x: Dict[Tuple[int, int], int] = {}
    amo_key = (amo_type or "seqcounter").lower()

    # --------------------------------------------------------------------------
    # BƯỚC 1: Tạo biến x_{v, i} và ràng buộc chọn màu cho từng đỉnh v
    # --------------------------------------------------------------------------
    for v in range(graph.n_vertices):
        vertex_color_lits: List[int] = []
        for i in range(1, k + 1):
            var_id = vpool.id(f"x_{v}_{i}")
            x[(v, i)] = var_id
            vertex_color_lits.append(var_id)

        # 1.1. Ràng buộc ALO - At-Least-One (Công thức 8a):
        # Đỉnh v phải nhận ÍT NHẤT 1 màu trong {1, 2, ..., k}
        # Mệnh đề: (x_{v,1} OR x_{v,2} OR ... OR x_{v,k})
        cnf.append(vertex_color_lits)

        # 1.2. Ràng buộc AMO - At-Most-One (Công thức 9a-9d hoặc biến thể):
        # Đỉnh v nhận NHIỀU NHẤT 1 màu trong {1, 2, ..., k}
        if amo_key != "none" and k > 1:
            if amo_key == "pairwise":
                cnf.extend(encode_amo_pairwise(vertex_color_lits))
            elif amo_key == "seqcounter":
                cnf.extend(encode_amo_seqcounter(vertex_color_lits, vpool))
            elif amo_key in ("binary", "bitwise"):
                cnf.extend(encode_amo_binary(vertex_color_lits, vpool))
            elif amo_key == "commander":
                cnf.extend(encode_amo_commander(vertex_color_lits, vpool))
            elif amo_key == "product":
                cnf.extend(encode_amo_product(vertex_color_lits, vpool))
            else:
                # Hỗ trợ thêm các bộ mã hóa khác trong PySAT (ladder, totalizer...)
                enc = PYSAT_AMO_MAP.get(amo_key, EncType.seqcounter)
                amo_clauses = CardEnc.atmost(
                    lits=vertex_color_lits, bound=1, vpool=vpool, encoding=enc
                )
                cnf.extend(amo_clauses.clauses)

    # --------------------------------------------------------------------------
    # BƯỚC 2: Ràng buộc khoảng cách màu trên các cạnh (Công thức 11)
    # Với mỗi cạnh e = (u, v) có trọng số d_e:
    # Nếu hai màu i, j có khoảng cách |i - j| < d_e thì u không được tô màu i
    # cùng lúc với v tô màu j:  (~x_{u,i} OR ~x_{v,j})
    # --------------------------------------------------------------------------
    for u, v, d_e in graph.edges:
        for i in range(1, k + 1):
            # Các màu j bị cấm ở đỉnh v nếu đỉnh u nhận màu i là:
            # i - d_e + 1 <= j <= i + d_e - 1  (nhưng vẫn phải nằm trong đoạn [1, k])
            j_min = max(1, i - d_e + 1)
            j_max = min(k, i + d_e - 1)
            for j in range(j_min, j_max + 1):
                cnf.append([-x[(u, i)], -x[(v, j)]])

    return cnf, x, vpool
