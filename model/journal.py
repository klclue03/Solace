# Five themes that between them touch every survey question. Each prompt names its topics, and
# the ones where a count matters ask for it ("how many years ahead", "how many steps"), because
# the readers need a number or a clear level to fill in an answer; anything left out becomes a
# follow-up question instead. The wording is the same as the questions in the journal test
# batches, so testing on them measures the journal people actually see.
PROMPTS = [
    "Describe a typical day lately. What absorbs you so much you lose track of time, and for "
    "about how long? How much time goes to the things you love, and how much of your to-do "
    "list gets done?",
    "What are you working towards, and how many years ahead can you picture it? What "
    "achievements are you proud of, and have you been recognised or won awards for anything?",
    "How stressed have you felt lately, and what's behind it? How often do you end up "
    "shouting or sulking? Do you use all your time off, or do holiday days go unused?",
    "About how many people do you talk to on a typical day, and how many are you really close "
    "to? Who have you helped, and do you give time or money to good causes?",
    "How active have you been, and roughly how many steps a day? How much fruit and "
    "vegetables do you eat? Have you been anywhere new, how often do you get time to reflect, "
    "and how many hours do you sleep?",
]


class JournalError(Exception):
    pass


def make_extractor(items):
    from spacy_extractor import SpacyExtractor
    return SpacyExtractor(items)
