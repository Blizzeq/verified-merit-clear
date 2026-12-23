#!/usr/bin/env bash
# Runs Rattle + AnTT verification on x86-64 Linux without modifying tracked files.
# Usage: RATTLE_ROOT=/path/to/anthropics/rattle ./scripts/verify_on_linux.sh

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RATTLE_ROOT="${RATTLE_ROOT:-}"

fail() {
    echo "ERROR: $*" >&2
    exit 1
}

info() {
    echo "==> $*"
}

if [[ "$(uname -s)" != "Linux" || "$(uname -m)" != "x86_64" ]]; then
    fail "Rattle verification requires x86_64 Linux (got $(uname -s) $(uname -m)). See docs/RUN_ON_LINUX.md."
fi

if [[ -z "$RATTLE_ROOT" ]]; then
    fail "Set RATTLE_ROOT to your bootstrapped anthropics/rattle checkout (the directory containing rattle/ and antt/)."
fi

if [[ ! -f "$RATTLE_ROOT/rattle/bazel/rules.bzl" ]]; then
    fail "Expected $RATTLE_ROOT/rattle/bazel/rules.bzl to exist."
fi

BAZEL_BIN="${BAZEL_BIN:-bazel}"
if ! command -v "$BAZEL_BIN" >/dev/null 2>&1; then
    if command -v bazelisk >/dev/null 2>&1; then
        BAZEL_BIN="bazelisk"
    else
        fail "Neither bazel nor bazelisk found in PATH."
    fi
fi

BAZEL_BASE_ARGS=("--override_module=rattle=$RATTLE_ROOT/rattle")
BAZEL_OVERRIDE_ARGS=("${BAZEL_BASE_ARGS[@]}")
if [[ -n "${BAZEL_DISK_CACHE:-}" ]]; then
    mkdir -p "$BAZEL_DISK_CACHE"
    BAZEL_OVERRIDE_ARGS+=("--disk_cache=$BAZEL_DISK_CACHE")
fi

info "Using Bazel: $($BAZEL_BIN --version)"
info "Using Rattle root: $RATTLE_ROOT/rattle"

cd "$REPO_ROOT"

info "Step 1/6: Building and proving //:merit_clear and O3 //:merit_clear_cli"
"$BAZEL_BIN" build "${BAZEL_OVERRIDE_ARGS[@]}" //:merit_clear //:merit_clear_cli

info "Step 2/6: Running Rattle unit test suite (//:merit_clear_tests)"
"$BAZEL_BIN" test "${BAZEL_OVERRIDE_ARGS[@]}" --test_output=all //:merit_clear_tests

info "Step 3/6: Running verified O3 CLI binary"
ls -lh "$REPO_ROOT/bazel-bin/merit_clear_cli"
if command -v file >/dev/null 2>&1; then
    file "$REPO_ROOT/bazel-bin/merit_clear_cli" || true
fi
CLI_OUT="$("$REPO_ROOT/bazel-bin/merit_clear_cli")"
echo "$CLI_OUT"
echo "$CLI_OUT" | grep -q "negative_price_wind: cleared_qty=10000 clearing_price_ticks=-3000 verify_clearing=true" \
    || fail "Unexpected negative_price_wind output from merit_clear_cli"
echo "$CLI_OUT" | grep -q "marginal_tie_partial: cleared_qty=5000 clearing_price_ticks=4500 verify_clearing=true" \
    || fail "Unexpected marginal_tie_partial output from merit_clear_cli"
echo "$CLI_OUT" | grep -q "no_cross: cleared_qty=0 clearing_price_ticks=None verify_clearing=true" \
    || fail "Unexpected no_cross output from merit_clear_cli"

info "Step 4/6: Checking for unexpected axioms in bazel-bin/*.axioms"
AXIOM_FOUND=0
while IFS= read -r af; do
    AXIOM_FOUND=1
    echo "Inspecting $af:"
    cat "$af"
    if [[ -s "$af" ]]; then
        fail "Non-empty axioms file found: $af (expected zero axioms)"
    fi
