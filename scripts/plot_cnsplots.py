#!/usr/bin/env python3
"""
[Thành viên 3] Visualization script using `cnsplots` (https://cnsplots.farid.one/latest/).
Generates publication-ready plots for the Elsevier LaTeX report:
1. Cactus / Survival Plot of solved GEOM instances over runtime (matching Figure 2 of Faber et al., SAT 2024).
2. Clause & Variable scaling comparison: ASS-S-B (Pairwise/SeqCounter) vs POP-S-B vs POPH-S-B.
3. Runtime comparison across Multi-shot SAT, Incremental SAT, ILP (Gurobi/CPLEX), and CP-SAT.
"""
# TODO [Thành viên 3]: Read merged CSV logs from `results/raw_logs/` and plot to `results/figures/` using cnsplots.

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = PROJECT_ROOT / "results" / "raw_logs"
DEFAULT_OUTPUT = PROJECT_ROOT / "results" / "figures"

REQUIRED_COLUMNS = {
    "instance", "method", "mode", "solver_backend", "amo_type",
    "solved_optimal", "total_time_sec",
}
NUMERIC_COLUMNS = [
    "n_vertices", "n_edges", "avg_weight", "n_vars", "n_clauses",
    "init_ub", "best_lb", "best_ub", "encode_time_sec",
    "solve_time_sec", "total_time_sec",
]
SAT_METHODS = {"ASS-S-B", "POP-S-B", "POPH-S-B"}
EXACT_METHODS = {"ASS-I-B", "POP-I-B", "POPH-I-B", "CP-SAT", "CPLEX-CP"}


def configure_plot_style(strict_cnsplots: bool = False) -> str:
    """Use cnsplots publication defaults; keep a Matplotlib fallback."""
    try:
        import cnsplots as cns
        cns.setup_matplotlib()
        return f"cnsplots {getattr(cns, '__version__', '')}".strip()
    except ImportError:
        if strict_cnsplots:
            raise RuntimeError(
                "cnsplots is required but is not installed. "
                "Run: pip install cnsplots"
            )
        print(
            "[warning] cnsplots not found; using Matplotlib defaults. "
            "Install project dependencies with: pip install -r requirements.txt",
            file=sys.stderr,
        )
        plt.rcParams.update({
            "font.size": 9,
            "axes.titlesize": 10,
            "axes.labelsize": 9,
            "legend.fontsize": 7,
            "xtick.labelsize": 8,
            "ytick.labelsize": 7,
            "figure.dpi": 144,
            "savefig.dpi": 300,
            "axes.spines.top": False,
            "axes.spines.right": False,
        })
        return "matplotlib fallback"


def parse_bool(value) -> bool:
    if pd.isna(value):
        return False
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    return str(value).strip().lower() in {
        "true", "1", "yes", "y", "optimal", "solved"
    }


def locate_csv_files(input_path: Path) -> list[Path]:
    if input_path.is_file():
        if input_path.suffix.lower() != ".csv":
            raise ValueError(f"Input file must be CSV: {input_path}")
        return [input_path]
    if not input_path.is_dir():
        raise FileNotFoundError(f"Input path does not exist: {input_path}")
    files = sorted(input_path.rglob("*.csv"))
    if not files:
        raise FileNotFoundError(f"No CSV files found in: {input_path}")
    return files


def make_configuration_label(row: pd.Series) -> str:
    method = str(row.get("method", "unknown"))
    mode = str(row.get("mode", "")).strip()
    backend = str(row.get("solver_backend", "")).strip()
    amo = str(row.get("amo_type", "")).strip()

    if method == "ASS-S-B" and amo and amo.lower() not in {"none", "nan"}:
        method = f"{method} ({amo})"
    parts = [method]
    if mode and mode.lower() not in {"exact", "nan", "none"}:
        parts.append(mode)
    if backend and backend.lower() not in {"nan", "none"}:
        parts.append(backend)
    return " | ".join(parts)


