#!/usr/bin/env python3
"""NU8 readiness checker: reads targets.json, asks GitHub and a public Zcash explorer, writes data/status.json.

Read-only by construction: HTTP GETs only (GitHub REST, raw.githubusercontent.com, GitLab raw files, Blockchair
stats). Nothing is posted, signed or sent. Python stdlib only. A GITHUB_TOKEN in the environment raises GitHub's rate
limit; a run without one makes about 20 GitHub API calls (the unauthenticated limit is 60 an hour).

Usage: python3 -I check.py [--targets targets.json] [--out data/status.json]
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
import urllib.request
from typing import Any, Callable

# ZIP 280 (Draft, zcash/zips@ee38822): CONSENSUS_BRANCH_ID 0x42E13092; Testnet 4,726,000; Mainnet "To be determined".
# Same values in librustzcash components/zcash_protocol/src/consensus.rs and Zebra 8.0.0-rc.0
# zebra-chain/src/parameters/network_upgrade.rs and constants.rs.
NU8_BRANCH_ID = "0x42E13092"
NU8_TESTNET_HEIGHT = 4_726_000
NU8_MAINNET_HEIGHT: int | None = 3_685_000  # ZIP 280 L106, set by zcash/zips#1569 (merged 13 Dec 2026)
NU7_BRANCH_ID = "0x77190AD9"
NU7_MAINNET_HEIGHT = 3_543_405
# Branch IDs from before NU8. A source that names one of these and not NU8's is still on an earlier upgrade.
OLDER_BRANCH_IDS = {
    "77190ad9": "NU7", "37a5165b": "NU6.3", "5437f330": "NU6.2", "4dec4df0": "NU6.1", "c8e71055": "NU6",
    "c2d6d0b4": "NU5",
}
NU8_RE = re.compile(r"(?i)42e1_?3092")
OLDER_RE = re.compile(r"(?i)(" + "|".join(f"{k[:4]}_?{k[4:]}" for k in OLDER_BRANCH_IDS) + r")")

CHAIN_STATS = "https://api.blockchair.com/zcash/stats"  # Mainnet tip; keyless, its terms allow non-commercial projects
UA = "cryppit-nu8-readiness/0 (read-only; local)"
STATUSES = ("ready", "in-review", "not-ready", "watch", "unknown")
SAPLING_KEYS = ("kind", "text", "source", "checked")
SAPLING_KINDS = ("adds-sapling", "refuses", "enforces")
PQ_KINDS = ("supports", "sends", "testing", "validates", "not-yet", "n/a")  # post-quantum addresses (ZIP 273), read by hand
EVIDENCE_KEYS = ("label", "url", "checked")
ERROR_KEYS = ("text", "seen", "plain", "source", "checked")  # an exact send error someone reported, and what it means
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")

Fetch = Callable[[str], Any]


def http_json(url: str) -> Any:
    headers = {"User-Agent": UA, "Accept": "application/vnd.github+json" if "api.github.com" in url else "application/json"}
    token = os.environ.get("GITHUB_TOKEN")
    if token and url.startswith("https://api.github.com/"):
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
        # A source file (raw.githubusercontent.com or a GitLab raw file) comes back as text, everything else as JSON.
        return r.read().decode() if is_raw_file(url) else json.load(r)


def is_raw_file(url: str) -> bool:
    """A source file's raw text (GitHub or GitLab), as opposed to an API answer in JSON."""
    return url.startswith("https://raw.githubusercontent.com/") or (url.startswith("https://gitlab.com/") and "/-/raw/" in url)


def api_url(kind: str, ref: str) -> tuple[str, str]:
    """(fetch URL, human URL) for `owner/repo#n` (issue or PR), `owner/repo@tag` (release) or `owner/repo:path` (a
    file on the default branch, for `code` and `branch` signals). A file ref may start with `gitlab.com/` for projects
    hosted on GitLab (THORChain, Maya); GitLab refs are files only, never issues, PRs or releases."""
    if ref.startswith("gitlab.com/"):
        if kind not in ("code", "branch"):
            raise ValueError(f"GitLab refs are files only (code or branch), not {kind}: {ref}")
        repo, path = ref[len("gitlab.com/"):].split(":", 1)
        return f"https://gitlab.com/{repo}/-/raw/HEAD/{path}", f"https://gitlab.com/{repo}/-/blob/HEAD/{path}"
    if kind == "release":
        repo, tag = ref.split("@", 1)
        return f"https://api.github.com/repos/{repo}/releases/tags/{tag}", f"https://github.com/{repo}/releases/tag/{tag}"
    if kind in ("code", "branch"):
        repo, path = ref.split(":", 1)
        return f"https://raw.githubusercontent.com/{repo}/HEAD/{path}", f"https://github.com/{repo}/blob/HEAD/{path}"
    repo, n = ref.split("#", 1)
    if kind == "fix":
        return f"https://api.github.com/repos/{repo}/pulls/{n}", f"https://github.com/{repo}/pull/{n}"
    return f"https://api.github.com/repos/{repo}/issues/{n}", f"https://github.com/{repo}/issues/{n}"


