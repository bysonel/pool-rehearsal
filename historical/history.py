import http.server
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from lab import BOOT, LOCAL, NEW, ROOT, RPC, A, B, sample
from policy import combine, metrics

SOURCE = "2.5.8"


def exercise(server, populated):
    path = Path("filled" if populated else "empty")
    path.mkdir()
    if populated:
        now = int(time.time())
        subprocess.run(
            [
                sys.executable,
                "/lab/fixture.py",
                path / "store.db",
                f"1000,{A},{now - 3600},1",
                f"1001,{B},{now - 60},3",
            ],
            check=True,
        )
    states = {}

    def run(label, version, source=None, config=None):
        folder = path if not source else path.with_name(path.name + label)
        if source:
            shutil.copytree(source, folder)
        r = sample(server, folder, version, config=config, weighted=True, tx=True)
        text = (folder / "out").read_text()
        r["waiting"] = "waiting before accepting stratum connections" in text
        r["failed_genesis"] = "Genesis mismatch" in text
        states[label] = r
        return folder

    run("before", SOURCE)
    run("inherited", NEW, path, SOURCE)
    changed = path.with_name(path.name + "-mode").resolve()
    changed.mkdir()
    original = (ROOT / SOURCE / "config-example.toml").read_text()
    (changed / "config-example.toml").write_text(
        original.replace("[stratum]", '[stratum]\nmode = "hydrapool"')
    )
    run("mode_only", NEW, path, str(changed))
    for key, flag in (("wait", "true"), ("ready", "false")):
        cfg = changed / "config-example.toml"
        baseline = cfg.read_text()
        cfg.write_text(
            baseline.replace("[stratum]", f"[stratum]\nwait_for_chain_sync = {flag}")
        )
        run(key, NEW, path, str(changed))
        cfg.write_text(baseline)
    migrated = run("updated", NEW, path)
    run("reverse", SOURCE, migrated)
    run("reverse_mode", SOURCE, path.with_name(path.name + "mode_only"))
    run("backup", SOURCE, path)
    return states


def require(value, label):
    if not value:
        raise RuntimeError(label)


def assess(states, populated):
    reference = states["before"]["shares"]
    require(len(reference) == (2 if populated else 0), "record count")
    if populated:
        require(
            sorted((r["user_id"], r["difficulty"]) for r in reference)
            == [(1000, 1), (1001, 3)],
            "seed",
        )
    require(
        states["inherited"]["failed_genesis"] and states["inherited"]["exit"] != 0,
        "old config",
    )
    for key in ("mode_only", "wait", "updated", "ready", "backup", "before"):
        r = states[key]
        require(
            r["health"] == "OK" and r["exit"] == 0 and r["shares"] == reference,
            key + " ledger",
        )
        if key in ("mode_only", "wait"):
            require(
                r["waiting"]
                and "ConnectionRefusedError" in r.get("error", "")
                and "wire" not in r,
                key + " waiting",
            )
        else:
            require(combine(r["wire"]) == metrics(r["metrics"]), key + " wire")
    wanted = {A: 1250014100, B: 3750042300} if populated else {BOOT: 5000056400}
    require(
        combine(states["updated"]["wire"])
        == combine(states["ready"]["wire"])
        == wanted,
        "expected split",
    )
    require(
        combine(states["backup"]["wire"])
        == combine(states["before"]["wire"])
        != wanted,
        "restore",
    )
    for key in ("reverse", "reverse_mode"):
        require(
            states[key]["exit"] != 0
            and "Column families not opened" in states[key]["log"],
            key,
        )
    print(
        "rows",
        len(reference),
        "inherited=GENESIS_MISMATCH mode_only=WAIT explicit_true=WAIT health=OK",
    )
    print(
        "wait_false=JOB example=JOB outputs",
        sorted(wanted.values()),
        "backup=ORIGINAL reverse=INCOMPATIBLE",
    )


if __name__ == "__main__":
    with http.server.ThreadingHTTPServer((LOCAL, 8332), RPC) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        for populated in (False, True):
            assess(exercise(server, populated), populated)
