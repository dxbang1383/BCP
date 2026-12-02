# SAT Encodings for the Bandwidth Coloring Problem (BCP)

Course project (Assignment 2 — *Modern Topics in Computer Science*, Fall 2026–2027, VNU-UET) evaluating SAT encodings, solving strategies, and exact ILP/CP baselines for the **Bandwidth Coloring Problem (BCP)** across all **33 DIMACS `GEOM` benchmark instances**, reproducing and extending Faber, Jabrayilov, and Mutzel (SAT 2024).

- **Reference Paper:** D. Faber, A. Jabrayilov, and P. Mutzel, *"SAT Encoding of Partial Ordering Models for Graph Coloring Problems"*, SAT 2024 ([PDF](docs/1%20-%204%20-%20Graph%20Coloring%20Problems%20and%20Bandwidth%20Coloring%20Problem.pdf)).
- **Reports (Elsevier `cas-sc`):** English ([report/main.pdf](report/main.pdf) | [main.tex](report/main.tex)) & Vietnamese ([report/main_vi.pdf](report/main_vi.pdf) | [main_vi.tex](report/main_vi.tex)).

---

## Repository Structure

```text
BCP/
├── data/GEOM/                    # 33 DIMACS GEOM instances (GEOM20..GEOM120b)
├── docs/                         # Reference paper, assignment requirements, report template
├── src/
│   ├── common/                   # Graph loader, DSatur H(G), lower bound L(G), solution validator
│   ├── sat_pairwise/             # ASS-S-B with 5 explicit AMO encodings (Multi-shot & Incremental)
│   ├── sat_order/                # POP-S-B & POPH-S-B order encodings (Multi-shot & Incremental)
│   └── exact_baselines/          # ILP (Gurobi, CPLEX MIP) & CP (OR-Tools CP-SAT, CPLEX CP)
├── scripts/
│   ├── run_benchmark.py          # Automated benchmark runner with hard wall-clock timeouts
│   └── plot_cnsplots.py          # Publication-quality plots via cnsplots
├── results/
│   ├── raw_logs/                 # 726 benchmark runs (benchmark_ass/pop/baselines.csv)
│   └── figures/                  # Generated figures (.pdf, .png, .svg)
└── report/                       # Elsevier LaTeX source (main.tex, main_vi.tex, references.bib)
```

---

## Setup & Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

> **Commercial Solvers:** `gurobipy`, `cplex`, and `docplex` require valid licenses to run full-scale `GEOM` ILP/CP baselines. All Gurobi and IBM ILOG CPLEX experiments in this repository were executed under official **Academic Licenses**.

### 2. Verify Dataset & Greedy Bounds

```bash
python scripts/run_benchmark.py --check-dataset
```

### 3. Run Benchmarks

```bash
# Run by task group (outputs split into results/raw_logs/benchmark_*.csv)
python scripts/run_benchmark.py --task ass --timeout 120
python scripts/run_benchmark.py --task pop --timeout 120
python scripts/run_benchmark.py --task baselines --timeout 120

# Or run a single configuration on the first 5 instances
python scripts/run_benchmark.py --method POP-S-B --mode incremental --timeout 120 --limit 5
python scripts/run_benchmark.py --method ASS-S-B --mode incremental --amo commander --timeout 120 --limit 5
```

### 4. Generate Figures (`cnsplots`)

```bash
python scripts/plot_cnsplots.py
```

---

## Key Experimental Results (33 `GEOM` Instances, 120s Timeout)

**Hardware:** AMD Ryzen 7 7735HS (3.20 GHz), 16.0 GB RAM (6400 MT/s), 64-bit Windows 11.  
**Solvers:** `CaDiCaL 1.5.3` (via PySAT, single-threaded), `OR-Tools CP-SAT` (8 workers), `Gurobi` & `IBM ILOG CPLEX` (MIP & CP, Academic Licenses).

