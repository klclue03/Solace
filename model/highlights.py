"""Picks a few survey answers worth pointing out on a past check-in.

Each answer is compared with the training data the same way the model sees it (standardised,
with stress-like items flipped so higher is always better). The answers furthest above average
become strengths and the one furthest below becomes something to work on. Sleep is judged by
how far it is from the target hours, like the rest score.
"""

STRENGTHS = 2
TO_WORK_ON = 1
NOTABLE = 0.5  # standard deviations from average before an answer counts as notable

PHRASES = {
    "FLOW": "{v} hour{s} a day fully absorbed in what you do",
    "TIME_FOR_PASSION": "{v} hour{s} a day on what you're passionate about",
    "ACHIEVEMENT": "{v} achievement{s} you're proud of",
    "TODO_COMPLETED": "Completing your to-do list {v}/10",
    "LIVE_VISION": "A clear life vision {v} year{s} ahead",
    "DAILY_STRESS": "Daily stress at {v}/5",
    "DAILY_SHOUTING": "Shouting or sulking {v} time{s} a week",
    "LOST_VACATION": "{v} vacation day{s} left unused a year",
    "SUPPORTING_OTHERS": "Helping {v} {people} towards a better life",
    "DONATION": "Giving to good causes {v} time{s}",
    "PERSONAL_AWARDS": "{v} recognition{s} or award{s}",
    "CORE_CIRCLE": "{v} {people} very close to you",
    "FRUITS_VEGGIES": "{v} serving{s} of fruit and veg a day",
    "DAILY_STEPS": "About {v},000 steps a day",
    "PLACES_VISITED": "{v} new place{s} visited a year",
    "WEEKLY_MEDITATION": "Time to reflect {v} time{s} a week",
    "SOCIAL_NETWORK": "Interacting with {v} {people} a day",
    "SLEEP_HOURS": "{v} hour{s} of sleep a night",
}


def number(value):
    return str(int(value)) if float(value).is_integer() else f"{value:.1f}"


def phrase(item, value):
    one = float(value) == 1
    return PHRASES[item].format(v=number(value), s="" if one else "s",
                                people="person" if one else "people")


def answer_highlights(scorer, answers):
    """Returns [{item, dimension, text, kind}], strengths first; kind is 'strength' or 'work_on'."""
    if not answers or any(item not in answers for item in scorer.items):
        return []
    scored = []
    for i, item in enumerate(scorer.features):
        value = -answers[item] if scorer.neg[i] else answers[item]
        z = (value - scorer.mean[i]) / scorer.scale[i]
        scored.append((float(z), item, scorer.dim_of[item]))
    sleep = scorer.sleep_item
    rest = -abs(answers[sleep] - scorer.sleep_target)
    scored.append(((rest - scorer.rest_mean) / scorer.rest_std, sleep, "rest"))
    scored.sort(reverse=True)

    def entry(z, item, dimension, kind):
        return {"item": item, "dimension": dimension, "kind": kind,
                "text": phrase(item, answers[item])}

    strengths = [entry(*s, "strength") for s in scored[:STRENGTHS] if s[0] >= NOTABLE]
    work_on = [entry(*s, "work_on") for s in reversed(scored[-TO_WORK_ON:])
               if s[0] <= -NOTABLE]
    return strengths + work_on
