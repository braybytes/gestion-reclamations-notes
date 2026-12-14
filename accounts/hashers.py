"""Hasher for server-generated temporary passwords."""

from django.contrib.auth.hashers import PBKDF2PasswordHasher

TEMPORARY_HASHER = "pbkdf2_sha256_tmp"


class TemporaryPasswordHasher(PBKDF2PasswordHasher):
    """PBKDF2 with fewer iterations, only for random one-time passwords.

    Those passwords are 12 random characters out of 56 (~70 bits of entropy), so the
    work factor is not what protects them. Django rehashes them with the preferred
    hasher at the first successful login, and the user must change them immediately.
    """

    algorithm = TEMPORARY_HASHER
    iterations = 5_000
