"""Session-safe helpers for the registration arithmetic challenge.

Flask's default session cookie is signed, not encrypted. Never store the
expected CAPTCHA answer in it. Store only a keyed digest bound to a random
nonce so a browser can read the cookie without learning the answer.
"""
import hashlib
import hmac
import secrets
import time

MIN_COMPLETION_SECONDS = 2.0
MAX_CHALLENGE_AGE_SECONDS = 600


def _secret_bytes(secret_key):
    if isinstance(secret_key, bytes):
        return secret_key
    return str(secret_key).encode("utf-8")


def make_captcha_digest(secret_key, nonce, answer):
    """Return a keyed digest; the answer itself is never stored in the session."""
    message = f"materialhub-registration-captcha:v1:{nonce}:{answer}".encode("utf-8")
    return hmac.new(_secret_bytes(secret_key), message, hashlib.sha256).hexdigest()


def issue_registration_captcha(session, secret_key, now=None):
    """Issue a fresh, varied arithmetic challenge and bind it to this session."""
    now = time.time() if now is None else float(now)
    operation = secrets.choice(("add", "subtract", "multiply"))

    if operation == "add":
        left = secrets.randbelow(30) + 11
        right = secrets.randbelow(20) + 3
        answer = left + right
        question = f"What is {left} + {right}?"
    elif operation == "subtract":
        left = secrets.randbelow(25) + 20
        right = secrets.randbelow(16) + 4
        answer = left - right
        question = f"What is {left} - {right}?"
    else:
        left = secrets.randbelow(7) + 3
        right = secrets.randbelow(7) + 3
        answer = left * right
        question = f"What is {left} × {right}?"

    nonce = secrets.token_urlsafe(24)
    session["captcha_nonce"] = nonce
    session["captcha_digest"] = make_captcha_digest(secret_key, nonce, answer)
    session["captcha_question"] = question
    session["captcha_issued_at"] = now
    return question


def verify_registration_captcha(session, submitted_answer, secret_key, now=None):
    """Validate answer, challenge age, and minimum human completion time."""
    now = time.time() if now is None else float(now)
    nonce = session.get("captcha_nonce")
    digest = session.get("captcha_digest")
    issued_at = session.get("captcha_issued_at")

    if not nonce or not digest or issued_at is None:
        return False

    try:
        age = now - float(issued_at)
    except (TypeError, ValueError):
        return False

    if age < MIN_COMPLETION_SECONDS or age > MAX_CHALLENGE_AGE_SECONDS:
        return False

    expected = make_captcha_digest(secret_key, nonce, submitted_answer)
    return hmac.compare_digest(str(digest), expected)


def clear_registration_captcha(session):
    """Remove all registration challenge material from the session."""
    for key in ("captcha_nonce", "captcha_digest", "captcha_question", "captcha_issued_at"):
        session.pop(key, None)
