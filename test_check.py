"""Tests for check.py. Run: python3 -m unittest -v test_check (from this folder; -I would drop this folder from the import path)."""
from __future__ import annotations

import datetime as dt
import json
import re
import unittest

import check

NOW = dt.datetime(2026, 12, 11, 6, 0, tzinfo=dt.timezone.utc)


def pr(state="open", merged=False):
    return {"state": state, "merged_at": "2026-12-10T00:00:00Z" if merged else None, "title": "t", "updated_at": "2026-12-10T00:00:00Z"}


def issue(state="open", reason=None):
    return {"state": state, "state_reason": reason, "title": "t", "updated_at": "2026-12-10T00:00:00Z"}


class Constants(unittest.TestCase):
    def test_branch_ids_and_heights_match_zip_280(self):
        # ZIP 280 (zcash/zips@ee38822): CONSENSUS_BRANCH_ID 0X42E13092, Testnet 4726000, Mainnet to be determined.
        self.assertEqual(check.NU8_BRANCH_ID, "0x42E13092")
        self.assertEqual(check.NU8_TESTNET_HEIGHT, 4_726_000)
        self.assertEqual(check.NU8_MAINNET_HEIGHT, 3_685_000)
        self.assertEqual(check.NU7_BRANCH_ID, "0x77190AD9")


class BranchState(unittest.TestCase):
    def test_nu8_in_any_spelling(self):
        for text in ("(Nu8, ConsensusBranchId(0x42e13092)),", "BranchId::Nu8 => 0x42e1_3092,", "NU8_BRANCH_ID = 0x42E1_3092;",
                     "export const NU8_BRANCH_HEX = '42e13092';"):
            self.assertEqual(check.branch_state(text), "nu8", text)

    def test_nu8_wins_over_older_ids_in_the_same_file(self):
        self.assertEqual(check.branch_state("NU7 = 0x7719_0ad9\nNU8 = 0x42e1_3092"), "nu8")

    def test_only_older_ids_is_older_only(self):
        self.assertEqual(check.branch_state("export const ZCASH_CONSENSUS_BRANCH_ID = 0x77190ad9"), "older-only")
        self.assertEqual(check.branch_state("branchId.writeUInt32LE(0x37a5165b, 0);"), "older-only")
        self.assertEqual(check.branch_state("Self::Nu6_3 => 0x37A5_165B,"), "older-only")

    def test_no_branch_id_is_none(self):
        self.assertEqual(check.branch_state("fn main() {}"), "none")
        # The retired early NU7 proposal is not a live ID and must not count as one.
        self.assertEqual(check.branch_state("const RETIRED = 0x7719_0ad8;"), "none")

    def test_older_ids_are_named(self):
        self.assertEqual(check.older_ids("0x37a5165b and 0x7719_0AD9 and 0x77190ad9"), ["NU7", "NU6.3"])
        self.assertEqual(check.older_ids("nothing"), [])


class ApiUrl(unittest.TestCase):
    def test_github_file(self):
        self.assertEqual(check.api_url("code", "o/r:a/Cargo.lock"),
                         ("https://raw.githubusercontent.com/o/r/HEAD/a/Cargo.lock", "https://github.com/o/r/blob/HEAD/a/Cargo.lock"))

    def test_gitlab_file(self):
        # THORChain and Maya keep their code on GitLab: a `gitlab.com/` ref reads the default branch's raw file there.
        self.assertEqual(check.api_url("branch", "gitlab.com/thorchain/thornode:bifrost/x/signer.go"),
                         ("https://gitlab.com/thorchain/thornode/-/raw/HEAD/bifrost/x/signer.go",
                          "https://gitlab.com/thorchain/thornode/-/blob/HEAD/bifrost/x/signer.go"))

    def test_gitlab_only_for_files(self):
        for kind in ("fix", "blocker", "release", "context"):
            with self.assertRaises(ValueError):
                check.api_url(kind, "gitlab.com/o/r#1")

    def test_raw_files_come_back_as_text(self):
        self.assertTrue(check.is_raw_file("https://raw.githubusercontent.com/o/r/HEAD/f"))
        self.assertTrue(check.is_raw_file("https://gitlab.com/o/r/-/raw/HEAD/f"))
        self.assertFalse(check.is_raw_file("https://api.github.com/repos/o/r/pulls/1"))
        self.assertFalse(check.is_raw_file("https://gitlab.com/o/r/-/blob/HEAD/f"))


