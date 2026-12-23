# NU8 readiness

Which Zcash wallets, signers, libraries and nodes know NU8, from their public source. Built from the
[NU7 readiness board](https://github.com/cryppit/nu7-readiness) (same design, same MIT licence). Live at https://cryppit.github.io/nu8-readiness/. The check is scheduled every three hours, but GitHub often runs scheduled jobs later, so the page can be several hours old; it shows when it was last checked. Part of [Zcash readiness](https://cryppit.github.io/zcash-readiness/), with the Sapling exit board.

**Source-checked, not real sends.** Every status comes from reading code, release tags and issues. Nothing here was
tested by sending ZEC on Testnet or Mainnet.

## What NU8 is (verified 11 Dec 2026)

| Fact | Value | Source |
|---|---|---|
| Deployment ZIP | ZIP 280, **Status: Draft** (created 4 Dec 2026) | [zcash/zips@ee38822 zip-0280.md](https://github.com/zcash/zips/blob/ee38822ddd854c83d1d5a57a6ffa57a3907d5bf3/zips/zip-0280.md) |
| Consensus branch ID | `0x42E13092` (NU7's is `0x77190AD9`) | ZIP 280 L100; [librustzcash consensus.rs L850](https://github.com/zcash/librustzcash/blob/df0f125e68356f62cb42d9fba4a8c30246b4b391/components/zcash_protocol/src/consensus.rs#L850); [Zebra 8.0.0-rc.0 network_upgrade.rs L251](https://github.com/ZcashFoundation/zebra/blob/d59b0ce16048a8d66e179c211e115e74127ea7c4/zebra-chain/src/parameters/network_upgrade.rs#L251) |
| Testnet height | 4,726,000 | ZIP 280 L103; Zebra constants.rs L78; librustzcash consensus.rs L412 |
| Mainnet height | 3,685,000 (set 13 Dec by zcash/zips#1569; about 03:15 UTC on 17 Dec) | [ZIP 280 L106](https://github.com/zcash/zips/blob/a8afa34a097f104e7c094c1ec1c5f270b02ee8ab/zips/zip-0280.md#L106); [librustzcash consensus.rs L377](https://github.com/zcash/librustzcash/blob/e9a72141/components/zcash_protocol/src/consensus.rs#L377) |
| Min. protocol version | 170200 Testnet, 170210 Mainnet | ZIP 280 |
| Transaction formats | v7 added (ZIP 248, version group ID `0x8787A320`); v5 and v6 stay valid | ZIP 280, ZIP 248 L52 |
| Contents | ZIP 219 (Sapling closed to new value), 233, 248, 273 + 274 (Bonsai post-quantum transparent), 1018, 2002; wallets: ZIP 316 (updated), 333 | ZIP 280 |
| PQ receiver | ZIP 316 typecode `0x04` (provisional), only in Revision 2 `tu` Unified Addresses, optionally with one Orchard receiver | [ZIP 273 L570-595](https://github.com/zcash/zips/blob/ee38822ddd854c83d1d5a57a6ffa57a3907d5bf3/zips/zip-0273.md#L570) |

Because v5 stays valid, a wallet does not have to build v7. It does have to sign with NU8's branch ID once NU8 is
active (ZIP 244 / ZIP 200), so the branch ID is what this board looks for.

## How a status is decided

Each row in [`targets.json`](targets.json) lists signals; `check.py` reads them and the row gets the strongest evidence.

| Status | When |
|---|---|
| Ready | The default-branch source names `0x42E13092` (`branch`), a `code` pattern that means ready is found, an NU8 fix is merged, or an NU8 release is published |
| In review | An NU8 fix (pull request) is open |
| Not ready | The source names only earlier branch IDs (NU7, NU6.3, ...), a blocking issue is open, or a `code` pattern shows the old version (e.g. `zcash_protocol` below 0.12 in a lock file), and no fix is open |
| Watch | The source names no branch ID (it comes from a node or the caller), or only a dated note exists |
| Unknown | A lookup failed. A failed lookup never counts either way, and a failed fix lookup can't make a row Not ready |

Signal kinds: `branch` (new for NU8: `owner/repo:path` on the default branch, searched for `0x42E13092` with or
without a Rust `_`, else for the older IDs; a `gitlab.com/owner/repo:path` ref reads a GitLab project, as for THORChain
and Maya), `code` (a regex that `means` ready or not-ready), `blocker` (issue),
`fix` (PR), `release` (`owner/repo@tag`), `context` (shown, never decides), `manual` (a dated note with a link).

Every row also has `evidence`: the file lines, tags and issues read by hand on 11 Dec, pinned to a commit or tag.
Rows may have a `sapling` block (ZIP 219), shown in the page's "Sapling closes to new deposits" section.

`errors` (top level) lists exact send errors people reported (`text`, where and when it was `seen`, a `source` link and
the date it was `checked`), each with its `plain` meaning in the same words as Send Guard 2.1.0. They are shown in the
page's "Errors you might see" section and never change a row's status.

"Ready" is source-level. A Mainnet release also has to carry the Mainnet height, 3,685,000.

## Run it

Python 3 standard library and Node 18 or later, no installs.

```sh
python3 -m unittest -v test_check   # checker tests (also validate targets.json)
node --test nu8.test.js             # page logic tests (dates, branch names)
python3 check.py                    # writes data/status.json; about 20 GitHub API calls (60/h without a token)
python3 -m http.server              # then open http://localhost:8000
```

The page warns when `data/status.json` is more than 8 hours old.

## Caveats

- NU8 and every ZIP it deploys are **drafts**. The branch ID, heights, rules and contents can still change. The
  Mainnet height (3,685,000) was set in ZIP 280 on 13 Dec 2026.
- Testnet NU8 activation itself wasn't observed; the board doesn't read the Testnet tip.
- Zebra's own halts: 7.3.0 stops after Mainnet block 3,676,768 (about 14 Dec), 8.0.0-rc.0 after 3,680,355 (about
  15 Dec, 19:00 UTC), 7.2.0 and 7.0.0 after 3,684,728 (about 17 Dec), 8.0.0 after 3,777,123 (about 12 Jan 2027).
  Source: `end_of_support.rs` at each tag.
- Rows that take the branch ID from a node or the caller (Brave, Gem, Trust Wallet Core, Trezor firmware, KeepKey's
  v5 path, THORChain) are Watch: they follow NU8 only if the node or app does, and v7 parsing wasn't checked.
- A row's `code`/`branch` signal reads the default branch at check time; the pinned `evidence` is what was read on
  11 Dec. A release users can install may lag the default branch.
- NU7-board projects not yet checked for NU8 are listed in `targets.json` under `unchecked`, with no status. As of
  11 Dec every one of them has a row.
- SwapKit's SDK source is private: its row reads the published `@swapkit/utxo-signer` npm package. Trust Wallet's
  extension source isn't public either: its row is a dated note.

## Licence

MIT, for the code and for the data (`targets.json`).
