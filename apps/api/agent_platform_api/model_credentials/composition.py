"""Explicit local TEST assembly, without startup, migration or provider activation."""

from agent_platform_api.authorization.application import AccessApplication

from .authority import PlatformCredentialAuthority
from .domain import CredentialError
from .repository import PostgresCredentialRepository
from .service import ModelCredentialService
from .store import MemoryCredentialStore


def build_model_credentials(
    dsn: str,
    access: AccessApplication,
    *,
    worker_processes: int,
    reload_enabled: bool,
    reveal_enabled: bool = False,
) -> ModelCredentialService:
    """Construct only after the operator selects a single-process HTTPS TEST profile.

    The caller owns ingress, lifespan and independent database setup. This factory
    deliberately has no transport/provider argument: normal composition cannot claim
    synthetic tests are real connectivity, and cannot arm a paid request. It does
    not read environment variables, initialize rights or open any connection.
    """
    if type(worker_processes) is not int or worker_processes != 1 or reload_enabled is not False:
        raise CredentialError("credential_store_configuration")
    return ModelCredentialService(
        PostgresCredentialRepository(dsn),
        PlatformCredentialAuthority(access),
        MemoryCredentialStore(),
        reveal_enabled=reveal_enabled,
    )
