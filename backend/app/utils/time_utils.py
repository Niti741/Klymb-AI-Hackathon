from typing import Optional


def minutes_to_hhmm(minute_of_day: Optional[int]) -> str:
    if minute_of_day is None:
        return "--:--"
    h = minute_of_day // 60
    m = minute_of_day % 60
    return f"{h:02d}:{m:02d}"


def format_slot(day: Optional[int], start_minute: Optional[int], end_minute: Optional[int]) -> str:
    if day is None or start_minute is None or end_minute is None:
        return "Unscheduled"
    return f"Day {day} · {minutes_to_hhmm(start_minute)}–{minutes_to_hhmm(end_minute)}"


def intervals_overlap(
    day_a: Optional[int],
    start_a: Optional[int],
    end_a: Optional[int],
    day_b: Optional[int],
    start_b: Optional[int],
    end_b: Optional[int],
) -> bool:
    if None in (day_a, start_a, end_a, day_b, start_b, end_b):
        return False
    if day_a != day_b:
        return False
    return start_a < end_b and start_b < end_a


def normalize_equipment(items) -> set[str]:
    if not items:
        return set()
    return {str(x).strip().lower() for x in items if str(x).strip()}

