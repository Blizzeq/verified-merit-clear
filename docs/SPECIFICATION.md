# Specification

Fixed-point auction contract shared by `python/src/verified_merit_clear/` and the Rattle/AnTT files (`src/lib.rt`, `specs/Lib.antt`, `proofs/Invariants.antt`, `proofs/Lib.antt`). Both the Python oracle and the Rattle/AnTT crate pass verification (GitHub Actions run `51209310104`, commit `f9a7fdb`).

## Domain

No floats appear in the oracle or the Rattle core.

| Field | Python / Rattle / AnTT | Scale | Bounds |
|---|---|---|---|
| `order_id` | `int` / `u64` / `ℕ` | integer ID | `0 <= order_id <= u64::MAX`, unique across bids and asks |
| `price_ticks` | `int` / `i64` / `ℤ` | `0.01 EUR/MWh` | `-50_000` (`-500.00`) to `500_000` (`5000.00`) |
| `qty_units` | `int` / `u64` / `ℕ` | `0.01 MWh` | `> 0`, per-side sum `<= 1_000_000_000_000` (`10^12`) |

Strictly positive quantities eliminate zero-volume crossing pairs. The `10^12` cap leaves ~`1.8e7x` headroom below `u64::MAX` so fill sums never overflow. Price spans are bounded by `550_000`, so `lo + (hi - lo) / 2` never overflows `i64`.

## Canonical book ordering

A valid `Book` (`BookValid` in `specs/Lib.antt`, `validate_rattle_domain` and `sort_book` in `model.py`) has all orders inside the price and quantity bounds, bids strictly descending by `price_ticks` then ascending by `order_id` (`BidBefore`), asks strictly ascending by `price_ticks` then ascending by `order_id` (`AskBefore`), unique IDs within each side and disjoint across sides (`UniqueIdsWithin`, `DisjointIds`), and per-side total volume `<= MAX_TOTAL_QTY`.

## `.book` format

Used in `examples/*.book` and parsed by `io_format.py`. Blank lines and `#` comments are ignored. Each order line has four ASCII tokens `<B|A> <order_id> <price_ticks> <qty_units>`. `parse_book` accepts unsorted input and canonicalizes it with `sort_book`, so in `examples/marginal_tie_partial.book` bid `8` precedes bid `12` at price `4500`.

```text
B 12 4500 3000
B 5 7000 4000
B 8 4500 2500
B 15 3000 2000
A 22 4500 2000
A 20 2000 3000
A 25 6000 4000
```

## Clearing algorithm and midpoint rule

Start `(bi, ai)` at `(0, 0)` with `bid_rem` and `ask_rem` loaded from the first order on each side (if present). While `bi < len(bids)`, `ai < len(asks)`, and `bids[bi].price_ticks >= asks[ai].price_ticks`, transfer `trade = min(bid_rem, ask_rem)` into `bid_fills[bi]`, `ask_fills[ai]`, and `cleared_qty`, subtract `trade` from both remainders, and advance whichever side reaches zero.

If `cleared_qty == 0`, return `clearing_price_ticks = None`. Otherwise let `last_bid_idx` and `last_ask_idx` be the highest indices with positive fill, and let `bi` and `ai` be the first indices with remaining unfilled volume (including partially filled marginal orders).

```text
lo = max(asks[last_ask_idx].price_ticks, bids[bi].price_ticks if bi < len(bids))
hi = min(bids[last_bid_idx].price_ticks, asks[ai].price_ticks if ai < len(asks))
p* = lo + (hi - lo) / 2
```

Because `lo <= hi` always holds at exit, `hi - lo >= 0`, so Python floor division `//` and Rust/Rattle truncating `/` match even for negative prices (`lo = -101, hi = -100` yields `-101` in both). `IsMidpoint lo hi p` in `specs/Lib.antt` avoids division altogether via `lo <= p <= hi` and `2 * (p - lo) <= hi - lo < 2 * (p - lo + 1)`, and `midpoint-unique` in `proofs/Lib.antt` pins `p` uniquely.

## Formal property mapping

