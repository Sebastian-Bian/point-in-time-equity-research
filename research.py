"""Run a next-open cross-sectional momentum study on synthetic equity prices."""

import argparse
import csv
import math
import random
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from statistics import fmean, stdev
from typing import Sequence


@dataclass(frozen=True)
class Session:
    day: date
    opens: tuple[float, ...]
    closes: tuple[float, ...]


@dataclass(frozen=True)
class LedgerRow:
    day: date
    signal_day: date | None
    selected: tuple[str, ...]
    gross_nav: float
    net_nav: float
    benchmark_nav: float
    net_turnover: float
    benchmark_turnover: float
    net_fee: float
    benchmark_fee: float


@dataclass(frozen=True)
class Performance:
    cumulative_return: float
    annualized_volatility: float
    maximum_drawdown: float


def synthetic_market(seed: int, session_count: int = 504) -> tuple[tuple[str, ...], list[Session]]:
    """Generate weekday sessions with correlated noise and persistent asset drift."""
    rng = random.Random(seed)
    symbols = tuple(f"S{i:02d}" for i in range(1, 13))
    last_closes = [100.0] * len(symbols)
    asset_drifts = [0.0] * len(symbols)
    sessions = []
    day = date(2022, 1, 3)

    while len(sessions) < session_count:
        if day.weekday() < 5:
            market_overnight = rng.gauss(0, 0.003)
            market_intraday = rng.gauss(0, 0.006)
            opens, closes = [], []
            for index, previous_close in enumerate(last_closes):
                drift = 0.985 * asset_drifts[index] + rng.gauss(0, 0.00028)
                asset_drifts[index] = drift
                overnight_return = market_overnight + rng.gauss(0, 0.003)
                intraday_return = market_intraday + drift + rng.gauss(0, 0.008)
                open_price = previous_close * math.exp(overnight_return)
                opens.append(open_price)
                closes.append(open_price * math.exp(intraday_return))
            sessions.append(Session(day, tuple(opens), tuple(closes)))
            last_closes = closes
        day += timedelta(days=1)

    return symbols, sessions


def rank_at_close(
    symbols: Sequence[str], sessions: Sequence[Session], close_index: int, lookback: int
) -> list[int]:
    """Rank simple trailing close-to-close returns, breaking ties by symbol."""
    start = sessions[close_index - lookback].closes
    end = sessions[close_index].closes
    scores = [last / first - 1 for first, last in zip(start, end)]
    return sorted(range(len(symbols)), key=lambda index: (-scores[index], symbols[index]))


def rebalance(
    current_values: Sequence[float],
    pretrade_nav: float,
    target_weights: Sequence[float],
    fee_rate: float,
) -> tuple[list[float], float, float]:
    """Return target position values, two-sided traded notional and the fee."""
    def traded_notional(posttrade_nav):
        return sum(
            abs(weight * posttrade_nav - current)
            for weight, current in zip(target_weights, current_values)
        )

    # Solve post-trade NAV + proportional fee = pre-trade NAV. The left side
    # increases with post-trade NAV for long-only weights and fee rates < 100%.
    posttrade_nav = pretrade_nav
    if fee_rate:
        lower, upper = 0.0, pretrade_nav
        for _ in range(52):
            midpoint = (lower + upper) / 2
            if midpoint + fee_rate * traded_notional(midpoint) > pretrade_nav:
                upper = midpoint
            else:
                lower = midpoint
        posttrade_nav = (lower + upper) / 2

    trades = traded_notional(posttrade_nav)
    positions = [weight * posttrade_nav for weight in target_weights]
    return positions, trades, fee_rate * trades


