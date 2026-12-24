import base64
import csv
import io
import json
import logging
import os
import sqlite3
import sys
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "model"))
from auth import (DUMMY_HASH, SESSION_DAYS, LoginThrottle, hash_password,  # noqa: E402
                  new_token, token_digest, verify_password)
from highlights import answer_highlights  # noqa: E402
from journal import PROMPTS, JournalError, make_extractor  # noqa: E402
from llm_reader import LlmReader, merge_ai_first  # noqa: E402
from pets import MAX_PHOTOS as MAX_PET_PHOTOS, PhotoError, clean_jpeg  # noqa: E402
from personalize import Personalizer, PersonalizeError  # noqa: E402
from scoring import DEFAULT_PREFIX, QUESTIONS, Scorer  # noqa: E402
from spacy_extractor import tidy_old_quote  # noqa: E402
from suggestions import load_library, suggest  # noqa: E402

DEFAULT_DB = os.path.join(ROOT, "data", "responses.db")
log = logging.getLogger("solace.service")

SCHEMA = """
CREATE TABLE IF NOT EXISTS responses (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       TEXT NOT NULL,
    created_at    TEXT NOT NULL,
    model_version TEXT NOT NULL,
    answers       TEXT NOT NULL,
    subscores     TEXT NOT NULL,
    rest          REAL NOT NULL,
    overall       REAL NOT NULL,
    source        TEXT NOT NULL DEFAULT 'survey',
    extraction    TEXT
);
CREATE INDEX IF NOT EXISTS idx_responses_user ON responses (user_id, created_at);
CREATE TABLE IF NOT EXISTS users (
    username      TEXT PRIMARY KEY,
    password_hash TEXT NOT NULL,
    created_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    username   TEXT NOT NULL REFERENCES users (username),
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS consents (
    username   TEXT NOT NULL REFERENCES users (username),
    scope      TEXT NOT NULL,
    granted    INTEGER NOT NULL,
    version    TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (username, scope)
);
CREATE TABLE IF NOT EXISTS suggestion_sets (
    response_id INTEGER PRIMARY KEY REFERENCES responses (id),
    username    TEXT NOT NULL,
    source      TEXT NOT NULL,
    model       TEXT,
    items       TEXT,
    attempts    INTEGER NOT NULL DEFAULT 1,
    created_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS pet_photos (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    username   TEXT NOT NULL REFERENCES users (username),
    created_at TEXT NOT NULL,
    data       BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_pet_photos_user ON pet_photos (username, created_at);
"""

ADDED_COLUMNS = {
    "source": "TEXT NOT NULL DEFAULT 'survey'",
    "extraction": "TEXT",
}

PRIVACY_NOTICE = (
    "Your journal is analysed by Solace on its own server. Your full text is never saved: "
    "only the answers we extract and short quotes supporting them are stored.")
AI_PRIVACY = (" If you've turned on full-journal sharing in Your data, your full text is also "
              "given to the AI model running on Solace's server, to help fill in your answers "
              "and personalise your ideas. It isn't saved there either, and you can untick it "
              "for any entry.")
# The model reading a journal: one call, kept short so the person isn't left waiting.
AI_READ_TIMEOUT = 90  # a full reading takes about 20 s once the model is loaded
AI_READ_CONTEXT = 8192
AI_READ_SEED = 7  # with temperature 0, the same journal gets the same reading every time
AI_READ_MAX_TOKENS = 4096  # a full reading is about 2,000 tokens

CONSENT_VERSION = "2026-12-07"
CONSENT_SCOPES = ("ai_suggestions", "ai_journal_text")

HELPLINE = "https://findahelpline.com (in the US, call or text 988)."
NOT_ALONE = ("You don't have to face it alone. If you are in immediate danger, please call your "
             "local emergency number. You can find free, confidential support in your country at "
             + HELPLINE)

