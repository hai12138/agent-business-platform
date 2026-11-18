from urllib.parse import quote

from fastapi import Response

PREVIEW_MEDIA_TYPES = (
    "application/pdf", "image/png", "image/jpeg", "image/gif", "image/webp",
)


def attachment_response(name: str, media_type: str, data: bytes) -> Response:
    """Original bytes as a download: RFC 6266/5987 filename, declared media type, no sniffing."""
    fallback = "".join(c if 32 <= ord(c) < 127 and c not in '"\\\\%;' else "_" for c in name)
    return Response(
        data,
        media_type=media_type,
        headers={
            "Content-Disposition": f"attachment; filename=\"{fallback}\"; "
            f"filename*=UTF-8''{quote(name, safe='')}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )
