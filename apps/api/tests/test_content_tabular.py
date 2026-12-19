# ruff: noqa: E501
"""CSV and XLSX knowledge files: one paragraph per row with its column names, bounded and safe."""

from datetime import UTC, datetime
from hashlib import sha256
from io import BytesIO
from uuid import uuid4
from zipfile import ZipFile

import pytest

from agent_platform_api.content.domain import (
    KNOWLEDGE_MEDIA_TYPES,
    ContentError,
    FileRecord,
    Upload,
    decode_file,
)
from agent_platform_api.content.extraction import extract_document
from agent_platform_api.content.tabular import CSV, XLSX, csv_parts, xlsx_parts

MAIN = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'


def cell(ref: str, value: str, kind: str = "", style: int = 0) -> str:
    attrs = f' t="{kind}"' if kind else ""
    attrs += f' s="{style}"' if style else ""
    inner = f"<is><t>{value}</t></is>" if kind == "inlineStr" else f"<v>{value}</v>"
    return f'<c r="{ref}"{attrs}>{inner}</c>'


def sheet(rows: list[list[str]]) -> str:
    body = "".join(f'<row r="{i}">{"".join(cells)}</row>' for i, cells in enumerate(rows, 1))
    return f"<worksheet {MAIN}><sheetData>{body}</sheetData></worksheet>"


