#!/usr/bin/env python3
"""Alfred weather workflow backed by Open-Meteo.

The workflow only uses an explicitly configured or typed city. It never asks
macOS for the current location and has no dependency outside the Python 3
standard library.
"""

import hashlib
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlencode
from urllib.request import Request, urlopen


BUNDLE_ID = "com.tiger.alfred.weather"
WORKFLOW_UID = "CF915725-AA32-466D-95F1-D79266CCFA1A"
USER_AGENT = "WeatherPlus-Alfred/1.0 (Open-Meteo; no-location)"
GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
AIR_QUALITY_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"


WMO_CODES = {
    0: ("☀️", "晴", "Clear sky"),
    1: ("🌤", "大致晴朗", "Mainly clear"),
    2: ("⛅️", "多云", "Partly cloudy"),
    3: ("☁️", "阴", "Overcast"),
    45: ("🌫", "雾", "Fog"),
    48: ("🌫", "雾凇", "Rime fog"),
    51: ("🌦", "小毛毛雨", "Light drizzle"),
    53: ("🌦", "毛毛雨", "Drizzle"),
    55: ("🌧", "强毛毛雨", "Heavy drizzle"),
    56: ("🌧", "轻微冻毛毛雨", "Light freezing drizzle"),
    57: ("🌧", "强冻毛毛雨", "Heavy freezing drizzle"),
    61: ("🌦", "小雨", "Light rain"),
    63: ("🌧", "中雨", "Rain"),
    65: ("🌧", "大雨", "Heavy rain"),
    66: ("🌧", "轻微冻雨", "Light freezing rain"),
    67: ("🌧", "强冻雨", "Heavy freezing rain"),
    71: ("🌨", "小雪", "Light snow"),
    73: ("🌨", "中雪", "Snow"),
    75: ("❄️", "大雪", "Heavy snow"),
    77: ("❄️", "米雪", "Snow grains"),
    80: ("🌦", "小阵雨", "Light showers"),
    81: ("🌧", "阵雨", "Showers"),
    82: ("⛈", "强阵雨", "Heavy showers"),
    85: ("🌨", "小阵雪", "Light snow showers"),
    86: ("❄️", "强阵雪", "Heavy snow showers"),
    95: ("⛈", "雷暴", "Thunderstorm"),
    96: ("⛈", "雷暴伴小冰雹", "Thunderstorm with hail"),
    99: ("⛈", "强雷暴伴冰雹", "Heavy thunderstorm with hail"),
}

WEEKDAYS_ZH = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
WEEKDAYS_EN = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
MODE_ALIASES = {
    "current": "current",
    "now": "current",
    "hourly": "hourly",
    "hour": "hourly",
    "daily": "daily",
    "day": "daily",
}


class WorkflowError(Exception):
    """An error suitable for presenting in Alfred."""


def cache_directory() -> Path:
    configured = os.environ.get("alfred_workflow_cache", "").strip()
    if configured:
        return Path(configured)
    return (
        Path.home()
        / "Library"
        / "Caches"
        / "com.runningwithcrayons.Alfred"
        / "Workflow Data"
        / BUNDLE_ID
    )


def cache_path(namespace: str, url: str) -> Path:
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:24]
    return cache_directory() / f"{namespace}-{digest}.json"


def read_cache(path: Path) -> Optional[Dict[str, Any]]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(value, dict) and "saved_at" in value and "data" in value:
            return value
    except (OSError, ValueError, TypeError):
        pass
    return None


def write_cache(path: Path, data: Any) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps({"saved_at": time.time(), "data": data}, ensure_ascii=False),
            encoding="utf-8",
        )
        temporary.replace(path)
    except OSError:
        # Caching is an optimization; a read-only cache directory must not
        # prevent fresh weather data from being shown.
        pass


