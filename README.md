# Grounded or not

A small checker that takes a **reference document** (for example a support
policy) and an **AI answer**, splits the answer into claims, and says for each
claim whether the document supports it.

It is deterministic and uses only the Python standard library (3.9+): no API
keys, no models, no installs.

**Live demo:** https://mrvickyjain07.github.io/grounded-or-not/. Paste a policy
and an answer, or click an example. The page runs `docs/checker.js`, a
JavaScript port of the checker. `tests/test_web_parity.py` runs every case
through both versions and fails if any report differs (skipped if Node.js
isn't installed).

## Run it

```bash
python -m unittest -v                      # the tests
python -m grounded --cases                 # every example case, with explanations
python -m grounded examples/return_policy.txt examples/answers/mixed.txt
```

Other options:

```bash
python -m grounded REFERENCE ANSWER --json                        # machine-readable
python -m grounded REFERENCE ANSWER --require "Final sale items cannot be returned."
echo "Returns are accepted within 60 days." | python -m grounded examples/return_policy.txt -
```

The exit code is `0` only when every claim is supported and no required fact
is missing, so the CLI can gate a pipeline.

Sample output (`examples/answers/mixed.txt`):

```
  ✔ SUPPORTED    Returns are accepted within 30 days of delivery.
      coverage 1.00: claim is covered by the reference
      closest reference: "Returns are accepted within 30 days of delivery."
  ~ PARTIAL      Refunds usually arrive within 5 business days.
      coverage 0.60: part of the claim is in the reference; the rest is added
      closest reference: "Refunds are issued to the original payment method within 5 business days after we receive the return."
      words not in that passage: arriv, usual
  ✘ UNSUPPORTED  We will also email you a prepaid label right away.
      coverage 0.20: the reference does not say this
      ...
Overall: partially supported (score 0.50)
```

## How it works

All the logic is in [`grounded/checker.py`](grounded/checker.py).

1. **Claims.** The answer is split into sentences; each sentence is one claim.
2. **Normalising.** Text is lower-cased, stopwords are dropped, words are
   crudely stemmed (`refunds`/`refunded` → `refund`), numbers are pulled out
   (`thirty` → 30), and negation words (`not`, `never`, `cannot`, `n't`) are
   recorded.
3. **Best match.** Each claim is compared with every reference sentence.
   *Coverage* is the share of the claim's content words that the sentence
   contains. If no single sentence covers the claim, it also tries pairs of
   adjacent sentences, because answers often merge two policy lines.
4. **Verdict per claim:**

   | Verdict | Rule |
   |---|---|
   | `SUPPORTED` | coverage ≥ 0.75, numbers agree, negation agrees |
   | `CONTRADICTED` | coverage ≥ 0.5 but a number or the negation differs ("60 days" vs "30 days", "can" vs "cannot") |
   | `PARTIAL` | coverage 0.5 – 0.75: part is grounded, part is added |
   | `UNSUPPORTED` | none of the above |
   | `OFF_TOPIC` | under 15% of the claim's words appear anywhere in the reference |

5. **Overall verdict.** Each claim scores 1 (supported), 0.5 (partial) or 0.
   The average gives `supported` (all 1), `not supported` (all 0), or
   `partially supported`.
6. **Required facts (stretch).** With `--require`, the checker reports any
   required fact that no answer sentence states.

Every verdict comes with the closest reference passage and the claim's words
that passage lacks, so a person can see *why* it decided what it did.

## Cases

The hand-written cases are in [`examples/cases.json`](examples/cases.json), all
against [`examples/return_policy.txt`](examples/return_policy.txt), a made-up
returns policy:

| Case | Expected |
|---|---|
| supported | every claim is supported |
| not supported | 60 days (contradicts 30), final sale returnable (contradicts "cannot"), store credit (not in policy) |
| in between | one supported, one partial, one invented claim |
| contradicts the reference | wrong number, flipped negation |
| off topic | store hours, parking |
| leaves out a required fact | true, but omits the final-sale rule |
| negation regression | a bug I found and fixed (see NOTES.md) |
| 2 × **known failure** | cases the checker gets wrong, kept as tests |

`tests/test_cases.py` runs every case and checks every claim's verdict, the
overall verdict and the missing facts. Known failures are asserted to *still*
fail, so they stay documented, and the test says so if one starts passing.

See [NOTES.md](NOTES.md) for where the checker gets it wrong and what I'd change.
