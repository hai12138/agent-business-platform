"""Offline public-API qualification of exact Calendar wheels; no product consumption.

Run only against a newly owned .local candidate directory. The child uses isolated
Python, a minimal environment and a bounded process lifetime. Any behavior failure
keeps the candidate unqualified; this harness never issues positive platform evidence.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import subprocess
import sys
import time
import zipfile
from datetime import UTC, date, datetime
from datetime import time as wall_time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
PINS = {
    "businesstimedelta-1.0.1-py3-none-any.whl": "3c90ecfc1e11c3493fd3dfebb0b35e998f29d45ea3ad54cbec5dc2c78ebc70d5",
    "holidays-0.105-py3-none-any.whl": "7fbd87770f1128eb24514fbb4c3ec6afa1c72d65c346713dbc13c2d0297df481",
    "pytz-2026.5-py2.py3-none-any.whl": "e658af3757f9e26a9d25dd2aff38335acd92bc9104f890a894b2c1ba28311b03",
    "python_dateutil-2.9.0.post0-py2.py3-none-any.whl": "a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427",
    "six-1.17.0-py2.py3-none-any.whl": "4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274",
}
CASES = (
    "weekday",
    "spring_weekend",
    "autumn_weekend",
    "finite_holiday_snapshot",
    "empty_holiday_snapshot",
    "spring_gap_reject",
    "autumn_fold_reject",
    "overnight",
    "inverse",
    "overnight_inverse",
    "deterministic_replay",
    "pytz_gap_explicit_reject",
    "pytz_fold_explicit_reject",
    "pytz_fold_first",
    "pytz_fold_second",
)


def validated_site(folder: Path) -> Path:
    folder = folder.resolve()
    if not folder.is_relative_to(ROOT / ".local"):
        raise ValueError("owned_ignored_candidate_directory_required")
    site = folder / "candidate-site"
    expected_paths: set[Path] = set()
    for filename, digest in PINS.items():
        wheel = folder / filename
        if hashlib.sha256(wheel.read_bytes()).hexdigest() != digest:
            raise ValueError("candidate_artifact_hash_mismatch")
        with zipfile.ZipFile(wheel) as archive:
            for item in archive.infolist():
                path = site / item.filename
                if item.is_dir():
                    continue
                if (
                    not path.resolve().is_relative_to(site)
                    or path.is_symlink()
                    or path.suffix == ".pth"
                    or item.filename.startswith("/")
                    or ".." in Path(item.filename).parts
                ):
                    raise ValueError("unsafe_candidate_source")
                if path.read_bytes() != archive.read(item):
                    raise ValueError("candidate_source_changed_after_acquisition")
                expected_paths.add(path)
    actual_paths = set()
    for path in site.rglob("*"):
        if path.is_symlink():
            raise ValueError("unsafe_candidate_source")
        if path.is_file():
            # Python may retain bytecode from a previous offline specimen; it must not
            # be accepted as verified source or allowed to influence the next import.
            if path.suffix == ".pyc":
                raise ValueError("unverified_candidate_bytecode")
            actual_paths.add(path)
    if actual_paths != expected_paths:
        raise ValueError("unexpected_candidate_source")
    return site


def specimen(site: Path, name: str) -> dict[str, Any]:
    # Imports exist only in the standalone isolated child after exact source verification.
    sys.path.insert(0, str(site))
    library = importlib.import_module("businesstimedelta")
    pytz = importlib.import_module("pytz")
    holidays = importlib.import_module("holidays")
    for module in (library, pytz, holidays):
        if module.__file__ is None or not Path(
            module.__file__
        ).resolve().is_relative_to(site):
            raise ValueError("candidate_import_origin_mismatch")
    zone = (
        pytz.timezone("America/New_York")
        if name.startswith("pytz_")
        or name
        in (
            "spring_weekend",
            "autumn_weekend",
            "spring_gap_reject",
            "autumn_fold_reject",
        )
        else pytz.utc
    )
    work = library.WorkDayRule(
        start_time=wall_time(9),
        end_time=wall_time(17),
        working_days=[0, 1, 2, 3, 4],
        tz=zone,
    )
    start = datetime(2026, 10, 8, 16, tzinfo=UTC)
    expected = datetime(2026, 10, 9, 10, tzinfo=UTC)
    rule = library.Rules([work])
    result: dict[str, Any] = {
        "case": name,
        "status": "FAIL",
        "tzdata": pytz.OLSON_VERSION,
    }
    if name.startswith("pytz_"):
        # These diagnose the dependency's public policy API independently. Passing
        # them cannot repair WorkDayRule arithmetic or qualify the combined adapter.
        gap = name == "pytz_gap_explicit_reject"
        # Public pytz.localize takes a naive wall time, not an already resolved instant.
        local = datetime(2027, 3, 14, 2, 30) if gap else datetime(2027, 11, 7, 1, 30)  # noqa: DTZ001
        reject = name.endswith("reject")
        policy = None if reject else name.endswith("first")
        error_type = pytz.NonExistentTimeError if gap else pytz.AmbiguousTimeError
        expected_instant = datetime(2027, 11, 7, 5 if policy else 6, 30, tzinfo=UTC)
        result.update(
            {
                "input": local.isoformat(),
                "zone": "America/New_York",
                "is_dst": policy,
                "expected": error_type.__name__
                if reject
                else expected_instant.isoformat(),
            }
        )
        try:
            instant = zone.localize(local, is_dst=policy).astimezone(UTC)
        except error_type as error:
            result["actual"] = type(error).__name__
            result["status"] = "PASS" if reject else "FAIL"
        else:
            result["actual"] = instant.isoformat()
            result["status"] = (
                "PASS" if not reject and instant == expected_instant else "FAIL"
            )
        return result
    if name in ("spring_gap_reject", "autumn_fold_reject"):
        gap = name == "spring_gap_reject"
        work = library.WorkDayRule(
            start_time=wall_time(2 if gap else 1, 30),
            end_time=wall_time(4),
            working_days=[6],
            tz=zone,
        )
        start = (
            datetime(2027, 3, 14, tzinfo=UTC)
            if gap
            else datetime(2027, 11, 7, tzinfo=UTC)
        )
        error_type = pytz.NonExistentTimeError if gap else pytz.AmbiguousTimeError
        result.update({"input": start.isoformat(), "expected": error_type.__name__})
        try:
            first, last = work.next(start)
        except error_type:
            result["status"] = "PASS"
        else:
            result["actual"] = {"start": first.isoformat(), "end": last.isoformat()}
        return result
    if name == "spring_weekend":
        start, expected = (
            datetime(2027, 3, 12, 21, tzinfo=UTC),
            datetime(2027, 3, 15, 14, tzinfo=UTC),
        )
    elif name == "autumn_weekend":
        start, expected = (
            datetime(2027, 11, 5, 20, tzinfo=UTC),
            datetime(2027, 11, 8, 15, tzinfo=UTC),
        )
    elif name in ("finite_holiday_snapshot", "empty_holiday_snapshot"):
        # A closed immutable holiday set is a declared supported public input. Never
        # append fake sentinel holidays to make a finite snapshot work.
        snapshot = [date(2026, 10, 9)] if name == "finite_holiday_snapshot" else []
        rule = library.Rules([work, library.HolidayRule(snapshot, tz=zone)])
        if snapshot:
            expected = datetime(2026, 10, 12, 10, tzinfo=UTC)
        result["holiday_snapshot"] = [item.isoformat() for item in snapshot]
    elif name in ("overnight", "overnight_inverse"):
        rule = library.WorkDayRule(
            start_time=wall_time(22),
            end_time=wall_time(6),
            working_days=[0, 1, 2, 3, 4],
            tz=zone,
        )
        start, expected = (
            datetime(2026, 10, 9, 1, tzinfo=UTC),
            datetime(2026, 10, 9, 3, tzinfo=UTC),
        )
    result.update(
        {
            "input": start.isoformat(),
            "working_hours": 2,
            "expected": expected.isoformat(),
        }
    )
    try:
        delta = library.BusinessTimeDelta(rule, hours=2)
        if name in ("inverse", "overnight_inverse"):
            result["input"], result["expected"] = (
                expected.isoformat(),
                start.isoformat(),
            )
            actual, expected = (expected - delta).astimezone(UTC), start
        else:
            actual = (start + delta).astimezone(UTC)
        result["actual"] = actual.isoformat()
        result["status"] = "PASS" if actual == expected else "FAIL"
        if name == "deterministic_replay":
            second = (start + library.BusinessTimeDelta(rule, hours=2)).astimezone(UTC)
            result["replay"] = second.isoformat()
            result["status"] = "PASS" if actual == expected == second else "FAIL"
    except (TypeError, ValueError, OverflowError) as error:
        result["actual"] = type(error).__name__ + ":" + str(error)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate-directory", type=Path, required=True)
    parser.add_argument("--specimen", choices=CASES)
    args = parser.parse_args()
    site = validated_site(args.candidate_directory)
    if args.specimen:
        print(json.dumps(specimen(site, args.specimen)))
        return 0
    results = []
    for name in CASES:
        result: dict[str, Any]
        started = time.monotonic()
        try:
            completed = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    "-B",
                    str(Path(__file__).resolve()),
                    "--candidate-directory",
                    str(args.candidate_directory.resolve()),
                    "--specimen",
                    name,
                ],
                env={"LANG": "C.UTF-8"},
                cwd=site,
                capture_output=True,
                text=True,
                timeout=3,
                check=False,
            )
            if completed.returncode != 0:
                result = {
                    "case": name,
                    "status": "FAIL",
                    "error": "candidate_process_failed",
                    "stderr": completed.stderr[-4000:],
                }
            else:
                result = json.loads(completed.stdout)
        except subprocess.TimeoutExpired:
            result = {
                "case": name,
                "status": "FAIL",
                "error": "candidate_did_not_terminate_in_3s",
            }
        result["seconds"] = time.monotonic() - started
        results.append(result)
        print(json.dumps(result), flush=True)
    passed = sum(result["status"] == "PASS" for result in results)
    report = {
        "status": "PASS" if passed == len(CASES) else "FAIL",
        "cases": results,
        "passed": passed,
        "failed": len(CASES) - passed,
        "pins": PINS,
        "production_consumption": False,
        "platform_qualification_issuer": False,
    }
    (args.candidate_directory / "behavior-result.json").write_text(
        json.dumps(report, indent=2) + "\n"
    )
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
