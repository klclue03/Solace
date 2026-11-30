import base64
import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque

SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**14, 8, 1
SALT_BYTES = 16
TOKEN_BYTES = 32
SESSION_DAYS = 30

MAX_FAILED_LOGINS = 5
LOCKOUT_SECONDS = 15 * 60


def _b64(data):
    return base64.b64encode(data).decode()


def _scrypt(password, salt, n, r, p):
    return hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, dklen=32)


def hash_password(password):
    salt = secrets.token_bytes(SALT_BYTES)
    digest = _scrypt(password, salt, SCRYPT_N, SCRYPT_R, SCRYPT_P)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${_b64(salt)}${_b64(digest)}"


def verify_password(password, stored):
    try:
        _, n, r, p, salt, digest = stored.split("$")
        actual = _scrypt(password, base64.b64decode(salt), int(n), int(r), int(p))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, base64.b64decode(digest))


DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


def new_token():
    return secrets.token_urlsafe(TOKEN_BYTES)


def token_digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


class LoginThrottle:
    def __init__(self, max_failures=MAX_FAILED_LOGINS, window=LOCKOUT_SECONDS):
        self.max_failures = max_failures
        self.window = window
        self._failures = defaultdict(deque)

    def _recent(self, username):
        failures = self._failures[username]
        cutoff = time.monotonic() - self.window
        while failures and failures[0] < cutoff:
            failures.popleft()
        return failures

    def blocked(self, username):
        return len(self._recent(username)) >= self.max_failures

    def failed(self, username):
        self._recent(username).append(time.monotonic())

    def succeeded(self, username):
        self._failures.pop(username, None)
