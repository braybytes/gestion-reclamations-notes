"""Random initial passwords: shown once, never stored in clear, never sent."""

import secrets

from django.contrib.auth.hashers import make_password

from .hashers import TEMPORARY_HASHER

# No look-alike characters (0/O, 1/l/I).
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"
LENGTH = 12


def generate_password(length: int = LENGTH) -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(length))


def assign_temporary_password(user) -> str:
    """Set a new random password on ``user`` (not saved) and return it in clear."""
    password = generate_password()
    user.password = make_password(password, hasher=TEMPORARY_HASHER)
    user.must_change_password = True
    return password