class SignalState(unittest.TestCase):
    def test_pull_request_states(self):
        self.assertEqual(check.signal_state("fix", pr("open")), "open")
        self.assertEqual(check.signal_state("fix", pr("closed", merged=True)), "merged")
        self.assertEqual(check.signal_state("fix", pr("closed")), "closed")

    def test_issue_states(self):
        self.assertEqual(check.signal_state("blocker", issue("open")), "open")
        self.assertEqual(check.signal_state("blocker", issue("closed", "completed")), "completed")
        self.assertEqual(check.signal_state("blocker", issue("closed", "not_planned")), "not_planned")

    def test_release(self):
        self.assertEqual(check.signal_state("release", {"tag_name": "v8.0.0-rc.0", "draft": False}), "released")
        self.assertEqual(check.signal_state("release", {"tag_name": "v8.0.0", "draft": True}), "absent")

    def test_lock_file_pattern_spans_two_lines(self):
        lock = '[[package]]\nname = "zcash_protocol"\nversion = "0.12.0-pre.1"\n'
        old = '[[package]]\nname = "zcash_protocol"\nversion = "0.11.0"\n'
        pattern = 'name = "zcash_protocol"\\nversion = "0\\.(1[2-9]|[2-9][0-9])\\.'
        self.assertEqual(check.signal_state("code", lock, pattern), "found")
        self.assertEqual(check.signal_state("code", old, pattern), "not_found")


class RowStatus(unittest.TestCase):
    def s(self, kind, state, means=None):
        out = {"kind": kind, "state": state}
        if means:
            out["means"] = means
        return out

    def test_source_with_the_nu8_id_is_ready(self):
        self.assertEqual(check.row_status([self.s("branch", "nu8")]), "ready")

    def test_source_with_only_older_ids_is_not_ready(self):
        self.assertEqual(check.row_status([self.s("branch", "older-only")]), "not-ready")

    def test_source_with_no_branch_id_is_watch(self):
        self.assertEqual(check.row_status([self.s("branch", "none")]), "watch")

    def test_open_fix_beats_older_only_source(self):
        self.assertEqual(check.row_status([self.s("branch", "older-only"), self.s("fix", "open")]), "in-review")

    def test_open_blocker_and_no_fix_is_not_ready(self):
        self.assertEqual(check.row_status([self.s("blocker", "open")]), "not-ready")

    def test_open_fix_is_in_review_even_with_open_blocker(self):
        self.assertEqual(check.row_status([self.s("blocker", "open"), self.s("fix", "open")]), "in-review")

    def test_merged_fix_wins_over_an_issue_left_open(self):
        self.assertEqual(check.row_status([self.s("blocker", "open"), self.s("fix", "merged")]), "ready")

    def test_blocker_closed_as_completed_is_ready(self):
        self.assertEqual(check.row_status([self.s("blocker", "completed")]), "ready")

    def test_blocker_closed_not_planned_needs_a_look(self):
        self.assertEqual(check.row_status([self.s("blocker", "not_planned")]), "watch")

    def test_a_published_release_is_ready(self):
        self.assertEqual(check.row_status([self.s("release", "released")]), "ready")

    def test_manual_only_row_is_watch(self):
        self.assertEqual(check.row_status([self.s("manual", "noted")]), "watch")
        self.assertEqual(check.row_status([self.s("manual", "noted", "ready")]), "ready")

    def test_lock_file_without_nu8_is_not_ready(self):
        self.assertEqual(check.row_status([self.s("code", "not_found", "ready")]), "not-ready")
        self.assertEqual(check.row_status([self.s("code", "found", "ready")]), "ready")

    def test_not_ready_pattern(self):
        self.assertEqual(check.row_status([self.s("code", "found", "not-ready")]), "not-ready")
        self.assertEqual(check.row_status([self.s("code", "not_found", "not-ready")]), "watch")

    def test_an_error_never_reads_as_ready_or_not_ready(self):
        self.assertEqual(check.row_status([self.s("fix", "error")]), "unknown")
        self.assertEqual(check.row_status([self.s("branch", "error")]), "unknown")
        self.assertEqual(check.row_status([self.s("blocker", "error"), self.s("fix", "open")]), "in-review")

    def test_a_failed_fix_lookup_cannot_make_a_row_not_ready(self):
        # The fix might be open (in review); the checker can't tell, so it says unknown.
        self.assertEqual(check.row_status([self.s("fix", "error"), self.s("code", "not_found", "ready")]), "unknown")
        self.assertEqual(check.row_status([self.s("fix", "error"), self.s("branch", "older-only")]), "unknown")
        # A merged-or-released signal elsewhere still decides ready.
        self.assertEqual(check.row_status([self.s("fix", "error"), self.s("branch", "nu8")]), "ready")

    def test_context_never_decides(self):
        self.assertEqual(check.row_status([self.s("context", "merged")]), "watch")
        self.assertEqual(check.row_status([self.s("context", "merged"), self.s("blocker", "open")]), "not-ready")


