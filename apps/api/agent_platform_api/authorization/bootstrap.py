"""Explicit local operator command; never imported by an HTTP route for initialization."""

import argparse
import sys
from collections.abc import Sequence
from typing import NoReturn
from uuid import UUID

from agent_platform_api.persistence.access_repository import PostgresAccessRepository

from .configuration import read_bootstrap_configuration_from_environment


class _ArgumentError(Exception):
    pass


class _SafeParser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        # argparse's default error includes raw argv, which could contain a pasted secret.
        raise _ArgumentError


def main(argv: Sequence[str] | None = None) -> int:
    parser = _SafeParser(
        description="Locally initialize bounded platform access administration once."
    )
    parser.add_argument("--platform-user-id", type=UUID, required=True)
    try:
        arguments = parser.parse_args(argv)
    except _ArgumentError:
        print("Supply exactly --platform-user-id UUID; use --help for usage.", file=sys.stderr)
        return 2
    configuration = read_bootstrap_configuration_from_environment()
    if configuration is None:
        print(
            "Explicit valid database, trusted issuer and environment are required.", file=sys.stderr
        )
        return 2
    try:
        role_id = PostgresAccessRepository(configuration.dsn).bootstrap(
            arguments.platform_user_id,
            configuration.environment,
            trusted_issuer=configuration.trusted_issuer,
        )
    except Exception:
        # Process boundary: connection and policy failures must not leak DSNs or credentials.
        print(
            "Access initialization was not confirmed. Inspect the persisted state before retrying.",
            file=sys.stderr,
        )
        return 1
    print(f"Access initialization completed. Administrator role: {role_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
