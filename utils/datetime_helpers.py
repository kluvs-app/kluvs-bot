"""
Helpers for converting between user-supplied date/time strings and the
ISO 8601 scheduled_at timestamps stored by the API.
"""
from datetime import datetime, timezone

import pytz

_TIMEZONES = {name.lower(): name for name in pytz.common_timezones}
_SUGGESTED_TIMEZONES = ["US/Eastern", "US/Central", "US/Mountain", "US/Pacific", "Europe/London", "UTC"]


def find_timezone(name: str):
    """Returns the time zone's exact name, such as 'America/New_York', or None if it doesn't exist."""
    return _TIMEZONES.get(name.strip().lower().replace(" ", "_"))


def search_timezones(query: str) -> list:
    """Returns the names of the time zones that match, or a few common ones for an empty query."""
    query = query.strip().lower().replace(" ", "_")
    if not query:
        return _SUGGESTED_TIMEZONES
    return [name for key, name in _TIMEZONES.items() if query in key]


def parse_scheduled_at(date_str: str, time_str: str, timezone_name: str = "UTC") -> str:
    """Combines a 'YYYY-MM-DD' date and 'HH:MM' time in a time zone into a UTC scheduled_at ISO string."""
    local = datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M")
    return pytz.timezone(timezone_name).localize(local).astimezone(timezone.utc).isoformat()


def to_discord_timestamp(iso_str: str, style: str = "F") -> str:
    """Converts an ISO 8601 string into a Discord timestamp tag.

    Discord renders <t:epoch:style> client-side in each viewer's own
    local timezone, so this is the preferred way to show scheduled_at
    in embeds and messages.
    """
    dt = datetime.fromisoformat(iso_str)
    return f"<t:{int(dt.timestamp())}:{style}>"


def format_human_readable(iso_str: str) -> str:
    """Formats an ISO 8601 string as plain text, e.g. 'June 1, 2026 at 6:00 PM UTC'.

    Use this where Discord timestamp tags aren't rendered, such as
    autocomplete choice labels.
    """
    dt = datetime.fromisoformat(iso_str).astimezone(timezone.utc)
    return dt.strftime("%B %-d, %Y at %-I:%M %p UTC")
