#!/usr/bin/env python3
"""Break tx_leak_check.py on purpose, six ways, and confirm the tests notice each break.

If a test run still passes on a broken copy, the tests are too weak and this prints a failure.
Run:  python3 mutation_check.py
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = open(os.path.join(HERE, "tx_leak_check.py")).read()
TEST = os.path.join(HERE, "test_tx_leak_check.py")

MUTATIONS = [
    ("search never matches anything", "hits, i = [], hay.find(needle)", "hits, i = [], -1"),
    ("search matches everything", "    return hits", "    return [0]"),
    ("half-byte matches are accepted", "if i % 2 == 0:", "if True:"),
    ("amount scaled by the wrong power of ten", "Decimal(10) ** int(decimals)", "Decimal(10) ** (int(decimals) - 1)"),
    ("log data is not searched", 'enumerate(receipt.get("logs", []))', "enumerate([])"),
    ("upper-case addresses are not lower-cased", 'h = (h or "").lower()', 'h = (h or "")'),
]


def main():
    missed = 0
    for name, old, new in MUTATIONS:
        if SOURCE.count(old) != 1:
            sys.exit(f"Cannot apply mutation '{name}': expected one match, found {SOURCE.count(old)}")
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "tx_leak_check.py")
            with open(path, "w") as f:
                f.write(SOURCE.replace(old, new))
            env = dict(os.environ, TX_LEAK_CHECK_SCRIPT=path)
            run = subprocess.run([sys.executable, "-I", TEST], capture_output=True, text=True, env=env)
        caught = run.returncode != 0
        missed += not caught
        print(("caught  " if caught else "MISSED  ") + name)
    print(f"\n{len(MUTATIONS) - missed} of {len(MUTATIONS)} deliberate breaks were caught.")
    sys.exit(1 if missed else 0)


if __name__ == "__main__":
    main()
