# Stage 2 Extended Scalability Study (3600s Timeout, 5 SAT Configurations)

- **Benchmark:** All 33 DIMACS `GEOM` instances (`165` runs total, 0 errors, 0 anomalies).
- **Timeout:** `3600 s` (1 hour per instance — matching Faber, Jabrayilov, and Mutzel, SAT 2024).
- **Hardware:** Secondary machine (`EDITH`, ASUS ROG Strix G531GT) — `Intel Core i5-9300H @ 2.40 GHz (4 cores / 8 threads)`, `16 GB RAM`, `64-bit Windows 11`.
- **Raw Data:** `results/raw_logs_3600s/benchmark_stage2_sat_3600s.csv` & `.log` (kept separate from Stage 1 `120s` logs in `results/raw_logs/`).
- **Figures:**
  - `results/figures/stage2_cactus_3600s.{pdf,png,svg}`
  - `results/figures/stage2_hard6_comparison.{pdf,png,svg}`

---

## 1. Overall Summary across 33 GEOM Instances (3600s, CaDiCaL 1.5.3)

| Configuration | Optimal (`/33`) | Match Paper UB (`/33`) | Median Time (s) | Mean Time (s) | Total Time (h) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **`POP-S-B` (Incremental, 4-CNF)** | **32 / 33** | **33 / 33** | **0.88** | **149.70** | **1.37 h** |
| **`POP-S-B` (Multi-shot, 4-CNF)** | **32 / 33** | **33 / 33** | 1.32 | 168.42 | 1.54 h |
| **`POPH-S-B` (Incremental, 3-CNF)** | **32 / 33** | **33 / 33** | 1.22 | 186.11 | 1.71 h |
| **`POPH-S-B` (Multi-shot, 3-CNF)** | **32 / 33** | **33 / 33** | 2.96 | 188.62 | 1.73 h |
| **`ASS-S-B` Commander (Incremental)** | 23 / 33 | 29 / 33 | 30.90 | 1200.46 | 11.00 h |

---

## 2. Hardest 6 Instances (`GEOM100a` – `GEOM120b`) vs. Faber et al. (SAT 2024)

| Instance | Paper Table 5 (`3600s`) | `POP-S-B` (Inc) | `POP-S-B` (Multi) | `POPH-S-B` (Inc) | `POPH-S-B` (Multi) | `ASS-S-B` Cmd (Inc) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`GEOM100a`** | `66` (opt) | **`66` (244.2s)** | `66` (519.4s) | `66` (246.5s) | `66` (627.4s) | `67` (TO) |
| **`GEOM100b`** | `71` (opt) | **`71` (101.0s)** | `71` (160.4s) | `71` (154.2s) | `71` (192.6s) | `72` (TO) |
| **`GEOM110a`** | `69` (opt) | **`69` (194.8s)** | `69` (461.4s) | `69` (625.8s) | `69` (205.2s) | `71` (TO) |
| **`GEOM110b`** | `77` (opt) | `77` (483.8s) | **`77` (472.7s)** | `77` (903.5s) | `77` (793.5s) | `77` (TO) |
| **`GEOM120a`** | `82` (opt) | **`82` (216.5s)** | `82` (216.5s) | `82` (508.6s) | `82` (617.0s) | `83` (TO) |
| **`GEOM120b`** | `[83, 85]` (open) | **`83` (TO)** | **`83` (TO)** | **`83` (TO)** | `84` (TO) | `85` (TO) |

---

## 3. Key Scientific Takeaways for Report & Defense
1. **32/33 Proven Optimal on Consumer Laptop:** All four Order-encoding variants (`POP-S-B` & `POPH-S-B`, both Incremental and Multi-shot) match Faber et al. (SAT 2024)'s **32/33** optimality rate within 3600s, despite running on a mid-range 2019 laptop CPU (`i5-9300H`) rather than an `Intel Xeon Gold 6130` server.
2. **Tighter Upper Bound on Open Instance `GEOM120b` (`UB = 83`):** `POP-S-B (Inc)`, `POP-S-B (Multi)`, and `POPH-S-B (Inc)` all discover a valid 83-color bandwidth coloring — **improving upon Faber et al. (SAT 2024)'s reported `UB = 85` by 2 colors** and matching the known literature lower bound (`LB = 83`).
3. **Incremental Advantage Persists at 3600s:** `POP-S-B (Inc)` remains the fastest overall configuration (**0.88s median**, **1.37h total**, `2.1×` faster than `POP-S-B Multi` on `GEOM100a` and `2.4×` faster on `GEOM110a`).
4. **Order vs. Pairwise Gap Remains Fundamental:** Even with **30× more time** (`120s → 3600s`), `ASS-S-B Commander (Inc)` advances only from `22/33` to `23/33` (spending `11.00h` total — **8× slower** than `POP-S-B Inc`), confirming that eliminating the $\bar{d}$-factor from clause scaling is structurally decisive.
