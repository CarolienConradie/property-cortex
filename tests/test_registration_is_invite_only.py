"""
Registration is closed unless an operator opens it, for named addresses only.

`POST /api/v1/auth/register` carried no gate at all: no invite, no allowlist, no
feature flag. It read an email, a display name and a password, and created an
account. Any deployment reachable from a browser — including the one a public
demo link points people at — handed out accounts to whoever asked, and the
account it created was a real one in the real user table.

The fix is an allowlist that is empty by default, so the failure mode of
forgetting to configure it is "nobody can register" rather than "everybody can".
These tests exist because that default is the whole protection: a gate that
opens when its configuration is missing protects nothing.
"""

from __future__ import annotations

import pytest
from app.core.config import Settings, settings
from app.infrastructure.db.models.auth import User

REGISTER = "/api/v1/auth/register"


def body(email: str = "stranger@example.com") -> dict:
    return {"email": email, "display_name": "Stranger", "password": "a-long-enough-password"}


# ------------------------------------------------------- the default is closed


def test_the_allowlist_is_empty_by_default():
    """A Settings built with no environment at all invites nobody."""
    assert Settings(_env_file=None).invited_emails == frozenset()


def test_registration_is_refused_when_nobody_is_invited(client, monkeypatch):
    monkeypatch.setattr(settings, "registration_allowlist", "")
    response = client.post(REGISTER, json=body())
    assert response.status_code == 403
    assert "invitation only" in response.text


def test_a_refused_registration_creates_no_user(client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "registration_allowlist", "")
    client.post(REGISTER, json=body("ghost@example.com"))
    db_session.rollback()
    assert db_session.query(User).filter(User.email == "ghost@example.com").first() is None


# ------------------------------------------------------- only the named address


def test_an_address_not_on_the_list_is_refused(client, monkeypatch):
    monkeypatch.setattr(settings, "registration_allowlist", "invited@example.com")
    response = client.post(REGISTER, json=body("uninvited@example.com"))
    assert response.status_code == 403


def test_the_invited_address_is_accepted(client, monkeypatch):
    monkeypatch.setattr(settings, "registration_allowlist", "invited@example.com")
    response = client.post(REGISTER, json=body("invited@example.com"))
    assert response.status_code == 201


@pytest.mark.parametrize(
    "configured,attempted",
    [
        ("Invited@Example.com", "invited@example.com"),
        ("invited@example.com", "Invited@Example.COM"),
        (" invited@example.com , other@example.com ", "invited@example.com"),
    ],
)
def test_the_comparison_ignores_case_and_surrounding_space(
    client, monkeypatch, configured, attempted
):
    """
    An operator pasting an address from an email client should not be the
    difference between an invite working and not.
    """
    monkeypatch.setattr(settings, "registration_allowlist", configured)
    assert client.post(REGISTER, json=body(attempted)).status_code == 201


# ------------------------------------------------------- no account enumeration


def test_an_uninvited_address_cannot_discover_an_existing_account(client, db_session, monkeypatch):
    """
    The invite check runs before the duplicate-email lookup.

    Otherwise this endpoint answers "409 already registered" for addresses that
    hold an account and "403 not invited" for those that do not, which turns a
    closed registration form into an account-existence oracle for anyone who
    can post to it.
    """
    from app.core.auth import hash_password

    db_session.add(
        User(
            email="known@example.com",
            display_name="Known",
            password_hash=hash_password("whatever-it-is"),
        )
    )
    db_session.commit()
    monkeypatch.setattr(settings, "registration_allowlist", "")

    known = client.post(REGISTER, json=body("known@example.com"))
    unknown = client.post(REGISTER, json=body("nobody@example.com"))
    assert known.status_code == unknown.status_code == 403
    assert known.text == unknown.text
