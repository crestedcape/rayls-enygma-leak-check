#!/usr/bin/env python3
"""Tests for tx_leak_check.py, run against a mock JSON-RPC server with known contents.

No network and no real chain: the server hands back three made-up transactions.
  shield : address, amount and a username are in plain text (the positive control)
  private: random bytes that contain none of them
  odd    : the address sits on a half-byte offset, so it must not count as a match
Run:  python3 test_tx_leak_check.py
"""
import json
import os
import random
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.environ.get("TX_LEAK_CHECK_SCRIPT", os.path.join(HERE, "tx_leak_check.py"))

ADDR_A = "abcdef0123456789abcdef0123456789abcdef01"  # as it appears on chain (lower case)
ADDR_A_MIXED = "AbCdEf0123456789aBcDeF0123456789ABCDEF01"  # as a wallet shows it (checksum style)
ADDR_B = "2222222222222222222222222222222222222222"
AMOUNT = 7478800  # 7.4788 with 6 decimals
AMOUNT_WORD = format(AMOUNT, "x").zfill(64)
TEXT = "alice"

HASH_SHIELD = "0x" + "c0" * 32
HASH_PRIVATE = "0x" + "a1" * 32
HASH_ODD = "0x" + "0d" * 32
HASH_MISSING = "0x" + "ff" * 32

rng = random.Random(7)


def random_hex(n_bytes, avoid):
    while True:
        h = bytes(rng.randrange(256) for _ in range(n_bytes)).hex()
        if not any(a in h for a in avoid):
            return h


AVOID = [ADDR_A, ADDR_B, AMOUNT_WORD, format(AMOUNT, "x"), TEXT.encode().hex()]

TXS = {
    HASH_SHIELD: {
        "from": "0x" + "ab" * 20,
        "to": "0x" + "cd" * 20,
        "input": "0xdeadbeef" + "0" * 24 + ADDR_A + AMOUNT_WORD + TEXT.encode().hex(),
        "logs": [
            {
                "address": "0x" + "ee" * 20,
                "topics": ["0x" + "12" * 32, "0x" + "0" * 24 + ADDR_A],
                "data": "0x" + AMOUNT_WORD,
            }
        ],
    },
    HASH_PRIVATE: {
        "from": "0x" + "ab" * 20,
        "to": "0x" + "cd" * 20,
        "input": "0x" + random_hex(900, AVOID),
        "logs": [
            {
                "address": "0x" + "ee" * 20,
                "topics": ["0x" + random_hex(32, AVOID)],
                "data": "0x" + random_hex(300, AVOID),
            }
        ],
    },
    HASH_ODD: {
        "from": "0x" + "ab" * 20,
        "to": "0x" + "cd" * 20,
        "input": "0x" + "5" + ADDR_A + "5555",  # address starts on a half-byte offset
        "logs": [],
    },
}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        tx = TXS.get(req["params"][0])
        if req["method"] == "eth_getTransactionByHash":
            result = None if tx is None else {
                "from": tx["from"], "to": tx["to"], "input": tx["input"],
                "blockNumber": "0x10", "value": "0x0",
            }
        elif req["method"] == "eth_getTransactionReceipt":
            result = None if tx is None else {"status": "0x1", "gasUsed": "0x5208", "logs": tx["logs"]}
        else:
            result = None
        body = json.dumps({"jsonrpc": "2.0", "id": req["id"], "result": result}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def run(url, *args):
    return subprocess.run([sys.executable, "-I", SCRIPT, "--rpc", url, *args], capture_output=True, text=True)


def report(url, tx, *args):
    out = run(url, "--tx", tx, "--json", *args)
    assert out.returncode == 0, out.stderr
    return {r["needle"]: r["found"] for r in json.loads(out.stdout)["results"]}


def check(name, cond):
    print(("ok    " if cond else "FAIL  ") + name)
    if not cond:
        check.failed += 1


check.failed = 0


def main():
    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}"

    args = ["--address", "0x" + ADDR_A_MIXED, "--address", "0x" + ADDR_B, "--amount", "7.4788:6", "--amount", "7.4788:18", "--text", TEXT]

    r = report(url, HASH_SHIELD, *args)
    check("positive control: finds a mixed-case address in calldata and logs", len(r[f"address 0x{ADDR_A_MIXED}"]) >= 2)
    check("positive control: finds the 6-decimal amount", len(r["amount 7.4788:6 as a 32-byte word"]) >= 1)
    check("positive control: finds the username", len(r[f'text "{TEXT}"']) == 1)
    check("negative control: other address is not found", r[f"address 0x{ADDR_B}"] == [])
    check("negative control: wrong decimals are not found", r["amount 7.4788:18 as a 32-byte word"] == [])

    r = report(url, HASH_PRIVATE, *args)
    check("private-looking transaction: nothing found", all(v == [] for v in r.values()))

    r = report(url, HASH_ODD, "--address", "0x" + ADDR_A_MIXED)
    check("half-byte offset is not counted as a match", all(v == [] for v in r.values()))

    check("bad address exits non-zero", run(url, "--tx", HASH_SHIELD, "--address", "0x1234").returncode != 0)
    check("bad amount exits non-zero", run(url, "--tx", HASH_SHIELD, "--amount", "abc").returncode != 0)
    check("no search terms exits non-zero", run(url, "--tx", HASH_SHIELD).returncode != 0)
    check("missing transaction exits non-zero", run(url, "--tx", HASH_MISSING, "--text", TEXT).returncode != 0)

    server.shutdown()
    print("\nALL TESTS PASSED" if not check.failed else f"\n{check.failed} TEST(S) FAILED")
    sys.exit(1 if check.failed else 0)


if __name__ == "__main__":
    main()