def fetch_json(
    url: str, namespace: str, ttl_seconds: int, force_refresh: bool = False
) -> Tuple[Dict[str, Any], bool]:
    path = cache_path(namespace, url)
    cached = read_cache(path)
    if cached and not force_refresh:
        age = time.time() - float(cached["saved_at"])
        if age < ttl_seconds:
            return cached["data"], False

    try:
        request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
        with urlopen(request, timeout=6) as response:
            payload = json.loads(response.read().decode("utf-8"))
        if not isinstance(payload, dict):
            raise WorkflowError("天气服务返回了无法识别的数据")
        if payload.get("error"):
            raise WorkflowError(str(payload.get("reason") or "天气服务请求失败"))
        write_cache(path, payload)
        return payload, False
    except Exception as exc:
        if cached:
            return cached["data"], True
        if isinstance(exc, WorkflowError):
            raise
        raise WorkflowError(str(exc)) from exc


def parse_coordinates(value: str) -> Optional[Dict[str, Any]]:
    parts = [part.strip() for part in value.split(",")]
    if len(parts) != 2:
        return None
    try:
        latitude = float(parts[0])
        longitude = float(parts[1])
    except ValueError:
        return None
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        return None
    return {
        "name": f"{latitude:.4f}, {longitude:.4f}",
        "latitude": latitude,
        "longitude": longitude,
        "timezone": "auto",
    }


def geocode(city_input: str, language: str, force_refresh: bool) -> Tuple[Dict[str, Any], bool]:
    coordinates = parse_coordinates(city_input)
    if coordinates:
        return coordinates, False

    city = city_input
    hint = ""
    if "," in city_input:
        city, hint = (part.strip() for part in city_input.split(",", 1))
    if not city:
        raise WorkflowError("城市名称不能为空")

    params = {"name": city, "count": 10, "language": language, "format": "json"}
    country_code = hint.upper() if len(hint) == 2 and hint.isalpha() else ""
    if country_code:
        params["countryCode"] = country_code

    url = f"{GEOCODING_URL}?{urlencode(params)}"
    payload, stale = fetch_json(url, "geocode", 30 * 24 * 60 * 60, force_refresh)
    results = payload.get("results") or []
    if not results:
        raise WorkflowError(f"找不到城市：{city_input}")

    if hint and not country_code:
        normalized_hint = hint.casefold()
        for result in results:
            fields = [result.get("admin1"), result.get("admin2"), result.get("country")]
            if any(normalized_hint in str(field).casefold() for field in fields if field):
                return result, stale
    return results[0], stale


def build_forecast_url(location: Dict[str, Any], units: str) -> str:
    params = {
        "latitude": f"{float(location['latitude']):.5f}",
        "longitude": f"{float(location['longitude']):.5f}",
        "current": (
            "temperature_2m,apparent_temperature,relative_humidity_2m,"
            "precipitation,weather_code,wind_speed_10m"
        ),
        "hourly": (
            "temperature_2m,apparent_temperature,weather_code,"
            "precipitation_probability,wind_speed_10m"
        ),
        "daily": (
            "weather_code,temperature_2m_max,temperature_2m_min,"
            "precipitation_probability_max,sunrise,sunset"
        ),
        "timezone": "auto",
        "forecast_days": 7,
    }
    if units == "imperial":
        params.update(
            {
                "temperature_unit": "fahrenheit",
                "wind_speed_unit": "mph",
                "precipitation_unit": "inch",
            }
        )
    return f"{FORECAST_URL}?{urlencode(params)}"


def build_air_quality_url(location: Dict[str, Any]) -> str:
    params = {
        "latitude": f"{float(location['latitude']):.5f}",
        "longitude": f"{float(location['longitude']):.5f}",
        "current": "us_aqi,pm2_5,pm10",
        "timezone": "auto",
    }
    return f"{AIR_QUALITY_URL}?{urlencode(params)}"


def weather_description(code: Any, language: str) -> Tuple[str, str]:
    try:
        symbol, zh, en = WMO_CODES[int(code)]
    except (KeyError, TypeError, ValueError):
        return "🌡", "未知天气" if language == "zh" else "Unknown"
    return symbol, zh if language == "zh" else en


