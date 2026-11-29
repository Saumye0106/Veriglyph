"""Settings refuse to start with a missing or short key."""
import pytest

from app.core.config import Settings


def env(monkeypatch, jwt="j" * 40, signing="s" * 40):
    monkeypatch.setenv("VERIGLYPH_DATABASE_URL", "postgresql+psycopg://x@localhost/x")
    monkeypatch.setenv("VERIGLYPH_JWT_KEY", jwt)
    monkeypatch.setenv("VERIGLYPH_SIGNING_KEY", signing)


def test_good_keys_start(monkeypatch):
    env(monkeypatch)
    assert Settings.from_env().signing_key == "s" * 40


@pytest.mark.parametrize("signing", ["", "short"])
def test_missing_or_short_signing_key_fails_at_startup(monkeypatch, signing):
    """Regression: the app started without a signing key and only failed when someone released."""
    env(monkeypatch, signing=signing)
    with pytest.raises(RuntimeError, match="SIGNING_KEY"):
        Settings.from_env()


def test_a_private_key_alone_is_enough_to_start(monkeypatch):
    from app.services import signing
    private, _ = signing.generate_keypair()
    env(monkeypatch, signing="")
    monkeypatch.setenv("VERIGLYPH_SIGNING_PRIVATE_KEY", private)
    s = Settings.from_env()
    assert s.signing_private_key == private and s.signing_key == ""
