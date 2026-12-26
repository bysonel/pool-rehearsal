#!/bin/sh
set -eu
cd "$(dirname "$0")"
runner=$PWD
cd ../pool-rehearsal
(cd .evidence/assets && shasum -a 256 -c ../../pins.txt >/dev/null)
exec docker run --platform linux/arm64 --rm --ulimit core=0 --network none --read-only --user 65534:65534 \
  --cap-drop ALL --security-opt no-new-privileges --tmpfs /tmp:rw,exec,size=512m,mode=1777 \
  --pids-limit 380 --memory 1500m --cpus 2 -w /tmp \
  -v "$PWD:/lab:ro" -v "$runner/history.py:/check.py:ro" -e PYTHONPATH=/tmp/packages:/lab -e PYTHONDONTWRITEBYTECODE=1 \
  python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 sh -ec '
    python -m zipfile -e /lab/.evidence/assets/data/rocksdict*.whl packages
    python -m zipfile -e /lab/.evidence/assets/data/python_bitcoinlib*.whl packages
    exec python -B /check.py "$@"' run "$@"