class ChainState(unittest.TestCase):
    def test_mainnet_height_is_scheduled(self):
        c = check.chain_state(3_670_000)
        self.assertEqual(c["tip"], 3_670_000)
        self.assertEqual(c["mainnet_height"], 3_685_000)
        self.assertEqual(c["testnet_height"], 4_726_000)
        self.assertTrue(c["scheduled"])

    def test_a_stale_explorer_reading_is_no_reading(self):
        self.assertIsNone(check.chain_state(3_543_404)["tip"])
        self.assertIsNone(check.chain_state(None)["tip"])


class Evaluate(unittest.TestCase):
    def test_builds_rows_from_answers_and_marks_failures(self):
        targets = {
            "rows": [
                {"id": "a", "name": "Node A", "category": "Node", "note": "n", "signals": [
                    {"kind": "branch", "ref": "o/a:src/nu.rs"}, {"kind": "release", "ref": "o/a@v8.0.0-rc.0"}]},
                {"id": "b", "name": "Lib B", "category": "Library", "note": "n", "signals": [
                    {"kind": "branch", "ref": "o/b:src/ids.ts"}]},
                {"id": "c", "name": "Wallet C", "category": "Wallet", "note": "n", "signals": [
                    {"kind": "fix", "ref": "o/c#7"},
                    {"kind": "code", "ref": "o/c:Cargo.lock", "pattern": 'name = "zcash_protocol"\\nversion = "0\\.1[2-9]\\.', "means": "ready"}]},
                {"id": "d", "name": "Broken D", "category": "Wallet", "note": "n", "signals": [{"kind": "blocker", "ref": "o/d#9"}]},
                {"id": "e", "name": "Manual E", "category": "Wallet", "note": "n", "signals": [
                    {"kind": "manual", "label": "Branch ID from the node", "url": "https://example.org/x", "checked": "2026-12-11"}],
                 "sapling": {"kind": "refuses", "text": "t", "source": "https://example.org/s", "checked": "2026-12-11"},
                 "pq": {"kind": "not-yet", "text": "t", "source": "https://example.org/p", "checked": "2026-12-12"}},
                {"id": "f", "name": "Service F", "category": "Bridge", "note": "n", "signals": [
                    {"kind": "branch", "ref": "gitlab.com/o/f:src/signer.go"}]},
            ],
            "unchecked": [{"name": "X", "url": "https://example.org/x"}],
        }
        answers = {
            "https://raw.githubusercontent.com/o/a/HEAD/src/nu.rs": "(Nu7, ConsensusBranchId(0x77190ad9)),\n(Nu8, ConsensusBranchId(0x42e13092)),",
            "https://api.github.com/repos/o/a/releases/tags/v8.0.0-rc.0": {"tag_name": "v8.0.0-rc.0", "draft": False, "published_at": "2026-12-10T00:00:00Z"},
            "https://raw.githubusercontent.com/o/b/HEAD/src/ids.ts": "export const ID = 0x77190ad9",
            "https://api.github.com/repos/o/c/pulls/7": pr("open"),
            "https://raw.githubusercontent.com/o/c/HEAD/Cargo.lock": 'name = "zcash_protocol"\nversion = "0.11.0"\n',
            "https://api.blockchair.com/zcash/stats": {"data": {"best_block_height": 3_670_000}},
            "https://gitlab.com/o/f/-/raw/HEAD/src/signer.go": 'branch, err := consensus.PaymentState(height)',
        }

        def fake_fetch(url):
            if url in answers:
                return answers[url]
            raise OSError("HTTP 404")

        out = check.evaluate(targets, fake_fetch, NOW)
        rows = {r["id"]: r for r in out["rows"]}
        self.assertEqual(rows["a"]["status"], "ready")
        self.assertEqual(rows["a"]["signals"][0]["older"], ["NU7"])
        self.assertEqual(rows["a"]["signals"][0]["url"], "https://github.com/o/a/blob/HEAD/src/nu.rs")
        self.assertEqual(rows["b"]["status"], "not-ready")
        self.assertEqual(rows["b"]["signals"][0]["state"], "older-only")
        self.assertEqual(rows["c"]["status"], "in-review")
        self.assertEqual(rows["c"]["signals"][1]["state"], "not_found")
        self.assertEqual(rows["d"]["status"], "unknown")
        self.assertEqual(rows["d"]["signals"][0]["state"], "error")
        self.assertEqual(rows["e"]["status"], "watch")
        self.assertEqual(rows["f"]["status"], "watch")
        self.assertEqual(rows["f"]["signals"][0]["state"], "none")
        self.assertEqual(rows["f"]["signals"][0]["url"], "https://gitlab.com/o/f/-/blob/HEAD/src/signer.go")
        self.assertEqual(rows["e"]["sapling"]["kind"], "refuses")
        self.assertNotIn("sapling", rows["a"])
        self.assertEqual(rows["e"]["pq"]["kind"], "not-yet")
        self.assertNotIn("pq", rows["a"])
        self.assertEqual(out["chain"]["tip"], 3_670_000)
        self.assertEqual(out["branch_id"], "0x42E13092")
        self.assertEqual(out["checked_at"], "2026-12-11T06:00:00Z")
        self.assertEqual(out["counts"], {"ready": 1, "in-review": 1, "not-ready": 1, "watch": 2, "unknown": 1})
        self.assertEqual(out["unchecked"], [{"name": "X", "url": "https://example.org/x"}])

    def test_errors_are_passed_through(self):
        e = {"text": "t", "seen": "s", "plain": "p", "source": "https://x.org", "checked": "2026-12-23"}
        fetch = lambda url: {"data": {"best_block_height": 3_700_000}}  # noqa: E731
        self.assertEqual(check.evaluate({"rows": [], "errors": [e]}, fetch, NOW)["errors"], [e])
        self.assertEqual(check.evaluate({"rows": []}, fetch, NOW)["errors"], [])

    def test_chain_failure_is_reported_not_guessed(self):
        def failing(url):
            raise OSError("down")

        out = check.evaluate({"rows": []}, failing, NOW)
        self.assertIsNone(out["chain"]["tip"])
        self.assertIn("error", out["chain"])


