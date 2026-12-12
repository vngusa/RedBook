# -*- coding: utf-8 -*-
"""Клиент внешнего API со справочными данными о виде (описание и изображение).

По умолчанию используется открытый REST-API Википедии. Адрес задаёт администратор
в разделе «Настройки API и кеш»; в адресе должен быть маркер {name}.
"""
import json
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_API_URL = "https://ru.wikipedia.org/api/rest_v1/page/summary/{name}"
USER_AGENT = "RedBookKomi/1.0 (учебный проект; настольное приложение)"
MAX_JSON = 2 * 1024 * 1024
MAX_IMAGE = 3 * 1024 * 1024


class ApiError(Exception):
    pass


def build_url(template, name):
    if "{name}" not in template:
        raise ApiError("В адресе API нет маркера {name}")
    quoted = urllib.parse.quote(name.strip().replace(" ", "_"), safe="")
    return template.replace("{name}", quoted)


def _headers(api_key):
    h = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if api_key:
        h["Authorization"] = f"Bearer {api_key}"
        h["X-API-Key"] = api_key
    return h


def _get(url, headers, limit, timeout):
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read(limit + 1)
            ctype = resp.headers.get("Content-Type", "")
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise ApiError("API не нашёл данных об этом виде") from exc
        raise ApiError(f"API вернул ошибку {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ApiError("Нет связи с API") from exc
    if len(data) > limit:
        raise ApiError("Ответ API слишком большой")
    return data, ctype


def parse_response(payload):
    """Достаёт из JSON текст, заголовок, ссылку на изображение и страницу."""
    if not isinstance(payload, dict):
        raise ApiError("Неожиданный формат ответа API")
    text = next((str(payload[k]) for k in ("extract", "description", "summary", "text")
                 if payload.get(k)), "")
    image = None
    for key in ("thumbnail", "originalimage"):
        node = payload.get(key)
        if isinstance(node, dict) and node.get("source"):
            image = node["source"]
            break
    if not image:
        for key in ("image", "image_url", "imageUrl"):
            if isinstance(payload.get(key), str) and payload[key].startswith("http"):
                image = payload[key]
                break
    page = None
    urls = payload.get("content_urls")
    if isinstance(urls, dict) and isinstance(urls.get("desktop"), dict):
        page = urls["desktop"].get("page")
    return {"title": str(payload.get("title") or ""), "text": text, "image_url": image, "page_url": page}


def fetch_species_info(template, name, api_key="", timeout=6):
    """Возвращает {'title','text','image' (bytes|None),'url'}; при сбое — ApiError."""
    url = build_url(template, name)
    data, _ = _get(url, _headers(api_key), MAX_JSON, timeout)
    try:
        info = parse_response(json.loads(data.decode("utf-8")))
    except (ValueError, UnicodeDecodeError) as exc:
        raise ApiError("API вернул не JSON") from exc
    if not info["text"] and not info["image_url"]:
        raise ApiError("В ответе API нет описания и изображения")
    image = None
    if info["image_url"]:
        try:
            raw, ctype = _get(info["image_url"], {"User-Agent": USER_AGENT}, MAX_IMAGE, timeout)
            if ctype.startswith("image/"):
                image = raw
        except ApiError:
            image = None          # картинка необязательна
    return {"title": info["title"], "text": info["text"], "image": image,
            "url": info["page_url"] or url}
