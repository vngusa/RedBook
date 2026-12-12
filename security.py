# -*- coding: utf-8 -*-
"""Хэширование паролей (PBKDF2-HMAC-SHA256 с солью) и коды подтверждения."""
import hashlib
import hmac
import os
import secrets

ITERATIONS = 200_000
ALGORITHM = "pbkdf2_sha256"


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)
    return f"{ALGORITHM}${ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, iterations, salt_hex, hash_hex = stored.split("$")
        if algorithm != ALGORITHM:
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                                     bytes.fromhex(salt_hex), int(iterations))
        return hmac.compare_digest(digest.hex(), hash_hex)
    except (ValueError, AttributeError):
        return False


def generate_code() -> str:
    """Шестизначный код подтверждения."""
    return f"{secrets.randbelow(1_000_000):06d}"