class Blocks(unittest.TestCase):
    def test_sapling_problems(self):
        ok = {"kind": "adds-sapling", "text": "t", "source": "https://github.com/o/w/blob/abc/a.rs#L1", "checked": "2026-12-11"}
        self.assertEqual(check.sapling_problems(ok), [])
        self.assertIn("kind", " ".join(check.sapling_problems({**ok, "kind": "maybe"})))
        self.assertIn("https", " ".join(check.sapling_problems({**ok, "source": "http://x.org"})))
        self.assertIn("checked", " ".join(check.sapling_problems({**ok, "checked": "11 Dec"})))
        self.assertIn("unknown key", " ".join(check.sapling_problems({**ok, "verdict": "x"})))

    def test_pq_problems(self):
        ok = {"kind": "testing", "text": "t", "source": "https://github.com/o/w/releases/tag/v1", "checked": "2026-12-12"}
        self.assertEqual(check.pq_problems(ok), [])
        for kind in check.PQ_KINDS:
            self.assertEqual(check.pq_problems({**ok, "kind": kind}), [], kind)
        self.assertEqual(check.pq_problems({**ok, "kind": "sends"}), [], "pays PQ addresses but cannot hold PQ coins")
        self.assertIn("kind", " ".join(check.pq_problems({**ok, "kind": "ready"})))
        self.assertIn("https", " ".join(check.pq_problems({**ok, "source": "http://x.org"})))
        self.assertIn("checked", " ".join(check.pq_problems({**ok, "checked": "12 Dec"})))
        self.assertIn("text", " ".join(check.pq_problems({**ok, "text": " "})))
        self.assertIn("unknown key", " ".join(check.pq_problems({**ok, "status": "x"})))

    def test_error_problems(self):
        ok = {"text": "incorrect consensus branch id", "seen": "An old Zkool build, after NU7",
              "plain": "This app needs an update before it can send.", "source": "https://forum.zcashcommunity.com/t/59146/13",
              "checked": "2026-12-23"}
        self.assertEqual(check.error_problems(ok), [])
        for key in ("text", "seen", "plain"):
            self.assertIn(key, " ".join(check.error_problems({**ok, key: " "})), key)
        self.assertIn("https", " ".join(check.error_problems({**ok, "source": "http://x.org"})))
        self.assertIn("checked", " ".join(check.error_problems({**ok, "checked": "23 Dec"})))
        self.assertIn("unknown key", " ".join(check.error_problems({**ok, "fix": "x"})))

    def test_evidence_problems(self):
        ok = [{"label": "l", "url": "https://github.com/o/r/blob/abc/f#L1", "checked": "2026-12-11"}]
        self.assertEqual(check.evidence_problems(ok), [])
        self.assertTrue(check.evidence_problems([{"label": "l", "url": "x", "checked": "2026-12-11"}]))
        self.assertTrue(check.evidence_problems([{"label": "", "url": "https://x", "checked": "2026-12-11"}]))


