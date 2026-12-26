"""Shared by the services."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from app.models import User


class NotFoundError(LookupError):
    pass


class ConflictError(ValueError):
    pass


def local_date(user: User, moment: datetime) -> date:
    return moment.astimezone(ZoneInfo(user.timezone)).date()
