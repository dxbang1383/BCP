# Bandwidth Coloring Problem (BCP) — SAT Encodings & Exact Baselines

Dự án Bài tập lớn số 2 môn **Các Vấn Đề Hiện Đại trong Khoa Học Máy Tính (HK I 2026–2027)** — **Đề tài số 4: Bandwidth Coloring Problem (BCP)** trên bộ dữ liệu chuẩn **33 đồ thị hình học (`GEOM`)**.

- **Bài báo gốc (Reference Paper)**: Daniel Faber, Adalat Jabrayilov, and Petra Mutzel, *"SAT Encoding of Partial Ordering Models for Graph Coloring Problems"*, SAT 2024 ([PDF](docs/1%20-%204%20-%20Graph%20Coloring%20Problems%20and%20Bandwidth%20Coloring%20Problem.pdf)).
- **Báo cáo khoa học (Elsevier `cas-sc`)**:
  - Bản tiếng Anh: [report/main.pdf](report/main.pdf) ([main.tex](report/main.tex))
  - Bản tiếng Việt: [report/main_vi.pdf](report/main_vi.pdf) ([main_vi.tex](report/main_vi.tex))


---

## 1. Cấu trúc thư mục

```text
BCP/
├── data/
│   └── GEOM/                        # 33 đồ thị chuẩn DIMACS GEOM (GEOM20..GEOM120b)
├── docs/                            # Bài báo gốc SAT 2024, yêu cầu BTL và mẫu báo cáo Elsevier
├── src/
│   ├── common/                      # Đọc dữ liệu GEOM, cận trên Greedy DSatur H(G), validator, BaseSolver
│   ├── sat_pairwise/                # ASS-S-B + 5 bộ mã hóa AMO (Pairwise, SeqCounter, Binary, Commander, Product)
│   ├── sat_order/                   # POP-S-B & POPH-S-B (Partial-Ordering / Order Encoding)
│   └── exact_baselines/             # ILP (Gurobi, CPLEX MIP) & CP (OR-Tools CP-SAT, CPLEX CP)
├── scripts/
│   ├── run_benchmark.py             # Script kiểm tra dataset và chạy thực nghiệm tự động (--task / --method)
│   └── plot_cnsplots.py             # Vẽ biểu đồ chuẩn khoa học bằng cnsplots
├── results/
│   ├── raw_logs/                    # Kết quả CSV 120s (benchmark_ass.csv, benchmark_pop.csv, benchmark_baselines.csv)
│   └── figures/                     # Biểu đồ xuất từ cnsplots (PDF, SVG, PNG)
├── report/                          # Báo cáo LaTeX chuẩn Elsevier (cas-sc.cls) & PDF biên dịch
└── requirements.txt                 # Danh sách thư viện Python
```

---

## 2. Cài đặt môi trường

Yêu cầu **Python 3.10+** (khuyến nghị tạo virtual environment trong thư mục dự án):

```bash
git clone https://github.com/dxbang1383/BCP.git
cd BCP

# Tạo và kích hoạt môi trường ảo
python3 -m venv .venv
source .venv/bin/activate          # Linux / macOS
# .venv\Scripts\activate           # Windows (PowerShell / CMD)

# Cài đặt đầy đủ thư viện
pip install --upgrade pip
pip install -r requirements.txt
```

### Giấy phép phần mềm thương mại (Academic License)

Các thực nghiệm đối sánh ILP và CP sử dụng hai bộ giải thương mại dưới **Giấy phép Học thuật (Academic License)** chính thức dành cho nghiên cứu và học tập đại học (không bị giới hạn số biến và số ràng buộc như bản Community Edition):

