"""The pain and injury log: idempotent writes, one user's data only, and what an AI sees."""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import PainEntry, User
from app.services import ai

ENTRY = {"kind": "contusion", "body_area": " Left knee ", "severity": 4, "started_on": "2027-01-04"}


def test_log_heal_and_delete(client: TestClient, auth: dict[str, str], db: Session) -> None:
    first, second = uuid.uuid4(), uuid.uuid4()
    for _ in range(2):  # a resend changes nothing
        saved = client.put(f"/pains/{first}", json=ENTRY, headers=auth)
        assert saved.status_code == 200 and saved.json()["body_area"] == "Left knee"
    later = ENTRY | {"kind": "pain", "body_area": "Lower back", "started_on": "2027-01-10"}
    client.put(f"/pains/{second}", json=later, headers=auth)
    assert [e["id"] for e in client.get("/pains", headers=auth).json()] == [str(second), str(first)]

    client.put(f"/pains/{second}", json=later | {"healed_on": "2027-01-12"}, headers=auth)
    listed = client.get("/pains", headers=auth).json()
    assert [e["body_area"] for e in listed] == ["Left knee", "Lower back"]  # open ones first
    user = db.get_one(PainEntry, first).user_id
    log = ai.pain_log(db, db.get_one(User, user), open_only=True)
    assert log == [
        {
            "kind": "contusion",
            "body_area": "Left knee",
            "severity": 4,
            "started_on": "2027-01-04",
        }
    ]

    for _ in range(2):
        assert client.delete(f"/pains/{first}", headers=auth).status_code == 204
    assert len(client.get("/pains", headers=auth).json()) == 1


@pytest.mark.parametrize(
    "wrong",
    [
        {"severity": 11},
        {"body_area": "  "},
        {"kind": "curse"},
        {"healed_on": "2027-01-03"},
    ],
)
def test_entries_are_validated(client: TestClient, auth: dict[str, str], wrong: Any) -> None:
    body = ENTRY | wrong
    assert client.put(f"/pains/{uuid.uuid4()}", json=body, headers=auth).status_code == 422


def test_another_users_entry_is_out_of_reach(
    client: TestClient, auth: dict[str, str], db: Session
) -> None:
    stranger = User(email="stranger@example.com", password_hash="x", timezone="UTC")
    db.add(stranger)
    db.flush()
    entry = PainEntry(user_id=stranger.id, **{**ENTRY, "started_on": "2027-01-04"})
    db.add(entry)
    db.flush()
    assert client.get("/pains", headers=auth).json() == []
    assert client.put(f"/pains/{entry.id}", json=ENTRY, headers=auth).status_code == 404
    assert client.delete(f"/pains/{entry.id}", headers=auth).status_code == 204
    assert db.get(PainEntry, entry.id) is not None
