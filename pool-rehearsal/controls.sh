#!/bin/sh
set -eu
cd "$(dirname "$0")"
verify_result() {
    expected=$1
    shift
    result=0
    python3 -B audit.py .evidence/replay.jsonl "$@" || result=$?
    test "$expected" = "$result"
}
verify_result 0 h25
verify_result 1 h49
verify_result 0 bridge
verify_result 2 same_second
verify_result 0 same_second --offline
verify_result 1 reverse
verify_result 1 backup
