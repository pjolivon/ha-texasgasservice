"""Shared date parsing for Texas Gas Service."""
from __future__ import annotations

from datetime import datetime, timezone


def parse_date_value(value):
    """Best-effort: the JS only shows dates passed through a date-format
    helper, never the raw shape. Try ISO first, then epoch milliseconds.

    Always returns a timezone-aware (UTC) datetime, or None, so results stay
    comparable across mixed epoch/ISO responses.
    """
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(value / 1000 if value > 1e12 else value, tz=timezone.utc)
        except (ValueError, OSError):
            return None
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
        return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)
    return None
