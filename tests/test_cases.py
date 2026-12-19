"""Run every hand-written case in examples/cases.json through the checker."""

import json
import unittest
from pathlib import Path

from grounded import check
from grounded.__main__ import main

ROOT = Path(__file__).resolve().parent.parent
CASES = json.loads((ROOT / "examples" / "cases.json").read_text())["cases"]


def run(case):
    reference = (ROOT / case["reference"]).read_text()
    return check(reference, case["answer"], case.get("required"))


class TestCases(unittest.TestCase):
    def test_cases(self):
        for case in CASES:
            if case.get("known_failure"):
                continue
            with self.subTest(case=case["name"]):
                report = run(case)
                self.assertEqual([c.verdict for c in report.claims], case["expected_claims"])
                self.assertEqual(report.overall, case["expected_overall"])
                self.assertEqual(report.missing_required, case.get("expected_missing", []))

    def test_known_failures_still_fail(self):
        """Documented blind spots (see NOTES.md). If one of these starts
        getting the right answer, the checker improved: move the case into
        the normal set."""
        for case in CASES:
            if not case.get("known_failure"):
                continue
            with self.subTest(case=case["name"]):
                report = run(case)
                self.assertNotEqual([c.verdict for c in report.claims], case["expected_claims"],
                                    "known failure now passes; promote it to a normal case")


class TestCLI(unittest.TestCase):
    def test_exit_codes(self):
        policy = str(ROOT / "examples" / "return_policy.txt")
        answers = ROOT / "examples" / "answers"
        import io, contextlib
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main([policy, str(answers / "supported.txt")]), 0)
            self.assertEqual(main([policy, str(answers / "unsupported.txt")]), 1)
            self.assertEqual(main([policy, str(answers / "mixed.txt")]), 1)


if __name__ == "__main__":
    unittest.main()
