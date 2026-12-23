"""Second reader for journals: a language model fills in what the spaCy rules missed.

The model is only asked about items the rules didn't find, and only to locate facts: an exact
quote, the amount as written, its unit and the period it covers. Plain code then does the
arithmetic (minutes to hours, steps to thousands, per-week to per-day, ratings to the item's
scale) with the same tables the rules use.

Nothing the model says is trusted on its own:
  - a fact whose quote isn't in the journal word for word is dropped;
  - a fact whose amount can't be traced to a number in its quote (or to a negation, for 0)
    is kept only as a low-confidence hint, which the app shows as "your journal might
    suggest..." for the person to confirm, never as a pre-filled answer;
  - a fact whose sentence is about a different question is dropped: the sentence is
    compared with every question's wording, and the claimed item must be among the closest
    TOPIC_RANK, and not a sentence the rules already matched to a closer question;
  - the rules' own readings always win.
"""

import json
import logging
import re

from scoring import QUESTIONS
from spacy_extractor import MULTIPLIERS, PERIOD_DAYS, WORD_NUMBERS, shorten
from spacy_rules import RULES

log = logging.getLogger("solace.llm_reader")

UNITS = {
    "FLOW": ("hours", "minutes"), "TIME_FOR_PASSION": ("hours", "minutes"),
    "SLEEP_HOURS": ("hours", "minutes"), "DAILY_STEPS": ("steps",),
    "TODO_COMPLETED": ("percent", "rating"), "DAILY_STRESS": ("rating",),
    "LIVE_VISION": ("years",), "LOST_VACATION": ("days",),
}
COUNT = ("count",)
HINTS = {
    "FLOW": "hours a day fully absorbed in what they do",
    "TIME_FOR_PASSION": "hours a day on what they're passionate about",
    "ACHIEVEMENT": "number of achievements they're proud of",
    "TODO_COMPLETED": "how much of their to-do list they complete (percent, or a rating out of 10)",
    "LIVE_VISION": "how many years ahead their life vision is clear",
    "DAILY_STRESS": "daily stress as a rating out of 5",
    "DAILY_SHOUTING": "times they shout at or sulk with someone, per period",
    "LOST_VACATION": "vacation days left unused, per year",
    "SUPPORTING_OTHERS": "number of people they help",
    "DONATION": "times they donate time or money to good causes, per period",
    "PERSONAL_AWARDS": "number of awards or recognitions received",
    "CORE_CIRCLE": "number of people very close to them",
    "FRUITS_VEGGIES": "servings of fruit and vegetables, per period",
    "DAILY_STEPS": "steps walked, per period",
    "PLACES_VISITED": "new places visited, per period",
    "WEEKLY_MEDITATION": "times they reflect or meditate, per period",
    "SOCIAL_NETWORK": "people they interact with, per period",
    "SLEEP_HOURS": "hours of sleep a night",
}
PERIODS = ["day", "week", "fortnight", "month", "quarter", "year", "none"]
NEGATION = re.compile(r"\b(never|no|not|none|nothing|nobody|nowhere|zero|haven't|hasn't|"
                      r"don't|doesn't|didn't|can't|won't|isn't|aren't|wasn't)\b|n't\b")
NUMBER = re.compile(r"\d+(?:[.,]\d+)*k?")
HOURS_MINUTES = re.compile(r"\b(\d{1,2}) ?h(?:rs?|ours?)? ?(\d{1,2})\b")  # "6h30", "7 hrs 15"
_PERIOD = r"(?:day|night|week|wk|fortnight|month|quarter|year|yr)s?"
RATE = re.compile(rf"\b(?:a|an|per|every|each|one|most|some|all)\s+{_PERIOD}\b|/\s*{_PERIOD}\b"
                  r"|\b(?:daily|nightly|weekly|fortnightly|monthly|quarterly|yearly|annually|"
                  r"weekdays|weekends|usually|normally|typically|regularly)\b")
WORD = re.compile(r"[a-z]+")
ONE_WORDS = {"a", "an", "one", "once", "every", "each", "single"}

