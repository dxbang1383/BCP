# Hướng dẫn chạy Thực nghiệm Tầng 2 (SAT 5 cấu hình — 1800s / 3600s)

Script: `scripts/run_stage2_1800s.py`  
Phần cứng máy phụ tham chiếu: `EDITH` — ASUS ROG Strix G531GT (`Intel Core i5-9300H @ 2.40 GHz, 4C/8T, 16 GB RAM, Windows 11 64-bit`).

## 5 cấu hình SAT trong `--group sat` (165 lượt / 33 đồ thị GEOM)
1. `POP-S-B` | `CaDiCaL` | `incremental` *(Order Encoding 4-CNF — Quán quân Tầng 1)*
2. `POP-S-B` | `CaDiCaL` | `multi-shot` *(Order Encoding 4-CNF — đối sánh cơ chế Faber et al. SAT 2024)*
3. `POPH-S-B` | `CaDiCaL` | `incremental` *(Hybrid Order Encoding 3-CNF)*
4. `POPH-S-B` | `CaDiCaL` | `multi-shot` *(Hybrid Order Encoding 3-CNF — hoàn thiện bảng 2×2)*
5. `ASS-S-B` | `CaDiCaL` | `incremental` | `commander` *(Đại diện mạnh nhất nhánh Pairwise/AMO)*

> **100% mã nguồn mở (`PySAT` + `NetworkX`) — không cần cài bản quyền Gurobi hay IBM CPLEX.**

---

## Bước 1: Clone repo & cài môi trường trên máy phụ
```powershell
git clone https://github.com/dxbang1383/BCP.git
cd BCP
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install python-sat networkx
```

## Bước 2: Kiểm tra trước khi chạy + tắt chế độ Sleep
```powershell
python scripts/run_stage2_1800s.py --group sat --preflight
python scripts/run_stage2_1800s.py --group sat --dry-run
```
- Đảm bảo hiện `[OK] Dataset` và `[OK] PySAT (cadical153): ready`.
- Vào **Settings → System → Power & battery → Screen and sleep** → đặt **When plugged in, put my device to sleep after = Never**, cắm sạc nguồn.

## Bước 3: Chạy thực nghiệm (chọn 1800s hoặc 3600s)

- **Mốc 1800s (~10.5 – 15 giờ):**
  ```powershell
  python -u scripts/run_stage2_1800s.py --group sat --timeout 1800
  ```
  Kết quả tự động lưu vào `results/raw_logs_1800s/benchmark_stage2_1800s.csv` và log tại `results/raw_logs_1800s/benchmark_stage2_1800s.log`.

- **Mốc 3600s (~20 – 28 giờ, khớp đúng 1 giờ bài báo gốc SAT 2024):**
  ```powershell
  python -u scripts/run_stage2_1800s.py --group sat --timeout 3600 --out results/raw_logs_3600s/benchmark_stage2_sat_3600s.csv
  ```
  Kết quả tự động lưu vào `results/raw_logs_3600s/benchmark_stage2_sat_3600s.csv` và log tại `results/raw_logs_3600s/benchmark_stage2_sat_3600s.log`.

### Tính năng tự động Resume
- Script lưu file CSV sau **mỗi đồ thị** hoàn thành.
- Nếu cần dừng giữa chừng, nhấn `Ctrl+C`. Lần sau chỉ cần chạy lại **đúng câu lệnh cũ**, script sẽ tự động bỏ qua các lượt đã xong và chạy tiếp.

## Bước 4: Đẩy kết quả về GitHub sau khi xong
```powershell
git add results/
git commit -m "Add Stage 2 SAT benchmark results on i5-9300H"
git push origin main
```
