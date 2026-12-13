"""Section numbers from an out-of-date build: headings added since the build must not shift
the numbers of the headings after them."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import latex_doc  # noqa: E402


def toc(entries):
    t = {}
    for level, num, title in entries:
        e = (num, latex_doc.toc_title_key(title))
        t.setdefault(level, []).append(e)
        t.setdefault("order", []).append((level,) + e)
    return t


OLD_BUILD = toc([(1, "1", "Intro"), (2, "A", "First"), (2, "B", "Second"),
                 (1, "2", "Next"), (2, "A", "Third"),
                 (1, "3", "Last"), (1, "A", "Appendix one"), (2, "1", "App sub")])


class StaleToc(unittest.TestCase):
    def number(self, headings, appendix_at=None):
        n = latex_doc.Numbering({}, toc=OLD_BUILD)
        out = []
        for i, (level, title) in enumerate(headings):
            if appendix_at == i:
                n.appendix = True
            out.append(n.bump_section(level, title))
        return out

    def test_up_to_date(self):
        got = self.number([(1, "Intro"), (2, "First"), (2, "Second"), (1, "Next"), (2, "Third"),
                           (1, "Last"), (1, "Appendix one"), (2, "App sub")], appendix_at=6)
        self.assertEqual(got, ["1", "A", "B", "2", "A", "3", "A", "1"])

    def test_added_subsection_and_section(self):
        got = self.number([(1, "Intro"), (2, "First"), (2, "Second"), (2, "New sub"),
                           (1, "Next"), (2, "Third"), (1, "New section"), (1, "Last"),
                           (1, "Appendix one"), (2, "App sub")], appendix_at=8)
        self.assertEqual(got, ["1", "A", "B", "C", "2", "A", "3", "4", "A", "1"])

    def test_next_label(self):
        self.assertEqual([latex_doc.next_label(x) for x in ("A", "9", "C.1")], ["B", "10", "C.2"])


if __name__ == "__main__":
    unittest.main()
