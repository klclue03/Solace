"""A daily quote for each person, from https://api-ninjas.com/api/quotes.

The key comes from API_NINJAS_KEY, in the environment or the project's .env file. The free plan
doesn't allow storing quotes, so they're kept in memory until midnight (or a restart), and it
requires the credit the app shows.
"""

import datetime
import json
import logging
import os
import random
import re
import ssl
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

log = logging.getLogger("solace.quotes")

ROOT = Path(__file__).resolve().parent.parent
API = "https://api.api-ninjas.com/v2/randomquotes"

# The API matches *all* categories given, so each call asks for one of these.
CATEGORIES = ["inspirational", "happiness"]
EXCLUDED = "death,fear"
# The categories are loose, so quotes with these words are skipped too.
HEAVY = re.compile(
    r"\b(?:die[ds]?|dying|dead|death|deaths|kill\w*|suicid\w*|graves?|graveyards?|funeral\w*|murder\w*|"
    r"blood\w*|corpse\w*|war|wars|hell|hate[ds]?|hatred|despair\w*|hopeless\w*|worthless\w*|"
    r"weapon\w*|guns?|sins?|sinners?)\b", re.IGNORECASE)
MAX_LENGTH = 280
TRIES = 4
TIMEOUT = 8
RETRY_AFTER = datetime.timedelta(minutes=10)


def api_key():
    key = os.environ.get("API_NINJAS_KEY", "").strip()
    if key:
        return key
    try:
        with open(ROOT / ".env", encoding="utf-8") as f:
            for line in f:
                name, _, value = line.partition("=")
                if name.strip() == "API_NINJAS_KEY":
                    return value.strip().strip("'\"")
    except FileNotFoundError:
        pass
    return None


def tls_context():
    """certifi's certificates, for Python from python.org, which has none by default."""
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def fetch(key, category):
    """A random quote in category, or None if it doesn't suit."""
    params = urllib.parse.urlencode({"categories": category, "exclude_categories": EXCLUDED})
    request = urllib.request.Request(f"{API}?{params}", headers={"X-Api-Key": key})
    with urllib.request.urlopen(request, timeout=TIMEOUT, context=tls_context()) as response:
        results = json.load(response)
    if not isinstance(results, list) or not results or not isinstance(results[0], dict):
        return None
    found = results[0]
    text = str(found.get("quote") or "").strip()
    author = str(found.get("author") or "").strip()
    if not text or len(text) > MAX_LENGTH or HEAVY.search(text):
        return None
    return {"quote": text, "author": author or None, "work": str(found.get("work") or "").strip() or None}


class Quotes:
    def __init__(self, key=None, fetch=fetch, today=datetime.date.today, now=datetime.datetime.now):
        self._key = key  # None: look for API_NINJAS_KEY, until it's found
        self._fetch = fetch
        self._today = today
        self._now = now
        self._lock = threading.Lock()
        self._day = None
        self._quotes = {}  # username -> quote, for self._day only
        self._failed_at = None

    @property
    def key(self):
        if self._key is None:
            found = api_key()
            if found:
                self._key = found
            return found
        return self._key

    def for_user(self, username):
        """Today's quote for username, or None if there's no key or the API can't be reached."""
        key = self.key
        if not key:
            return None
        with self._lock:
            today = self._today()
            if today != self._day:
                self._day, self._quotes = today, {}
            if username in self._quotes:
                return self._quotes[username]
            if self._failed_at and self._now() - self._failed_at < RETRY_AFTER:
                return None
            quote = self._new_quote(key)
            if quote:
                self._quotes[username] = quote
            return quote

    def _new_quote(self, key):
        for _ in range(TRIES):
            try:
                quote = self._fetch(key, random.choice(CATEGORIES))
            except (urllib.error.URLError, OSError, ValueError) as e:
                log.warning("Couldn't get a quote from API Ninjas: %s", e)
                self._failed_at = self._now()
                return None
            if quote:
                self._failed_at = None
                return quote
        return None
