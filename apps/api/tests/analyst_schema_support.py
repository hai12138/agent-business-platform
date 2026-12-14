"""Loads the analyst schema helper of the model-validation package for tests."""

import importlib.util
from pathlib import Path
from typing import Any


def analyst_schema_module() -> Any:
    path = Path(__file__).parents[3] / "services/dsh-gateway/model-validation/validate_analyst.py"
    spec = importlib.util.spec_from_file_location("offline_analyst_schema", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
