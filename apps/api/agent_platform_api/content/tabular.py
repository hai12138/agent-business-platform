"""CSV and XLSX knowledge files as text: one paragraph per data row, the header repeated in it.

Format of a row paragraph (documented contract of profile `platform-table-text/1`):

    <sheet or file name> 第 <row number> 行：<column>: <value>；<column>: <value>；…

so every chunk carries its column names. Empty cells are left out; an XLSX sheet starts
with its own `【工作表：<name>】` paragraph. Limits: 20 sheets, 10,000 data rows in all, 100
columns, 2,000 characters per cell, 2 MiB of text (the document limit), 1,000 ZIP entries and
8 MiB per XML part of an XLSX. XLSX is read with the standard library (ZIP + XML, no DTD or
entity); dates are recognised by their number format."""

from __future__ import annotations

import csv
import re
from datetime import datetime, timedelta
from io import BytesIO, StringIO
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

from .domain import ContentError

CSV = "text/csv"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MAX_ROWS = 10000
MAX_COLUMNS = 100
MAX_CELL_CHARS = 2000
MAX_SHEETS = 20
MAX_PART_BYTES = 8 * 1024 * 1024
SEPARATOR = "；"
MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
PACKAGE_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"
BUILTIN_DATES = {14, 15, 16, 17, 18, 19, 20, 21, 22, 45, 46, 47}
DATE_FORMAT = re.compile(r"[ymdhs]", re.I)
Part = tuple[str, str, int]


