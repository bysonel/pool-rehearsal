import re
from collections import Counter

BOOT = "tb1qyazxde6558qj6z3d9np5e6msmrspwpf6k0qggk"
A = "tb1q3udk7r26qs32ltf9nmqrjaaa7tr55qmkk30q5d"
B = "tb1q5fyv7tue73y4zxezh2c685qpwx0cfngfxlrgxh"
USERS = {1000: A, 1001: B}
WEEK = 7 * 86400


def read_range(fetch, start, end):
    rows = fetch(start, end)
    if len(rows) > 100 or any(not start <= r["n_time"] <= end for r in rows):
        raise ValueError("range")
    if len(rows) < 100:
        return rows
    if start == end:
        return None
    mid = (start + end) // 2
    left = read_range(fetch, start, mid)
    if left is None:
        return None
    right = read_range(fetch, mid + 1, end)
    return None if right is None else left + right


def expected(rows, reward):
    if not rows:
        return {BOOT: reward}
    weights = Counter()
    seen = set()
    for row in rows:
        identity = tuple(
            row[k] for k in ("user_id", "n_time", "job_id", "nonce", "extranonce2")
        )
        weight = row["difficulty"]
        if identity in seen or type(weight) is not int or weight <= 0:
            raise ValueError("ambiguous record")
        seen.add(identity)
        weights[USERS[row["user_id"]]] += weight
    total = sum(weights.values())
    if total >= 256 or any(reward * w % total for w in weights.values()):
        raise ValueError("unsupported policy")
    return {a: reward * w // total for a, w in weights.items()}


def combine(outputs):
    result = Counter()
    for addr, amount in outputs:
        if type(amount) is not int or amount <= 0:
            raise ValueError("output")
        result[addr] += amount
    return dict(result)


def metrics(lines):
    values = []
    totals = []
    for line in lines:
        m = re.fullmatch(
            r'coinbase_output\{index="\d+",address="([^"]+)"\} (\d+)', line
        )
        if m:
            values.append((m[1], int(m[2])))
        elif line.startswith("coinbase_total "):
            totals.append(int(line.split()[1]))
        else:
            raise ValueError("metrics")
    if len(totals) != 1 or totals[0] != sum(v for _, v in values):
        raise ValueError("metric total")
    return combine(values)


def verdict(r):
    if (
        "Column families not opened" in r.get("log", "")
        and r.get("exit")
        and "health" not in r
    ):
        return "INCOMPATIBLE"
    if r.get("health") != "OK" or r.get("exit") != 0:
        return "UNKNOWN"
    if "error" in r or not r.get("wire"):
        if "share chain address" in r.get("error", ""):
            return "AUTH_REJECTED"
        if "ConnectionRefusedError" in r.get("error", ""):
            return "NO_LISTENER_IN_WINDOW"
        return "UNKNOWN"
    try:
        if r["bits"] != "1c00ffff" or not r["mode"] or not r["raw"]:
            return "UNKNOWN"
        wire = combine(r["wire"])
        if metrics(r["metrics"]) != wire:
            return "METRICS_DISAGREE"
        if r["shares"] is None or sorted(
            (s["user_id"], s["n_time"], s["difficulty"], s["nonce"])
            for s in r["shares"]
        ) != sorted(map(tuple, r["seed"])):
            return "INCOMPLETE"
        if sum(wire.values()) != r["reward"]:
            return "AMOUNT_MISMATCH"
        return (
            "MATCH" if wire == expected(r["shares"], r["reward"]) else "SPLIT_MISMATCH"
        )
    except (KeyError, ValueError, TypeError, IndexError):
        return "UNKNOWN"
