"""Check selected files before reading key bytes; never repair permissions implicitly."""

import os
import stat
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def validate_tls_paths(certificate: Path, private_key: Path) -> tuple[Path, Path]:
    if certificate.is_symlink() or private_key.is_symlink():
        raise ValueError("tls_symlink_denied")
    cert, key = certificate.resolve(strict=True), private_key.resolve(strict=True)
    web = (ROOT / "apps/web").resolve()
    if cert == key or any(path.is_relative_to(web) for path in (cert, key)):
        raise ValueError("tls_web_exposure_denied")
    if not stat.S_ISREG(cert.stat().st_mode) or not stat.S_ISREG(key.stat().st_mode):
        raise ValueError("regular_tls_files_required")
    info = key.stat()
    if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
        raise ValueError("private_tls_key_permissions_required")
    return cert, key