def load_results(input_path: Path) -> pd.DataFrame:
    frames: list[pd.DataFrame] = []
    for csv_path in locate_csv_files(input_path):
        try:
            frame = pd.read_csv(csv_path)
        except Exception as exc:
            print(f"[warning] Cannot read {csv_path}: {exc}", file=sys.stderr)
            continue

        frame.columns = [str(col).strip().lower() for col in frame.columns]
        missing = REQUIRED_COLUMNS - set(frame.columns)
        if missing:
            print(
                f"[warning] Skip {csv_path}; missing columns: {', '.join(sorted(missing))}",
                file=sys.stderr,
            )
            continue
        if frame.empty:
            continue
        frame["__source_file"] = str(csv_path)
        frame["__source_order"] = np.arange(len(frame))
        frames.append(frame)

    if not frames:
        raise ValueError(
            "No usable benchmark CSV was found. "
            f"Expected columns include: {', '.join(sorted(REQUIRED_COLUMNS))}"
        )

    data = pd.concat(frames, ignore_index=True)
    for col in NUMERIC_COLUMNS:
        if col in data.columns:
            data[col] = pd.to_numeric(data[col], errors="coerce")

    data["solved_optimal"] = data["solved_optimal"].map(parse_bool)
    for col in ("method", "mode", "solver_backend", "amo_type", "instance"):
        data[col] = data[col].fillna("unknown").astype(str).str.strip()

    # The benchmark runner's record key is (instance, method, mode, backend, AMO).
    # If several CSVs contain the same key, retain the last record in sorted
    # file order, matching the runner's update/overwrite semantics.
    key_columns = [
        "instance", "method", "mode", "solver_backend", "amo_type"
    ]
    data = (
        data.sort_values(["__source_file", "__source_order"])
        .drop_duplicates(subset=key_columns, keep="last")
        .reset_index(drop=True)
    )
    data["configuration"] = data.apply(make_configuration_label, axis=1)

    # Negative or non-finite runtimes are invalid measurements.
    for col in ("encode_time_sec", "solve_time_sec", "total_time_sec"):
        if col in data.columns:
            data.loc[
                ~np.isfinite(data[col]) | (data[col] < 0), col
            ] = np.nan

    return data


def save_figure(fig, output_dir: Path, filename: str) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    stem = output_dir / filename
    fig.savefig(stem.with_suffix(".pdf"), bbox_inches="tight")
    fig.savefig(stem.with_suffix(".svg"), bbox_inches="tight")
    fig.savefig(stem.with_suffix(".png"), bbox_inches="tight", dpi=300)
    plt.close(fig)
    print(f"[saved] {stem.name}.pdf / .svg / .png")


def add_cactus_curves(ax, frame: pd.DataFrame, title: str) -> None:
    """Plot per-configuration solved-instance counts against total runtime."""
    if frame.empty:
        ax.text(0.5, 0.5, "No benchmark rows", ha="center", va="center",
                transform=ax.transAxes)
        ax.set_title(title)
        return

    for config, group in frame.groupby("configuration", sort=True):
        # Collapse repeated measurements for the same instance/configuration.
        # Median is used only if repeated runs exist.
        per_instance = (
            group.groupby("instance", as_index=False)["total_time_sec"].median()
            .dropna()
            .sort_values("total_time_sec")
        )
        if per_instance.empty:
            continue
        x = per_instance["total_time_sec"].to_numpy(dtype=float)
        y = np.arange(1, len(x) + 1)
        ax.step(x, y, where="post", linewidth=1.6,
                label=config)

    ax.set_xlabel("Total runtime (seconds)")
    ax.set_ylabel("Optimally solved instances")
    ax.set_title(title)
    ax.grid(True, which="both", linestyle=":", alpha=0.55)
    if not frame.empty and (frame["total_time_sec"].dropna() > 0).all():
        ax.set_xscale("log")
    ax.legend(loc="best", fontsize=6, frameon=False)


def plot_cactus(data: pd.DataFrame, output_dir: Path) -> None:
    """Create one cactus-plot figure, split into readable method-family panels."""
    solved = data[
        data["solved_optimal"] & data["total_time_sec"].notna()
    ].copy()
    if solved.empty:
        print("[skip] Cactus plot: no optimally solved instances.")
        return

    panels = [
        ("ASS-S-B", solved[solved["method"].eq("ASS-S-B")]),
        ("POP-S-B / POPH-S-B", solved[solved["method"].isin({"POP-S-B", "POPH-S-B"})]),
        ("ILP / CP baselines", solved[solved["method"].isin(EXACT_METHODS)]),
    ]
    fig, axes = plt.subplots(1, 3, figsize=(18, 5.8), sharex=True, sharey=True)
    for ax, (title, subset) in zip(axes, panels):
        if subset.empty:
            ax.text(0.5, 0.5, "No solved runs", ha="center", va="center",
                    transform=ax.transAxes)
            ax.set_title(title)
            continue
        add_cactus_curves(ax, subset, title)
        ax.set_xlabel("Total runtime (seconds)")
        ax.set_ylabel("Optimally solved GEOM instances")
        ax.legend(loc="best", fontsize=5.5, frameon=False)
    fig.suptitle("Cactus plot — optimal GEOM instances solved vs. total runtime")
    fig.tight_layout()
    save_figure(fig, output_dir, "cactus_plot")


