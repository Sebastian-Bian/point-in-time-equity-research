"""Render the default synthetic equity study using Matplotlib."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from research import simulate, synthetic_market


def main() -> None:
    ledger = simulate(*synthetic_market(seed=42))
    dates = [row.day for row in ledger]

    fig, ax = plt.subplots(figsize=(7.2, 4.0), layout="constrained")
    for field, style, color, label in (
        ("gross_nav", "--", "#64748b", "Momentum, gross"),
        ("net_nav", "-", "#075985", "Momentum, net"),
        ("benchmark_nav", "-", "#b45309", "Equal weight, net"),
    ):
        ax.plot(dates, [getattr(row, field) for row in ledger], style, label=label, color=color, linewidth=1.7)
    ax.axhline(1, color="#768695", alpha=0.5, linewidth=0.9)
    ax.set_title("A synthetic equity backtest with trading fees", loc="left", fontweight="bold")
    ax.set_ylabel("Portfolio value per $1 of initial capital")
    ax.legend(frameon=False, loc="best")
    ax.grid(axis="y", alpha=0.24)
    destination = Path("figures/equity-curves.png")
    destination.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(destination, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    main()
