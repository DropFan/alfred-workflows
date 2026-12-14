#!/usr/bin/env python3
"""Alfred dictionary and translation workflow using Youdao public endpoints."""

import hashlib
import html
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple
from urllib.parse import urlencode
from urllib.request import Request, urlopen


BUNDLE_ID = "com.tiger.alfred.youdao"
WORKFLOW_UID = "9E957190-C8B3-482C-81E2-A771BEE08148"
DICTIONARY_URL = "https://dict.youdao.com/jsonapi"
VOICE_URL = "https://dict.youdao.com/dictvoice"
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 YoudaoPlus-Alfred/1.0"
)


class WorkflowError(Exception):
    """An error suitable for display in Alfred."""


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


def cache_path(namespace: str, value: str, suffix: str = ".json") -> Path:
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:32]
    return cache_directory() / f"{namespace}-{digest}{suffix}"


def read_cache(path: Path) -> Optional[Dict[str, Any]]:
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(record, dict) and "saved_at" in record and "data" in record:
            return record
    except (OSError, ValueError, TypeError):
        pass
    return None


def write_cache(path: Path, data: Dict[str, Any]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps({"saved_at": time.time(), "data": data}, ensure_ascii=False),
            encoding="utf-8",
        )
        temporary.replace(path)
    except OSError:
        pass


def fetch_dictionary(query: str, cache_hours: int) -> Tuple[Dict[str, Any], bool]:
    url = f"{DICTIONARY_URL}?{urlencode({'q': query})}"
    path = cache_path("query", query.casefold())
    cached = read_cache(path)
    if cached and time.time() - float(cached["saved_at"]) < cache_hours * 3600:
        return cached["data"], False

    request = Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
            "Referer": "https://dict.youdao.com/",
        },
    )
    try:
        with urlopen(request, timeout=7) as response:
            payload = json.loads(response.read().decode("utf-8"))
        if not isinstance(payload, dict):
            raise WorkflowError("有道返回了无法识别的数据")
        write_cache(path, payload)
        return payload, False
    except Exception as exc:
        if cached:
            return cached["data"], True
        if isinstance(exc, WorkflowError):
            raise
        raise WorkflowError(str(exc)) from exc


def clean_text(value: Any) -> str:
    text = render_inline(value)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip(" ;；")


