"""Static HTML text projection; never executes scripts or fetches linked resources."""

from html.parser import HTMLParser

from .domain import ContentError

_OMIT = {"script", "style", "template", "noscript", "head", "svg", "canvas"}
_BREAK = {
    "p",
    "div",
    "section",
    "article",
    "main",
    "header",
    "footer",
    "li",
    "tr",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "blockquote",
    "pre",
    "table",
}


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.omitted: list[str] = []
        self.parts: list[str] = []
        self.current: list[str] = []
        self.size = 0

    def flush(self) -> None:
        text = "".join(self.current).strip()
        self.current = []
        if text:
            self.parts.append(text)
        if len(self.parts) > 10000:
            raise ContentError("document_text_limit", 422)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _OMIT:
            self.omitted.append(tag)
        if self.omitted:
            return
        if tag in _BREAK:
            self.flush()
        elif tag == "br":
            self.current.append("\n")
        elif tag in ("td", "th") and self.current:
            self.current.append("\t")

    def handle_endtag(self, tag: str) -> None:
        if self.omitted:
            if tag == self.omitted[-1]:
                self.omitted.pop()
            return
        if tag in _BREAK:
            self.flush()

    def handle_data(self, data: str) -> None:
        if not self.omitted:
            self.size += len(data.encode("utf-8"))
            if self.size > 2 * 1024 * 1024:
                raise ContentError("document_text_limit", 422)
            self.current.append(data)


def html_parts(data: bytes) -> list[tuple[str, str, int]]:
    try:
        parser = _Text()
        parser.feed(data.decode("utf-8-sig", errors="strict"))
        parser.close()
        parser.flush()
        return [(text, "paragraph", number) for number, text in enumerate(parser.parts, 1)]
    except (UnicodeError, ValueError, RecursionError):
        raise ContentError("document_parse_failed", 422) from None