- **Gurobi Optimizer (`gurobipy`)**: Yêu cầu file bản quyền `gurobi.lic` (đăng ký Academic License tại [gurobi.com](https://www.gurobi.com/academia/academic-program-and-licenses/)).
- **IBM ILOG CPLEX Optimization Studio (`cplex` & `docplex`)**: Sử dụng bản **IBM Academic Initiative** cho cả **CPLEX MIP** và **CPLEX CP Optimizer** (cần `cpoptimizer` trong `PATH` hoặc cài đặt gói CPLEX Optimization Studio đầy đủ).
- **SAT & OR-Tools**: `python-sat` (`CaDiCaL 1.5.3`), `ortools` (`CP-SAT`), và `cnsplots` là mã nguồn mở, không cần license thương mại.

---

## 3. Hướng dẫn chạy thực nghiệm & vẽ biểu đồ

### 3.1. Kiểm tra bộ dữ liệu 33 đồ thị `GEOM` và cận trên Greedy $H(G)$

```bash
python scripts/run_benchmark.py --check-dataset
```

### 3.2. Chạy trọn bộ benchmark theo nhóm nhiệm vụ (`--task`)

Script tự động phân tách kết quả ra 3 file CSV chuẩn trong `results/raw_logs/` (`benchmark_ass.csv`, `benchmark_pop.csv`, `benchmark_baselines.csv`):

```bash
# 1. Nhánh ASS-S-B (5 biến thể AMO × 2 chế độ multi-shot & incremental = 10 cấu hình)
python scripts/run_benchmark.py --task ass --timeout 120

# 2. Nhánh Order Encoding POP-S-B & POPH-S-B (2 mô hình × 2 chế độ = 4 cấu hình)
python scripts/run_benchmark.py --task pop --timeout 120

# 3. Nhánh đối sánh ILP (Gurobi, CPLEX MIP) & CP (OR-Tools CP-SAT, CPLEX CP) (= 8 cấu hình)
python scripts/run_benchmark.py --task baselines --timeout 120

# Hoặc chạy toàn bộ 22 cấu hình × 33 instances = 726 lượt chạy
python scripts/run_benchmark.py --task all --timeout 120
```

### 3.3. Chạy thử nghiệm đơn lẻ theo phương pháp (`--method`)

```bash
# Chạy Order Encoding (POP-S-B) chế độ Incremental SAT trên 5 instances đầu
python scripts/run_benchmark.py --method POP-S-B --mode incremental --timeout 120 --limit 5

# Chạy ASS-S-B (Commander AMO, Incremental SAT) trên 1 instance cụ thể
python scripts/run_benchmark.py --method ASS-S-B --mode incremental --amo commander --instance data/GEOM/GEOM60a.col --timeout 120

# Chạy riêng OR-Tools CP-SAT với 8 workers
python scripts/run_benchmark.py --method CP-SAT --workers 8 --timeout 120
```

### 3.4. Vẽ biểu đồ kết quả bằng `cnsplots`

```bash
python scripts/plot_cnsplots.py
```

Các biểu đồ (`cactus_plot`, `encoding_scaling`, `runtime_comparison` ở định dạng `.pdf`, `.svg`, `.png`) sẽ được lưu vào `results/figures/`.

---

## 4. Cấu hình phần cứng & Tóm tắt kết quả thực nghiệm (Timeout 120s)

- **Phần cứng benchmark**: AMD Ryzen 7 7735HS @ 3.20 GHz, 16 GB RAM, 64-bit Windows 11.
- **Thiết lập thực nghiệm**: 33 đồ thị `GEOM` × 22 cấu hình = **726 lượt chạy**, giới hạn thời gian cứng **120 giây/instance**; SAT chạy đơn luồng với `CaDiCaL 1.5.3` (PySAT); `OR-Tools CP-SAT` dùng 8 workers; `Gurobi` và `IBM ILOG CPLEX` chạy dưới Academic License.

| Nhóm phương pháp | Mô hình / Cấu hình | Backend | Tối ưu (`Opt`) | Đạt UB chuẩn (`Match UB`) | Thời gian TB (s) | Trung vị (s) | Mean UB |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **SAT (Order)** | **`POP-S-B` (Incremental)** | `CaDiCaL 1.5.3` | **30 / 33** | **33 / 33** | **20.51** | **0.28** | **47.45** |
| SAT (Order) | `POP-S-B` (Multi-shot) | `CaDiCaL 1.5.3` | 29 / 33 | 31 / 33 | 22.65 | — | 47.52 |
| SAT (Order) | `POPH-S-B` (Multi-shot) | `CaDiCaL 1.5.3` | 28 / 33 | 32 / 33 | 23.94 | — | 47.48 |
| SAT (Order) | `POPH-S-B` (Incremental) | `CaDiCaL 1.5.3` | 27 / 33 | 30 / 33 | 23.53 | — | 47.55 |
| **CP** | Direct Integer Model | `OR-Tools CP-SAT` | **25 / 33** | 26 / 33 | **37.33** | **1.53** | 47.91 |
| CP | Direct Integer Model | `CPLEX CP` | 21 / 33 | 27 / 33 | 47.51 | 16.05 | 47.73 |
| **SAT (Assign)** | `ASS-S-B` (Commander, Inc) | `CaDiCaL 1.5.3` | 21 / 33 | 25 / 33 | 47.65 | 17.64 | 47.97 |
| **ILP** | `ASS-I-B` | `Gurobi` | 18 / 33 | 18 / 33 | 65.94 | 94.93 | 55.21 |
| ILP | `POP-I-B` | `Gurobi` | 12 / 33 | 17 / 33 | 81.55 | 120.05 | 52.91 |
| ILP | `POPH-I-B` | `Gurobi` | 11 / 33 | 17 / 33 | 84.03 | 120.08 | 53.09 |
| ILP | `ASS-I-B` | `CPLEX MIP` | 11 / 33 | 11 / 33 | 82.65 | 120.06 | 60.88 |
| ILP | `POPH-I-B` | `CPLEX MIP` | 11 / 33 | 13 / 33 | 85.08 | 120.05 | 57.55 |
| ILP | `POP-I-B` | `CPLEX MIP` | 9 / 33 | 13 / 33 | 88.89 | 120.04 | 57.61 |

**Điểm nổi bật:**
- **`POP-S-B (Incremental)`** vượt trội toàn diện: giải tối ưu **30/33** đồ thị trong 120s, đạt **33/33 Match UB** (tìm được $UB = 84$ trên `GEOM120b`, tốt hơn cận trên 85 của Table 5 bài báo gốc), nhanh gấp **31.8×–84.1×** so với `ASS-S-B` trên 21 đồ thị chung và giảm số mệnh đề trung bình **8.6×–13.0×**.
- **Incremental SAT** giảm thời gian mã hóa CNF **18.7×–25.8×** và tăng tốc tổng thời gian giải **1.47×–1.96×** so với Multi-shot SAT nhờ giữ lại learned clauses và trọng số VSIDS.
- Trong nhóm **`ASS-S-B`**, các mã hóa AMO tuyến tính (`commander`, `product`, `seqcounter`) giảm tới **33.8%** số mệnh đề so với `pairwise`, trong đó `ASS-S-B (commander, incremental)` dẫn đầu nhóm (6.288s trên Common 21, nhanh gấp 2.65× `pairwise`).

---

## 5. Phân công nhóm (3 thành viên)

| Thành viên | Phụ trách chính (Code & Thực nghiệm) | Phụ trách Báo cáo LaTeX (`cas-sc`) |
| :--- | :--- | :--- |
| **Do Xuan Bang** | Cài đặt nhánh Order Encoding (`src/sat_order/`: `POP-S-B`, `POPH-S-B`, Multi-shot & Incremental SAT bằng unit-clause $\neg y_{v,k}$); tổng hợp và hiệu chỉnh biểu đồ | Mục 3.2 (`POP-S-B`, `POPH-S-B`), Mục 3.3 (Multi-shot vs. Incremental SAT), Mục 5.3 (phân tích Order Encoding), tích hợp và hoàn thiện báo cáo Elsevier (`main.tex`, `main_vi.tex`) |
| **To Duc Anh** | Cài đặt các mô hình đối sánh chính xác (`src/exact_baselines/`: ILP `ASS-I-B`, `POP-I-B`, `POPH-I-B` trên Gurobi & CPLEX MIP; CP trên OR-Tools CP-SAT & CPLEX CP); xây dựng pipeline trực quan hóa `scripts/plot_cnsplots.py` | Mục 4 (mô hình ILP & CP), Mục 5.4 (đối sánh SAT vs. ILP/CP & biểu đồ `cnsplots`), bảng tổng hợp thực nghiệm |
| **Tran Duc Dien** | Xây dựng khung dùng chung (`src/common/`: đọc 33 đồ thị GEOM, DSatur Greedy $H(G)$, bộ kiểm định nghiệm `validator.py`, `BaseSolver`); cài đặt nhánh `ASS-S-B` (`src/sat_pairwise/`) với 5 biến thể AMO (Multi-shot & Incremental); xây dựng `scripts/run_benchmark.py` và thực thi toàn bộ benchmark 120s | Abstract, Mục 1 (Introduction), Mục 2 (Preliminaries & Problem Definition), Mục 3.1 (`ASS-S-B` & 5 biến thể AMO), Mục 5.1–5.2 (Experimental Setup & đánh giá `ASS-S-B`) |
