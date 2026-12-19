# Notes: where it gets it wrong, and what I'd change

## How I checked my own work

- I wrote the three core cases first and read the output for every claim,
  not just the overall verdict. A case can get the right overall label for the
  wrong reason.
- Then I tried answers built to break it (paraphrases, flipped negations,
  dropped conditions). That turned up a real bug, described below, and two
  blind spots that are now tests.
- When a case came out differently from what I expected ("Parking is free
  downtown" is `UNSUPPORTED`, not `OFF_TOPIC`, because "free" appears in the
  policy), I kept the real behaviour and wrote down why. I didn't tune
  thresholds until the test passed.

## Bug found and fixed

An early version compared claims with single sentences and with pairs of
adjacent sentences, all at once. For *"Refunds are issued within 5 business
days, never to the original payment method"*, the best match was the refunds
sentence joined with *"Final sale items cannot be returned."* The `cannot` in
the second sentence satisfied the negation check, so a claim that contradicts
the policy came out **SUPPORTED**. Now pairs are used only when no single
sentence covers the claim. The case is kept as a regression test.

## Known weaknesses

1. **Dropped conditions look supported** (known-failure test). "Return
   shipping is always free" uses only words from "Return shipping is free for
   orders over $50…", so word overlap calls it supported. The checker tests
   whether the claim's words are in the reference, never whether the
   reference's qualifiers made it into the claim. This is the most dangerous
   failure for a support bot, because "always / any / every" overstatements
   are exactly what customers act on.
2. **Morphological negation** (known-failure test). "used" vs "unused",
   "eligible" vs "ineligible": only negation words are detected, not `un-` and
   `in-` prefixes.
3. **Paraphrase is invisible.** "You get your money back in five working
   days" is true but comes out `UNSUPPORTED` (coverage 0.33): no synonyms.
4. **One sentence = one claim.** "30 days and free shipping" is judged as a
   whole, so a supported half can lift an unsupported half to `PARTIAL`.
5. **Off-topic vs unsupported is a vocabulary threshold.** "store credit with a
   10% bonus" is on-topic for a returns policy but shares no words with it, so
   it is labelled `OFF_TOPIC`. Both labels score 0, so the overall verdict is
   unaffected.
6. **Numbers carry no unit or role.** A claim's "5" matches any "5" in the
   passage, whether it means days, dollars or items.
7. **Thresholds (0.75 / 0.5 / 0.15) are set from seven cases.** They are not
   calibrated.

## The one thing I'd change

Replace word overlap with a natural-language-inference (entailment) model, and
**check in both directions**: claim → passage for "is this said?", and
passage → claim for "did the answer drop a condition the passage attaches?".
Weakness 1 is the worst one and needs the second direction. Paraphrase (3) and
morphological negation (2) mostly go away with a real entailment model. I'd
keep the deterministic number and negation checks next to the model as cheap
guards, because NLI models are known to be weak on exact figures.

Before changing anything I'd grow the case set to 50–100 real
(policy, answer) pairs labelled by hand, and report precision and recall on
`SUPPORTED`. A false "supported" is far more costly here than a false
"unsupported", so I'd tune the thresholds for that, not for accuracy.

## Where I stopped

The core and all the stretch goals (missing required facts, contradiction and
off-topic cases, this note) are done. Not done: splitting compound sentences
into separate claims, and any calibration beyond the hand-written cases.
I built it with Claude Code rather than Codex.