def branch_state(text: str) -> str:
    """What a source file says about consensus branch IDs: `nu8` when it names NU8's 0x42E13092 (with or without a
    Rust `_` separator), `older-only` when it names only earlier IDs (NU7's 0x77190AD9, NU6.3's 0x37A5165B, ...), and
    `none` when it names no branch ID at all (so the file says nothing either way)."""
    if NU8_RE.search(text):
        return "nu8"
    if OLDER_RE.search(text):
        return "older-only"
    return "none"


def older_ids(text: str) -> list[str]:
    """The earlier upgrades a file names, e.g. ["NU7"], for the board's evidence line."""
    found = {OLDER_BRANCH_IDS[m.replace("_", "").lower()] for m in OLDER_RE.findall(text)}
    return sorted(found, key=list(OLDER_BRANCH_IDS.values()).index)


def signal_state(kind: str, obj: Any, pattern: str | None = None) -> str:
    if kind == "branch":
        return branch_state(obj)
    if kind == "code":
        return "found" if re.search(pattern or "", obj) else "not_found"
    if kind == "release":
        return "released" if obj.get("tag_name") and not obj.get("draft") else "absent"
    if kind == "fix":
        if obj.get("merged_at"):
            return "merged"
        return "open" if obj.get("state") == "open" else "closed"
    if obj.get("state") == "open":
        return "open"
    return "completed" if obj.get("state_reason") in (None, "completed") else "not_planned"


def row_status(signals: list[dict]) -> str:
    """The row's verdict from its evidence.

    ready: the default branch names NU8's branch ID, a code pattern that `means` ready is found, an NU8 fix is merged,
      an NU8 release is published, or every blocking issue was closed as done. Ready means the source knows NU8; a
      Mainnet release must also carry ZIP 280's Mainnet height, 3,685,000.
    in-review: an NU8 fix is open.
    not-ready: a blocking issue is open, the source names only earlier branch IDs, or a code pattern that `means`
      not-ready is found (or one that `means` ready is missing), and no fix is open.
    watch: only a dated report, a related change, or a source that names no branch ID at all.
    unknown: a lookup failed. A failed lookup never counts as ready or not ready.
    Context links are shown but never decide the row."""
    states = [(s["kind"], s["state"], s.get("means")) for s in signals if s["kind"] != "context"]
    ready = any(st in ("merged", "released", "nu8") or (k == "code" and m == "ready" and st == "found")
                or (k == "manual" and m == "ready") for k, st, m in states)
    if ready:
        return "ready"
    if any(k == "fix" and st == "open" for k, st, _ in states):
        return "in-review"
    if any(k == "fix" and st == "error" for k, st, _ in states):
        return "unknown"  # the fix may be open; a failed lookup never makes a row not ready
    if any((k == "blocker" and st == "open") or st == "older-only"
           or (k == "code" and (m, st) in (("not-ready", "found"), ("ready", "not_found"))) for k, st, m in states):
        return "not-ready"
    blockers = [st for k, st, _ in states if k == "blocker"]
    if blockers and all(st == "completed" for st in blockers) and not any(st == "error" for _, st, _ in states):
        return "ready"
    if (any(st in ("not_planned", "none") or k == "manual" or (k == "code" and st == "not_found") for k, st, _ in states)
            or len(states) < len(signals)):
        return "watch"
    return "unknown"


def block_problems(block: dict, kinds: tuple[str, ...]) -> list[str]:
    """What is wrong with a hand-read row block: {kind, text, source, checked}."""
    problems = [f"unknown key {k!r}" for k in block if k not in SAPLING_KEYS]
    if block.get("kind") not in kinds:
        problems.append(f"kind must be one of {', '.join(kinds)}")
    if not (isinstance(block.get("text"), str) and block["text"].strip()):
        problems.append("text must be a non-empty string")
    if not (isinstance(block.get("source"), str) and block["source"].startswith("https://")):
        problems.append("source must be an https:// link")
    if not (isinstance(block.get("checked"), str) and DATE_RE.fullmatch(block["checked"])):
        problems.append("checked must be a YYYY-MM-DD date")
    return problems


def sapling_problems(block: dict) -> list[str]:
    """What is wrong with a row's `sapling` block (ZIP 219: Sapling closes to new deposits at NU8)."""
    return block_problems(block, SAPLING_KINDS)


def pq_problems(block: dict) -> list[str]:
    """What is wrong with a row's `pq` block: post-quantum address support (ZIP 273), separate from NU8 compatibility."""
    return block_problems(block, PQ_KINDS)


def error_problems(e: dict) -> list[str]:
    """What is wrong with an `errors` entry: {text: the exact error, seen: where and when, plain: what it means for the
    user, source: where it was reported, checked: when we read that report}."""
    problems = [f"unknown key {k!r}" for k in e if k not in ERROR_KEYS]
    for key in ("text", "seen", "plain"):
        if not (isinstance(e.get(key), str) and e[key].strip()):
            problems.append(f"{key} must be a non-empty string")
    if not (isinstance(e.get("source"), str) and e["source"].startswith("https://")):
        problems.append("source must be an https:// link")
    if not (isinstance(e.get("checked"), str) and DATE_RE.fullmatch(e["checked"])):
        problems.append("checked must be a YYYY-MM-DD date")
    return problems


