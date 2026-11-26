#!/usr/bin/python3
"""Configurable, dependency-free monthly calendar for Alfred 5."""

from __future__ import annotations

import calendar
import datetime as dt
import functools
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple


MIN_YEAR = 1900
MAX_YEAR = 9998

LUNAR_START_YEAR = 1900
LUNAR_BASE_DATE = dt.date(1900, 1, 31)

# Year data for the traditional Chinese calendar. Bits 4-15 describe the
# twelve month lengths, bits 0-3 identify a leap month, and bit 16 describes
# the leap-month length. Keeping the data here avoids a runtime dependency.
LUNAR_YEAR_INFO = (
    0x04BD8, 0x04AE0, 0x0A570, 0x054D5, 0x0D260, 0x0D950, 0x16554, 0x056A0,
    0x09AD0, 0x055D2, 0x04AE0, 0x0A5B6, 0x0A4D0, 0x0D250, 0x1D255, 0x0B540,
    0x0D6A0, 0x0ADA2, 0x095B0, 0x14977, 0x04970, 0x0A4B0, 0x0B4B5, 0x06A50,
    0x06D40, 0x1AB54, 0x02B60, 0x09570, 0x052F2, 0x04970, 0x06566, 0x0D4A0,
    0x0EA50, 0x06E95, 0x05AD0, 0x02B60, 0x186E3, 0x092E0, 0x1C8D7, 0x0C950,
    0x0D4A0, 0x1D8A6, 0x0B550, 0x056A0, 0x1A5B4, 0x025D0, 0x092D0, 0x0D2B2,
    0x0A950, 0x0B557, 0x06CA0, 0x0B550, 0x15355, 0x04DA0, 0x0A5D0, 0x14573,
    0x052B0, 0x0A9A8, 0x0E950, 0x06AA0, 0x0AEA6, 0x0AB50, 0x04B60, 0x0AAE4,
    0x0A570, 0x05260, 0x0F263, 0x0D950, 0x05B57, 0x056A0, 0x096D0, 0x04DD5,
    0x04AD0, 0x0A4D0, 0x0D4D4, 0x0D250, 0x0D558, 0x0B540, 0x0B5A0, 0x195A6,
    0x095B0, 0x049B0, 0x0A974, 0x0A4B0, 0x0B27A, 0x06A50, 0x06D40, 0x0AF46,
    0x0AB60, 0x09570, 0x04AF5, 0x04970, 0x064B0, 0x074A3, 0x0EA50, 0x06B58,
    0x05AC0, 0x0AB60, 0x096D5, 0x092E0, 0x0C960, 0x0D954, 0x0D4A0, 0x0DA50,
    0x07552, 0x056A0, 0x0ABB7, 0x025D0, 0x092D0, 0x0CAB5, 0x0A950, 0x0B4A0,
    0x0BAA4, 0x0AD50, 0x055D9, 0x04BA0, 0x0A5B0, 0x15176, 0x052B0, 0x0A930,
    0x07954, 0x06AA0, 0x0AD50, 0x05B52, 0x04B60, 0x0A6E6, 0x0A4E0, 0x0D260,
    0x0EA65, 0x0D530, 0x05AA0, 0x076A3, 0x096D0, 0x04AFB, 0x04AD0, 0x0A4D0,
    0x1D0B6, 0x0D250, 0x0D520, 0x0DD45, 0x0B5A0, 0x056D0, 0x055B2, 0x049B0,
    0x0A577, 0x0A4B0, 0x0AA50, 0x1B255, 0x06D20, 0x0ADA0, 0x14B63, 0x09370,
    0x049F8, 0x04970, 0x064B0, 0x168A6, 0x0EA50, 0x06AA0, 0x1A6C4, 0x0AAE0,
    0x092E0, 0x0D2E3, 0x0C960, 0x0D557, 0x0D4A0, 0x0DA50, 0x05D55, 0x056A0,
    0x0A6D0, 0x055D4, 0x052D0, 0x0A9B8, 0x0A950, 0x0B4A0, 0x0B6A6, 0x0AD50,
    0x055A0, 0x0ABA4, 0x0A5B0, 0x052B0, 0x0B273, 0x06930, 0x07337, 0x06AA0,
    0x0AD50, 0x14B55, 0x04B60, 0x0A570, 0x054E4, 0x0D160, 0x0E968, 0x0D520,
    0x0DAA0, 0x16AA6, 0x056D0, 0x04AE0, 0x0A9D4, 0x0A2D0, 0x0D150, 0x0F252,
)
LUNAR_END_YEAR = LUNAR_START_YEAR + len(LUNAR_YEAR_INFO) - 1

