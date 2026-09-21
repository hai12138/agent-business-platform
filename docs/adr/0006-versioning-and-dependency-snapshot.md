---
status: accepted
---

# Promote immutable dependency snapshots

All directly consumed packages use exact versions and lockfiles, source dependencies use full commits, and containers use platform-specific immutable digests. A release promotes one reviewed manifest plus licenses, notices, hashes, SBOM, vulnerability record, and contract-test evidence; `latest`, semver ranges, mutable branches, and reconstructed pins are rejected, while unvalidated LiteLLM and RAGFlow remain non-consumable `candidate_pin` entries.
