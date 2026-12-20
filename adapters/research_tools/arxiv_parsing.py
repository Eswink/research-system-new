"""arXiv Atom feed 解析与归一化（与 `arxiv.py` 拆分，保持模块规模阈值）。

纯函数：Atom XML → 归一化 article dict；结构非法一律抛 `InvalidInputError`
（由 provider 归入 permanent 分类）。0 条命中是合法读数（arXiv API 对无结果搜索
返回空 feed），不编造。
"""

from __future__ import annotations

import xml.etree.ElementTree as ET

from packages.application.ports.errors import InvalidInputError

_ATOM_NS = "{http://www.w3.org/2005/Atom}"
_ARXIV_NS = "{http://arxiv.org/schemas/atom}"
#: 响应体积上限（与 efetch 同一口径；feed 不该超过它）。
_MAX_FEED_BYTES = 5 * 1024 * 1024

#: 兼容两种写法：带命名空间的标准 Atom / 不带命名空间的简化 feed。
_ENTRY_TAGS = (f"{_ATOM_NS}entry", "entry")


def ext_id_query(identifier: str) -> str:
    """按 arXiv id 取记录的 `id_list` 项（去掉历史 `arXiv:` 前缀，只留标识本身）。"""
    text = str(identifier).strip()
    return text[len("arXiv:") :] if text.lower().startswith("arxiv:") else text


def _text(entry: ET.Element, *names: str) -> str:
    for name in names:
        found = entry.find(name)
        if found is not None and found.text:
            return " ".join(found.text.split())
    return ""


def _authors(entry: ET.Element) -> str:
    names: list[str] = []
    for tag in (f"{_ATOM_NS}author", "author"):
        for author in entry.findall(tag):
            name = _text(author, f"{_ATOM_NS}name", "name")
            if name:
                names.append(name)
        if names:
            break
    return ", ".join(names)


def parse_atom_feed(content: str) -> list[dict[str, object]]:
    """Atom XML 文本 → 归一化 article dict 列表（结构非法 ⇒ `InvalidInputError`）。"""
    raw = content.encode("utf-8")
    if len(raw) > _MAX_FEED_BYTES:
        raise InvalidInputError("arxiv response exceeds 5MB limit")
    if b"<!ENTITY" in raw:
        raise InvalidInputError("arxiv response must not declare ENTITY")
    try:
        root = ET.fromstring(content)
    except ET.ParseError as exc:
        raise InvalidInputError(f"arxiv response is not well-formed XML: {exc}") from exc
    if not root.tag.endswith("feed") and root.tag != "feed":
        raise InvalidInputError("arxiv response root is not an Atom feed")
    entries: list[ET.Element] = []
    for tag in _ENTRY_TAGS:
        found = root.findall(tag)
        if found:
            entries = found
            break
    articles: list[dict[str, object]] = []
    for entry in entries:
        identifier = _text(
            entry,
            f"{_ATOM_NS}id",
            "id",
        )
        articles.append({
            "arxiv_id": identifier.rsplit("/", 1)[-1] if identifier else "",
            "url": identifier,
            "title": _text(entry, f"{_ATOM_NS}title", "title"),
            "summary": _text(entry, f"{_ATOM_NS}summary", "summary"),
            "authors": _authors(entry),
            "published": _text(entry, f"{_ATOM_NS}published", "published"),
            "journal_ref": _text(entry, f"{_ARXIV_NS}journal_ref", "journal_ref", "journal"),
        })
    return articles


def normalize_feed(content: str, query: str) -> dict[str, object]:
    """Atom feed 文本 → {query, count, ids, articles}（与 Europe PMC 同形）。"""
    articles = parse_atom_feed(content)
    ids = [str(article["arxiv_id"]) for article in articles if str(article.get("arxiv_id") or "")]
    return {"query": query, "count": len(articles), "ids": ids, "articles": articles}


#: 与 `ext_id_query` 同义（读取调用方易读名）。
extract_id_of = ext_id_query


__all__ = ["ext_id_query", "extract_id_of", "normalize_feed", "parse_atom_feed"]
