import json
import sys
from collections import Counter
from pathlib import Path

from policy import BOOT, A, B, combine, verdict

EXPECTED = {
    "MATCH": "new migrated only_b h23 h25 bridge recovered split_page fixed_gap",
    "SPLIT_MISMATCH": "old restored h49 only_a49 populated upgrade restart backup",
    "INCOMPATIBLE": "rollback reverse",
    "INCOMPLETE": "same_second",
    "AUTH_REJECTED": "no_mode",
    "NO_LISTENER_IN_WINDOW": "inherited",
}
LABELS = {key: status for status, group in EXPECTED.items() for key in group.split()}


def require(condition, name):
    if not condition:
        raise ValueError(name)


def check(all_rows):
    cases = {r["case"]: r for r in all_rows}
    require(len(cases) == len(all_rows) and set(cases) == set(LABELS), "case list")
    for name, r in cases.items():
        require(verdict(r) == LABELS[name], f"{name} {verdict(r)}")
        if r.get("wire") and r["version"] == "2.7.0":
            answer = verdict(dict(r, shares=r["offline"]))
            require(
                answer == ("MATCH" if name == "same_second" else LABELS[name]),
                name + " offline",
            )
        if name not in ("rollback", "reverse"):
            require(r["health"] == "OK" and r["exit"] == 0, name + " health")

    def outputs(name):
        return combine(cases[name]["wire"])

    require(
        cases["h49"]["metrics"] == cases["only_b"]["metrics"],
        "indistinguishable metrics",
    )
    require(outputs("h49") == outputs("only_b") == {B: 5000000000}, "gap")
    require(outputs("only_a49") == {BOOT: 5000000000}, "inactive")
    for name in ("h23", "h25", "bridge", "recovered"):
        require(outputs(name) == {A: 1250000000, B: 3750000000}, name + " 25%")
    for name in ("split_page", "same_second"):
        row = cases[name]
        require(
            len(row["default"]) == 100
            and {s["user_id"] for s in row["default"]} == {1001},
            "truncated",
        )
        require(
            len(row["offline"]) == 101
            and outputs(name) == {A: 2500000000, B: 2500000000},
            name,
        )
    require(
        len(cases["split_page"]["shares"]) == 101
        and cases["same_second"]["shares"] is None,
        "range split",
    )
    for name in ("upgrade", "restart", "backup"):
        require(
            cases["populated"]["shares"] == cases[name]["shares"]
            and len(cases[name]["shares"]) == 2,
            name + " records",
        )
    require(
        outputs("backup") == outputs("populated")
        and outputs("restored") == outputs("old"),
        "restore",
    )
    require(
        outputs("upgrade") == outputs("restart") == {B: 5000056400}, "migrated split"
    )
    require(outputs("fixed_gap") == {A: 1250014100, B: 3750042300}, "four transactions")
    require(
        outputs("new") == outputs("migrated") == {BOOT: 5000056400}, "new bootstrap"
    )
    require(
        outputs("old")
        == {A: 50000564, "tb1qx6e0gj7q7xurl08cwnpmeve6w6zf4tw6vfwe3f": 4950055836},
        "issue 44",
    )
    counts = Counter(verdict(r) for r in all_rows)
    healthy = sum(r.get("health") == "OK" for r in all_rows)
    wire = sum("wire" in r for r in all_rows)
    offline = sum("offline" in r for r in all_rows)
    require((healthy, wire, offline) == (20, 18, 14), "coverage")
    print(f"cases={len(cases)} health_ok={healthy} wire={wire} offline={offline}")
    print(" ".join(f"{k}={counts[k]}" for k in sorted(counts)))

    def fraction(name):
        return outputs(name).get(A, 0) * 100 // cases[name]["reward"]

    print(
        "A share   "
        + "   ".join(
            f"{name}={fraction(name)}%"
            for name in ("h23", "h25", "h49", "bridge", "recovered")
        )
    )
    print("101 rows   one page=100   split=101   same second=INCOMPLETE   offline=101")
    print(
        "rollback   converted=INCOMPATIBLE   backup=STARTED   original allocation reproduced"
    )


if __name__ == "__main__":
    rows = [json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines()]
    if sys.argv[2:] == ["--check"]:
        check(rows)
    elif len(sys.argv) in (3, 4):
        (row,) = [r for r in rows if r["case"] == sys.argv[2]]
        if len(sys.argv) == 4:
            require(sys.argv[3] == "--offline", "option")
            row["shares"] = row.get("offline")
        status = verdict(row)
        print(row["case"], "offline" if len(sys.argv) == 4 else "api", status)
        if status in ("SPLIT_MISMATCH", "MATCH"):
            from policy import expected

            wanted = expected(row["shares"], row["reward"])
            got = combine(row["wire"])
            labels = {A: "A", B: "B", BOOT: "bootstrap"}
            for address in sorted(wanted.keys() | got.keys()):
                print(
                    labels.get(address, "other"),
                    "expected",
                    wanted.get(address, 0),
                    "observed",
                    got.get(address, 0),
                )
        sys.exit(
            0 if status == "MATCH" else 2 if status in ("INCOMPLETE", "UNKNOWN") else 1
        )
    else:
        raise SystemExit("audit.py FILE CASE [--offline] | audit.py FILE --check")
