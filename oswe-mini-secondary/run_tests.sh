#!/usr/bin/env bash
set -eu
here=$(dirname "$0")
mkdir -p "$here/results" "$here/logs"
pytest -q tests | tee "$here/logs/pytest.log"
ret=${PIPESTATUS[0]:-0}
echo "pytest exit=${ret}" > "$here/results/pytest_result.txt"
exit $ret
