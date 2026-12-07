"""Minimal 5-field cron parser (minute hour day month weekday), evaluated in UTC."""

from datetime import datetime, timedelta

_RANGES = ((0, 59), (0, 23), (1, 31), (1, 12), (0, 7))


def _field(text: str, low: int, high: int) -> set[int]:
    result: set[int] = set()
    for part in text.split(","):
        base, _, step_text = part.partition("/")
        step = int(step_text) if step_text else 1
        if base == "*":
            start, end = low, high
        elif "-" in base:
            start, end = (int(x) for x in base.split("-", 1))
        else:
            start = int(base)
            end = high if step_text else start
        if step < 1 or start < low or end > high or start > end:
            raise ValueError(f"invalid cron field: {text}")
        result.update(range(start, end + 1, step))
    return result


def parse(expression: str) -> list[set[int]]:
    parts = expression.split()
    if len(parts) != 5:
        raise ValueError("cron expression needs 5 fields")
    fields = [_field(p, lo, hi) for p, (lo, hi) in zip(parts, _RANGES, strict=True)]
    fields[4] = {d % 7 for d in fields[4]}  # 0 and 7 are both Sunday
    return fields


def next_run(expression: str, after: datetime) -> datetime:
    minutes, hours, days, months, weekdays = parse(expression)
    parts = expression.split()
    day_any, weekday_any = parts[2] == "*", parts[4] == "*"
    start = after.replace(second=0, microsecond=0) + timedelta(minutes=1)
    day = start.replace(hour=0, minute=0)
    for _ in range(366 * 5):
        if day.month in months:
            dom = day.day in days
            dow = (day.isoweekday() % 7) in weekdays
            matches = (dom and dow) if (day_any or weekday_any) else (dom or dow)
            if matches:
                for hour in sorted(hours):
                    for minute in sorted(minutes):
                        candidate = day.replace(hour=hour, minute=minute)
                        if candidate >= start:
                            return candidate
        day += timedelta(days=1)
    raise ValueError("cron expression never matches")
