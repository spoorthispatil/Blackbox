#!/usr/bin/env bash
# Build the sample "black box" binaries used by the demo and the tests.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p sample_programs/bin
for src in sample_programs/billing.c sample_programs/totals.c sample_programs/maximum.c; do
  name="$(basename "$src" .c)"
  gcc -O1 -o "sample_programs/bin/$name" "$src"
  echo "built sample_programs/bin/$name"
done
