import struct
import sys
import time
from pathlib import Path

from rocksdict import Options, Rdict

directory, *entries = sys.argv[1:]
if Path(directory).resolve().parent.parent != Path("/tmp") or Path(directory).exists():
    raise ValueError("new fixture directory required")
opts = Options(raw_mode=True)
opts.create_if_missing(True)
opts.create_missing_column_families(True)
db = Rdict(directory, opts, {name: opts for name in ["user", "user_index", "share"]})
users = db.get_column_family("user")
index = db.get_column_family("user_index")
shares = db.get_column_family("share")
now = int(time.time())
for seq, entry in enumerate(entries):
    uid_text, address, timestamp, weight = entry.split(",")
    user = int(uid_text)
    address = address.encode()
    uid = user.to_bytes(8, "big")
    index[address] = uid
    users[uid] = (
        struct.pack("<QB", user, len(address))
        + address
        + struct.pack("<Q", now - 6 * 86400)
    )
    stamp = int(timestamp)
    key = struct.pack(">QQQ", stamp * 1000000, user, seq)
    value = (
        struct.pack("<QQQ", user, int(weight), stamp)
        + b"\x02ab\x0800000000\x08"
        + f"{seq:08x}".encode()
    )
    shares[key] = value
users.flush()
index.flush()
shares.flush()
shares.close()
db.close()
