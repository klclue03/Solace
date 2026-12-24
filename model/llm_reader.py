"""The language-model journal reader: it locates facts, plain code does the arithmetic.

The model reads the journal and reports, for each survey question it answers, a fact: an exact
quote, the amounts as written with their units, how they combine ("12 days, used 9" is 12
minus 9), the period, and whether the fact is about the person, now. Plain code then converts
units, combines the parts and rescales, with the same tables the spaCy rules use.

Nothing the model says is trusted on its own:
  - a fact whose quote isn't in the journal word for word is dropped;
  - a fact about someone else, the past, or a wish ("my son walks 10k", "I used to sleep nine
    hours", "I aim for five a day") is never used as an answer, and stops the rules from using
    that question's reading too;
  - a fact whose amounts can't all be traced to numbers in its quote (or to a negation, for 0)
    is kept only as a low-confidence hint, which the app shows as "your journal might
    suggest..." for the person to confirm, never as a pre-filled answer;
  - a fact whose sentence is about a different question is dropped: the sentence is
    compared with every question's wording, and the claimed item must be among the closest
    TOPIC_RANK, and not a sentence the rules already matched to a closer question.

Two ways to combine the readings with the rules: merge() lets the model fill only the gaps the
rules left (the rules always win); merge_ai_first() lets the model read everything, with the
rules as a cross-check, so a disagreement becomes a hint for the person to confirm.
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
    "FLOW": ("hours a day fully absorbed in what they do: losing track of time, zoning out, "
             "getting lost in or disappearing into an activity"),
    "TIME_FOR_PASSION": ("hours a day on what they love or are passionate about: hobbies, "
                         "favourite activities"),
    "ACHIEVEMENT": "number of achievements they're proud of (count each one they list)",
    "TODO_COMPLETED": ("how much of their to-do list they usually complete: a percent, or a "
                       "rating with out_of ('6 of my 8 tasks' is 6 with out_of 8)"),
    "LIVE_VISION": "how many years ahead their life vision is clear",
    "DAILY_STRESS": "daily stress as a rating out of 5",
    "DAILY_SHOUTING": "times they shout at or sulk with someone, per period",
    "LOST_VACATION": ("holiday or leave days left unused at the end of the year (the allowance "
                      "minus the days taken)"),
    "SUPPORTING_OTHERS": ("number of people they help or support: mentoring, caring for, helping "
                          "friends, family or colleagues"),
    "DONATION": ("times they give time or money to good causes, per period: charity, "
                 "volunteering, fundraising, giving blood (not money or help for their own "
                 "family)"),
    "PERSONAL_AWARDS": ("number of awards or prizes they have won themselves (not nominations, "
                        "shortlists or praise)"),
    "CORE_CIRCLE": "number of people very close to them",
    "FRUITS_VEGGIES": ("servings or portions of fruit and vegetables, per period ('five a day' is"
                       " 5 a day)"),
    "DAILY_STEPS": "steps walked, per period",
    "PLACES_VISITED": ("new places visited (towns, countries, venues they hadn't been to), per "
                       "period"),
    "WEEKLY_MEDITATION": ("times they reflect, meditate, pray, journal or have quiet time to "
                          "think, per period"),
    "SOCIAL_NETWORK": ("people they talk to or interact with, per period (in person, calls or "
                       "online)"),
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

The journal is a set of journal questions, each with the person's answer. Only the answers \
are theirs: quote from the answers, never from the journal questions.

For each survey question below that the journal answers, add one fact:
- item: the question's id.
- quote: the shortest span of the journal that holds the answer, copied exactly, character \
for character. It may run over a few sentences when the answer needs them. Never paraphrase \
or join pieces from different places.
- amounts: the numbers the answer is made of, as the person wrote them. Don't work out the \
answer yourself: "twenty minutes" is [20], "seven and a half hours" is [7.5], "four thousand \
steps" is [4000], "a dozen people" is [12]. If they never or don't do it, use [0]. If they \
list people or things, use how many they listed.
- unit: one of the units allowed for that question, the same for all the amounts. When the \
amounts mix hours and minutes, give them all in hours: "6 hours and 45 minutes" is [6, 0.75].
- combine: how the amounts give the answer. "one" for a single amount. "add" when the answer is \
their total: "an apple at breakfast and two portions of veg at dinner" is 1 + 2. "subtract" \
when the answer is the first amount minus the rest: "I get 25 days of leave and took 20" is \
25 - 20; "8 hours in bed, one of them awake" is 8 - 1. "average" when the amounts are \
different typical values to average: "6 hours on weeknights and 9 at weekends".
- out_of: only for ratings such as "4 out of 5", "7/10", "a 3 on a ten-point scale" or "6 of \
my 8 tasks": the top of the scale. Otherwise null.
- amounts_are: for TODO_COMPLETED only, "the rest" when the amounts are the tasks still \
left rather than done ("one of my eight jobs is still on the board" is [1], out_of 8, the \
rest; "I leave a quarter of my list" is [25] percent, the rest). Otherwise "the answer" \
("5 done, 5 left" is [5], out_of 10, the answer).
- per: only for a rate, the period it is per (day, week, fortnight, month, quarter, year): \
"twice a week" is week, "6k steps/day" is day, "50,000 steps last week" is week. A single \
event is none: "I went somewhere new last week" is 1 with per none.
- whose: "self" if the fact is about the person writing, "someone else" if it is about \
another person or group ("my son sleeps ten hours", "the club has a five-year plan", "my \
sister won a prize").
- when: "now" for how things are lately, including lifetime totals such as awards won and how \
far ahead they can picture their future. "past" \
for something that has changed ("I used to walk 12k", "stress was 5 in spring, it's 2 now" \
gives a past fact of 5 and a now fact of 2). "wish" for a target, hope or plan they haven't \
reached ("I aim for five a day", "I'd love to sleep eight hours").

Report facts about someone else, the past or a wish too, marked as such, so they are not \
mistaken for the answer. Skip any question the journal doesn't answer, and any that doesn't \
apply to them: no paid leave because they're self-employed or retired, or no to-do list at \
all, is not 0. Use [0] only when it applies and the amount is none. Don't guess from \
general impressions, and don't use numbers that describe something else (ages, times of day, \
prices). For stress only, you may turn clear wording such as "completely stressed out" into \
a rating out of 5.

Questions (id: what to find [allowed units]):
{questions}"""


