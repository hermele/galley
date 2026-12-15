"""galley 1.0.2: framed boxes and paragraph boxes, proof headings with their own title, and the
agent settings (model, thinking level and Fast passed explicitly)."""
import json
import os
import sys
import tempfile

from helpers import ROOT, GalleyTestCase, write_config
import galley_server
from test_structure import parse_text, walk

PASSAGE = {"kind": "block", "file": "main.tex", "start": 16, "end": 19, "hash": "x"}


def html_of(body: str) -> str:
    d = parse_text("\\documentclass{article}\n\\begin{document}\n" + body + "\n\\end{document}\n")
    return "\n".join(b.get("html", "") for b in walk(d["blocks"]))


class Boxes(GalleyTestCase):
    def test_fbox_around_parbox(self):
        h = html_of("\\noindent\\fbox{\\parbox{\\dimexpr\\textwidth-2\\fboxsep-2\\fboxrule}{\\textbf{Status.} "
                    "Agent-written notes.}}")
        self.assertIn('<span class="fbox"><span class="parbox"><strong>Status.</strong> Agent-written notes.</span></span>', h)
        for leftover in ("dimexpr", "fboxsep", "textwidth", 'class="unknown"'):
            self.assertNotIn(leftover, h)

    def test_parbox_optional_arguments_and_framebox(self):
        h = html_of("\\parbox[t][3cm][s]{0.5\\linewidth}{Inside.} and \\framebox[4cm][l]{Framed.}")
        self.assertIn('<span class="parbox">Inside.</span>', h)
        self.assertIn('<span class="fbox">Framed.</span>', h)
        self.assertNotIn("linewidth", h)
        self.assertNotIn("4cm", h)

    def test_minipage_width_not_shown(self):
        h = html_of("\\begin{minipage}[t]{0.9\\textwidth}\nBoxed text.\n\\end{minipage}")
        self.assertIn("Boxed text.", h)
        self.assertNotIn("textwidth", h)
        self.assertNotIn("0.9", h)

    def test_proof_heading_is_its_title(self):
        """\\begin{proof}[Proof of Theorem 1] prints "Proof of Theorem 1.", not "Proof of Proof of ..."."""
        with open(os.path.join(ROOT, "static", "app.js"), encoding="utf-8") as fh:
            js = fh.read()
        self.assertIn('${b.title_html || "Proof"}.', js)
        self.assertNotIn("Proof of ${b.title_html}", js)


RECORDER = r'''
import json, os, sys
sys.stdin.read()
with open(os.environ["GALLEY_TEST_ARGV"], "a") as fh:
    fh.write(json.dumps({"argv": sys.argv[1:], "effort_env": os.environ.get("CLAUDE_CODE_EFFORT_LEVEL")}) + "\n")
print("Recorded.")
'''


class AgentSettings(GalleyTestCase):
    def setUp(self):
        super().setUp()
        tmp = tempfile.mkdtemp(prefix="galley-rec-")
        script = os.path.join(tmp, "recorder.py")
        with open(script, "w") as fh:
            fh.write(RECORDER)
        self.argv_log = os.path.join(tmp, "argv.jsonl")
        os.environ["GALLEY_TEST_ARGV"] = self.argv_log
        os.environ["CLAUDE_CODE_EFFORT_LEVEL"] = "max"
        write_config({"agents": {"rec": {
            "label": "Recorder", "command": [sys.executable, script], "result": "stdout",
            "model": "m1", "model_args": ["--model", "{model}"],
            "efforts": ["low", "high"], "default_effort": "low", "effort_args": ["--effort", "{effort}"],
            "fast_args": ["--fast"], "standard_args": ["--standard"], "unset_env": ["CLAUDE_CODE_EFFORT_LEVEL"]}},
            "default_agent": "rec"})
        self.s = self.start()

    def tearDown(self):
        os.environ.pop("GALLEY_TEST_ARGV", None)
        os.environ.pop("CLAUDE_CODE_EFFORT_LEVEL", None)
        super().tearDown()

    def ask(self, **choice):
        status, r = self.s.post_json("/api/ask", dict({"mode": "explain", "question": "hello", "anchor": PASSAGE,
                                                       "agent": "rec"}, **choice))
        j = self.s.wait_job(r["job"])
        self.assertEqual(j["status"], "done", j)
        with open(self.argv_log) as fh:
            return json.loads(fh.read().splitlines()[-1]), j

    def test_fast_effort_and_model_passed(self):
        rec, j = self.ask(effort="high", fast=True)
        self.assertEqual(rec["argv"], ["--model", "m1", "--effort", "high", "--fast"])
        self.assertIsNone(rec["effort_env"])  # removed, since it would override --effort
        self.assertIn("fast", j["agent_label"])

    def test_standard_speed_and_default_effort(self):
        rec, j = self.ask(effort="bogus")
        self.assertEqual(rec["argv"], ["--model", "m1", "--effort", "low", "--standard"])
        self.assertNotIn("fast", j["agent_label"])

    def test_page_learns_which_agents_offer_fast(self):
        status, d = self.s.get_json("/api/doc")
        self.assertTrue(d["agent_settings"]["rec"]["fast"])


class Defaults(GalleyTestCase):
    def test_default_models_and_options(self):
        codex, claude = galley_server.DEFAULT_AGENTS["codex"], galley_server.DEFAULT_AGENTS["claude"]
        self.assertEqual(codex["model"], "gpt-6.3-astra")
        self.assertEqual(codex["efforts"], ["low", "medium", "high"])
        self.assertEqual(codex["fast_args"], ["-c", 'service_tier="fast"'])
        self.assertNotIn("model_from", codex)
        self.assertEqual(claude["model"], "claude-opus-5-5")
        self.assertEqual(claude["efforts"], ["low", "medium", "high", "xhigh", "max"])
        self.assertEqual(claude["default_effort"], "medium")
        self.assertEqual(claude["effort_args"], ["--effort", "{effort}"])
        self.assertNotIn("fast_args", claude)  # no Fast option for Claude Code
        self.assertFalse(json.loads(claude["standard_args"][1])["fastMode"])
