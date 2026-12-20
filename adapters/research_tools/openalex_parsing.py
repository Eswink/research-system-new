"""OpenAlex 响应解析与归一化（与 `openalex.py` 拆分，保持模块规模阈值）。

纯函数：OpenAlex JSON → 归一化 dict；结构非法一律抛 `InvalidInputError`
（由 provider 归入 permanent 分类）。
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from packages.application.ports.errors import InvalidInputError


def _as_text(raw: object) -> str:
    """标量 → 去空白字符串；None / 非标量 ⇒ 空串（与 Europe PMC 同口径）。"""
    if raw is None:
        return ""
    if isinstance(raw, str):
        return raw.strip()
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return str(raw)
    return ""


def _as_count(raw: object) -> int:
    if raw is None:
        return 0
    if isinstance(raw, bool):
        raise InvalidInputError("openalex count must not be a boolean")
    if isinstance(raw, int):
        return raw
    if isinstance(raw, str) and raw.strip().isdigit():
        return int(raw.strip())
    raise InvalidInputError("openalex count must be an integer")


def _identifier_of(work: Mapping[str, Any]) -> str:
    return _as_text(work.get("doi")) or _as_text(work.get("id"))


def _authors_of(work: Mapping[str, Any]) -> str:
    raw = work.get("authorships")
    if not isinstance(raw, list):
        return ""
    names: list[str] = []
    for item in raw:
        if not isinstance(item, Mapping):
            continue
        author = item.get("author")
        if isinstance(author, Mapping):
            name = _as_text(author.get("display_name"))
            if name:
                names.append(name)
    return ", ".join(names)


def _primary_location(work: Mapping[str, Any]) -> str:
    location = work.get("primary_location")
    if not isinstance(location, Mapping):
        return ""
    source = location.get("source")
    if isinstance(source, Mapping):
        return _as_text(source.get("display_name"))
    return ""


def normalize_work(work: Mapping[str, Any]) -> dict[str, object]:
    """OpenAlex 单条 work → 归一化 article dict（缺失字段空串 / 0）。"""
    return {
        "id": _as_text(work.get("id")),
        "doi": _as_text(work.get("doi")),
        "title": _as_text(work.get("title") or work.get("display_name")),
        "year": _as_text(work.get("publication_year")),
        "authors": _authors_of(work),
        "journal": _primary_location(work),
        "type": _as_text(work.get("type")),
    }


def normalize_work_list(payload: Mapping[str, Any], query: str) -> dict[str, object]:
    """OpenAlex `/works?search=` JSON → {query, count, ids, articles}。"""
    results = payload.get("results")
    if not isinstance(results, list):
        raise InvalidInputError("openalex search response missing results list")
    articles = [normalize_work(item) for item in results if isinstance(item, Mapping)]
    ids = [identifier for article in articles if (identifier := _identifier_of(article))]
    meta = payload.get("meta")
    raw_count = meta.get("count", len(articles)) if isinstance(meta, Mapping) else len(articles)
    count = _as_count(raw_count)
    return {"query": query, "count": count, "ids": ids, "articles": articles}


def normalize_single_work(payload: Mapping[str, Any], identifier: str) -> dict[str, object]:
    """OpenAlex `/works/{id}` JSON → 元数据 + 引用图计数与标识。"""
    if "id" not in payload or not _as_text(payload.get("id")):
        raise InvalidInputError("openalex work response missing id")
    article = normalize_work(payload)
    referenced = payload.get("referenced_works")
    related = payload.get("related_works")
    article.update({
        "cited_by_count": _as_count(payload.get("cited_by_count")),
        "referenced_works_count": len(referenced) if isinstance(referenced, list) else 0,
        "referenced_works": [str(item) for item in (referenced or [])[:10]]
        if isinstance(referenced, list)
        else [],
        "related_works": [str(item) for item in (related or [])[:10]]
        if isinstance(related, list)
        else [],
    })
    return {"identifier": identifier, "article": article}


__all__ = ["normalize_single_work", "normalize_work", "normalize_work_list"]