LUNAR_MONTH_NAMES = (
    "",
    "正月",
    "二月",
    "三月",
    "四月",
    "五月",
    "六月",
    "七月",
    "八月",
    "九月",
    "十月",
    "冬月",
    "腊月",
)
LUNAR_LEAP_MONTH_NAMES = (
    "",
    "闰正",
    "闰二",
    "闰三",
    "闰四",
    "闰五",
    "闰六",
    "闰七",
    "闰八",
    "闰九",
    "闰十",
    "闰冬",
    "闰腊",
)
LUNAR_DAY_NAMES = (
    "",
    "初一",
    "初二",
    "初三",
    "初四",
    "初五",
    "初六",
    "初七",
    "初八",
    "初九",
    "初十",
    "十一",
    "十二",
    "十三",
    "十四",
    "十五",
    "十六",
    "十七",
    "十八",
    "十九",
    "二十",
    "廿一",
    "廿二",
    "廿三",
    "廿四",
    "廿五",
    "廿六",
    "廿七",
    "廿八",
    "廿九",
    "三十",
)
HEAVENLY_STEMS = tuple("甲乙丙丁戊己庚辛壬癸")
EARTHLY_BRANCHES = tuple("子丑寅卯辰巳午未申酉戌亥")
LUNAR_FESTIVALS = {
    (1, 1): "春节",
    (1, 15): "元宵",
    (5, 5): "端午",
    (7, 7): "七夕",
    (7, 15): "中元",
    (8, 15): "中秋",
    (9, 9): "重阳",
    (12, 8): "腊八",
}
LUNAR_FESTIVAL_ICONS = {
    "除夕": "🧨",
    "春节": "🧧",
    "元宵": "🏮",
    "端午": "🐉",
    "七夕": "💞",
    "中元": "🕯️",
    "中秋": "🌕",
    "重阳": "⛰️",
    "腊八": "🥣",
}

SOLAR_TERM_NAMES = (
    "小寒",
    "大寒",
    "立春",
    "雨水",
    "惊蛰",
    "春分",
    "清明",
    "谷雨",
    "立夏",
    "小满",
    "芒种",
    "夏至",
    "小暑",
    "大暑",
    "立秋",
    "处暑",
    "白露",
    "秋分",
    "寒露",
    "霜降",
    "立冬",
    "小雪",
    "大雪",
    "冬至",
)
SOLAR_TERM_ICONS = {
    "立春": "🌱",
    "雨水": "🌧️",
    "惊蛰": "⚡",
    "春分": "🌸",
    "清明": "🌿",
    "谷雨": "🌦️",
    "立夏": "🌳",
    "小满": "🌾",
    "芒种": "🚜",
    "夏至": "☀️",
    "小暑": "🌡️",
    "大暑": "🥵",
    "立秋": "🍃",
    "处暑": "🌤️",
    "白露": "💧",
    "秋分": "🍂",
    "寒露": "🌫️",
    "霜降": "🧊",
    "立冬": "🌬️",
    "小雪": "🌨️",
    "大雪": "❄️",
    "冬至": "🥟",
    "小寒": "🥶",
    "大寒": "🧤",
}
LUNAR_CELL_SPACE = "\u3000"
FIGURE_SPACE = "\u2007"
SOLAR_TERM_MINUTES = (
    0,
    21208,
    42467,
    63836,
    85337,
    107014,
    128867,
    150921,
    173149,
    195551,
    218072,
    240693,
    263343,
    285989,
    308563,
    331033,
    353350,
    375494,
    397447,
    419210,
    440795,
    462224,
    483532,
    504758,
)
SOLAR_TERM_BASE = dt.datetime(1900, 1, 6, 2, 5)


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
        "lunar_header": "Lunar {lunar}",
        "navigate": "Previous <    > Next",
        "today": "Today is shown in brackets",
        "outside": "; dates in parentheses are from adjacent months",
        "lunar": "; lunar dates align with weekdays; press ↩ to open the week",
        "lunar_unavailable": "; this month is outside the supported lunar date range",
        "week": "{start} - {end}  ·  ↩ Open this {view} in Calendar",
        "invalid": "Unable to understand the date",
        "examples": "Examples: {keyword}, {keyword} 8 2026, {keyword} <, {keyword} .",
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
        "header": "{year}年{month_number}月",
        "lunar_header": "农历{lunar}",
        "navigate": "上月 <　　> 下月",
        "today": "方括号表示今天",
        "outside": "，圆括号表示跨月日期",
        "lunar": "；副标题与日期列对齐；↩ 打开该周",
        "lunar_unavailable": "；该月超出农历数据支持范围",
        "week": "{start} 至 {end}  ·  ↩ 打开{view}",
        "invalid": "无法识别日期",
        "examples": "示例：{keyword}、{keyword} 8 2026、{keyword} <、{keyword} 。",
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


