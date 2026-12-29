# 📪 Dibuat oleh Mark (github.com/Mark2415)
"""Indonesian holidays from the public Google Calendar named in Plan_awal.md."""
from __future__ import annotations

import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from core.errors import AgendaError

URL = "https://calendar.google.com/calendar/ical/id.indonesian%23holiday%40group.v.calendar.google.com/public/basic.ics"
MAX_BYTES = 5_000_000
# How the feed marks a day that is only observed, in Indonesian and in English.
OBSERVED = ("perayaan", "observance")


@dataclass(frozen=True)
class Holiday:
    name: str
    day_off: bool  # False for days that are only observed, such as Easter Sunday


def fetch(url: str = URL, timeout: int = 5) -> dict[date, list[Holiday]]:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            text = response.read(MAX_BYTES).decode("utf-8")
        found = parse(text)
    except (OSError, ValueError) as e:
        raise AgendaError("Data hari libur tidak bisa diambil.") from e
    if not found:
        raise AgendaError("Data hari libur kosong.")
    return found


def parse(text: str) -> dict[date, list[Holiday]]:
    """Read the all-day events of an iCalendar file."""
    # A long line continues on the next one, which then starts with a space or tab.
    text = text.replace("\r\n", "\n").replace("\n ", "").replace("\n\t", "")
    found: dict[date, list[Holiday]] = {}
    event: dict[str, str] | None = None
    for line in text.split("\n"):
        if line == "BEGIN:VEVENT":
            event = {}
        elif line == "END:VEVENT" and event is not None:
            if "DTSTART" in event and event.get("SUMMARY"):
                _add(found, event)
            event = None
        elif event is not None:
            key, _, value = line.partition(":")
            event[key.split(";")[0]] = value
    return found


def _add(found: dict[date, list[Holiday]], event: dict[str, str]) -> None:
    start = _day(event["DTSTART"])
    # DTEND is the day after the last day.
    end = max(_day(event["DTEND"]), start + timedelta(days=1)) if "DTEND" in event else start + timedelta(days=1)
    holiday = Holiday(_unescape(event["SUMMARY"]), not event.get("DESCRIPTION", "").lower().startswith(OBSERVED))
    while start < end:
        names = found.setdefault(start, [])
        if holiday not in names:
            names.append(holiday)
        start += timedelta(days=1)


def _day(value: str) -> date:
    return datetime.strptime(value[:8], "%Y%m%d").date()


def _unescape(value: str) -> str:
    return value.replace("\\,", ",").replace("\\;", ";").replace("\\n", " ").replace("\\\\", "\\").strip()
