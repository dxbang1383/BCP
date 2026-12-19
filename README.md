# SAT Encodings for the Bandwidth Coloring Problem (BCP)

Course project (Assignment 2 — *Modern Topics in Computer Science*, Fall 2026–2027, VNU-UET) evaluating SAT encodings, solving strategies, and exact ILP/CP baselines for the **Bandwidth Coloring Problem (BCP)** across all **33 DIMACS `GEOM` benchmark instances**, reproducing and extending Faber, Jabrayilov, and Mutzel (SAT 2024).

- **Reference Paper:** D. Faber, A. Jabrayilov, and P. Mutzel, *"SAT Encoding of Partial Ordering Models for Graph Coloring Problems"*, SAT 2024 ([PDF](docs/1%20-%204%20-%20Graph%20Coloring%20Problems%20and%20Bandwidth%20Coloring%20Problem.pdf)).
- **Reports (Elsevier `cas-sc`):** English ([report/main.pdf](report/main.pdf) | [main.tex](report/main.tex)).

---

## Repository Structure

```text
BCP/
├── data/GEOM/                    # 33 DIMACS GEOM instances (GEOM20..GEOM120b)
├── src/
│   ├── common/                   # Graph loader, DSatur H(G), lower bound L(G), solution validator
│   ├── sat_pairwise/             # ASS-S-B with 5 explicit AMO encodings (Multi-shot & Incremental)
│   ├── sat_order/                # POP-S-B & POPH-S-B order encodings (Multi-shot & Incremental)
│   └── exact_baselines/          # ILP (Gurobi, CPLEX MIP) & CP (OR-Tools CP-SAT, CPLEX CP)
├── scripts/
│   ├── run_benchmark.py          # Stage 1 (120s) automated benchmark runner
│   ├── run_stage2_1800s.py       # Stage 2 (1800s/3600s) resumable SAT runner
│   ├── plot_cnsplots.py          # Stage 1 publication-quality plots via cnsplots
│   └── plot_stage2_3600s.py      # Stage 2 (3600s) scalability plots
├── results/
│   ├── raw_logs/                 # Stage 1: 726 benchmark runs @ 120s (22 configs)
│   ├── raw_logs_3600s/           # Stage 2: 165 SAT runs @ 3600s (5 configs)
│   ├── stage2_3600s_summary.md   # Stage 2 summary tables & takeaways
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
python scripts/plot_stage2_3600s.py
```

---

## Key Experimental Results (Two-Stage Protocol, 891 Total Runs)

### Stage 1: Cross-Paradigm & Ablation Benchmark (22 Configs, 120s Timeout)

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

### Stage 2: Extended SAT Scalability Study (5 Configs, 3600s Timeout)

**Hardware:** Intel Core i5-9300H (2.40 GHz, 4C/8T), 16.0 GB RAM, 64-bit Windows 11 (`results/raw_logs_3600s/benchmark_stage2_sat_3600s.csv`).

| Configuration (`CaDiCaL 1.5.3`) | Proven Opt | Match UB | Median (s) | Mean (s) | Total Time | `GEOM120b` UB |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`POP-S-B` (Incremental, 4-CNF)** | **32 / 33** | **33 / 33** | **0.88** | **149.70** | **1.37 h** | **83** *(matches Lit. LB)* |
| `POP-S-B` (Multi-shot, 4-CNF) | **32 / 33** | **33 / 33** | 1.32 | 168.42 | 1.54 h | **83** *(matches Lit. LB)* |
| `POPH-S-B` (Incremental, 3-CNF) | **32 / 33** | **33 / 33** | 1.22 | 186.11 | 1.71 h | **83** *(matches Lit. LB)* |
| `POPH-S-B` (Multi-shot, 3-CNF) | **32 / 33** | **33 / 33** | 2.96 | 188.62 | 1.73 h | 84 |
| `ASS-S-B` Commander (Incremental) | 23 / 33 | 29 / 33 | 30.90 | 1,200.46 | 11.00 h | 85 |

- Matches Faber et al. (SAT 2024)'s **32/33** proven optima at the 1-hour limit on consumer hardware, while tightening the sole open instance **`GEOM120b`** from `UB = 85` down to a validated **`UB = 83`** (matching the literature lower bound).

![Stage 2 3600s Cactus Plot](results/figures/stage2_cactus_3600s.png)

---

## Team Members & Responsibilities

| Member | Role | Main Responsibilities |
| :--- | :--- | :--- |
| **Tran Duc Dien** | Member 1 *(Team Leader)* | Project coordination, repository framework & `src/common/` (`graph_loader`, DSatur $H(G)$, validator), `ASS-S-B` with 5 explicit AMO encodings (`src/sat_pairwise/`), benchmark runner (`scripts/run_benchmark.py`) & full 726-run 120s execution. |
| **Do Xuan Bang** | Member 2 | Partial-ordering SAT encodings `POP-S-B` & `POPH-S-B` (`src/sat_order/`), Multi-shot & Incremental SAT descending search controllers, Stage 2 (3600s, 165 runs) SAT scalability execution & plotting, figure refinement, and presentation slide deck (26 slides). |
| **To Duc Anh** | Member 3 | Exact ILP (`ASS-I-B`, `POP-I-B`, `POPH-I-B` on Gurobi & CPLEX MIP) and CP (`OR-Tools CP-SAT`, `CPLEX CP`) baselines (`src/exact_baselines/`), and `cnsplots` visualization pipeline (`scripts/plot_cnsplots.py`). |

---

## Referenced Sources & Licenses

- **DSatur Heuristic & Graph Convention:** `greedy_dsatur_bcp` in `src/common/bounds.py` and self-loop omission in `src/common/graph_loader.py` are adapted from the official `popsatgcpbcp` repository of Faber et al. (SAT 2024) to match reference $H(G)$ bounds.
- **Dataset:** 33 `GEOM` graphs from Michael Trick's DIMACS Graph Coloring Benchmark (`COLOR04`).
- **Libraries:** `PySAT` (`CaDiCaL 1.5.3`), `Google OR-Tools` (Apache 2.0), `cnsplots`, `Gurobi Optimizer` (Academic License), and `IBM ILOG CPLEX Optimization Studio` (IBM Academic Initiative License).