| Paradigm | Configuration | Proven Opt | Match UB | Mean Clauses | Mean Time (s) | Median (s) | Mean UB |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **SAT (Order)** | **`POP-S-B` (Incremental)** | **30 / 33** | **33 / 33** | **50,612** | **20.51** | **0.28** | **47.45** |
| SAT (Order) | `POP-S-B` (Multi-shot) | 29 / 33 | 31 / 33 | 50,042 | 22.65 | 0.57 | 47.52 |
| SAT (Hybrid) | `POPH-S-B` (Multi-shot) | 28 / 33 | 32 / 33 | 110,708 | 23.94 | 1.29 | 47.48 |
| SAT (Hybrid) | `POPH-S-B` (Incremental) | 27 / 33 | 30 / 33 | 111,988 | 23.53 | 0.52 | 47.55 |
| **CP** | `OR-Tools CP-SAT` (8 workers) | 25 / 33 | 26 / 33 | — | 37.33 | 1.53 | 47.91 |
| CP | `IBM CPLEX CP Optimizer` | 21 / 33 | 27 / 33 | — | 47.51 | 16.05 | 47.73 |
| **SAT (Assign)** | `ASS-S-B` (Commander, Inc) | 21 / 33 | 25 / 33 | 436,566 | 47.65 | 17.64 | 47.97 |
| **ILP** | `Gurobi` (`ASS-I-B`) | 18 / 33 | 18 / 33 | — | 65.94 | 94.93 | 55.21 |
| ILP | `IBM CPLEX MIP` (`ASS-I-B`) | 11 / 33 | 11 / 33 | — | 82.65 | 120.06 | 60.88 |

**Highlights:**
- **`POP-S-B (Incremental)`** cuts mean clause counts by **8.6×–13.0×** vs. `ASS-S-B`, runs **31.8×–84.1× faster** on the 21 commonly solved graphs, and achieves **33/33 Match UB** (including `UB = 84` on `GEOM120b`, tightening the Table 5 upper bound of 85 within the open interval `[83, 85]`).
- **Incremental SAT** reduces Python CNF encoding overhead by **18.7×–25.8×** and accelerates total solving time by **1.47×–1.96×** via learned-clause and VSIDS preservation.

![Cactus Plot](results/figures/cactus_plot.png)

---

## Team Members & Responsibilities

| Member | Role | Main Responsibilities |
| :--- | :--- | :--- |
| **Tran Duc Dien** | Member 1 *(Team Leader)* | Project coordination, repository framework & `src/common/` (`graph_loader`, DSatur $H(G)$, validator), `ASS-S-B` with 5 explicit AMO encodings (`src/sat_pairwise/`), benchmark runner (`scripts/run_benchmark.py`) & full 726-run 120s execution. |
| **Do Xuan Bang** | Member 2 | Partial-ordering SAT encodings `POP-S-B` & `POPH-S-B` (`src/sat_order/`), Multi-shot & Incremental SAT descending search controllers, figure refinement, and presentation slide deck (25 slides). |
| **To Duc Anh** | Member 3 | Exact ILP (`ASS-I-B`, `POP-I-B`, `POPH-I-B` on Gurobi & CPLEX MIP) and CP (`OR-Tools CP-SAT`, `CPLEX CP`) baselines (`src/exact_baselines/`), and `cnsplots` visualization pipeline (`scripts/plot_cnsplots.py`). |

---

## Referenced Sources & Licenses

- **DSatur Heuristic & Graph Convention:** `greedy_dsatur_bcp` in `src/common/bounds.py` and self-loop omission in `src/common/graph_loader.py` are adapted from the official `popsatgcpbcp` repository of Faber et al. (SAT 2024) to match reference $H(G)$ bounds.
- **Dataset:** 33 `GEOM` graphs from Michael Trick's DIMACS Graph Coloring Benchmark (`COLOR04`).
- **Libraries:** `PySAT` (`CaDiCaL 1.5.3`), `Google OR-Tools` (Apache 2.0), `cnsplots`, `Gurobi Optimizer` (Academic License), and `IBM ILOG CPLEX Optimization Studio` (IBM Academic Initiative License).
