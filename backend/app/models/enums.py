"""Enumerations shared by the database models and the plan-package formats."""

from enum import StrEnum


class Tracking(StrEnum):
    weight_reps = "weight_reps"
    bodyweight_reps = "bodyweight_reps"
    time = "time"


class Weekday(StrEnum):
    mon = "mon"
    tue = "tue"
    wed = "wed"
    thu = "thu"
    fri = "fri"
    sat = "sat"
    sun = "sun"

    @property
    def index(self) -> int:
        """Monday is 0, as in date.weekday()."""
        return list(Weekday).index(self)


class Units(StrEnum):
    kg = "kg"
    lb = "lb"


class LadderAdvance(StrEnum):
    manual = "manual"


class Progression(StrEnum):
    double = "double"


class TargetStatus(StrEnum):
    proposed = "proposed"
    accepted = "accepted"
    overridden = "overridden"


class TargetSource(StrEnum):
    rules = "rules"
    user = "user"
    ai = "ai"


class SessionStatus(StrEnum):
    in_progress = "in_progress"
    completed = "completed"
    abandoned = "abandoned"


class SetType(StrEnum):
    warmup = "warmup"
    working = "working"


class Soreness(StrEnum):
    none = "none"
    mild = "mild"
    strong = "strong"


class PainKind(StrEnum):
    pain = "pain"
    contusion = "contusion"
    strain = "strain"
    other = "other"


class TokenKind(StrEnum):
    session = "session"
    personal = "personal"
    # For an AI client: accepted by the MCP server and nowhere else.
    connector = "connector"


class NoteSource(StrEnum):
    user = "user"
    ai = "ai"


class ShoppingItemSource(StrEnum):
    manual = "manual"
    menu = "menu"
