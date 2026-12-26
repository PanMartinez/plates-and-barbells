"""First start: create the Phase 1 user and import the initial plans.

The initial plans go through the same import code as any other package; there is no seed
script. The import runs once per user: after it, the plans are ordinary data.
"""

import json
import logging
from pathlib import Path

from sqlalchemy.orm import Session

from app.auth.service import ensure_initial_user
from app.config import Settings
from app.importers import ImportRejectedError, apply_import
from app.models import User
from app.models.base import utcnow

log = logging.getLogger(__name__)


class BootstrapError(RuntimeError):
    pass


def run_first_start(db: Session, settings: Settings) -> User | None:
    password = settings.initial_password.get_secret_value() if settings.initial_password else None
    user = ensure_initial_user(db, settings.initial_username, password, settings.initial_timezone)
    if user is None:
        log.warning("No user exists and INITIAL_USERNAME / INITIAL_PASSWORD are not set.")
        return None

    if user.initial_import_done_at is None:
        files = [
            ("training-plan", settings.initial_data_dir / settings.initial_training_plan),
            ("meal-plan", settings.initial_data_dir / settings.initial_meal_plan),
        ]
        missing = [str(path) for _, path in files if not path.is_file()]
        if missing:
            log.warning("Initial import skipped; files not found: %s", ", ".join(missing))
            db.commit()
            return user
        for fmt, path in files:
            _import_file(db, user, fmt, path)
        user.initial_import_done_at = utcnow()
        log.info("Imported the initial training plan and meal plan.")
    db.commit()
    return user


def _import_file(db: Session, user: User, fmt: str, path: Path) -> None:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise BootstrapError(f"{path} is not valid JSON: {exc}") from exc
    try:
        apply_import(db, user.id, raw, expected_format=fmt)
    except ImportRejectedError as exc:
        problems = "; ".join(f"{i.path}: {i.message}" for i in exc.outcome.errors)
        raise BootstrapError(f"{path} does not import: {problems}") from exc
