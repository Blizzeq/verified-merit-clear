# Running Rattle verification on x86-64 Linux

As of 2026-12-22, `anthropics/rattle` has no prebuilt binary, GitHub Release, Dockerfile, Nix flake, or official online playground. These files target upstream commit `3237c1496bb7566637d2bacf51c67d8c984d4e56` (2026-12-17) and passed all 6 steps of `scripts/verify_on_linux.sh` in GitHub Actions run `51206167318` (commit `c5d559f`, unofficial `dmitriiz/rattle` Docker image).

## Prerequisites (source bootstrap)

From `anthropics/rattle/rattle/README.md`, bootstrapping requires x86-64 Linux with AVX2 (`x86-64-v3`), 32 GiB RAM (16 GiB afterward for the first library/logic check), ~100 GB disk for full tests (~10 GB to run after bootstrap), Bazelisk `9.3.1` (matching `.bazelversion`), `rustup` with `x86_64-unknown-linux-musl`, `gcc`, Bash >= 4.4, and GNU coreutils >= 8.31. Full bootstrap takes 4-6 hours on 12 cores, followed by ~5 minutes for the first stdlib/logic check. Standard public GitHub Actions `ubuntu-24.04` runners (4 vCPU, 16 GB RAM, 14 GB SSD) cannot run that bootstrap.

## Option A, official source bootstrap

```bash
git clone https://github.com/anthropics/rattle.git "$HOME/src/rattle"
cd "$HOME/src/rattle"
git checkout 3237c1496bb7566637d2bacf51c67d8c984d4e56
```

Follow `rattle/README.md` (`#building-from-source`) inside that checkout. `MODULE.bazel` defaults to `../rattle/rattle`, and `scripts/verify_on_linux.sh` overrides it cleanly with `--override_module=rattle=$RATTLE_ROOT/rattle` without editing tracked files.

## Option B, optional unofficial Docker image

The community image `dmitriiz/rattle` (`linux/amd64`, ~395 MiB compressed, pushed `2026-12-20T10:56Z`, 54 pulls on `2026-12-22`) has no public Dockerfile. Use it only for isolated experiments with zero secrets and read-only repo access (see [THREAT_MODEL.md](THREAT_MODEL.md)).

```bash
docker run --rm --platform linux/amd64 \
  -v "$PWD:/work:ro" \
  -w /tmp \
  docker.io/dmitriiz/rattle@sha256:5d91e2df0739b9cf20e796fa23d7b18a548431472e8bbff7022b156f0b732471 \
  bash -lc 'cp -r /work /tmp/repo && cd /tmp/repo && RATTLE_ROOT=/opt/rattle ./scripts/verify_on_linux.sh'
```

You can also trigger the manual-only `rattle-docker-experimental` job in `.github/workflows/ci.yml` via `workflow_dispatch` with `run_experimental_rattle_docker: true` (read-only permissions, zero secrets; tight on 4 vCPU / 16 GB RAM / 14 GB SSD). Avoid `rattle build --unproved`, which skips verification.

## Running `scripts/verify_on_linux.sh`

```bash
RATTLE_ROOT="$HOME/src/rattle" ./scripts/verify_on_linux.sh
```

The script leaves tracked files untouched and runs six steps.

1. Builds and proves `//:merit_clear` and `//:merit_clear_cli` (`o3 = True`).
2. Runs `bazel test --test_output=all //:merit_clear_tests`.
3. Runs `bazel-bin/merit_clear_cli` and checks exact output for `negative_price_wind` (`10000`, `-3000`), `marginal_tie_partial` (`5000`, `4500`), and `no_cross` (`0`, `None`), each with `verify_clearing=true`.
4. Fails if any emitted `bazel-bin/*.verdict.axioms` file is non-empty (none are expected while `BUILD.bazel` has zero `axioms` and no FFI).
5. Copies the repo to a temp directory, flips `if bids[bi].price_ticks < asks[ai].price_ticks {` to `<=` in `src/lib.rt`, and asserts `bazel build //:merit_clear` rejects it.
6. Rebuilds `//:merit_clear` with `--action_env="ANTT_CACHE_DIR=$FRESH_CACHE"` using a fresh `mktemp -d` directory (and notes if standalone `antt-core` is absent from `PATH`).

## First-run debugging loop

Expect small generated-name mismatches on the first live build. Inspect them with:

```bash
bazel run --override_module=rattle="$RATTLE_ROOT/rattle" //:merit_clear.dev
```

Align the `now.*` field names and loop labels in `proofs/Invariants.antt`, confirm imported lemma names in `proofs/Lib.antt` (`auto`, `signed`, `append-nil`, `append_assoc`, `take_next`), add explicit `needs.<fn>-*` proofs for any obligations `default_tactic` misses (never `sorry`, custom axioms, or `proved = False`), and check whether the three `#[partial]` tests inside `#![total]` need `unproved_tests` or a separate test crate. Once all six steps pass, record the commit SHA, machine specs, and `verdict.axioms` result in `README.md`.
