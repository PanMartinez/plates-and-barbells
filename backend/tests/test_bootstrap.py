"""First start: the user from settings and the initial import through the normal import path."""

import json
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.security import verify_password
from app.bootstrap import BootstrapError, run_first_start
from app.config import Settings
from app.models import Exercise, MealPlan, Program, User
from tests.conftest import PASSWORD, REPO


def count(db: Session, model: type) -> int:
    return db.scalar(select(func.count()).select_from(model)) or 0


def test_first_start_creates_user_and_imports_both_plans(db: Session, settings: Settings) -> None:
    user = run_first_start(db, settings)
    assert user is not None and user.timezone == "Europe/Warsaw"
    assert verify_password(user.password_hash, PASSWORD)
    assert user.initial_import_done_at is not None
    program = db.scalars(select(Program)).one()
    assert program.key == "strength_2027" and program.is_active
    assert db.scalars(select(MealPlan)).one().key == "weekly_menu_2650"


def test_second_start_changes_nothing(db: Session, settings: Settings) -> None:
    run_first_start(db, settings)
    db.scalars(select(Program)).one().name = "Renamed by me"
    db.flush()
    run_first_start(db, settings)
    assert count(db, User) == 1 and count(db, Program) == 1
    assert db.scalars(select(Program)).one().name == "Renamed by me"


def test_existing_user_is_not_changed_by_settings(db: Session, settings: Settings) -> None:
    run_first_start(db, settings)
    changed = settings.model_copy(update={"initial_email": "other@example.com"})
    assert run_first_start(db, changed).email == "lifter@example.com"


def test_no_credentials_means_no_user(db: Session, settings: Settings) -> None:
    bare = settings.model_copy(update={"initial_email": None, "initial_password": None})
    assert run_first_start(db, bare) is None
    assert count(db, User) == 0


def test_missing_files_skip_the_import_until_they_exist(
    db: Session, settings: Settings, tmp_path: Path
) -> None:
    empty = settings.model_copy(update={"initial_data_dir": tmp_path})
    user = run_first_start(db, empty)
    assert user.initial_import_done_at is None and count(db, Program) == 0
    for name in ("training-plan.json", "meal-plan.json"):
        (tmp_path / name).write_text((REPO / name).read_text())
    run_first_start(db, empty)
    assert count(db, Program) == 1 and count(db, Exercise) == 28


def test_an_invalid_initial_file_stops_startup(
    db: Session, settings: Settings, tmp_path: Path
) -> None:
    plan = json.loads((REPO / "training-plan.json").read_text())
    plan["weeks"] = 0
    (tmp_path / "training-plan.json").write_text(json.dumps(plan))
    (tmp_path / "meal-plan.json").write_text((REPO / "meal-plan.json").read_text())
    with pytest.raises(BootstrapError, match="weeks"):
        run_first_start(db, settings.model_copy(update={"initial_data_dir": tmp_path}))
