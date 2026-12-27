"""Training module: exercise library, programs, templates, targets and the workout log."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Owned, str_enum
from app.models.enums import (
    LadderAdvance,
    NoteSource,
    PainKind,
    SessionStatus,
    SetType,
    TargetSource,
    TargetStatus,
    Tracking,
    Units,
    Weekday,
)

WEIGHT = Numeric(7, 2)
INCREMENT = Numeric(6, 3)
# For a slot whose plan does not say how long to rest.
DEFAULT_REST_SECONDS = 120


class Exercise(Owned, Base):
    """An entry in the user's exercise library, shared by all of their programs."""

    __tablename__ = "exercises"
    __table_args__ = (UniqueConstraint("user_id", "key"),)

    key: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(200))
    muscle_group: Mapped[str] = mapped_column(String(64))
    equipment: Mapped[str] = mapped_column(String(64))
    tracking: Mapped[Tracking] = mapped_column(str_enum(Tracking, "tracking"))
    unilateral: Mapped[bool] = mapped_column(Boolean, default=False)
    # In the unit of the program that uses it (kg or lb).
    increment: Mapped[Decimal] = mapped_column(INCREMENT, default=Decimal(0))
    # A bodyweight exercise that can take external load (vest, plate, band).
    loadable: Mapped[bool] = mapped_column(Boolean, default=False)
    note: Mapped[str | None] = mapped_column(Text)
    # Phase 2 seam: mapping to Garmin's exercise catalogue, for FIT export.
    garmin_category: Mapped[str | None] = mapped_column(String(64))
    garmin_name: Mapped[str | None] = mapped_column(String(64))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Program(Owned, Base):
    __tablename__ = "programs"
    __table_args__ = (
        UniqueConstraint("user_id", "key"),
        Index(
            "uq_programs_one_active_per_user",
            "user_id",
            unique=True,
            postgresql_where=text("is_active"),
        ),
        CheckConstraint("weeks >= 1", name="weeks_positive"),
    )

    key: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    start_date: Mapped[date] = mapped_column(Date)
    weeks: Mapped[int] = mapped_column(Integer)
    units: Mapped[Units] = mapped_column(str_enum(Units, "units"), default=Units.kg)
    # Validated by app.packages.training.TrainingRules before it is stored.
    rules: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    # List of {"name": ..., "prescription": ...}
    warmup: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)

    ladders: Mapped[list["Ladder"]] = relationship(
        back_populates="program", cascade="all, delete-orphan", order_by="Ladder.position"
    )
    templates: Mapped[list["WorkoutTemplate"]] = relationship(
        back_populates="program",
        cascade="all, delete-orphan",
        order_by="WorkoutTemplate.position",
    )


class Ladder(Owned, Base):
    """A slot whose exercise changes by stage. Each move is confirmed by hand."""

    __tablename__ = "ladders"
    __table_args__ = (UniqueConstraint("program_id", "key"),)

    program_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("programs.id", ondelete="CASCADE"))
    key: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(200))
    advance: Mapped[LadderAdvance] = mapped_column(
        str_enum(LadderAdvance, "ladder_advance"), default=LadderAdvance.manual
    )
    note: Mapped[str | None] = mapped_column(Text)
    position: Mapped[int] = mapped_column(Integer, default=0)
    # State, not plan: the stage number the user has confirmed. Kept across re-imports.
    current_stage: Mapped[int] = mapped_column(Integer, default=1)
    # When the user last moved, so pain from before the move does not suggest another one.
    stage_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    program: Mapped[Program] = relationship(back_populates="ladders")
    stages: Mapped[list["LadderStage"]] = relationship(
        back_populates="ladder", cascade="all, delete-orphan", order_by="LadderStage.stage"
    )


class LadderStage(Owned, Base):
    __tablename__ = "ladder_stages"
    __table_args__ = (UniqueConstraint("ladder_id", "stage"),)

    ladder_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ladders.id", ondelete="CASCADE"))
    stage: Mapped[int] = mapped_column(Integer)
    earliest_week: Mapped[int] = mapped_column(Integer, default=1)
    exercise_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("exercises.id", ondelete="RESTRICT"))
    optional: Mapped[bool] = mapped_column(Boolean, default=False)
    note: Mapped[str | None] = mapped_column(Text)

    ladder: Mapped[Ladder] = relationship(back_populates="stages")
    exercise: Mapped[Exercise] = relationship()


class WorkoutTemplate(Owned, Base):
    __tablename__ = "workout_templates"
    __table_args__ = (UniqueConstraint("program_id", "key"),)

    program_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("programs.id", ondelete="CASCADE"))
    key: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(200))
    weekday: Mapped[Weekday | None] = mapped_column(str_enum(Weekday, "weekday"))
    optional: Mapped[bool] = mapped_column(Boolean, default=False)
    position: Mapped[int] = mapped_column(Integer, default=0)

    program: Mapped[Program] = relationship(back_populates="templates")
    items: Mapped[list["TemplateItem"]] = relationship(
        back_populates="template",
        cascade="all, delete-orphan",
        order_by="TemplateItem.position",
    )