done < <(find "$REPO_ROOT/bazel-bin" -maxdepth 4 \( -name '*.verdict.axioms' -o -name '*.axioms' \) 2>/dev/null | sort || true)
if [[ "$AXIOM_FOUND" == "0" ]]; then
    echo "No *.axioms files emitted (expected when BUILD.bazel declares zero axioms)."
fi
find "$REPO_ROOT/bazel-bin" -maxdepth 3 \( -name '*.theorem' -o -name '*.verdict' \) 2>/dev/null | sort | head -n 20 || true

info "Step 5/6: Negative mutation check (planting off-by-one bug in temp workspace)"
MUT_DIR="$(mktemp -d)"
MUT_LOG="$(mktemp)"
FRESH_CACHE=""
cleanup() {
    rm -rf "$MUT_DIR" "$MUT_LOG" ${FRESH_CACHE:+"$FRESH_CACHE"}
}
trap cleanup EXIT

cp -R "$REPO_ROOT/." "$MUT_DIR/"
rm -rf "$MUT_DIR/bazel-"* "$MUT_DIR/.git" 2>/dev/null || true

# Flip `<` to `<=` so equal-price marginal orders stop clearing (should fail proof).
NEEDLE='if bids[bi].price_ticks < asks[ai].price_ticks {'
REPL='if bids[bi].price_ticks <= asks[ai].price_ticks {'
MATCH_COUNT="$(grep -Fc "$NEEDLE" "$MUT_DIR/src/lib.rt")"
if [[ "$MATCH_COUNT" != "1" ]]; then
    fail "Expected exactly 1 occurrence of mutation needle, found $MATCH_COUNT"
fi
sed -i 's/if bids\[bi\]\.price_ticks < asks\[ai\]\.price_ticks {/if bids[bi].price_ticks <= asks[ai].price_ticks {/' "$MUT_DIR/src/lib.rt"
grep -Fq "$REPL" "$MUT_DIR/src/lib.rt" || fail "Mutation replacement failed"

if (cd "$MUT_DIR" && "$BAZEL_BIN" build "${BAZEL_OVERRIDE_ARGS[@]}" //:merit_clear >"$MUT_LOG" 2>&1); then
    cat "$MUT_LOG" >&2 || true
    fail "Negative mutation check FAILED: proof accepted planted off-by-one bug!"
elif grep -Eq "Checking the theorem of //:merit_clear(\.tests)? failed|has goals that its tactic doesn't prove|proof error|error:.*clear" "$MUT_LOG"; then
    echo "Negative mutation check PASSED: prover rejected planted off-by-one bug."
    grep -Em 5 "Checking the theorem of //:merit_clear|has goals that its tactic doesn't prove|proof error|error:" "$MUT_LOG" || true
else
    cat "$MUT_LOG" >&2 || true
    fail "Negative mutation check failed for an unexpected reason (not a proof rejection)."
fi

info "Step 6/6: Independent AnTT recheck on a fresh ANTT_CACHE_DIR (no --disk_cache)"
FRESH_CACHE="$(mktemp -d)"
if ANTT_BIN="$(command -v antt-core || command -v antt || true)" && [[ -n "$ANTT_BIN" ]]; then
    echo "Found AnTT binary: $ANTT_BIN"
    "$BAZEL_BIN" build "${BAZEL_BASE_ARGS[@]}" --action_env="ANTT_CACHE_DIR=$FRESH_CACHE" //:merit_clear
    echo "Fresh-cache rebuild completed with standalone AnTT present on PATH."
else
    echo "SKIPPED standalone antt-core invocation (binary not in PATH); running Bazel without --disk_cache and with --action_env ANTT_CACHE_DIR."
    "$BAZEL_BIN" build "${BAZEL_BASE_ARGS[@]}" --action_env="ANTT_CACHE_DIR=$FRESH_CACHE" //:merit_clear
fi

info "ALL x86-64 Rattle verification steps completed."
