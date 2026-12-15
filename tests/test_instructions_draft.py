"""galley 1.0.2: the instructions banner ("Not now" for this run, "Don't ask again" for the document)
and drafts with an agent (started from the page, listed while they run, written to the session record)."""
import json
import os
import sys

from helpers import ROOT, GalleyTestCase, write_config


class Banner(GalleyTestCase):
    def doc(self):
        return self.s.get_json("/api/doc")[1]

    def test_not_now_lasts_for_this_run_only(self):
        self.s = self.start()
        self.assertFalse(self.doc()["instructions_snoozed"])
        status, r = self.s.post_json("/api/instructions", {"snooze": True})
        self.assertTrue(r["ok"])
        d = self.doc()
        self.assertTrue(d["instructions_snoozed"])
        self.assertFalse(d["settings"]["instructions_dont_ask"])
        self.s.close()
        self.s = self.server = self.start()  # galley restarted
        self.assertFalse(self.doc()["instructions_snoozed"])

    def test_dont_ask_again_is_saved_for_the_document(self):
        self.s = self.start()
        self.s.post_json("/api/instructions", {"skip": True})
        self.s.close()
        self.s = self.server = self.start()
        self.assertTrue(self.doc()["settings"]["instructions_dont_ask"])

    def test_old_not_now_no_longer_hides_the_banner(self):
        """Before 1.0.2, "Not now" saved instructions_skipped for good; that key is now ignored."""
        os.makedirs(os.path.join(self.docdir, "galley"), exist_ok=True)
        with open(os.path.join(self.docdir, "galley", "settings.json"), "w") as fh:
            json.dump({"main": "main.tex", "instructions_skipped": True}, fh)
        self.s = self.start()
        d = self.doc()
        self.assertFalse(d["settings"]["instructions_dont_ask"])
        self.assertFalse(d["instructions_snoozed"])
        self.assertFalse(d["instructions_exist"])

    def test_page_defines_what_it_calls(self):
        """1.0.0 to 1.0.1 called an undefined runInBackground, so "Draft with agent" never started an agent."""
        with open(os.path.join(ROOT, "static", "app.js"), encoding="utf-8") as fh:
            js = fh.read()
        self.assertNotIn("runInBackground", js)
        for name in ("trackDraft", "finishDraft", "refreshBanner"):
            self.assertIn("function %s(" % name, js)
        for action in ("draft", "write", "snooze", "never"):
            self.assertIn('data-instr="%s"' % action, js)


class Drafts(GalleyTestCase):
    def record(self):
        with open(self.s.app.record.path, encoding="utf-8") as fh:
            return fh.read()

    def test_draft_listed_while_running_then_written_and_recorded(self):
        os.environ["GALLEY_TEST_AGENT_DELAY"] = "1.5"
        try:
            self.s = self.start()
            status, r = self.s.post_json("/api/instructions/draft", {"text": ""})
            jid = r["job"]
            status, running = self.s.get_json("/api/jobs/running")
            items = [j for j in running["items"] if j["id"] == jid]
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0]["kind"], "instructions")
            self.assertTrue(items[0]["started"] and items[0]["agent_label"])
            self.assertIn("Instructions draft started", self.record())
            j = self.s.wait_job(jid)
        finally:
            os.environ.pop("GALLEY_TEST_AGENT_DELAY", None)
        self.assertEqual(j["status"], "done", j)
        self.assertTrue(os.path.exists(os.path.join(self.docdir, "galley", "instructions.md")))
        self.assertRegex(self.record(), r"Instructions drafted by Mock in \d+ s")

    def test_failed_draft_is_recorded(self):
        write_config({"agents": {"mock": {"label": "Mock", "command": [sys.executable, "-c", "import sys; sys.exit(3)"],
                                          "result": "stdout", "model": "", "efforts": []}}})
        self.s = self.start()
        status, r = self.s.post_json("/api/instructions/draft", {"text": ""})
        j = self.s.wait_job(r["job"])
        self.assertEqual(j["status"], "error")
        self.assertRegex(self.record(), r"Instructions draft failed · Mock\n\nAfter \d+ s\. Error:")
        self.assertFalse(os.path.exists(os.path.join(self.docdir, "galley", "instructions.md")))

    def test_prompt_stays_near_the_document(self):
        import galley_server
        self.assertIn("Do not follow their pointers", galley_server.INSTRUCTIONS_PROMPT)
        self.assertNotIn("anything they point to", galley_server.INSTRUCTIONS_PROMPT)
