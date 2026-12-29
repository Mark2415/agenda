# 📪 Dibuat oleh Mark (github.com/Mark2415)
"""Time helpers. The database keeps UTC; people see and enter WIB."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

# Fixed offset: Windows has no built-in tz database, and WIB has no daylight saving.
WIB = timezone(timedelta(hours=7), "WIB")
DB_FORMAT = "%Y-%m-%d %H:%M:%S"


def utc_now(plus_minutes: int = 0) -> str:
    return (datetime.now(timezone.utc) + timedelta(minutes=plus_minutes)).strftime(DB_FORMAT)


def today() -> date:
    return datetime.now(WIB).date()


def parse_utc(value: str) -> datetime:
    return datetime.strptime(value, DB_FORMAT).replace(tzinfo=timezone.utc)


def to_wib(value: str | None) -> str:
    return parse_utc(value).astimezone(WIB).strftime("%d-%m-%Y %H:%M") if value else "-"