@dataclass(frozen=True)
class LunarDate:
    year: int
    month: int
    day: int
    is_leap_month: bool = False


def lunar_year_info(year: int) -> int:
    if not LUNAR_START_YEAR <= year <= LUNAR_END_YEAR:
        raise ValueError(f"Lunar year out of range: {year}")
    return LUNAR_YEAR_INFO[year - LUNAR_START_YEAR]


def lunar_leap_month(year: int) -> int:
    return lunar_year_info(year) & 0xF


def lunar_leap_days(year: int) -> int:
    if lunar_leap_month(year) == 0:
        return 0
    return 30 if lunar_year_info(year) & 0x10000 else 29


def lunar_month_days(year: int, month: int) -> int:
    if not 1 <= month <= 12:
        raise ValueError(f"Lunar month out of range: {month}")
    return 30 if lunar_year_info(year) & (0x10000 >> month) else 29


def lunar_year_days(year: int) -> int:
    info = lunar_year_info(year)
    days = 348
    mask = 0x8000
    while mask > 0x8:
        if info & mask:
            days += 1
        mask >>= 1
    return days + lunar_leap_days(year)


LUNAR_SUPPORTED_DAYS = sum(
    lunar_year_days(year) for year in range(LUNAR_START_YEAR, LUNAR_END_YEAR + 1)
)
LUNAR_LAST_DATE = LUNAR_BASE_DATE + dt.timedelta(days=LUNAR_SUPPORTED_DAYS - 1)


@functools.lru_cache(maxsize=4096)
def lunar_from_solar(day: dt.date) -> LunarDate:
    if not LUNAR_BASE_DATE <= day <= LUNAR_LAST_DATE:
        raise ValueError(f"Solar date outside lunar data range: {day.isoformat()}")

    offset = (day - LUNAR_BASE_DATE).days
    year = LUNAR_START_YEAR
    while year <= LUNAR_END_YEAR:
        days_in_year = lunar_year_days(year)
        if offset < days_in_year:
            break
        offset -= days_in_year
        year += 1

    month = 1
    leap_month = lunar_leap_month(year)
    is_leap_month = False
    while month <= 12:
        days_in_month = (
            lunar_leap_days(year)
            if is_leap_month
            else lunar_month_days(year, month)
        )
        if offset < days_in_month:
            break
        offset -= days_in_month

        if leap_month == month and not is_leap_month:
            is_leap_month = True
        else:
            if is_leap_month:
                is_leap_month = False
            month += 1

    return LunarDate(year, month, offset + 1, is_leap_month)


