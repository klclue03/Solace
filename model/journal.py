# Five themes that between them touch every survey question. Each prompt names its topics and
# asks for rough amounts ("about how many hours"), because the extractor needs a number or a
# clear level to fill in an answer; anything left out becomes a follow-up question instead.
# Questions that real check-ins rarely answered (achievements, awards, places, helping others,
# holidays) ask "how many" outright, since a description alone ("I'm proud of my garden")
# seldom carries a count.
PROMPTS = [
    "Describe a typical day lately. What absorbs you so much you lose track of time, and for "
    "about how long? How many hours go to the things you love, and how much of your to-do "
    "list gets done?",
    "What are you working towards, and how many years ahead can you picture it? Which "
    "achievements are you proud of, and how many come to mind? Have you been recognised or "
    "won awards, and how many times?",
    "How stressed have you felt lately, and what's behind it? How many times a week do you "
    "end up shouting or sulking? How many holiday days go unused in a year?",
    "About how many people do you talk to on a typical day, and how many are you really close "
    "to? How many people have you helped lately, and how often do you give time or money to "
    "good causes?",
    "How active have you been, and roughly how many steps a day? How many portions of fruit "
    "and veg do you eat a day? How many new places have you been to this year, how many times "
    "a week do you get time to reflect, and how many hours do you sleep?",
]


class JournalError(Exception):
    pass


def make_extractor(items):
    from spacy_extractor import SpacyExtractor
    return SpacyExtractor(items)
