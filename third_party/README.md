# Third-party retention

Do not vendor mutable upstream working trees here. Retain release evidence through exact source commits, package-manager locks, artifact hashes, container digests, license materials, SBOMs, and an organization-controlled mirror.

`THIRD_PARTY_MANIFEST.yaml` is the architecture register. `infra/images.lock` is the executable development-image snapshot. `infra/mirror-manifest.yaml` records mirror promotion state.
