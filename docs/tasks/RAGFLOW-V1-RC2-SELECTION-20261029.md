# RAGFlow qualification target v1.0.0-rc2

Status: **selection recorded; GATE-DEP-01 not passed; RAGFlow NOT ADMITTED**.
Date: 2026-10-29. Branch `codex/ragflow-v1-rc2-selection-20261029` from `release/v1`
`1eb844641bcfcc8bb7b165c0232ec9dd952c40e3`.

The Human changed the knowledge-engine qualification target from RAGFlow v0.27.2 to
official `v1.0.0-rc2`. This record is that selection. It does not pull the image into
TEST, start the engine, change the platform codec, or authorize consumption.

## Verified identity

Observed 2026-10-29 from the official tag and registry. No image layers were pulled.

| Item | Value |
| --- | --- |
| Tag | `v1.0.0-rc2` |
| Commit | `ac29b4b29928ca65d3efca19b6cfae3f86069b81` |
| Tag index | `sha256:2fc19b4c8bbb589e6ea2debd641e1e83a92ad5f9b398c121d46c9f56f296ba6e` |
| linux/arm64 manifest | `sha256:f76da80539ff47ec999b03a5f45e131c93d2c77dea875df6e6a277a48d7572f5` |
| linux/amd64 manifest | `sha256:141670c7d25b4421f6378152e583a0fe7e5280ed750c42f7507759192d0dad82` |
| Source LICENSE SHA-256 | `c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4` |

The LICENSE file at that commit is Apache-2.0 for RAGFlow source. It is not a license
conclusion for the image's dependencies. Security inventory, SBOM, public-adapter review
and operations evidence remain open.

## Boundary

- Manifest status stays `candidate_pin`.
- The platform codec in `apps/api/agent_platform_api/knowledge_engine/ragflow.py` remains
  the v0.27.2 public wire. It must not be called as a v1.0.0-rc2 client.
- Embedding and reranker admission stay separate.
- v0.27.2 qualification evidence stays historical. Its data and API are not assumed to
  match this candidate. The rc2 release notes say rc1 data can upgrade directly and that
  an arm64 image is published; they do not prove compatibility with the v0.27.2 codec.
