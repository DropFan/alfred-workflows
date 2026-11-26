#!/usr/bin/python3
"""Configurable, dependency-free monthly calendar for Alfred 5."""

from __future__ import annotations

import calendar
import datetime as dt
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple


MIN_YEAR = 1900
MAX_YEAR = 9998


TEXT = {
    "en": {
        "months": (
            "",
            "January",
            "February",
            "March",
            "April",
            "May",
            "June",
            "July",
            "August",
            "September",
            "October",
            "November",
            "December",
        ),
        "weekdays": ("Su", "Mo", "Tu", "We", "Th", "Fr", "Sa"),
        "header": "{month} {year}",
        "navigate": "Use {keyword} < and {keyword} > to move between months",
        "today": "Today is shown in brackets",
        "week": "{start} - {end}  |  Enter to open this {view} in Calendar",
        "invalid": "Unable to understand the date",
        "examples": "Examples: {keyword}, {keyword} 8 2026, {keyword} aug 2026, {keyword} <",
    },
    "zh": {
        "months": (
            "",
            "一月",
            "二月",
            "三月",
            "四月",
            "五月",
            "六月",
            "七月",
            "八月",
            "九月",
            "十月",
            "十一月",
            "十二月",
        ),
        "weekdays": ("日", "一", "二", "三", "四", "五", "六"),
        "header": "{year} 年 {month}",
        "navigate": "使用 {keyword} < 和 {keyword} > 前后翻月",
        "today": "方括号表示今天，圆括号表示跨月日期",
        "week": "{start} 至 {end}  |  回车在系统日历中打开{view}",
        "invalid": "无法识别日期",
        "examples": "示例：{keyword}、{keyword} 8 2026、{keyword} 2026年8月、{keyword} <",
    },
}

VIEW_LABELS = {
    "en": {"day": "day", "week": "week", "month": "month"},
    "zh": {"day": "当天", "week": "该周", "month": "该月"},
}

APPLESCRIPT_VIEWS = {
    "day": "day view",
    "week": "week view",
    "month": "month view",
}


class QueryError(ValueError):
    """Raised when a calendar query cannot be parsed."""


def env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    keyword: str = "cal"
    first_weekday: int = calendar.SUNDAY
    language: str = "zh"
    calendar_view: str = "week"
    highlight_today: bool = True
    show_outside_days: bool = False

    @classmethod
    def from_environment(cls) -> "Settings":
        keyword = os.getenv("calendar_keyword", "cal").strip() or "cal"

        try:
            first_weekday = int(os.getenv("first_weekday", str(calendar.SUNDAY)))
        except ValueError:
            first_weekday = calendar.SUNDAY
        if first_weekday not in {calendar.MONDAY, calendar.SUNDAY}:
            first_weekday = calendar.SUNDAY

        language = os.getenv("language", "zh")
        if language not in TEXT:
            language = "zh"

        calendar_view = os.getenv("calendar_view", "week")
        if calendar_view not in APPLESCRIPT_VIEWS:
            calendar_view = "week"

        return cls(
            keyword=keyword,
            first_weekday=first_weekday,
            language=language,
            calendar_view=calendar_view,
            highlight_today=env_bool("highlight_today", True),
            show_outside_days=env_bool("show_outside_days", False),
        )


def month_aliases() -> Dict[str, int]:
    aliases: Dict[str, int] = {}
    for number in range(1, 13):
        aliases[str(number)] = number
        aliases[f"{number:02d}"] = number
        aliases[f"{number}月"] = number
        aliases[calendar.month_name[number].lower()] = number
        aliases[calendar.month_abbr[number].lower()] = number
        aliases[TEXT["zh"]["months"][number]] = number
    return aliases


MONTH_ALIASES = month_aliases()


def parse_month(value: str) -> int:
    normalized = value.strip().lower().rstrip(".")
    try:
        return MONTH_ALIASES[normalized]
    except KeyError as exc:
        raise QueryError(value) from exc


