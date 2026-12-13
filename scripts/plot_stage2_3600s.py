#!/usr/bin/env python3
"""
Generate publication-quality figures for Stage 2 (3600s timeout, 5 SAT configs)
on the 33 DIMACS GEOM instances (hardware: Intel Core i5-9300H, 16 GB RAM).

Outputs (PDF, PNG, SVG at 300 DPI) in results/figures/:
  1. stage2_cactus_3600s.{pdf,png,svg}
     Survival / cactus plot across 0.01s -> 3600s with Stage 1 (120s) reference line.
  2. stage2_hard6_comparison.{pdf,png,svg}
     Two-panel analysis of the 6 hardest instances (GEOM100a-GEOM120b):
       (a) Solve time comparison on GEOM100a..GEOM120a across the 4 Order SAT variants
       (b) GEOM120b upper-bound progression vs. Faber et al. (SAT 2024) and literature LB=83.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CSV = ROOT / "results" / "raw_logs_3600s" / "benchmark_stage2_sat_3600s.csv"
DEFAULT_OUT = ROOT / "results" / "figures"

CONFIG_SPECS = [
    ("POP-S-B",  "incremental", "order",     "POP-S-B (Inc, 4-CNF)",       "#0072B2", "-",  "o", 2.4),
    ("POP-S-B",  "multi-shot",  "order",     "POP-S-B (Multi, 4-CNF)",     "#56B4E9", "--", "s", 1.9),
    ("POPH-S-B", "incremental", "order",     "POPH-S-B (Inc, 3-CNF)",      "#009E73", "-",  "^", 2.1),
    ("POPH-S-B", "multi-shot",  "order",     "POPH-S-B (Multi, 3-CNF)",    "#E69F00", "-.", "D", 1.8),
    ("ASS-S-B",  "incremental", "commander", "ASS-S-B Commander (Inc)",    "#D55E00", ":",  "v", 2.2),
]


def setup_style() -> None:
    try:
        import cnsplots as cns
        cns.setup_matplotlib()
    except ImportError:
        pass
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 9.5,
        "axes.titlesize": 10.5,
        "axes.titleweight": "bold",
        "axes.labelsize": 9.5,
        "legend.fontsize": 8.5,
        "xtick.labelsize": 8.5,
        "ytick.labelsize": 8.5,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "savefig.dpi": 300,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
    })


def save_all(fig: plt.Figure, out_dir: Path, stem: str) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for ext in ("pdf", "png", "svg"):
        fig.savefig(out_dir / f"{stem}.{ext}", bbox_inches="tight", dpi=300)
    print(f"[saved] {out_dir / (stem + '.{pdf,png,svg}')}")


def plot_cactus_3600s(df: pd.DataFrame, out_dir: Path) -> None:
    fig, ax = plt.subplots(figsize=(7.6, 4.4))

    for method, mode, amo, label, color, ls, marker, lw in CONFIG_SPECS:
        sub = df[(df["method"] == method) & (df["mode"] == mode) & (df["amo_type"] == amo)]
        solved = sub[sub["solved_optimal"] == True]["total_time_sec"].sort_values().to_numpy()
        n_opt = len(solved)
        if n_opt > 0:
            x = np.concatenate(([0.01], np.clip(solved, 0.01, 3600.0), [3600.0]))
            y = np.concatenate(([0], np.arange(1, n_opt + 1), [n_opt]))
        else:
            x = np.array([0.01, 3600.0])
            y = np.array([0, 0])

        ax.step(
            x, y, where="post",
            label=f"{label}  ({n_opt}/33 opt)",
            color=color, linestyle=ls, linewidth=lw, alpha=0.95,
        )
        if n_opt > 0:
            ax.scatter(
                [solved[-1]], [n_opt],
                color=color, marker=marker, s=36, zorder=5, edgecolor="white", linewidth=0.5,
            )

    # Reference vertical lines: Stage 1 (120s) and Stage 2 (3600s)
    ax.axvline(120.0, color="#666666", linestyle="--", linewidth=1.1, alpha=0.8)
    ax.text(
        135.0, 14.2, "Stage 1 cutoff\n(120 s)",
        color="#444444", fontsize=8.2, va="center", ha="left",
    )
    ax.axvline(3600.0, color="#999999", linestyle=":", linewidth=1.0, alpha=0.8)

    # Highlight 32/33 optimal plateau in the clean upper-left whitespace
    ax.axhline(32, color="#0072B2", linestyle=":", linewidth=0.9, alpha=0.45)
    ax.annotate(
        "All 4 Order configs reach 32/33 opt\n(GEOM120b hits UB = 83 = Lit. LB)",
        xy=(483.8, 32), xytext=(0.25, 27.5),
        fontsize=8.3, color="#1A3A52",
        bbox=dict(boxstyle="round,pad=0.4", facecolor="#F0F6FA", edgecolor="#0072B2", alpha=0.96),
        arrowprops=dict(arrowstyle="->", color="#0072B2", lw=1.1, connectionstyle="arc3,rad=-0.12"),
    )

    ax.set_xscale("log")
    ax.set_xlim(0.18, 4200)
    ax.set_ylim(0, 34.5)
    ax.set_yticks([0, 5, 10, 15, 20, 25, 30, 32, 33])
    ax.grid(True, which="major", linestyle=":", alpha=0.45)
    ax.set_xlabel("Runtime per Instance (seconds, log scale)")
    ax.set_ylabel("Solved Instances (Proven Optimal / 33)")
    ax.set_title("Stage 2 Extended Scalability (3600s Limit, 33 GEOM Instances, CaDiCaL)")
    ax.legend(loc="lower right", frameon=True, framealpha=0.95, edgecolor="#DDDDDD")

    fig.tight_layout()
    save_all(fig, out_dir, "stage2_cactus_3600s")
    plt.close(fig)


def plot_hard6_comparison(df: pd.DataFrame, out_dir: Path) -> None:
    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(10.4, 4.3), gridspec_kw={"width_ratios": [1.55, 1.0]}
    )

    # Panel (a): Solve times on GEOM100a..GEOM120a (all 4 Order configs solved optimally)
    hard5 = ["GEOM100a", "GEOM100b", "GEOM110a", "GEOM110b", "GEOM120a"]
    order_specs = CONFIG_SPECS[:4]
    y_pos = np.arange(len(hard5))
    bar_h = 0.19

    for i, (method, mode, amo, label, color, _, _, _) in enumerate(order_specs):
        sub = df[(df["method"] == method) & (df["mode"] == mode) & (df["amo_type"] == amo)]
        vals = [
            float(sub[sub["instance"] == inst]["total_time_sec"].iloc[0])
            for inst in hard5
        ]
        offset = (i - 1.5) * bar_h
        bars = ax1.barh(
            y_pos + offset, vals, height=bar_h * 0.92,
            label=label, color=color, edgecolor="white", linewidth=0.4,
        )
        for bar, v in zip(bars, vals):
            ax1.text(
                v + 12, bar.get_y() + bar.get_height() / 2,
                f"{v:.0f}s", va="center", ha="left", fontsize=7.2, color="#222222",
            )

    ax1.axvline(120.0, color="#666666", linestyle="--", linewidth=1.0, alpha=0.8)
    ax1.text(128.0, 4.42, "120s", color="#555555", fontsize=7.5, va="top")

    ax1.set_yticks(y_pos)
    ax1.set_yticklabels(hard5, fontweight="bold")
    ax1.invert_yaxis()
    ax1.set_xlim(0, 1080)
    ax1.grid(axis="x", linestyle=":", alpha=0.45)
    ax1.set_xlabel("Time to Prove Optimality (seconds)")
    ax1.set_title("(a) Hard Solved Instances (ASS-S-B timed out at 3600s on all 5)")
    ax1.legend(loc="lower right", frameon=True, framealpha=0.95, edgecolor="#DDDDDD", fontsize=7.8)

    # Panel (b): GEOM120b Upper Bound Progression vs Faber et al. (SAT 2024)
    g120b_labels = [
        "Faber et al. (SAT 2024)\n[Kissat, 3600s]",
        "ASS-S-B Cmd (Inc)\n[Stage 2, 3600s]",
        "POP-S-B (Inc)\n[Stage 1, 120s]",
        "POPH-S-B (Multi)\n[Stage 2, 3600s]",
        "POP-S-B (Inc / Multi) &\nPOPH-S-B (Inc) [3600s]",
    ]
    g120b_ubs = [85, 85, 84, 84, 83]
    g120b_colors = ["#8C8C8C", "#D55E00", "#56B4E9", "#E69F00", "#0072B2"]

    yb = np.arange(len(g120b_labels))
    bars2 = ax2.barh(yb, g120b_ubs, height=0.58, color=g120b_colors, edgecolor="white", linewidth=0.5)
    ax2.axvline(83, color="#009E73", linestyle="--", linewidth=1.4, label="Literature LB = 83")
    for bar, ub in zip(bars2, g120b_ubs):
        tag = "  (matches LB!)" if ub == 83 else ""
        ax2.text(
            ub + 0.12, bar.get_y() + bar.get_height() / 2,
            f"UB = {ub}{tag}", va="center", ha="left",
            fontsize=8.2, fontweight="bold" if ub == 83 else "normal",
            color="#005A8D" if ub == 83 else "#222222",
        )

    ax2.set_yticks(yb)
    ax2.set_yticklabels(g120b_labels, fontsize=8.0)
    ax2.invert_yaxis()
    ax2.set_xlim(80, 88.2)
    ax2.set_xticks([80, 81, 82, 83, 84, 85, 86])
    ax2.grid(axis="x", linestyle=":", alpha=0.45)
    ax2.set_xlabel("Best Feasible Span (Upper Bound)")
    ax2.set_title("(b) GEOM120b Open Instance: Best UB")
    ax2.legend(loc="lower right", frameon=True, framealpha=0.95, edgecolor="#DDDDDD", fontsize=8.0)

    fig.tight_layout()
    save_all(fig, out_dir, "stage2_hard6_comparison")
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Plot Stage 2 (3600s) SAT scalability figures.")
    parser.add_argument("--input", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()

    setup_style()
    df = pd.read_csv(args.input)
    df["solved_optimal"] = df["solved_optimal"].astype(str).str.lower() == "true"
    df["total_time_sec"] = pd.to_numeric(df["total_time_sec"], errors="coerce")

    plot_cactus_3600s(df, args.output)
    plot_hard6_comparison(df, args.output)


if __name__ == "__main__":
    main()