| Property | AnTT (`specs/Lib.antt`) | Python (`clearing.py`) | Statement |
|---|---|---|---|
| Domain | `BookValid`, `OrderModel`, `AllOrdersValid`, `BidsSorted`, `AsksSorted`, `UniqueIdsWithin`, `DisjointIds` | `validate_rattle_domain` | Bounds, canonical sort, unique disjoint IDs, volume cap |
| `P1_BOUNDS` | `SideFillsInBounds`, `FillsInBounds` | `verify_clearing` | Matching lengths and `0 <= fill[i] <= qty[i]` |
| `P2_MASS_BALANCE` | `MassBalanced` | `verify_clearing` | `sum(bf) == sum(af) == cleared_qty`, `cleared_qty == 0 <=> p* == None` |
| `P3_INDIVIDUAL_RATIONALITY` | `IndividuallyRational` | `verify_clearing` | `p* == None` implies zero fills; `Some p` implies accepted bids `>= p` and accepted asks `<= p` |
| `P4_MARGINAL_OPTIMALITY` | `MarginallyOptimal` | `verify_clearing` | `bid.price > p` and `ask.price < p` are 100% filled |
| `P5_NO_UNEXECUTED_CROSS` | `PriceInBracket`, `NoUnexecutedCross` | `verify_clearing` | No unfilled `bid.price >= ask.price`; `lo <= p <= hi` when `cleared > 0` |
| Exact price | `TightBracket`, `IsMidpoint`, `ExactClearingPrice` | `compute_price_bracket`, `midpoint_price` | Boundary prices attained and `IsMidpoint lo hi p*` |
| Combined | `ValidClearing` | `verify_clearing` returns `[]` | Conjunction of `P1` through `P5` |
| Loop helper | `PrefixFillShape` | implicit in loop | `< idx` full, `> idx` zero, `idx` satisfies `fill + rem == qty` |

## Reference fixtures

From `examples/expected_results.json` (checked by `pytest` and `python -m verified_merit_clear.demo`).

| Fixture | `cleared_qty` | `p*` | Bracket | Marginal fill |
|---|---|---|---|---|
| `negative_price_wind.book` | `10000` (100.00 MWh) | `-3000` (-30.00 EUR/MWh) | `[-3000, -3000]` | Bid `3` fills `1000/4000`; ask `103` fills `0/5000` |
| `marginal_tie_partial.book` | `5000` (50.00 MWh) | `4500` (45.00 EUR/MWh) | `[4500, 4500]` | Bid `8` fills `1000/2500`; bid `12` fills `0/3000`; bid `15` fills `0/2000` |
| `no_cross.book` | `0` | `null` | `null` | All fills `0` |

## Rattle proof layout and live-build status

`specs/Lib.antt` uses `abbrev pub` (never opaque `pub`), explicit imports, and `pos 0 -ℤ pos 50000` for negative literals. `proofs/Invariants.antt` covers `zeros`, `check_bids`, `check_asks`, `check_disjoint_ids`, `clear`, and `verify_clearing`. `proofs/Lib.antt` defines the list/sum/sorting lemmas (`sum_nats-append`, `sum_qtys-append`, `sum_nats-set`, `sum_qtys-take-step-le`, `sum_nats-take-le-sum_qtys`, `bid-sorted-le`, `ask-sorted-le`, `midpoint-unique`, `default_tactic`) plus explicit goal proofs for all 16 obligations in `clear` and `verify_clearing`, with zero `sorry` or custom axioms.

Live status from GitHub Actions run `51209310104` (`dmitriiz/rattle`, commit `f9a7fdb`, `ubuntu-24.04`).

1. `bazel build //:merit_clear //:merit_clear_cli` passed in `47.527s` (`60/81` disk cache hits, `9` sandboxed), proving all 11 library functions under `#![total]` with zero `sorry` and zero declared axioms.
2. `bazel test //:merit_clear_tests` passed (`4 passed, 0 failed`, `(cached) PASSED in 0.0s`).
3. The O3 x86-64 binary `bazel-bin/merit_clear_cli` (`147K`, `147 KiB`) matched the Python oracle on `cleared_qty` and `clearing_price_ticks` for the three embedded scenarios with `verify_clearing=true`; full fill vectors and tie-break order are tested in `//:merit_clear_tests`.
4. Zero `*.axioms` files were emitted, the planted off-by-one mutation (`<` flipped to `<=` in `clear`) was rejected by the prover (`Checking the theorem of //:merit_clear.tests failed`, `grind found no proof`), and step 6 re-proved `//:merit_clear` plus `@rattle//library/{core,alloc,heap,std}` with no `--disk_cache` and a fresh `ANTT_CACHE_DIR` (`580.548s`, `70` processes, `8` internal, `62` sandboxed, `0` cache hits). Standalone `antt-core` is absent from container `PATH`.