COMBINE = ["one", "add", "subtract", "average"]
AMOUNTS_ARE = ["the answer", "the rest"]
# Units whose "rest" is taken from the item's own scale (100% of a list); others need out_of.
SCALED = {"percent", "rating"}
# Which "when" values rule a fact out. Habits and levels must be current; for counts of things
# that happened (awards won, places visited) a past event still counts, only a wish doesn't; a
# life vision is about the future by nature, so "when" says nothing about it.
EVENTS = {"ACHIEVEMENT", "PERSONAL_AWARDS", "PLACES_VISITED"}


def ruled_out(item, fact):
    if fact.get("whose", "self") != "self":
        return True
    when = fact.get("when", "now")
    if item == "LIVE_VISION":
        return False
    if item in EVENTS:
        return when == "wish"
    return when != "now"
WHOSE = ["self", "someone else"]
WHEN = ["now", "past", "wish"]


def schema(items):
    units = sorted({u for i in items for u in UNITS.get(i, COUNT)})
    return {
        "type": "object",
        # At most two facts per question (e.g. a past one and a current one), so a model
        # that starts repeating itself can't run on.
        "properties": {"facts": {"type": "array", "maxItems": 2 * len(items) + 2, "items": {
            "type": "object",
            "properties": {
                "item": {"type": "string", "enum": list(items)},
                "quote": {"type": "string"},
                # Flat on purpose: a list of objects here made the model stall mid-answer.
                "amounts": {"type": "array", "items": {"type": "number"}, "minItems": 1,
                            "maxItems": 6},
                "unit": {"type": "string", "enum": units},
                "combine": {"type": "string", "enum": COMBINE},
                "out_of": {"type": ["number", "null"]},
                "amounts_are": {"type": "string", "enum": AMOUNTS_ARE},
                "per": {"type": "string", "enum": PERIODS},
                "whose": {"type": "string", "enum": WHOSE},
                "when": {"type": "string", "enum": WHEN},
            },
            "required": ["item", "quote", "amounts", "unit", "combine", "out_of", "amounts_are",
                         "per", "whose", "when"],
        }}},
        "required": ["facts"],
    }


def parts_of(fact):
    """The fact's parts as [{"amount", "unit"}], from its amounts and unit (or the older single
    amount, or an explicit parts list)."""
    if isinstance(fact.get("amounts"), list):
        return [{"amount": a, "unit": fact.get("unit")} for a in fact["amounts"]
                if isinstance(a, (int, float))]
    if fact.get("parts"):
        return [p for p in fact["parts"] if isinstance(p.get("amount"), (int, float))]
    if isinstance(fact.get("amount"), (int, float)):
        return [{"amount": fact["amount"], "unit": fact.get("unit")}]
    return []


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
    if "quarter" in words:  # "a quarter of an hour"
        base.append(0.25)
    if "hour" in words or "hours" in words:  # as minutes: "half an hour" is 30
        base += [m for word, m in (("quarter", 15), ("half", 30)) if word in words]
    if any(w in ONE_WORDS for w in words):
        base.append(1)
    listed = [p for p in re.split(r",\s*|\s+(?:and|&)\s+", text) if p.strip()]
    if len(listed) >= 2:  # "Lisbon and Porto", "my degree, a 10k and my garden"
        base.append(len(listed))
    found = set(base)
    for i, a in enumerate(base):
        for b in base[i + 1:]:
            found |= {a + b, (a + b) / 2}
    if "half" in words:
        found |= {n + 0.5 for n in base}
    for phrase, share in FRACTIONS:  # "a quarter of my list" (25%), "a third of 18" (6)
        if re.search(rf"\b{phrase}\b", text):
            found |= {share, share * 100} | {n * share for n in base}
    for word, factor in MULTIPLIERS.items():
        if word in words:
            found |= {n * factor for n in base}
    return found


