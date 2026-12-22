# verified-merit-clear

I built this to test Anthropic's [Rattle](https://github.com/anthropics/rattle) (`3237c1496bb7566637d2bacf51c67d8c984d4e56`, 2026-12-17) on a small problem where arithmetic bugs actually hurt, a fixed-point pay-as-clear (merit-order) single-slot auction clearing engine. All order books here are synthetic.

Current status is straightforward. The Python reference oracle, invariant checker, buggy baselines, and 24 pytest tests pass locally and in GitHub Actions. On the Rattle side, I ran the manual `dmitriiz/rattle` Docker job in GitHub Actions (`51190216415`, commit `ee3b3ab`). It compiled `@rattle//library/{core,os,alloc,heap,std}`, passed `//:merit_clear.contracts`, and elaborated `specs/Lib.antt`, `proofs/Invariants.antt`, and `proofs/Lib.antt` after two small syntax fixes (`Model` binder names and renaming the reserved word `as`). The remaining step is closing the explicit `needs.<fn>-*` tactic obligations emitted by `//:merit_clear.tests.theorem` across the six functions (`check_bids`, `check_asks`, `check_disjoint_ids`, `zeros`, `clear`, `verify_clearing`). Rattle is a research preview with known holes and an unaudited proof checker, so nothing here is for production use (see [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md)).

![Step-function merit-order clearing for negative_price_wind.book and marginal_tie_partial.book](docs/assets/merit_order_clearing.svg)

## Model and clearing rule

Everything uses integer fixed-point math with zero floats. Prices are signed `i64` ticks (`1 tick = 0.01 EUR/MWh`) in `[-50_000, 500_000]` so negative power prices work, quantities are strictly positive `u64` units (`1 unit = 0.01 MWh`), and each side sums to at most `10^12` to leave plenty of headroom below `u64::MAX`.

Bids sort descending by `price_ticks` (ties ascending by `order_id`), asks sort ascending by `price_ticks` (ties ascending by `order_id`), and order IDs are unique across the whole book. Two pointers match orders while `bid.price_ticks >= ask.price_ticks`. If nothing clears, the clearing price is `None`. Otherwise, take the uniform price bracket `[lo, hi]` bounded by the last accepted orders and the first unfilled (or partially filled) orders, and pick its midpoint.

```text
lo = max(last_accepted_ask_price, first_unfilled_bid_price_if_any)
hi = min(last_accepted_bid_price, first_unfilled_ask_price_if_any)
p* = lo + (hi - lo) / 2
```

Because `hi - lo >= 0` always holds, Python floor division `//` and Rust/Rattle truncating `/` return the same integer even when both endpoints are negative (for example, `lo = -101` and `hi = -100` produce `-101`, not `-100`).

Both `verify_clearing` in Python and `ValidClearing` in `specs/Lib.antt` enforce five properties.

- `P1_BOUNDS` keeps every fill in `0 <= fill[i] <= qty[i]` with matching list lengths.
- `P2_MASS_BALANCE` requires `sum(bid_fills) == sum(ask_fills) == cleared_qty`, with `cleared_qty == 0` iff `p*` is `None`.
- `P3_INDIVIDUAL_RATIONALITY` ensures executed bids have `price_ticks >= p*` and executed asks have `price_ticks <= p*`.
- `P4_MARGINAL_OPTIMALITY` forces every bid with `price_ticks > p*` and every ask with `price_ticks < p*` to fill completely.
- `P5_NO_UNEXECUTED_CROSS` forbids any unfilled pair with `bid.price_ticks >= ask.price_ticks` and keeps `lo <= p* <= hi` when `cleared_qty > 0`.

## Buggy baselines

`python/src/verified_merit_clear/buggy_baselines.py` includes four realistic bugs, each caught by `verify_clearing` on a minimal counterexample.

| Baseline | Minimal counterexample | Oracle | Buggy | Broken |
|---|---|---|---|---|
| `float_drift` | bids `(1,10000,29), (2,9000,29)`, ask `(3,5000,58)` | `58, p*=7000, [29,29]/[58]` | `57, p*=7000, [28,28]/[57]` | `P2`, `P4`, `P5` |
| `off_by_one` | bid `(1,5000,100)`, ask `(2,5000,100)` | `100, p*=5000` | `0, p*=None` | `P5` |
| `negative_price_bug` | bid `(1,-1000,100)`, ask `(2,-2000,100)` | `100, p*=-1500` | `100, p*=0` | `P3`, `P5` |
| `naive_price_bug` | bid `(1,10000,50)`, ask `(2,5000,100)` | `50, p*=5000` | `50, p*=10000` | `P4`, `P5` |

## Running the Python oracle

Needs Python 3.11+ and `uv`.

```bash
cd python
uv sync --frozen --extra dev
uv run --frozen --extra dev ruff check .
uv run --frozen --extra dev mypy src
uv run --frozen --extra dev pytest -v
uv run --frozen --extra dev python -m verified_merit_clear.demo
```

The test suite passes 24 tests, including 1,000 Hypothesis examples, a 10,000-book deterministic fuzz run (seed `20261222`, with 8,699 cleared books, 2,955 negative-price books, and 492 ties), and 500 brute-force unit-expansion welfare checks. `ruff check .` and strict `mypy src` pass cleanly.

## Where things live

- `src/lib.rt`, `src/main.rt` hold the `#![total]` Rattle core (no `unsafe`, floats, or iterators) and a thin `#![dialect(Rust)]` CLI printing the three synthetic fixtures.
- `specs/Lib.antt`, `proofs/Invariants.antt`, `proofs/Lib.antt` hold the AnTT specifications, loop invariants, and helper lemmas.
- `BUILD.bazel`, `MODULE.bazel`, `.bazelversion`, `scripts/verify_on_linux.sh` configure Bazel `9.3.1` and the 6-step x86-64 verification run.
- `python/`, `examples/`, `docs/assets/merit_order_clearing.svg` hold the oracle, tests, `.book` fixtures, and chart generator.
- [docs/SPECIFICATION.md](docs/SPECIFICATION.md) covers the exact domain rules, `.book` format, AnTT mapping, and live-build checklist.
- [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md) summarizes Rattle's upstream TCB, known holes, and third-party Docker risks.
- [docs/RUN_ON_LINUX.md](docs/RUN_ON_LINUX.md) walks through bootstrapping Rattle and running `./scripts/verify_on_linux.sh`.

## License

MIT. See [LICENSE](LICENSE).
