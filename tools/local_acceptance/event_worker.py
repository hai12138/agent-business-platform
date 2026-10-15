"""Explicit local TEST event-delivery entry; installed local consumers, named subscriptions."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from uuid import UUID

from .api import BASE_KEYS
from .launch import ROOT, SafeParser, approval_for_action, parse_local_launch_profile
from .preflight import _unique_object

ACTION = "start_local_event_delivery"
_INHERITED_DENY = ("PLATFORM_DATABASE_URL", "PLATFORM_EVENT_DELIVERY", "SSLKEYLOGFILE")


def main(argv: list[str] | None = None) -> int:
    try:
        parser = SafeParser(description=__doc__)
        parser.add_argument("--profile", type=Path, required=True)
        parser.add_argument("--operator-record", type=Path, required=True)
        parser.add_argument("--subscription", type=UUID, action="append", required=True)
        parser.add_argument("--limit", type=int, default=100)
        parser.add_argument("--poll", action="store_true")
        parser.add_argument("--serve", action="store_true", help="internal closed-process entry")
        args = parser.parse_args(argv)
        subscriptions = tuple(args.subscription)
        if (
            not 1 <= len(subscriptions) <= 32
            or len(set(subscriptions)) != len(subscriptions)
            or not 1 <= args.limit <= 100
        ):
            raise ValueError("event_delivery_arguments_invalid")
        if any(key in os.environ for key in _INHERITED_DENY) or any(
            key.startswith("PG") for key in os.environ
        ):
            raise ValueError("explicit_unambiguous_event_delivery_required")
        profile = parse_local_launch_profile(args.profile.read_text())
        approval_for_action(
            json.loads(args.operator_record.read_text(), object_pairs_hook=_unique_object),
            profile["resources"]["project"],
            ACTION,
        )
        worker_args = [
            *(
                item
                for subscription in subscriptions
                for item in ("--subscription", str(subscription))
            ),
            "--limit",
            str(args.limit),
            *(["--poll"] if args.poll else []),
        ]
        if not args.serve:
            return subprocess.run(
                [
                    sys.executable,
                    "-I",
                    "-B",
                    str(ROOT / "tools/arm64_dev.py"),
                    "local-acceptance-event-worker",
                    "--serve",
                    "--profile",
                    str(args.profile.resolve()),
                    "--operator-record",
                    str(args.operator_record.resolve()),
                    *worker_args,
                ],
                env={key: value for key, value in os.environ.items() if key in BASE_KEYS},
                cwd=ROOT,
                check=False,
            ).returncode
        if sys.flags.isolated and sys.platform == "darwin":
            os.environ.pop("__CF_USER_TEXT_ENCODING", None)
        if not sys.flags.isolated or set(os.environ) - BASE_KEYS:
            raise ValueError("closed_event_delivery_environment_required")
        sys.path.insert(0, str(ROOT / "apps/api"))
        from .initialize import new_service_configuration, service_dsn

        # Only the isolated child reads private state. No secret in child argv/initial env.
        os.environ.update(
            {
                "PLATFORM_DATABASE_URL": service_dsn(profile, new_service_configuration(profile)),
                "PLATFORM_EVENT_DELIVERY": "enabled",
            }
        )
        from agent_platform_api.events.worker import main as worker_main

        return worker_main(worker_args)
    except Exception:  # noqa: BLE001 -- redact private configuration/driver exceptions
        print("local_acceptance_event_delivery_unavailable")
        return 2