@functools.lru_cache(maxsize=256)
def solar_terms_for_year(year: int) -> Dict[dt.date, str]:
    if not LUNAR_START_YEAR <= year <= LUNAR_END_YEAR:
        return {}

    result: Dict[dt.date, str] = {}
    year_offset_ms = 31_556_925_974.7 * (year - LUNAR_START_YEAR)
    for name, minutes in zip(SOLAR_TERM_NAMES, SOLAR_TERM_MINUTES):
        moment = SOLAR_TERM_BASE + dt.timedelta(
            milliseconds=year_offset_ms + minutes * 60_000
        )
        result[moment.date()] = name
    return result


def lunar_event(day: dt.date) -> Tuple[str, str]:
    try:
        lunar = lunar_from_solar(day)
    except ValueError:
        return "", ""

    if not lunar.is_leap_month:
        festival = LUNAR_FESTIVALS.get((lunar.month, lunar.day))
        if festival:
            return LUNAR_FESTIVAL_ICONS[festival], festival
        if lunar.month == 12 and lunar.day == lunar_month_days(lunar.year, 12):
            return LUNAR_FESTIVAL_ICONS["除夕"], "除夕"

    solar_term = solar_terms_for_year(day.year).get(day)
    if solar_term:
        return SOLAR_TERM_ICONS[solar_term], solar_term

    return "", ""


def lunar_event_label(day: dt.date) -> str:
    icon, name = lunar_event(day)
    return f"{icon}{name}" if name else ""


def lunar_day_label(day: dt.date) -> str:
    try:
        lunar = lunar_from_solar(day)
    except ValueError:
        return ""

    if lunar.day == 1:
        if lunar.is_leap_month:
            return LUNAR_LEAP_MONTH_NAMES[lunar.month]
        return LUNAR_MONTH_NAMES[lunar.month]
    return LUNAR_DAY_NAMES[lunar.day]


def lunar_label(day: dt.date) -> str:
    return lunar_event_label(day) or lunar_day_label(day)


def lunar_year_name(year: int) -> str:
    """Return the traditional sexagenary name for a lunar year."""
    return HEAVENLY_STEMS[(year - 4) % 10] + EARTHLY_BRANCHES[(year - 4) % 12]


def lunar_month_summary(year: int, month: int) -> str:
    """Summarize all lunar years and months covered by a Gregorian month."""
    month_start = dt.date(year, month, 1)
    month_end = dt.date(year, month, calendar.monthrange(year, month)[1])
    start = max(month_start, LUNAR_BASE_DATE)
    end = min(month_end, LUNAR_LAST_DATE)
    if start > end:
        return ""

    lunar_months: List[Tuple[int, int, bool]] = []
    day = start
    while day <= end:
        lunar = lunar_from_solar(day)
        key = (lunar.year, lunar.month, lunar.is_leap_month)
        if not lunar_months or lunar_months[-1] != key:
            lunar_months.append(key)
        day += dt.timedelta(days=1)

    year_groups: List[Tuple[int, List[str]]] = []
    for lunar_year, lunar_month, is_leap_month in lunar_months:
        names = LUNAR_LEAP_MONTH_NAMES if is_leap_month else LUNAR_MONTH_NAMES
        month_name = names[lunar_month]
        if year_groups and year_groups[-1][0] == lunar_year:
            year_groups[-1][1].append(month_name)
        else:
            year_groups.append((lunar_year, [month_name]))

    return "至".join(
        f"{lunar_year_name(lunar_year)}年{'至'.join(month_names)}"
        for lunar_year, month_names in year_groups
    )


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
    show_lunar: bool = True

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
            show_lunar=env_bool("show_lunar", True),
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


def normalize_navigation_aliases(value: str) -> str:
    text = value.translate(
        str.maketrans({"，": "<", "《": "<", "。": ">", "》": ">"})
    )
    if re.fullmatch(r"[,.]+", text):
        return text.translate(str.maketrans({",": "<", ".": ">"}))
    text = re.sub(r"(?<!\S),(?!\S)", "<", text)
    return re.sub(r"(?<!\S)\.(?!\S)", ">", text)


