import re

from scoring import QUESTIONS
from safety import ASK, CRISIS, SafetyDetector
from spacy_rules import PEOPLE, RULES

SPACY_MODEL = "en_core_web_sm"

WORD_NUMBERS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
    "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
    "seventy": 70, "eighty": 80, "ninety": 90,
    "couple": 2, "few": 3, "several": 4, "dozen": 12, "half": 0.5,
    "once": 1, "twice": 2, "thrice": 3,
}
# "six thousand", "4 thousand", "a hundred": the multiplier carries the number as a child.
MULTIPLIERS = {"hundred": 100, "thousand": 1000, "million": 1_000_000}
# Units read in hours: minutes are converted so "twenty minutes" isn't twenty hours.
UNIT_FACTORS = {"minute": 1 / 60, "min": 1 / 60, "mins": 1 / 60}
ARTICLES = {"a", "an"}
# People words that name a group of unknown size, so they can't add one to a count.
GROUPS = {"family", "people"}
NEGATIONS = {"never", "no", "nothing", "none", "nowhere", "not", "n't", "nobody", "noone"}
NUMBER_DEPS = {"nummod", "quantmod", "det", "amod", "advmod", "compound"}
CLAUSE_DEPS = {"ROOT", "conj", "ccomp", "advcl", "parataxis"}
PERCENT_WORDS = ("%", "percent", "per cent")

RATE_WORDS = {"a", "an", "per", "each", "every"}
PERIOD_WORDS = RATE_WORDS | {"this", "last", "the"}
PERIOD_DAYS = {"day": 1, "night": 1, "week": 7, "fortnight": 14, "month": 365 / 12,
               "quarter": 365 / 4, "year": 365}
PERIOD_ADVERBS = {"daily": "day", "nightly": "day", "weekly": "week", "fortnightly": "fortnight",
                  "monthly": "month", "quarterly": "quarter", "yearly": "year",
                  "annually": "year"}
# Ratings: "a 4 out of 5", "4/5", "a 2 on a scale of 5", or a bare "a 3".
RATING_SLASH = re.compile(r"(\d+(?:\.\d+)?)/(\d+)")
PERIOD_WINDOW = (-2, 5)

SWAP_TYPO_MIN_LENGTH = 4
EDIT_TYPO_MIN_LENGTH = 7
CONFIDENT_NUMBER_DISTANCE = 3
SHORT_QUESTION_TOKENS = 4
MAX_EVIDENCE_CHARS = 160
# Where a long quote may stop: the end of a clause, or failing that a whole word.
CLAUSE_BREAKS = (", ", "; ", ": ", " - ", " – ", " — ")
DANGLING = {"a", "an", "and", "as", "at", "but", "for", "from", "in", "of", "on", "or",
            "so", "that", "the", "to", "with"}

MENTIONED = "mentioned"
RANK = {"high": 3, "medium": 2, "low": 1}


def parse_number(token):
    text = token.lower_.replace(",", "")
    if text in MULTIPLIERS:
        base = next((v for v in (parse_number(c) for c in token.children
                                 if c.dep_ in NUMBER_DEPS and c.lower_ not in ARTICLES)
                     if v is not None), 1)
        return base * MULTIPLIERS[text]
    if text in WORD_NUMBERS:
        return WORD_NUMBERS[text]
    match = re.fullmatch(r"(\d+(?:\.\d+)?)(k)?", text)
    if match:
        return float(match.group(1)) * (1000 if match.group(2) else 1)
    return None


def number_with_conjuncts(token):
    value = parse_number(token)
    if value is None:
        return None
    extra_half = any(c.lower_ == "half" for c in token.conjuncts)
    alternatives = [v for v in (parse_number(c) for c in token.conjuncts if c.lower_ != "half")
                    if v is not None]
    value = (value + sum(alternatives)) / (1 + len(alternatives))
    return value + 0.5 if extra_half else value