def format_number(value: Any, decimals: int = 1) -> str:
    if value is None:
        return "-"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if abs(number - round(number)) < 0.05:
        return str(int(round(number)))
    return f"{number:.{decimals}f}"


def format_temperature(value: Any, unit: str) -> str:
    return f"{format_number(value, 0)}{unit}"


def series_value(series: Dict[str, Any], key: str, index: int) -> Any:
    values = series.get(key)
    if not isinstance(values, list) or index >= len(values):
        return None
    return values[index]


def location_label(location: Dict[str, Any]) -> str:
    parts: List[str] = []
    for key in ("name", "admin1", "country"):
        value = str(location.get(key) or "").strip()
        if value and value not in parts:
            parts.append(value)
    return " · ".join(parts)


def aqi_description(value: Any, language: str) -> str:
    try:
        aqi = float(value)
    except (TypeError, ValueError):
        return "未知" if language == "zh" else "Unknown"
    if language == "zh":
        levels = [
            (50, "优"),
            (100, "良"),
            (150, "敏感人群不健康"),
            (200, "不健康"),
            (300, "很不健康"),
            (float("inf"), "危险"),
        ]
    else:
        levels = [
            (50, "Good"),
            (100, "Moderate"),
            (150, "Unhealthy for sensitive groups"),
            (200, "Unhealthy"),
            (300, "Very unhealthy"),
            (float("inf"), "Hazardous"),
        ]
    return next(label for limit, label in levels if aqi <= limit)


def item(
    title: str,
    subtitle: str = "",
    *,
    uid: Optional[str] = None,
    valid: bool = False,
    arg: Optional[str] = None,
    copy_text: Optional[str] = None,
) -> Dict[str, Any]:
    result: Dict[str, Any] = {"title": title, "subtitle": subtitle, "valid": valid}
    if uid:
        result["uid"] = uid
    if arg is not None:
        result["arg"] = arg
    if copy_text:
        result["text"] = {"copy": copy_text, "largetype": copy_text}
    return result


def workflow_settings_url() -> str:
    uid = os.environ.get("alfred_workflow_uid", WORKFLOW_UID)
    return f"alfredpreferences://navigateto/workflows>workflow>{uid}>userconfig"


def setup_items(language: str) -> List[Dict[str, Any]]:
    if language == "zh":
        return [
            item(
                "请设置默认城市，或直接输入 wt 上海",
                "按回车打开 Weather Plus 设置；不会请求系统定位权限",
                valid=True,
                arg=workflow_settings_url(),
            )
        ]
    return [
        item(
            "Set a default city, or type wt London",
            "Press Return to open Weather Plus settings; location access is never requested",
            valid=True,
            arg=workflow_settings_url(),
        )
    ]


def section(title: str) -> Dict[str, Any]:
    return item(f"—— {title} ——")


def parse_query(query: str) -> Tuple[str, str]:
    parts = query.split()
    mode = "current"
    if parts and parts[0].lower() in MODE_ALIASES:
        mode = MODE_ALIASES[parts.pop(0).lower()]
    elif parts and parts[-1].lower() in MODE_ALIASES:
        mode = MODE_ALIASES[parts.pop().lower()]
    return mode, " ".join(parts).strip()


def future_hour_indices(
    current: Dict[str, Any], hourly: Dict[str, Any], limit: int
) -> List[int]:
    try:
        current_time = (
            datetime.fromisoformat(str(current.get("time")))
            if current.get("time")
            else datetime.min
        )
    except ValueError:
        current_time = datetime.min

    indices: List[int] = []
    for index, value in enumerate(hourly.get("time") or []):
        try:
            if datetime.fromisoformat(str(value)) > current_time:
                indices.append(index)
        except ValueError:
            continue
        if len(indices) >= limit:
            break
    return indices


