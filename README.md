# Is a private Rayls Enygma Public send readable in the transaction data?

A read-only script, its tests, and the raw output of my runs, made for the article
"How can I make private stablecoin payments that regulators can still audit?" (https://medium.com/@ashishhv7/how-can-i-make-private-stablecoin-payments-that-regulators-can-still-audit-895c52483b9b?sharedUserId=ashishhv7). The same script is used on a delivery-versus-payment (DvP) trade in a second article: How can institutions use DeFi and stay compliant?

Enygma Public is a testnet pilot. Rayls describes it as shielding payments from the public, not from the auditor.
This repository checks one narrow thing: whether the details of my own payments appear in plain text in the
public transaction data.

## What is here

| File | What it does |
| --- | --- |
| `tx_leak_check.py` | Fetches one transaction and its receipt over JSON-RPC and searches the calldata, log topics and log data for an address, an amount or some text. Standard library only, Python 3.8+. |
| `test_tx_leak_check.py` | Runs the script against a mock chain with known contents. A shield-style transaction must be found, a private-looking one must not. |
| `mutation_check.py` | Breaks the script six ways on purpose and confirms the tests fail each time. |
| evidence/dvp-terminal-output.txt | The full terminal output of my two DvP checks on 1 December 2026, with the figures I read from the Enygma Public app and the testnet explorer on 30 November 2026. |
| evidence/invite-terminal-output.txt | My runs of 11 December 2026 on the two transactions of one private invite (creating it and claiming it), with a control. None of the eight patterns appeared; the control was found. |
| `evidence/competitor-view-terminal-output.txt` | My runs of 19 December 2026 on one public send and one private send (made on 18 December 2026), with a control. The public send showed both addresses and the amount in plain text. None of the six patterns appeared in the private send; the control was found. |

## Run it

```
python3 tx_leak_check.py --rpc https://testnet-rpc.rayls.com/ --tx 0xTXHASH \
  --address 0xYourAddress --amount 1:18 --text recipientusername
```

The amount flag is `VALUE:DECIMALS`. The USDr amounts in my runs matched at 18 decimals, and I also searched 6.
Add `--json` to save a report. The script only reads from the chain and needs no keys. The RPC URL and chain ID
(7295799) are in the Rayls docs: https://docs.rayls.com/docs/public-chain-reference

Run it on a shield or unshield first. Their address and amount are public, so it should find them. That shows
your inputs are right before you trust a "not found" on a private send.

## Check the checker

```
python3 test_tx_leak_check.py
python3 mutation_check.py
```

On 28 November 2026 the first printed `ALL TESTS PASSED` and the second reported that 6 of 6 deliberate breaks were caught.

## My results

Rayls Public Chain testnet (chain ID 7295799), transactions from 28 November 2026, from one account. The relayer
(0xa5f0c684eb49866a9f62f901cd85f98a19da0ac8) sent all four, to the same contract
(0x57029f958917c80db8cce0ab02d380fe9778b6c3).

| Step | Transaction | Block | Result |
| --- | --- | --- | --- |
| Shield, 1.2345 USDr | [0x54a37b57...a4d586d8](https://testnet-explorer.rayls.com/tx/0x54a37b57d56fcdf4d95d786e8cd971c914ab49402de264d42f2c89dea4d586d8) | 25,937,198 | Found: my address (calldata, log topics) and the amount at 18 decimals (calldata, log data) |
| Public send, 0.4321 USDr | [0xf8ecc94a...d4b953fc](https://testnet-explorer.rayls.com/tx/0xf8ecc94a351ebfd21abf3d99b5ad3d15630776175aa2a6a993142c28d4b953fc) | 25,937,526 | Found: my address and the amount at 18 decimals. The recipient's username was not found |
| Unshield, 0.5678 USDr | [0x0b39aa27...419957e7](https://testnet-explorer.rayls.com/tx/0x0b39aa27a81e83332221a878a68556f4762f3166754f845a5f1d8ab6419957e7) | 25,937,784 | Found: my address and the amount at 18 decimals |
| Private send, 0.2468 USDr | [0x45affda2...04e453d7](https://testnet-explorer.rayls.com/tx/0x45affda25369427cf2eaf5837fd9b0eb8e5ec6910c68da3a2d768f4104e453d7) | 25,939,640 | Not found: none of the six search patterns appear in 7,812 bytes of calldata or 13 logs |

The shield, public send and unshield are the controls: their address and amount are public, and the script found them.

My DvP results

On 30 November 2026 I made one delivery-versus-payment (DvP) trade between two accounts that both belong to me, on the Rayls Public Chain testnet (Enygma Public, a testnet pilot). One account offered 0.1357 USDr for 100 RLS, and the other accepted it. These are test amounts.

On 1 December 2026 I ran the script on both transactions with 10 patterns about the trade: both account addresses, the USDr amount at 6 and 18 decimals, the RLS amount at 18 decimals, and both usernames as text. The last --amount in each command is a control: the RLS commission transfer that the explorer already shows, so the search is expected to find it.

Step	Transaction	Block	Result
Offer	0xb05abe97...f8984c	26,248,609	Trade patterns found: 0 of 10, in 13,220 bytes of calldata and 14 logs from 6 contracts. Control found in two log entries
Settlement	0x250920bb...45c9ab	26,257,961	Trade patterns found: 0 of 10, in 6,244 bytes of calldata and 17 logs from 6 contracts. Control found in two log entries

A relayer (0xa5f0c684eb49866a9f62f901cd85f98a19da0ac8) sent both transactions, not either of my accounts. No match means that none of these ten patterns appear in the calldata and logs I searched. It is not a claim about the encrypted data. The full output is in evidence/dvp-terminal-output.txt.

For the DvP check, one more point also belongs under "What this does not show": it is one trade between two accounts I own, and I did not test whether someone watching the chain could link the two accounts through timing, amounts or other public data.

## What this does not show

- The script reads plain text only. Encrypted notes can still hold the details for the key holder, and on this
  testnet the key holder is the auditor, which is Rayls.
- It is four transactions from one session on a testnet with test tokens, and one of them is a private send.
- It does not test the auditor's view, the proofs or the contract code.