def parse_year(value: str) -> int:
    if not re.fullmatch(r"\d{4}", value):
        raise QueryError(value)
    year = int(value)
    if not MIN_YEAR <= year <= MAX_YEAR:
        raise QueryError(value)
    return year


def shift_month(year: int, month: int, offset: int) -> Tuple[int, int]:
    absolute_month = year * 12 + month - 1 + offset
    shifted_year, zero_based_month = divmod(absolute_month, 12)
    if not MIN_YEAR <= shifted_year <= MAX_YEAR:
        raise QueryError(str(shifted_year))
    return shifted_year, zero_based_month + 1


def parse_query(query: str, today: dt.date | None = None) -> Tuple[int, int]:
    today = today or dt.date.today()
    text = query.strip()
    offset = text.count(">") - text.count("<")
    text = text.replace(">", " ").replace("<", " ")
    text = text.replace("年", " ").strip()
    text = re.sub(r"\s+", " ", text)

    if not text:
        return shift_month(today.year, today.month, offset)

    iso_match = re.fullmatch(r"(\d{4})[-/](\d{1,2})", text)
    if iso_match:
        year = parse_year(iso_match.group(1))
        month = parse_month(iso_match.group(2))
        return shift_month(year, month, offset)

    parts = text.split()
    if len(parts) == 1:
        if re.fullmatch(r"\d{4}", parts[0]):
            year = parse_year(parts[0])
            month = today.month
        else:
            year = today.year
            month = parse_month(parts[0])
    elif len(parts) == 2:
        if re.fullmatch(r"\d{4}", parts[0]):
            year = parse_year(parts[0])
            month = parse_month(parts[1])
        else:
            month = parse_month(parts[0])
            year = parse_year(parts[1])
    else:
        raise QueryError(text)

    return shift_month(year, month, offset)


def ordered_weekdays(settings: Settings) -> Tuple[str, ...]:
    labels = TEXT[settings.language]["weekdays"]
    if settings.first_weekday == calendar.MONDAY:
        return labels[1:] + labels[:1]
    return labels


def day_cell(day: dt.date, month: int, today: dt.date, settings: Settings) -> str:
    in_month = day.month == month
    if not in_month and not settings.show_outside_days:
        return "    "
    if day == today and settings.highlight_today:
        return f"[{day.day:02d}]"
    if not in_month:
        return f"({day.day:02d})"
    return f" {day.day:02d} "


def build_items(
    query: str,
    today: dt.date | None = None,
    settings: Settings | None = None,
) -> List[Dict[str, Any]]:
    today = today or dt.date.today()
    settings = settings or Settings.from_environment()
    strings = TEXT[settings.language]
    year, month = parse_query(query, today)
    month_name = strings["months"][month]
    weeks = calendar.Calendar(settings.first_weekday).monthdatescalendar(year, month)
    view_label = VIEW_LABELS[settings.language][settings.calendar_view]

    items: List[Dict[str, Any]] = [
        {
            "uid": "calendar-header",
            "title": strings["header"].format(month=month_name, year=year),
            "subtitle": strings["navigate"].format(keyword=settings.keyword),
            "valid": False,
            "icon": {"path": "icon.png"},
        },
        {
            "uid": "calendar-weekdays",
            "title": " ".join(f" {name:^2} " for name in ordered_weekdays(settings)),
            "subtitle": strings["today"],
            "valid": False,
        },
    ]

    for week in weeks:
        week_start = week[0]
        week_end = week[-1]
        selected_day = next(day for day in week if day.month == month)
        items.append(
            {
                "uid": f"calendar-week-{week_start.isoformat()}",
                "title": " ".join(
                    day_cell(day, month, today, settings) for day in week
                ).rstrip(),
                "subtitle": strings["week"].format(
                    start=week_start.isoformat(),
                    end=week_end.isoformat(),
                    view=view_label,
                ),
                "arg": selected_day.isoformat(),
                "valid": True,
            }
        )

    return items