def render_inline(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        return "".join(render_inline(part) for part in value)
    if isinstance(value, dict):
        if "#text" in value:
            return render_inline(value["#text"])
        for key in ("i", "value", "tran", "text"):
            if key in value:
                return render_inline(value[key])
    return ""


def first_word(payload: Dict[str, Any], section: str) -> Dict[str, Any]:
    words = (payload.get(section) or {}).get("word") or []
    if words and isinstance(words[0], dict):
        return words[0]
    return {}


def unique(values: Iterable[str]) -> List[str]:
    results: List[str] = []
    seen = set()
    for value in values:
        normalized = value.casefold().strip()
        if value and normalized not in seen:
            seen.add(normalized)
            results.append(value)
    return results


def extract_definitions(word: Dict[str, Any]) -> List[str]:
    results = []
    for group in word.get("trs") or []:
        if not isinstance(group, dict):
            continue
        for translation in group.get("tr") or []:
            if not isinstance(translation, dict):
                continue
            line = translation.get("l") or {}
            text = clean_text(line.get("i") if isinstance(line, dict) else line)
            if text:
                results.append(text)
    return unique(results)


def extract_fanyi(payload: Dict[str, Any]) -> List[str]:
    section = payload.get("fanyi")
    if not isinstance(section, dict):
        return []
    for key in ("tran", "translation", "value"):
        text = clean_text(section.get(key))
        if text:
            return [text]
    return []


def extract_word_forms(word: Dict[str, Any]) -> List[str]:
    forms = []
    for entry in word.get("wfs") or []:
        form = entry.get("wf") if isinstance(entry, dict) else None
        if not isinstance(form, dict):
            continue
        name = clean_text(form.get("name"))
        value = clean_text(form.get("value"))
        if name and value:
            forms.append(f"{name} {value}")
    return unique(forms)


def extract_web_results(payload: Dict[str, Any], limit: int) -> List[Tuple[str, str]]:
    entries = (payload.get("web_trans") or {}).get("web-translation") or []
    results: List[Tuple[str, str]] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        key = clean_text(entry.get("key"))
        translations = []
        for translation in entry.get("trans") or []:
            if not isinstance(translation, dict):
                continue
            value = clean_text(translation.get("value"))
            if value:
                translations.append(value)
        values = unique(translations)
        if key and values:
            results.append((key, "；".join(values[:4])))
        if len(results) >= limit:
            break
    return results


def looks_like_sentence(query: str) -> bool:
    ascii_words = re.findall(r"[A-Za-z]+", query)
    cjk_count = len(re.findall(r"[\u3400-\u9fff]", query))
    return (
        len(ascii_words) >= 3
        or cjk_count >= 5
        or bool(re.search(r"[.!?。！？]", query))
    )


def contains_latin(text: str) -> bool:
    return bool(re.search(r"[A-Za-z]", text))


def stable_uid(kind: str, query: str, value: str) -> str:
    digest = hashlib.sha1(f"{kind}\0{query}\0{value}".encode("utf-8")).hexdigest()[:20]
    return f"{kind}-{digest}"


def pronunciation_mods(text: str) -> Dict[str, Dict[str, Any]]:
    return {
        "cmd": {"subtitle": f"播放美音：{text}", "arg": text, "valid": True},
        "alt": {"subtitle": f"播放英音：{text}", "arg": text, "valid": True},
    }


def result_item(
    title: str,
    subtitle: str,
    query: str,
    kind: str,
    *,
    copy_text: Optional[str] = None,
    pronounce_text: Optional[str] = None,
    valid: bool = True,
) -> Dict[str, Any]:
    copied = copy_text if copy_text is not None else title
    result: Dict[str, Any] = {
        "uid": stable_uid(kind, query, title),
        "title": title,
        "subtitle": subtitle,
        "arg": copied,
        "valid": valid,
        "text": {"copy": copied, "largetype": copied},
        "quicklookurl": f"https://dict.youdao.com/result?{urlencode({'word': query, 'lang': 'en'})}",
    }
    if pronounce_text:
        result["mods"] = pronunciation_mods(pronounce_text)
    return result


def build_items(
    query: str, payload: Dict[str, Any], web_limit: int, stale: bool
) -> List[Dict[str, Any]]:
    ec_word = first_word(payload, "ec")
    ce_word = first_word(payload, "ce")
    simple_word = first_word(payload, "simple")
    word = ec_word or ce_word or simple_word
    stale_note = " · 缓存数据" if stale else ""
    items: List[Dict[str, Any]] = []

    us_phone = clean_text(word.get("usphone") or simple_word.get("usphone"))
    uk_phone = clean_text(word.get("ukphone") or simple_word.get("ukphone"))
    if us_phone or uk_phone:
        phones = []
        if us_phone:
            phones.append(f"美 /{us_phone}/")
        if uk_phone:
            phones.append(f"英 /{uk_phone}/")
        items.append(
            result_item(
                f"🔊 {query}  {' · '.join(phones)}",
                f"⌘ 播放美音 · ⌥ 播放英音{stale_note}",
                query,
                "phonetic",
                copy_text=query,
                pronounce_text=query,
            )
        )

    definitions = unique(extract_fanyi(payload) + extract_definitions(word))
    sentence = looks_like_sentence(query)
    query_pronunciation = query if contains_latin(query) and not sentence else None
    for index, definition in enumerate(definitions):
        pronounce = query_pronunciation or (definition if contains_latin(definition) else None)
        label = "整句翻译" if sentence else "基本释义"
        if len(definitions) > 1:
            label = f"{label} {index + 1}"
        items.append(
            result_item(
                definition,
                f"{label}{stale_note}",
                query,
                "definition",
                pronounce_text=pronounce,
            )
        )

    forms = extract_word_forms(word)
    if forms and not sentence:
        items.append(
            result_item(
                f"词形：{' · '.join(forms)}",
                f"词形变化{stale_note}",
                query,
                "forms",
                copy_text="；".join(forms),
                pronounce_text=query if contains_latin(query) else None,
            )
        )

    if not sentence and web_limit > 0:
        existing = {item["title"].casefold() for item in items}
        for key, translation in extract_web_results(payload, web_limit):
            if translation.casefold() in existing:
                continue
            pronounce = query if contains_latin(query) else (
                translation if contains_latin(translation) else None
            )
            items.append(
                result_item(
                    translation,
                    f"网络释义 · {key}{stale_note}",
                    query,
                    "web",
                    pronounce_text=pronounce,
                )
            )
            existing.add(translation.casefold())

    if not items:
        return [
            {
                "title": f"没有找到“{query}”的翻译",
                "subtitle": "换一个单词或句子重试",
                "valid": False,
            }
        ]
    return items


def output(items: List[Dict[str, Any]]) -> None:
    print(json.dumps({"items": items}, ensure_ascii=False, separators=(",", ":")))


def filter_query(query: str) -> None:
    query = query.strip()
    if not query:
        output(
            [
                {
                    "title": "输入单词、短语或句子",
                    "subtitle": "单词显示音标和多条释义；句子显示整句翻译",
                    "valid": False,
                }
            ]
        )
        return
    if len(query) > 2000:
        output([{"title": "输入内容过长", "subtitle": "最多支持 2000 个字符", "valid": False}])
        return

    try:
        web_limit = max(0, min(10, int(os.environ.get("web_result_count", "5"))))
    except ValueError:
        web_limit = 5
    try:
        cache_hours = max(1, min(168, int(os.environ.get("cache_hours", "24"))))
    except ValueError:
        cache_hours = 24

    try:
        payload, stale = fetch_dictionary(query, cache_hours)
        output(build_items(query, payload, web_limit, stale))
    except WorkflowError as exc:
        output(
            [
                {
                    "title": "翻译服务暂时不可用",
                    "subtitle": str(exc),
                    "valid": False,
                }
            ]
        )
    except Exception as exc:
        output([{"title": "翻译结果解析失败", "subtitle": str(exc), "valid": False}])


def speak(voice: str, text: str) -> None:
    text = text.strip()
    if not text:
        return
    voice_type = "2" if voice == "us" else "1"
    url = f"{VOICE_URL}?{urlencode({'audio': text, 'type': voice_type})}"
    audio_path = cache_path(f"voice-{voice_type}", text.casefold(), ".mp3")
    try:
        if not audio_path.exists() or audio_path.stat().st_size < 256:
            audio_path.parent.mkdir(parents=True, exist_ok=True)
            request = Request(url, headers={"User-Agent": USER_AGENT, "Referer": "https://dict.youdao.com/"})
            with urlopen(request, timeout=8) as response:
                audio = response.read()
            if len(audio) < 256:
                raise WorkflowError("发音服务未返回有效音频")
            temporary = audio_path.with_suffix(".tmp")
            temporary.write_bytes(audio)
            temporary.replace(audio_path)
        if os.environ.get("YOUDAO_SPEAK_DRY_RUN") == "1":
            print(str(audio_path))
            return
        subprocess.run(["/usr/bin/afplay", str(audio_path)], check=False)
    except Exception:
        if os.environ.get("YOUDAO_SPEAK_DRY_RUN") == "1":
            raise
        subprocess.run(["/usr/bin/say", text], check=False)


def main() -> None:
    command = sys.argv[1] if len(sys.argv) > 1 else "filter"
    if command == "filter":
        filter_query(sys.argv[2] if len(sys.argv) > 2 else "")
        return
    if command == "speak":
        voice = sys.argv[2] if len(sys.argv) > 2 else "us"
        text = sys.argv[3] if len(sys.argv) > 3 else ""
        speak(voice, text)
        return
    raise SystemExit(f"unknown command: {command}")


if __name__ == "__main__":
    main()