SUPPORT_MESSAGES = {
    "crisis": ("It sounds like you may be going through something really difficult right now. "
               + NOT_ALONE),
    "low_score": ("Your answers suggest things may be really hard for you at the moment. "
                  + NOT_ALONE),
    "info": "If things feel hard, free and confidential support is available at " + HELPLINE,
}

SAFETY_QUESTION = (
    "Some of what you wrote sounds like things might be really hard right now. "
    "Are you having thoughts of hurting yourself or ending your life?")
SAFETY_NOTE = ("We ask so we can show you the right support. Your answer is saved with this "
               "check-in.")
SAFETY_ANSWERS = ("yes", "no")

MAX_ATTEMPTS = 2
HISTORY_FOR_AI = 5
HISTORY_QUOTES = 3
MAX_STRESS = 5
LOW_OVERALL = 10
SOURCES = ("survey", "journal")


class AuthError(Exception):
    pass


class UsernameTaken(AuthError):
    pass


class TooManyAttempts(AuthError):
    pass


class ConsentError(ValueError):
    pass


def now():
    return datetime.now(timezone.utc)


def timestamp(moment):
    return moment.isoformat(timespec="seconds")


def normalize_username(username):
    return username.strip().lower()


def label(item):
    return item.replace("_", " ").capitalize()


def support(level):
    return {"level": level, "message": SUPPORT_MESSAGES[level]} if level else None


def is_found(info):
    return info["value"] is not None and info["confidence"] != "low"


def journal_quotes(journal, limit=None):
    quotes = []
    for info in (journal or {}).get("items", {}).values():
        quote = tidy_old_quote((info.get("evidence") or "").strip())
        if info.get("origin") != "follow_up" and quote and quote not in quotes:
            quotes.append(quote)
    return quotes[:limit]


def rounded_scores(result):
    return {d: round(v) for d, v in dict(result["subscores"], rest=result["rest"]).items()}


def changes_since(previous, result):
    if not previous:
        return None
    return {
        "overall": round(result["overall"] - previous["overall"], 1),
        "subscores": {d: round(v - previous["subscores"][d], 1)
                      for d, v in result["subscores"].items() if d in previous["subscores"]},
        "rest": round(result["rest"] - previous["rest"], 1),
    }


