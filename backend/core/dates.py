"""Helpers for resolving relative incident dates ("yesterday", "last Tuesday") to absolute ones."""
import re
from datetime import datetime

_YEAR_RE = re.compile(r"\b(19|20)\d{2}\b")


def date_instruction() -> str:
    """Prompt snippet giving the LLM today's date and the absolute-date rule."""
    today = datetime.now().strftime("%A, %B %d, %Y")
    return (
        f"TODAY'S DATE: {today}.\n"
        "DATE RULE: the datetime field must be an ABSOLUTE date, never relative. Convert words like "
        "'yesterday', 'last Tuesday', 'this morning' using today's date and write it like "
        "'November 17, 2026 at 2:00 PM' (omit the time if none was given).\n"
    )


def is_unresolved_datetime(value: str) -> bool:
    """True when a stored datetime has no year, i.e. it is still relative ('Yesterday around 2pm')."""
    return bool(value) and not _YEAR_RE.search(value)


def should_replace_datetime(existing: str, new: str) -> bool:
    """Replace a stored relative datetime with a newly extracted absolute one."""
    return is_unresolved_datetime(existing) and not is_unresolved_datetime(new)
