"""Rules alone vs rules + the local language model, on the fair (held-out) test sets.

Needs Ollama running with the configured model (SOLACE_OLLAMA_MODEL, default qwen3.5:9b).
Slow: one model call per journal and per sentence.

    python3 test_cases/run_hybrid_eval.py            # held-out journals and unseen sentences
    python3 test_cases/run_hybrid_eval.py --all      # also the journals the rules were tuned on
    python3 test_cases/run_hybrid_eval.py --fresh    # only the newest held-out batch
"""
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(ROOT, "model"), os.path.join(ROOT, "api")]
from journal import PROMPTS, make_extractor  # noqa: E402
from llm_reader import LlmReader, merge  # noqa: E402
from personalize import OllamaBackend  # noqa: E402
from scoring import QUESTIONS, Scorer  # noqa: E402

TOLERANCE_JOURNAL = 0.2   # share of the item's range, as in run_journal_tests.py
TOLERANCE_SENTENCE = 0.5  # absolute, as in run_nlp_robustness.py


def found(info):
    return info["value"] is not None and info["confidence"] != "low"


def hybrid(extractor, reader, entries, stats):
    items = extractor.extract(entries)["items"]
    missing = [i for i, info in items.items() if not found(info)]
    start = time.perf_counter()
    try:
        ai = reader.read(entries, missing, known=items)
    except Exception as e:  # the app falls back to rules; so does the evaluation
        print(f"  model call failed: {type(e).__name__}: {e}")
        ai = {}
    stats["seconds"].append(time.perf_counter() - start)
    return items, merge(items, ai)


def journals(extractor, reader, scorer, cases, stats):
    totals = {"rules": [0, 0, [], 0, 0, []], "hybrid": [0, 0, [], 0, 0, []]}
    for c in cases:
        entries = dict(zip(PROMPTS, c["entries"]))
        rules, both = hybrid(extractor, reader, entries, stats)
        stated, truth = set(c["stated"]), c["truth"]
        for name, items in (("rules", rules), ("hybrid", both)):
            t = totals[name]
            hits = [i for i in stated if found(items[i])]
            t[0] += len(hits)
            t[1] += len(stated)
            t[2] += [abs(items[i]["value"] - truth[i]) / (QUESTIONS[i][2] - QUESTIONS[i][1])
                     for i in hits]
            t[3] += sum(found(items[i]) for i in scorer.items if i not in stated)
            t[4] += len(scorer.items) - len(stated)
            filled = {i: items[i]["value"] if found(items[i]) else truth[i] for i in scorer.items}
            t[5].append(abs(scorer.score(filled)["overall"] - scorer.score(truth)["overall"]))
        for i in sorted(stated):
            if not found(rules[i]) and found(both[i]):
                err = abs(both[i]["value"] - truth[i]) / (QUESTIONS[i][2] - QUESTIONS[i][1])
                flag = "" if err <= TOLERANCE_JOURNAL else "   <-- WRONG"
                print(f"  {c['name']:24} {i:18} AI {both[i]['value']:g} (true {truth[i]:g})"
                      f"  \"{both[i]['evidence']}\"{flag}")
        for i in scorer.items:
            if i not in stated and found(both[i]) and not found(rules[i]):
                print(f"  {c['name']:24} {i:18} AI invented {both[i]['value']:g}"
                      f"  \"{both[i]['evidence']}\"")
    for name, (hit, stated, errors, invented, unstated, gaps) in totals.items():
        errors = np.array(errors)
        print(f"  {name:7} coverage {hit}/{stated} ({hit / stated:.0%}), "
              f"accurate {np.mean(errors <= TOLERANCE_JOURNAL):.0%}, "
              f"invented {invented}/{unstated}, score gap mean {np.mean(gaps):.1f} "
              f"worst {np.max(gaps):.1f}")


def sentences(extractor, reader, cases, stats):
    rules_ok = hybrid_ok = hints = 0
    for item, text, expected in cases:
        rules, both = hybrid(extractor, reader, {PROMPTS[0]: text}, stats)
        ok = lambda info: found(info) and abs(info["value"] - expected) <= TOLERANCE_SENTENCE
        rules_ok += ok(rules[item])
        hybrid_ok += ok(both[item])
        info = both[item]
        if not ok(info):
            hints += info["value"] is not None and abs(info["value"] - expected) <= TOLERANCE_SENTENCE
            got = "nothing" if info["value"] is None else f"{info['value']:g} ({info['confidence']})"
            print(f"  miss {item:18} {got:14} expected {expected:<5g} \"{text}\"")
    print(f"  rules {rules_ok}/{len(cases)}, hybrid {hybrid_ok}/{len(cases)}; "
          f"{hints} more right but unverified, shown as hints")


def main():
    scorer = Scorer()
    extractor = make_extractor(scorer.items)
    backend = OllamaBackend()
    if not backend.available:
        sys.exit(f"Ollama isn't running with {backend.model}.")
    classifier = extractor.safety.classifier
    embed = (lambda texts: classifier.model.encode(texts, normalize_embeddings=True)
             ) if classifier is not None and "--no-topic" not in sys.argv else None
    reader = LlmReader(lambda s, u, sch: backend.complete(s, u, sch, temperature=0,
                                                         timeout=120, context=8192,
                                                         seed=7), embed)
    stats = {"seconds": []}
    cases = json.load(open(os.path.join(HERE, "journal_cases.json")))["cases"]
    unseen = json.load(open(os.path.join(HERE, "nlp_unseen.json")))

    if "--fresh" in sys.argv:
        print("== Fresh held-out journals (nothing tuned on them) ==")
        journals(extractor, reader, scorer, [c for c in cases if c.get("fresh")], stats)
        print(f"\nModel time per call: median {np.median(stats['seconds']):.1f}s, "
              f"slowest {max(stats['seconds']):.1f}s ({len(stats['seconds'])} calls)")
        return
    print("== Held-out journals ==")
    journals(extractor, reader, scorer, [c for c in cases if c.get("held_out")], stats)
    if "--all" in sys.argv:
        print("\n== Journals the rules were tuned on ==")
        journals(extractor, reader, scorer, [c for c in cases if not c.get("held_out")], stats)
    print("\n== Unseen sentences ==")
    sentences(extractor, reader, unseen["values"], stats)
    print("\n== Unseen negations ==")
    sentences(extractor, reader, unseen["negations"], stats)
    s = np.array(stats["seconds"])
    print(f"\nModel time per call: median {np.median(s):.1f}s, slowest {s.max():.1f}s "
          f"({len(s)} calls)")


if __name__ == "__main__":
    main()
