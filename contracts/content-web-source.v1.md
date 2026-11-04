# Explicit webpage capture /1

Authority: approved current-local completion plan L04. This extends normal File/source entry,
without an engine/model call, automatic crawl, source publication or new authority grant.

`POST /v1/web-source-captures` accepts `{url,name,environment:"TEST",idempotency_key}`. The current
Human must have independent File/create authority, checked before the fetch and again before
storage. It fetches one explicit HTTP(S) URL with no cookies, credentials, redirects, scripts or
linked resources. The initial profile accepts an identity-encoded UTF-8 HTML response, HTTP 200,
at most the current 2 MiB File limit, within one 20-second network deadline. Unsupported encoding,
redirect, unavailable/empty text and fetch failures are explicit errors, not successful capture.
This is static HTML extraction; authenticated pages, script-rendered content and crawling are not
claimed. Capture preserves response bytes, not a browser DOM snapshot.

A successful capture atomically stores the immutable original HTML File, `platform_content.web_origin`
(URL and capture timestamp), the File event and the existing actor/key `file.create` receipt. The
request digest includes the capture operation and exact URL/name/environment. A completed duplicate
returns the same File before fetching again. Concurrent pre-commit GETs may both observe the page,
but serialization accepts only the original receipt/bytes. Reusing a key for a different request is
a conflict. Fetching itself performs no write to the remote page and no model call.

The normal explicit knowledge source association is a separate revision-checked command. Lost
responses use the existing File receipt lookup, followed by explicit association of that File;
no automatic new capture or source overwrite. A failed association retains the captured original.

`GET /v1/files/{id}/web-origin` requires current File/read and an enabled File and returns no-store
`{file_id,url,captured_at,response_status:200,media_type:"text/html",encoding:"utf-8"}`.
`GET /v1/files/{id}/text` projects static HTML with `platform-html-text/1`: ordered block paragraphs,
UTF-8 byte ranges, decoded character references, inline text, line breaks and table cells. Head,
script, style, template, noscript, SVG and canvas content is excluded. The projection is explicitly
not byte-identical to the HTML; original digest, text digest and positions remain separate. It is
not a computed-visibility/browser-layout engine. The ordinary preview renders escaped text only
and provides the retained source URL/time. Normal rc2 processing uses this attributed projection.

The independent `content_web_sources` up/down increment adds one immutable provenance table and
broadens the existing File media constraint. It does not modify registered migrations or existing
rows. Down refuses while any HTML/origin remains; rollback must retain read support for captured
sources. Later L11 reconciles this installed increment with the upgrade manifest.
