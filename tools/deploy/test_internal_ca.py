from __future__ import annotations

import ssl
from pathlib import Path

from cryptography import x509

from tools.deploy import internal_ca


def test_generates_a_ca_signed_server_certificate_for_platform_and_is_idempotent(
    tmp_path: Path,
) -> None:
    assert internal_ca.generate(tmp_path) is True
    assert internal_ca.generate(tmp_path) is False
    cert = x509.load_pem_x509_certificate((tmp_path / "server.pem").read_bytes())
    names = cert.extensions.get_extension_for_class(
        x509.SubjectAlternativeName
    ).value.get_values_for_type(x509.DNSName)
    assert names == ["platform"]
    assert (tmp_path / "server-key.pem").stat().st_mode & 0o777 == 0o600
    context = ssl.create_default_context(cafile=str(tmp_path / "ca.pem"))
    context.load_cert_chain(
        tmp_path / "server.pem", tmp_path / "server-key.pem"
    )  # key matches the certificate
