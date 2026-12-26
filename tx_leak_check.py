#!/usr/bin/env python3
r"""tx_leak_check.py: look for details that should NOT be in a transaction's public data.

Fetches one transaction and its receipt over standard JSON-RPC, then searches the calldata,
log topics and log data for the addresses, amounts and text you name. It only reads from
the chain. Python 3.8+, standard library only.

If the RPC knows the transaction but returns no receipt, the script asks for the logs another
way (eth_getBlockReceipts, then eth_getLogs for the block, by hash and by number). If the logs cannot be fetched at
all, it still searches the calldata and says plainly that the logs were NOT checked.

What it shows: whether your plain-text details are in the public record.
What it cannot show: what an encrypted payload contains. Only the key holder can read that.

Example:
  python3 tx_leak_check.py --rpc RPC_URL --tx 0xTXHASH \
      --address 0xYourAddress --address 0xRecipientAddress \
      --amount 1:6 --amount 1:18 --text recipientusername

Run it first on a shield or unshield, where your address and amount ARE public. It should
find them. That positive control shows your inputs are right before you trust a "not found".
Add --json to save a machine-readable report next to your screenshots.
"""
import argparse
import json
import sys
import urllib.request
from decimal import Decimal, InvalidOperation, getcontext

getcontext().prec = 80
HEX = set("0123456789abcdef")


def rpc(url, method, params):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json", "User-Agent": "tx-leak-check/1.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            out = json.load(resp)
    except Exception as exc:
        sys.exit(f"Could not reach the RPC ({method}): {exc}")
    if out.get("error"):
        sys.exit(f"RPC error from {method}: {out['error']}")
    return out.get("result")


def rpc_soft(url, method, params):
    """Like rpc(), but returns None instead of exiting when the node refuses or fails."""
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json", "User-Agent": "tx-leak-check/1.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            out = json.load(resp)
    except Exception:
        return None
    if out.get("error"):
        return None
    return out.get("result")


def fetch_receipt(url, tx_hash, tx):
    """Return (receipt_like_dict_or_None, source_name)."""
    receipt = rpc(url, "eth_getTransactionReceipt", [tx_hash])
    if receipt:
        return receipt, "eth_getTransactionReceipt"
    want = tx_hash.lower()
    block = tx.get("blockNumber")
    if block:
        res = rpc_soft(url, "eth_getBlockReceipts", [block])
        if isinstance(res, list):
            for r in res:
                if str(r.get("transactionHash", "")).lower() == want:
                    return r, "eth_getBlockReceipts"
    filters = []
    if tx.get("blockHash"):
        filters.append(({"blockHash": tx["blockHash"]}, "eth_getLogs (by block hash)"))
    if block:
        filters.append(({"fromBlock": block, "toBlock": block}, "eth_getLogs (by block number)"))
        if tx.get("to"):
            filters.append(({"fromBlock": block, "toBlock": block, "address": tx["to"]}, "eth_getLogs (block number + contract)"))
    for flt, name in filters:
        res = rpc_soft(url, "eth_getLogs", [flt])
        if isinstance(res, list):
            logs = [lg for lg in res if str(lg.get("transactionHash", "")).lower() == want]
            if logs:
                return {"logs": logs, "status": None, "gasUsed": None}, name
    return None, None


def clean(h):
    h = (h or "").lower()
    return h[2:] if h.startswith("0x") else h


def to_int(h):
    return int(h, 16) if h else 0


