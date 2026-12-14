import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlparse


SCRIPT = Path(__file__).resolve().parents[1] / "weather.py"
SPEC = importlib.util.spec_from_file_location("weather_plus", SCRIPT)
weather = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(weather)


LOCATION = {
    "name": "Shanghai",
    "admin1": "Shanghai",
    "country": "China",
    "latitude": 31.2304,
    "longitude": 121.4737,
}

FORECAST = {
    "current": {
        "time": "2026-08-07T12:00",
        "temperature_2m": 30,
        "apparent_temperature": 34,
        "relative_humidity_2m": 72,
        "precipitation": 0,
        "weather_code": 1,
        "wind_speed_10m": 12,
    },
    "current_units": {
        "temperature_2m": "°C",
        "wind_speed_10m": "km/h",
        "precipitation": "mm",
    },
    "hourly": {
        "time": [
            "2026-08-07T12:00",
            "2026-08-07T13:00",
            "2026-08-07T14:00",
            "2026-08-07T15:00",
        ],
        "temperature_2m": [30, 31, 32, 31],
        "apparent_temperature": [34, 35, 36, 35],
        "weather_code": [1, 2, 61, 3],
        "precipitation_probability": [0, 10, 60, 20],
        "wind_speed_10m": [12, 13, 14, 12],
    },
    "daily": {
        "time": [f"2026-08-{day:02d}" for day in range(7, 14)],
        "weather_code": [1, 2, 61, 3, 0, 80, 45],
        "temperature_2m_max": [34, 35, 33, 32, 36, 31, 30],
        "temperature_2m_min": [27, 28, 26, 25, 29, 25, 24],
        "precipitation_probability_max": [10, 20, 80, 30, 0, 70, 10],
        "sunrise": [f"2026-08-{day:02d}T05:15" for day in range(7, 14)],
        "sunset": [f"2026-08-{day:02d}T18:45" for day in range(7, 14)],
    },
}

AIR_QUALITY = {"current": {"us_aqi": 42, "pm2_5": 8.2, "pm10": 18.5}}


class QueryTests(unittest.TestCase):
    def test_parse_query_supports_modes_at_either_end(self):
        self.assertEqual(weather.parse_query(""), ("current", ""))
        self.assertEqual(weather.parse_query("hourly 上海"), ("hourly", "上海"))
        self.assertEqual(weather.parse_query("London daily"), ("daily", "London"))
        self.assertEqual(weather.parse_query("now Paris"), ("current", "Paris"))

    def test_parse_coordinates_validates_ranges(self):
        value = weather.parse_coordinates("31.23, 121.47")
        self.assertEqual(value["latitude"], 31.23)
        self.assertEqual(value["longitude"], 121.47)
        self.assertIsNone(weather.parse_coordinates("91, 121"))
        self.assertIsNone(weather.parse_coordinates("Shanghai"))


class FormattingTests(unittest.TestCase):
    def test_weather_and_aqi_descriptions(self):
        self.assertEqual(weather.weather_description(0, "zh"), ("☀️", "晴"))
        self.assertEqual(weather.weather_description(999, "en"), ("🌡", "Unknown"))
        self.assertEqual(weather.aqi_description(42, "zh"), "优")
        self.assertEqual(weather.aqi_description(175, "en"), "Unhealthy")

    def test_forecast_url_applies_imperial_units(self):
        params = parse_qs(urlparse(weather.build_forecast_url(LOCATION, "imperial")).query)
        self.assertEqual(params["forecast_days"], ["7"])
        self.assertEqual(params["temperature_unit"], ["fahrenheit"])
        self.assertEqual(params["wind_speed_unit"], ["mph"])

    def test_hourly_overview_collapses_equal_display_temperatures(self):
        hourly = {
            "time": ["2026-12-14T18:00", "2026-12-14T19:00"],
            "temperature_2m": [5.5, 5.8],
            "weather_code": [3, 3],
            "precipitation_probability": [0, 0],
        }
        overview = weather.hourly_overview_item(hourly, [0, 1], "°C", "zh")
        self.assertIn("6°C", overview["title"])
        self.assertNotIn("6–6°C", overview["title"])


class ResultTests(unittest.TestCase):
    def test_current_mode_contains_weather_air_quality_and_forecast_overview(self):
        items = weather.build_items(
            LOCATION,
            FORECAST,
            AIR_QUALITY,
            "",
            "zh",
            2,
            "current",
            False,
        )
        self.assertEqual(len(items), 5)
        self.assertIn("Shanghai", items[0]["title"])
        self.assertIn("空气质量 42", items[1]["title"])
        self.assertIn("未来 3 小时", items[2]["title"])
        self.assertIn("最高降雨 60%", items[2]["title"])
        self.assertIn("今天", items[3]["title"])
        self.assertIn("明天", items[4]["title"])

    def test_current_mode_tolerates_missing_hourly_and_daily_data(self):
        items = weather.build_items(
            LOCATION,
            {"current": FORECAST["current"], "current_units": FORECAST["current_units"]},
            None,
            "",
            "en",
            6,
            "current",
            False,
        )
        self.assertEqual(len(items), 1)
        self.assertIn("Shanghai", items[0]["title"])

    def test_hourly_and_daily_modes_have_expected_rows(self):
        hourly = weather.build_items(
            LOCATION, FORECAST, None, "", "zh", 2, "hourly", False
        )
        daily = weather.build_items(
            LOCATION, FORECAST, None, "", "en", 2, "daily", False
        )
        self.assertEqual(len(hourly), 3)
        self.assertIn("未来 2 小时", hourly[0]["title"])
        self.assertEqual(len(daily), 8)
        self.assertIn("7-day forecast", daily[0]["title"])

    def test_main_without_city_never_calls_network(self):
        output = io.StringIO()
        with mock.patch.dict(os.environ, {"default_city": "", "language": "zh"}):
            with mock.patch.object(sys, "argv", ["weather.py", ""]):
                with mock.patch.object(weather, "urlopen") as urlopen:
                    with contextlib.redirect_stdout(output):
                        weather.main()
        urlopen.assert_not_called()
        payload = json.loads(output.getvalue())
        self.assertIn("请设置默认城市", payload["items"][0]["title"])


class CacheTests(unittest.TestCase):
    def test_cache_round_trip_uses_configured_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            with mock.patch.dict(os.environ, {"alfred_workflow_cache": directory}):
                path = weather.cache_path("forecast", "https://example.test/weather")
                weather.write_cache(path, {"temperature": 30})
                cached = weather.read_cache(path)
        self.assertEqual(cached["data"], {"temperature": 30})


if __name__ == "__main__":
    unittest.main()
