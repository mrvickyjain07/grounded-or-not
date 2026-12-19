"""The web demo runs a JavaScript port of the checker (docs/checker.js).
This test runs the same inputs through both and requires identical reports.
Skipped when Node.js is not installed."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

from grounded import check

ROOT = Path(__file__).resolve().parent.parent
POLICY = (ROOT / "examples" / "return_policy.txt").read_text()

EXTRA_ANSWERS = [
    "You get your money back in five working days.",
    "Returns are not accepted within 30 days of delivery.",
    "Refunds are issued within 5 business days, never to the original payment method.",
    "Orders over $50 get free return shipping. Orders under $50 pay a $6 fee.",
    "Shipping is free on orders over $1,000!\n- You can't exchange items.\n* Thirty days.",
    "",
    "42.",
]


class TestWebParity(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js not installed")
    def test_js_matches_python(self):
        cases = json.loads((ROOT / "examples" / "cases.json").read_text())["cases"]
        items = [
            {"reference": (ROOT / c["reference"]).read_text(), "answer": c["answer"],
             "required": c.get("required", [])}
            for c in cases
        ] + [{"reference": POLICY, "answer": a, "required": []} for a in EXTRA_ANSWERS]

        out = subprocess.run(["node", str(ROOT / "tests" / "web_parity.js")],
                             input=json.dumps(items), capture_output=True, text=True, check=True)
        js_reports = json.loads(out.stdout)

        for item, js in zip(items, js_reports):
            with self.subTest(answer=item["answer"][:60]):
                py = check(item["reference"], item["answer"], item["required"]).to_dict()
                self.assertEqual(js, py)


if __name__ == "__main__":
    unittest.main()
