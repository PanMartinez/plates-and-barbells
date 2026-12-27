"""Login, the failed-login limit, token lifetime, revocation and personal access tokens."""

from contextlib import nullcontext
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import cli
from app.auth.rate_limit import LoginLimiter
from app.auth.security import hash_token
from app.auth.service import TOUCH_INTERVAL, issue_token, normalize_email, resolve_token
from app.models import AuthToken, User
from app.models.base import utcnow
from app.models.enums import TokenKind
from tests.conftest import PASSWORD


def login(client: TestClient, password: str = PASSWORD, email: str = "lifter@example.com") -> int:
    return client.post("/auth/login", json={"email": email, "password": password}).status_code


def test_login_returns_a_working_token(client: TestClient, user: User) -> None:
    response = client.post(
        "/auth/login", json={"email": "lifter@example.com", "password": PASSWORD}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["token"].startswith("pbs_")
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {body['token']}"})
    assert me.status_code == 200
    assert me.json()["email"] == "lifter@example.com"


def test_wrong_password_and_unknown_user(client: TestClient, user: User) -> None:
    assert login(client, "wrong") == 401
    assert login(client, email="nobody@example.com") == 401


def test_requests_without_a_valid_token_are_refused(client: TestClient, user: User) -> None:
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Bearer nope"}).status_code == 401
    assert client.get("/programs").status_code == 401


def test_only_the_token_hash_is_stored(client: TestClient, db: Session, user: User) -> None:
    token = client.post(
        "/auth/login", json={"email": "lifter@example.com", "password": PASSWORD}
    ).json()["token"]
    stored = db.scalars(select(AuthToken)).one()
    assert stored.token_hash == hash_token(token)
    assert token not in (stored.token_hash, stored.display_prefix)


def test_failed_logins_lock_out_after_five(client: TestClient, user: User) -> None:
    for _ in range(4):
        assert login(client, "wrong") == 401
    assert login(client, "wrong") == 401
    response = client.post(
        "/auth/login", json={"email": "lifter@example.com", "password": PASSWORD}
    )
    assert response.status_code == 429
    assert int(response.headers["Retry-After"]) > 0


def test_success_resets_the_failure_count(client: TestClient, user: User) -> None:
    for _ in range(4):
        login(client, "wrong")
    assert login(client) == 200
    for _ in range(4):
        login(client, "wrong")
    assert login(client) == 200


def test_limiter_window_and_lockout_expire() -> None:
    now = [0.0]
    limiter = LoginLimiter(3, window_seconds=60, lockout_seconds=300, clock=lambda: now[0])
    key = limiter.key("1.2.3.4", " Lifter ")
    assert key == limiter.key("1.2.3.4", "lifter")
    limiter.record_failure(key)
    limiter.record_failure(key)
    now[0] = 61  # the first two fall out of the window
    limiter.record_failure(key)
    assert limiter.retry_after(key) == 0
    limiter.record_failure(key)
    limiter.record_failure(key)
    assert limiter.retry_after(key) > 0
    assert limiter.retry_after(limiter.key("5.6.7.8", "lifter")) == 0
    now[0] = 61 + 301
    assert limiter.retry_after(key) == 0


def test_logout_revokes_the_token(client: TestClient, auth: dict[str, str]) -> None:
    assert client.post("/auth/logout", headers=auth).status_code == 204
    assert client.get("/auth/me", headers=auth).status_code == 401


def test_session_token_expires_and_renews_with_use(db: Session, user: User) -> None:
    lifetime = timedelta(days=90)
    issued = issue_token(db, user, TokenKind.session, lifetime=lifetime)
    start = utcnow()
    later = start + timedelta(days=60)
    record = resolve_token(db, issued.token, lifetime, now=later)
    assert record is not None and record.expires_at == later + lifetime
    assert resolve_token(db, issued.token, lifetime, now=later + timedelta(days=91)) is None


def test_last_used_is_written_at_most_every_few_minutes(db: Session, user: User) -> None:
    issued = issue_token(db, user, TokenKind.personal)
    now = utcnow()
    resolve_token(db, issued.token, timedelta(days=90), now=now)
    resolve_token(db, issued.token, timedelta(days=90), now=now + TOUCH_INTERVAL / 2)
    assert issued.record.last_used_at == now
    assert issued.record.expires_at is None  # personal tokens do not renew or expire


def test_personal_access_tokens(client: TestClient, auth: dict[str, str]) -> None:
    created = client.post("/tokens", json={"name": "Claude connector"}, headers=auth)
    assert created.status_code == 201
    body = created.json()
    assert body["token"].startswith("pbp_") and body["expires_at"] is None
    pat = {"Authorization": f"Bearer {body['token']}"}
    assert client.get("/auth/me", headers=pat).status_code == 200

    listed = client.get("/tokens", headers=auth).json()
    assert [t["name"] for t in listed] == ["Claude connector"]
    assert "token" not in listed[0]

    assert client.delete(f"/tokens/{body['id']}", headers=auth).status_code == 204
    assert client.get("/auth/me", headers=pat).status_code == 401
    assert client.get("/tokens", headers=auth).json()[0]["revoked_at"] is not None


def test_login_tokens_cannot_be_deleted_as_personal_tokens(
    client: TestClient, db: Session, auth: dict[str, str]
) -> None:
    session_token = db.scalars(select(AuthToken)).one()
    assert client.delete(f"/tokens/{session_token.id}", headers=auth).status_code == 404


def test_cors_allows_only_the_configured_origin(client: TestClient) -> None:
    def preflight(origin: str) -> str | None:
        return client.options(
            "/auth/login",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization,content-type",
            },
        ).headers.get("access-control-allow-origin")

    assert preflight("https://app.example.com") == "https://app.example.com"
    assert preflight("https://evil.example.com") is None
    assert preflight("http://localhost:5173") is None  # not in development mode


def test_email_ignores_case_and_surrounding_spaces(client: TestClient, user: User) -> None:
    assert login(client, email=" Lifter@Example.com ") == 200


@pytest.mark.parametrize("value", ["demo", "a@b", "a b@example.com", "a@@example.com", "a@b..com"])
def test_normalize_email_refuses_what_is_not_an_address(value: str) -> None:
    with pytest.raises(ValueError, match="not an email address"):
        normalize_email(value)


def test_set_email_command(
    client: TestClient, db: Session, user: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "get_session_factory", lambda: lambda: nullcontext(db))
    user.email = "demo"  # a username from before email logins
    db.add(User(email="taken@example.com", password_hash="x", timezone="UTC"))
    db.flush()
    assert cli.set_email("demo", "not-an-address") == 1
    assert cli.set_email("nobody", "me@example.com") == 1
    assert cli.set_email("demo", "taken@example.com") == 1
    assert cli.set_email("demo", "Me@Example.com") == 0
    assert login(client, email="me@example.com") == 200
