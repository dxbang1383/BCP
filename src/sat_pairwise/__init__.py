"""
[Thành viên 1] Package giải bài toán Tô màu Băng thông bằng mô hình Assignment-based SAT (ASS-S-B).
"""

from .ass_encoding import (
    build_assignment_sat_formula,
    convert_number_to_binary_digits,
    encode_at_least_one,
    encode_at_most_one_binary,
    encode_at_most_one_commander,
    encode_at_most_one_constraint,
    encode_at_most_one_pairwise,
    encode_at_most_one_product,
    encode_at_most_one_sequential_counter,
)
from .ass_solver import (
    AssignmentBasedSatSolver,
    decode_vertex_colors_from_sat_model,
)

__all__ = [
    "encode_at_least_one",
    "encode_at_most_one_pairwise",
    "encode_at_most_one_sequential_counter",
    "convert_number_to_binary_digits",
    "encode_at_most_one_binary",
    "encode_at_most_one_commander",
    "encode_at_most_one_product",
    "encode_at_most_one_constraint",
    "build_assignment_sat_formula",
    "decode_vertex_colors_from_sat_model",
    "AssignmentBasedSatSolver",
]