def hourly_overview_item(
    hourly: Dict[str, Any], indices: List[int], temp_unit: str, language: str
) -> Optional[Dict[str, Any]]:
    times = hourly.get("time") or []
    if not indices:
        return None

    temperatures: List[float] = []
    rain_values: List[float] = []
    details: List[str] = []
    for index in indices:
        if index >= len(times):
            continue
        time_label = str(times[index]).split("T")[-1]
        symbol, _ = weather_description(
            series_value(hourly, "weather_code", index), language
        )
        temperature = series_value(hourly, "temperature_2m", index)
        rain = series_value(hourly, "precipitation_probability", index)
        try:
            temperatures.append(float(temperature))
        except (TypeError, ValueError):
            pass
        try:
            rain_values.append(float(rain))
        except (TypeError, ValueError):
            pass

        if language == "zh":
            details.append(
                f"{time_label} {symbol} {format_temperature(temperature, temp_unit)}"
                f" 降雨 {format_number(rain)}%"
            )
        else:
            details.append(
                f"{time_label} {symbol} {format_temperature(temperature, temp_unit)}"
                f" Rain {format_number(rain)}%"
            )

    if not details:
        return None

    title = f"⏱ 未来 {len(details)} 小时" if language == "zh" else f"⏱ Next {len(details)} hours"
    if temperatures:
        low = min(temperatures)
        high = max(temperatures)
        low_text = format_number(low, 0)
        high_text = format_number(high, 0)
        temperature_range = (
            f"{low_text}{temp_unit}"
            if low_text == high_text
            else f"{low_text}–{high_text}{temp_unit}"
        )
        title += f" · {temperature_range}"
    if rain_values:
        rain_label = "最高降雨" if language == "zh" else "Rain up to"
        title += f" · {rain_label} {format_number(max(rain_values))}%"
    subtitle = " · ".join(details)
    return item(
        title,
        subtitle,
        uid="current-hourly-overview",
        copy_text=f"{title}\n{subtitle}",
    )


def daily_forecast_item(
    daily: Dict[str, Any], index: int, temp_unit: str, language: str, label: str = ""
) -> Optional[Dict[str, Any]]:
    daily_times = daily.get("time") or []
    if index >= len(daily_times):
        return None

    value = daily_times[index]
    try:
        date_value = datetime.fromisoformat(str(value))
        weekday = (WEEKDAYS_ZH if language == "zh" else WEEKDAYS_EN)[date_value.weekday()]
    except ValueError:
        date_value = datetime.min
        weekday = str(value)

    day_symbol, day_description = weather_description(
        series_value(daily, "weather_code", index), language
    )
    maximum = series_value(daily, "temperature_2m_max", index)
    minimum = series_value(daily, "temperature_2m_min", index)
    rain = series_value(daily, "precipitation_probability_max", index)
    sunrise = str(series_value(daily, "sunrise", index) or "").split("T")[-1]
    sunset = str(series_value(daily, "sunset", index) or "").split("T")[-1]

    if language == "zh":
        date_label = label or ("今天" if index == 0 else f"{date_value.month}/{date_value.day}")
        title = (
            f"{date_label} {weekday}  {day_symbol} {day_description}"
            f" · {format_temperature(minimum, temp_unit)}–{format_temperature(maximum, temp_unit)}"
        )
        subtitle = f"最高降雨概率 {format_number(rain)}% · 日出 {sunrise} · 日落 {sunset}"
    else:
        date_label = label or ("Today" if index == 0 else date_value.strftime("%b %d"))
        title = (
            f"{date_label} {weekday}  {day_symbol} {day_description}"
            f" · {format_temperature(minimum, temp_unit)}–{format_temperature(maximum, temp_unit)}"
        )
        subtitle = f"Rain up to {format_number(rain)}% · Sunrise {sunrise} · Sunset {sunset}"
    return item(title, subtitle, uid=f"day-{value}", copy_text=title)


