"""TOTP multi-factor authentication for privileged users.

TOTP shared secrets are encrypted at rest with Fernet (AES-128-CBC + HMAC-SHA256)
using a dedicated key supplied as a Docker secret (``mfa_encryption_key``).
"""

from __future__ import annotations

import base64
import hashlib

import pyotp
from cryptography.fernet import Fernet

from app.config import get_settings


def _fernet() -> Fernet:
    # Derive a valid 32-byte Fernet key from the configured secret material.
    material = get_settings().secret("mfa_encryption_key").encode()
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(material).digest()))


def encrypt_secret(secret: str) -> str:
    return _fernet().encrypt(secret.encode()).decode()


def decrypt_secret(blob: str) -> str:
    return _fernet().decrypt(blob.encode()).decode()


def new_secret() -> str:
    return pyotp.random_base32()


def provisioning_uri(secret: str, email: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=email, issuer_name=get_settings().mfa_issuer)


def verify_code(secret: str, code: str) -> bool:
    code = (code or "").strip().replace(" ", "")
    if not code.isdigit():
        return False
    return pyotp.TOTP(secret).verify(code, valid_window=1)
