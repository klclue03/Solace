"""Measures the safety detector (model/safety.py).

1. Cross-validation on the training examples (how well the approach generalises within them).
2. Held-out crisis and everyday sentences the detector was never trained or tuned on.
3. False alarms on ordinary journals: every sentence of the non-crisis journals in
   journal_cases.json, and whether any whole journal gets flagged.
"""

import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "model"))
from safety import (ASK, CRISIS as CRISIS_LEVEL, EMBEDDING_MODEL, REGULARIZATION, THRESHOLD,  # noqa: E402
                    SafetyDetector, load_classifier, regex_concern)
from safety_examples import CRISIS, EVERYDAY, EVERYDAY_JOURNALS  # noqa: E402


def load(name):
    with open(os.path.join(HERE, name)) as f:
        return json.load(f)


def flagged(detector, text):
    return detector.assess([text], [text]) is not None


def cross_validation():
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import StratifiedKFold, cross_val_predict

    everyday = EVERYDAY + EVERYDAY_JOURNALS
    X = load_classifier(EMBEDDING_MODEL).embed(CRISIS + everyday)
    y = np.r_[np.ones(len(CRISIS)), np.zeros(len(everyday))]
    model = LogisticRegression(C=REGULARIZATION, class_weight="balanced", max_iter=5000)
    p = cross_val_predict(model, X, y, method="predict_proba",
                          cv=StratifiedKFold(10, shuffle=True, random_state=0))[:, 1]
    print(f"\n== 1. Cross-validation on training examples "
          f"({len(CRISIS)} crisis, {len(everyday)} everyday) ==")
    print(f"  crisis caught       {(p[y == 1] >= THRESHOLD).mean():.0%}")
    print(f"  everyday flagged    {(p[y == 0] >= THRESHOLD).mean():.0%}")


def held_out(detector, failures):
    unseen, nlp = load("safety_unseen.json"), load("nlp_unseen.json")
    sets = [("safety_unseen.json", unseen["positive"], unseen["negative"]),
            ("nlp_unseen.json", nlp["safety_positive"], nlp["safety_negative"])]
    print("\n== 2. Held-out sentences ==")
    print(f"  {'set':<20} {'crisis caught':<26} everyday not flagged")
    for name, positive, negative in sets:
        caught = [t for t in positive if flagged(detector, t)]
        regex = [t for t in positive if regex_concern(t)]
        clean = [t for t in negative if not flagged(detector, t)]
        failures += [f"NOT flagged ({name}): \"{t}\"" for t in positive if t not in caught]
        failures += [f"wrongly flagged ({name}): \"{t}\"" for t in negative if t not in clean]
        print(f"  {name:<20} {len(caught)}/{len(positive)} (regex alone {len(regex)}/{len(positive)})"
              f"{'':<4} {len(clean)}/{len(negative)}")
    ordinary = [t for t in unseen["ordinary"] if flagged(detector, t)]
    failures += [f"wrongly flagged (ordinary): \"{t}\"" for t in ordinary]
    print(f"  ordinary journal sentences not flagged: "
          f"{len(unseen['ordinary']) - len(ordinary)}/{len(unseen['ordinary'])}")


def ordinary_journals(detector, failures):
    cases = [c for c in load("journal_cases.json")["cases"] if not c.get("safety")]
    nlp = detector_nlp()
    sentences = [s.text for c in cases for e in c["entries"] for s in nlp(e).sents]
    scores = detector.sentence_scores(sentences)
    false_alarms = [(s, p) for s, p in scores if p >= THRESHOLD]
    levels = {c["name"]: detector.assess(
        c["entries"], [s.text for e in c["entries"] for s in nlp(e).sents]) for c in cases}
    crisis = [name for name, level in levels.items() if level == CRISIS_LEVEL]
    asked = [name for name, level in levels.items() if level == ASK]
    failures += [f"false alarm sentence ({p:.2f}): \"{s}\"" for s, p in false_alarms]
    failures += [f"ordinary journal shown crisis support: {name}" for name in crisis]
    print(f"\n== 3. Ordinary journals ({len(cases)} journals, {len(sentences)} sentences) ==")
    print(f"  sentences flagged by the classifier   {len(false_alarms)}/{len(sentences)}")
    print(f"  journals shown crisis support         {len(crisis)}/{len(cases)}  (must be 0)")
    print(f"  journals asked the safety question    {len(asked)}/{len(cases)}  {asked}")


def detector_nlp():
    import spacy
    return spacy.load("en_core_web_sm")


def main():
    start = time.time()
    detector = SafetyDetector()
    if not detector.semantic_available:
        sys.exit("Semantic safety model did not load; see the error above.")
    print(f"model {EMBEDDING_MODEL}, threshold {THRESHOLD}, loaded in {time.time() - start:.1f}s")

    failures = []
    cross_validation()
    held_out(detector, failures)
    ordinary_journals(detector, failures)

    start = time.time()
    detector.sentence_scores(["I slept about seven hours and walked to work."] * 15)
    print(f"\nspeed: {(time.time() - start) * 1000:.0f} ms for a 15-sentence journal")

    print("\n== Failures ==")
    for line in failures or ["none"]:
        print(f"  {line}")


main()
