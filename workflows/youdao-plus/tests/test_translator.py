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


SCRIPT = Path(__file__).resolve().parents[1] / "translator.py"
SPEC = importlib.util.spec_from_file_location("youdao_plus", SCRIPT)
translator = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(translator)


WORD_PAYLOAD = {
    "ec": {
        "word": [
            {
                "usphone": "ˈæp(ə)l",
                "ukphone": "ˈæp(ə)l",
                "trs": [
                    {"tr": [{"l": {"i": ["n. 苹果；苹果树"]}}]},
                    {"tr": [{"l": {"i": "苹果公司（Apple Inc.）"}}]},
                ],
                "wfs": [{"wf": {"name": "复数", "value": "apples"}}],
            }
        ]
    },
    "web_trans": {
        "web-translation": [
            {
                "key": "Apple",
                "trans": [
                    {"value": "苹果公司"},
                    {"value": "美国苹果公司"},
                ],
            },
            {"key": "apple tree", "trans": [{"value": "苹果树"}]},
        ]
    },
}

SENTENCE_PAYLOAD = {"fanyi": {"tran": "The weather is good today."}}


class FakeResponse:
    def __init__(self, data):
        self.data = data

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def read(self):
        return self.data


class ExtractionTests(unittest.TestCase):
    def test_clean_text_flattens_markup_and_entities(self):
        value = ["<b>hello</b>", " &amp; ", {"#text": "world"}]
        self.assertEqual(translator.clean_text(value), "hello & world")

    def test_extracts_definitions_forms_and_web_results(self):
        word = translator.first_word(WORD_PAYLOAD, "ec")
        self.assertEqual(
            translator.extract_definitions(word),
            ["n. 苹果；苹果树", "苹果公司（Apple Inc.）"],
        )
        self.assertEqual(translator.extract_word_forms(word), ["复数 apples"])
        self.assertEqual(
            translator.extract_web_results(WORD_PAYLOAD, 1),
            [("Apple", "苹果公司；美国苹果公司")],
        )

    def test_sentence_detection_handles_english_and_chinese(self):
        self.assertFalse(translator.looks_like_sentence("apple"))
        self.assertTrue(translator.looks_like_sentence("how are you"))
        self.assertTrue(translator.looks_like_sentence("今天天气很好"))


class ResultTests(unittest.TestCase):
    def test_word_results_include_pronunciation_definitions_forms_and_web(self):
        items = translator.build_items("apple", WORD_PAYLOAD, 5, False)
        self.assertIn("美 /ˈæp(ə)l/", items[0]["title"])
        self.assertIn("cmd", items[0]["mods"])
        self.assertIn("alt", items[0]["mods"])
        self.assertTrue(any("n. 苹果" in item["title"] for item in items))
        self.assertTrue(any(item["title"].startswith("词形：") for item in items))
        self.assertTrue(any("网络释义" in item["subtitle"] for item in items))

    def test_sentence_result_omits_forms_and_web_results(self):
        items = translator.build_items("今天天气很好", SENTENCE_PAYLOAD, 5, False)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["title"], "The weather is good today.")
        self.assertEqual(items[0]["subtitle"], "整句翻译")
        self.assertIn("cmd", items[0]["mods"])

    def test_stale_results_are_marked(self):
        items = translator.build_items("apple", WORD_PAYLOAD, 0, True)
        self.assertTrue(all("缓存数据" in item["subtitle"] for item in items))

    def test_empty_query_never_calls_network(self):
        output = io.StringIO()
        with mock.patch.object(translator, "urlopen") as urlopen:
            with contextlib.redirect_stdout(output):
                translator.filter_query("")
        urlopen.assert_not_called()
        payload = json.loads(output.getvalue())
        self.assertIn("输入单词", payload["items"][0]["title"])


class CacheAndNetworkTests(unittest.TestCase):
    def test_cache_round_trip_uses_configured_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            with mock.patch.dict(os.environ, {"alfred_workflow_cache": directory}):
                path = translator.cache_path("query", "apple")
                translator.write_cache(path, WORD_PAYLOAD)
                cached = translator.read_cache(path)
        self.assertEqual(cached["data"], WORD_PAYLOAD)

    def test_fetch_dictionary_uses_fresh_cache(self):
        response = json.dumps(WORD_PAYLOAD).encode("utf-8")
        with tempfile.TemporaryDirectory() as directory:
            with mock.patch.dict(os.environ, {"alfred_workflow_cache": directory}):
                with mock.patch.object(
                    translator, "urlopen", return_value=FakeResponse(response)
                ) as urlopen:
                    first, first_stale = translator.fetch_dictionary("apple", 24)
                    second, second_stale = translator.fetch_dictionary("apple", 24)
        self.assertEqual(first, WORD_PAYLOAD)
        self.assertEqual(second, WORD_PAYLOAD)
        self.assertFalse(first_stale)
        self.assertFalse(second_stale)
        urlopen.assert_called_once()

    def test_speak_downloads_and_reuses_audio_cache(self):
        audio = b"ID3" + b"a" * 300
        output = io.StringIO()
        with tempfile.TemporaryDirectory() as directory:
            environment = {
                "alfred_workflow_cache": directory,
                "YOUDAO_SPEAK_DRY_RUN": "1",
            }
            with mock.patch.dict(os.environ, environment):
                with mock.patch.object(
                    translator, "urlopen", return_value=FakeResponse(audio)
                ) as urlopen:
                    with contextlib.redirect_stdout(output):
                        translator.speak("us", "apple")
                        translator.speak("us", "apple")
            audio_path = Path(output.getvalue().splitlines()[0])
            self.assertTrue(audio_path.exists())
            self.assertEqual(audio_path.read_bytes(), audio)
        urlopen.assert_called_once()


if __name__ == "__main__":
    unittest.main()
