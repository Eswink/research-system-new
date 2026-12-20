"""web_allowlist 的 HTML 解析辅助（自 `web_allowlist.py` 拆出守 450 行）。"""

from __future__ import annotations

from html.parser import HTMLParser


class ResultLinks(HTMLParser):
    """从搜索页 HTML 收集 `result__a` 链接（DuckDuckGo html 形态；无结果 ⇒ 空）。"""

    def __init__(self) -> None:
        super().__init__()
        self._current: dict[str, str] | None = None
        self._depth = 0
        self.items: list[dict[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {name: value or "" for name, value in attrs}
        if tag == "a" and "result__a" in attributes.get("class", ""):
            self._current = {"href": attributes.get("href", ""), "title": ""}
            self._depth = 1
            return
        if self._current is not None:
            self._depth += 1

    def handle_endtag(self, tag: str) -> None:
        del tag
        if self._current is not None:
            self._depth -= 1
            if self._depth <= 0:
                self.items.append(self._current)
                self._current = None

    def handle_data(self, data: str) -> None:
        if self._current is not None:
            self._current["title"] += data


class _TextExtractor(HTMLParser):
    """HTML → 文本（去 script/style、块级换行）。"""

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        del attrs
        if tag in ("script", "style"):
            self._skip += 1
        elif tag in ("p", "br", "div", "li", "h1", "h2", "h3", "tr"):
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style") and self._skip:
            self._skip -= 1

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def extract_text(content: bytes) -> str:
    raw = content.decode("utf-8", errors="replace")
    lower = raw.lower()
    text = raw
    if "<html" in lower or "<body" in lower or "<p" in lower:
        parser = _TextExtractor()
        parser.feed(raw)
        text = "".join(parser.parts)
    lines = [" ".join(line.split()) for line in text.splitlines()]
    return "\n".join(line for line in lines if line)
