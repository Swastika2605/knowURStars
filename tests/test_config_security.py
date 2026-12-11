import pytest
from pydantic import ValidationError

from backend.config import Settings, resolve_secret_key


def test_development_uses_a_fresh_ephemeral_secret_for_missing_or_example_keys():
    generated = resolve_secret_key("development", "")
    generated_again = resolve_secret_key(
        "development", "change-this-to-a-secure-random-64-char-secret-in-production"
    )

    assert len(generated) >= 32
    assert len(generated_again) >= 32
    assert generated != generated_again
    assert not generated.startswith("dev-")


@pytest.mark.parametrize("app_env", ["production", "staging", "test"])
@pytest.mark.parametrize(
    "configured_key",
    [
        "",
        "short-key",
        "dev-knowurstars-secret-key-override-in-production-env",
        "DEV-knowurstars-secret-key-override-in-production-env",
        "change-this-to-a-secure-random-64-char-secret-in-production",
    ],
)
def test_non_development_rejects_missing_weak_or_example_secret_keys(app_env, configured_key):
    with pytest.raises(RuntimeError, match="unique random value"):
        resolve_secret_key(app_env, configured_key)


def test_non_development_accepts_a_configured_strong_secret():
    secret = "a-unique-random-secret-with-at-least-32-characters"
    assert resolve_secret_key("production", secret) == secret


def test_jwt_algorithm_is_restricted_to_hs256():
    assert Settings().JWT_ALGORITHM == "HS256"
    with pytest.raises(ValidationError):
        Settings(JWT_ALGORITHM="RS256")
