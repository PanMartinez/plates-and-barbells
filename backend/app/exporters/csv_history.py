"""Export every logged set as CSV, one row per set, oldest first."""

import csv
import io
import uuid
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.exporters.base import ExportFile
from app.models import Program, SetLog, User, WorkoutSession

COLUMNS = [
    "session_id",
    "local_date",
    "session_started_at",
    "session_ended_at",
    "session_status",
    "program",
    "workout",
    "program_week",
    "exercise_id",
    "exercise",
    "set_number",
    "set_type",
    "weight",
    "units",
    "reps",
    "seconds",
    "rir",
    "performed_at",
]


class HistoryCsvExporter:
    name = "history-csv"
    media_type = "text/csv"

    def export(self, db: Session, user_id: uuid.UUID, **params: Any) -> ExportFile:
        user = db.get(User, user_id)
        tz = ZoneInfo(user.timezone if user else "UTC")
        rows = db.execute(
            select(SetLog, WorkoutSession, Program)
            .join(WorkoutSession, SetLog.session_id == WorkoutSession.id)
            .outerjoin(Program, WorkoutSession.program_id == Program.id)
            .where(SetLog.user_id == user_id)
            .options(joinedload(SetLog.exercise))
            .order_by(WorkoutSession.started_at, SetLog.performed_at, SetLog.set_number)
        ).all()

        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(COLUMNS)
        for set_log, session, program in rows:
            writer.writerow(
                [
                    session.id,
                    session.started_at.astimezone(tz).date().isoformat(),
                    session.started_at.isoformat(),
                    session.ended_at.isoformat() if session.ended_at else "",
                    session.status.value,
                    program.key if program else "",
                    session.template_name,
                    session.program_week,
                    set_log.exercise.key,
                    set_log.exercise.name,
                    set_log.set_number,
                    set_log.set_type.value,
                    "" if set_log.weight is None else format(set_log.weight.normalize(), "f"),
                    program.units.value if program else "",
                    "" if set_log.reps is None else set_log.reps,
                    "" if set_log.seconds is None else set_log.seconds,
                    "" if set_log.rir is None else set_log.rir,
                    set_log.performed_at.isoformat(),
                ]
            )
        return ExportFile("training-history.csv", self.media_type, buffer.getvalue().encode())
