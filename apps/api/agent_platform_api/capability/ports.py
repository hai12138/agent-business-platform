from typing import Protocol

from pydantic import Field

from .contracts import CapabilityContract
from .models import ContractModel


class ContractTestResult(ContractModel):
    passed: bool
    code: str = Field(min_length=1, max_length=100, pattern="^[a-z0-9_]+$")
    evidence_ref: str = Field(min_length=1, max_length=300)


class ContractTestPort(Protocol):
    def test(self, contract: CapabilityContract) -> ContractTestResult: ...