def plot_encoding_scaling(data: pd.DataFrame, output_dir: Path) -> None:
    """Compare only the four formulations explicitly named in the TODO."""
    required = {"n_vertices", "n_vars", "n_clauses"}
    if not required.issubset(data.columns):
        print(f"[skip] Encoding scaling: missing {sorted(required - set(data.columns))}.")
        return

    sat = data[
        data["n_vertices"].notna()
        & data["n_vars"].notna() & data["n_clauses"].notna()
        & (data["n_vars"] > 0) & (data["n_clauses"] > 0)
    ].copy()
    # Keep ASS-S-B Pairwise and SeqCounter only; compare against the two
    # order-encoding formulations. Pool modes/GEOM variants by median per |V|.
    ass = sat[
        sat["method"].eq("ASS-S-B")
        & sat["amo_type"].str.lower().isin({"pairwise", "seqcounter"})
    ].copy()
    order = sat[sat["method"].isin({"POP-S-B", "POPH-S-B"})].copy()
    selected = pd.concat([ass, order], ignore_index=True)
    if selected.empty:
        print("[skip] Encoding scaling: no measurements for requested formulations.")
        return

    selected["encoding"] = selected.apply(
        lambda r: (f"ASS-S-B ({r['amo_type']})" if r["method"] == "ASS-S-B"
                   else str(r["method"])), axis=1
    )
    scaling = (
        selected.groupby(["n_vertices", "encoding"], as_index=False)
        [["n_vars", "n_clauses"]].median()
    )

    # Use distinct markers/linestyles because some formulations have identical
    # variable counts (ASS-S-B Pairwise and POP-S-B), so plain solid lines hide
    # one another even though both series are present in the data.
    styles = {
        "ASS-S-B (pairwise)": {"marker": "^", "linestyle": "--", "zorder": 5},
        "ASS-S-B (seqcounter)": {"marker": "D", "linestyle": "-.", "zorder": 5},
        "POP-S-B": {"marker": "s", "linestyle": ":", "zorder": 4},
        "POPH-S-B": {"marker": "o", "linestyle": "-", "zorder": 3},
    }

    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8), sharex=True)
    for ax, metric, title in [
        (axes[0], "n_vars", "Number of variables"),
        (axes[1], "n_clauses", "Number of clauses"),
    ]:
        for encoding, group in scaling.groupby("encoding", sort=True):
            group = group.sort_values("n_vertices")
            style = styles.get(encoding, {"marker": "o", "linestyle": "-", "zorder": 2})
            ax.plot(group["n_vertices"], group[metric], markersize=5,
                    linewidth=1.6, label=encoding, **style)
        ax.set_title(title)
        ax.set_xlabel("Number of vertices |V|")
        ax.set_ylabel("Count")
        ax.grid(True, which="both", linestyle=":", alpha=0.5)
        vals = scaling[metric].dropna()
        if not vals.empty and (vals > 0).all():
            ax.set_yscale("log")
        ax.legend(fontsize=8, frameon=False)
    fig.suptitle("SAT encoding-size scaling on GEOM instances")
    fig.tight_layout()
    save_figure(fig, output_dir, "encoding_scaling")


