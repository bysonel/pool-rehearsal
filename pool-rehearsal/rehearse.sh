#!/bin/sh
set -eu
cd "$(dirname "$0")"
mkdir -p .evidence
output=$(mktemp .evidence/records.XXXXXX)
./lab.sh > "$output"
python3 -B audit.py "$output" --check
mv "$output" .evidence/replay.jsonl