def simulate(
    symbols: Sequence[str],
    sessions: Sequence[Session],
    *,
    lookback: int = 20,
    holding_count: int = 4,
    frequency: int = 5,
    cost_bps: float = 10,
) -> list[LedgerRow]:
    """Run gross and net momentum alongside a net equal-weight benchmark."""
    if lookback < 1 or len(sessions) < lookback + 2:
        raise ValueError("A positive lookback and at least lookback + 2 sessions are required")
    if not 1 <= holding_count <= len(symbols) or frequency < 1:
        raise ValueError("Holding count must fit the universe and frequency must be positive")
    if not 0 <= cost_bps < 10_000:
        raise ValueError("Cost must be between 0 and 10,000 basis points, exclusive of 10,000")

    fee_rate = cost_bps / 10_000
    benchmark_weights = [1 / len(symbols)] * len(symbols)
    shares = [[0.0] * len(symbols) for _ in range(3)]
    first_open = lookback + 1
    ledger = []
    selected = ()

    for index in range(first_open, len(sessions)):
        session = sessions[index]
        turnover = [0.0] * len(shares)
        fees = [0.0] * len(shares)
        signal_day = None
        if (index - first_open) % frequency == 0:
            signal_index = index - 1
            signal_day = sessions[signal_index].day
            leaders = rank_at_close(symbols, sessions, signal_index, lookback)[:holding_count]
            selected = tuple(symbols[leader] for leader in leaders)
            momentum_weights = [
                1 / holding_count if asset in leaders else 0.0 for asset in range(len(symbols))
            ]
            books = (
                (momentum_weights, 0),
                (momentum_weights, fee_rate),
                (benchmark_weights, fee_rate),
            )
            for book, (weights, rate) in enumerate(books):
                holdings = [quantity * price for quantity, price in zip(shares[book], session.opens)]
                # Before the first open, each book holds one unit of capital in cash.
                pretrade_nav = 1.0 if index == first_open else sum(holdings)
                positions, traded, fees[book] = rebalance(holdings, pretrade_nav, weights, rate)
                shares[book] = [value / price for value, price in zip(positions, session.opens)]
                turnover[book] = traded / pretrade_nav

        close_values = [
            sum(quantity * price for quantity, price in zip(book, session.closes)) for book in shares
        ]
        ledger.append(
            LedgerRow(
                day=session.day,
                signal_day=signal_day,
                selected=selected,
                gross_nav=close_values[0],
                net_nav=close_values[1],
                benchmark_nav=close_values[2],
                net_turnover=turnover[1],
                benchmark_turnover=turnover[2],
                net_fee=fees[1],
                benchmark_fee=fees[2],
            )
        )

    return ledger


def performance(equity: Sequence[float]) -> Performance:
    peak = 1.0
    drawdown = 0.0
    previous = 1.0
    daily_returns = []
    for value in equity:
        peak = max(peak, value)
        drawdown = min(drawdown, value / peak - 1)
        daily_returns.append(value / previous - 1)
        previous = value
    volatility = stdev(daily_returns) * math.sqrt(252) if len(daily_returns) > 1 else 0.0
    return Performance(equity[-1] - 1, volatility, drawdown)


def write_ledger(ledger: Sequence[LedgerRow], destination: Path) -> None:
    with destination.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(LedgerRow.__dataclass_fields__)
        for row in ledger:
            writer.writerow(
                (
                    row.day.isoformat(),
                    row.signal_day.isoformat() if row.signal_day else "",
                    " ".join(row.selected),
                    f"{row.gross_nav:.10f}",
                    f"{row.net_nav:.10f}",
                    f"{row.benchmark_nav:.10f}",
                    f"{row.net_turnover:.10f}",
                    f"{row.benchmark_turnover:.10f}",
                    f"{row.net_fee:.10f}",
                    f"{row.benchmark_fee:.10f}",
                )
            )


def print_report(ledger: Sequence[LedgerRow], seed: int, cost_bps: float) -> None:
    names_and_values = (
        ("Momentum (gross)", [row.gross_nav for row in ledger]),
        ("Momentum (net)", [row.net_nav for row in ledger]),
        ("Equal weight (net)", [row.benchmark_nav for row in ledger]),
    )
    rebalances = [row for row in ledger if row.signal_day is not None]
    print(f"Synthetic study · seed {seed} · {cost_bps:g} bps per dollar traded")
    print(f"{ledger[0].day} to {ledger[-1].day} · {len(ledger)} sessions · {len(rebalances)} rebalances\n")
    print(f"{'Portfolio':<20} {'Cumulative':>12} {'Ann. vol.':>12} {'Max drawdown':>14}")
    for name, values in names_and_values:
        stats = performance(values)
        print(
            f"{name:<20} {stats.cumulative_return:>12.2%} {stats.annualized_volatility:>12.2%} "
            f"{stats.maximum_drawdown:>14.2%}"
        )
    print("\nAverage traded notional / pre-trade NAV on rebalance days")
    print(
        f"Momentum {fmean(row.net_turnover for row in rebalances):.2%} · "
        f"Equal weight {fmean(row.benchmark_turnover for row in rebalances):.2%}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--cost-bps", type=float, default=10, help="Fee per dollar bought or sold")
    parser.add_argument("--csv", type=Path, help="Write the daily portfolio and trade ledger")
    args = parser.parse_args()

    symbols, sessions = synthetic_market(args.seed)
    try:
        ledger = simulate(symbols, sessions, cost_bps=args.cost_bps)
        if args.csv:
            write_ledger(ledger, args.csv)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print_report(ledger, args.seed, args.cost_bps)


if __name__ == "__main__":
    main()
