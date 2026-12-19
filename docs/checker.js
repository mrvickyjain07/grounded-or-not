/* JavaScript port of grounded/checker.py, for the browser demo.
 *
 * Keep this in step with the Python version: tests/test_web_parity.py runs
 * every case through both and fails if any verdict differs.
 */
(function (root) {
  "use strict";

  const SUPPORTED = "SUPPORTED", PARTIAL = "PARTIAL", UNSUPPORTED = "UNSUPPORTED",
    CONTRADICTED = "CONTRADICTED", OFF_TOPIC = "OFF_TOPIC";

  const SUPPORTED_AT = 0.75, PARTIAL_AT = 0.5, CONTRADICTION_AT = 0.5, OFF_TOPIC_BELOW = 0.15;

  const STOPWORDS = new Set((
    "a an the and or but if then so as of to in on at by for from with within into about " +
    "is are was were be been being am do does did have has had will would shall should can " +
    "could may might must i you your yours we our us they them their it its this that these " +
    "those there here what which who whom when where how all any also just only very long please " +
    "yes sure up out over under after before than too s ll re ve d m get go goes back"
  ).split(" "));

  const NEGATIONS = new Set(["not", "no", "never", "cannot", "without", "none", "nor"]);

  const NUMBER_WORDS = {
    zero: 0, one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8,
    nine: 9, ten: 10, eleven: 11, twelve: 12, fourteen: 14, fifteen: 15, twenty: 20,
    thirty: 30, forty: 40, fifty: 50, sixty: 60, ninety: 90, hundred: 100,
  };

  const STRIP = " -*•\t";
  function strip(s) {
    let a = 0, b = s.length;
    while (a < b && STRIP.includes(s[a])) a++;
    while (b > a && STRIP.includes(s[b - 1])) b--;
    return s.slice(a, b);
  }

  function splitSentences(text) {
    return text.trim().split(/(?<=[.!?;])\s+|\n+/).map(strip).filter(Boolean);
  }

  function stem(word) {
    if (word.endsWith("ss")) return word;
    for (const suffix of ["ing", "ed", "es", "s", "ly"]) {
      if (word.endsWith(suffix) && word.length - suffix.length >= 3) {
        word = word.slice(0, -suffix.length);
        const n = word.length;
        if (n > 3 && word[n - 1] === word[n - 2] && !"lsz".includes(word[n - 1])) {
          word = word.slice(0, -1);
        }
        break;
      }
    }
    if (word.endsWith("e") && word.length > 3) word = word.slice(0, -1);
    return word;
  }

  function rawTokens(text) {
    text = text.toLowerCase()
      .split("can't").join("can not")
      .split("won't").join("will not")
      .split("n't").join(" not")
      .split("’").join("'")
      .replace(/(\d),(\d)/g, "$1$2");
    return text.match(/\d+(?:\.\d+)?|[a-z]+/g) || [];
  }

  function analyse(text) {
    const words = new Set(), numbers = new Set();
    let negated = false;
    for (const tok of rawTokens(text)) {
      if (/^\d/.test(tok)) numbers.add(parseFloat(tok));
      else if (Object.prototype.hasOwnProperty.call(NUMBER_WORDS, tok)) numbers.add(NUMBER_WORDS[tok]);
      else if (NEGATIONS.has(tok)) negated = true;
      else if (!STOPWORDS.has(tok)) words.add(stem(tok));
    }
    return { words, numbers, negated };
  }

  const isSubset = (a, b) => [...a].every((x) => b.has(x));
  const minus = (a, b) => [...a].filter((x) => !b.has(x));
  const round = (x, d) => Math.round(x * 10 ** d) / 10 ** d;

  function coverage(claim, passage) {
    if (claim.words.size === 0) {
      return claim.numbers.size && isSubset(claim.numbers, passage.numbers) ? 1 : 0;
    }
    return [...claim.words].filter((w) => passage.words.has(w)).length / claim.words.size;
  }

  function passages(reference) {
    const sents = splitSentences(reference);
    const pairs = [];
    for (let i = 0; i + 1 < sents.length; i++) pairs.push(sents[i] + " " + sents[i + 1]);
    return [sents, pairs];
  }

  function bestMatch(c, texts) {
    let best = null;
    for (const text of texts) {
      const bag = analyse(text);
      const cov = coverage(c, bag);
      const agrees = (isSubset(c.numbers, bag.numbers) ? 1 : 0) + (c.negated === bag.negated ? 1 : 0);
      const key = [round(cov, 6), agrees, -text.length];
      if (best === null || greater(key, best.key)) best = { key, text, bag, cov };
    }
    return best;
  }

  function greater(a, b) {
    for (let i = 0; i < a.length; i++) {
      if (a[i] !== b[i]) return a[i] > b[i];
    }
    return false;
  }

  const fmt = (nums) => [...nums].sort((x, y) => x - y).map(String).join(", ");

  function checkClaim(claim, reference) {
    const c = analyse(claim);
    const doc = analyse(reference);
    const [singles, pairs] = passages(reference);
    let best = bestMatch(c, singles);
    if (best.cov < SUPPORTED_AT && pairs.length) {
      const pair = bestMatch(c, pairs);
      if (pair.cov > best.cov) best = pair;
    }
    const missing = minus(c.words, best.bag.words).sort();
    const docCov = coverage(c, doc);

    const result = (verdict, reason) => ({
      claim, verdict, coverage: round(best.cov, 2),
      evidence: verdict === OFF_TOPIC ? null : best.text,
      missing_words: missing, reason,
    });

    if (docCov < OFF_TOPIC_BELOW) {
      return result(OFF_TOPIC, "almost none of the claim's words appear in the reference");
    }
    const extraNums = minus(c.numbers, best.bag.numbers);
    const numbersConflict = extraNums.length > 0;
    const negationConflict = c.negated !== best.bag.negated;

    if (best.cov >= CONTRADICTION_AT && (numbersConflict || negationConflict)) {
      if (numbersConflict) {
        return result(CONTRADICTED,
          `claim says ${fmt(extraNums)}; reference says ${fmt(best.bag.numbers) || "none"}`);
      }
      return result(CONTRADICTED, "claim and reference disagree on negation (e.g. can vs cannot)");
    }
    if (numbersConflict) return result(UNSUPPORTED, "claim contains numbers the reference does not give");
    if (best.cov >= SUPPORTED_AT) return result(SUPPORTED, "claim is covered by the reference");
    if (best.cov >= PARTIAL_AT) return result(PARTIAL, "part of the claim is in the reference; the rest is added");
    return result(UNSUPPORTED, "the reference does not say this");
  }

  const CLAIM_SCORES = { SUPPORTED: 1, PARTIAL: 0.5, UNSUPPORTED: 0, CONTRADICTED: 0, OFF_TOPIC: 0 };

  function missingRequiredFacts(answer, required) {
    const sentences = splitSentences(answer);
    return required.filter((fact) => {
      const f = analyse(fact);
      return !sentences.some((s) => {
        const b = analyse(s);
        return coverage(f, b) >= SUPPORTED_AT && isSubset(f.numbers, b.numbers) && f.negated === b.negated;
      });
    });
  }

  function check(reference, answer, required) {
    required = required || [];
    const claims = splitSentences(answer).map((s) => checkClaim(s, reference));
    if (!claims.length) return { overall: "not supported", score: 0, claims: [], missing_required: required.slice() };
    const score = claims.reduce((t, c) => t + CLAIM_SCORES[c.verdict], 0) / claims.length;
    const overall = score === 1 ? "supported" : score === 0 ? "not supported" : "partially supported";
    return { overall, score: round(score, 2), claims, missing_required: missingRequiredFacts(answer, required) };
  }

  const api = { check, checkClaim, splitSentences };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.Grounded = api;
})(this);