class TemplateItem(Owned, Base):
    """One slot of a workout: an exercise or a ladder, with its prescription."""

    __tablename__ = "template_items"
    __table_args__ = (
        UniqueConstraint("template_id", "key"),
        CheckConstraint("(exercise_id IS NULL) <> (ladder_id IS NULL)", name="exercise_xor_ladder"),
        CheckConstraint(
            "(seconds IS NULL) <> (rep_min IS NULL AND rep_max IS NULL)",
            name="reps_xor_seconds",
        ),
        CheckConstraint("rep_min IS NULL OR rep_min <= rep_max", name="rep_range_ordered"),
        CheckConstraint("sets >= 1", name="sets_positive"),
        CheckConstraint("rest_seconds BETWEEN 0 AND 900", name="rest_seconds_range"),
    )

    template_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workout_templates.id", ondelete="CASCADE"), index=True
    )
    # A stable key within the template, so targets survive a re-import of the same plan.
    key: Mapped[str] = mapped_column(String(64))
    position: Mapped[int] = mapped_column(Integer, default=0)
    exercise_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("exercises.id", ondelete="RESTRICT")
    )
    ladder_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ladders.id", ondelete="RESTRICT")
    )
    sets: Mapped[int] = mapped_column(SmallInteger)
    rep_min: Mapped[int | None] = mapped_column(SmallInteger)
    rep_max: Mapped[int | None] = mapped_column(SmallInteger)
    seconds: Mapped[int | None] = mapped_column(SmallInteger)
    # The rest timer after each set. 0 means no timer.
    rest_seconds: Mapped[int] = mapped_column(
        SmallInteger, default=DEFAULT_REST_SECONDS, server_default=text(str(DEFAULT_REST_SECONDS))
    )
    # Overrides the program's target RIR for this item.
    target_rir: Mapped[int | None] = mapped_column(SmallInteger)
    per_side: Mapped[bool] = mapped_column(Boolean, default=False)
    note: Mapped[str | None] = mapped_column(Text)

    template: Mapped[WorkoutTemplate] = relationship(back_populates="items")
    exercise: Mapped[Exercise | None] = relationship()
    ladder: Mapped[Ladder | None] = relationship()
    alternatives: Mapped[list["TemplateItemAlternative"]] = relationship(
        cascade="all, delete-orphan", order_by="TemplateItemAlternative.position"
    )


class TemplateItemAlternative(Owned, Base):
    __tablename__ = "template_item_alternatives"
    __table_args__ = (UniqueConstraint("template_item_id", "exercise_id"),)

    template_item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("template_items.id", ondelete="CASCADE")
    )
    exercise_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("exercises.id", ondelete="RESTRICT"))
    position: Mapped[int] = mapped_column(Integer, default=0)

    exercise: Mapped[Exercise] = relationship()


class Target(Owned, Base):
    """What to do next time for one template item.

    At most one target per item is active: that is the one shown in the gym. An AI's suggestion
    waits next to it as pending and takes its place only when the user accepts it.
    """

    __tablename__ = "targets"
    __table_args__ = (
        Index(
            "uq_targets_one_active_per_item",
            "template_item_id",
            unique=True,
            postgresql_where=text("is_active"),
        ),
        Index(
            "uq_targets_one_pending_per_item",
            "template_item_id",
            unique=True,
            postgresql_where=text("is_pending"),
        ),
        CheckConstraint("NOT (is_active AND is_pending)", name="active_or_pending"),
    )

    template_item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("template_items.id", ondelete="CASCADE"), index=True
    )
    exercise_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("exercises.id", ondelete="RESTRICT"))
    # Null weight means "no target weight yet": the first entry becomes the baseline.
    weight: Mapped[Decimal | None] = mapped_column(WEIGHT)
    sets: Mapped[int] = mapped_column(SmallInteger)
    reps: Mapped[int | None] = mapped_column(SmallInteger)
    seconds: Mapped[int | None] = mapped_column(SmallInteger)
    status: Mapped[TargetStatus] = mapped_column(
        str_enum(TargetStatus, "target_status"), default=TargetStatus.proposed
    )
    source: Mapped[TargetSource] = mapped_column(str_enum(TargetSource, "target_source"))
    reason: Mapped[str] = mapped_column(Text, default="")
    based_on_session_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("workout_sessions.id", ondelete="SET NULL")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_pending: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    # Another exercise than the plan's, for one time only. The basis is then the last session
    # with this item, whatever was done in it.
    is_swap: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))

    exercise: Mapped[Exercise] = relationship()