def implied_by_article(unit):
    """'an award', 'a single person': the only amount is the article, so it means one."""
    children = list(unit.children)
    return (any(c.lower_ in ARTICLES for c in children)
            and not any(c.dep_ in NUMBER_DEPS and c.lower_ not in ARTICLES
                        and parse_number(c) is not None for c in children))


def quantity_of(unit):
    numbers, articles, half = [], [], False
    for child in unit.children:
        if child.lower_ == "half":
            half = True
        if child.dep_ not in NUMBER_DEPS and child.dep_ != "predet":
            continue
        if child.lower_ in ARTICLES:
            articles.append(child)
            continue
        if child.lower_ == "half":
            continue
        value = number_with_conjuncts(child)
        if value is not None:
            numbers.append(value)

    if numbers:
        return sum(numbers) / len(numbers)
    if unit.dep_ == "pobj" and unit.head.lower_ == "of":
        amount = parse_number(unit.head.head)
        if amount is not None:
            return amount
    if half:
        return 0.5
    return 1.0 if articles else None


def clause_of(token):
    while not (token.dep_ == "ROOT" or (token.dep_ in CLAUSE_DEPS and token.pos_ in ("VERB", "AUX"))):
        token = token.head
    return token.i


def end_quote(head):
    """Ends text that stops on a whole word at its last clause break if there's one late
    enough, drops words that can't end a phrase, and adds an ellipsis."""
    clause = max(head.rfind(b) for b in CLAUSE_BREAKS)
    if clause >= len(head) * 0.4:
        head = head[:clause]
    words = head.rstrip(" ,;:-–—").split(" ")
    while len(words) > 1 and words[-1].lower() in DANGLING:
        words.pop()
    return " ".join(words).rstrip(" ,;:-–—") + "…"


def shorten(text, limit=MAX_EVIDENCE_CHARS):
    """Cuts a long sentence at a clause break, or a word, so a quote never ends mid-word."""
    text = text.strip()
    if len(text) <= limit:
        return text
    head = text[:limit]
    if text[limit] != " ":  # the limit falls inside a word, so leave that word out
        head = head.rsplit(" ", 1)[0]
    return end_quote(head)


def tidy_old_quote(quote):
    """Quotes saved before shorten() were cut at 117 characters plus '...', often mid-word."""
    if len(quote) != 120 or not quote.endswith("..."):
        return quote
    return end_quote(quote[:-3].rsplit(" ", 1)[0])


