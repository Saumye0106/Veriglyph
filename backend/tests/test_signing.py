"""Release signatures: Ed25519 signs and verifies, a different key cannot pass, HMAC packages still verify."""
import dataclasses

from app.core.config import Settings
from app.services import signing

BASE = Settings(database_url="", jwt_key="k" * 40, signing_key="")
H = "ab" * 32


def with_keys(private="", public="", hmac_key=""):
    return dataclasses.replace(BASE, signing_private_key=private, signing_public_key=public, signing_key=hmac_key)


def test_ed25519_signature_verifies_with_the_public_key_alone():
    private, public = signing.generate_keypair()
    block = signing.sign(with_keys(private=private), H)
    assert block["alg"] == "Ed25519" and block["key_id"]
    verifier = with_keys(public=public)                       # cannot sign, can check
    assert signing.check(verifier, H, block) is True
    assert signing.can_sign(verifier) is False
    assert signing.check(verifier, "cd" * 32, block) is False          # another hash


def test_a_signature_from_another_key_is_refused():
    mine, my_public = signing.generate_keypair()
    other, _ = signing.generate_keypair()
    forged = signing.sign(with_keys(private=other), H)
    assert signing.check(with_keys(public=my_public), H, forged) is False
    assert signing.check(with_keys(public=my_public), H, {**signing.sign(with_keys(private=mine), H), "value": "AA=="}) is False


def test_hmac_packages_still_verify_and_need_the_shared_key():
    s = with_keys(hmac_key="s" * 40)
    block = signing.sign(s, H)
    assert block["alg"] == "HMAC-SHA256" and signing.check(s, H, block) is True
    assert signing.check(with_keys(), H, block) is False                # no key configured: cannot confirm
    assert signing.check(s, H, {"alg": "none", "value": ""}) is False