class WellbeingService:
    def __init__(self, db_path=DEFAULT_DB, model_prefix=DEFAULT_PREFIX, ai_backend="default"):
        self.db_path = db_path
        self.model_prefix = model_prefix
        self._scorer = None
        self._extractor = None
        self.library = load_library(QUESTIONS)
        self.personalizer = Personalizer(self.library, backend=ai_backend)
        self._reader = self._reader_backend = None
        self.throttle = LoginThrottle()
        with self._db():
            pass

    @property
    def scorer(self):
        if self._scorer is None:
            self._scorer = Scorer(self.model_prefix)
        return self._scorer

    @property
    def extractor(self):
        if self._extractor is None:
            self._extractor = make_extractor(self.items)
        return self._extractor

    @property
    def items(self):
        return self.scorer.items

    @property
    def safety_check(self):
        return "semantic" if self.extractor.safety.semantic_available else "regex_only"

    @property
    def model_version(self):
        return self.scorer.version

    def warm_up(self):
        self.extractor.extract({PROMPTS[0]: "I sleep 7 hours."})

    def privacy_notice(self):
        return PRIVACY_NOTICE + (AI_PRIVACY if self.personalizer.provider else "")

    def questions(self):
        return [{"id": i, "label": label(i), "question": QUESTIONS[i][0],
                 "min": QUESTIONS[i][1], "max": QUESTIONS[i][2]} for i in self.items]

    def validate(self, item, value):
        return self.scorer.validate(item, value)

    def score(self, answers):
        return self.scorer.score(answers)

    @property
    def journal_reader(self):
        """The AI journal reader for the current model connection, or None without one. Its
        topic check reuses the safety check's sentence embeddings when those are loaded."""
        backend = self.personalizer.backend
        if backend is None:
            return None
        if self._reader is None or self._reader_backend is not backend:
            classifier = self.extractor.safety.classifier
            embed = (lambda texts: classifier.model.encode(texts, normalize_embeddings=True)
                     ) if classifier is not None else None
            self._reader = LlmReader(lambda system, user, schema: backend.complete(
                system, user, schema, temperature=0, timeout=AI_READ_TIMEOUT,
                context=AI_READ_CONTEXT, seed=AI_READ_SEED,
                max_tokens=AI_READ_MAX_TOKENS), embed=embed)
            self._reader_backend = backend
        return self._reader

    def ai_reading_allowed(self, username):
        return (self.journal_reader is not None and self.personalizer.available
                and self.consents(username)["ai_journal_text"]["granted"])

    def extract_journal(self, entries, username=None, ai_read=False):
        """Reads the journal with the rules and, if the person allowed it for this entry and has
        the consent on, with the AI model too. The model's readings come first and the rules
        cross-check them (llm_reader.merge_ai_first): where they disagree the answer is offered
        as a suggestion, and rules readings the model didn't mention are kept. Any model failure
        leaves the rules' reading as it was."""
        if isinstance(entries, (list, tuple)):
            if len(entries) > len(PROMPTS):
                raise JournalError(f"Expected at most {len(PROMPTS)} journal answers.")
            entries = dict(zip(PROMPTS, entries))
        extraction = self.extractor.extract(entries)
        flagged = extraction["safety_concern"] or extraction["safety_question"]
        ai_items, used_ai = {}, False
        if ai_read and username and not flagged and self.ai_reading_allowed(username):
            try:
                ai_items = self.journal_reader.read(entries, list(extraction["items"]),
                                                    known=extraction["items"])
                used_ai = True
            except Exception as e:
                log.warning("AI journal reading failed (%s); using the rules alone.",
                            type(e).__name__)
        items = (merge_ai_first(extraction["items"], ai_items, keep_unconfirmed=True) if used_ai
                 else {i: dict(info, reader="rules") for i, info in extraction["items"].items()})
        return {
            "ai_read": used_ai,
            "items": items,
            "found": [i for i in self.items if is_found(items[i])],
            "unclear": [i for i in self.items if not is_found(items[i])],
            "safety_concern": extraction["safety_concern"],
            "support": support("crisis") if extraction["safety_concern"] else None,
            "safety_question": ({"question": SAFETY_QUESTION, "note": SAFETY_NOTE,
                                 "support": support("crisis")}
                                if extraction["safety_question"] else None),
        }

    @staticmethod
    def journal_safety(extraction):
        """The safety concern for a submitted journal: explicit wording, or a "yes" to the
        safety question. Raises ValueError if the question was asked but not answered."""
        if not extraction:
            return False
        asked = extraction.get("safety_question_asked", False)
        answer = extraction.get("safety_answer")
        if asked and answer not in SAFETY_ANSWERS:
            raise ValueError("Answer the question about your safety before seeing results.")
        return bool(extraction.get("safety_concern")) or answer == "yes"

    def journal_details(self, extraction, answers, safety_concern):
        details = {}
        for item in self.items:
            info = extraction["items"][item]
            if not is_found(info):
                origin = "follow_up"
            elif abs(float(answers[item]) - info["value"]) < 1e-9:
                origin = "journal"
            else:
                origin = "corrected"
            # "read" is what the journal reader found, kept so corrections can be reviewed.
            details[item] = {"origin": origin, "read": info["value"],
                             "confidence": info["confidence"], "evidence": info["evidence"],
                             "reader": info.get("reader", "rules")}
        return {"items": details, "safety_concern": safety_concern,
                "safety_question_asked": bool(extraction.get("safety_question_asked")),
                "safety_answer": extraction.get("safety_answer")}

    def result_support(self, result, source, safety_concern=False):
        high_stress = result["answers"].get("DAILY_STRESS", 0) >= MAX_STRESS
        if (high_stress or result["overall"] < LOW_OVERALL) and not safety_concern:
            return support("low_score")
        if source == "journal" or safety_concern:
            return support("info")
        return None

    def submit(self, user_id, answers, source="survey", extraction=None, save=True):
        safety_concern = self.journal_safety(extraction)
        result = self.score(answers)
        previous = self.last_result(user_id)
        details = (self.journal_details(extraction, result["answers"], safety_concern)
                   if extraction else None)

        response_id = created_at = None
        if save:
            response_id, created_at = self.save(user_id, result, source, details)
        changes = changes_since(previous, result)
        ai_personalize = bool(save and not safety_concern and self.personalizer.available
                              and self.consents(user_id)["ai_suggestions"]["granted"])

        return {
            "id": response_id,
            "user_id": user_id,
            "created_at": created_at,
            "source": source,
            "model_version": result["model_version"],
            "overall": result["overall"],
            "subscores": result["subscores"],
            "rest": result["rest"],
            "answers": result["answers"],
            "previous": previous,
            "changes": changes,
            "support": self.result_support(result, source, safety_concern),
            "suggestions": suggest(self.library, result["answers"], result["subscores"],
                                   result["rest"], changes, safety_concern),
            "ai_personalize": ai_personalize,
        }

    @contextmanager
    def _db(self):
        folder = os.path.dirname(self.db_path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        con = sqlite3.connect(self.db_path)
        try:
            con.executescript(SCHEMA)
            existing = {row[1] for row in con.execute("PRAGMA table_info(responses)")}
            for column, definition in ADDED_COLUMNS.items():
                if column not in existing:
                    con.execute(f"ALTER TABLE responses ADD COLUMN {column} {definition}")
            yield con
            con.commit()
        finally:
            con.close()

    def save(self, user_id, result, source, extraction=None):
        if source not in SOURCES:
            raise ValueError(f"source must be one of {SOURCES}")
        created_at = timestamp(now())
        with self._db() as con:
            cursor = con.execute(
                "INSERT INTO responses (user_id, created_at, model_version, answers, "
                "subscores, rest, overall, source, extraction) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (user_id, created_at, result["model_version"], json.dumps(result["answers"]),
                 json.dumps(result["subscores"]), result["rest"], result["overall"], source,
                 json.dumps(extraction) if extraction else None))
        return cursor.lastrowid, created_at

    def history(self, user_id):
        with self._db() as con:
            rows = con.execute(
                "SELECT id, created_at, source, model_version, overall, subscores, rest, "
                "answers, extraction FROM responses WHERE user_id = ? ORDER BY created_at, id",
                (user_id,)).fetchall()
        return [{"id": rid, "created_at": at, "source": source, "model_version": version,
                 "overall": overall, "subscores": json.loads(subscores), "rest": rest,
                 "journal_quotes": journal_quotes(json.loads(extraction) if extraction else None,
                                                  HISTORY_QUOTES),
                 "highlights": (answer_highlights(self.scorer, json.loads(answers))
                                if source == "survey" else [])}
                for rid, at, source, version, overall, subscores, rest, answers, extraction
                in rows]

    def last_result(self, user_id):
        entries = self.history(user_id)
        return entries[-1] if entries else None

    def register(self, username, password):
        username = normalize_username(username)
        with self._db() as con:
            if con.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
                raise UsernameTaken("That username is already taken.")
            con.execute("INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
                        (username, hash_password(password), timestamp(now())))
        return self._start_session(username)

    def check_password(self, username, password, message="Incorrect username or password."):
        username = normalize_username(username)
        if self.throttle.blocked(username):
            raise TooManyAttempts("Too many failed attempts. Try again in a few minutes.")
        with self._db() as con:
            row = con.execute("SELECT password_hash FROM users WHERE username = ?",
                              (username,)).fetchone()
        matches = verify_password(password, row[0] if row else DUMMY_HASH)
        if not (row and matches):
            self.throttle.failed(username)
            raise AuthError(message)
        self.throttle.succeeded(username)
        return username

    def login(self, username, password):
        return self._start_session(self.check_password(username, password))

    def _start_session(self, username):
        token, created = new_token(), now()
        expires_at = timestamp(created + timedelta(days=SESSION_DAYS))
        with self._db() as con:
            con.execute("DELETE FROM sessions WHERE expires_at < ?", (timestamp(created),))
            con.execute("INSERT INTO sessions (token_hash, username, created_at, expires_at) "
                        "VALUES (?, ?, ?, ?)",
                        (token_digest(token), username, timestamp(created), expires_at))
        return {"token": token, "username": username, "expires_at": expires_at}

    def user_for_token(self, token):
        with self._db() as con:
            row = con.execute(
                "SELECT username FROM sessions WHERE token_hash = ? AND expires_at > ?",
                (token_digest(token), timestamp(now()))).fetchone()
        return row[0] if row else None

    def logout(self, token):
        with self._db() as con:
            con.execute("DELETE FROM sessions WHERE token_hash = ?", (token_digest(token),))

    def delete_response(self, username, response_id):
        with self._db() as con:
            con.execute("DELETE FROM suggestion_sets WHERE response_id = ? AND username = ?",
                        (response_id, username))
            cursor = con.execute("DELETE FROM responses WHERE id = ? AND user_id = ?",
                                 (response_id, username))
        return cursor.rowcount > 0

    def delete_account(self, username, password):
        self.check_password(username, password, message="Incorrect password.")
        with self._db() as con:
            con.execute("DELETE FROM responses WHERE user_id = ?", (username,))
            con.execute("DELETE FROM suggestion_sets WHERE username = ?", (username,))
            con.execute("DELETE FROM consents WHERE username = ?", (username,))
            con.execute("DELETE FROM pet_photos WHERE username = ?", (username,))
            con.execute("DELETE FROM sessions WHERE username = ?", (username,))
            con.execute("DELETE FROM users WHERE username = ?", (username,))

    def export(self, username):
        with self._db() as con:
            account = con.execute("SELECT created_at FROM users WHERE username = ?",
                                  (username,)).fetchone()
            rows = con.execute(
                "SELECT id, created_at, source, model_version, overall, rest, subscores, "
                "answers, extraction FROM responses WHERE user_id = ? ORDER BY created_at, id",
                (username,)).fetchall()
            ai_sets = dict(con.execute(
                "SELECT response_id, items FROM suggestion_sets WHERE username = ? "
                "AND source = 'ai'", (username,)).fetchall())
            pets = con.execute("SELECT id, created_at, data FROM pet_photos WHERE username = ? "
                               "ORDER BY created_at, id", (username,)).fetchall()
        responses = [
            {"id": rid, "created_at": at, "source": source, "model_version": version,
             "overall": overall, "rest": rest, "subscores": json.loads(subscores),
             "answers": json.loads(answers),
             "journal": json.loads(extraction) if extraction else None,
             "ai_suggestions": json.loads(ai_sets[rid]) if rid in ai_sets else None}
            for rid, at, source, version, overall, rest, subscores, answers, extraction in rows]
        return {"username": username,
                "account_created_at": account[0] if account else None,
                "exported_at": timestamp(now()),
                "consents": self.consents(username),
                "responses": responses,
                "pet_photos": [{"id": pid, "uploaded_at": at,
                                "image": "data:image/jpeg;base64,"
                                         + base64.b64encode(data).decode("ascii")}
                               for pid, at, data in pets]}

    def pet_photos(self, username):
        """The user's own pet photos, oldest first: [{"id", "uploaded_at"}]."""
        with self._db() as con:
            rows = con.execute("SELECT id, created_at FROM pet_photos WHERE username = ? "
                               "ORDER BY created_at, id", (username,)).fetchall()
        return [{"id": pid, "uploaded_at": at} for pid, at in rows]

    def add_pet_photo(self, username, data):
        """Saves an uploaded JPEG, without its metadata. Raises PhotoError if it isn't one, is
        too big, or the user already has the most photos allowed."""
        cleaned = clean_jpeg(data)
        with self._db() as con:
            (count,) = con.execute("SELECT COUNT(*) FROM pet_photos WHERE username = ?",
                                   (username,)).fetchone()
            if count >= MAX_PET_PHOTOS:
                raise PhotoError(f"You can keep up to {MAX_PET_PHOTOS} photos. Delete one to "
                                 "add another.")
            at = timestamp(now())
            cursor = con.execute(
                "INSERT INTO pet_photos (username, created_at, data) VALUES (?, ?, ?)",
                (username, at, cleaned))
        return {"id": cursor.lastrowid, "uploaded_at": at}

    def pet_photo(self, username, photo_id):
        """The photo's JPEG bytes, or None if the user has no such photo."""
        with self._db() as con:
            row = con.execute("SELECT data FROM pet_photos WHERE id = ? AND username = ?",
                              (photo_id, username)).fetchone()
        return row[0] if row else None

    def delete_pet_photo(self, username, photo_id):
        with self._db() as con:
            cursor = con.execute("DELETE FROM pet_photos WHERE id = ? AND username = ?",
                                 (photo_id, username))
        return cursor.rowcount > 0

    def export_csv(self, username):
        responses = self.export(username)["responses"]
        dimensions = sorted({d for r in responses for d in r["subscores"]})
        header = (["id", "created_at", "source", "model_version", "overall", "rest"]
                  + [f"score_{d}" for d in dimensions] + list(self.items))
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(header)
        for r in responses:
            writer.writerow([r["id"], r["created_at"], r["source"], r["model_version"],
                             r["overall"], r["rest"]]
                            + [r["subscores"].get(d, "") for d in dimensions]
                            + [r["answers"].get(item, "") for item in self.items])
        return out.getvalue()

    def _check_in(self, username, response_id):
        with self._db() as con:
            row = con.execute(
                "SELECT created_at, source, answers, subscores, rest, overall, extraction "
                "FROM responses WHERE id = ? AND user_id = ?", (response_id, username)).fetchone()
            if row is None:
                return None
            created_at, source, answers, subscores, rest, overall, extraction = row
            earlier = con.execute(
                "SELECT created_at, subscores, rest, overall FROM responses WHERE user_id = ? "
                "AND (created_at < ? OR (created_at = ? AND id < ?)) "
                "ORDER BY created_at DESC, id DESC LIMIT ?",
                (username, created_at, created_at, response_id, HISTORY_FOR_AI)).fetchall()
            stored = con.execute(
                "SELECT source, items, attempts FROM suggestion_sets WHERE response_id = ?",
                (response_id,)).fetchone()
        current = {"subscores": json.loads(subscores), "rest": rest, "overall": overall}
        recent = [{"created_at": at, "subscores": json.loads(sub), "rest": r, "overall": o}
                  for at, sub, r, o in earlier]
        journal = json.loads(extraction) if extraction else None
        if stored:
            stored = dict(zip(("source", "items", "attempts"), stored))
        return {
            "created_at": created_at,
            "source": source,
            "answers": json.loads(answers),
            **current,
            "changes": changes_since(recent[0] if recent else None, current),
            "recent": recent[::-1],
            "journal": journal,
            "safety_concern": bool(journal and journal.get("safety_concern")),
            "stored": stored,
        }

    def _library_suggestions(self, check_in):
        return suggest(self.library, check_in["answers"], check_in["subscores"], check_in["rest"],
                       check_in["changes"], check_in["safety_concern"])

    @staticmethod
    def _stored_ai(check_in):
        stored = check_in["stored"]
        if stored and stored["source"] == "ai":
            return {"source": "ai", "items": json.loads(stored["items"])}
        return None

    def suggestions_for(self, username, response_id):
        check_in = self._check_in(username, response_id)
        if check_in is None:
            return None
        return (self._stored_ai(check_in)
                or {"source": "library", "items": self._library_suggestions(check_in)})

    def ai_context(self, check_in, rule_based):
        answers = {QUESTIONS[item][0]: value for item, value in check_in["answers"].items()
                   if item in QUESTIONS}
        return {
            "check_in_source": check_in["source"],
            "overall": round(check_in["overall"]),
            "scores": rounded_scores(check_in),
            "changes_since_last_check_in": check_in["changes"],
            "answers": answers,
            "earlier_check_ins": [{"date": r["created_at"][:10], "overall": round(r["overall"]),
                                   "scores": rounded_scores(r)} for r in check_in["recent"]],
            "journal_quotes": journal_quotes(check_in["journal"]),
            "rule_based_picks": [item["id"] for item in rule_based],
        }

    def personalize(self, username, response_id, journal_entries=None):
        check_in = self._check_in(username, response_id)
        if check_in is None:
            return None
        consents = self.consents(username)
        if not consents["ai_suggestions"]["granted"]:
            raise ConsentError("Turn on AI suggestions in Your data first.")
        if journal_entries and not consents["ai_journal_text"]["granted"]:
            raise ConsentError("Turn on full-journal sharing in Your data first.")
        if journal_entries and check_in["source"] != "journal":
            raise ValueError("Journal text can only be shared for a journal check-in.")

        stored_ai = self._stored_ai(check_in)
        if stored_ai:
            return stored_ai
        rule_based = self._library_suggestions(check_in)
        fallback = {"source": "library", "items": rule_based}
        attempts = check_in["stored"]["attempts"] if check_in["stored"] else 0
        if (check_in["safety_concern"] or not self.personalizer.available
                or attempts >= MAX_ATTEMPTS):
            return fallback

        journal_text = None
        if journal_entries:
            journal_text = "\n\n".join(f"{prompt}\n{text.strip()}" for prompt, text
                                        in zip(PROMPTS, journal_entries) if text.strip())
        try:
            items, model = self.personalizer.personalize(self.ai_context(check_in, rule_based),
                                                         journal_text)
            outcome = ("ai", model, json.dumps(items))
        except PersonalizeError as e:
            log.warning("personalised suggestions fell back to the library: %s", e)
            items, outcome = None, ("library", None, None)

        with self._db() as con:
            con.execute(
                "INSERT INTO suggestion_sets (response_id, username, source, model, items, "
                "attempts, created_at) VALUES (?, ?, ?, ?, ?, 1, ?) "
                "ON CONFLICT (response_id) DO UPDATE SET source = excluded.source, "
                "model = excluded.model, items = excluded.items, "
                "attempts = suggestion_sets.attempts + 1, created_at = excluded.created_at",
                (response_id, username, *outcome, timestamp(now())))
        return {"source": "ai", "items": items} if items else fallback

    def consents(self, username):
        with self._db() as con:
            rows = con.execute("SELECT scope, granted, version, updated_at FROM consents "
                               "WHERE username = ?", (username,)).fetchall()
        stored = {scope: (bool(granted), version, at) for scope, granted, version, at in rows}
        result = {}
        for scope in CONSENT_SCOPES:
            granted, version, at = stored.get(scope, (False, None, None))
            result[scope] = {"granted": granted and version == CONSENT_VERSION,
                             "version": version, "updated_at": at}
        return result

    def set_consent(self, username, scope, granted):
        if scope not in CONSENT_SCOPES:
            raise ConsentError(f"Unknown consent scope '{scope}'.")
        if scope == "ai_journal_text" and granted:
            if not self.consents(username)["ai_suggestions"]["granted"]:
                raise ConsentError("Turn on AI suggestions before sharing journal text.")
        scopes = [scope]
        if scope == "ai_suggestions" and not granted:
            scopes.append("ai_journal_text")
        at = timestamp(now())
        with self._db() as con:
            for name in scopes:
                con.execute(
                    "INSERT INTO consents (username, scope, granted, version, updated_at) "
                    "VALUES (?, ?, ?, ?, ?) ON CONFLICT (username, scope) DO UPDATE SET "
                    "granted = excluded.granted, version = excluded.version, "
                    "updated_at = excluded.updated_at",
                    (username, name, int(granted), CONSENT_VERSION, at))
        return self.consents(username)
