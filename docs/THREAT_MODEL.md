# Threat model

Summary of what this repo tests today, what a verified Rattle build guarantees, and the TCB and known holes documented upstream in `anthropics/rattle` (`3237c1496bb7566637d2bacf51c67d8c984d4e56`, `rattle/docs/THREAT_MODEL.md`). Rattle is an unmaintained, unaudited research preview and should not be used in production or on untrusted inputs.

## Current state here

Testing covers `python/` (unit tests, CLI tests, SVG freshness checks, 1,000 Hypothesis cases, 10,000 seeded fuzzed books, 500 brute-force welfare checks, 4 buggy baselines, `ruff`, strict `mypy`). On the Rattle/AnTT side, GitHub Actions run `51209310104` (commit `f9a7fdb`, unofficial `dmitriiz/rattle` Docker image) passed all 6 steps of `scripts/verify_on_linux.sh` alongside Python `3.11` and `3.12`, proving all 11 functions in `src/lib.rt` under `#![total]`, running all 4 unit tests (`//:merit_clear_tests`, cached `0.0s`), executing the `147 KiB` O3 binary `merit_clear_cli`, rejecting the planted `<` to `<=` mutation (`grind found no proof` verified in `$MUT_LOG`), and re-proving `//:merit_clear` without `--disk_cache` on a fresh `ANTT_CACHE_DIR` (`580.548s`, `62` sandboxed actions, `0` cache hits). Because `dmitriiz/rattle` has no public Dockerfile and Rattle itself is an unaudited research preview, that run is empirical and experimental evidence rather than a production assurance.

## What a verified Rattle build guarantees (and misses)

Assuming the trusted base below is sound, a `proved = True` executable has no undefined behavior on any input or thread schedule, satisfies its contracts (no panics under `#![total]` / `#[never_panics]`), and terminates if `main` is total, no thread is starved, and Linux answers runtime calls.

Even a verified Rattle build does not rule out:

- Stack overflow at any call. The backend refinement theorem explicitly allows it, so a binary that overflows immediately vacuously satisfies its contract; you still have to run it to see progress.
- Heap or thread exhaustion aborts.
- Timing, memory usage, or side channels.
- Anything built with `--unproved` or `proved = False`.

## Upstream Rattle trusted base

- AnTT kernel, elaborator, and cache. Upstream notes the kernel is new and no human has read it line by line.
- The frontend lowering Rattle source to MIR. Proofs cover MIR, so a frontend bug or misread contract verifies the wrong program or statement.
- MIR semantics, program logic definitions, the backend refinement theorem statement, and standard library contracts.
- The x86-64 and Linux 6.18 models. Upstream tests the Lean version (often on an emulator) rather than proving it matches real silicon or kernels, and assumes equivalence with the AnTT copy.
- The driver and bootstrapped `rattle` binary, which statically links AnTT and musl and is not itself end-to-end verified.
- Bazel, its build rules, caches, and SHA-256. Hostile build files or forged caches void all guarantees.

The borrow checker and proof generator are untrusted because AnTT checks their output.

## Machine assumptions

Nothing checks these at runtime. Rattle assumes an x86-64-v3 (AVX2) CPU matching the model, Linux 6.18 kernel behavior, no debugger or external process writing memory/registers/binary, no opens of special files such as `/proc` self memory (even via symlink), FDs 0/1/2 open at startup, no blocking seccomp filter, enough resource limits to start, and only `SIGKILL` or subscribed signals.

## Known upstream holes

- Stale AnTT caches have accepted false statements (for instance after changing allowed axioms). Rebuild on a fresh `ANTT_CACHE_DIR` without `--disk_cache` (`scripts/verify_on_linux.sh` step 6) and delete stale build outputs after library changes. In the `dmitriiz/rattle` container, standalone `antt-core` was absent from `PATH`, so step 6 ran Bazel without `--disk_cache` and with `--action_env="ANTT_CACHE_DIR=$FRESH_CACHE"`, re-proving `//:merit_clear` and `@rattle//library/{core,alloc,heap,std}` with `0` cache hits (`62` sandboxed actions, `580.548s`).
- Custom axioms with inferred arguments, instances, tactics, or `unfold` can silently change meaning depending on build order. This repo declares zero custom axioms and inspects `*.verdict.axioms` and `*.axioms`.
- Editing a source file mid-build can produce results reflecting the earlier text. Clean outputs and rebuild.
- Misleading contracts can silently weaken intent, such as bare `Some LIMIT` in a pattern binding a fresh variable matching any `Some` instead of comparing against the constant `LIMIT`.
- Unlinked libraries can build with unproved modules or deferred whole-program checks; always verify through a binary target (`//:merit_clear_cli`), not only `//:merit_clear`.
- Upstream audits found dozens of bugs in the frontend, foreign code support, and contracts, with some still open and unlisted.

## Boundaries in this repo

- No C or Rust FFI (`cc_deps` and `rust_deps` absent, `axioms = []`), since foreign contracts become unverified axioms in Rattle.
- All clearing and checking logic sits in `#![total]` `src/lib.rt` (no `unsafe`, no floats, no iterators). `src/main.rt` uses `#![dialect(Rust)]` only to print the three synthetic scenarios.
- All data is synthetic.

## Third-party containers and playgrounds

- `dmitriiz/rattle` (used only in the manual `workflow_dispatch` job) is an unofficial image (`linux/amd64`, ~395 MiB compressed, pushed `2026-12-20T10:56Z`, 54 pulls on `2026-12-22`, digest `sha256:5d91e2df0739b9cf20e796fa23d7b18a548431472e8bbff7022b156f0b732471`) with no public Dockerfile. Treat it as untrusted supply chain, keep `permissions: contents: read` and zero secrets, and do not rely on it as sole assurance.
- `dmitriiz/rattle-by-example/run.sh` passes `rattle build --unproved`, which skips all proofs.
- Browser sites (`tryrattle.dev`, `tryrattle.org`, `rattlelang.dev`) are independent community previews that do not run real Rattle/AnTT verification on custom code.
