"""Signatures for release packages: Ed25519 when a private key is configured, otherwise the older shared-key HMAC.

With Ed25519 only the private key can sign, and anyone holding the public key can check a package without being able
to forge one. A verifier-only deployment needs just VERIGLYPH_SIGNING_PUBLIC_KEY. Keys are 32 raw bytes in base64.
Packages already signed with HMAC keep verifying as long as VERIGLYPH_SIGNING_KEY is set. Still not a qualified
electronic signature (docs/SECURITY.md).
"""
from __future__ import annotations

import base64
import hashlib
import hmac

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from app.core.config import Settings

HMAC_ALG = "HMAC-SHA256"
ED_ALG = "Ed25519"
_RAW = {"encoding": serialization.Encoding.Raw}


def generate_keypair() -> tuple[str, str]:
    """(private, public), each 32 raw bytes in base64."""
    priv = Ed25519PrivateKey.generate()
    private = priv.private_bytes(**_RAW, format=serialization.PrivateFormat.Raw,
                                 encryption_algorithm=serialization.NoEncryption())
    public = priv.public_key().public_bytes(**_RAW, format=serialization.PublicFormat.Raw)
    return base64.b64encode(private).decode(), base64.b64encode(public).decode()


def _private(settings: Settings) -> Ed25519PrivateKey | None:
    if not settings.signing_private_key:
        return None
    return Ed25519PrivateKey.from_private_bytes(base64.b64decode(settings.signing_private_key))


def _public(settings: Settings) -> Ed25519PublicKey | None:
    priv = _private(settings)
    if priv is not None:
        return priv.public_key()
    if settings.signing_public_key:
        return Ed25519PublicKey.from_public_bytes(base64.b64decode(settings.signing_public_key))
    return None


def key_id(public: Ed25519PublicKey) -> str:
    return hashlib.sha256(public.public_bytes(**_RAW, format=serialization.PublicFormat.Raw)).hexdigest()[:16]


def can_sign(settings: Settings) -> bool:
    return bool(settings.signing_private_key) or len(settings.signing_key) >= 32


def sign(settings: Settings, content_hash: str) -> dict[str, str]:
    """The signature block that goes into the manifest."""
    priv = _private(settings)
    if priv is not None:
        return {"alg": ED_ALG, "value": base64.b64encode(priv.sign(content_hash.encode())).decode(),
                "key_id": key_id(priv.public_key())}
    return {"alg": HMAC_ALG, "value": hmac.new(settings.signing_key.encode(), content_hash.encode(),
                                               hashlib.sha256).hexdigest()}


def check(settings: Settings, content_hash: str, block: dict) -> bool:
    alg, value = block.get("alg"), block.get("value", "")
    if alg == ED_ALG:
        public = _public(settings)
        if public is None or block.get("key_id") != key_id(public):
            return False
        try:
            public.verify(base64.b64decode(value), content_hash.encode())
        except (InvalidSignature, ValueError):
            return False
        return True
    if alg == HMAC_ALG:
        expected = hmac.new(settings.signing_key.encode(), content_hash.encode(), hashlib.sha256).hexdigest()
        return bool(settings.signing_key) and hmac.compare_digest(value, expected)
    return False