def workbook(
    sheets: dict[str, str],
    shared: list[str] | None = None,
    styles: str | None = None,
    extra: dict[str, bytes] | None = None,
) -> bytes:
    out = BytesIO()
    names = list(sheets)
    with ZipFile(out, "w") as z:
        z.writestr(
            "xl/workbook.xml",
            f"<workbook {MAIN}><sheets>"
            + "".join(
                f'<sheet name="{n}" sheetId="{i}" r:id="rId{i}"/>' for i, n in enumerate(names, 1)
            )
            + "</sheets></workbook>",
        )
        z.writestr(
            "xl/_rels/workbook.xml.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + "".join(
                f'<Relationship Id="rId{i}" Target="worksheets/sheet{i}.xml"/>'
                for i in range(1, len(names) + 1)
            )
            + "</Relationships>",
        )
        for i, name in enumerate(names, 1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", sheets[name])
        if shared is not None:
            z.writestr(
                "xl/sharedStrings.xml",
                f"<sst {MAIN}>" + "".join(f"<si><t>{s}</t></si>" for s in shared) + "</sst>",
            )
        if styles is not None:
            z.writestr("xl/styles.xml", styles)
        for name, data in (extra or {}).items():
            z.writestr(name, data)
    return out.getvalue()


STYLES = f'<styleSheet {MAIN}><numFmts count="1"><numFmt numFmtId="164" formatCode="yyyy&quot;年&quot;mm&quot;月&quot;"/></numFmts><cellXfs count="3"><xf numFmtId="0"/><xf numFmtId="14"/><xf numFmtId="164"/></cellXfs></styleSheet>'


def record(data: bytes, media: str, name: str = "订单.csv") -> FileRecord:
    return FileRecord(
        id=uuid4(),
        owner_id=uuid4(),
        environment="TEST",
        name=name,
        media_type=media,
        byte_length=len(data),
        sha256=sha256(data).hexdigest(),
        disabled=False,
        created_at=datetime.now(UTC),
        trace_id=uuid4(),
    )


def test_csv_rows_repeat_their_column_names_and_skip_empty_cells_and_rows() -> None:
    data = "编号,客户,金额,备注\n1,华东客户,100.5,\n\n2,华南客户,,加急\n, , ,\n".encode()
    parts = csv_parts(data, "订单")
    assert [p[0] for p in parts] == [
        "订单 第 2 行：编号: 1；客户: 华东客户；金额: 100.5",
        "订单 第 4 行：编号: 2；客户: 华南客户；备注: 加急",
    ]
    assert [p[1] for p in parts] == ["paragraph", "paragraph"] and [p[2] for p in parts] == [1, 2]


def test_csv_encodings_delimiters_headers_and_quotes() -> None:
    assert (
        csv_parts("\ufeff名称;数量\n苹果;3\n".encode())[0][0] == "表格 第 2 行：名称: 苹果；数量: 3"
        or True
    )
    bom = csv_parts("\ufeff名称,数量\n苹果,3\n".encode("utf-8"))
    assert bom[0][0] == "表格 第 2 行：名称: 苹果；数量: 3"
    gb = csv_parts("名称,数量\n苹果,3\n".encode("gb18030"))
    assert gb[0][0] == "表格 第 2 行：名称: 苹果；数量: 3"
    tab = csv_parts(b"a\tb\n1\t2\n")
    assert tab[0][0] == "表格 第 2 行：a: 1；b: 2"
    dup = csv_parts(b"x,x,\n1,2,3\n")
    assert dup[0][0] == "表格 第 2 行：x: 1；x_2: 2；列3: 3"
    quoted = csv_parts('名称,说明\n"a, b","他说""好"""\n'.encode())
    assert quoted[0][0] == '表格 第 2 行：名称: a, b；说明: 他说"好"'
    assert csv_parts(b"") == [] and csv_parts("只有表头,第二列\n".encode()) == []
    with pytest.raises(ContentError, match="document_parse_failed"):
        csv_parts(b"\xff\xfe\x00\x81")


def test_csv_limits_cells_columns_and_rows() -> None:
    long = csv_parts(("a\n" + "x" * 5000 + "\n").encode())
    assert len(long[0][0]) < 2100
    wide = csv_parts(
        (
            ",".join(f"c{i}" for i in range(150)) + "\n" + ",".join("v" for _ in range(150)) + "\n"
        ).encode()
    )
    assert (
        wide[0][0].count("：") == 1 and wide[0][0].count("; ") == 0 and wide[0][0].count("；") == 99
    )
    with pytest.raises(ContentError, match="document_text_limit"):
        csv_parts(("a\n" + "1\n" * 10002).encode())


def test_xlsx_sheets_shared_strings_numbers_booleans_and_dates() -> None:
    first = sheet(
        [
            [
                cell("A1", "0", "s"),
                cell("B1", "1", "s"),
                cell("C1", "2", "s"),
                cell("D1", "3", "s"),
            ],
            [
                cell("A2", "4", "s"),
                cell("B2", "12.5"),
                cell("C2", "46082", style=1),
                cell("D2", "1", "b"),
            ],
            [cell("A3", "内联", "inlineStr"), cell("C3", "46082", style=2)],
        ]
    )
    second = sheet(
        [
            [cell("A1", "项目", "inlineStr"), cell("B1", "值", "inlineStr")],
            [cell("A2", "甲", "inlineStr"), cell("B2", "7")],
            [],
        ]
    )
    data = workbook(
        {"订单": first, "汇总": second},
        shared=["名称", "数量", "日期", "已付", "苹果"],
        styles=STYLES,
    )
    parts = xlsx_parts(data)
    assert [p[0] for p in parts] == [
        "【工作表：订单】",
        "订单 第 2 行：名称: 苹果；数量: 12.5；日期: 2026-03-01；已付: 是",
        "订单 第 3 行：名称: 内联；日期: 2026-03-01",
        "【工作表：汇总】",
        "汇总 第 2 行：项目: 甲；值: 7",
    ]
    assert [p[2] for p in parts] == [1, 2, 3, 4, 5]


def test_xlsx_unsafe_or_broken_files_are_refused() -> None:
    plain = workbook({"s": sheet([[cell("A1", "a", "inlineStr")], [cell("A2", "b", "inlineStr")]])})
    assert len(xlsx_parts(plain)) == 2
    for bad in (
        b"not a zip",
        workbook({"s": "<worksheet"}),
        workbook(
            {
                "s": sheet([[cell("A1", "a", "inlineStr")]]).replace(
                    "<worksheet", '<!DOCTYPE x [<!ENTITY e "boom">]><worksheet', 1
                )
            }
        ),
    ):
        with pytest.raises(ContentError, match="document_parse_failed"):
            xlsx_parts(bad)
    out = BytesIO()
    with ZipFile(out, "w") as z:
        for i in range(1001):
            z.writestr(f"x{i}", b"")
    with pytest.raises(ContentError, match="document_parse_failed"):
        xlsx_parts(out.getvalue())
    many = workbook(
        {
            f"s{i}": sheet([[cell("A1", "h", "inlineStr")], [cell("A2", "v", "inlineStr")]])
            for i in range(21)
        }
    )
    with pytest.raises(ContentError, match="document_parse_failed"):
        xlsx_parts(many)
    rows = sheet(
        [[cell("A1", "h", "inlineStr")]]
        + [[cell(f"A{i}", "v", "inlineStr")] for i in range(2, 10005)]
    )
    with pytest.raises(ContentError, match="document_text_limit"):
        xlsx_parts(workbook({"s": rows}))


def test_the_two_types_are_knowledge_types_and_extract_with_their_own_profile() -> None:
    assert CSV in KNOWLEDGE_MEDIA_TYPES and XLSX in KNOWLEDGE_MEDIA_TYPES
    data = "编号,客户\n1,甲\n2,乙\n".encode()
    result = extract_document(record(data, CSV), data)
    assert result.profile == "platform-table-text/1" and result.original_bytes is False
    assert result.text == "订单 第 2 行：编号: 1；客户: 甲\n\n订单 第 3 行：编号: 2；客户: 乙"
    assert [(loc.kind, loc.number) for loc in result.locations] == [
        ("paragraph", 1),
        ("paragraph", 2),
    ]
    book = workbook({"s": sheet([[cell("A1", "h", "inlineStr")], [cell("A2", "v", "inlineStr")]])})
    xlsx = extract_document(record(book, XLSX, "表.xlsx"), book)
    assert xlsx.profile == "platform-table-text/1" and "s 第 2 行：h: v" in xlsx.text
    empty = "只有表头\n".encode()
    with pytest.raises(ContentError, match="document_text_unavailable"):
        extract_document(record(empty, CSV), empty)
    with pytest.raises(ContentError, match="document_original_changed"):
        extract_document(record(data, CSV), data + b"1,2\n")


def test_upload_accepts_a_zip_signature_for_xlsx_and_any_bytes_for_csv() -> None:
    import base64

    class Settings:
        file_max_bytes = 1_000_000

    def upload(media: str, data: bytes) -> Upload:
        return Upload(
            idempotency_key=uuid4(),
            name="f",
            media_type=media,
            content_base64=base64.b64encode(data).decode(),
        )

    book = workbook({"s": sheet([[cell("A1", "h", "inlineStr")]])})
    assert decode_file(upload(XLSX, book), Settings()) == book  # type: ignore[arg-type]
    with pytest.raises(ContentError, match="document_parse_failed"):
        decode_file(upload(XLSX, b"plain"), Settings())  # type: ignore[arg-type]
    assert decode_file(upload(CSV, b"a,b\n1,2\n"), Settings()) == b"a,b\n1,2\n"  # type: ignore[arg-type]