def emit_filter(query: str) -> int:
    settings = Settings.from_environment()
    strings = TEXT[settings.language]
    try:
        items = build_items(query, settings=settings)
    except QueryError:
        items = [
            {
                "uid": "calendar-error",
                "title": strings["invalid"],
                "subtitle": strings["examples"].format(keyword=settings.keyword),
                "valid": False,
                "icon": {"path": "icon.png"},
            }
        ]

    json.dump({"items": items}, sys.stdout, ensure_ascii=False)
    return 0


CALENDAR_APPLESCRIPT = r'''
on run argv
    set isoDate to item 1 of argv
    set oldDelimiters to AppleScript's text item delimiters
    set AppleScript's text item delimiters to "-"
    set dateParts to text items of isoDate
    set AppleScript's text item delimiters to oldDelimiters

    set targetDate to current date
    set day of targetDate to 1
    set year of targetDate to (item 1 of dateParts) as integer
    set month of targetDate to (item 2 of dateParts) as integer
    set day of targetDate to (item 3 of dateParts) as integer
    set time of targetDate to 12 * hours

    tell application "Calendar"
        activate
        switch view to __CALENDAR_VIEW__
        view calendar at targetDate
    end tell
end run
'''


def applescript_for_view(view: str) -> str:
    try:
        applescript_view = APPLESCRIPT_VIEWS[view]
    except KeyError as exc:
        raise RuntimeError(f"Unsupported Calendar view: {view}") from exc
    return CALENDAR_APPLESCRIPT.replace("__CALENDAR_VIEW__", applescript_view)


def open_date(value: str, settings: Settings | None = None) -> int:
    settings = settings or Settings.from_environment()
    try:
        selected_date = dt.date.fromisoformat(value)
    except ValueError as exc:
        raise QueryError(value) from exc

    if not os.path.isdir("/System/Applications/Calendar.app"):
        raise RuntimeError("Calendar.app is not installed")

    completed = subprocess.run(
        [
            "/usr/bin/osascript",
            "-e",
            applescript_for_view(settings.calendar_view),
            selected_date.isoformat(),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        message = completed.stderr.strip() or "Unable to open Calendar"
        raise RuntimeError(message)
    return 0


def self_test() -> int:
    today = dt.date(2026, 8, 7)
    english = Settings(language="en")
    chinese = Settings(
        first_weekday=calendar.MONDAY,
        language="zh",
        calendar_view="month",
        show_outside_days=True,
    )

    assert parse_query("", today) == (2026, 8)
    assert parse_query("aug 2026", today) == (2026, 8)
    assert parse_query("2026年8月", today) == (2026, 8)
    assert parse_query("2027-02", today) == (2027, 2)
    assert parse_query("<", today) == (2026, 7)
    assert parse_query(">>", today) == (2026, 10)
    assert parse_query("jan 2027 <", today) == (2026, 12)

    english_items = build_items("aug 2026", today, english)
    assert english_items[0]["title"] == "August 2026"
    assert english_items[2]["arg"] == "2026-08-01"
    assert any("[07]" in item["title"] for item in english_items)
    assert all(item.get("arg") for item in english_items[2:])

    chinese_items = build_items("2026年8月", today, chinese)
    assert chinese_items[0]["title"] == "2026 年 八月"
    assert chinese_items[1]["title"].strip().startswith("一")
    assert any("(27)" in item["title"] for item in chinese_items)
    assert "switch view to month view" in applescript_for_view("month")
    json.dumps({"items": chinese_items}, ensure_ascii=False)

    print("calendar workflow self-test: ok")
    return 0


def main(argv: List[str]) -> int:
    if not argv:
        print("Usage: calendar_workflow.py {filter|open|self-test}", file=sys.stderr)
        return 2

    command = argv[0]
    value = " ".join(argv[1:]).strip()
    try:
        if command == "filter":
            return emit_filter(value)
        if command == "open":
            return open_date(value)
        if command == "self-test":
            return self_test()
    except (QueryError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    print(f"Unknown command: {command}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
