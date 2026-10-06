"""The default signing key must not survive outside development.

`secret_key` defaulted to the literal "change-me-in-production" with nothing to
stop a deployment using it, and docker-compose passed no SECRET_KEY at all — so
`make deploy` signed every access and refresh token with a string published in
this repository.
"""

import pytest
from app.core.config import DEFAULT_SECRET_KEY, Environment, Settings


def _settings(**kwargs):
    return Settings(_env_file=None, **kwargs)


def test_development_may_use_the_default_key():
    """Local work must not need a secret before it can start."""
    settings = _settings(environment=Environment.DEVELOPMENT, secret_key=DEFAULT_SECRET_KEY)
    assert settings.secret_key == DEFAULT_SECRET_KEY


@pytest.mark.parametrize("environment", [Environment.STAGING, Environment.PRODUCTION])
def test_the_default_key_is_refused_outside_development(environment):
    with pytest.raises(ValueError) as refused:
        _settings(environment=environment, secret_key=DEFAULT_SECRET_KEY)
    assert "SECRET_KEY" in str(refused.value)


@pytest.mark.parametrize("environment", [Environment.STAGING, Environment.PRODUCTION])
def test_a_real_key_and_debug_off_is_accepted_anywhere(environment):
    # debug has to be passed explicitly: it defaults to True for local work,
    # and the validator refuses that outside development too.
    settings = _settings(environment=environment, secret_key="a" * 48, debug=False)
    assert settings.secret_key == "a" * 48
    assert settings.debug is False


def test_debug_is_refused_in_production():
    with pytest.raises(ValueError) as refused:
        _settings(environment=Environment.PRODUCTION, secret_key="a" * 48, debug=True)
    assert "debug" in str(refused.value).lower()