def evidence_problems(items: list) -> list[str]:
    """What is wrong with a row's `evidence` list: the pinned file lines, tags and issues read by hand."""
    problems = []
    for i, e in enumerate(items):
        if not isinstance(e, dict):
            problems.append(f"evidence {i} must be an object")
            continue
        problems += [f"evidence {i}: unknown key {k!r}" for k in e if k not in EVIDENCE_KEYS]
        if not (isinstance(e.get("label"), str) and e["label"].strip()):
            problems.append(f"evidence {i}: label must be a non-empty string")
        if not (isinstance(e.get("url"), str) and e["url"].startswith("https://")):
            problems.append(f"evidence {i}: url must be an https:// link")
        if not (isinstance(e.get("checked"), str) and DATE_RE.fullmatch(e["checked"])):
            problems.append(f"evidence {i}: checked must be a YYYY-MM-DD date")
    return problems


def chain_state(tip: int | None) -> dict:
    """NU8 has a Testnet height (4,726,000) and a Mainnet height (3,685,000). The tip is Mainnet's, for the node deadlines; a
    reading below NU7's activation is a stale explorer snapshot and counts as no reading."""
    return {"tip": tip if tip is not None and tip >= NU7_MAINNET_HEIGHT else None, "mainnet_height": NU8_MAINNET_HEIGHT,
            "testnet_height": NU8_TESTNET_HEIGHT, "scheduled": NU8_MAINNET_HEIGHT is not None}


def iso(t: dt.datetime) -> str:
    return t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def evaluate(targets: dict, fetch: Fetch, now: dt.datetime) -> dict:
    rows = []
    for row in targets["rows"]:
        signals = []
        for sig in row["signals"]:
            kind = sig["kind"]
            if kind == "manual":
                out = {"kind": kind, "state": "noted", "label": sig["label"], "url": sig["url"], "checked": sig["checked"]}
                if "means" in sig:
                    out["means"] = sig["means"]
                signals.append(out)
                continue
            api, url = api_url(kind, sig["ref"])
            out = {"kind": kind, "ref": sig["ref"], "url": url, "label": sig.get("label")}
            if kind == "code":
                out["means"] = sig["means"]
            try:
                obj = fetch(api)
                out["state"] = signal_state(kind, obj, sig.get("pattern"))
                if kind == "branch":
                    out["older"] = older_ids(obj)
                if isinstance(obj, dict):
                    out["title"] = obj.get("title") or obj.get("name") or obj.get("tag_name")
                    out["updated_at"] = obj.get("updated_at") or obj.get("published_at")
            except Exception as e:  # noqa: BLE001  (any failure is reported, never guessed)
                out["state"] = "error"
                out["error"] = re.sub(r"\s+", " ", str(e))[:160]
            signals.append(out)
        out_row = {**{k: row[k] for k in ("id", "name", "category", "note")}, "status": row_status(signals), "signals": signals}
        for extra in ("evidence", "sapling", "pq"):
            if extra in row:
                out_row[extra] = row[extra]
        rows.append(out_row)
    try:
        chain = chain_state(int(fetch(CHAIN_STATS)["data"]["best_block_height"]))
    except Exception as e:  # noqa: BLE001
        chain = {**chain_state(None), "error": str(e)[:160]}
    counts = {s: sum(1 for r in rows if r["status"] == s) for s in STATUSES}
    return {"checked_at": iso(now), "branch_id": NU8_BRANCH_ID, "previous_branch_id": NU7_BRANCH_ID, "chain": chain,
            "counts": counts, "rows": rows, "unchecked": targets.get("unchecked", []), "errors": targets.get("errors", [])}


def main(argv: list[str]) -> int:
    def arg(name: str, default: str) -> str:
        return argv[argv.index(name) + 1] if name in argv else default

    targets_path, out_path = arg("--targets", "targets.json"), arg("--out", "data/status.json")
    with open(targets_path) as f:
        targets = json.load(f)
    for row in targets["rows"]:
        for problem in sapling_problems(row["sapling"]) if "sapling" in row else []:
            print(f"{row['id']}: sapling block: {problem}", file=sys.stderr)
        for problem in evidence_problems(row.get("evidence", [])):
            print(f"{row['id']}: {problem}", file=sys.stderr)
    for e in targets.get("errors", []):
        for problem in error_problems(e):
            print(f"error {e.get('text')!r}: {problem}", file=sys.stderr)
    result = evaluate(targets, http_json, dt.datetime.now(dt.timezone.utc))
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(result, f, indent=1)
        f.write("\n")
    errors = [s["ref"] for r in result["rows"] for s in r["signals"] if s.get("state") == "error"]
    print(f"{len(result['rows'])} rows: {result['counts']}; Mainnet tip {result['chain'].get('tip')}; "
          f"errors: {errors or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
