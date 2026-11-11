import sys


def report_background_failure(error: BaseException) -> None:
    """One stderr line for an unobserved background failure: class name and SQLSTATE only."""
    code = getattr(error, "sqlstate", None)
    suffix = f" sqlstate={code}" if isinstance(code, str) and len(code) == 5 else ""
    try:
        sys.stderr.write(f"provider background failure: {type(error).__name__}{suffix}\n")
        sys.stderr.flush()
    except Exception:
        pass
