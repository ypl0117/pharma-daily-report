from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo


def parse_report_date(value: str | None, timezone_name: str) -> date:
    if value:
        return date.fromisoformat(value)
    return datetime.now(ZoneInfo(timezone_name)).date()


def report_window(
    report_date: date,
    timezone_name: str,
    cutoff_time: str,
) -> tuple[datetime, datetime]:
    hour, minute = (int(part) for part in cutoff_time.split(":", 1))
    zone = ZoneInfo(timezone_name)
    end = datetime.combine(report_date, time(hour, minute), tzinfo=zone)
    start = end - timedelta(hours=24)
    return start.astimezone(timezone.utc), end.astimezone(timezone.utc)


def parse_rfc822(value: str) -> datetime | None:
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def parse_hkex_datetime(value: str) -> datetime | None:
    try:
        parsed = datetime.strptime(value.strip(), "%d/%m/%Y %H:%M")
    except (TypeError, ValueError):
        return None
    return parsed.replace(tzinfo=ZoneInfo("Asia/Hong_Kong")).astimezone(timezone.utc)


def display_time(value: datetime | None, timezone_name: str) -> str:
    if value is None:
        return "时间未知"
    zone = ZoneInfo(timezone_name)
    return value.astimezone(zone).strftime("%Y/%m/%d %H:%M %Z")


def display_window(start: datetime, end: datetime, timezone_name: str) -> str:
    zone = ZoneInfo(timezone_name)
    start_local = start.astimezone(zone)
    end_local = end.astimezone(zone)
    return f"{start_local:%Y-%m-%d %H:%M} - {end_local:%Y-%m-%d %H:%M} {end_local.tzname() or timezone_name}"
