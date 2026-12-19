// Reads [{reference, answer, required}] as JSON on stdin and prints the JS
// checker's reports as JSON. Used by tests/test_web_parity.py.
const { check } = require("../docs/checker.js");
let input = "";
process.stdin.on("data", (d) => (input += d));
process.stdin.on("end", () => {
  const items = JSON.parse(input);
  process.stdout.write(JSON.stringify(items.map((i) => check(i.reference, i.answer, i.required))));
});