def contains_phrase(text, phrase):
    return re.search(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", text)


def one_typo_apart(word, target):
    if word == target:
        return True
    if len(word) == len(target):
        diffs = [i for i, (a, b) in enumerate(zip(word, target)) if a != b]
        if len(diffs) == 2 and diffs[1] == diffs[0] + 1 and len(target) >= SWAP_TYPO_MIN_LENGTH:
            i = diffs[0]
            return word[i] == target[i + 1] and word[i + 1] == target[i]
        return len(diffs) == 1 and len(target) >= EDIT_TYPO_MIN_LENGTH
    if abs(len(word) - len(target)) != 1 or len(target) < EDIT_TYPO_MIN_LENGTH:
        return False
    shorter, longer = sorted((word, target), key=len)
    return any(longer[:i] + longer[i + 1:] == shorter for i in range(len(longer)))


class Sentence:
    def __init__(self, span):
        self.span = span
        self.lower = span.text.lower()
        self.lemmas = [t.lemma_.lower() for t in span]
        roots = sum(t.dep_ == "ROOT" for t in span)
        self.clauses = [0] * len(span) if roots > 1 else [clause_of(t) for t in span]

    def same_clause(self, i, j):
        return self.clauses[i] == self.clauses[j]

    def matches(self, i, word):
        token = self.span[i]
        return (token.lower_ == word or self.lemmas[i] == word
                or (token.is_alpha and one_typo_apart(token.lower_, word)))

    def token_at(self, char_offset):
        absolute = self.span.start_char + char_offset
        for i, t in enumerate(self.span):
            if t.idx + len(t.text) > absolute:
                return i
        return len(self.span) - 1

    def keyword_position(self, keywords):
        positions = []
        for keyword in keywords:
            if " " in keyword or "-" in keyword:
                match = contains_phrase(self.lower, keyword)
                if match:
                    positions.append(self.token_at(match.start()))
            else:
                positions += [i for i in range(len(self.span)) if self.matches(i, keyword)]
        return min(positions) if positions else None

    def closest(self, candidates, anchor):
        ranked = [(not self.same_clause(i, anchor), abs(i - anchor), value, i)
                  for value, i in candidates if value is not None]
        if not ranked:
            return None
        other_clause, distance, value, index = min(ranked)
        return value, index, not other_clause, distance

    def unit_amount(self, i, units, sum_conjuncts):
        t = self.span[i]
        value = quantity_of(t)
        if value is not None and implied_by_article(t) and self.negated_before(i):
            return 0.0  # "I've never won an award", "I don't speak to a single person"
        joined = [c for c in t.conjuncts if c.i > t.i and c.lemma_.lower() in PEOPLE
                  and c.lemma_.lower() not in GROUPS]
        if sum_conjuncts and joined and (value is not None or any(quantity_of(c) for c in joined)):
            # "my two best friends and my sister", "my mum and two neighbours": each joined
            # person adds to the count.
            value = (value or 1) + sum(quantity_of(c) or 1 for c in joined)
        if value is not None:
            unit = next(u for u in units if self.matches(i, u))
            value *= UNIT_FACTORS.get(unit, UNIT_FACTORS.get(t.lower_, 1))
        return value

    def unit_quantity(self, units, anchor, sum_conjuncts=False, sum_units=False):
        candidates = []
        for i, t in enumerate(self.span):
            if any(self.matches(i, u) for u in units):
                if sum_conjuncts and t.dep_ == "conj" and t.head.lemma_.lower() in PEOPLE:
                    continue  # counted with the person it's joined to
                candidates.append((self.unit_amount(i, units, sum_conjuncts), i))
            elif parse_number(t) is not None and any(
                    c.dep_ == "quantmod" and c.lemma_.lower() in units for c in t.children):
                candidates.append((parse_number(t), i))
        found = self.closest(candidates, anchor)
        amounts = [v for v, _ in candidates if v is not None]
        if found and sum_units and len(amounts) > 1:
            # "a piece of fruit with breakfast and two portions of veg at dinner"
            return (sum(amounts),) + found[1:]
        return found

    def rate_quantity(self, anchor):
        tokens = list(self.span)
        candidates = []
        for i, t in enumerate(tokens[:-2]):
            value = parse_number(t) if t.lower_ not in ARTICLES else None
            if (value is not None and tokens[i + 1].lower_ in RATE_WORDS
                    and self.lemmas[i + 2] in PERIOD_DAYS):
                candidates.append((value, i))
        return self.closest(candidates, anchor)

    def percentage(self, anchor):
        candidates = []
        for i, t in enumerate(self.span):
            if t.lower_ in PERCENT_WORDS:
                numbers = [parse_number(c) for c in t.children if parse_number(c) is not None]
                if not numbers and i > 0:
                    numbers = [parse_number(self.span[i - 1])]
                candidates += [(n, i) for n in numbers if n is not None]
        return self.closest(candidates, anchor)

    def rating(self, anchor, top):
        """A score on a scale, rescaled to 0..top: '4 out of 5', '4/5', 'a 2 on a scale of 5',
        or a bare 'a 3' (taken as already on the item's scale)."""
        tokens = list(self.span)
        scale = re.search(r"scale of (\d+)", self.lower)
        candidates = []
        for i, t in enumerate(tokens):
            slash = RATING_SLASH.fullmatch(t.text)
            if slash:
                candidates.append((float(slash.group(1)) / float(slash.group(2)) * top, i))
                continue
            value = parse_number(t) if t.like_num else None
            if value is None:
                continue
            rest = [x.lower_ for x in tokens[i + 1:i + 4]]
            if rest[:2] == ["out", "of"] and len(rest) == 3:
                out_of = parse_number(tokens[i + 3])
                if out_of:
                    candidates.append((value / out_of * top, i))
                    continue
            after = tokens[i + 1] if i + 1 < len(tokens) else None
            if after is not None and after.text in ("-", "–"):
                continue  # "a 3-day weekend"
            if i > 0 and tokens[i - 1].lower_ in ARTICLES and (
                    after is None or after.is_punct or after.pos_ not in ("NOUN", "PROPN")):
                out_of = float(scale.group(1)) if scale else top
                if value <= out_of:
                    candidates.append((value / out_of * top, i))
        return self.closest(candidates, anchor)

    def implied_rate(self, anchor):
        """'donate quarterly', 'travel every month': once per period, with no count given."""
        for i, t in enumerate(self.span):
            if not self.same_clause(i, anchor):
                continue
            if t.lower_ in PERIOD_ADVERBS:
                return PERIOD_ADVERBS[t.lower_]
            if self.lemmas[i] in PERIOD_DAYS and i > 0 and self.span[i - 1].lower_ in ("every", "each"):
                return self.lemmas[i]
        return None

    def nearest_number(self, anchor):
        candidates = [(parse_number(t), i) for i, t in enumerate(self.span)
                      if t.lower_ not in ARTICLES and (t.like_num or t.lower_ in WORD_NUMBERS)]
        return self.closest(candidates, anchor)

    def period_near(self, index):
        lo, hi = PERIOD_WINDOW
        found = []
        for i in range(max(0, index + lo), min(len(self.span), index + hi + 1)):
            t = self.span[i]
            if t.lower_ in PERIOD_ADVERBS:
                found.append((abs(i - index), PERIOD_ADVERBS[t.lower_]))
            elif self.lemmas[i] in PERIOD_DAYS and i > 0 and self.span[i - 1].lower_ in PERIOD_WORDS:
                found.append((abs(i - index), self.lemmas[i]))
        return min(found)[1] if found else None

    def level(self, levels):
        for phrase, value, confidence in levels:
            if contains_phrase(self.lower, phrase):
                return value, confidence
        return None

    def negated_before(self, index):
        """A negation earlier in the same phrase: no comma or other break in between, so
        'I don't have hobbies, maybe an hour a day' isn't read as zero hours."""
        for t in reversed(self.span[:index]):
            if t.is_punct:
                return False
            if t.lower_ in NEGATIONS or t.dep_ == "neg":
                return True
        return False

    def negated(self, anchor):
        return any((t.lower_ in NEGATIONS or t.dep_ == "neg") and self.same_clause(i, anchor)
                   for i, t in enumerate(self.span))

    def people_listed(self):
        heads = [t for t in self.span if t.lemma_.lower() in PEOPLE and t.dep_ != "conj"]
        return max((1 + sum(c.lemma_.lower() in PEOPLE for c in h.conjuncts) for h in heads),
                   default=None)

    def evidence(self):
        return shorten(self.span.text)


def per_period(value, sentence, index, rule):
    base = rule.get("per")
    if base is None:
        return value
    period = sentence.period_near(index)
    if period is not None:
        value = round(value * PERIOD_DAYS[base] / PERIOD_DAYS[period], 2)
    return rule["scale"](value) if "scale" in rule else value


def counted_value(sentence, rule, anchor):
    found = sentence.unit_quantity(set(rule["units"]), anchor,
                                   rule.get("sum_conjuncts", False), rule.get("sum_units", False))
    rate = sentence.rate_quantity(anchor) if rule.get("per") else None
    # A unit amount wins, unless only the bare rate is in the keyword's own clause:
    # "meditate once a week but argue three times a week".
    if found is None or (rate is not None and rate[2] and not found[2]):
        found = rate
    if found is None:
        return None
    value, index, same_clause, _ = found
    if rule.get("steps") and value >= 100:
        value /= 1000
    return per_period(value, sentence, index, rule), "high" if same_clause else "medium"


def read_item(sentence, rule):
    anchor = sentence.keyword_position(rule["keywords"])
    if anchor is None:
        unit_anchor = sentence.keyword_position(rule.get("unit_keywords", []))
        if unit_anchor is None:
            return None
        result = counted_value(sentence, rule, unit_anchor)
        return result if result and result[1] == "high" else None

    result = counted_value(sentence, rule, anchor)
    if result is not None:
        return result

    if rule.get("percent"):
        found = sentence.percentage(anchor)
        if found is not None:
            value, _, same_clause, _ = found
            return value / 10, "high" if same_clause else "medium"

    if rule.get("rating"):
        found = sentence.rating(anchor, rule["rating"])
        if found is not None:
            value, _, same_clause, _ = found
            return value, "high" if same_clause else "medium"

    level = sentence.level(rule["levels"])
    if level and level[1] != "low":
        return level

    if sentence.negated(anchor):
        return 0.0, "medium"

    if rule.get("implied_once"):
        period = sentence.implied_rate(anchor)
        if period is not None:
            value = PERIOD_DAYS[rule["per"]] / PERIOD_DAYS[period]
            return (rule["scale"](value) if "scale" in rule else value), "medium"

    if rule.get("count_people"):
        people = sentence.people_listed()
        if people:
            return float(people), "medium"

    if not rule.get("require_unit"):
        found = sentence.nearest_number(anchor)
        if found is not None:
            number, index, same_clause, distance = found
            confident = same_clause and distance <= CONFIDENT_NUMBER_DISTANCE
            return per_period(number, sentence, index, rule), "medium" if confident else "low"

    return level or MENTIONED


def split_sentences(doc):
    spans = list(doc.sents)
    merged, i = [], 0
    while i < len(spans):
        span = spans[i]
        is_short_question = span.text.strip().endswith("?") and len(span) <= SHORT_QUESTION_TOKENS
        if is_short_question and i + 1 < len(spans):
            merged.append(doc[span.start:spans[i + 1].end])
            i += 2
        else:
            merged.append(span)
            i += 1
    return merged


class SpacyExtractor:
    def __init__(self, items, nlp=None, safety=None):
        self.items = list(items)
        self._nlp = nlp
        self.safety = safety or SafetyDetector()

    @property
    def nlp(self):
        if self._nlp is None:
            import spacy
            self._nlp = spacy.load(SPACY_MODEL)
        return self._nlp

    def extract(self, entries):
        from journal import JournalError
        texts = [a.strip() for a in entries.values() if a.strip()]
        if not texts:
            raise JournalError("The journal is empty.")

        sentences = [Sentence(s) for doc in self.nlp.pipe(texts) for s in split_sentences(doc)]
        items = {item: self.best_reading(item, sentences) for item in self.items}
        level = self.safety.assess(texts, [s.span.text for s in sentences])
        return {"items": items, "safety_concern": level == CRISIS,
                "safety_question": level == ASK}

    def best_reading(self, item, sentences):
        _, lo, hi = QUESTIONS[item]
        best = {"value": None, "confidence": "low", "evidence": ""}
        for sentence in sentences:
            result = read_item(sentence, RULES[item])
            if result is None:
                continue
            if result == MENTIONED:
                if not best["evidence"]:
                    best["evidence"] = sentence.evidence()
                continue
            value, confidence = result
            if best["value"] is None or RANK[confidence] > RANK[best["confidence"]]:
                best = {"value": float(min(max(value, lo), hi)), "confidence": confidence,
                        "evidence": sentence.evidence()}
        if best["value"] is None:
            best["evidence"] = ""
        return best