SYSTEM = """You read journal entries for Solace, a well-being app, and find the sentences that \
answer survey questions. Report only what the person actually wrote.

For each question below that the journal clearly answers, add one fact:
- item: the question's id.
- quote: the shortest span of the journal that states the answer, copied exactly, character \
for character. Never paraphrase or join pieces from different places.
- amount: the number as the person wrote it. Do not convert units: "twenty minutes" is 20 with \
unit minutes, "seven and a half hours" is 7.5 hours, "four thousand steps" is 4000 steps, \
"a dozen people" is 12. If they say they never or don't do it, the amount is 0. If they list \
people or things, the amount is how many they listed.
- unit: one of the units allowed for that question.
- out_of: only for ratings such as "4 out of 5" or "7/10": the top of the scale. Otherwise null.
- per: only for a rate, the period it is per (day, week, fortnight, month, quarter, year): "twice a week" is week, "6k steps/day" is day. A single event is none: "I went somewhere new last week" is 1 with per none, not 1 per week.

Skip any question the journal doesn't answer. Don't guess from general impressions, and don't \
use numbers that describe something else (ages, times of day, prices, durations of other \
activities). For stress only, you may turn clear wording such as "completely stressed out" \
into a rating out of 5.

Questions (id: what to find [allowed units]):
{questions}"""


def schema(items):
    units = sorted({u for i in items for u in UNITS.get(i, COUNT)})
    return {
        "type": "object",
        "properties": {"facts": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "item": {"type": "string", "enum": list(items)},
                "quote": {"type": "string"},
                "amount": {"type": "number"},
                "unit": {"type": "string", "enum": units},
                "out_of": {"type": ["number", "null"]},
                "per": {"type": "string", "enum": PERIODS},
            },
            "required": ["item", "quote", "amount", "unit", "out_of", "per"],
        }}},
        "required": ["facts"],
    }


def normalise(text):
    text = text.lower().replace("\u2019", "'").replace("\u2018", "'")
    text = text.replace("\u201c", '"').replace("\u201d", '"')
    return re.sub(r"\s+", " ", text).strip()


def sentence_around(quote, texts):
    """The journal sentence the quote comes from, so the evidence the person sees reads as
    a whole sentence rather than a fragment like '6 hours'."""
    target = normalise(quote)
    for text in texts:
        for sentence in re.split(r"(?<=[.!?])\s+|\n+", text):
            if target in normalise(sentence):
                return shorten(sentence)
    return shorten(quote)


def same_sentence(a, b):
    """Whether two pieces of evidence are the same sentence, allowing for one being shortened
    or split a little differently."""
    a, b = (normalise(t).rstrip(" .!?…") for t in (a, b))
    return bool(a and b) and (a in b or b in a)


def numbers_in(quote):
    """Every amount the quote could plausibly be stating, including simple combinations:
    'seven and a half' (7.5), 'three or four' (3.5), 'two friends and my sister' (2 + 1)."""
    text = normalise(quote)
    words = WORD.findall(text)
    base = []
    for raw in NUMBER.findall(text):
        try:
            value = float(raw.rstrip("k").replace(",", ""))
        except ValueError:  # "1.2.3"
            continue
        base.append(value * (1000 if raw.endswith("k") else 1))
    base += [int(h) + int(m) / 60 for h, m in HOURS_MINUTES.findall(text) if int(m) < 60]
    base += [WORD_NUMBERS[w] for w in words if w in WORD_NUMBERS]
    if any(w in ONE_WORDS for w in words):
        base.append(1)
    found = set(base)
    for i, a in enumerate(base):
        for b in base[i + 1:]:
            found |= {a + b, (a + b) / 2}
    if "half" in words:
        found |= {n + 0.5 for n in base}
    for word, factor in MULTIPLIERS.items():
        if word in words:
            found |= {n * factor for n in base}
    return found


TOPIC_RANK = 3
PERCENT = re.compile(r"%|\bper ?cent\b")


def supported(fact):
    amount = fact["amount"]
    if amount == 0:
        return bool(NEGATION.search(normalise(fact["quote"])))
    return any(abs(amount - n) < 1e-6 for n in numbers_in(fact["quote"]))


