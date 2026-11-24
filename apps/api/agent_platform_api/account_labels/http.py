from starlette.responses import JSONResponse
from starlette.types import Receive

from agent_platform_api.authentication import AuthenticationError

ROOT = "/v1/platform-user-account-labels"


def is_account_label_path(path: str) -> bool:
    return path == ROOT or path.startswith(ROOT + "/")


async def read_account_body(receive: Receive) -> bytes:
    while True:
        message = await receive()
        if message["type"] != "http.request":
            raise AuthenticationError()
        if message.get("body"):
            return b"x"  # Only emptiness matters; never retain or drain private request bodies.
        if not message.get("more_body", False):
            return b""


def account_error(status: int, code: str) -> JSONResponse:
    return JSONResponse(
        {"code": code},
        status_code=status,
        headers={"Cache-Control": "no-store", "Pragma": "no-cache"},
    )
