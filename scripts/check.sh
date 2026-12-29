#!/bin/bash
# Run all quality checks without modifying files.
# Every check runs even if an earlier one fails; exits 1 if any failed.
cd "$(dirname "$0")/.." || exit 1

failed=0

echo "== Formatting (black) =="
uv run black --check --diff . || {
    echo "Run ./scripts/format.sh to fix formatting."
    failed=1
}

echo
echo "== Tests (pytest) =="
uv run pytest backend/tests || failed=1

echo
if [ "$failed" -eq 0 ]; then
    echo "All checks passed."
else
    echo "Some checks failed."
fi
exit "$failed"