def build_items(
    location: Dict[str, Any],
    forecast: Dict[str, Any],
    air_quality: Optional[Dict[str, Any]],
    air_quality_error: str,
    language: str,
    hour_count: int,
    mode: str,
    stale: bool,
) -> List[Dict[str, Any]]:
    current = forecast.get("current") or {}
    current_units = forecast.get("current_units") or {}
    hourly = forecast.get("hourly") or {}
    daily = forecast.get("daily") or {}
    temp_unit = current_units.get("temperature_2m", "°C")
    wind_unit = current_units.get("wind_speed_10m", "km/h")
    if wind_unit == "mp/h":
        wind_unit = "mph"
    precip_unit = current_units.get("precipitation", "mm")
    symbol, description = weather_description(current.get("weather_code"), language)
    place = location_label(location)
    updated = str(current.get("time") or "").split("T")[-1]
    cache_note = " · 缓存数据" if stale and language == "zh" else " · cached" if stale else ""

    if language == "zh":
        current_title = (
            f"{symbol} {place}  {format_temperature(current.get('temperature_2m'), temp_unit)}"
            f" · {description}"
        )
        current_subtitle = (
            f"体感 {format_temperature(current.get('apparent_temperature'), temp_unit)}"
            f" · 湿度 {format_number(current.get('relative_humidity_2m'))}%"
            f" · 风 {format_number(current.get('wind_speed_10m'))} {wind_unit}"
            f" · 降水 {format_number(current.get('precipitation'))} {precip_unit}"
            f" · 更新 {updated}{cache_note}"
        )
    else:
        current_title = (
            f"{symbol} {place}  {format_temperature(current.get('temperature_2m'), temp_unit)}"
            f" · {description}"
        )
        current_subtitle = (
            f"Feels {format_temperature(current.get('apparent_temperature'), temp_unit)}"
            f" · Humidity {format_number(current.get('relative_humidity_2m'))}%"
            f" · Wind {format_number(current.get('wind_speed_10m'))} {wind_unit}"
            f" · Precipitation {format_number(current.get('precipitation'))} {precip_unit}"
            f" · Updated {updated}{cache_note}"
        )
    results = [
        item(
            current_title,
            current_subtitle,
            uid="current-weather",
            copy_text=f"{current_title}\n{current_subtitle}",
        )
    ]

    if air_quality:
        aq_current = air_quality.get("current") or {}
        aqi = aq_current.get("us_aqi")
        aq_stale_note = " · 缓存数据" if stale and language == "zh" else " · cached" if stale else ""
        if language == "zh":
            aq_title = f"🌿 空气质量 {format_number(aqi)} · {aqi_description(aqi, language)}"
            aq_subtitle = (
                f"US AQI · PM2.5 {format_number(aq_current.get('pm2_5'))} μg/m³"
                f" · PM10 {format_number(aq_current.get('pm10'))} μg/m³{aq_stale_note}"
            )
        else:
            aq_title = f"🌿 Air quality {format_number(aqi)} · {aqi_description(aqi, language)}"
            aq_subtitle = (
                f"US AQI · PM2.5 {format_number(aq_current.get('pm2_5'))} μg/m³"
                f" · PM10 {format_number(aq_current.get('pm10'))} μg/m³{aq_stale_note}"
            )
        results.append(item(aq_title, aq_subtitle, uid="air-quality", copy_text=aq_title))
    elif air_quality_error:
        title = "空气质量暂时不可用" if language == "zh" else "Air quality unavailable"
        results.append(item(f"🌿 {title}", air_quality_error))

    if mode == "current":
        overview = hourly_overview_item(
            hourly,
            future_hour_indices(current, hourly, 3),
            temp_unit,
            language,
        )
        if overview:
            results.append(overview)

        labels = ("今天", "明天") if language == "zh" else ("Today", "Tomorrow")
        for index, label in enumerate(labels):
            day_item = daily_forecast_item(daily, index, temp_unit, language, label)
            if day_item:
                results.append(day_item)
        return results

    results = []
    hour_times = hourly.get("time") or []
    future_indices = future_hour_indices(current, hourly, hour_count)

    if mode == "hourly":
        section_title = (
            f"{place} · 未来 {hour_count} 小时"
            if language == "zh"
            else f"{place} · Next {hour_count} hours"
        )
        results.append(section(section_title))
    else:
        future_indices = []
    for index in future_indices:
        time_label = str(hour_times[index]).split("T")[-1]
        code = series_value(hourly, "weather_code", index)
        hour_symbol, hour_description = weather_description(code, language)
        temperature = series_value(hourly, "temperature_2m", index)
        apparent = series_value(hourly, "apparent_temperature", index)
        rain = series_value(hourly, "precipitation_probability", index)
        wind = series_value(hourly, "wind_speed_10m", index)
        if language == "zh":
            title = (
                f"{time_label}  {hour_symbol} {format_temperature(temperature, temp_unit)}"
                f" · {hour_description} · 降雨 {format_number(rain)}%"
            )
            subtitle = (
                f"体感 {format_temperature(apparent, temp_unit)}"
                f" · 风 {format_number(wind)} {wind_unit}"
            )
        else:
            title = (
                f"{time_label}  {hour_symbol} {format_temperature(temperature, temp_unit)}"
                f" · {hour_description} · Rain {format_number(rain)}%"
            )
            subtitle = (
                f"Feels {format_temperature(apparent, temp_unit)}"
                f" · Wind {format_number(wind)} {wind_unit}"
            )
        results.append(item(title, subtitle, uid=f"hour-{hour_times[index]}", copy_text=title))

    if mode == "hourly":
        return results

    daily_times = daily.get("time") or []
    daily_title = f"{place} · 7 日预报" if language == "zh" else f"{place} · 7-day forecast"
    results.append(section(daily_title))
    for index, _ in enumerate(daily_times[:7]):
        day_item = daily_forecast_item(daily, index, temp_unit, language)
        if day_item:
            results.append(day_item)
    return results


