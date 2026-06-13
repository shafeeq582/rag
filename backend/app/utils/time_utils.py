"""
Timestamp and duration formatting utilities.
"""


def seconds_to_timestamp(seconds: float) -> str:
    """
    Convert a float seconds value to a human-readable timestamp string.

    Examples:
        143.5  → "02:23"
        3725.0 → "01:02:05"
        45.0   → "00:45"
    """
    if seconds < 0:
        seconds = 0.0

    total_seconds = int(seconds)
    hours = total_seconds // 3600
    minutes = (total_seconds % 3600) // 60
    secs = total_seconds % 60

    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def timestamp_to_seconds(ts: str) -> float:
    """
    Parse a timestamp string into total seconds.

    Accepts:
        "MM:SS"       → float seconds
        "HH:MM:SS"    → float seconds

    Examples:
        "02:23"       → 143.0
        "01:02:05"    → 3725.0
    """
    parts = ts.strip().split(":")
    if len(parts) == 2:
        minutes, secs = parts
        return int(minutes) * 60 + float(secs)
    elif len(parts) == 3:
        hours, minutes, secs = parts
        return int(hours) * 3600 + int(minutes) * 60 + float(secs)
    raise ValueError(f"Unrecognized timestamp format: '{ts}'")


def format_duration(seconds: float) -> str:
    """
    Format a duration in seconds as a human-readable string.

    Examples:
        45     → "45 seconds"
        125    → "2 minutes 5 seconds"
        3725   → "1 hour 2 minutes 5 seconds"
        7200   → "2 hours"
    """
    if seconds < 0:
        seconds = 0.0

    total = int(seconds)
    hours = total // 3600
    minutes = (total % 3600) // 60
    secs = total % 60

    parts = []
    if hours:
        parts.append(f"{hours} hour{'s' if hours != 1 else ''}")
    if minutes:
        parts.append(f"{minutes} minute{'s' if minutes != 1 else ''}")
    if secs or not parts:
        parts.append(f"{secs} second{'s' if secs != 1 else ''}")

    return " ".join(parts)