def parse_query(query: str, today: dt.date | None = None) -> Tuple[int, int]:
    today = today or dt.date.today()
    text = normalize_navigation_aliases(query.strip())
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
        return f" {FIGURE_SPACE * 2} "
    if day == today and settings.highlight_today:
        return f"[{day.day:02d}]"
    if not in_month:
        return f"({day.day:02d})"
    return f" {day.day:02d} "


def lunar_week_text(
    week: List[dt.date], month: int, settings: Settings
) -> str:
    cells = []
    events = []
    for day in week:
        if day.month != month and not settings.show_outside_days:
            cells.append(LUNAR_CELL_SPACE * 3)
            continue
        event_icon, event_name = lunar_event(day)
        label = event_name or lunar_day_label(day)
        if not label:
            cells.append(LUNAR_CELL_SPACE * 3)
        else:
            cells.append(label + LUNAR_CELL_SPACE)

        if event_name:
            day_text = f"{day.day:02d}"
            if day.month != month:
                day_text = f"({day_text})"
            events.append(f"{day_text}{event_icon}")

    grid = "".join(cells).rstrip()
    if not grid:
        return ""
    text = f" {grid}"
    if events:
        text += "　｜ " + " · ".join(events)
    return text


def month_overlaps_lunar_range(year: int, month: int) -> bool:
    month_start = dt.date(year, month, 1)
    month_end = dt.date(year, month, calendar.monthrange(year, month)[1])
    return month_start <= LUNAR_LAST_DATE and month_end >= LUNAR_BASE_DATE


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
    header_title = strings["header"].format(
        month=month_name,
        month_number=month,
        year=year,
    )
    if settings.show_lunar:
        lunar_header = lunar_month_summary(year, month)
        if lunar_header:
            header_title += " · " + strings["lunar_header"].format(
                lunar=lunar_header
            )
    weeks = calendar.Calendar(settings.first_weekday).monthdatescalendar(year, month)
    view_label = VIEW_LABELS[settings.language][settings.calendar_view]
    calendar_hint = strings["today"]
    if settings.show_outside_days:
        calendar_hint += strings["outside"]
    if settings.show_lunar:
        calendar_hint += (
            strings["lunar"]
            if month_overlaps_lunar_range(year, month)
            else strings["lunar_unavailable"]
        )

    items: List[Dict[str, Any]] = [
        {
            "uid": "calendar-header",
            "title": header_title,
            "subtitle": strings["navigate"].format(keyword=settings.keyword),
            "valid": False,
            "icon": {"path": "icon.png"},
        },
        {
            "uid": "calendar-weekdays",
            "title": " ".join(f" {name:^2} " for name in ordered_weekdays(settings)),
            "subtitle": calendar_hint,
            "valid": False,
        },
    ]

    for week in weeks:
        week_start = week[0]
        week_end = week[-1]
        selected_day = next(day for day in week if day.month == month)
        subtitle = strings["week"].format(
            start=week_start.isoformat(),
            end=week_end.isoformat(),
            view=view_label,
        )
        if settings.show_lunar:
            lunar_text = lunar_week_text(week, month, settings)
            if lunar_text:
                subtitle = lunar_text
        items.append(
            {
                "title": " ".join(
                    day_cell(day, month, today, settings) for day in week
                ).rstrip(),
                "subtitle": subtitle,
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
    no_lunar = Settings(language="zh", show_lunar=False)

    assert parse_query("", today) == (2026, 8)
    assert parse_query("aug 2026", today) == (2026, 8)
    assert parse_query("2026年8月", today) == (2026, 8)
    assert parse_query("2027-02", today) == (2027, 2)
    assert parse_query("<", today) == (2026, 7)
    assert parse_query(">>", today) == (2026, 10)
    assert parse_query("jan 2027 <", today) == (2026, 12)
    assert parse_query(",", today) == (2026, 7)
    assert parse_query("，", today) == (2026, 7)
    assert parse_query("《", today) == (2026, 7)
    assert parse_query(".", today) == (2026, 9)
    assert parse_query("。", today) == (2026, 9)
    assert parse_query("》", today) == (2026, 9)
    assert parse_query(",,", today) == (2026, 6)
    assert parse_query("。。", today) == (2026, 10)
    assert parse_query("jan 2027 ,", today) == (2026, 12)
    assert parse_query("aug. 2026", today) == (2026, 8)

    assert LUNAR_END_YEAR == 2099
    assert lunar_from_solar(dt.date(1900, 1, 31)) == LunarDate(1900, 1, 1)
    assert lunar_from_solar(dt.date(2026, 2, 17)) == LunarDate(2026, 1, 1)
    assert lunar_from_solar(dt.date(2026, 8, 10)) == LunarDate(2026, 6, 28)
    assert lunar_from_solar(dt.date(2026, 9, 25)) == LunarDate(2026, 8, 15)
    assert lunar_label(dt.date(2026, 2, 16)) == "🧨除夕"
    assert lunar_label(dt.date(2026, 2, 17)) == "🧧春节"
    assert lunar_label(dt.date(2026, 9, 25)) == "🌕中秋"
    assert lunar_label(dt.date(2026, 8, 7)) == "🍃立秋"
    assert solar_terms_for_year(2026)[dt.date(2026, 4, 5)] == "清明"
    assert set(LUNAR_FESTIVAL_ICONS) == set(LUNAR_FESTIVALS.values()) | {"除夕"}
    assert set(SOLAR_TERM_ICONS) == set(SOLAR_TERM_NAMES)
    labels_2026 = {
        lunar_label(dt.date(2026, 1, 1) + dt.timedelta(days=offset))
        for offset in range(365)
    }
    assert all(
        f"{icon}{name}" in labels_2026
        for name, icon in LUNAR_FESTIVAL_ICONS.items()
    )
    assert all(
        f"{icon}{name}" in labels_2026
        for name, icon in SOLAR_TERM_ICONS.items()
    )
    assert lunar_year_name(2026) == "丙午"
    assert lunar_month_summary(2026, 8) == "丙午年六月至七月"
    assert lunar_month_summary(2026, 2) == "乙巳年腊月至丙午年正月"

    english_items = build_items("aug 2026", today, english)
    assert english_items[0]["title"] == "August 2026 · Lunar 丙午年六月至七月"
    assert english_items[2]["arg"] == "2026-08-01"
    assert english_items[2]["subtitle"] == " " + LUNAR_CELL_SPACE * 18 + "十九"
    assert english_items[2]["title"].count(FIGURE_SPACE) == 12
    assert any("[07]" in item["title"] for item in english_items)
    assert all(item.get("arg") for item in english_items[2:])

    chinese_items = build_items("2026年8月", today, chinese)
    assert chinese_items[0]["title"] == "2026年8月 · 农历丙午年六月至七月"
    assert chinese_items[1]["title"].strip().startswith("一")
    assert any("(27)" in item["title"] for item in chinese_items)
    assert chinese_items[4]["subtitle"] == (
        " 廿八　廿九　三十　七月　初二　初三　初四"
    )
    assert "立秋" in chinese_items[3]["subtitle"]
    assert "｜ 07🍃" in chinese_items[3]["subtitle"]
    assert "·" not in chinese_items[3]["subtitle"]
    assert "日期列对齐" in chinese_items[1]["subtitle"]
    assert all("uid" not in item for item in chinese_items[2:])
    multi_event_items = build_items("2027年2月", dt.date(2027, 2, 1), chinese)
    multi_event_subtitle = multi_event_items[2]["subtitle"]
    assert "立春　除夕　春节" in multi_event_subtitle
    assert multi_event_subtitle.endswith("｜ 04🌱 · 05🧨 · 06🧧")
    no_lunar_items = build_items("2026年8月", today, no_lunar)
    assert no_lunar_items[0]["title"] == "2026年8月"
    assert "农历" not in no_lunar_items[1]["subtitle"]
    assert "2026-08-02 至 2026-08-08" in no_lunar_items[3]["subtitle"]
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
