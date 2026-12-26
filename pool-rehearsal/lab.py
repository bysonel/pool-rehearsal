import base64
import http.server
import json
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

import bitcoin
from bitcoin.core import CTransaction
from bitcoin.wallet import CBitcoinAddress

from policy import BOOT, WEEK, A, B, read_range

bitcoin.SelectParams("testnet")
ROOT = Path("/lab/.evidence/assets")
LOCAL = "127.0.0.1"
OLD, NEW = "2.6.0", "2.7.0"


class RPC(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        answers = {"getdifficulty": 256.0, "getblocktemplate": self.server.fixture}
        result = answers.get(req["method"])
        if result is None:
            print("rpc", req["method"], file=sys.stderr)
        data = json.dumps({"result": result, "error": None, "id": req["id"]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def api(endpoint):
    auth = base64.b64encode(b"hydrapool:hydrapool").decode()
    req = urllib.request.Request(
        f"http://{LOCAL}:46884/{endpoint}", headers={"Authorization": "Basic " + auth}
    )
    with urllib.request.urlopen(req, timeout=2) as response:
        return response.read().decode()


def job(address):
    with (
        socket.create_connection((LOCAL, 3333), timeout=4) as sock,
        sock.makefile("rb") as reader,
    ):

        def send(i, method, params):
            sock.sendall(
                (
                    json.dumps({"id": i, "method": method, "params": params}) + "\n"
                ).encode()
            )

        send(1, "mining.subscribe", ["rehearsal/1.0"])
        sub = notify = auth = None
        for _ in range(15):
            line = reader.readline(2000000)
            if not line:
                raise RuntimeError("closed")
            msg = json.loads(line)
            if msg.get("error"):
                raise RuntimeError(msg["error"])
            if msg.get("id") == 1:
                sub = msg["result"]
                send(2, "mining.authorize", [address, "x"])
            if msg.get("id") == 2:
                auth = msg["result"]
            if msg.get("method") == "mining.notify":
                notify = msg["params"]
            if sub and auth and notify:
                raw = notify[2] + sub[1] + "00" * sub[2] + notify[3]
                tx = CTransaction.deserialize(bytes.fromhex(raw))
                return [
                    (str(CBitcoinAddress.from_scriptPubKey(o.scriptPubKey)), o.nValue)
                    for o in tx.vout
                    if o.nValue
                ], raw
        raise RuntimeError("missing job")


def sample(
    server, folder, version, config=None, missing=False, tx=False, weighted=False
):
    template = "gbt_with_transactions.json" if tx else "gbt-no-transactions.json"
    server.fixture = json.loads((ROOT / "data" / template).read_text())
    if weighted or tx:
        server.fixture.update(bits="1c00ffff", target="0000000000ffff" + "0" * 50)
    folder = Path(folder).resolve()
    folder.mkdir(exist_ok=True)
    cfg = (ROOT / (config or version) / "config-example.toml").read_text()
    cfg = cfg.replace("host.docker.internal", LOCAL).replace("0.0.0.0", LOCAL)
    cfg = cfg.replace("/var/lib/hydrapool", str(folder)).replace('"main"', '"testnet4"')
    cfg = re.sub(
        r"^bootstrap_address = .*",
        f'bootstrap_address = "{BOOT}"\nfee_address = "{A}"\nfee = 100'
        if not weighted
        else f'bootstrap_address = "{BOOT}"',
        cfg,
        flags=re.MULTILINE,
    )
    if missing:
        cfg = cfg.replace('mode = "hydrapool"', "")
    conf = folder / "config.toml"
    conf.write_text(cfg)
    result = {
        "version": version,
        "config": config or version,
        "mode": 'mode = "hydrapool"' in cfg,
    }
    result.update(
        reward=server.fixture["coinbasevalue"],
        template=template,
        bits=server.fixture["bits"],
    )
    with (folder / "out").open("w+") as log:
        p = subprocess.Popen(
            [ROOT / version / "hydrapool", "-c", conf], stdout=log, stderr=log
        )
        try:
            for _ in range(80):
                if p.poll() is not None:
                    break
                try:
                    result["health"] = api("health")
                    break
                except OSError:
                    time.sleep(0.08)
            if "health" in result:
                time.sleep(0.35)
                result["metrics"] = [
                    l for l in api("metrics").splitlines() if l.startswith("coinbase_")
                ]
                default = json.loads(api("pplns_shares"))
                result["default"] = default
                now = int(time.time())
                result["observed_at"] = now

                def fetch(lo, hi):
                    return json.loads(
                        api(f"pplns_shares?start_time={lo}&end_time={hi}&limit=100")
                    )

                result["shares"] = (
                    read_range(fetch, now - WEEK, now)
                    if len(default) >= 100
                    else default
                )
                for retry in range(12):
                    try:
                        result["wire"], result["raw"] = job(A)
                        break
                    except ConnectionRefusedError:
                        if retry == 11:
                            raise
                        time.sleep(0.15)
                job(B)
                result["metrics"] = [
                    l for l in api("metrics").splitlines() if l.startswith("coinbase_")
                ]
        except (OSError, ValueError, RuntimeError) as err:
            result["error"] = repr(err)
        finally:
            if p.poll() is None:
                p.send_signal(signal.SIGINT)
                try:
                    p.wait(5)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait()
            result["exit"] = p.returncode
            log.seek(0)
            if "wire" not in result or p.returncode:
                result["log"] = log.read()[-1300:]
    return result


def capture(server):
    def take(name, version=NEW, *, parent=None, records=None, **kwargs):
        folder = Path(name)
        if parent:
            shutil.copytree(parent, folder)
        if records is not None:
            epoch = int(time.time())
            records = list(records)
            folder.mkdir()
            rows = [
                f"{uid},{address},{epoch - age},{weight}"
                for uid, address, age, weight in records
            ]
            subprocess.run(
                [sys.executable, "/lab/fixture.py", str(folder / "store.db"), *rows],
                check=True,
            )
            (folder / "seed.json").write_text(
                json.dumps(
                    [
                        [uid, epoch - age, w, f"{i:08x}"]
                        for i, (uid, _, age, w) in enumerate(records)
                    ]
                )
            )
        result = sample(server, folder, version, **kwargs)
        seed = folder / "seed.json"
        result["seed"] = json.loads(seed.read_text()) if seed.exists() else []
        if version == NEW and result.get("wire"):
            snapshot = folder.with_name(name + "_offline")
            shutil.copytree(folder / "store.db", snapshot)
            cli = subprocess.run(
                [
                    ROOT / version / "hydrapool_cli",
                    "--db-path",
                    snapshot,
                    "pplns-shares",
                    "--limit",
                    "1024",
                ],
                capture_output=True,
                check=False,
                text=True,
                timeout=12,
            )
            if cli.returncode == 0:
                result["offline"] = json.loads(cli.stdout)
            else:
                result["offline_error"] = cli.stderr[-250:]
        result.update(case=name, parent=parent)
        print(json.dumps(result), flush=True)

    take("old", OLD, tx=True)
    take("new", tx=True)
    take("inherited", config="2.5.8", tx=True)
    take("no_mode", missing=True, tx=True)
    take("migrated", parent="old", config=OLD, tx=True)
    take("rollback", OLD, parent="migrated", tx=True)
    take("restored", OLD, parent="old", tx=True)
    recent = (1001, B, 60, 3)

    def first(hours):
        return (1000, A, hours * 3600, 1)

    for name, rows in [
        ("only_b", [recent]),
        ("h23", [first(23), recent]),
        ("h25", [first(25), recent]),
        ("h49", [first(49), recent]),
        ("bridge", [first(49), (1001, B, 25 * 3600, 1), (1001, B, 60, 2)]),
        ("recovered", [first(23), recent]),
        ("only_a49", [first(49)]),
    ]:
        take(name, records=rows, weighted=True)
    take(
        "split_page",
        records=[(1000, A, 600, 100)] + [(1001, B, 60 + i, 1) for i in range(100)],
        weighted=True,
    )
    take(
        "same_second",
        records=[(1000, A, 60, 100)] + [(1001, B, 60, 1)] * 100,
        weighted=True,
    )
    take("populated", OLD, records=[first(49), recent], weighted=True, tx=True)
    take("upgrade", parent="populated", weighted=True, tx=True)
    take("restart", parent="upgrade", weighted=True, tx=True)
    take("reverse", OLD, parent="upgrade", weighted=True, tx=True)
    take("backup", OLD, parent="populated", weighted=True, tx=True)
    take("fixed_gap", records=[first(25), recent], weighted=True, tx=True)


if __name__ == "__main__":
    with http.server.ThreadingHTTPServer((LOCAL, 8332), RPC) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        capture(server)