FRACTIONS = [("three quarters", 0.75), ("two thirds", 2 / 3), ("quarter", 0.25),
             ("third", 1 / 3), ("half", 0.5)]
RANGE = re.compile(r"\b(\d+(?:\.\d+)?k?|[a-z]+)\s*(?:or|to|-|–)\s*(\d+(?:\.\d+)?k?|[a-z]+)\b")


def amount_of(word):
    if word in WORD_NUMBERS:
        return float(WORD_NUMBERS[word])
    match = re.fullmatch(r"(\d+(?:\.\d+)?)(k?)", word)
    return float(match.group(1)) * (1000 if match.group(2) else 1) if match else None


def midpoint(quote, amount):
    """'three or four hours', '7-8 hours': the model tends to report one end of the range;
    the person meant somewhere in between."""
    for a, b in RANGE.findall(normalise(quote)):
        lo, hi = amount_of(a), amount_of(b)
        if lo is None or hi is None or lo >= hi:
            continue
        if b.endswith("k") and not a.endswith("k"):  # "6-7k steps"
            lo *= 1000
        if amount in (lo, hi):
            return (lo + hi) / 2
    return amount


TOPIC_RANK = 3
PERCENT = re.compile(r"%|\bper ?cent\b")


def traced(amount, quote, unit=None):
    if amount == 0:
        return bool(NEGATION.search(normalise(quote)))
    found = numbers_in(quote)
    if unit == "hours":  # "6 hours and 45 minutes" given as 6 and 0.75 hours
        found |= {n / 60 for n in found}
    return any(abs(amount - n) < 1e-6 for n in found)


def supported(item, fact):
    """Every part's amount, and the top of any rating scale, appears in the quote."""
    quote, parts = fact["quote"], parts_of(fact)
    if not parts or not all(traced(p["amount"], quote, p.get("unit")) for p in parts):
        return False
    out_of = fact.get("out_of")
    return not out_of or out_of == QUESTIONS[item][2] or traced(out_of, quote)


def part_value(item, part, fact):
    """One part on the item's own scale, before combining and per-period conversion."""
    hi = QUESTIONS[item][2]
    amount, unit = float(midpoint(fact["quote"], part["amount"])), part.get("unit")
    out_of = fact.get("out_of")
    if unit == "minutes":
        amount /= 60
    elif unit == "steps" and amount >= 100:
        amount /= 1000
    elif unit == "percent" and PERCENT.search(fact["quote"]):
        amount = amount / 100 * hi
    elif unit == "percent" and amount < 1 and not out_of:
        amount *= hi  # "a quarter" given as 0.25
    elif unit == "percent" and amount <= (out_of or hi):
        # "9 out of 10" labelled as a percent: read it as the rating it is.
        amount = amount / (out_of or hi) * hi
    elif unit == "percent" and amount <= 100:
        amount = amount / 100 * hi  # "a quarter" given as 25 without a % sign
    elif unit == "rating":
        amount = amount / (out_of or hi) * hi
    return amount


def is_rest(fact):
    # Only for to-do lists: offered for leave too, it confused the model into taking the
    # days away twice, so leave stays with "subtract".
    return fact.get("amounts_are") == "the rest" and fact.get("item") == "TODO_COMPLETED"


def tidy_rest(fact):
    """The amounts of a 'rest' fact as the parts taken from the whole, added up: the model
    sometimes puts the whole in first ([18, 6, 7], out_of 18) or says subtract, which would
    otherwise take them away twice."""
    if not is_rest(fact) or not isinstance(fact.get("amounts"), list):
        return fact
    amounts, whole = list(fact["amounts"]), fact.get("out_of")
    if len(amounts) > 1 and whole is not None and amounts[0] == whole:
        amounts = amounts[1:]
    return dict(fact, amounts=amounts, combine="add")