def plot_runtime_comparison(data: pd.DataFrame, output_dir: Path) -> None:
    """Compare the runtime families specified in the original TODO."""
    valid = data[data["total_time_sec"].notna()].copy()
    if valid.empty:
        print("[skip] Runtime comparison: no valid total runtimes.")
        return

    def runtime_family(row: pd.Series) -> str | None:
        method = row["method"]
        mode = row["mode"].lower()
        backend = row["solver_backend"].lower()
        if method in {"POP-S-B", "POPH-S-B"}:
            if mode in {"multi-shot", "multishot", "multi_shot"}:
                return "POP/POPH — Multi-shot"
            if mode in {"incremental", "incremental-sat"}:
                return "POP/POPH — Incremental"
            return None
        if method == "ASS-S-B":
            if mode in {"multi-shot", "multishot", "multi_shot"}:
                return "ASS-S-B — Multi-shot"
            if mode in {"incremental", "incremental-sat"}:
                return "ASS-S-B — Incremental"
            return None
        if method in {"ASS-I-B", "POP-I-B", "POPH-I-B"}:
            if "gurobi" in backend:
                return "ILP — Gurobi"
            if "cplex" in backend:
                return "ILP — CPLEX"
            return "ILP"
        if method == "CP-SAT":
            return "CP-SAT (OR-Tools)"
        if method == "CPLEX-CP":
            return "CPLEX CP"
        return None

    valid["runtime_family"] = valid.apply(runtime_family, axis=1)
    valid = valid[valid["runtime_family"].notna()].copy()
    if valid.empty:
        print("[skip] Runtime comparison: no rows match the requested solver families.")
        return

    # Bottom-to-top ordering so the strongest paradigm sits at the top of the chart
    order = [
        "ILP — CPLEX",
        "ILP — Gurobi",
        "ILP",
        "ASS-S-B — Multi-shot",
        "ASS-S-B — Incremental",
        "CPLEX CP",
        "CP-SAT (OR-Tools)",
        "POP/POPH — Multi-shot",
        "POP/POPH — Incremental",
    ]
    present = [x for x in order if x in set(valid["runtime_family"])]
    values, labels = [], []
    for family in present:
        group = valid[valid["runtime_family"].eq(family)]
        runtimes = group["total_time_sec"].dropna().to_numpy(dtype=float)
        if not len(runtimes):
            continue
        solved_count = int(group.groupby("instance")["solved_optimal"].max().sum())
        instance_count = group["instance"].nunique()
        values.append(runtimes)
        labels.append(f"{family}  [{solved_count}/{instance_count} optimal]")

    fig, ax = plt.subplots(figsize=(11, max(5.2, 0.72 * len(values))))
    positions = np.arange(1, len(values) + 1)
    ax.boxplot(values, vert=False, positions=positions, showfliers=True,
               widths=0.6, patch_artist=False)
    ax.set_yticks(positions)
    ax.set_yticklabels(labels)
    ax.set_xlabel("Total runtime (seconds; encoding + solving)")
    ax.set_title("Runtime comparison by solver strategy")
    ax.grid(True, axis="x", linestyle=":", alpha=0.5)
    all_values = np.concatenate(values) if values else np.array([])
    if len(all_values) and np.all(all_values > 0):
        ax.set_xscale("log")
    fig.tight_layout()
    save_figure(fig, output_dir, "runtime_comparison")






def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate publication-ready BCP benchmark figures."
    )
    parser.add_argument(
        "--input", type=Path, default=DEFAULT_INPUT,
        help=f"CSV file or directory (default: {DEFAULT_INPUT})",
    )
    parser.add_argument(
        "--output", type=Path, default=DEFAULT_OUTPUT,
        help=f"Figure output directory (default: {DEFAULT_OUTPUT})",
    )
    parser.add_argument(
        "--strict-cnsplots", action="store_true",
        help="Fail if cnsplots is not installed instead of using Matplotlib fallback.",
    )
    args = parser.parse_args()

    style = configure_plot_style(args.strict_cnsplots)
    data = load_results(args.input)

    print(f"[info] Plot style: {style}")
    print(f"[info] Loaded {len(data)} benchmark records.")
    print(f"[info] Instances: {data['instance'].nunique()}")
    print(f"[info] Configurations: {data['configuration'].nunique()}")
    print(
        f"[info] Optimal runs: {int(data['solved_optimal'].sum())}/"
        f"{len(data)} ({data['solved_optimal'].mean() * 100:.1f}%)."
    )

    args.output.mkdir(parents=True, exist_ok=True)
    plot_cactus(data, args.output)
    plot_encoding_scaling(data, args.output)
    plot_runtime_comparison(data, args.output)

    print(f"[done] Figures saved to: {args.output.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
