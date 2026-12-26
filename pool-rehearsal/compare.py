import json
import sys
from pathlib import Path

from audit import check, require
from policy import WEEK, combine, expected, verdict

DAY = 86400


def contiguous(rows, now):
    groups = {}
    for row in rows:
        age = now - row["n_time"]
        day, offset = divmod(age, DAY)
        if not 0 <= age < WEEK or min(offset, DAY - offset) <= 15:
            raise ValueError("uncertain time boundary")
        groups.setdefault(day, []).append(row)
    selected = []
    for day in range(7):
        if day not in groups:
            break
        selected.extend(groups[day])
    return selected


def compare(records):
    tested = 0
    different = []
    for row in records:
        if row["version"] != "2.7.0" or not row.get("wire"):
            continue
        rows = row["offline"]
        require(
            verdict({**row, "shares": rows}) in ("MATCH", "SPLIT_MISMATCH"), "ledger"
        )
        total = row["reward"]
        full = expected(rows, total)
        daily = expected(contiguous(rows, row["observed_at"]), total)
        if full != daily:
            different.append(row["case"])
        require(daily == combine(row["wire"]), row["case"])
        tested += 1
    require(
        tested == 14 and set(different) == {"h49", "only_a49", "upgrade", "restart"},
        "policy cases",
    )
    print(
        f"v2.7.0   retained={tested - len(different)}/{tested}   stop_at_empty_day={tested}/{tested}"
    )
    print("different", ", ".join(different))


if __name__ == "__main__":
    cases = [json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines()]
    check(cases)
    compare(cases)
