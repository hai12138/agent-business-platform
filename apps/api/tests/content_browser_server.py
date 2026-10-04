"""Explicit test-only IdP, real API and newly owned PG. Never a deployment entry."""

import json
import os
from inspect import unwrap

import uvicorn
from test_access_http import secured
from test_access_postgres import database, validated_test_dsn
from test_content_http import scenario


def main() -> None:
    if os.environ.get("CONTENT_TEST_OWNER") != "v1content-20261004":
        raise ValueError("explicit owned fixture required")
    validated_test_dsn(os.environ["S1_TEST_DATABASE_URL"])
    fixture = unwrap(database)()
    dsn = next(fixture)
    content = None
    try:
        # Only the verified new resource may be initialized. No real credentials loaded.
        os.environ["PLATFORM_DATABASE_URL"] = dsn
        security = unwrap(secured)(dsn)
        content = unwrap(scenario)(dsn, security)
        value = next(content)
        value.grant(value.rules)
        print(
            json.dumps({"boundary": "REAL_PG_HTTP_SYNTHETIC_EXTERNAL_IDP", "port": 18876}),
            flush=True,
        )
        uvicorn.run(security.app, host="0.0.0.0", port=18876, log_level="critical")
    finally:
        if content is not None:
            content.close()
        fixture.close()


if __name__ == "__main__":
    main()
