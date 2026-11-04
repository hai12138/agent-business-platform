# Retained document originals and attributed text /1

Authority: approved current-local completion plan L04. TXT/Markdown stay byte-preserving.
File upload additionally accepts `application/pdf` and
`application/vnd.openxmlformats-officedocument.wordprocessingml.document`, within the same 2 MiB
file / 64 MiB retained capacity. The original File/receipt/source association semantics, ownership,
independent read authority and immutable bytes/digests are unchanged. A format header is checked at
upload; saving a file is not successful text extraction, engine parsing, indexing or publication.

`GET /v1/files/{id}/text` requires the exact same current File read and enabled-original checks as
File download. It returns no-store `DocumentText`: file ID, original SHA-256, versioned extraction
profile, text and its SHA-256/UTF-8 byte length, `original_bytes`, and ordered locations. Locations
use half-open UTF-8 byte offsets in the returned text, with the one-based original PDF page or DOCX
main-body paragraph number. Empty pages/paragraphs retain their numbering. TXT/Markdown returns
exact original text. PDF/DOCX returns `original_bytes=false`; it never claims binary byte identity.

Profile `platform-document-text/1;pypdf=6.21.4` uses the pinned upstream pypdf normal text extractor
for at most 100 PDF pages, and the Python standard ZIP/XML readers for DOCX main-body paragraphs
(including table-cell paragraphs, tabs and line breaks). Empty bodies have no successful text
projection. Scan-only/OCR, encrypted PDFs, DOCX headers/footers, images and embedded objects are
outside this profile. Invalid documents return explicit parse/format errors; source files remain
retained. The derived text cap is 2 MiB. No model, engine, remote resource or script is invoked.

`content_document_formats.up.sql` replaces only the File media-type check using an additive validated
constraint before dropping the superseded check. Existing bytes/rows and all other constraints
remain. Down refuses compatibility removal if any new binary original is retained. Application
rollback must preserve binary read support once such originals exist. This SQL is an independently
recorded increment for later L11 installation reconciliation, not a rewrite of registered 0050.

The existing original-preview modal marks binary text as extracted, groups it by location and keeps
bounded scrolling. The browser validates original digest, extraction profile, text digest and ranges,
and hides results after session change/expiry. An extraction is not an indexing/online-retrieval
result; the old rc2 finite profile stays unchanged until the separate reusable execution path lands.