def find_aligned(hay, needle):
    """Byte-aligned matches only (even hex offsets), returned as byte offsets."""
    hits, i = [], hay.find(needle)
    while i != -1:
        if i % 2 == 0:
            hits.append(i // 2)
        i = hay.find(needle, i + 1)
    return hits


def build_needles(args):
    needles = []  # (label, hex string)
    for a in args.address:
        h = clean(a)
        if len(h) != 40 or not set(h) <= HEX:
            sys.exit(f"Not a 20-byte address: {a}")
        needles.append((f"address {a}", h))
    for a in args.amount:
        try:
            value, decimals = a.rsplit(":", 1)
            scaled = Decimal(value) * (Decimal(10) ** int(decimals))
            if scaled != scaled.to_integral_value() or scaled < 0:
                raise ValueError
            n = int(scaled)
        except (ValueError, InvalidOperation):
            sys.exit(f"Amounts are VALUE:DECIMALS, for example 2.5:6. Got: {a}")
        bare = format(n, "x")
        if len(bare) % 2:
            bare = "0" + bare
        needles.append((f"amount {a} as a 32-byte word", bare.zfill(64)))
        needles.append((f"amount {a} as bare hex 0x{bare}", bare))
    for t in args.text:
        needles.append((f'text "{t}"', t.encode().hex()))
    for x in args.hex:
        h = clean(x)
        if not h or len(h) % 2 or not set(h) <= HEX:
            sys.exit(f"--hex needs whole bytes of hex digits. Got: {x}")
        needles.append((f"hex 0x{h[:16]}{'...' if len(h) > 16 else ''}", h))
    return needles


def fields(tx, receipt):
    out = {
        "tx.from": clean(tx.get("from")),
        "tx.to": clean(tx.get("to")),
        "tx.input": clean(tx.get("input")),
    }
    for i, log in enumerate(receipt.get("logs", [])):
        out[f"log[{i}].address"] = clean(log.get("address"))
        for j, topic in enumerate(log.get("topics", [])):
            out[f"log[{i}].topic[{j}]"] = clean(topic)
        out[f"log[{i}].data"] = clean(log.get("data"))
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--rpc", required=True, help="JSON-RPC URL of the chain")
    p.add_argument("--tx", required=True, help="transaction hash")
    p.add_argument("--address", action="append", default=[], help="20-byte address to look for (repeatable)")
    p.add_argument("--amount", action="append", default=[], help="VALUE:DECIMALS, e.g. 2.5:6 (repeatable)")
    p.add_argument("--text", action="append", default=[], help="plain text such as a username (repeatable)")
    p.add_argument("--hex", action="append", default=[], help="raw hex bytes to look for (repeatable)")
    p.add_argument("--json", action="store_true", help="print a JSON report instead of text")
    args = p.parse_args()

    needles = build_needles(args)
    if not needles:
        sys.exit("Give at least one --address, --amount, --text or --hex.")

    tx = rpc(args.rpc, "eth_getTransactionByHash", [args.tx])
    if not tx:
        sys.exit("Transaction not found on this RPC (wrong chain, or not indexed yet).")
    receipt, receipt_source = fetch_receipt(args.rpc, args.tx, tx)
    logs_checked = receipt is not None
    if not logs_checked:
        receipt = {"logs": []}
        print(
            "WARNING: this RPC knows the transaction but returns no receipt and no logs for it.\n"
            "         Only the calldata, from and to were searched. Log topics and log data were NOT checked.\n",
            file=sys.stderr,
        )

    haystacks = fields(tx, receipt)
    searched = sum(len(v) for v in haystacks.values())
    results = []
    for label, h in needles:
        found = [
            {"field": name, "byte_offset": off}
            for name, hay in haystacks.items()
            for off in find_aligned(hay, h)
        ]
        results.append(
            {
                "needle": label,
                "found": found,
                "coincidence_chance": min(1.0, (searched / 2) * 2.0 ** (-4 * len(h))),
            }
        )

    logs = receipt.get("logs", [])
    meta = {
        "tx": args.tx,
        "block": to_int(tx.get("blockNumber")),
        "status": (
            "success" if receipt.get("status") in ("0x1", 1)
            else f"status {receipt.get('status')}" if receipt.get("status") is not None
            else "status unknown"
        ) if logs_checked else "status unknown (no receipt)",
        "from": tx.get("from"),
        "to": tx.get("to"),
        "value_wei": to_int(tx.get("value")),
        "gas_used": to_int(receipt.get("gasUsed")) if receipt.get("gasUsed") else None,
        "input_bytes": len(clean(tx.get("input"))) // 2,
        "logs": len(logs),
        "logs_checked": logs_checked,
        "receipt_source": receipt_source,
        "log_emitters": sorted({log.get("address") for log in logs}),
    }

    if args.json:
        print(json.dumps({"meta": meta, "searched_hex_chars": searched, "results": results}, indent=2))
        return

    print(f"Transaction {args.tx}")
    gas_txt = meta["gas_used"] if meta["gas_used"] is not None else "n/a"
    print(f"  block {meta['block']}  {meta['status']}  gas used {gas_txt}")
    print(f"  from {meta['from']}")
    print(f"  to   {meta['to']}  value {meta['value_wei']} wei")
    if logs_checked:
        print(f"  calldata {meta['input_bytes']} bytes, {meta['logs']} logs from {len(meta['log_emitters'])} contracts (via {receipt_source})")
    else:
        print(f"  calldata {meta['input_bytes']} bytes, logs NOT AVAILABLE from this RPC")
    print(f"  searched {searched} hex characters\n")
    hits = 0
    for r in results:
        if r["found"]:
            hits += 1
            where = "; ".join(f"{f['field']} @ byte {f['byte_offset']}" for f in r["found"][:6])
            note = ""
            if r["coincidence_chance"] > 1e-6:
                note = f"  (short pattern: ~{r['coincidence_chance']:.2%} chance this is coincidence)"
            print(f"FOUND      {r['needle']}\n           {where}{note}")
        else:
            print(f"not found  {r['needle']}")
    print()
    if hits:
        print(
            f"{hits} of {len(results)} patterns appear in plain text. Expected for a shield or "
            "unshield; for a private send or swap, look closely."
        )
    elif logs_checked:
        print(
            "None of your patterns appear in plain text in the calldata or logs. This checks "
            "plaintext only: encrypted data can still hold them for the key holder."
        )
    else:
        print(
            "None of your patterns appear in plain text in the calldata, from or to. The logs "
            "were NOT checked because this RPC returned no receipt. This checks plaintext only: "
            "encrypted data can still hold them for the key holder."
        )
    if not logs_checked:
        print("Note: log topics and log data were not searched. Check them on the explorer's Logs tab.")


if __name__ == "__main__":
    main()