def _headers(row: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    names: list[str] = []
    for index, value in enumerate(row[:MAX_COLUMNS], 1):
        name = value.strip()[:80] or f"列{index}"
        seen[name] = seen.get(name, 0) + 1
        names.append(name if seen[name] == 1 else f"{name}_{seen[name]}")
    return names


def _line(label: str, number: int, headers: list[str], values: list[str]) -> str | None:
    cells = [
        f"{name}: {value.strip()[:MAX_CELL_CHARS]}"
        for name, value in zip(headers, values, strict=False)
        if value is not None and value.strip()
    ]
    return f"{label} 第 {number} 行：{SEPARATOR.join(cells)}" if cells else None


def _rows_to_parts(
    label: str, rows: list[list[str]], start: int, header: bool = True
) -> list[Part]:
    iterator = iter(rows)
    headers: list[str] | None = None
    for first in iterator:
        if any(cell.strip() for cell in first):
            headers = _headers(first)
            break
    if headers is None:
        return []
    parts: list[Part] = []
    number = 1
    for values in iterator:
        number += 1
        line = _line(label, number, headers, values)
        if line is not None:
            parts.append((line, "paragraph", start + len(parts)))
            if len(parts) > MAX_ROWS:
                raise ContentError("document_text_limit", 422)
    return parts


def csv_parts(data: bytes, name: str = "表格") -> list[Part]:
    try:
        text = data.decode("utf-8-sig", errors="strict")
    except UnicodeError:
        try:
            text = data.decode("gb18030", errors="strict")
        except UnicodeError:
            raise ContentError("document_parse_failed", 422) from None
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    try:
        rows = []
        for row in csv.reader(StringIO(text, newline=""), dialect):
            rows.append(row)
            if len(rows) > MAX_ROWS + 1:
                raise ContentError("document_text_limit", 422)
    except csv.Error:
        raise ContentError("document_parse_failed", 422) from None
    return _rows_to_parts(name, rows, 1)


def _xml(archive: ZipFile, name: str) -> ElementTree.Element:
    entry = archive.getinfo(name)
    if entry.file_size > MAX_PART_BYTES:
        raise ContentError("document_text_limit", 422)
    xml = archive.read(entry)
    if b"<!DOCTYPE" in xml or b"<!ENTITY" in xml:
        raise ContentError("document_parse_failed", 422)
    return ElementTree.fromstring(xml)


def _column(reference: str) -> int:
    letters = re.match(r"[A-Z]+", reference or "")
    if letters is None:
        raise ValueError("cell reference")
    value = 0
    for char in letters.group():
        value = value * 26 + ord(char) - 64
    return value - 1


def _shared(archive: ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in archive.namelist():
        return []
    root = _xml(archive, "xl/sharedStrings.xml")
    return ["".join(t.text or "" for t in item.iter(MAIN + "t")) for item in root.iter(MAIN + "si")]


def _date_styles(archive: ZipFile) -> set[int]:
    if "xl/styles.xml" not in archive.namelist():
        return set()
    root = _xml(archive, "xl/styles.xml")
    custom = {
        int(n.get("numFmtId", "0")): n.get("formatCode", "") for n in root.iter(MAIN + "numFmt")
    }
    dates: set[int] = set()
    formats = root.find(MAIN + "cellXfs")
    for index, xf in enumerate(formats if formats is not None else []):
        fmt = int(xf.get("numFmtId", "0"))
        code = re.sub(r'"[^"]*"|\[[^\]]*\]', "", custom.get(fmt, ""))
        if fmt in BUILTIN_DATES or (fmt in custom and DATE_FORMAT.search(code)):
            dates.add(index)
    return dates


def _serial(value: str) -> str:
    number = float(value)
    moment = datetime(1899, 12, 30) + timedelta(days=number)
    return moment.date().isoformat() if number == int(number) else moment.isoformat(sep=" ")


def _sheet_rows(archive: ZipFile, path: str, shared: list[str], dates: set[int]) -> list[list[str]]:
    root = _xml(archive, path)
    rows: list[list[str]] = []
    for row in root.iter(MAIN + "row"):
        values: list[str] = []
        for cell in row.iter(MAIN + "c"):
            index = _column(cell.get("r", "")) if cell.get("r") else len(values)
            if index >= MAX_COLUMNS:
                continue
            kind, v = cell.get("t", "n"), cell.find(MAIN + "v")
            if kind == "inlineStr":
                text = "".join(t.text or "" for t in cell.iter(MAIN + "t"))
            elif v is None or v.text is None:
                text = ""
            elif kind == "s":
                text = shared[int(v.text)]
            elif kind == "b":
                text = "是" if v.text == "1" else "否"
            elif kind == "n" and int(cell.get("s", "0")) in dates:
                text = _serial(v.text)
            else:
                text = v.text
            values.extend([""] * (index + 1 - len(values)))
            values[index] = text
        rows.append(values)
        if len(rows) > MAX_ROWS + 1:
            raise ContentError("document_text_limit", 422)
    return rows


def xlsx_parts(data: bytes) -> list[Part]:
    try:
        with ZipFile(BytesIO(data)) as archive:
            if len(archive.infolist()) > 1000:
                raise ContentError("document_parse_failed", 422)
            workbook = _xml(archive, "xl/workbook.xml")
            relations = {
                r.get("Id"): r.get("Target", "")
                for r in _xml(archive, "xl/_rels/workbook.xml.rels").iter(
                    PACKAGE_REL + "Relationship"
                )
            }
            sheets = list(workbook.iter(MAIN + "sheet"))
            if not sheets or len(sheets) > MAX_SHEETS:
                raise ContentError("document_parse_failed", 422)
            shared, dates = _shared(archive), _date_styles(archive)
            parts: list[Part] = []
            for sheet in sheets:
                target = relations.get(sheet.get(REL + "id"), "")
                path = target.lstrip("/") if target.startswith("/") else "xl/" + target
                name = (sheet.get("name") or "工作表")[:80]
                found = _rows_to_parts(name, _sheet_rows(archive, path, shared, dates), 1)
                if found:
                    parts.append((f"【工作表：{name}】", "paragraph", 1))
                    parts.extend(found)
                if len(parts) > MAX_ROWS + MAX_SHEETS:
                    raise ContentError("document_text_limit", 422)
            return [(text, kind, i) for i, (text, kind, _n) in enumerate(parts, 1)]
    except ContentError:
        raise
    except (BadZipFile, KeyError, ValueError, IndexError, RuntimeError, ElementTree.ParseError):
        raise ContentError("document_parse_failed", 422) from None


def _table(rows: list[list[str]]) -> tuple[list[str], list[list[str]]]:
    """(headers, data rows) of the first non-empty row onwards; empty rows are left out."""
    iterator = iter(rows)
    for first in iterator:
        if any(cell.strip() for cell in first):
            headers = _headers(first)
            body = [
                [
                    (row[i] if i < len(row) else "").strip()[:MAX_CELL_CHARS]
                    for i in range(len(headers))
                ]
                for row in iterator
                if any(cell.strip() for cell in row)
            ]
            if len(body) > MAX_ROWS:
                raise ContentError("document_text_limit", 422)
            return headers, body
    return [], []


def table_rows(data: bytes, name: str) -> tuple[list[str], list[list[str]]]:
    """Headers and rows of a CSV file or of the first non-empty XLSX sheet (data-table import)."""
    if name.lower().endswith(".csv"):
        try:
            text = data.decode("utf-8-sig", errors="strict")
        except UnicodeError:
            try:
                text = data.decode("gb18030", errors="strict")
            except UnicodeError:
                raise ContentError("document_parse_failed", 422) from None
        try:
            dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel
        try:
            rows = list(csv.reader(StringIO(text, newline=""), dialect))
        except csv.Error:
            raise ContentError("document_parse_failed", 422) from None
        if len(rows) > MAX_ROWS + 1:
            raise ContentError("document_text_limit", 422)
        return _table(rows)
    if not name.lower().endswith(".xlsx"):
        raise ContentError("document_type_unsupported", 422)
    try:
        with ZipFile(BytesIO(data)) as archive:
            if len(archive.infolist()) > 1000:
                raise ContentError("document_parse_failed", 422)
            workbook = _xml(archive, "xl/workbook.xml")
            relations = {
                r.get("Id"): r.get("Target", "")
                for r in _xml(archive, "xl/_rels/workbook.xml.rels").iter(
                    PACKAGE_REL + "Relationship"
                )
            }
            shared, dates = _shared(archive), _date_styles(archive)
            for sheet in list(workbook.iter(MAIN + "sheet"))[:MAX_SHEETS]:
                target = relations.get(sheet.get(REL + "id"), "")
                path = target.lstrip("/") if target.startswith("/") else "xl/" + target
                headers, body = _table(_sheet_rows(archive, path, shared, dates))
                if headers:
                    return headers, body
            return [], []
    except ContentError:
        raise
    except (BadZipFile, KeyError, ValueError, IndexError, RuntimeError, ElementTree.ParseError):
        raise ContentError("document_parse_failed", 422) from None