def output(items: List[Dict[str, Any]]) -> None:
    print(json.dumps({"items": items}, ensure_ascii=False, separators=(",", ":")))


def main() -> None:
    language = os.environ.get("language", "zh").strip().lower()
    if language not in {"zh", "en"}:
        language = "zh"
    units = os.environ.get("units", "metric").strip().lower()
    if units not in {"metric", "imperial"}:
        units = "metric"
    try:
        hour_count = max(1, min(12, int(os.environ.get("hour_count", "6"))))
    except ValueError:
        hour_count = 6

    query = sys.argv[1].strip() if len(sys.argv) > 1 else ""
    force_refresh = query.endswith("!")
    if force_refresh:
        query = query[:-1].rstrip()
    mode, query_city = parse_query(query)
    city_input = query_city or os.environ.get("default_city", "").strip()
    if not city_input:
        output(setup_items(language))
        return

    try:
        location, geocode_stale = geocode(city_input, language, force_refresh)
        forecast, forecast_stale = fetch_json(
            build_forecast_url(location, units), "forecast", 10 * 60, force_refresh
        )
        air_quality = None
        air_quality_error = ""
        air_quality_stale = False
        if mode == "current":
            try:
                air_quality, air_quality_stale = fetch_json(
                    build_air_quality_url(location), "air-quality", 15 * 60, force_refresh
                )
            except WorkflowError as exc:
                air_quality_error = str(exc)
        items = build_items(
            location,
            forecast,
            air_quality,
            air_quality_error,
            language,
            hour_count,
            mode,
            geocode_stale or forecast_stale or air_quality_stale,
        )
        output(items)
    except WorkflowError as exc:
        title = "天气服务暂时不可用" if language == "zh" else "Weather service unavailable"
        retry = "输入城市重试；添加 ! 可忽略缓存刷新" if language == "zh" else "Retry a city; add ! to refresh"
        output([item(f"⚠️ {title}", f"{exc} · {retry}")])
    except Exception as exc:
        title = "天气数据解析失败" if language == "zh" else "Could not parse weather data"
        output([item(f"⚠️ {title}", str(exc))])


if __name__ == "__main__":
    main()
