"""Deterministic grounding checker.

Given a reference document and an AI answer, split the answer into claims and
decide for each claim whether the reference supports it.

How a claim is judged
---------------------
1. Normalise both texts into "content words" (lower-cased, crude-stemmed,
   stopwords removed) and numbers (digits and number words like "thirty").
2. Compare the claim with every reference sentence and every pair of adjacent
   sentences. The best match is the one that covers the most of the claim's
   content words.
3. Decide on a verdict:
   - SUPPORTED     most content words are covered, numbers agree, and the
                   claim and its match agree on negation ("can" vs "cannot").
   - CONTRADICTED  the claim is clearly about the same thing as a reference
                   sentence but its numbers or negation differ.
   - PARTIAL       about half the claim is covered; the rest is the
                   assistant's own addition.
   - UNSUPPORTED   the reference doesn't say this.
   - OFF_TOPIC     the claim shares almost no vocabulary with the reference.

This is word overlap, not understanding. See NOTES.md for where it breaks.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict

SUPPORTED = "SUPPORTED"
PARTIAL = "PARTIAL"
UNSUPPORTED = "UNSUPPORTED"
CONTRADICTED = "CONTRADICTED"
OFF_TOPIC = "OFF_TOPIC"

# Thresholds on "coverage": the share of a claim's content words found in the
# best-matching reference passage.
SUPPORTED_AT = 0.75
PARTIAL_AT = 0.5
CONTRADICTION_AT = 0.5  # how related a claim must be before a mismatch counts as a contradiction
OFF_TOPIC_BELOW = 0.15  # share of claim words found anywhere in the reference

STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "if", "then", "so", "as", "of", "to",
    "in", "on", "at", "by", "for", "from", "with", "within", "into", "about",
    "is", "are", "was", "were", "be", "been", "being", "am", "do", "does",
    "did", "have", "has", "had", "will", "would", "shall", "should", "can",
    "could", "may", "might", "must", "i", "you", "your", "yours", "we", "our",
    "us", "they", "them", "their", "it", "its", "this", "that", "these",
    "those", "there", "here", "what", "which", "who", "whom", "when", "where",
    "how", "all", "any", "also", "just", "only", "very", "long", "please",
    "yes", "sure", "up", "out", "over", "under", "after", "before", "than",
    "too", "s", "ll", "re", "ve", "d", "m", "get", "go", "goes", "back",
}

NEGATIONS = {"not", "no", "never", "cannot", "without", "none", "nor"}

NUMBER_WORDS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "fourteen": 14, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40,
    "fifty": 50, "sixty": 60, "ninety": 90, "hundred": 100,
}


# --------------------------------------------------------------------------
# Text normalisation
# --------------------------------------------------------------------------

def split_sentences(text: str) -> list[str]:
    """Split on sentence-ending punctuation, semicolons and line breaks."""
    parts = re.split(r"(?<=[.!?;])\s+|\n+", text.strip())
    return [p.strip(" -*•\t") for p in parts if p.strip(" -*•\t")]


def stem(word: str) -> str:
    """Very small suffix stripper. Maps refund/refunds/refunded together."""
    if word.endswith("ss"):
        return word
    for suffix in ("ing", "ed", "es", "s", "ly"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            word = word[: -len(suffix)]
            # shipped -> shipp -> ship
            if len(word) > 3 and word[-1] == word[-2] and word[-1] not in "lsz":
                word = word[:-1]
            break
    if word.endswith("e") and len(word) > 3:
        word = word[:-1]
    return word


def _raw_tokens(text: str) -> list[str]:
    text = text.lower()
    text = text.replace("can't", "can not").replace("won't", "will not")
    text = text.replace("n't", " not").replace("’", "'")
    text = re.sub(r"(\d),(\d)", r"\1\2", text)  # 1,000 -> 1000
    return re.findall(r"\d+(?:\.\d+)?|[a-z]+", text)


@dataclass
class Bag:
    """Normalised view of a piece of text."""

    words: set[str]
    numbers: set[float]
    negated: bool


def analyse(text: str) -> Bag:
    words: set[str] = set()
    numbers: set[float] = set()
    negated = False
    for tok in _raw_tokens(text):
        if tok[0].isdigit():
            numbers.add(float(tok))
        elif tok in NUMBER_WORDS:
            numbers.add(float(NUMBER_WORDS[tok]))
        elif tok in NEGATIONS:
            negated = True
        elif tok not in STOPWORDS:
            words.add(stem(tok))
    return Bag(words, numbers, negated)


# --------------------------------------------------------------------------
# Checking
# --------------------------------------------------------------------------

@dataclass
class ClaimResult:
    claim: str
    verdict: str
    coverage: float
    evidence: str | None
    missing_words: list[str] = field(default_factory=list)
    reason: str = ""


@dataclass
class Report:
    overall: str
    score: float
    claims: list[ClaimResult]
    missing_required: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _coverage(claim: Bag, passage: Bag) -> float:
    if not claim.words:
        return 1.0 if claim.numbers and claim.numbers <= passage.numbers else 0.0
    return len(claim.words & passage.words) / len(claim.words)


def _passages(reference: str) -> tuple[list[str], list[str]]:
    """Single sentences, and adjacent pairs for claims that merge two sentences."""
    sents = split_sentences(reference)
    pairs = [f"{a} {b}" for a, b in zip(sents, sents[1:])]
    return sents, pairs


def _best_match(c: Bag, passages: list[str]):
    """Passage covering most of the claim; ties go to the one that also agrees
    on numbers and negation, then to the shorter one."""
    best = None
    for text in passages:
        bag = analyse(text)
        cov = _coverage(c, bag)
        agrees = (c.numbers <= bag.numbers) + (c.negated == bag.negated)
        key = (round(cov, 6), agrees, -len(text))
        if best is None or key > best[0]:
            best = (key, text, bag, cov)
    return best


def check_claim(claim: str, reference: str) -> ClaimResult:
    c = analyse(claim)
    doc = analyse(reference)

    # Prefer a single sentence. Only fall back to adjacent pairs when no single
    # sentence covers the claim; otherwise a "not" in the neighbouring sentence
    # can leak into the negation check.
    singles, pairs = _passages(reference)
    best = _best_match(c, singles)
    if best[3] < SUPPORTED_AT and pairs:
        pair = _best_match(c, pairs)
        if pair[3] > best[3]:
            best = pair
    _, best_text, best_bag, best_cov = best

    assert best_bag is not None
    missing = sorted(c.words - best_bag.words)
    doc_cov = _coverage(c, doc)

    def result(verdict: str, reason: str) -> ClaimResult:
        evidence = best_text if verdict != OFF_TOPIC else None
        return ClaimResult(claim, verdict, round(best_cov, 2), evidence, missing, reason)

    if doc_cov < OFF_TOPIC_BELOW:
        return result(OFF_TOPIC, "almost none of the claim's words appear in the reference")

    numbers_conflict = bool(c.numbers - best_bag.numbers)
    negation_conflict = c.negated != best_bag.negated

    if best_cov >= CONTRADICTION_AT and (numbers_conflict or negation_conflict):
        if numbers_conflict:
            extra = ", ".join(f"{n:g}" for n in sorted(c.numbers - best_bag.numbers))
            ref = ", ".join(f"{n:g}" for n in sorted(best_bag.numbers)) or "none"
            return result(CONTRADICTED, f"claim says {extra}; reference says {ref}")
        return result(CONTRADICTED, "claim and reference disagree on negation (e.g. can vs cannot)")

    if numbers_conflict:
        # Weakly related claim carrying a number the reference never gives.
        return result(UNSUPPORTED, "claim contains numbers the reference does not give")
    if best_cov >= SUPPORTED_AT:
        return result(SUPPORTED, "claim is covered by the reference")
    if best_cov >= PARTIAL_AT:
        return result(PARTIAL, "part of the claim is in the reference; the rest is added")
    return result(UNSUPPORTED, "the reference does not say this")


CLAIM_SCORES = {SUPPORTED: 1.0, PARTIAL: 0.5, UNSUPPORTED: 0.0, CONTRADICTED: 0.0, OFF_TOPIC: 0.0}


def missing_required_facts(answer: str, required: list[str]) -> list[str]:
    """Return the required facts the answer does not state.

    A fact counts as stated if some answer sentence covers at least 75% of its
    content words and all of its numbers, and agrees with it on negation.
    """
    sentences = split_sentences(answer)
    missing = []
    for fact in required:
        f = analyse(fact)
        found = False
        for s in sentences:
            b = analyse(s)
            if (_coverage(f, b) >= SUPPORTED_AT and f.numbers <= b.numbers
                    and f.negated == b.negated):
                found = True
                break
        if not found:
            missing.append(fact)
    return missing


def check(reference: str, answer: str, required: list[str] | None = None) -> Report:
    """Check every claim in `answer` against `reference`.

    Overall verdict:
      supported            every claim is SUPPORTED
      not supported        no claim is supported, even partly
      partially supported  anything in between
    """
    claims = [check_claim(s, reference) for s in split_sentences(answer)]
    if not claims:
        return Report("not supported", 0.0, [], list(required or []))
    score = sum(CLAIM_SCORES[c.verdict] for c in claims) / len(claims)
    if score == 1.0:
        overall = "supported"
    elif score == 0.0:
        overall = "not supported"
    else:
        overall = "partially supported"
    missing = missing_required_facts(answer, required or [])
    return Report(overall, round(score, 2), claims, missing)
