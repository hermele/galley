"""Undo reverts galley's own changes, newest first, only if the files are as galley left them;
Stop ends a running agent without changing anything."""
import os
import time

from helpers import GalleyTestCase

PASSAGE = {"kind": "block", "file": "main.tex", "start": 16, "end": 19, "hash": "x"}


class Undo(GalleyTestCase):
    def setUp(self):
        super().setUp()
        self.s = self.start()
        self.main = os.path.join(self.docdir, "main.tex")

    def accept_edit(self):
        status, r = self.s.post_json("/api/ask", {"mode": "suggest", "question": "EDIT_TEX", "anchor": PASSAGE})
        jid = r["job"]
        self.s.wait_job(jid)
        status, r = self.s.post_json("/api/decide", {"job": jid, "accept": True})
        self.assertTrue(r["ok"], r)
        return jid

    def test_nothing_to_undo(self):
        status, r = self.s.get_json("/api/undo")
        self.assertEqual(r["count"], 0)
        status, r = self.s.post_json("/api/undo", {})
        self.assertFalse(r["ok"])

    def test_undo_accepted_edit(self):
        original = open(self.main).read()
        jid = self.accept_edit()
        self.assertIn("It goes on here", open(self.main).read())
        status, r = self.s.get_json("/api/undo")
        self.assertEqual(r["count"], 1)
        status, r = self.s.post_json("/api/undo", {})
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["job"], jid)
        self.assertEqual(open(self.main).read(), original)
        status, j = self.s.get_json("/api/job/" + jid)
        self.assertEqual(j["proposal"]["state"], "undone")

    def test_undo_hand_edits_newest_first(self):
        original = open(self.main).read()
        lines = original.split("\n")
        first = "\n".join(lines[15:19])
        status, r = self.s.post_json("/api/edit", {"file": "main.tex", "start": 16, "end": 19,
                                                   "original": first, "text": first + " ONE"})
        self.assertTrue(r["ok"], r)
        status, r = self.s.post_json("/api/edit", {"file": "main.tex", "start": 16, "end": 19,
                                                   "original": first + " ONE", "text": first + " TWO"})
        self.assertTrue(r["ok"], r)
        self.s.post_json("/api/undo", {})
        self.assertIn(" ONE", open(self.main).read())
        self.s.post_json("/api/undo", {})
        self.assertEqual(open(self.main).read(), original)

    def test_refuses_when_file_changed_outside(self):
        self.accept_edit()
        with open(self.main, "a") as fh:
            fh.write("% changed elsewhere\n")
        status, r = self.s.post_json("/api/undo", {})
        self.assertFalse(r["ok"])
        self.assertIn("changed elsewhere", open(self.main).read())


class Stop(GalleyTestCase):
    def setUp(self):
        super().setUp()
        os.environ["GALLEY_TEST_AGENT_DELAY"] = "20"
        self.s = self.start()

    def tearDown(self):
        os.environ.pop("GALLEY_TEST_AGENT_DELAY", None)
        super().tearDown()

    def test_stop_running_agent(self):
        status, r = self.s.post_json("/api/ask", {"mode": "explain", "question": "slow", "anchor": PASSAGE})
        jid = r["job"]
        time.sleep(0.5)
        t = time.time()
        status, r = self.s.post_json("/api/stop", {"job": jid})
        self.assertTrue(r["ok"], r)
        j = self.s.wait_job(jid, timeout=10)
        self.assertEqual(j["status"], "stopped", j)
        self.assertLess(time.time() - t, 5)
        record = self.s.app.record.read()
        self.assertIn("stopped", record)

    def test_agents_end_when_galley_exits(self):
        status, r = self.s.post_json("/api/ask", {"mode": "explain", "question": "slow", "anchor": PASSAGE})
        time.sleep(0.5)
        proc = self.s.app.jobs.jobs[r["job"]]["proc"]
        self.s.app.jobs.stop_all()
        proc.wait(timeout=5)
        self.assertIsNotNone(proc.returncode)
