"""Shared inspection-time conversion; legacy records are never rewritten on read."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import os
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DEFAULT_TIMEZONE = os.getenv("FISH_OPERATOR_TIMEZONE", "Asia/Manila")


def operator_zone(name: str | None = None):
    name = name or DEFAULT_TIMEZONE
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, TypeError):
        # Windows may lack an IANA database. Manila has no current DST offset.
        if name == "Asia/Manila":
            return timezone(timedelta(hours=8), "Asia/Manila")
        if name in {"UTC", "Etc/UTC"}:
            return timezone.utc
        raise ValueError("Choose an available IANA timezone, such as Asia/Manila or UTC") from None


def parse_time(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def local_time(value: object, name: str | None = None) -> datetime | None:
    zone = operator_zone(name)
    parsed = parse_time(value)
    if parsed is None:
        return None
    # Unzoned legacy values have no recoverable offset. Use the server's
    # configured operator zone consistently, even if the display zone changes.
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=operator_zone())
    return parsed.astimezone(zone)


def utc_time(value: object) -> str | None:
    parsed = parse_time(value)
    if parsed is None:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=operator_zone())
    return parsed.astimezone(timezone.utc).isoformat(timespec="microseconds")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def local_date(value: object, name: str | None = None) -> str | None:
    parsed = local_time(value, name)
    return parsed.date().isoformat() if parsed else None
