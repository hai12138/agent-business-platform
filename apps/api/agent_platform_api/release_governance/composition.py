from fastapi import FastAPI

from agent_platform_api.agent.assembly import AgentAssemblyService
from agent_platform_api.agent.runtime_composition import AgentRuntimeServices
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.development import PlatformAccessMode
from agent_platform_api.persistence.release_center_repository import PostgresReleaseRepository

from .authority import ReleaseAuthority
from .service import ReleaseService
from .source import PlatformReleaseSource


def install_release_center(app: FastAPI, dsn: str) -> None:
    """Explicit composition after schema installation. No migrations, grants or network calls."""
    access = getattr(app.state, "access_application", None)
    runtime = getattr(app.state, "agent_runtime_services", None)
    assembly = getattr(app.state, "agent_assembly", None)
    if (
        not isinstance(access, AccessApplication)
        or access.environment != "TEST"
        or access.authorization.platform_access_mode != PlatformAccessMode.ENFORCED
        or not isinstance(runtime, AgentRuntimeServices)
        or not isinstance(assembly, AgentAssemblyService)
        or getattr(access.repository, "_dsn", None) != dsn
        or getattr(access.directory, "_dsn", None) != dsn
        or getattr(runtime.availability.administration.repository, "_dsn", None) != dsn
        or getattr(runtime.availability.repository, "_dsn", None) != dsn
        or getattr(assembly.repository, "_dsn", None) != dsn
    ):
        raise ValueError("release_requires_authenticated_test_graph")
    service = ReleaseService(
        PostgresReleaseRepository(dsn),
        ReleaseAuthority(access),
        PlatformReleaseSource(assembly, runtime),
    )
    app.state.release_service = service
    runtime.entry.new_admission = service
