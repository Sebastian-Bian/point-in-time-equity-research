# Point-in-Time Equity Research

How much does turnover cost in a simple cross-sectional equity strategy? This study ranks 12 synthetic stocks by trailing return, trades at the next session's open, and compares gross and net momentum with an equal-weight benchmark. A daily ledger records signal dates, selected names, turnover, and fees so each rebalance can be traced.

## Run the study

The study uses Python 3.10+ and the standard library.

```bash
python3 research.py --csv ledger.csv
python3 research.py --cost-bps 25
python3 -m unittest -v
```

Use `--seed` to generate a different price path. `--cost-bps` sets the fee per dollar bought or sold. The default is 10 basis points.

## Signal and execution

| Step | Rule |
| --- | --- |
| Observe at close | Rank each stock by `close[t] / close[t - 20] - 1`. Break ties by symbol. |
| Trade at the next open | Hold the top four names at equal weights. Rebalance every five sessions. |
| Mark to market | Carry share quantities through the overnight move and mark each portfolio using closing prices. |
| Compare | Rebalance the equal-weight universe at the same opens and apply the same fee schedule. |

The signal takes prices through the previous close. At the execution open, the engine marks existing shares, sizes trades using the observed open, and deducts fees from available capital. It solves for target position values and fees together, so the positions match the target weights after fees. The reported turnover is total buy plus sell notional divided by pre-trade NAV and includes the initial purchases. The test suite checks that changing the execution day's close leaves that day's holdings selection intact and that execution uses the next open even when the price gaps overnight.

## Example output

![Gross and net momentum and net equal-weight portfolio values for the default synthetic path](figures/equity-curves.png)

Seed 42 produces 483 evaluated sessions and 97 rebalances after the signal warm-up.

| Portfolio | Cumulative return | Annualized volatility | Maximum drawdown |
| --- | ---: | ---: | ---: |
| Momentum, gross | 16.02% | 12.97% | −8.94% |
| Momentum, net at 10 bps | 10.13% | 12.99% | −9.85% |
| Equal weight, net at 10 bps | −15.77% | 11.55% | −17.93% |

Momentum trades an average of 53.69% of pre-trade NAV on rebalance sessions, compared with 2.55% for equal weight. Raising the fee to 25 bps lowers cumulative net momentum return to 1.85% on the same path.

The generator includes shared market shocks and persistent asset-level drift. The results describe that synthetic price path and illustrate how timing and trading fees enter a backtest. The model assumes a fixed universe, fractional shares, and fills at the recorded open. Real-data extensions would need point-in-time universe membership, corporate-action handling, and an execution model that accounts for liquidity.

Run `python3 plot_equity.py` with Matplotlib 3.6 or later to redraw the figure.

Built with Codex as a new portfolio demonstration using seeded synthetic prices.