class TargetsFile(unittest.TestCase):
    """targets.json itself: every row well formed, evidence pinned, nothing claimed ready without a deciding signal."""

    @classmethod
    def setUpClass(cls):
        with open("targets.json") as f:
            cls.targets = json.load(f)

    def test_rows_are_well_formed(self):
        rows = self.targets["rows"]
        self.assertGreaterEqual(len(rows), 30)
        ids = [r["id"] for r in rows]
        self.assertEqual(len(ids), len(set(ids)), "row ids must be unique")
        for r in rows:
            for k in ("id", "name", "category", "note", "signals"):
                self.assertIn(k, r, r.get("id"))
            self.assertTrue(r["signals"], r["id"])
            for s in r["signals"]:
                self.assertIn(s["kind"], ("branch", "code", "blocker", "fix", "release", "context", "manual"), r["id"])
                if s["kind"] == "manual":
                    self.assertTrue(s["url"].startswith("https://") and re.fullmatch(r"\d{4}-\d{2}-\d{2}", s["checked"]), r["id"])
                    self.assertNotIn("means", s, f"{r['id']}: a manual note never decides ready on this board")
                elif s["kind"] == "code":
                    self.assertIn(s["means"], ("ready", "not-ready"), r["id"])
                    re.compile(s["pattern"])
                if s["kind"] in ("code", "branch"):
                    self.assertRegex(s["ref"], r"^(gitlab\.com/)?[\w.-]+/[\w.-]+:.+", r["id"])
                elif s["kind"] != "manual":
                    self.assertRegex(s["ref"], r"^[\w.-]+/[\w.-]+[#@].+", r["id"])
            self.assertEqual(check.evidence_problems(r.get("evidence", [])), [], r["id"])
            if "sapling" in r:
                self.assertEqual(check.sapling_problems(r["sapling"]), [], r["id"])
            if "pq" in r:
                self.assertEqual(check.pq_problems(r["pq"]), [], r["id"])

    def test_pinned_evidence_points_at_a_commit_or_tag(self):
        for r in self.targets["rows"]:
            for e in r.get("evidence", []):
                if e["url"].startswith("https://github.com/") and "/blob/" in e["url"]:
                    self.assertNotIn("/blob/HEAD/", e["url"], r["id"])
                    self.assertNotIn("/blob/main/", e["url"], r["id"])
                if e["url"].startswith("https://gitlab.com/") and "/-/blob/" in e["url"]:
                    self.assertRegex(e["url"], r"/-/blob/[0-9a-f]{40}/|/-/blob/v[\d.]+/", r["id"])

    def test_unchecked_list_is_links(self):
        for u in self.targets["unchecked"]:
            self.assertTrue(u["name"].strip())
            self.assertTrue(u["url"].startswith("https://"))

    def test_errors_are_well_formed_and_distinct(self):
        errors = self.targets["errors"]
        self.assertTrue(errors)
        for e in errors:
            self.assertEqual(check.error_problems(e), [], e.get("text"))
        texts = [e["text"] for e in errors]
        self.assertEqual(len(texts), len(set(texts)), "each error text once")

    def test_api_calls_fit_the_unauthenticated_limit(self):
        calls = sum(1 for r in self.targets["rows"] for s in r["signals"] if s["kind"] in ("fix", "blocker", "release", "context"))
        self.assertLessEqual(calls, 40, "an unauthenticated run gets 60 GitHub API calls an hour")


if __name__ == "__main__":
    unittest.main()
