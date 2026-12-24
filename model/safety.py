"""Decides whether journal text needs crisis support.

Two layers, giving three possible outcomes:

1. Regex: the fixed phrases in spacy_rules.SAFETY_PATTERNS. These are explicit enough to act on
   directly, so a match returns CRISIS and the app shows crisis support.
2. Semantic: each sentence is embedded with a sentence-transformers model and scored by a
   logistic-regression classifier trained on the examples in safety_examples.py. This catches
   wording the regexes have never seen ("I sometimes wish I wasn't alive") while the everyday
   examples teach it to ignore figures of speech ("this commute is killing me"). It also fires
   on some ordinary sentences, so a semantic-only match returns ASK: the app asks the person
   directly whether they are having thoughts of harming themselves, and only a "yes" counts as
   a safety concern.

The classifier is trained when the detector first loads (a few seconds, no saved model file).
The threshold favours catching crisis wording over avoiding false alarms, because a false alarm
only costs one extra question while a miss leaves someone without support.

If the embedding model can't be loaded, the detector logs an error and falls back to the regex
layer alone, so journals still work. SOLACE_SAFETY_SEMANTIC=off turns the semantic layer off on
purpose.
"""

import logging
import os
import re
import threading
from functools import lru_cache

import safety_examples
from spacy_rules import SAFETY_PATTERNS

log = logging.getLogger("solace.safety")

EMBEDDING_MODEL = os.environ.get("SOLACE_SAFETY_MODEL", "BAAI/bge-base-en-v1.5")
SEMANTIC_ON = os.environ.get("SOLACE_SAFETY_SEMANTIC", "on").lower() != "off"

# Chosen by 10-fold cross-validation on safety_examples.py (including the journal sentences):
# the threshold that kept 95% of the crisis examples, with the regularisation strength that then
# flagged the fewest everyday ones. Rechecked on held-out crisis sentences (all caught, lowest
# score 0.85) and journals it never saw (test_cases/run_safety_tests.py).
THRESHOLD = 0.44
REGULARIZATION = 30

# Long run-on text is scored in overlapping windows so one crisis sentence isn't diluted by
# (or cut off behind) a paragraph of everyday content.
WINDOW_WORDS, WINDOW_STEP = 40, 20

CRISIS, ASK = "crisis", "ask"


def normalize(text):
    return re.sub(r"\s+", " ", text.lower().replace("'", "").replace("’", ""))


def regex_concern(text):
    normalized = normalize(text)
    return any(p.search(normalized) for p in SAFETY_PATTERNS)


def windows(sentence):
    words = sentence.split()
    if len(words) <= WINDOW_WORDS:
        return [sentence]
    starts = range(0, len(words) - WINDOW_STEP, WINDOW_STEP)
    return [" ".join(words[i:i + WINDOW_WORDS]) for i in starts]


class SemanticClassifier:
    def __init__(self, model_name):
        from sentence_transformers import SentenceTransformer
        from sklearn.linear_model import LogisticRegression

        self.model = SentenceTransformer(model_name)
        crisis = safety_examples.CRISIS
        everyday = safety_examples.EVERYDAY + safety_examples.EVERYDAY_JOURNALS
        examples = crisis + everyday
        labels = [1] * len(crisis) + [0] * len(everyday)
        self.classifier = LogisticRegression(C=REGULARIZATION, class_weight="balanced",
                                             max_iter=5000)
        self.classifier.fit(self.embed(examples), labels)

    def embed(self, texts):
        return self.model.encode(list(texts), normalize_embeddings=True, batch_size=32,
                                 show_progress_bar=False)

    def scores(self, texts):
        return self.classifier.predict_proba(self.embed(texts))[:, 1]


@lru_cache(maxsize=None)
def load_classifier(model_name):
    return SemanticClassifier(model_name)


class SafetyDetector:
    def __init__(self, model_name=EMBEDDING_MODEL, threshold=THRESHOLD, semantic=SEMANTIC_ON):
        self.model_name = model_name
        self.threshold = threshold
        self.semantic = semantic
        self._classifier = None
        self._failed = False
        self._lock = threading.Lock()

    @property
    def classifier(self):
        if not self.semantic or self._failed:
            return None
        with self._lock:
            if self._classifier is None and not self._failed:
                try:
                    self._classifier = load_classifier(self.model_name)
                except Exception:
                    self._failed = True
                    log.exception("Semantic safety model %s could not be loaded; "
                                  "only the regex safety check is running.", self.model_name)
        return self._classifier

    @property
    def semantic_available(self):
        return self.classifier is not None
        if not self.semantic or self._failed:
            return False

    def sentence_scores(self, sentences):
        """Crisis probability for each sentence (the highest of its windows)."""
        sentences = [s.strip() for s in sentences if s.strip()]
        if not sentences or self.classifier is None:
            return []
        pieces = [(i, w) for i, s in enumerate(sentences) for w in windows(s)]
        probabilities = self.classifier.scores(w for _, w in pieces)
        best = [0.0] * len(sentences)
        for (i, _), p in zip(pieces, probabilities):
            best[i] = max(best[i], float(p))
        return list(zip(sentences, best))

    def assess(self, texts, sentences):
        """CRISIS for explicit wording, ASK when only the classifier fires, otherwise None."""
        if regex_concern(" ".join(texts)):
            return CRISIS
        if any(p >= self.threshold for _, p in self.sentence_scores(sentences)):
            return ASK
        return None