class WorkoutSession(Owned, Base):
    """A performed workout. The id is generated by the client so offline writes are idempotent."""

    __tablename__ = "workout_sessions"

    program_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("programs.id", ondelete="SET NULL")
    )
    template_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("workout_templates.id", ondelete="SET NULL")
    )
    # Snapshot, so history reads correctly even if the template is later removed.
    template_name: Mapped[str] = mapped_column(String(200), default="")
    program_week: Mapped[int] = mapped_column(SmallInteger, default=1)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[SessionStatus] = mapped_column(
        str_enum(SessionStatus, "session_status"), default=SessionStatus.in_progress
    )

    sets: Mapped[list["SetLog"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="SetLog.performed_at",
    )
    report: Mapped["SessionReport | None"] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )
    notes: Mapped[list["Note"]] = relationship(
        cascade="all, delete-orphan", order_by="Note.created_at"
    )

    @property
    def exercises(self) -> list[Exercise]:
        """Every exercise that was done, archived ones too."""
        return list({s.exercise_id: s.exercise for s in self.sets}.values())


class SetLog(Owned, Base):
    __tablename__ = "set_logs"
    __table_args__ = (CheckConstraint("rir IS NULL OR (rir >= 0 AND rir <= 4)", name="rir_range"),)

    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workout_sessions.id", ondelete="CASCADE"), index=True
    )
    template_item_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("template_items.id", ondelete="SET NULL")
    )
    exercise_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("exercises.id", ondelete="RESTRICT"), index=True
    )
    set_number: Mapped[int] = mapped_column(SmallInteger)
    set_type: Mapped[SetType] = mapped_column(
        str_enum(SetType, "set_type"), default=SetType.working
    )
    weight: Mapped[Decimal | None] = mapped_column(WEIGHT)
    reps: Mapped[int | None] = mapped_column(SmallInteger)
    seconds: Mapped[int | None] = mapped_column(SmallInteger)
    # 0-3 as logged; 4 means "4 or more". Null means the question was skipped.
    rir: Mapped[int | None] = mapped_column(SmallInteger)
    performed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    session: Mapped[WorkoutSession] = relationship(back_populates="sets")
    exercise: Mapped[Exercise] = relationship()


class SessionReport(Owned, Base):
    __tablename__ = "session_reports"
    __table_args__ = (
        CheckConstraint("pain BETWEEN 0 AND 10", name="pain_range"),
        CheckConstraint("effort BETWEEN 1 AND 5", name="effort_range"),
        CheckConstraint("energy BETWEEN 1 AND 5", name="energy_range"),
        CheckConstraint("sleep BETWEEN 1 AND 5", name="sleep_range"),
        CheckConstraint(
            "pain_next_day IS NULL OR pain_next_day BETWEEN 0 AND 10", name="pain_next_day_range"
        ),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workout_sessions.id", ondelete="CASCADE"), unique=True
    )
    # Null when the report was skipped and only the next-day question was answered.
    pain: Mapped[int | None] = mapped_column(SmallInteger)
    effort: Mapped[int | None] = mapped_column(SmallInteger)
    energy: Mapped[int | None] = mapped_column(SmallInteger)
    sleep: Mapped[int | None] = mapped_column(SmallInteger)
    # {"legs": "mild", "back": "none", ...}
    soreness: Mapped[dict[str, str]] = mapped_column(JSONB, default=dict)
    note: Mapped[str | None] = mapped_column(Text)
    # Answered on a later day. A time without a value means the question was skipped.
    pain_next_day: Mapped[int | None] = mapped_column(SmallInteger)
    pain_next_day_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    session: Mapped[WorkoutSession] = relationship(back_populates="report")


class PainEntry(Owned, Base):
    """A pain, contusion or other injury the user logged. The id is generated by the client.

    A record only: it never changes a target by itself.
    """

    __tablename__ = "pain_entries"
    __table_args__ = (
        CheckConstraint("severity BETWEEN 0 AND 10", name="severity_range"),
        CheckConstraint("healed_on IS NULL OR healed_on >= started_on", name="healed_after_start"),
    )

    kind: Mapped[PainKind] = mapped_column(str_enum(PainKind, "pain_kind"))
    # Free text, such as "Left knee".
    body_area: Mapped[str] = mapped_column(String(64))
    severity: Mapped[int] = mapped_column(SmallInteger)
    started_on: Mapped[date] = mapped_column(Date)
    # Null while it is still there.
    healed_on: Mapped[date | None] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(Text)


class Note(Owned, Base):
    """A free-text note on a session or a program, written by the user or by an AI."""

    __tablename__ = "notes"

    session_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("workout_sessions.id", ondelete="CASCADE")
    )
    program_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("programs.id", ondelete="CASCADE")
    )
    source: Mapped[NoteSource] = mapped_column(str_enum(NoteSource, "note_source"))
    body: Mapped[str] = mapped_column(Text)