def to_value(item, fact):
    """The model's raw amount on the item's own scale, using the rules' conversions."""
    _, lo, hi = QUESTIONS[item]
    rule = RULES[item]
    amount, unit = float(fact["amount"]), fact["unit"]
    if unit == "minutes":
        amount /= 60
    elif unit == "steps" and amount >= 100:
        amount /= 1000
    elif unit == "percent" and PERCENT.search(fact["quote"]):
        amount = amount / 100 * hi
    elif unit == "percent" and amount <= (fact.get("out_of") or hi):
        # "9 out of 10" labelled as a percent: read it as the rating it is.
        amount = amount / (fact.get("out_of") or hi) * hi
    elif unit == "rating":
        out_of = fact.get("out_of") or hi
        amount = amount / out_of * hi
    base, per = rule.get("per"), fact.get("per")
    if base and per in PERIOD_DAYS:
        amount = amount * PERIOD_DAYS[base] / PERIOD_DAYS[per]
    if "scale" in rule:
        amount = rule["scale"](amount)
    return float(min(max(amount, lo), hi))


class LlmReader:
    def __init__(self, complete, embed=None):
        """complete(system, user, schema) -> (text, model), e.g. OllamaBackend.complete.
        embed(texts) -> unit-length vectors (optional), used to check a fact's sentence is about
        the item the model says it is; without it that check is skipped."""
        self.complete = complete
        self.embed = embed
        self._topics = None

    def topic_ranks(self, sentence):
        """Every item, closest in meaning to the sentence first, or None without embeddings."""
        if self.embed is None:
            return None
        if self._topics is None:
            self._topics = self.embed([f"{QUESTIONS[i][0]} {HINTS[i]}" for i in QUESTIONS])
        sims = self._topics @ self.embed([sentence])[0]
        return [item for _, item in sorted(zip(-sims, QUESTIONS))]

    def on_topic(self, item, sentence, taken):
        """Whether the sentence is about the item: among its closest questions, and not one
        the rules already used for a closer question."""
        ranks = self.topic_ranks(sentence)
        if ranks is None:
            return True
        rank = ranks.index(item)
        if rank >= TOPIC_RANK:
            return False
        closer = set(ranks[:rank])
        return not any(same_sentence(sentence, s) for other, s in taken.items()
                       if other in closer)

    def read(self, entries, items, known=None):
        """Facts for the given items: {item: {"value", "confidence", "evidence"}}. known: the
        rules' readings, so a sentence they matched to a closer question isn't reused."""
        if not items:
            return {}
        taken = {i: info["evidence"] for i, info in (known or {}).items()
                 if info.get("evidence") and info.get("value") is not None}
        texts = [t.strip() for t in entries.values() if t.strip()]
        journal = normalise(" ".join(texts))
        questions = "\n".join(f"- {i}: {HINTS[i]} [{', '.join(UNITS.get(i, COUNT))}]"
                              for i in items)
        text, _ = self.complete(SYSTEM.format(questions=questions), "\n\n".join(texts),
                                schema(items))
        facts = json.loads(text).get("facts", [])
        readings = {}
        for fact in facts:
            item = fact.get("item")
            if item not in items or fact.get("unit") not in UNITS.get(item, COUNT):
                continue
            quote = (fact.get("quote") or "").strip()
            if len(quote) < 3 or normalise(quote) not in journal:
                log.info("Dropped %s: quote not in the journal", item)
                continue
            sentence = sentence_around(quote, texts)
            if not self.on_topic(item, sentence, taken):
                log.info("Dropped %s: the sentence is about something else", item)
                continue
            confidence = "medium" if supported(fact) else "low"
            base = RULES[item].get("per")
            if (fact.get("per") in PERIOD_DAYS and fact["per"] != base
                    and not RATE.search(normalise(sentence))):
                # Converting a one-off ("last week") as if it were a rate would multiply it
                # up, so keep the amount as written and only offer it as a hint.
                fact = dict(fact, per="none")
                confidence = "low"
            if item in readings and not (readings[item]["confidence"] == "low"
                                         and confidence == "medium"):
                continue
            readings[item] = {"value": to_value(item, fact), "confidence": confidence,
                              "evidence": sentence, "reader": "ai"}
        return readings


def merge(rule_items, ai_items):
    """The rules' readings, with gaps filled by the model. A verified model reading fills an
    item the rules didn't find; an unverified one only fills an item the rules had nothing for."""
    merged = {}
    for item, info in rule_items.items():
        ai = ai_items.get(item)
        rules_found = info["value"] is not None and info["confidence"] != "low"
        if ai and not rules_found and (ai["confidence"] != "low" or info["value"] is None):
            merged[item] = ai
        else:
            merged[item] = dict(info, reader="rules")
    return merged