def not_applicable(item, sentence):
    """The sentence says the question doesn't apply to them (no paid leave, no to-do list)."""
    pattern = RULES[item].get("not_applicable")
    return bool(pattern and pattern.search(normalise(sentence)))


def to_value(item, fact):
    """The fact's answer on the item's scale: each part converted, combined, then per-period
    conversion, the rule's scale and the question's range."""
    _, lo, hi = QUESTIONS[item]
    rule = RULES[item]
    values = [part_value(item, p, fact) for p in parts_of(fact)]
    combine = fact.get("combine") if len(values) > 1 else "one"
    if combine == "add":
        amount = sum(values)
    elif combine == "subtract":
        amount = max(values[0] - sum(values[1:]), 0)
    elif combine == "average":
        amount = sum(values) / len(values)
    else:
        amount = values[0]
    if is_rest(fact):
        # The amounts are what's left of a whole (tasks left, leave taken): the answer is
        # the remainder, worked out here rather than by the model.
        whole = hi if fact.get("unit") in SCALED else fact["out_of"]
        amount = max(whole - amount, 0)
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
        # Each answer goes with the journal question it replies to, which tells the model what
        # a bare "about three hours" is about. Quotes must still come from the answers alone.
        journal_text = "\n\n".join(f"Journal question: {prompt}\nTheir answer: {answer.strip()}"
                                    for prompt, answer in entries.items() if answer.strip())
        text, _ = self.complete(SYSTEM.format(questions=questions), journal_text, schema(items))
        facts = json.loads(text).get("facts", [])
        readings, excluded = {}, {}
        for fact in facts:
            item = fact.get("item")
            parts = parts_of(fact)
            if item not in items or not parts or any(
                    p.get("unit") not in UNITS.get(item, COUNT) for p in parts):
                continue
            quote = (fact.get("quote") or "").strip()
            if len(quote) < 3 or normalise(quote) not in journal:
                log.info("Dropped %s: quote not in the journal", item)
                continue
            fact = tidy_rest(dict(fact, quote=quote))
            sentence = sentence_around(quote, texts)
            if not self.on_topic(item, sentence, taken):
                log.info("Dropped %s: the sentence is about something else", item)
                continue
            if is_rest(fact) and fact.get("unit") not in SCALED and not fact.get("out_of"):
                log.info("Dropped %s: what's left of an unknown whole", item)
                continue
            if not_applicable(item, sentence):
                # 'No paid holidays in this job': no answer, which is not the same as 0.
                excluded[item] = {"value": None, "confidence": "low", "evidence": sentence,
                                  "reader": "ai", "excluded": "doesn't apply"}
                continue
            if ruled_out(item, fact):
                # Someone else's number, an old habit or a wish: never the answer, and a sign
                # that the rules' reading of the same question may be one of these too.
                excluded[item] = {"value": None, "confidence": "low", "evidence": sentence,
                                  "reader": "ai", "excluded": f"{fact.get('whose')}, "
                                                              f"{fact.get('when')}"}
                continue
            confidence = "medium" if supported(item, fact) else "low"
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
        for item, info in excluded.items():
            readings.setdefault(item, info)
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


def agree(item, a, b):
    _, lo, hi = QUESTIONS[item]
    return abs(a - b) <= max(0.5, 0.05 * (hi - lo))


def merge_ai_first(rule_items, ai_items, keep_unconfirmed=False):
    """The model's readings first, with the rules as a cross-check:
      - a verified model reading is pre-filled, unless the rules found a different value, in
        which case it becomes a hint for the person to confirm;
      - a model fact about someone else, the past or a wish clears the question;
      - an unverified model reading confirms an agreeing rules reading, and otherwise is a hint;
      - where the model found nothing, the rules' reading is kept as it was if
        keep_unconfirmed, or else offered only as a hint."""
    merged = {}
    for item, rule in rule_items.items():
        ai = ai_items.get(item)
        rules_found = rule["value"] is not None and rule["confidence"] != "low"
        if ai and ai["value"] is not None and ai["confidence"] != "low":
            if rules_found and not agree(item, rule["value"], ai["value"]):
                merged[item] = dict(ai, confidence="low")
            else:
                merged[item] = ai
        elif ai and ai.get("excluded"):
            merged[item] = {"value": None, "confidence": "low", "evidence": "", "reader": "ai"}
        elif ai and ai["value"] is not None:
            if rules_found and agree(item, rule["value"], ai["value"]):
                merged[item] = dict(rule, reader="rules")
            elif rules_found:
                merged[item] = dict(rule, confidence="low", reader="rules")
            else:
                merged[item] = ai
        elif rules_found and not keep_unconfirmed:
            merged[item] = dict(rule, confidence="low", reader="rules")
        else:
            merged[item] = dict(rule, reader="rules")
    return merged
