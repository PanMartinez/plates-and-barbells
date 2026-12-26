"""Settings as they arrive in production: from environment variables."""

import pytest

from app.config import Settings


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("", []),
        ("https://app.example.com", ["https://app.example.com"]),
        (
            "https://a.example.com/, https://b.example.com",
            ["https://a.example.com", "https://b.example.com"],
        ),
    ],
)
def test_cors_origins_from_the_environment(
    monkeypatch: pytest.MonkeyPatch, value: str, expected: list[str]
) -> None:
    monkeypatch.setenv("CORS_ORIGINS", value)
    assert Settings(_env_file=None).cors_origins == expected  # type: ignore[call-arg]
