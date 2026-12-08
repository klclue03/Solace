import json
import operator
import os

LIBRARY_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "interventions.json")
DIMENSIONS = ("engagement", "calm", "giving", "active", "social", "rest")
OPERATORS = {"<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge}
REQUIRED_FIELDS = ("id", "title", "dimensions", "triggers", "why_it_helps",
                   "first_step", "steps", "source", "gentle")

TRIGGER_BOOST = 30
SEVERITY_WEIGHT = 30
NEED_THRESHOLD = 50
NOTABLE_DROP = 5
LIMIT = 3
GENERAL_REASON = "A small daily habit that helps keep your well-being steady."
PLURALS = {"people": ("person", "people"), "hours": ("hour", "hours"), "times": ("time", "times"),
           "places": ("place", "places"), "servings": ("serving", "servings"),
           "years": ("year", "years")}


class LibraryError(ValueError):
    pass


def check_library(library, items):
    seen = set()
    for entry in library["interventions"]:
        missing = [f for f in REQUIRED_FIELDS if f not in entry]
        if missing:
            raise LibraryError(f"{entry.get('id', '?')}: missing {missing}")
        if entry["id"] in seen:
            raise LibraryError(f"duplicate id {entry['id']}")
        seen.add(entry["id"])
        unknown = set(entry["dimensions"]) - set(DIMENSIONS)
        if not entry["dimensions"] or unknown:
            raise LibraryError(f"{entry['id']}: bad dimensions {entry['dimensions']}")
        for trigger in entry["triggers"]:
            if trigger["item"] not in items or trigger["op"] not in OPERATORS:
                raise LibraryError(f"{entry['id']}: bad trigger {trigger}")
    return library


def load_library(items, path=LIBRARY_PATH):
    with open(path) as f:
        library = check_library(json.load(f), items)
    library["ranges"] = {item: (low, high) for item, (_, low, high) in items.items()}
    return library


def format_number(value):
    return str(int(value)) if float(value).is_integer() else f"{value:g}"


def trigger_reason(trigger, value):
    words = {key: one if value == 1 else many for key, (one, many) in PLURALS.items()}
    return trigger["reason"].format(value=format_number(value), **words)


def matched_triggers(entry, answers):
    return [t for t in entry["triggers"]
            if t["item"] in answers and OPERATORS[t["op"]](answers[t["item"]], t["value"])]


def dimension_reason(dimension, scores, changes):
    reason = f"Your {dimension} score is {round(scores[dimension])} out of 100"
    drop = -changes.get(dimension, 0)
    if drop >= NOTABLE_DROP:
        reason += f", down {round(drop)} points since your last check-in"
    return reason + "."


def severity(trigger, answers, ranges):
    low, high = ranges[trigger["item"]]
    return abs(answers[trigger["item"]] - trigger["value"]) / (high - low)


def rank(entry, answers, scores, changes, ranges):
    need = 100 - min(scores[d] for d in entry["dimensions"])
    triggers = sorted(matched_triggers(entry, answers),
                      key=lambda t: -severity(t, answers, ranges))
    drop = max(0, max(-changes.get(d, 0) for d in entry["dimensions"]))
    priority = need + drop
    if triggers:
        priority += TRIGGER_BOOST + SEVERITY_WEIGHT * severity(triggers[0], answers, ranges)
    return priority, triggers


def eligible(entry, triggers, scores, safety_concern):
    if safety_concern and not entry["gentle"]:
        return False
    if triggers or not entry["triggers"]:
        return True
    return min(scores[d] for d in entry["dimensions"]) < NEED_THRESHOLD


def item_for(entry, reason, first_step=None):
    return {
        "id": entry["id"],
        "title": entry["title"],
        "dimension": entry["dimensions"][0],
        "reason": reason,
        "first_step": first_step or entry["first_step"],
        "steps": entry["steps"],
        "why_it_helps": entry["why_it_helps"],
        "source": entry["source"],
    }


def suggest(library, answers, subscores, rest, changes=None, safety_concern=False, limit=LIMIT):
    scores = dict(subscores, rest=rest)
    flat_changes = {}
    if changes:
        flat_changes = dict(changes.get("subscores", {}), rest=changes.get("rest", 0))

    ranked = []
    for entry in library["interventions"]:
        priority, triggers = rank(entry, answers, scores, flat_changes, library["ranges"])
        if eligible(entry, triggers, scores, safety_concern):
            ranked.append((-priority, entry["id"], entry, triggers))
    ranked.sort(key=lambda r: (r[0], r[1]))

    chosen, used = [], set()
    for _, _, entry, triggers in ranked:
        dimension = entry["dimensions"][0]
        if dimension in used:
            continue
        used.add(dimension)
        if triggers:
            reason = trigger_reason(triggers[0], answers[triggers[0]["item"]])
        elif scores[dimension] < NEED_THRESHOLD:
            reason = dimension_reason(dimension, scores, flat_changes)
        else:
            reason = GENERAL_REASON
        chosen.append(item_for(entry, reason))
        if len(chosen) == limit:
            break
    return chosen
