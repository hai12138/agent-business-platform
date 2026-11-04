"""Real parser checks over manufactured documents, without engine/model calls."""

from datetime import UTC, datetime
from hashlib import sha256
from io import BytesIO
from uuid import uuid4
from zipfile import ZipFile

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from agent_platform_api.content.domain import ContentError, FileRecord
from agent_platform_api.content.extraction import DOCX, extract_document


def pdf(text: str = "Close the completed work order", *, encrypted: bool = False) -> bytes:
    writer = PdfWriter()
    for words in (text, "Second page source"):
        page = writer.add_blank_page(width=300, height=200)
        font = DictionaryObject({NameObject('/Type'): NameObject('/Font'),
                                 NameObject('/Subtype'): NameObject('/Type1'),
                                 NameObject('/BaseFont'): NameObject('/Helvetica')})
        page[NameObject('/Resources')] = DictionaryObject({
            NameObject('/Font'): DictionaryObject({NameObject('/F1'): writer._add_object(font)})})
        stream = DecodedStreamObject()
        stream.set_data(f'BT /F1 12 Tf 20 100 Td ({words}) Tj ET'.encode())
        page[NameObject('/Contents')] = writer._add_object(stream)
    if encrypted:
        writer.encrypt('synthetic-only')
    result = BytesIO()
    writer.write(result)
    return result.getvalue()


def docx() -> bytes:
    body = '''<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
    <w:body><w:p><w:r><w:t>处理完成后</w:t><w:tab/><w:t>关闭工单。</w:t></w:r></w:p>
    <w:tbl><w:tr><w:tc><w:p><w:r><w:t>报修地点</w:t><w:br/><w:t>设备间</w:t></w:r></w:p>
    </w:tc></w:tr></w:tbl></w:body></w:document>'''
    result = BytesIO()
    with ZipFile(result, 'w') as archive:
        archive.writestr('word/document.xml', body.encode())
    return result.getvalue()


def record(data: bytes, media: str) -> FileRecord:
    return FileRecord(id=uuid4(), owner_id=uuid4(), environment='TEST', name='sample',
                      media_type=media, byte_length=len(data), sha256=sha256(data).hexdigest(),
                      disabled=False, created_at=datetime.now(UTC), trace_id=uuid4())


def test_real_pdf_keeps_page_locations_and_original_digest() -> None:
    data = pdf()
    file = record(data, 'application/pdf')
    result = extract_document(file, data)
    assert not result.original_bytes and result.source_sha256 == file.sha256
    assert result.text == 'Close the completed work order\n\nSecond page source'
    assert [(p.kind, p.number) for p in result.locations] == [('page', 1), ('page', 2)]
    raw = result.text.encode()
    assert raw[result.locations[1].start:result.locations[1].end] == b'Second page source'
    assert result.text_sha256 == sha256(raw).hexdigest()
    assert result == extract_document(file, data)


def test_real_docx_keeps_unicode_paragraph_and_table_order() -> None:
    data = docx()
    result = extract_document(record(data, DOCX), data)
    assert result.text == '处理完成后\t关闭工单。\n\n报修地点\n设备间'
    assert [p.number for p in result.locations] == [1, 2]
    raw = result.text.encode()
    assert raw[result.locations[1].start:result.locations[1].end].decode() == '报修地点\n设备间'
    assert not result.original_bytes


def test_plain_text_stays_original_bytes_including_line_endings() -> None:
    data = 'e\u0301\r\n中文\t尾部\n'.encode()
    result = extract_document(record(data, 'text/markdown'), data)
    assert result.original_bytes and result.text.encode() == data
    assert result.locations[0].start == 0 and result.locations[0].end == len(data)


@pytest.mark.parametrize('kind', ['encrypted', 'blank', 'corrupt', 'changed', 'docx'])
def test_unavailable_text_is_explicit_and_never_success(kind: str) -> None:
    if kind == 'encrypted':
        data, media, code = pdf(encrypted=True), 'application/pdf', 'document_password_required'
    elif kind == 'blank':
        writer = PdfWriter()
        writer.add_blank_page(200, 200)
        output = BytesIO()
        writer.write(output)
        data, media, code = output.getvalue(), 'application/pdf', 'document_text_unavailable'
    elif kind == 'docx':
        data, media, code = b'PK\x03\x04broken', DOCX, 'document_parse_failed'
    else:
        data, media, code = b'%PDF-broken', 'application/pdf', 'document_parse_failed'
    file = record(data, media)
    if kind == 'changed':
        data += b'changed'
        code = 'document_original_changed'
    with pytest.raises(ContentError, match=code):
        extract_document(file, data)


def test_text_read_route_reuses_file_read_authority() -> None:
    from agent_platform_api.authorization.http import _route
    path = '/v1/files/' + str(uuid4())
    assert _route('GET', path + '/text', b'').operation == _route('GET', path, b'').operation
