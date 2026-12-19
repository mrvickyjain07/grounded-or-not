"""CLI: python -m grounded REFERENCE ANSWER [--require FACT ...] [--json]

REFERENCE and ANSWER are file paths; use "-" to read the answer from stdin.
`python -m grounded --cases` runs every case in examples/cases.json.
"""

import argparse
import json
import sys
from pathlib import Path

from .checker import check

ROOT = Path(__file__).resolve().parent.parent
MARK = {"SUPPORTED": "✔", "PARTIAL": "~", "UNSUPPORTED": "✘", "CONTRADICTED": "✘!", "OFF_TOPIC": "?"}


def print_report(report, out=sys.stdout):
    for c in report.claims:
        print(f"{MARK[c.verdict]:>3} {c.verdict:<12} {c.claim}", file=out)
        print(f"      coverage {c.coverage:.2f}: {c.reason}", file=out)
        if c.evidence:
            print(f"      closest reference: \"{c.evidence}\"", file=out)
        if c.missing_words and c.verdict != "SUPPORTED":
            print(f"      words not in that passage: {', '.join(c.missing_words)}", file=out)
    for fact in report.missing_required:
        print(f"  ⚠ MISSING      required fact not stated: {fact}", file=out)
    print(f"Overall: {report.overall} (score {report.score:.2f})", file=out)


def run_cases():
    data = json.loads((ROOT / "examples" / "cases.json").read_text())
    for case in data["cases"]:
        reference = (ROOT / case["reference"]).read_text()
        report = check(reference, case["answer"], case.get("required"))
        print(f"\n=== {case['name']} (expected: {case['expected_overall']}) ===")
        print_report(report)


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m grounded", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("reference", nargs="?", help="path to the reference document")
    p.add_argument("answer", nargs="?", help="path to the AI answer, or - for stdin")
    p.add_argument("--require", action="append", default=[], metavar="FACT",
                   help="a fact the answer must state (repeatable)")
    p.add_argument("--json", action="store_true", help="print the report as JSON")
    p.add_argument("--cases", action="store_true", help="run the bundled example cases")
    args = p.parse_args(argv)

    if args.cases:
        run_cases()
        return 0
    if not (args.reference and args.answer):
        p.error("give REFERENCE and ANSWER, or --cases")

    reference = Path(args.reference).read_text()
    answer = sys.stdin.read() if args.answer == "-" else Path(args.answer).read_text()
    report = check(reference, answer, args.require)
    if args.json:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print_report(report)
    return 0 if report.overall == "supported" and not report.missing_required else 1


if __name__ == "__main__":
    sys.exit(main())
